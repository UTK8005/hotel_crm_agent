"""
Health check endpoints.
"""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.database import get_session

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health_check():
    """Basic health check."""
    return {"status": "healthy"}


@router.get("/ready")
async def readiness_check(session: AsyncSession = Depends(get_session)):
    """
    Readiness check including database connectivity.
    """
    checks = {
        "database": False,
        "redis": False,
    }

    # Check database
    try:
        await session.execute("SELECT 1")
        checks["database"] = True
    except Exception:
        pass

    # Check Redis
    try:
        import redis.asyncio as redis
        from src.core.config import settings

        if settings.redis_url:
            r = redis.from_url(settings.redis_url)
            await r.ping()
            checks["redis"] = True
            await r.close()
    except Exception:
        pass

    all_healthy = all(checks.values())
    return {
        "status": "ready" if all_healthy else "degraded",
        "checks": checks,
    }


@router.get("/live")
async def liveness_check():
    """Liveness check for kubernetes."""
    return {"status": "alive"}
