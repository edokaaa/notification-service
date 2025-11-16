# Prometheus Metrics Implementation Summary

## Overview

This document summarizes the implementation of Prometheus metrics for the Notification Microservice, completed as part of task 13 in the implementation plan.

## Implementation Details

### 1. Metrics Definitions (app/metrics.py)

Created comprehensive Prometheus metrics to track notification delivery and system health:

#### Notification Metrics
- **notifications_sent_total**: Counter tracking total notifications sent
  - Labels: `channel` (email/push), `status` (sent/failed)
  - Incremented on each notification delivery attempt completion

- **notifications_delivery_duration_seconds**: Histogram tracking delivery duration
  - Labels: `channel` (email/push)
  - Buckets: [0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0] seconds
  - Records time from task start to completion

#### Provider Metrics
- **provider_requests_total**: Counter tracking provider API requests
  - Labels: `provider` (mailjet/onesignal), `status` (success/error)
  - Incremented on each provider API call

#### System Metrics
- **celery_queue_length**: Gauge tracking Celery queue lengths
  - Labels: `queue` (notifications.high/default/low)
  - Updated every minute via Celery Beat task

- **notifications_dlq_size**: Gauge tracking Dead Letter Queue size
  - No labels
  - Updated every minute via Celery Beat task

### 2. Code Instrumentation

#### Email Tasks (app/tasks/email_tasks.py)
- Added timing measurement for delivery duration
- Increment `notifications_sent_total` on success/failure
- Record duration in `notifications_delivery_duration_seconds` on success

#### Push Tasks (app/tasks/push_tasks.py)
- Added timing measurement for delivery duration
- Increment `notifications_sent_total` on success/failure
- Record duration in `notifications_delivery_duration_seconds` on success

#### Email Provider Service (app/services/email_provider_service.py)
- Increment `provider_requests_total` on each Mailjet API call
- Track both successful and failed requests

#### Push Provider Service (app/services/push_provider_service.py)
- Increment `provider_requests_total` on each OneSignal API call
- Track both successful and failed requests

### 3. Metrics Endpoint (app/main.py)

Created `/metrics` endpoint for Prometheus scraping:
- Returns metrics in Prometheus text format
- Uses `prometheus_client.generate_latest()` to format metrics
- Logs access attempts for security monitoring
- Should be restricted to internal network via Nginx configuration

### 4. Periodic Metrics Updates (app/tasks/metrics_tasks.py)

Created Celery Beat task to update gauge metrics:
- **Task**: `update_metrics`
- **Schedule**: Every 60 seconds
- **Updates**:
  - DLQ size from Redis Stream
  - Celery queue lengths from Redis lists
- **Error Handling**: Logs failures without blocking

### 5. Celery Beat Configuration (app/celery_app.py)

Added metrics update task to beat schedule:
```python
"update-metrics": {
    "task": "app.tasks.metrics_tasks.update_metrics",
    "schedule": 60.0,  # 1 minute
    "options": {
        "expires": 50.0,  # Expires after 50 seconds
    }
}
```

## Metrics Usage

### Accessing Metrics

```bash
# Local development
curl http://localhost:8000/metrics

# Production (should be restricted to internal network)
curl https://notifications.example.com/metrics
```

### Example Prometheus Queries

```promql
# Notification success rate by channel
rate(notifications_sent_total{status="sent"}[5m]) / 
rate(notifications_sent_total[5m])

# Average delivery duration by channel
rate(notifications_delivery_duration_seconds_sum[5m]) / 
rate(notifications_delivery_duration_seconds_count[5m])

# Provider error rate
rate(provider_requests_total{status="error"}[5m]) / 
rate(provider_requests_total[5m])

# DLQ size alert
notifications_dlq_size > 1000

# Queue backlog
celery_queue_length{queue="notifications.high"} > 100
```

### Grafana Dashboard Panels

Recommended dashboard panels:
1. **Notification Volume**: Time series of `notifications_sent_total` by channel
2. **Success Rate**: Gauge showing success percentage
3. **Delivery Duration**: Heatmap of `notifications_delivery_duration_seconds`
4. **Provider Health**: Status indicators for Mailjet and OneSignal
5. **Queue Lengths**: Bar chart of Celery queue sizes
6. **DLQ Size**: Single stat with threshold alert

## Security Considerations

### Access Control

The `/metrics` endpoint should be restricted to internal networks only. Configure Nginx:

```nginx
location /metrics {
    proxy_pass http://fastapi_backend;
    allow 10.0.0.0/8;  # Internal network
    deny all;
}
```

### Sensitive Data

Metrics do not expose:
- User IDs or email addresses
- Notification content
- API keys or credentials
- Device tokens

Only aggregate counts and durations are tracked.

## Monitoring and Alerting

### Critical Alerts

Configure Prometheus AlertManager for:
- DLQ size > 1000 messages
- Email failure rate > 5% (5-minute window)
- Push failure rate > 10% (5-minute window)
- Provider error rate > 20%
- Queue length > 500 messages

### Warning Alerts

- Delivery duration p95 > 10 seconds
- Provider response time p95 > 2 seconds
- Queue length > 100 messages

## Testing

### Manual Testing

```bash
# Start the application
uvicorn app.main:app --reload

# Send a test notification
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer <token>" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "123e4567-e89b-12d3-a456-426614174000",
    "template_id": "test_email",
    "channel": "email",
    "data": {"name": "Test User"}
  }'

# Check metrics
curl http://localhost:8000/metrics | grep notifications_sent_total
```

### Automated Testing

Metrics are automatically tested as part of the integration test suite:
- Email task tests verify metrics are incremented
- Push task tests verify metrics are incremented
- Provider service tests verify metrics are tracked

## Requirements Satisfied

This implementation satisfies the following requirements:

- **22.1**: Expose /metrics endpoint for Prometheus scraping
- **22.2**: Track notifications_sent_total counter with labels
- **22.3**: Track notifications_delivery_duration_seconds histogram
- **22.4**: Track provider_requests_total counter with labels
- **22.5**: Track celery_queue_length gauge
- **13.5**: Track notifications_dlq_size gauge

## Next Steps

1. Configure Prometheus to scrape the /metrics endpoint
2. Set up Grafana dashboards for visualization
3. Configure AlertManager rules for critical alerts
4. Integrate with PagerDuty or Slack for notifications
5. Add custom metrics for business-specific KPIs

## Files Modified

- `app/metrics.py` - Created metrics definitions
- `app/tasks/email_tasks.py` - Added metrics instrumentation
- `app/tasks/push_tasks.py` - Added metrics instrumentation
- `app/services/email_provider_service.py` - Added provider metrics
- `app/services/push_provider_service.py` - Added provider metrics
- `app/tasks/metrics_tasks.py` - Created metrics update task
- `app/main.py` - Added /metrics endpoint
- `app/celery_app.py` - Added metrics task to beat schedule

## Dependencies

- `prometheus-client==0.19.0` (already in requirements.txt)
