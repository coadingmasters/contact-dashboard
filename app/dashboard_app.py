from __future__ import annotations

import logging

from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from core.config import settings
from repositories.auth import ensure_auth_tables, ensure_initial_admin
from repositories.events import ensure_runtime_tables
from services.ai_assist import warm_ai_model_async
from routers.ai_assist import router as ai_assist_router
from routers.auth import router as auth_router
from routers.dashboard import router as dashboard_router
from routers.facets import router as facets_router
from routers.health import router as health_router
from routers.profile import router as profile_router
from routers.search import router as search_router
from routers.suggest import router as suggest_router


logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(title="Prospect Contact Dashboard", version="2.0")
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret,
        session_cookie=settings.session_cookie_name,
        same_site="lax",
        https_only=settings.session_https_only,
    )
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(dashboard_router)
    app.include_router(search_router)
    app.include_router(facets_router)
    app.include_router(profile_router)
    app.include_router(suggest_router)
    app.include_router(ai_assist_router)

    @app.on_event("startup")
    def startup() -> None:
        try:
            ensure_runtime_tables()
        except Exception:
            logger.exception("Failed to ensure runtime tables on startup")
        try:
            ensure_auth_tables()
            ensure_initial_admin()
        except Exception:
            logger.exception("Failed to ensure auth tables on startup")
        warm_ai_model_async()

    return app


app = create_app()
