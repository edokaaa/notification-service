"""Celery Beat scheduled tasks for database cleanup operations."""

import asyncio
from datetime import datetime, timezone, timedelta
import structlog

from sqlalchemy import delete, select, func
from app.celery_app import celery_app
from app.database import get_async_session
from app.models import DeliveryLog
from app.config import settings


logger = structlog.get_logger(__name__)


@celery_app.task(
    name="app.tasks.cleanup_tasks.cleanup_old_delivery_logs",
    bind=False
)
def cleanup_old_delivery_logs() -> dict:
    """
    Delete delivery_logs older than 90 days.
    
    This task:
    - Deletes delivery_logs records older than 90 days
    - Runs daily at 2 AM via Celery Beat
    - Helps maintain database performance and manage storage
    
    Returns:
        dict: Cleanup result with count of deleted records
        
    Requirements: 8.5
    """
    logger.info(
        "delivery_logs_cleanup_task_started",
        task_name="cleanup_old_delivery_logs",
        timestamp=datetime.now(timezone.utc).isoformat()
    )
    
    try:
        # Run async cleanup
        result = asyncio.run(_cleanup_delivery_logs_async())
        
        logger.info(
            "delivery_logs_cleanup_task_completed",
            task_name="cleanup_old_delivery_logs",
            deleted_count=result["deleted_count"],
            cutoff_date=result["cutoff_date"]
        )
        
        return result
        
    except Exception as exc:
        logger.error(
            "delivery_logs_cleanup_task_failed",
            task_name="cleanup_old_delivery_logs",
            error=str(exc),
            error_type=type(exc).__name__
        )
        
        return {
            "success": False,
            "error": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


async def _cleanup_delivery_logs_async() -> dict:
    """
    Async implementation of delivery logs cleanup.
    
    Deletes all delivery_logs records where created_at is older than 90 days.
    
    Returns:
        dict: Cleanup result with deleted count and cutoff date
    """
    # Calculate cutoff date (90 days ago)
    retention_days = settings.delivery_log_retention_days
    cutoff_date = datetime.now(timezone.utc) - timedelta(days=retention_days)
    
    logger.info(
        "delivery_logs_cleanup_starting",
        cutoff_date=cutoff_date.isoformat(),
        retention_days=retention_days
    )
    
    try:
        async with get_async_session() as session:
            # Count records to be deleted (for logging)
            count_stmt = select(func.count()).select_from(DeliveryLog).where(
                DeliveryLog.created_at < cutoff_date
            )
            result = await session.execute(count_stmt)
            count_before = result.scalar()
            
            logger.info(
                "delivery_logs_to_delete",
                count=count_before,
                cutoff_date=cutoff_date.isoformat()
            )
            
            # Delete old records
            delete_stmt = delete(DeliveryLog).where(
                DeliveryLog.created_at < cutoff_date
            )
            result = await session.execute(delete_stmt)
            await session.commit()
            
            deleted_count = result.rowcount
            
            logger.info(
                "delivery_logs_deleted",
                deleted_count=deleted_count,
                cutoff_date=cutoff_date.isoformat()
            )
            
            return {
                "success": True,
                "deleted_count": deleted_count,
                "cutoff_date": cutoff_date.isoformat(),
                "retention_days": retention_days,
                "timestamp": datetime.now(timezone.utc).isoformat()
            }
            
    except Exception as exc:
        logger.error(
            "delivery_logs_cleanup_failed",
            error=str(exc),
            error_type=type(exc).__name__,
            cutoff_date=cutoff_date.isoformat()
        )
        raise
