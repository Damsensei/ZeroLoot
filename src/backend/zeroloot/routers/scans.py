from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select

from ..store import scan_run
from ..tables import scan_runs
from . import authenticated

router = APIRouter(prefix="/api/v1/scans", dependencies=[Depends(authenticated)])


@router.get("")
def list_scans(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    with request.app.state.db.connect() as conn:
        total = conn.scalar(select(func.count()).select_from(scan_runs))
        rows = conn.execute(
            select(scan_runs)
            .order_by(scan_runs.c.started_at.desc(), scan_runs.c.id.desc())
            .limit(limit)
            .offset(offset)
        )
        items = [scan_run(row) for row in rows]
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "running": request.app.state.scanner.running,
    }


@router.post("", status_code=202)
async def start_scan(request: Request):
    # Endpoint asynchrone : la tâche est créée dans la boucle du planificateur.
    if not request.app.state.scanner.start("manual"):
        raise HTTPException(409, "Un scan est déjà en cours")
    return {"status": "started"}
