"""
Prometheus metrics definitions for the Notification Service.
Uses the metrics registry system for test isolation.
"""
from app.metrics_registry import (
    get_notifications_sent_total,
    get_notifications_delivery_duration_seconds,
    get_provider_requests_total,
    get_celery_queue_length,
    get_notifications_dlq_size
)

# Backward compatibility - these will use the appropriate registry
notifications_sent_total = get_notifications_sent_total()
notifications_delivery_duration_seconds = get_notifications_delivery_duration_seconds()
provider_requests_total = get_provider_requests_total()
celery_queue_length = get_celery_queue_length()
notifications_dlq_size = get_notifications_dlq_size()
