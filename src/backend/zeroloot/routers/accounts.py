"""API des comptes de plateforme (Steam : SteamID64 + clé Web API).

La clé Web API est un secret : chiffrée avant stockage, jamais renvoyée (seul
`key_hint`, masqué, l'est), ni journalisée, ni recopiée dans une erreur. Les
erreurs de validation ne renvoient jamais les valeurs saisies.
"""

import re
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import delete, insert, select, update

from .. import ownership
from ..crypto import CryptoUnavailable, encryption_available
from ..steam_api import mask_api_key, parse_steam_id, validate_api_key
from ..store import aware
from ..tables import platform_accounts
from . import authenticated

router = APIRouter(prefix="/api/v1/accounts", dependencies=[Depends(authenticated)])

UNAVAILABLE = (
    "Chiffrement indisponible : configurez ZEROLOOT_MASTER_KEY_FILE "
    "pour enregistrer un compte"
)
UNKNOWN = "Compte introuvable"
DISABLED = "Compte désactivé : activez-le pour le vérifier"
INVALID = "Données invalides"
INVALID_STEAM_ID = (
    "SteamID64 invalide : 17 chiffres ou URL steamcommunity.com/profiles/"
)
INVALID_KEY = "Clé Web API invalide : 32 caractères hexadécimaux"
HIDDEN = "••••"
MAX_ID = 2**63 - 1

LABEL = {"min_length": 1, "max_length": 100, "pattern": r"\S"}
# Une clé collée par erreur dans le libellé serait stockée et affichée en clair.
KEY_LIKE = re.compile(r"[0-9a-fA-F]{32}|[0-9]{17}")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AccountCreate(Strict):
    platform: Literal["steam"] = "steam"
    label: str = Field(**LABEL)
    steam_id: str = Field(max_length=200)
    api_key: str = Field(max_length=100)
    enabled: StrictBool = True


class AccountUpdate(Strict):
    label: str | None = Field(None, **LABEL)
    enabled: StrictBool | None = None
    steam_id: str | None = Field(None, max_length=200)
    api_key: str | None = Field(None, max_length=100)


class SettingsUpdate(Strict):
    notify_skip_owned: StrictBool | None = None


class Empty(Strict):
    """Corps JSON vide `{}` exigé pour les actions (protection CSRF de base)."""


def checked_label(value: str) -> str:
    if KEY_LIKE.search(value):
        raise HTTPException(422, INVALID)
    return value.strip()


def checked_steam_id(value: str) -> str:
    try:
        return parse_steam_id(value)
    except ValueError:
        raise HTTPException(422, INVALID_STEAM_ID) from None


def checked_key(value: str) -> str:
    try:
        return validate_api_key(value)
    except ValueError:
        raise HTTPException(422, INVALID_KEY) from None


def require_encryption() -> None:
    if not encryption_available():
        raise HTTPException(503, UNAVAILABLE)


def encrypt(key: str, account_id: int) -> str:
    try:
        return ownership.encrypt_secret(key, account_id)
    except CryptoUnavailable:
        raise HTTPException(503, UNAVAILABLE) from None


def key_hint(row) -> str:
    key = ownership.decrypt_secret(row)
    return HIDDEN if key is None else mask_api_key(key)


def serialize(row) -> dict:
    return {
        "id": row.id,
        "platform": row.platform,
        "label": row.label,
        "steam_id": HIDDEN + row.public_id[-4:],
        "key_hint": key_hint(row),
        "enabled": row.enabled,
        "state": row.state,
        "message": row.message,
        "last_checked_at": aware(row.last_checked_at),
        "created_at": aware(row.created_at),
    }


def load(conn, account_id: int):
    if not 1 <= account_id <= MAX_ID:
        raise HTTPException(422, INVALID)
    row = conn.execute(
        select(platform_accounts).where(platform_accounts.c.id == account_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(404, UNKNOWN)
    return row


# Réglages déclarés avant les routes /{account_id}.
@router.get("/settings")
def get_settings(request: Request):
    with request.app.state.db.connect() as conn:
        return ownership.get_settings(conn)


@router.put("/settings")
def put_settings(body: SettingsUpdate, request: Request):
    values = body.model_dump(exclude_none=True)
    with request.app.state.db.begin() as conn:
        return ownership.put_settings(conn, values, request.app.state.clock())


@router.get("")
def list_accounts(request: Request):
    with request.app.state.db.connect() as conn:
        rows = conn.execute(select(platform_accounts).order_by(platform_accounts.c.id))
        return [serialize(row) for row in rows]


@router.post("", status_code=201)
def create_account(body: AccountCreate, request: Request):
    label = checked_label(body.label)
    steam_id = checked_steam_id(body.steam_id)
    key = checked_key(body.api_key)
    require_encryption()
    now = request.app.state.clock()
    with request.app.state.db.begin() as conn:
        account_id = conn.execute(
            insert(platform_accounts).values(
                platform=body.platform,
                label=label,
                public_id=steam_id,
                secret="",
                enabled=body.enabled,
                state="unknown",
                created_at=now,
                updated_at=now,
            )
        ).inserted_primary_key[0]
        # Chiffrée avec l'identifiant comme données associées, même transaction.
        conn.execute(
            update(platform_accounts)
            .where(platform_accounts.c.id == account_id)
            .values(secret=encrypt(key, account_id))
        )
        return serialize(load(conn, account_id))


@router.patch("/{account_id}")
def update_account(account_id: int, body: AccountUpdate, request: Request):
    values: dict = {}
    if body.label is not None:
        values["label"] = checked_label(body.label)
    if body.enabled is not None:
        values["enabled"] = body.enabled
    steam_id = checked_steam_id(body.steam_id) if body.steam_id is not None else None
    key = checked_key(body.api_key) if body.api_key is not None else None
    if key is not None:
        require_encryption()
    with request.app.state.db.begin() as conn:
        row = load(conn, account_id)
        changed_id = steam_id is not None and steam_id != row.public_id
        if changed_id:
            values["public_id"] = steam_id
            # Autre bibliothèque : les statuts précédents ne valent plus rien.
            ownership.forget(conn, account_id)
        if key is not None:
            values["secret"] = encrypt(key, account_id)
        if changed_id or key is not None:
            values.update(state="unknown", message=None, last_checked_at=None)
        values["updated_at"] = request.app.state.clock()
        conn.execute(
            update(platform_accounts)
            .where(platform_accounts.c.id == account_id)
            .values(values)
        )
        return serialize(load(conn, account_id))


@router.delete("/{account_id}", status_code=204)
def delete_account(account_id: int, request: Request):
    with request.app.state.db.begin() as conn:
        load(conn, account_id)
        ownership.forget(conn, account_id)  # en plus de ON DELETE CASCADE
        conn.execute(
            delete(platform_accounts).where(platform_accounts.c.id == account_id)
        )
    return Response(status_code=204)


@router.post("/{account_id}/check", status_code=202)
def check_account(
    account_id: int, body: Empty, request: Request, background: BackgroundTasks
):
    with request.app.state.db.connect() as conn:
        row = load(conn, account_id)
    if not row.enabled:
        raise HTTPException(409, DISABLED)
    background.add_task(
        ownership.check_accounts_safely, request.app.state, [account_id]
    )
    return {"status": "queued"}
