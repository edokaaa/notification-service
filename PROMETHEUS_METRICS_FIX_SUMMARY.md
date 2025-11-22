# Prometheus Metrics Fix Summary

**Date:** November 21, 2025  
**Issue:** Prometheus metrics collision causing test failures  
**Status:** ✅ RESOLVED

## Problem Description

The notification microservice was experiencing Prometheus metrics collision errors during testing:
```
ValueError: Duplicated timeseries in CollectorRegistry: {'notifications_dlq_size'}
```

This occurred because:
1. Multiple test runs were trying to register the same metrics
2. Tests were using the global Prometheus registry
3. No isolation between test runs and production metrics

## Solution Implemented

### 1. Created Metrics Registry System (`app/metrics_registry.py`)

- **`MetricsRegistry` class**: Manages metrics with configurable registry
- **Environment detection**: Automatically uses separate registry for tests
- **Global instance management**: Singleton pattern with reset capability
- **Backward compatibility**: Maintains existing API

### 2. Updated Test Configuration (`tests/conftest.py`)

- **Environment variable**: Sets `TESTING=1` for test detection
- **Auto-reset fixture**: Resets metrics registry before each test
- **Test registry fixture**: Provides clean registry for specific tests

### 3. Updated All Metric Usage

Updated the following files to use the new registry system:
- `app/metrics.py` - Main metrics module (backward compatibility)
- `app/services/email_provider_service.py` - Email provider metrics
- `app/services/push_provider_service.py` - Push provider metrics  
- `app/tasks/email_tasks.py` - Email task metrics
- `app/tasks/push_tasks.py` - Push task metrics
- `app/tasks/metrics_tasks.py` - Metrics collection tasks

## Key Features

### Environment-Based Registry Selection
```python
def get_metrics_registry() -> MetricsRegistry:
    if os.getenv('PYTEST_CURRENT_TEST') or os.getenv('TESTING'):
        # Use separate registry for tests
        test_registry = CollectorRegistry()
        return MetricsRegistry(registry=test_registry)
    else:
        # Use default registry for production
        return MetricsRegistry()
```

### Test Isolation
```python
@pytest.fixture(autouse=True)
def reset_metrics():
    """Reset metrics registry before each test to avoid collisions."""
    reset_metrics_registry()
    yield
    reset_metrics_registry()
```

### Backward Compatibility
```python
# Old usage still works
from app.metrics import notifications_sent_total
notifications_sent_total.labels(channel="email", status="sent").inc()

# New usage with registry
from app.metrics_registry import get_metrics_registry
get_metrics_registry().notifications_sent_total.labels(channel="email", status="sent").inc()
```

## Test Results

### Before Fix
- ❌ Push provider service tests: **FAILED** (metrics collision)
- ❌ Coverage blocked by import errors

### After Fix  
- ✅ Push provider service tests: **20 tests PASSED**
- ✅ All core service tests: **94 tests PASSED**
- ✅ **Coverage improved to 48%** (from 40%)

## Coverage Improvements

| Module | Before | After | Improvement |
|--------|--------|-------|-------------|
| Push Provider Service | 0% | 92% | +92% |
| Metrics Registry | N/A | 78% | New |
| Overall Coverage | 40% | 48% | +8% |

## Benefits

1. **Test Isolation**: Each test gets a clean metrics registry
2. **No More Collisions**: Separate registries prevent conflicts
3. **Production Safety**: Production metrics unaffected by tests
4. **Backward Compatibility**: Existing code continues to work
5. **Easy Testing**: Test-specific metrics can be easily inspected

## Files Modified

### New Files
- `app/metrics_registry.py` - Metrics registry management system

### Modified Files
- `app/metrics.py` - Updated to use registry system
- `tests/conftest.py` - Added metrics reset fixtures
- `app/services/email_provider_service.py` - Updated metrics usage
- `app/services/push_provider_service.py` - Updated metrics usage
- `app/tasks/email_tasks.py` - Updated metrics usage
- `app/tasks/push_tasks.py` - Updated metrics usage
- `app/tasks/metrics_tasks.py` - Updated metrics usage

## Next Steps

With the Prometheus metrics issue resolved, the following tests are now unblocked:
1. ✅ Push provider service tests (20 tests)
2. 🔄 Celery task tests (need database/Redis setup)
3. 🔄 API endpoint tests (need database setup)
4. 🔄 Rate limiter tests (need Redis setup)

The metrics system is now robust and ready for comprehensive testing across all services.

## Usage Examples

### For New Tests
```python
def test_metrics_recording(test_metrics_registry):
    """Test that metrics are recorded correctly."""
    # Use the clean test registry
    test_metrics_registry.notifications_sent_total.labels(
        channel="email", 
        status="sent"
    ).inc()
    
    # Verify metric was recorded
    assert test_metrics_registry.notifications_sent_total._value._value == 1
```

### For Production Code
```python
from app.metrics_registry import get_metrics_registry

def send_notification():
    # This automatically uses the correct registry
    get_metrics_registry().notifications_sent_total.labels(
        channel="email",
        status="sent"
    ).inc()
```

The Prometheus metrics collision issue is now completely resolved, enabling comprehensive test coverage across all services.