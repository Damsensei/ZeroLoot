"""API des notifications : canaux Discord, envois manuels, historique, réglages.

L'URL d'un webhook est un secret : elle est chiffrée avant stockage et n'est
jamais renvoyée (seul `webhook_hint`, masqué, l'est), ni journalisée, ni
recopiée dans un message d'erreur.
"""

import re
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from sqlalchemy import delete, insert, select, update

from .. import outbox
from ..crypto import CryptoUnavailable, encryption_available
from ..discord import mask_webhook_url, validate_webhook_url
from ..notifier import PURPOSE, webhook_box
from ..store import aware
from ..tables import notification_channels
from . import authenticated

router = APIRouter(
    prefix="/api/v1/notifications", dependencies=[Depends(authenticated)]
)

EVENTS = ("new_offer", "reminder_3d", "reminder_1d", "reminder_6h", "weekly_summary")
INVALID_URL = "URL de webhook Discord invalide"
UNAVAILABLE = "Chiffrement indisponible : clé maîtresse absente ou invalide"
UNKNOWN = "Canal introuvable"
MAX_ID = 2**63 - 1

NAME = {"min_length": 1, "max_length": 100, "pattern": r"\S"}
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
Kind = Literal["game", "dlc"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Events(Strict):
    new_offer: StrictBool = True
    reminder_3d: StrictBool = True
    reminder_1d: StrictBool = True
    reminder_6h: StrictBool = True
    weekly_summary: StrictBool = True


class EventsPatch(Strict):
    new_offer: StrictBool | None = None
    reminder_3d: StrictBool | None = None
    reminder_1d: StrictBool | None = None
    reminder_6h: StrictBool | None = None
    weekly_summary: StrictBool | None = None


class ChannelCreate(Strict):
    name: str = Field(**NAME)
    webhook_url: str = Field(max_length=500)
    enabled: StrictBool = True
    events: Events = Field(default_factory=Events)
    platforms: list[str] = Field(default_factory=list, max_length=50)
    kinds: list[Kind] = Field(default_factory=list, max_length=2)


class ChannelUpdate(Strict):
    name: str | None = Field(None, **NAME)
    webhook_url: str | None = Field(None, max_length=500)
    enabled: StrictBool | None = None
    events: EventsPatch | None = None
    platforms: list[str] | None = Field(None, max_length=50)
    kinds: list[Kind] | None = Field(None, max_length=2)


class SettingsUpdate(Strict):
    weekly_summary_day: StrictInt | None = Field(None, ge=0, le=6)
    weekly_summary_hour: StrictInt | None = Field(None, ge=0, le=23)


class Empty(Strict):
    """Corps JSON vide `{}` exigé pour les actions (protection CSRF de base)."""


def checked_url(url: str) -> str:
    try:
        return validate_webhook_url(url)
    except ValueError:
        raise HTTPException(422, INVALID_URL) from None


def checked_platforms(values: list[str]) -> list[str]:
    if not all(SLUG.fullmatch(value) for value in values):
        raise HTTPException(422, "Données invalides")
    return sorted(set(values))


def checked_name(value: str) -> str:
    # Un webhook collé par erreur dans le nom serait stocké et affiché en clair.
    if "/api/webhooks/" in value.lower():
        raise HTTPException(422, "Données invalides")
    return value.strip()


def require_encryption() -> None:
    if not encryption_available():
        raise HTTPException(503, UNAVAILABLE)


def encrypt(url: str, channel_id: int) -> str:
    try:
        return webhook_box().encrypt(url, purpose=PURPOSE, ident=str(channel_id))
    except CryptoUnavailable:
        raise HTTPException(503, UNAVAILABLE) from None


def serialize(row) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "enabled": row.enabled,
        "webhook_hint": row.webhook_hint,
        "events": {event: bool(row._mapping[f"notify_{event}"]) for event in EVENTS},
        "platforms": list(row.platforms or []),
        "kinds": list(row.kinds or []),
        "created_at": aware(row.created_at),
        "updated_at": aware(row.updated_at),
        "last_sent_at": aware(row.last_sent_at),
    }


def load(conn, channel_id: int):
    if not 1 <= channel_id <= MAX_ID:
        raise HTTPException(422, "Données invalides")
    row = outbox.channel(conn, channel_id)
    if row is None:
        raise HTTPException(404, UNKNOWN)
    return row


@router.get("/channels")
def list_channels(request: Request):
    with request.app.state.db.connect() as conn:
        rows = conn.execute(
            select(notification_channels).order_by(notification_channels.c.id)
        )
        return [serialize(row) for row in rows]


@router.post("/channels", status_code=201)
def create_channel(body: ChannelCreate, request: Request):
    url = checked_url(body.webhook_url)
    platforms = checked_platforms(body.platforms)
    require_encryption()
    now = request.app.state.clock()
    with request.app.state.db.begin() as conn:
        values = {f"notify_{event}": getattr(body.events, event) for event in EVENTS}
        channel_id = conn.execute(
            insert(notification_channels).values(
                name=checked_name(body.name),
                kind="discord",
                webhook_encrypted="",
                webhook_hint=mask_webhook_url(url),
                enabled=body.enabled,
                platforms=platforms,
                kinds=sorted(set(body.kinds)),
                created_at=now,
                updated_at=now,
                **values,
            )
        ).inserted_primary_key[0]
        # Chiffré avec l'identifiant comme données associées, même transaction.
        conn.execute(
            update(notification_channels)
            .where(notification_channels.c.id == channel_id)
            .values(webhook_encrypted=encrypt(url, channel_id))
        )
        return serialize(load(conn, channel_id))


@router.put("/channels/{channel_id}")
def update_channel(channel_id: int, body: ChannelUpdate, request: Request):
    url = checked_url(body.webhook_url) if body.webhook_url is not None else None
    values: dict = {}
    if body.name is not None:
        values["name"] = checked_name(body.name)
    if body.enabled is not None:
        values["enabled"] = body.enabled
    if body.events is not None:
        for event in EVENTS:
            flag = getattr(body.events, event)
            if flag is not None:
                values[f"notify_{event}"] = flag
    if body.platforms is not None:
        values["platforms"] = checked_platforms(body.platforms)
    if body.kinds is not None:
        values["kinds"] = sorted(set(body.kinds))
    if url is not None:
        require_encryption()
    with request.app.state.db.begin() as conn:
        load(conn, channel_id)
        if url is not None:
            values["webhook_encrypted"] = encrypt(url, channel_id)
            values["webhook_hint"] = mask_webhook_url(url)
        values["updated_at"] = request.app.state.clock()
        conn.execute(
            update(notification_channels)
            .where(notification_channels.c.id == channel_id)
            .values(values)
        )
        return serialize(load(conn, channel_id))


@router.delete("/channels/{channel_id}", status_code=204)
def delete_channel(channel_id: int, request: Request):
    with request.app.state.db.begin() as conn:
        load(conn, channel_id)
        # Les notifications du canal sont supprimées en cascade.
        conn.execute(
            delete(notification_channels).where(
                notification_channels.c.id == channel_id
            )
        )
    return Response(status_code=204)


@router.post("/channels/{channel_id}/test", status_code=202)
def test_channel(
    channel_id: int, body: Empty, request: Request, background: BackgroundTasks
):
    with request.app.state.db.begin() as conn:
        load(conn, channel_id)
        require_encryption()
        notification_id = outbox.queue_test(conn, channel_id, request.app.state.clock())
    background.add_task(request.app.state.notifier.deliver_safely)
    return {"notification_id": notification_id}


@router.post("/channels/{channel_id}/send-current", status_code=202)
def send_current(
    channel_id: int, body: Empty, request: Request, background: BackgroundTasks
):
    with request.app.state.db.begin() as conn:
        load(conn, channel_id)
        require_encryption()
        notification_id, count = outbox.queue_current_offers(
            conn, channel_id, request.app.state.clock()
        )
    background.add_task(request.app.state.notifier.deliver_safely)
    return {"notification_id": notification_id, "offers": count}


@router.get("/history")
def history(
    request: Request,
    page: int = Query(1, ge=1, le=MAX_ID // 100),
    page_size: int = Query(20, ge=1, le=100),
    channel_id: int | None = Query(None, ge=1, le=MAX_ID),
):
    with request.app.state.db.connect() as conn:
        items, total = outbox.history(conn, page, page_size, channel_id)
    return {"items": items, "total": total, "page": page, "page_size": page_size}


def settings_body(request: Request, values: dict) -> dict:
    return {
        **values,
        "timezone": request.app.state.settings.timezone_name,
        "encryption_available": encryption_available(),
    }


@router.get("/settings")
def get_settings(request: Request):
    with request.app.state.db.connect() as conn:
        return settings_body(request, outbox.get_settings(conn))


@router.put("/settings")
def put_settings(body: SettingsUpdate, request: Request):
    values = body.model_dump(exclude_none=True)
    with request.app.state.db.begin() as conn:
        stored = outbox.put_settings(conn, values, request.app.state.clock())
    return settings_body(request, stored)
