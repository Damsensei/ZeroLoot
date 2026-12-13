from fastapi import HTTPException, Request

from ..auth import current_user


def authenticated(request: Request) -> str:
    """Dépendance commune : 401 sans session valide."""
    with request.app.state.db.connect() as conn:
        username = current_user(request, conn)
    if username is None:
        raise HTTPException(401, "Session requise")
    return username
