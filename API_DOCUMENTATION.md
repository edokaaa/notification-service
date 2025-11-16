# API Documentation

## Overview

The Notification Microservice provides a RESTful API for sending notifications and querying delivery history. All endpoints require JWT authentication except for the health check endpoint.

**Base URL**: `http://localhost:8000` (development) or `https://notifications.example.com` (production)

**API Version**: v1

## Authentication

All endpoints (except `/health`) require JWT authentication via the `Authorization` header.

### Authentication Header Format

```
Authorization: Bearer <jwt_token>
```

### JWT Token Structure

The JWT token must contain the following claims:

```json
{
  "sub": "user_id",
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "roles": ["user"],
  "exp": 1700000000,
  "iat": 1699996400
}
```

**Required Claims:**
- `sub` or `user_id`: User identifier (UUID format)
- `exp`: Expiration timestamp
- `iat`: Issued at timestamp

**Optional Claims:**
- `roles`: Array of user roles (e.g., `["user"]`, `["admin"]`)

### Service-to-Service Authentication

For service-to-service calls, use a service JWT with:

```json
{
  "sub": "service-name",
  "role": "service",
  "exp": 1700000000
}
```

## Endpoints

### 1. Send Notification

Send a notification via email or push channel.

**Endpoint:** `POST /notify`

**Authentication:** Required

**Request Body:**

```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "template_id": "welcome_email",
  "channel": "email",
  "data": {
    "name": "John Doe",
    "code": "123456"
  },
  "priority": "high"
}
```

**Request Parameters:**

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `user_id` | UUID | Yes | Target user identifier |
| `template_id` | string | Yes | Template identifier (1-255 chars) |
| `channel` | string | Yes | Notification channel: `email` or `push` |
| `data` | object | No | Template variables for rendering |
| `priority` | string | No | Priority level: `high`, `default`, `low` (default: `default`) |

**Success Response (200 OK):**

```json
{
  "notification_id": "660e8400-e29b-41d4-a716-446655440001",
  "status": "queued",
  "channel": "email",
  "queued_at": "2025-11-16T10:30:00.123456Z"
}
```

**Response Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `notification_id` | UUID | Unique notification identifier |
| `status` | string | Current status: `queued` or `sent` |
| `channel` | string | Notification channel used |
| `queued_at` | datetime | ISO 8601 timestamp when queued |

**Error Responses:**

**400 Bad Request - Invalid Request:**
```json
{
  "error": {
    "code": "INVALID_REQUEST",
    "message": "Request validation failed",
    "details": {
      "field": "channel",
      "error": "value is not a valid enumeration member"
    },
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**400 Bad Request - Template Not Found:**
```json
{
  "error": {
    "code": "TEMPLATE_NOT_FOUND",
    "message": "Template 'invalid_template' does not exist",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**400 Bad Request - Channel Disabled:**
```json
{
  "error": {
    "code": "CHANNEL_DISABLED",
    "message": "User has disabled email notifications",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**401 Unauthorized:**
```json
{
  "error": {
    "code": "INVALID_TOKEN",
    "message": "JWT token is invalid or expired",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**429 Too Many Requests:**
```json
{
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "Rate limit exceeded for OTP notifications",
    "details": {
      "retry_after": 120
    },
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**500 Internal Server Error:**
```json
{
  "error": {
    "code": "INTERNAL_ERROR",
    "message": "An unexpected error occurred",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**Example cURL Request:**

```bash
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..." \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {
      "name": "John Doe",
      "email": "john@example.com"
    },
    "priority": "high"
  }'
```

**Example Python Request:**

```python
import requests

url = "http://localhost:8000/notify"
headers = {
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "Content-Type": "application/json"
}
payload = {
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {
        "name": "John Doe",
        "email": "john@example.com"
    },
    "priority": "high"
}

response = requests.post(url, json=payload, headers=headers)
print(response.json())
```

---

### 2. Health Check

Check the health status of the service and its dependencies.

**Endpoint:** `GET /health`

**Authentication:** Not required

**Success Response (200 OK):**

```json
{
  "status": "healthy",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "celery": "ok"
  },
  "timestamp": "2025-11-16T10:30:00.123456Z"
}
```

**Response Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `status` | string | Overall health: `healthy` or `unhealthy` |
| `checks` | object | Individual component health checks |
| `checks.database` | string | Database status: `ok`, `failed`, or `degraded` |
| `checks.redis` | string | Redis status: `ok`, `failed`, or `degraded` |
| `checks.celery` | string | Celery worker status: `ok`, `failed`, or `degraded` |
| `timestamp` | datetime | ISO 8601 timestamp of health check |

**Unhealthy Response (503 Service Unavailable):**

```json
{
  "status": "unhealthy",
  "checks": {
    "database": "ok",
    "redis": "failed",
    "celery": "ok"
  },
  "timestamp": "2025-11-16T10:30:00.123456Z"
}
```

**Example cURL Request:**

```bash
curl http://localhost:8000/health
```

**Example Python Request:**

```python
import requests

response = requests.get("http://localhost:8000/health")
print(response.json())
```

---

### 3. Query Delivery Logs

Retrieve notification delivery history for a specific user.

**Endpoint:** `GET /delivery-logs/{user_id}`

**Authentication:** Required

**Authorization:** Users can only query their own logs unless they have the `admin` role.

**Path Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `user_id` | UUID | Yes | User identifier to query logs for |

**Query Parameters:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `channel` | string | No | - | Filter by channel: `email` or `push` |
| `status` | string | No | - | Filter by status: `sent`, `failed`, or `pending` |
| `from_date` | datetime | No | - | Start date (ISO 8601 format) |
| `to_date` | datetime | No | - | End date (ISO 8601 format) |
| `limit` | integer | No | 50 | Results per page (max: 200) |
| `offset` | integer | No | 0 | Pagination offset |

**Success Response (200 OK):**

```json
{
  "user_id": "550e8400-e29b-41d4-a716-446655440000",
  "total": 150,
  "logs": [
    {
      "id": "770e8400-e29b-41d4-a716-446655440002",
      "template_id": "welcome_email",
      "channel": "email",
      "status": "sent",
      "provider": "mailjet",
      "provider_message_id": "msg-12345",
      "sent_at": "2025-11-16T10:30:05.123456Z",
      "created_at": "2025-11-16T10:30:00.123456Z"
    },
    {
      "id": "880e8400-e29b-41d4-a716-446655440003",
      "template_id": "trip_update",
      "channel": "push",
      "status": "sent",
      "provider": "onesignal",
      "provider_message_id": "notif-67890",
      "sent_at": "2025-11-16T09:15:10.123456Z",
      "created_at": "2025-11-16T09:15:08.123456Z"
    }
  ]
}
```

**Response Fields:**

| Field | Type | Description |
|-------|------|-------------|
| `user_id` | UUID | User identifier |
| `total` | integer | Total number of logs matching filters |
| `logs` | array | Array of delivery log objects |
| `logs[].id` | UUID | Unique log identifier |
| `logs[].template_id` | string | Template used for notification |
| `logs[].channel` | string | Notification channel |
| `logs[].status` | string | Delivery status |
| `logs[].provider` | string | Provider used for delivery |
| `logs[].provider_message_id` | string | Provider's message identifier |
| `logs[].sent_at` | datetime | When notification was sent (null if failed) |
| `logs[].created_at` | datetime | When log was created |

**Error Responses:**

**401 Unauthorized:**
```json
{
  "error": {
    "code": "INVALID_TOKEN",
    "message": "JWT token is invalid or expired",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**403 Forbidden:**
```json
{
  "error": {
    "code": "FORBIDDEN",
    "message": "You are not authorized to access logs for this user",
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

**Example cURL Request:**

```bash
# Query all logs for a user
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."

# Query with filters
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?channel=email&status=sent&limit=10&offset=0" \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."

# Query with date range
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?from_date=2025-11-01T00:00:00Z&to_date=2025-11-16T23:59:59Z" \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

**Example Python Request:**

```python
import requests

url = "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000"
headers = {
    "Authorization": "Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
params = {
    "channel": "email",
    "status": "sent",
    "limit": 10,
    "offset": 0
}

response = requests.get(url, headers=headers, params=params)
print(response.json())
```

---

### 4. Prometheus Metrics

Expose metrics for Prometheus scraping.

**Endpoint:** `GET /metrics`

**Authentication:** Not required (should be restricted to internal network)

**Response Format:** Prometheus text format

**Example Response:**

```
# HELP notifications_sent_total Total notifications sent by channel and status
# TYPE notifications_sent_total counter
notifications_sent_total{channel="email",status="sent"} 1234.0
notifications_sent_total{channel="email",status="failed"} 56.0
notifications_sent_total{channel="push",status="sent"} 5678.0
notifications_sent_total{channel="push",status="failed"} 123.0

# HELP notifications_delivery_duration_seconds Notification delivery duration
# TYPE notifications_delivery_duration_seconds histogram
notifications_delivery_duration_seconds_bucket{channel="email",le="0.1"} 100.0
notifications_delivery_duration_seconds_bucket{channel="email",le="0.5"} 450.0
notifications_delivery_duration_seconds_bucket{channel="email",le="1.0"} 890.0
notifications_delivery_duration_seconds_bucket{channel="email",le="+Inf"} 1234.0
notifications_delivery_duration_seconds_sum{channel="email"} 456.78
notifications_delivery_duration_seconds_count{channel="email"} 1234.0

# HELP provider_requests_total Provider API requests by provider and status
# TYPE provider_requests_total counter
provider_requests_total{provider="mailjet",status="success"} 1234.0
provider_requests_total{provider="mailjet",status="error"} 56.0
provider_requests_total{provider="onesignal",status="success"} 5678.0
provider_requests_total{provider="onesignal",status="error"} 123.0

# HELP celery_queue_length Current Celery queue length
# TYPE celery_queue_length gauge
celery_queue_length{queue="notifications.high"} 5.0
celery_queue_length{queue="notifications.default"} 23.0
celery_queue_length{queue="notifications.low"} 102.0

# HELP notifications_dlq_size Dead letter queue size
# TYPE notifications_dlq_size gauge
notifications_dlq_size 12.0
```

---

## Error Codes Reference

| Error Code | HTTP Status | Description | Retryable |
|------------|-------------|-------------|-----------|
| `INVALID_REQUEST` | 400 | Malformed request or validation failure | No |
| `TEMPLATE_NOT_FOUND` | 400 | Template does not exist | No |
| `USER_NOT_FOUND` | 400 | User does not exist | No |
| `CHANNEL_DISABLED` | 400 | User opted out of channel | No |
| `INVALID_DEVICE_TOKEN` | 400 | Push token invalid or expired | No |
| `INVALID_TOKEN` | 401 | JWT invalid or expired | No |
| `FORBIDDEN` | 403 | User not authorized for resource | No |
| `NOT_FOUND` | 404 | Resource not found | No |
| `RATE_LIMIT_EXCEEDED` | 429 | Too many requests | Yes (after backoff) |
| `INTERNAL_ERROR` | 500 | Unexpected server error | Yes |
| `PROVIDER_ERROR` | 500 | External provider failure | Yes |
| `DATABASE_ERROR` | 500 | Database connection/query failed | Yes |
| `REDIS_ERROR` | 500 | Redis connection failed | Yes |
| `SERVICE_UNAVAILABLE` | 503 | Service degraded | Yes |

## Rate Limiting

The API implements rate limiting to prevent abuse:

### OTP Notifications

- **10-minute window**: Maximum 3 OTP notifications
- **1-hour window**: Maximum 10 OTP notifications

### General Notifications

- **Hourly limit**: Maximum 100 notifications per user
- **Daily limit**: Maximum 500 notifications per user

When rate limit is exceeded, the API returns:

```json
{
  "error": {
    "code": "RATE_LIMIT_EXCEEDED",
    "message": "Rate limit exceeded",
    "details": {
      "retry_after": 120
    },
    "request_id": "req-123e4567-e89b-12d3-a456-426614174000"
  }
}
```

The `retry_after` field indicates seconds to wait before retrying.

## Pagination

Endpoints that return lists support pagination via `limit` and `offset` parameters:

- **limit**: Number of results per page (default: 50, max: 200)
- **offset**: Number of results to skip (default: 0)

Example:
```
GET /delivery-logs/{user_id}?limit=50&offset=100
```

This returns results 101-150.

## Best Practices

### 1. Authentication

- Always include the `Authorization` header with a valid JWT token
- Refresh tokens before they expire
- Use service JWTs for service-to-service communication

### 2. Error Handling

- Check HTTP status codes before parsing response
- Implement exponential backoff for retryable errors (429, 500, 503)
- Log `request_id` from error responses for debugging

### 3. Rate Limiting

- Implement client-side rate limiting to avoid hitting limits
- Respect `retry_after` values in 429 responses
- Use priority levels appropriately (reserve `high` for critical notifications)

### 4. Idempotency

- The `/notify` endpoint is not idempotent
- Duplicate requests will create duplicate notifications
- Implement client-side deduplication if needed

### 5. Monitoring

- Monitor delivery logs to track success rates
- Set up alerts on error rates and rate limit hits
- Use the `/health` endpoint for service health checks

## SDK Examples

### Python SDK Example

```python
import requests
from typing import Dict, Any, Optional
from datetime import datetime

class NotificationClient:
    def __init__(self, base_url: str, jwt_token: str):
        self.base_url = base_url
        self.headers = {
            "Authorization": f"Bearer {jwt_token}",
            "Content-Type": "application/json"
        }
    
    def send_notification(
        self,
        user_id: str,
        template_id: str,
        channel: str,
        data: Dict[str, Any],
        priority: str = "default"
    ) -> Dict[str, Any]:
        """Send a notification."""
        url = f"{self.base_url}/notify"
        payload = {
            "user_id": user_id,
            "template_id": template_id,
            "channel": channel,
            "data": data,
            "priority": priority
        }
        response = requests.post(url, json=payload, headers=self.headers)
        response.raise_for_status()
        return response.json()
    
    def get_delivery_logs(
        self,
        user_id: str,
        channel: Optional[str] = None,
        status: Optional[str] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        limit: int = 50,
        offset: int = 0
    ) -> Dict[str, Any]:
        """Query delivery logs."""
        url = f"{self.base_url}/delivery-logs/{user_id}"
        params = {"limit": limit, "offset": offset}
        
        if channel:
            params["channel"] = channel
        if status:
            params["status"] = status
        if from_date:
            params["from_date"] = from_date.isoformat()
        if to_date:
            params["to_date"] = to_date.isoformat()
        
        response = requests.get(url, params=params, headers=self.headers)
        response.raise_for_status()
        return response.json()
    
    def check_health(self) -> Dict[str, Any]:
        """Check service health."""
        url = f"{self.base_url}/health"
        response = requests.get(url)
        response.raise_for_status()
        return response.json()

# Usage
client = NotificationClient(
    base_url="http://localhost:8000",
    jwt_token="your-jwt-token"
)

# Send notification
result = client.send_notification(
    user_id="550e8400-e29b-41d4-a716-446655440000",
    template_id="welcome_email",
    channel="email",
    data={"name": "John Doe"},
    priority="high"
)
print(f"Notification queued: {result['notification_id']}")

# Query logs
logs = client.get_delivery_logs(
    user_id="550e8400-e29b-41d4-a716-446655440000",
    channel="email",
    status="sent",
    limit=10
)
print(f"Found {logs['total']} logs")
```

### JavaScript/TypeScript SDK Example

```typescript
interface NotificationRequest {
  user_id: string;
  template_id: string;
  channel: 'email' | 'push';
  data: Record<string, any>;
  priority?: 'high' | 'default' | 'low';
}

interface NotificationResponse {
  notification_id: string;
  status: string;
  channel: string;
  queued_at: string;
}

class NotificationClient {
  private baseUrl: string;
  private jwtToken: string;

  constructor(baseUrl: string, jwtToken: string) {
    this.baseUrl = baseUrl;
    this.jwtToken = jwtToken;
  }

  async sendNotification(request: NotificationRequest): Promise<NotificationResponse> {
    const response = await fetch(`${this.baseUrl}/notify`, {
      method: 'POST',
      headers: {
        'Authorization': `Bearer ${this.jwtToken}`,
        'Content-Type': 'application/json',
      },
      body: JSON.stringify(request),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.error.message);
    }

    return response.json();
  }

  async getDeliveryLogs(
    userId: string,
    options?: {
      channel?: string;
      status?: string;
      from_date?: string;
      to_date?: string;
      limit?: number;
      offset?: number;
    }
  ) {
    const params = new URLSearchParams();
    if (options) {
      Object.entries(options).forEach(([key, value]) => {
        if (value !== undefined) {
          params.append(key, value.toString());
        }
      });
    }

    const response = await fetch(
      `${this.baseUrl}/delivery-logs/${userId}?${params}`,
      {
        headers: {
          'Authorization': `Bearer ${this.jwtToken}`,
        },
      }
    );

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.error.message);
    }

    return response.json();
  }

  async checkHealth() {
    const response = await fetch(`${this.baseUrl}/health`);
    return response.json();
  }
}

// Usage
const client = new NotificationClient(
  'http://localhost:8000',
  'your-jwt-token'
);

// Send notification
const result = await client.sendNotification({
  user_id: '550e8400-e29b-41d4-a716-446655440000',
  template_id: 'welcome_email',
  channel: 'email',
  data: { name: 'John Doe' },
  priority: 'high',
});
console.log(`Notification queued: ${result.notification_id}`);

// Query logs
const logs = await client.getDeliveryLogs(
  '550e8400-e29b-41d4-a716-446655440000',
  { channel: 'email', status: 'sent', limit: 10 }
);
console.log(`Found ${logs.total} logs`);
```

## Support

For API issues or questions:
- Check the logs for `request_id` and error details
- Review the error codes reference above
- Contact the development team with the `request_id` for debugging
