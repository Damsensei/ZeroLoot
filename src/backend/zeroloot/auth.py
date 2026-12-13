import hashlib
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

router = APIRouter(prefix="/api/v1/auth")
COOKIE = "zeroloot_session"
hasher = PasswordHasher()
dummy_hash = hasher.hash(secrets.token_urlsafe(32))


class Credentials(BaseModel):
    username: str
    password: str


class Setup(Credentials):
    username: str = Field(pattern=r"\S")
    password: str = Field(min_length=12)


def digest(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def current_user(request, conn):
    token = request.cookies.get(COOKIE)
    if not token:
        return None
    return conn.scalar(
        text("""
            SELECT username FROM users JOIN ui_sessions ON users.id = user_id
            WHERE token_hash = :digest AND expires_at > CURRENT_TIMESTAMP
        """),
        {"digest": digest(token)},
    )


def sign_in(conn, request, response, user_id, username):
    token = secrets.token_urlsafe(32)
    conn.execute(text("DELETE FROM ui_sessions WHERE expires_at <= CURRENT_TIMESTAMP"))
    conn.execute(
        text("""
            INSERT INTO ui_sessions (token_hash, user_id, expires_at)
            VALUES (:digest, :user, datetime('now', '+7 days'))
        """),
        {"digest": digest(token), "user": user_id},
    )
    response.set_cookie(
        COOKIE,
        token,
        max_age=604800,
        httponly=True,
        secure=request.app.state.settings.secure,
        samesite="strict",
        path="/",
    )
    return {"username": username}


@router.get("/status")
def status(request: Request):
    with request.app.state.db.connect() as conn:
        username = current_user(request, conn)
        return {
            "setup_required": not conn.scalar(text("SELECT 1 FROM users LIMIT 1")),
            "authenticated": username is not None,
            "username": username,
        }


@router.post("/setup")
def setup(body: Setup, request: Request, response: Response):
    with request.app.state.db.begin() as conn:
        # Sérialise les créations même entre plusieurs processus.
        conn.exec_driver_sql("BEGIN IMMEDIATE")
        if conn.scalar(text("SELECT 1 FROM users LIMIT 1")):
            raise HTTPException(409, "Compte déjà créé")
        result = conn.execute(
            text("""
                INSERT INTO users (username, password_hash)
                VALUES (:name, :password_hash)
            """),
            {"name": body.username, "password_hash": hasher.hash(body.password)},
        )
        return sign_in(conn, request, response, result.lastrowid, body.username)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response):
    from zeroloot.ratelimit import limiter

    ip = request.client.host if request.client else "unknown"
    with request.app.state.db.begin() as conn:
        user = conn.execute(
            text("SELECT id, password_hash FROM users WHERE username = :name"),
            {"name": body.username},
        ).first()

        def verify():
            try:
                hasher.verify(user.password_hash if user else dummy_hash, body.password)
            except VerificationError:
                return False
            return user is not None

        delay = limiter.check(ip, body.username, verify)
        if delay:
            raise HTTPException(
                429,
                "Trop de tentatives, réessayez plus tard",
                headers={"Retry-After": str(delay)},
            )
        if delay == 0:
            raise HTTPException(401, "Identifiants invalides")
        if hasher.check_needs_rehash(user.password_hash):
            # Paramètres Argon2 renforcés : on remplace le hash dans la même transaction.
            conn.execute(
                text("UPDATE users SET password_hash = :password_hash WHERE id = :id"),
                {"password_hash": hasher.hash(body.password), "id": user.id},
            )
        return sign_in(conn, request, response, user.id, body.username)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    with request.app.state.db.begin() as conn:
        conn.execute(
            text("DELETE FROM ui_sessions WHERE token_hash = :digest"),
            {"digest": digest(request.cookies.get(COOKIE, ""))},
        )
    response.delete_cookie(
        COOKIE,
        secure=request.app.state.settings.secure,
        httponly=True,
        samesite="strict",
    )
