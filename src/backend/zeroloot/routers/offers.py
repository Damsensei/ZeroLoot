from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from ..ownership import offer_ownership
from ..store import load_offers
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
    # Possession par compte (D009) ; `ownership` (permanent|subscription) intact.
    for item in items:
        item["account_ownership"] = statuses.get(item["id"], [])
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
