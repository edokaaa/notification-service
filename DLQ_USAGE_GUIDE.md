# Dead Letter Queue (DLQ) Usage Guide

## Overview
The DLQ system automatically captures failed notifications after all retry attempts are exhausted, providing visibility into delivery failures and enabling manual intervention when needed.

## Automatic DLQ Publishing

Failed notifications are automatically published to the DLQ when:
1. A notification fails after 3 retry attempts
2. A non-retryable error occurs (e.g., invalid template, 400 errors)
3. An unexpected error occurs after max retries

No manual intervention is required - the email and push tasks handle this automatically.

## DLQ Message Structure

Each DLQ message contains:
```json
{
  "notification_id": "550e8400-e29b-41d4-a716-446655440000",
  "user_id": "123e4567-e89b-12d3-a456-426614174000",
  "channel": "email",
  "template_id": "welcome_email",
  "data": "{\"name\": \"John Doe\", \"email\": \"john@example.com\"}",
  "error_code": "PROVIDER_ERROR",
  "error_message": "Mailjet API returned 500",
  "retry_history": "[{\"attempt\": 0, \"timestamp\": \"...\", \"success\": false}, ...]",
  "failed_at": "2025-11-16T10:12:00.000Z",
  "created_at": "2025-11-16T10:12:00.000Z"
}
```

## Monitoring DLQ

### Automated Monitoring
The system automatically monitors DLQ every 5 minutes:
- Checks DLQ size
- Updates Prometheus metric `notifications_dlq_size`
- Triggers critical alert if size > 1000 messages

### Manual Monitoring

#### Check DLQ Size
```python
from app.services.dlq_service import DLQService

dlq_service = DLQService()
size = await dlq_service.get_dlq_size()
print(f"Current DLQ size: {size}")
```

#### Check Threshold Status
```python
threshold_exceeded, current_size = await dlq_service.check_dlq_threshold()
if threshold_exceeded:
    print(f"WARNING: DLQ size ({current_size}) exceeds threshold!")
```

#### Retrieve DLQ Messages
```python
# Get first 10 messages
messages = await dlq_service.get_dlq_messages(count=10)

for message_id, message_data in messages:
    print(f"Message ID: {message_id}")
    print(f"Notification ID: {message_data['notification_id']}")
    print(f"Error: {message_data['error_code']} - {message_data['error_message']}")
```

## Prometheus Metrics

### Available Metrics
- `notifications_dlq_size` (Gauge): Current number of messages in DLQ

### Querying Metrics
```promql
# Current DLQ size
notifications_dlq_size

# Alert when DLQ size exceeds threshold
notifications_dlq_size > 1000

# DLQ size over time
rate(notifications_dlq_size[5m])
```

## Alerting

### Critical Alerts
When DLQ size exceeds 1000 messages, a critical log entry is created:
```json
{
  "level": "CRITICAL",
  "message": "DLQ size (1234) exceeded threshold (1000)",
  "alert_type": "DLQ_SIZE_EXCEEDED",
  "severity": "critical",
  "dlq_stream": "notifications.dlq",
  "current_size": 1234,
  "threshold": 1000
}
```

### Integration with Alerting Systems
To integrate with PagerDuty, Slack, or other systems, update the `trigger_critical_alert()` method in `app/services/dlq_service.py`:

```python
async def trigger_critical_alert(self, current_size: int) -> None:
    # Log critical error
    logger.critical(...)
    
    # Send to PagerDuty
    await send_pagerduty_alert(
        severity="critical",
        summary=f"DLQ size exceeded: {current_size}",
        details={...}
    )
    
    # Send to Slack
    await send_slack_alert(
        channel="#alerts",
        message=f"🚨 DLQ size ({current_size}) exceeded threshold!"
    )
```

## Manual DLQ Operations

### Inspect Specific Message
```python
# Get messages
messages = await dlq_service.get_dlq_messages(count=100)

# Find specific notification
for message_id, message_data in messages:
    if message_data['notification_id'] == target_id:
        print(f"Found message: {message_id}")
        print(f"Data: {message_data['data']}")
        print(f"Retry history: {message_data['retry_history']}")
```

### Delete Processed Message
```python
# After manually reprocessing a notification
message_id = "1234567890-0"
deleted = await dlq_service.delete_dlq_message(message_id)
if deleted:
    print("Message removed from DLQ")
```

### Manual Reprocessing
```python
import json
from app.tasks.email_tasks import send_email_task

# Get DLQ message
messages = await dlq_service.get_dlq_messages(count=1)
message_id, message_data = messages[0]

# Parse data
data = json.loads(message_data['data'])

# Retry sending (if issue is resolved)
send_email_task.delay(
    notification_id=message_data['notification_id'],
    user_id=message_data['user_id'],
    recipient=data['email'],
    template_id=message_data['template_id'],
    data=data
)

# Remove from DLQ after successful retry
await dlq_service.delete_dlq_message(message_id)
```

## Scheduled Tasks

### DLQ Monitoring Task
- **Task:** `monitor_dlq_size`
- **Schedule:** Every 5 minutes
- **Actions:**
  - Checks DLQ size
  - Updates Prometheus gauge
  - Triggers alert if threshold exceeded

### DLQ Cleanup Task
- **Task:** `cleanup_old_dlq_messages`
- **Schedule:** Daily at 2 AM
- **Actions:**
  - Trims DLQ stream to maintain 7-day TTL
  - Removes oldest messages beyond retention period

## Configuration

### Environment Variables
```bash
# DLQ stream name (default: notifications.dlq)
DLQ_STREAM_NAME=notifications.dlq

# DLQ message TTL in days (default: 7)
DLQ_TTL_DAYS=7

# Alert threshold (default: 1000)
DLQ_ALERT_THRESHOLD=1000
```

### Adjusting Thresholds
To change the alert threshold:
```python
# In app/config.py
dlq_alert_threshold: int = Field(
    default=500,  # Changed from 1000
    description="DLQ size threshold for critical alerts"
)
```

## Troubleshooting

### High DLQ Size
If DLQ size is consistently high:
1. Check provider status (Mailjet, OneSignal)
2. Review error patterns in DLQ messages
3. Verify network connectivity
4. Check rate limiting settings
5. Review template configurations

### DLQ Not Updating
If DLQ metrics aren't updating:
1. Verify Celery Beat is running
2. Check Celery worker logs for errors
3. Verify Redis connectivity
4. Check `monitor_dlq_size` task execution

### Missing Messages
If expected failures aren't in DLQ:
1. Verify retry logic is enabled (`ENABLE_RETRY_LOGIC=true`)
2. Check task logs for DLQ publishing errors
3. Verify Redis Stream permissions
4. Check DLQ stream name configuration

## Best Practices

1. **Regular Monitoring**: Review DLQ size daily
2. **Pattern Analysis**: Look for common error patterns
3. **Timely Resolution**: Address DLQ messages within 7 days
4. **Alert Tuning**: Adjust threshold based on normal failure rates
5. **Documentation**: Document manual reprocessing procedures
6. **Automation**: Consider automated retry for transient failures

## API Integration (Future)

Consider creating admin API endpoints for DLQ management:

```python
# GET /admin/dlq/size
# GET /admin/dlq/messages?limit=50&offset=0
# DELETE /admin/dlq/messages/{message_id}
# POST /admin/dlq/retry/{message_id}
```

This would enable:
- Web-based DLQ inspection
- Bulk reprocessing
- Analytics and reporting
- Integration with admin dashboards
