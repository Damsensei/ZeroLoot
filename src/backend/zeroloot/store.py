"""Accès aux offres, plateformes et scans (dates stockées en UTC naïf)."""

from datetime import UTC, datetime

from sqlalchemy import func, insert, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .connectors import Connector, DiscoveredOffer
from .tables import offers, platforms, scan_runs

KINDS = ("game", "dlc")
OWNERSHIPS = ("permanent", "subscription")
STATUSES = ("upcoming", "active", "expired")
MAX_MESSAGE = 300


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


def naive(value: datetime | None) -> datetime | None:
    if value is None or value.tzinfo is None:
        return value
    return value.astimezone(UTC).replace(tzinfo=None)


def aware(value: datetime | None) -> datetime | None:
    return None if value is None else value.replace(tzinfo=UTC)


def short(message: str | None) -> str | None:
    text = " ".join((message or "").split())
    return text[:MAX_MESSAGE] or None


def sync_platforms(conn, connectors: list[Connector]) -> None:
    known = set(conn.scalars(select(platforms.c.slug)))
    for connector in connectors:
        if connector.slug in known:
            conn.execute(
                update(platforms)
                .where(platforms.c.slug == connector.slug)
                .values(name=connector.name)
            )
        else:
            conn.execute(
                insert(platforms).values(
                    slug=connector.slug,
                    name=connector.name,
                    enabled=True,
                    state="unknown",
                )
            )
            known.add(connector.slug)


def valid(offer: DiscoveredOffer) -> bool:
    return (
        all(
            isinstance(value, str) and value.strip()
            for value in (offer.external_id, offer.title, offer.url)
        )
        and offer.kind in KINDS
        and offer.ownership in OWNERSHIPS
    )


def upsert_offers(
    conn, platform_id: int, found: list[DiscoveredOffer], seen_at: datetime
) -> int:
    """Insère ou met à jour les offres ; ne supprime jamais rien."""
    unique = {offer.external_id: offer for offer in found if valid(offer)}
    for offer in unique.values():
        values = {
            "title": offer.title,
            "kind": offer.kind,
            "ownership": offer.ownership,
            "license_platform": offer.license_platform,
            "url": offer.url,
            "image_url": offer.image_url,
            "starts_at": naive(offer.starts_at),
            "ends_at": naive(offer.ends_at),
            "last_seen_at": seen_at,
        }
        statement = sqlite_insert(offers).values(
            platform_id=platform_id,
            external_id=offer.external_id,
            first_seen_at=seen_at,
            **values,
        )
        conn.execute(
            statement.on_conflict_do_update(
                index_elements=["platform_id", "external_id"], set_=values
            )
        )
    return len(unique)


def last_ok_scans(conn) -> dict[str, datetime]:
    rows = conn.execute(
        select(scan_runs.c.connector, func.max(scan_runs.c.started_at))
        .where(scan_runs.c.status == "ok")
        .group_by(scan_runs.c.connector)
    )
    return {connector: started for connector, started in rows}


def offer_status(row, now: datetime, last_ok: datetime | None) -> str:
    if row.starts_at is not None and row.starts_at > now:
        return "upcoming"
    if row.ends_at is not None:
        return "expired" if row.ends_at <= now else "active"
    # Sans date de fin : expirée si absente du dernier scan réussi.
    if last_ok is not None and row.last_seen_at < last_ok:
        return "expired"
    return "active"


def load_offers(
    conn, now: datetime, platform: str | None = None, kind: str | None = None
) -> list[dict]:
    query = select(
        offers, platforms.c.slug.label("platform"), platforms.c.name.label("pname")
    ).join(platforms, platforms.c.id == offers.c.platform_id)
    if platform is not None:
        query = query.where(platforms.c.slug == platform)
    if kind is not None:
        query = query.where(offers.c.kind == kind)
    last_ok = last_ok_scans(conn)
    return [
        {
            "id": row.id,
            "platform": row.platform,
            "platform_name": row.pname,
            "external_id": row.external_id,
            "title": row.title,
            "kind": row.kind,
            "ownership": row.ownership,
            "license_platform": row.license_platform or row.platform,
            "url": row.url,
            "image_url": row.image_url,
            "starts_at": aware(row.starts_at),
            "ends_at": aware(row.ends_at),
            "first_seen_at": aware(row.first_seen_at),
            "last_seen_at": aware(row.last_seen_at),
            "status": offer_status(row, now, last_ok.get(row.platform)),
        }
        for row in conn.execute(query)
    ]


def scan_run(row) -> dict:
    return {
        "id": row.id,
        "connector": row.connector,
        "trigger": row.trigger,
        "started_at": aware(row.started_at),
        "finished_at": aware(row.finished_at),
        "status": row.status,
        "offers_found": row.offers_found,
        "message": row.message,
    }
