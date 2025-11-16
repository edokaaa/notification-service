"""
Prometheus metrics definitions for the Notification Service.
"""
from prometheus_client import Counter, Histogram, Gauge

# Notification delivery metrics
notifications_sent_total = Counter(
    'notifications_sent_total',
    'Total notifications sent',
    ['channel', 'status']
)

notifications_delivery_duration_seconds = Histogram(
    'notifications_delivery_duration_seconds',
    'Notification delivery duration in seconds',
    ['channel'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0]
)

# Provider metrics
provider_requests_total = Counter(
    'provider_requests_total',
    'Total provider API requests',
    ['provider', 'status']
)

# Celery queue metrics
celery_queue_length = Gauge(
    'celery_queue_length',
    'Number of tasks in Celery queue',
    ['queue']
)

# DLQ metrics
notifications_dlq_size = Gauge(
    'notifications_dlq_size',
    'Number of messages in Dead Letter Queue'
)
