"""Celery Beat scheduled tasks for DLQ monitoring."""

import asyncio
from datetime import datetime, timezone
import structlog

from app.celery_app import celery_app
from app.services.dlq_service import DLQService


logger = structlog.get_logger(__name__)


# Prometheus metrics for DLQ monitoring
try:
    from prometheus_client import Gauge
    
    # DLQ size gauge metric
    notifications_dlq_size = Gauge(
        'notifications_dlq_size',
        'Number of messages in Dead Letter Queue'
    )
    
    PROMETHEUS_AVAILABLE = True
except ImportError:
    PROMETHEUS_AVAILABLE = False
    logger.warning(
        "prometheus_client_not_available",
        message="Prometheus metrics will not be exposed. Install prometheus_client to enable."
    )


@celery_app.task(
    name="app.tasks.dlq_monitoring_tasks.monitor_dlq_size",
    bind=False
)
def monitor_dlq_size() -> dict:
    """
    Monitor DLQ size and trigger alerts if threshold exceeded.
    
    This task:
    - Checks DLQ size periodically
    - Triggers critical alert if size exceeds 1000 messages
    - Exposes DLQ size via Prometheus gauge
    
    This task should be scheduled to run every 5 minutes via Celery Beat.
    
    Returns:
        dict: Monitoring result with DLQ size and alert status
        
    Requirements: 13.4, 13.5
    """
    logger.info(
        "dlq_monitoring_task_started",
        task_name="monitor_dlq_size",
        timestamp=datetime.now(timezone.utc).isoformat()
    )
    
    try:
        # Run async DLQ monitoring
        result = asyncio.run(_monitor_dlq_async())
        
        logger.info(
            "dlq_monitoring_task_completed",
            task_name="monitor_dlq_size",
            dlq_size=result["dlq_size"],
            threshold_exceeded=result["threshold_exceeded"],
            alert_triggered=result["alert_triggered"]
        )
        
        return result
        
    except Exception as exc:
        logger.error(
            "dlq_monitoring_task_failed",
            task_name="monitor_dlq_size",
            error=str(exc),
            error_type=type(exc).__name__
        )
        
        return {
            "success": False,
            "error": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


async def _monitor_dlq_async() -> dict:
    """
    Async implementation of DLQ monitoring.
    
    Returns:
        dict: Monitoring result
    """
    dlq_service = DLQService()
    
    # Get current DLQ size
    dlq_size = await dlq_service.get_dlq_size()
    
    # Update Prometheus gauge if available
    if PROMETHEUS_AVAILABLE:
        notifications_dlq_size.set(dlq_size)
        logger.debug(
            "prometheus_gauge_updated",
            metric="notifications_dlq_size",
            value=dlq_size
        )
    
    # Check if threshold is exceeded
    threshold_exceeded, current_size = await dlq_service.check_dlq_threshold()
    
    # Trigger alert if threshold exceeded
    alert_triggered = False
    if threshold_exceeded:
        await dlq_service.trigger_critical_alert(current_size)
        alert_triggered = True
    
    return {
        "success": True,
        "dlq_size": dlq_size,
        "threshold_exceeded": threshold_exceeded,
        "alert_triggered": alert_triggered,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }


@celery_app.task(
    name="app.tasks.dlq_monitoring_tasks.cleanup_old_dlq_messages",
    bind=False
)
def cleanup_old_dlq_messages() -> dict:
    """
    Clean up old DLQ messages beyond retention period.
    
    This task trims the DLQ stream to maintain only messages within
    the configured TTL period (default 7 days).
    
    This task should be scheduled to run daily via Celery Beat.
    
    Returns:
        dict: Cleanup result
    """
    logger.info(
        "dlq_cleanup_task_started",
        task_name="cleanup_old_dlq_messages",
        timestamp=datetime.now(timezone.utc).isoformat()
    )
    
    try:
        result = asyncio.run(_cleanup_dlq_async())
        
        logger.info(
            "dlq_cleanup_task_completed",
            task_name="cleanup_old_dlq_messages",
            messages_before=result.get("messages_before"),
            messages_after=result.get("messages_after"),
            messages_removed=result.get("messages_removed")
        )
        
        return result
        
    except Exception as exc:
        logger.error(
            "dlq_cleanup_task_failed",
            task_name="cleanup_old_dlq_messages",
            error=str(exc),
            error_type=type(exc).__name__
        )
        
        return {
            "success": False,
            "error": str(exc),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }


async def _cleanup_dlq_async() -> dict:
    """
    Async implementation of DLQ cleanup.
    
    Returns:
        dict: Cleanup result
    """
    from app.redis_client import get_redis_client
    from app.config import settings
    
    redis_client = await get_redis_client()
    dlq_service = DLQService()
    
    # Get size before cleanup
    messages_before = await dlq_service.get_dlq_size()
    
    # Trim stream to keep only messages within TTL
    # Approximate max length based on TTL days
    max_length = settings.dlq_ttl_days * 1000  # Assuming ~1000 messages/day max
    
    await redis_client.xtrim(
        settings.dlq_stream_name,
        maxlen=max_length,
        approximate=True
    )
    
    # Get size after cleanup
    messages_after = await dlq_service.get_dlq_size()
    messages_removed = messages_before - messages_after
    
    logger.info(
        "dlq_cleanup_completed",
        messages_before=messages_before,
        messages_after=messages_after,
        messages_removed=messages_removed,
        max_length=max_length
    )
    
    return {
        "success": True,
        "messages_before": messages_before,
        "messages_after": messages_after,
        "messages_removed": messages_removed,
        "timestamp": datetime.now(timezone.utc).isoformat()
    }
