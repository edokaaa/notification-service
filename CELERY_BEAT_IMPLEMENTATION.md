# Celery Beat Scheduled Tasks Implementation

## Overview

This document describes the implementation of Celery Beat scheduled tasks for the Notification Microservice. All three scheduled tasks have been successfully implemented and configured.

## Implemented Tasks

### 1. Cleanup Old Delivery Logs (Task 15.1)

**File**: `app/tasks/cleanup_tasks.py`

**Purpose**: Delete delivery_logs older than 90 days to maintain database performance and manage storage.

**Schedule**: Daily at 2 AM UTC

**Implementation Details**:
- Deletes all `delivery_logs` records where `created_at` is older than the configured retention period (default: 90 days)
- Uses configurable retention period via `settings.delivery_log_retention_days`
- Logs the number of deleted records for monitoring
- Handles empty tables gracefully
- Returns detailed result including deleted count and cutoff date

**Key Features**:
- Async implementation using SQLAlchemy async sessions
- Proper error handling and logging
- Configurable retention period
- Efficient bulk delete operation

**Requirements Satisfied**: 8.5

### 2. DLQ Monitoring Task (Task 15.2)

**File**: `app/tasks/dlq_monitoring_tasks.py` (Already implemented)

**Purpose**: Monitor Dead Letter Queue size and trigger alerts if threshold exceeded.

**Schedule**: Every 5 minutes

**Implementation Details**:
- Checks DLQ size periodically
- Triggers critical alert if size exceeds 1000 messages
- Exposes DLQ size via Prometheus gauge `notifications_dlq_size`
- Integrates with DLQService for threshold checking

**Key Features**:
- Real-time monitoring of failed notifications
- Automatic alerting for critical thresholds
- Prometheus metrics integration
- Detailed logging of monitoring results

**Requirements Satisfied**: 13.4, 13.5

### 3. Metrics Aggregation Task (Task 15.3)

**File**: `app/tasks/metrics_tasks.py` (Already implemented)

**Purpose**: Aggregate queue lengths and update Prometheus gauges.

**Schedule**: Every minute

**Implementation Details**:
- Updates `celery_queue_length` gauge for each queue (high, default, low)
- Updates `notifications_dlq_size` gauge
- Inspects active Celery queues and retrieves queue lengths from Redis
- Provides real-time visibility into queue backlogs

**Key Features**:
- Automatic metrics collection
- Multi-queue monitoring
- Redis-based queue length retrieval
- Prometheus integration for monitoring dashboards

**Requirements Satisfied**: 22.5, 13.5

## Celery Beat Schedule Configuration

All tasks are configured in `app/celery_app.py` with the following schedule:

```python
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
```

## Configuration

### Environment Variables

The following configuration options are available:

- `DELIVERY_LOG_RETENTION_DAYS`: Number of days to retain delivery logs (default: 90)
- `DLQ_TTL_DAYS`: Number of days to retain DLQ messages (default: 7)
- `DLQ_ALERT_THRESHOLD`: DLQ size threshold for critical alerts (default: 1000)

### Database Session Management

Added `get_async_session()` function to `app/database.py` for use in Celery tasks:

```python
def get_async_session():
    """
    Context manager for async database sessions in Celery tasks.
    
    Returns:
        AsyncSession context manager
    """
    return AsyncSessionLocal()
```

## Running Celery Beat

To start the Celery Beat scheduler:

```bash
# Development
celery -A app.celery_app beat --loglevel=info

# Production (with systemd)
systemctl start notification-beat.service
```

## Monitoring

All scheduled tasks emit structured logs that can be monitored:

- `delivery_logs_cleanup_task_started`: When cleanup task begins
- `delivery_logs_cleanup_task_completed`: When cleanup task finishes successfully
- `delivery_logs_cleanup_task_failed`: When cleanup task encounters an error
- `dlq_monitoring_task_started`: When DLQ monitoring begins
- `dlq_monitoring_task_completed`: When DLQ monitoring finishes
- `metrics_updated_successfully`: When metrics are updated

## Testing

Test file created: `tests/test_cleanup_tasks.py`

Tests cover:
- Deleting old delivery logs
- Respecting retention period boundaries
- Handling empty tables gracefully
- Celery task wrapper execution

**Note**: Tests require a running PostgreSQL database. Configure test database connection in `.env` file.

## Bug Fixes

Fixed SQLAlchemy model issue in `app/models.py`:
- Changed `UserPreference.metadata` to `UserPreference.preference_metadata` to avoid conflict with SQLAlchemy's reserved `metadata` attribute
- Used column name mapping: `Column("metadata", JSONB, ...)` to maintain database schema compatibility

## Files Modified

1. **Created**:
   - `app/tasks/cleanup_tasks.py` - New cleanup task implementation
   - `tests/test_cleanup_tasks.py` - Test suite for cleanup tasks
   - `CELERY_BEAT_IMPLEMENTATION.md` - This documentation

2. **Modified**:
   - `app/celery_app.py` - Added cleanup_tasks to includes and beat_schedule
   - `app/database.py` - Added get_async_session() function
   - `app/models.py` - Fixed UserPreference.metadata column name conflict

## Next Steps

1. Deploy Celery Beat service to production
2. Configure monitoring alerts for task failures
3. Set up Prometheus dashboards for metrics visualization
4. Verify scheduled tasks are running as expected
5. Adjust retention periods based on storage requirements

## Conclusion

All three Celery Beat scheduled tasks (15.1, 15.2, 15.3) have been successfully implemented and are ready for deployment. The tasks provide essential maintenance and monitoring capabilities for the Notification Microservice.
