from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends

from repositories.events import log_profile_view
from services.auth import require_dashboard_user
from services.profile import get_profile


router = APIRouter()


@router.get("/dashboards/api/profile/{contact_id}")
def dashboard_profile(
    contact_id: int,
    background_tasks: BackgroundTasks,
    _user: dict[str, object] = Depends(require_dashboard_user),
) -> dict[str, object]:
    payload = get_profile(contact_id)
    if not payload.get("error"):
        background_tasks.add_task(log_profile_view, contact_id)
    return payload
