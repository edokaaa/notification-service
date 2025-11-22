"""
Prometheus metrics registry management for the Notification Service.
Supports separate registries for production and testing.
"""
import os
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, REGISTRY


class MetricsRegistry:
    """Manages Prometheus metrics with configurable registry."""
    
    def __init__(self, registry=None):
        """Initialize metrics with optional custom registry."""
        self.registry = registry or REGISTRY
        self._metrics = {}
        self._initialize_metrics()
    
    def _initialize_metrics(self):
        """Initialize all metrics with the configured registry."""
        # Notification delivery metrics
        self._metrics['notifications_sent_total'] = Counter(
            'notifications_sent_total',
            'Total notifications sent',
            ['channel', 'status'],
            registry=self.registry
        )

        self._metrics['notifications_delivery_duration_seconds'] = Histogram(
            'notifications_delivery_duration_seconds',
            'Notification delivery duration in seconds',
            ['channel'],
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0],
            registry=self.registry
        )

        # Provider metrics
        self._metrics['provider_requests_total'] = Counter(
            'provider_requests_total',
            'Total provider API requests',
            ['provider', 'status'],
            registry=self.registry
        )

        # Celery queue metrics
        self._metrics['celery_queue_length'] = Gauge(
            'celery_queue_length',
            'Number of tasks in Celery queue',
            ['queue'],
            registry=self.registry
        )

        # DLQ metrics
        self._metrics['notifications_dlq_size'] = Gauge(
            'notifications_dlq_size',
            'Number of messages in Dead Letter Queue',
            registry=self.registry
        )
    
    def get_metric(self, name: str):
        """Get a metric by name."""
        return self._metrics.get(name)
    
    @property
    def notifications_sent_total(self):
        return self._metrics['notifications_sent_total']
    
    @property
    def notifications_delivery_duration_seconds(self):
        return self._metrics['notifications_delivery_duration_seconds']
    
    @property
    def provider_requests_total(self):
        return self._metrics['provider_requests_total']
    
    @property
    def celery_queue_length(self):
        return self._metrics['celery_queue_length']
    
    @property
    def notifications_dlq_size(self):
        return self._metrics['notifications_dlq_size']


# Global metrics registry instance
_metrics_registry = None


def get_metrics_registry() -> MetricsRegistry:
    """Get the global metrics registry instance."""
    global _metrics_registry
    if _metrics_registry is None:
        # Check if we're in test mode
        if os.getenv('PYTEST_CURRENT_TEST') or os.getenv('TESTING'):
            # Use a separate registry for tests
            test_registry = CollectorRegistry()
            _metrics_registry = MetricsRegistry(registry=test_registry)
        else:
            # Use default registry for production
            _metrics_registry = MetricsRegistry()
    return _metrics_registry


def reset_metrics_registry():
    """Reset the global metrics registry. Used for testing."""
    global _metrics_registry
    _metrics_registry = None


# Convenience functions for backward compatibility
def get_notifications_sent_total():
    return get_metrics_registry().notifications_sent_total


def get_notifications_delivery_duration_seconds():
    return get_metrics_registry().notifications_delivery_duration_seconds


def get_provider_requests_total():
    return get_metrics_registry().provider_requests_total


def get_celery_queue_length():
    return get_metrics_registry().celery_queue_length


def get_notifications_dlq_size():
    return get_metrics_registry().notifications_dlq_size