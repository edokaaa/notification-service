"""Celery tasks for metrics aggregation and monitoring."""

import asyncio
import structlog

from app.celery_app import celery_app
from app.services.dlq_service import DLQService
from app.metrics_registry import get_metrics_registry


logger = structlog.get_logger(__name__)


@celery_app.task(name="app.tasks.metrics_tasks.update_metrics")
def update_metrics() -> None:
    """
    Update Prometheus metrics periodically.
    
    This task:
    - Updates celery_queue_length gauge for each queue
    - Updates notifications_dlq_size gauge
    
    Scheduled to run every minute via Celery Beat.
    
    Requirements: 22.5, 13.5
    """
    logger.debug("updating_metrics")
    
    try:
        # Update DLQ size metric
        dlq_service = DLQService()
        dlq_size = asyncio.run(dlq_service.get_dlq_size())
        get_metrics_registry().notifications_dlq_size.set(dlq_size)
        
        logger.debug(
            "dlq_size_metric_updated",
            dlq_size=dlq_size
        )
        
        # Update Celery queue length metrics
        # Get queue lengths from Celery
        from app.celery_app import celery_app as app
        
        # Inspect active queues
        inspect = app.control.inspect()
        active_queues = inspect.active_queues()
        
        if active_queues:
            # Get queue lengths for each worker
            for worker, queues in active_queues.items():
                for queue_info in queues:
                    queue_name = queue_info.get('name', 'unknown')
                    
                    # Get queue length from Redis
                    # Queue names in Redis are in format: celery (default) or queue_name
                    try:
                        from app.redis_client import get_redis_client
                        redis_client = asyncio.run(get_redis_client())
                        
                        # Celery uses Redis lists for queues
                        queue_key = queue_name if queue_name != 'celery' else 'celery'
                        queue_length = asyncio.run(redis_client.llen(queue_key))
                        
                        get_metrics_registry().celery_queue_length.labels(queue=queue_name).set(queue_length)
                        
                        logger.debug(
                            "queue_length_metric_updated",
                            queue=queue_name,
                            length=queue_length
                        )
                    except Exception as exc:
                        logger.error(
                            "failed_to_get_queue_length",
                            queue=queue_name,
                            error=str(exc)
                        )
        
        logger.info("metrics_updated_successfully")
        
    except Exception as exc:
        logger.error(
            "metrics_update_failed",
            error=str(exc),
            error_type=type(exc).__name__
        )
