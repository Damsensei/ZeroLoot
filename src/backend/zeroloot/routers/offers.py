from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from ..ownership import offer_marks_by_id, offer_ownership, set_mark
from ..store import load_offers
from ..tables import offers
from . import authenticated

router = APIRouter(prefix="/api/v1/offers", dependencies=[Depends(authenticated)])
FAR = datetime.max.replace(tzinfo=UTC)


@router.get("")
def list_offers(
    request: Request,
    status: Literal["current", "active", "upcoming", "expired", "all"] = "current",
    platform: str | None = Query(None, max_length=64),
    kind: Literal["game", "dlc"] | None = None,
    q: str | None = Query(None, max_length=200),
    sort: Literal["ends_at"] = "ends_at",
):
    wanted = {
        "current": {"active", "upcoming"},
        "all": {"active", "upcoming", "expired"},
    }.get(status, {status})
    needle = (q or "").strip().casefold()
    with request.app.state.db.connect() as conn:
        items = load_offers(conn, request.app.state.clock(), platform, kind)
        statuses = offer_ownership(conn)
        marks = offer_marks_by_id(conn)
    # Possession par compte (D009) ; `ownership` (permanent|subscription) intact.
    # Marquage manuel (D011) : `owned`, `ignored` ou None.
    for item in items:
        item["account_ownership"] = statuses.get(item["id"], [])
        item["mark"] = marks.get(item["id"])
    items = [
        item
        for item in items
        if item["status"] in wanted and needle in item["title"].casefold()
    ]
    # Tri par fin croissante, offres sans date de fin en dernier.
    items.sort(
        key=lambda item: (
            item["ends_at"] is None,
            item["ends_at"] or FAR,
            item["title"].casefold(),
            item["id"],
        )
    )
    return {"items": items, "total": len(items)}


class MarkBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mark: Literal["owned", "ignored"] | None


@router.put("/{offer_id}/mark")
def mark_offer(offer_id: int, body: MarkBody, request: Request):
    """Marque une offre « déjà possédée » ou « ignorée » (None : retire)."""
    with request.app.state.db.begin() as conn:
        if conn.scalar(select(offers.c.id).where(offers.c.id == offer_id)) is None:
            raise HTTPException(404, "Offre inconnue")
        set_mark(conn, offer_id, body.mark, request.app.state.clock())
    return {"id": offer_id, "mark": body.mark}
