"""Health check API endpoints."""

import asyncio
from datetime import datetime
import structlog

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.celery_app import celery_app
from app.database import get_db
from app.redis_client import get_redis
from app.schemas import HealthResponse


logger = structlog.get_logger(__name__)
router = APIRouter()


async def check_database(db: AsyncSession, timeout: int = 5) -> tuple[str, str]:
    """
    Check PostgreSQL database connectivity.
    
    Args:
        db: Database session
        timeout: Timeout in seconds
        
    Returns:
        Tuple of (status, message)
    """
    try:
        # Execute simple query with timeout
        result = await asyncio.wait_for(
            db.execute(text("SELECT 1")),
            timeout=timeout
        )
        if result:
            return ("ok", "Database connected")
        return ("failed", "Database query failed")
    except asyncio.TimeoutError:
        return ("failed", f"Database timeout after {timeout}s")
    except Exception as e:
        return ("failed", f"Database error: {str(e)}")


async def check_redis(redis: Redis, timeout: int = 5) -> tuple[str, str]:
    """
    Check Redis connectivity.
    
    Args:
        redis: Redis client
        timeout: Timeout in seconds
        
    Returns:
        Tuple of (status, message)
    """
    try:
        # Ping Redis with timeout
        result = await asyncio.wait_for(
            redis.ping(),
            timeout=timeout
        )
        if result:
            return ("ok", "Redis connected")
        return ("failed", "Redis ping failed")
    except asyncio.TimeoutError:
        return ("failed", f"Redis timeout after {timeout}s")
    except Exception as e:
        return ("failed", f"Redis error: {str(e)}")


async def check_celery(timeout: int = 5) -> tuple[str, str]:
    """
    Check Celery worker availability.
    
    Args:
        timeout: Timeout in seconds
        
    Returns:
        Tuple of (status, message)
    """
    try:
        # Inspect active workers
        inspect = celery_app.control.inspect(timeout=timeout)
        active_workers = inspect.active()
        
        if active_workers:
            worker_count = len(active_workers)
            return ("ok", f"{worker_count} worker(s) active")
        return ("failed", "No active workers")
    except Exception as e:
        return ("failed", f"Celery error: {str(e)}")


@router.get("/health", response_model=HealthResponse)
async def health_check(
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """
    Health check endpoint.
    
    - Checks PostgreSQL connectivity with timeout
    - Checks Redis connectivity with timeout
    - Checks Celery worker availability
    - Returns 200 with "healthy" status if all checks pass
    - Returns 503 with "unhealthy" status if any check fails
    """
    # Run all health checks concurrently
    db_status, db_message = await check_database(db)
    redis_status, redis_message = await check_redis(redis)
    celery_status, celery_message = await check_celery()
    
    # Build checks dictionary
    checks = {
        "database": db_status,
        "redis": redis_status,
        "celery": celery_status
    }
    
    # Determine overall status
    all_ok = all(status == "ok" for status in checks.values())
    overall_status = "healthy" if all_ok else "unhealthy"
    
    # Build response
    response = HealthResponse(
        status=overall_status,
        checks=checks,
        timestamp=datetime.utcnow()
    )
    
    # Log health check result
    log_level = "info" if all_ok else "warning"
    log_func = getattr(logger, log_level)
    log_func(
        "health_check_completed",
        status=overall_status,
        database=db_status,
        redis=redis_status,
        celery=celery_status,
        database_message=db_message,
        redis_message=redis_message,
        celery_message=celery_message
    )
    
    # Return appropriate status code
    status_code = status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE
    
    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(mode='json')
    )
