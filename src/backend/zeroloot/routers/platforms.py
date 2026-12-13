from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select

from ..store import aware, load_offers, scan_run
from ..tables import platforms, scan_runs
from . import authenticated

router = APIRouter(prefix="/api/v1/platforms", dependencies=[Depends(authenticated)])


@router.get("")
def list_platforms(request: Request):
    capabilities = {
        connector.slug: sorted(connector.capabilities)
        for connector in request.app.state.connectors
    }
    with request.app.state.db.connect() as conn:
        rows = conn.execute(select(platforms).order_by(platforms.c.id)).all()
        latest = select(func.max(scan_runs.c.id)).group_by(scan_runs.c.connector)
        runs = {
            run.connector: scan_run(run)
            for run in conn.execute(select(scan_runs).where(scan_runs.c.id.in_(latest)))
        }
        active: dict[str, int] = {}
        for offer in load_offers(conn, request.app.state.clock()):
            if offer["status"] == "active":
                active[offer["platform"]] = active.get(offer["platform"], 0) + 1
    return {
        "items": [
            {
                "slug": row.slug,
                "name": row.name,
                "enabled": bool(row.enabled),
                "capabilities": capabilities.get(row.slug, []),
                "state": row.state,
                "last_scan": runs.get(row.slug),
                "last_success_at": aware(row.last_success_at),
                "active_offers": active.get(row.slug, 0),
            }
            for row in rows
        ]
    }
