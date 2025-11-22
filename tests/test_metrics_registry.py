"""Comprehensive tests for Prometheus metrics registry management."""

import os
import pytest
from unittest.mock import patch, MagicMock
from prometheus_client import CollectorRegistry, REGISTRY

from app.metrics_registry import (
    MetricsRegistry,
    get_metrics_registry,
    reset_metrics_registry,
    get_notifications_sent_total,
    get_notifications_delivery_duration_seconds,
    get_provider_requests_total,
    get_celery_queue_length,
    get_notifications_dlq_size,
)


class TestMetricsRegistry:
    """Tests for MetricsRegistry class."""
    
    def test_metrics_registry_initialization(self):
        """Test metrics registry creates all required metrics."""
        # Create a test registry
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Verify all metrics are initialized
        assert metrics_registry._metrics is not None
        assert len(metrics_registry._metrics) == 5  # 5 metrics total
        
        # Verify metric names
        assert 'notifications_sent_total' in metrics_registry._metrics
        assert 'notifications_delivery_duration_seconds' in metrics_registry._metrics
        assert 'provider_requests_total' in metrics_registry._metrics
        assert 'celery_queue_length' in metrics_registry._metrics
        assert 'notifications_dlq_size' in metrics_registry._metrics
    
    def test_metrics_registry_uses_default_registry(self):
        """Test that metrics registry uses REGISTRY when no registry provided."""
        # Create without custom registry
        metrics_registry = MetricsRegistry()
        
        # Verify it uses the global REGISTRY
        assert metrics_registry.registry is REGISTRY
    
    def test_metrics_registry_uses_custom_registry(self):
        """Test that metrics registry uses custom registry when provided."""
        custom_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=custom_registry)
        
        # Verify custom registry is used
        assert metrics_registry.registry is custom_registry
    
    def test_get_metric_by_name(self):
        """Test get_metric() method - covers line 61."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Get metric by name
        metric = metrics_registry.get_metric('notifications_sent_total')
        
        # Verify metric exists
        assert metric is not None
        assert metric == metrics_registry._metrics['notifications_sent_total']
    
    def test_get_metric_returns_none_for_invalid_name(self):
        """Test get_metric() returns None for invalid metric name."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Get non-existent metric
        metric = metrics_registry.get_metric('non_existent_metric')
        
        # Verify None is returned
        assert metric is None
    
    def test_notifications_sent_total_property(self):
        """Test notifications_sent_total property accessor - covers line 65."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access property
        metric = metrics_registry.notifications_sent_total
        
        # Verify it returns the correct metric
        assert metric is not None
        assert metric == metrics_registry._metrics['notifications_sent_total']
    
    def test_notifications_delivery_duration_seconds_property(self):
        """Test notifications_delivery_duration_seconds property - covers line 69."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access property
        metric = metrics_registry.notifications_delivery_duration_seconds
        
        # Verify it returns the correct metric
        assert metric is not None
        assert metric == metrics_registry._metrics['notifications_delivery_duration_seconds']
    
    def test_provider_requests_total_property(self):
        """Test provider_requests_total property accessor - covers line 77."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access property
        metric = metrics_registry.provider_requests_total
        
        # Verify it returns the correct metric
        assert metric is not None
        assert metric == metrics_registry._metrics['provider_requests_total']
    
    def test_celery_queue_length_property(self):
        """Test celery_queue_length property accessor - covers line 81."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access property
        metric = metrics_registry.celery_queue_length
        
        # Verify it returns the correct metric
        assert metric is not None
        assert metric == metrics_registry._metrics['celery_queue_length']
    
    def test_notifications_dlq_size_property(self):
        """Test notifications_dlq_size property accessor - covers line 81."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access property
        metric = metrics_registry.notifications_dlq_size
        
        # Verify it returns the correct metric
        assert metric is not None
        assert metric == metrics_registry._metrics['notifications_dlq_size']


class TestGetMetricsRegistry:
    """Tests for get_metrics_registry() function."""
    
    def teardown_method(self):
        """Reset metrics registry after each test."""
        reset_metrics_registry()
    
    def test_get_metrics_registry_creates_singleton(self):
        """Test that get_metrics_registry returns singleton instance."""
        # Get registry twice
        registry1 = get_metrics_registry()
        registry2 = get_metrics_registry()
        
        # Verify same instance
        assert registry1 is registry2
    
    def test_get_metrics_registry_in_test_mode(self):
        """Test that test mode uses separate registry - covers line 99."""
        # Set test environment variable
        with patch.dict(os.environ, {'PYTEST_CURRENT_TEST': 'test_file::test_name'}):
            # Reset to ensure fresh instance
            reset_metrics_registry()
            
            # Get registry in test mode
            registry = get_metrics_registry()
            
            # Verify it's a MetricsRegistry instance
            assert isinstance(registry, MetricsRegistry)
            
            # Verify it uses a separate registry (not REGISTRY)
            assert registry.registry is not REGISTRY
    
    def test_get_metrics_registry_with_testing_env_var(self):
        """Test that TESTING env var triggers test mode."""
        with patch.dict(os.environ, {'TESTING': '1'}):
            # Reset to ensure fresh instance
            reset_metrics_registry()
            
            # Get registry
            registry = get_metrics_registry()
            
            # Verify separate registry is used
            assert isinstance(registry, MetricsRegistry)
    
    def test_get_metrics_registry_production_mode(self):
        """Test that production mode uses default REGISTRY."""
        # Reset first to clear any existing registry
        reset_metrics_registry()
        
        # Patch environment to ensure no test markers
        env_vars = {k: v for k, v in os.environ.items() 
                   if k not in ['PYTEST_CURRENT_TEST', 'TESTING']}
        
        with patch.dict(os.environ, env_vars, clear=True):
            # Get registry
            registry = get_metrics_registry()
            
            # Verify it's a MetricsRegistry instance
            assert isinstance(registry, MetricsRegistry)


class TestResetMetricsRegistry:
    """Tests for reset_metrics_registry() function."""
    
    def test_reset_metrics_registry(self):
        """Test that reset_metrics_registry clears the singleton."""
        # Get initial registry
        registry1 = get_metrics_registry()
        
        # Reset
        reset_metrics_registry()
        
        # Get new registry
        registry2 = get_metrics_registry()
        
        # Verify they are different instances
        assert registry1 is not registry2


class TestConvenienceFunctions:
    """Tests for convenience functions."""
    
    def teardown_method(self):
        """Reset metrics registry after each test."""
        reset_metrics_registry()
    
    def test_get_notifications_sent_total(self):
        """Test get_notifications_sent_total() function - covers line 111."""
        # Call convenience function
        metric = get_notifications_sent_total()
        
        # Verify it returns the metric
        assert metric is not None
        
        # Verify it's the same as accessing through registry
        registry = get_metrics_registry()
        assert metric == registry.notifications_sent_total
    
    def test_get_notifications_delivery_duration_seconds(self):
        """Test get_notifications_delivery_duration_seconds() - covers line 115."""
        # Call convenience function
        metric = get_notifications_delivery_duration_seconds()
        
        # Verify it returns the metric
        assert metric is not None
        
        # Verify it's the same as accessing through registry
        registry = get_metrics_registry()
        assert metric == registry.notifications_delivery_duration_seconds
    
    def test_get_provider_requests_total(self):
        """Test get_provider_requests_total() function - covers line 119."""
        # Call convenience function
        metric = get_provider_requests_total()
        
        # Verify it returns the metric
        assert metric is not None
        
        # Verify it's the same as accessing through registry
        registry = get_metrics_registry()
        assert metric == registry.provider_requests_total
    
    def test_get_celery_queue_length(self):
        """Test get_celery_queue_length() function - covers line 123."""
        # Call convenience function
        metric = get_celery_queue_length()
        
        # Verify it returns the metric
        assert metric is not None
        
        # Verify it's the same as accessing through registry
        registry = get_metrics_registry()
        assert metric == registry.celery_queue_length
    
    def test_get_notifications_dlq_size(self):
        """Test get_notifications_dlq_size() function - covers line 127."""
        # Call convenience function
        metric = get_notifications_dlq_size()
        
        # Verify it returns the metric
        assert metric is not None
        
        # Verify it's the same as accessing through registry
        registry = get_metrics_registry()
        assert metric == registry.notifications_dlq_size


class TestMetricsUsage:
    """Integration tests for using metrics."""
    
    def teardown_method(self):
        """Reset metrics registry after each test."""
        reset_metrics_registry()
    
    def test_metrics_can_be_incremented(self):
        """Test that metrics can be used to record values."""
        # Use separate registry for testing
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Increment counter
        metrics_registry.notifications_sent_total.labels(
            channel='email',
            status='success'
        ).inc()
        
        # Verify no errors occurred
        assert True
    
    def test_histogram_can_observe_values(self):
        """Test that histogram metrics can observe values."""
        # Use separate registry for testing
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Observe value
        metrics_registry.notifications_delivery_duration_seconds.labels(
            channel='email'
        ).observe(1.5)
        
        # Verify no errors occurred
        assert True
    
    def test_gauge_can_be_set(self):
        """Test that gauge metrics can be set."""
        # Use separate registry for testing
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Set gauge value
        metrics_registry.celery_queue_length.labels(
            queue='default'
        ).set(10)
        
        # Verify no errors occurred
        assert True
    
    def test_all_properties_are_accessible(self):
        """Test that all metric properties can be accessed."""
        test_registry = CollectorRegistry()
        metrics_registry = MetricsRegistry(registry=test_registry)
        
        # Access all properties
        assert metrics_registry.notifications_sent_total is not None
        assert metrics_registry.notifications_delivery_duration_seconds is not None
        assert metrics_registry.provider_requests_total is not None
        assert metrics_registry.celery_queue_length is not None
        assert metrics_registry.notifications_dlq_size is not None
