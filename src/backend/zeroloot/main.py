import asyncio
import os
import platform
from contextlib import asynccontextmanager
from datetime import UTC, datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import current_user, router
from .config import Settings
from .connectors import all_connectors
from .crypto import encryption_available
from .db import database
from .discord import DiscordSender
from .notifier import Notifier
from .routers import accounts, notifications, offers, platforms, scans
from .scheduler import Scanner
from .steam_api import SteamApiClient
from .store import sync_platforms, utcnow

JSON_ONLY = {
    "/api/v1/auth/setup",
    "/api/v1/auth/login",
    "/api/v1/auth/logout",
    "/api/v1/scans",
}
# Toute écriture sous ce préfixe exige un corps JSON (protection CSRF de base).
JSON_PREFIXES = ("/api/v1/notifications", "/api/v1/accounts", "/api/v1/offers")
JSON_METHODS = {"POST", "PUT", "DELETE", "PATCH"}


def json_required(request: Request) -> bool:
    path = request.url.path.rstrip("/")
    if request.method == "POST" and path in JSON_ONLY:
        return True
    return request.method in JSON_METHODS and any(
        path == prefix or path.startswith(prefix + "/") for prefix in JSON_PREFIXES
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = Settings()
    app.state.db = database(app.state.settings.data)
    # Horloge et connecteurs remplaçables dans les tests.
    app.state.clock = utcnow
    app.state.connectors = all_connectors()
    with app.state.db.begin() as conn:
        sync_platforms(conn, app.state.connectors)
    # Client Discord remplaçable dans les tests (aucun réseau).
    app.state.discord_sender = DiscordSender()
    app.state.notifier = Notifier(app.state)
    # Client Steam officiel remplaçable dans les tests (aucun réseau).
    app.state.steam_client = SteamApiClient()
    app.state.ownership_lock = asyncio.Lock()
    app.state.scanner = Scanner(app.state)
    try:
        await app.state.notifier.startup()
        await app.state.scanner.startup()
        yield
    finally:
        await app.state.scanner.shutdown()
        await app.state.notifier.shutdown()
        app.state.db.dispose()


app = FastAPI(title="ZeroLoot", version="0.1.0", lifespan=lifespan)
app.include_router(router)
for module in (offers, platforms, scans, notifications, accounts):
    app.include_router(module.router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    # Ne jamais renvoyer les champs sensibles dans les erreurs de validation.
    return JSONResponse({"detail": "Données invalides"}, status_code=422)


@app.middleware("http")
async def require_json(request: Request, call_next):
    if json_required(request):
        media = request.headers.get("content-type", "").partition(";")[0]
        if media.strip().lower() != "application/json":
            response = JSONResponse({"detail": "JSON requis"}, status_code=415)
        else:
            response = await call_next(request)
    else:
        response = await call_next(request)
    # D006 : aucune réponse d'API mise en cache, y compris les retours anticipés.
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/health")
def health():
    try:
        with app.state.db.connect() as conn:
            conn.scalar(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "Base indisponible") from None
    return {"status": "ok"}


@app.get("/api/v1/system/info")
def system_info(request: Request):
    settings = app.state.settings
    with app.state.db.connect() as conn:
        if current_user(request, conn) is None:
            raise HTTPException(401, "Session requise")
        return {
            "name": app.title,
            "version": app.version,
            "python_version": platform.python_version(),
            "database": {
                "engine": "sqlite",
                "journal_mode": conn.scalar(text("PRAGMA journal_mode")),
                "revision": conn.scalar(
                    text("SELECT version_num FROM alembic_version")
                ),
            },
            "data_dir": str(settings.data),
            "data_dir_writable": os.access(settings.data, os.W_OK),
            "master_key_configured": settings.key_valid,
            "encryption_available": encryption_available(),
            "time": datetime.now(UTC),
        }


@app.api_route(
    "/api/{path:path}",
    methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
    include_in_schema=False,
)
def unknown_api(path: str):
    raise HTTPException(404)


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    root = app.state.settings.static
    if path.split("/", 1)[0] in {"api", "health"} or not root or not root.is_dir():
        raise HTTPException(404)
    try:
        for name in (path, "index.html"):
            target = (root / name).resolve()
            if target.is_relative_to(root) and target.is_file():
                return FileResponse(target)
    except (ValueError, OSError, RuntimeError):
        pass
    raise HTTPException(404)
