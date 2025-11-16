# Distributed Tracing Implementation

## Overview

This document describes the distributed tracing implementation for the Notification Microservice using OpenTelemetry. Distributed tracing allows tracking requests across multiple services and provides visibility into performance bottlenecks and failures.

## Architecture

### Components

1. **OpenTelemetry SDK**: Core tracing library
2. **Automatic Instrumentation**: FastAPI, SQLAlchemy, and Redis
3. **Manual Spans**: Template rendering and provider API calls
4. **Trace Exporters**: OTLP (Jaeger) or Console for development
5. **Trace Context Propagation**: W3C Trace Context standard

### Trace Flow

```
Incoming Request (with traceparent header)
    ↓
FastAPI Instrumentation (automatic span)
    ↓
Template Service (manual span: render_template)
    ↓
Provider Service (manual span: provider_api_call)
    ↓
External API Call (trace context injected)
```

## Configuration

### Environment Variables

```bash
# Enable/disable tracing
ENABLE_TRACING=true

# Sampling rate (0.0 to 1.0)
# 0.1 = 10% of requests traced
# 1.0 = 100% of requests traced
TRACE_SAMPLE_RATE=0.1

# Jaeger collector endpoint (OTLP format)
# Leave empty to use console exporter for development
JAEGER_ENDPOINT=http://jaeger:4317
```

### Sampling Strategy

- **Development**: 100% sampling (TRACE_SAMPLE_RATE=1.0)
- **Staging**: 50% sampling (TRACE_SAMPLE_RATE=0.5)
- **Production**: 10% sampling (TRACE_SAMPLE_RATE=0.1)

Higher sampling rates provide more visibility but increase overhead and storage costs.

## Automatic Instrumentation

### FastAPI

Automatically creates spans for all HTTP requests with:
- HTTP method and path
- Response status code
- Request duration
- Query parameters (sanitized)

**Excluded endpoints**: `/health`, `/metrics` (to reduce noise)

### SQLAlchemy

Automatically creates spans for all database queries with:
- SQL statement (with parameters)
- Database name
- Query duration
- Number of rows affected

### Redis

Automatically creates spans for all Redis operations with:
- Command name (GET, SET, INCR, etc.)
- Key(s) accessed
- Operation duration

## Manual Spans

### Template Rendering

**Location**: `app/services/template_service.py`

**Span Name**: `render_template`

**Attributes**:
- `template.id`: Template identifier
- `template.channel`: Notification channel (email/push)
- `template.version`: Template version
- `template.render.success`: Whether rendering succeeded
- `template.render.error`: Error message if failed

**Example**:
```python
with tracer.start_as_current_span("render_template") as span:
    span.set_attribute("template.id", template.template_id)
    span.set_attribute("template.channel", template.channel)
    # ... rendering logic ...
    span.set_attribute("template.render.success", True)
```

### Email Provider API Calls

**Location**: `app/services/email_provider_service.py`

**Span Name**: `provider_api_call.email`

**Attributes**:
- `provider.name`: "mailjet"
- `provider.operation`: "send_email"
- `notification.id`: Notification UUID
- `notification.user_id`: User UUID
- `provider.success`: Whether call succeeded
- `provider.message_id`: Provider's message ID
- `provider.duration_ms`: Call duration in milliseconds
- `provider.error_code`: Error code if failed
- `provider.status_code`: HTTP status code
- `circuit_breaker.open`: Whether circuit breaker is open

### Push Provider API Calls

**Location**: `app/services/push_provider_service.py`

**Span Name**: `provider_api_call.push`

**Attributes**:
- `provider.name`: "onesignal"
- `provider.operation`: "send_push"
- `notification.id`: Notification UUID
- `notification.user_id`: User UUID
- `provider.success`: Whether call succeeded
- `provider.message_id`: Provider's notification ID
- `provider.recipients`: Number of recipients
- `provider.duration_ms`: Call duration in milliseconds
- `provider.invalid_tokens_count`: Number of invalid tokens
- `provider.error_code`: Error code if failed
- `provider.status_code`: HTTP status code

## Trace Context Propagation

### Incoming Requests

Trace context is automatically extracted from incoming HTTP requests via the `traceparent` header (W3C Trace Context standard).

**Header Format**:
```
traceparent: 00-{trace-id}-{parent-id}-{trace-flags}
```

**Example**:
```
traceparent: 00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01
```

The `TracingMiddleware` extracts this context and sets it as the current context for the request.

### Outgoing Requests

Trace context is automatically injected into outgoing HTTP requests to propagate the trace across services.

**Implementation** (in `push_provider_service.py`):
```python
from opentelemetry.propagate import inject

headers = {"Authorization": f"Bearer {service_jwt}"}
inject(headers)  # Injects traceparent header

response = await client.get(url, headers=headers)
```

This ensures that calls to the User Management Service are part of the same distributed trace.

## Viewing Traces

### Jaeger UI

1. Access Jaeger UI at `http://jaeger-host:16686`
2. Select "notification-service" from the service dropdown
3. Search for traces by:
   - Operation name (e.g., "POST /notify")
   - Tags (e.g., "notification.id", "user.id")
   - Duration (e.g., traces > 1s)
   - Time range

### Trace Details

Each trace shows:
- **Service map**: Visual representation of service calls
- **Timeline**: Waterfall view of spans
- **Span details**: Attributes, events, and logs
- **Critical path**: Slowest operations in the trace

### Example Trace

```
POST /notify (200ms)
├── render_template (15ms)
│   └── template.id: welcome_email
├── provider_api_call.email (180ms)
│   ├── provider.name: mailjet
│   ├── provider.duration_ms: 175
│   └── provider.success: true
└── database_query (5ms)
    └── INSERT INTO delivery_logs
```

## Troubleshooting

### Traces Not Appearing

1. **Check if tracing is enabled**:
   ```bash
   echo $ENABLE_TRACING  # Should be "true"
   ```

2. **Check Jaeger endpoint**:
   ```bash
   curl http://jaeger:4317  # Should be reachable
   ```

3. **Check application logs**:
   ```
   distributed_tracing_configured
   instrumenting_fastapi
   instrumenting_sqlalchemy
   instrumenting_redis
   ```

4. **Verify sampling rate**:
   - If TRACE_SAMPLE_RATE=0.1, only 10% of requests are traced
   - Increase to 1.0 for testing

### Missing Spans

1. **Automatic instrumentation not working**:
   - Ensure instrumentation is called in lifespan context
   - Check that libraries are installed correctly

2. **Manual spans not appearing**:
   - Verify `tracer.start_as_current_span()` is used correctly
   - Check that span attributes are set before span ends

### High Overhead

1. **Reduce sampling rate**:
   ```bash
   TRACE_SAMPLE_RATE=0.01  # 1% sampling
   ```

2. **Exclude noisy endpoints**:
   - Health checks and metrics are already excluded
   - Add more exclusions in `instrument_fastapi()` if needed

3. **Batch span export**:
   - OpenTelemetry uses BatchSpanProcessor by default
   - Spans are exported in batches to reduce overhead

## Performance Impact

### Overhead

- **Automatic instrumentation**: ~1-2% CPU overhead
- **Manual spans**: ~0.1ms per span
- **Trace export**: Asynchronous, minimal impact

### Best Practices

1. **Use appropriate sampling rates**:
   - Development: 100%
   - Staging: 50%
   - Production: 10%

2. **Avoid excessive manual spans**:
   - Only add spans for critical operations
   - Don't create spans for every function call

3. **Set meaningful attributes**:
   - Include identifiers (notification.id, user.id)
   - Include status (success/failure)
   - Include duration for performance analysis

4. **Use span events for important milestones**:
   ```python
   span.add_event("template_cache_hit")
   span.add_event("circuit_breaker_opened")
   ```

## Integration with Logging

Traces and logs are correlated via `trace_id` and `span_id`:

```json
{
  "timestamp": "2025-11-16T10:30:00.123Z",
  "level": "INFO",
  "message": "notification_sent",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "notification_id": "550e8400-e29b-41d4-a716-446655440000"
}
```

This allows jumping from logs to traces and vice versa in observability platforms.

## Requirements Mapping

- **Requirement 23.1**: Trace context extraction from incoming requests (traceparent header)
- **Requirement 23.2**: Trace context injection into outgoing requests
- **Requirement 23.3**: Manual spans for template rendering and provider API calls
- **Requirement 23.4**: OpenTelemetry instrumentation for FastAPI, SQLAlchemy, and Redis
- **Requirement 23.5**: Trace exporter configuration (Jaeger/OTLP)

## Future Enhancements

1. **Service mesh integration**: Use Istio/Linkerd for automatic trace propagation
2. **Custom samplers**: Implement adaptive sampling based on error rates
3. **Trace-based alerting**: Alert on slow traces or high error rates
4. **Trace analytics**: Aggregate trace data for performance insights
5. **Distributed context**: Propagate custom context (tenant_id, feature_flags) across services
