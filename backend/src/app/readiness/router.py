"""GET /health/ready — for an external uptime monitor (infra/README.md).
/health stays the cheap liveness check the deploy uses."""

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import get_session_factory
from app.readiness import service
from app.redis import redis_client

router = APIRouter(tags=["health"])


@router.get("/health/ready")
async def ready(
    response: Response,
    factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
) -> dict[str, object]:
    """200 when the database, Redis, the worker and telemetry storage are all
    working; 503 with the failing check otherwise. Always JSON: it opens its
    own database session, so a broken connection can't turn into a 500 when
    the request ends (QA 2026-11-28)."""
    result = await service.readiness(factory, redis_client)
    if result["status"] != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
