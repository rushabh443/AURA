"""Health check route for the AURA FastAPI backend."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import APIRouter, Depends

from aura.api.dependencies import get_api_services
from aura.api.schemas import HealthResponse
from aura.config import settings
from aura.db.database import DatabaseError

router = APIRouter(tags=["health"])


def get_database_health_checker() -> Callable[[], bool]:
    services = get_api_services()
    return services.check_database


@router.get("/health", response_model=HealthResponse)
def health_check(
    check_db: Callable[[], bool] = Depends(get_database_health_checker),
) -> HealthResponse:
    """Return service readiness without exposing database credentials."""
    try:
        database_ok = bool(check_db())
    except DatabaseError:
        database_ok = False

    return HealthResponse(
        status="ok" if database_ok else "degraded",
        database_ok=database_ok,
        ollama_host=settings.ollama_host,
        default_model=settings.dev_model,
    )
