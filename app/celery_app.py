"""Celery application configuration."""

from celery import Celery
from celery.schedules import crontab
from app.config import settings

# Create Celery app
celery_app = Celery(
    "notification_service",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.tasks.email_tasks",
        "app.tasks.push_tasks",
        "app.tasks.event_consumer_tasks",
        "app.tasks.dlq_monitoring_tasks",
        "app.tasks.metrics_tasks",
        "app.tasks.cleanup_tasks"
    ]
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes
    task_soft_time_limit=240,  # 4 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
    result_expires=3600,  # 1 hour
    task_acks_late=True,
    task_reject_on_worker_lost=True,
)

# Priority-based queue configuration
# Workers should be configured to process queues in this order:
# celery -A app.celery_app worker -Q notifications.high,notifications.default,notifications.low
celery_app.conf.task_routes = {
    # Email tasks - routed based on priority parameter
    "app.tasks.email_tasks.send_email_task": {
        "queue": "notifications.default"  # Default, can be overridden
    },
    # Push tasks - routed based on priority parameter
    "app.tasks.push_tasks.send_push_task": {
        "queue": "notifications.default"  # Default, can be overridden
    },
}

# Priority configuration for queues
# High priority: 9 (OTP, SOS, critical alerts)
# Default priority: 5 (standard notifications)
# Low priority: 1 (bulk/marketing emails)
celery_app.conf.task_default_priority = 5

# Queue priority settings
celery_app.conf.broker_transport_options = {
    "priority_steps": [1, 5, 9],  # Define priority levels
    "queue_order_strategy": "priority",  # Process by priority
}


def route_task_by_priority(task_name: str, priority: str = "default") -> dict:
    """
    Route task to appropriate queue based on priority.
    
    Args:
        task_name: Name of the task
        priority: Priority level (high, default, low)
    
    Returns:
        Dict with queue and priority configuration
        
    Requirements: 26.1, 26.2, 26.3, 26.4, 26.5
    """
    priority_map = {
        "high": {"queue": "notifications.high", "priority": 9},
        "default": {"queue": "notifications.default", "priority": 5},
        "low": {"queue": "notifications.low", "priority": 1},
    }
    
    return priority_map.get(priority, priority_map["default"])


# Celery Beat schedule for periodic tasks
celery_app.conf.beat_schedule = {
    # Monitor DLQ size every 5 minutes
    "monitor-dlq-size": {
        "task": "app.tasks.dlq_monitoring_tasks.monitor_dlq_size",
        "schedule": 300.0,  # 5 minutes in seconds
        "options": {
            "expires": 240.0,  # Task expires after 4 minutes if not executed
        }
    },
    # Clean up old DLQ messages daily at 2 AM
    "cleanup-old-dlq-messages": {
        "task": "app.tasks.dlq_monitoring_tasks.cleanup_old_dlq_messages",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
        "options": {
            "expires": 3600.0,  # Task expires after 1 hour if not executed
        }
    },
    # Clean up old delivery logs daily at 2 AM
    "cleanup-old-delivery-logs": {
        "task": "app.tasks.cleanup_tasks.cleanup_old_delivery_logs",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
        "options": {
            "expires": 3600.0,  # Task expires after 1 hour if not executed
        }
    },
    # Update metrics every minute
    "update-metrics": {
        "task": "app.tasks.metrics_tasks.update_metrics",
        "schedule": 60.0,  # 1 minute in seconds
        "options": {
            "expires": 50.0,  # Task expires after 50 seconds if not executed
        }
    },
}
