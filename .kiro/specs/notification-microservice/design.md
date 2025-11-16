# Design Document

## Overview

The Notification Microservice is a Python-based FastAPI application that provides centralized notification delivery for a ride-hailing platform. The service handles email notifications via Mailjet and push notifications via OneSignal, processing both synchronous API requests and asynchronous domain events from Redis Streams. The architecture emphasizes reliability through retry logic, circuit breakers, rate limiting, and comprehensive delivery tracking.

### Key Design Principles

1. **Separation of Concerns**: API layer (FastAPI) handles synchronous requests while Celery workers process asynchronous tasks
2. **Fault Tolerance**: Retry logic, circuit breakers, and DLQ ensure reliable delivery despite provider failures
3. **Scalability**: Horizontal scaling of Celery workers and connection pooling support high throughput
4. **Observability**: Structured logging, Prometheus metrics, and distributed tracing enable monitoring and debugging
5. **Security**: JWT authentication, rate limiting, and PII encryption protect user data and prevent abuse

## Architecture

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        API Gateway                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────────┐ │
│  │ JWT Auth     │  │ Rate Limiting│  │ Redis Cluster        │ │
│  │ Validation   │  │ (IP-based)   │  │ - Streams            │ │
│  └──────────────┘  └──────────────┘  │ - Queues             │ │
│                                       │ - Rate Limit Keys    │ │
│                                       └──────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                  Notification Microservice                      │
│                                                                 │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                    FastAPI Layer                         │  │
│  │  ┌────────────┐  ┌────────────┐  ┌──────────────────┐  │  │
│  │  │ /notify    │  │ /health    │  │ /delivery-logs   │  │  │
│  │  │ endpoint   │  │ endpoint   │  │ endpoint         │  │  │
│  │  └────────────┘  └────────────┘  └──────────────────┘  │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              │                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                  Service Layer                           │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │ Template     │  │ Rate Limiter │  │ Auth Service │  │  │
│  │  │ Engine       │  │ Service      │  │              │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              │                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │                  Celery Workers                          │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │ Email Tasks  │  │ Push Tasks   │  │ Event        │  │  │
│  │  │              │  │              │  │ Consumers    │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  └──────────────────────────────────────────────────────────┘  │
│                              │                                  │
│  ┌──────────────────────────────────────────────────────────┐  │
│  │              PostgreSQL Database                         │  │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  │  │
│  │  │ templates    │  │ delivery_logs│  │ user_        │  │  │
│  │  │              │  │              │  │ preferences  │  │  │
│  │  └──────────────┘  └──────────────┘  └──────────────┘  │  │
│  └──────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    External Providers                           │
│  ┌──────────────────────┐      ┌──────────────────────┐        │
│  │      Mailjet         │      │      OneSignal       │        │
│  │   Email Delivery     │      │   Push Delivery      │        │
│  └──────────────────────┘      └──────────────────────┘        │
└─────────────────────────────────────────────────────────────────┘
```



## Components and Interfaces

### 1. FastAPI Application (API Layer)

**Responsibility**: Handle synchronous HTTP requests, validate inputs, and queue notifications

**Key Components**:
- **Router Modules**: Separate routers for `/notify`, `/health`, and `/delivery-logs` endpoints
- **Dependency Injection**: Database sessions, Redis clients, and service instances injected via FastAPI's DI system
- **Middleware**: JWT authentication, request logging, and error handling middleware
- **Pydantic Models**: Request/response validation schemas

**Interfaces**:
```python
# POST /notify
Request: NotificationRequest
  - user_id: UUID
  - template_id: str
  - channel: Literal["email", "push"]
  - data: dict
  - priority: Optional[Literal["high", "default", "low"]]

Response: NotificationResponse
  - notification_id: UUID
  - status: Literal["queued", "sent"]
  - channel: str
  - queued_at: datetime

# GET /health
Response: HealthResponse
  - status: Literal["healthy", "unhealthy"]
  - checks: dict[str, str]
  - timestamp: datetime

# GET /delivery-logs/{user_id}
Query Parameters:
  - channel: Optional[str]
  - status: Optional[str]
  - from_date: Optional[datetime]
  - to_date: Optional[datetime]
  - limit: int = 50
  - offset: int = 0

Response: DeliveryLogsResponse
  - user_id: UUID
  - total: int
  - logs: List[DeliveryLog]
```

### 2. Service Layer

**Responsibility**: Business logic for template rendering, rate limiting, and provider communication

**Key Services**:

#### Template Service
- Fetches templates from database with caching (5-minute TTL)
- Renders templates using Jinja2 with variable substitution
- Validates template existence and active status
- Handles template versioning

```python
class TemplateService:
    async def get_template(self, template_id: str, channel: str) -> Template
    async def render_template(self, template: Template, data: dict) -> RenderedTemplate
    async def invalidate_cache(self, template_id: str) -> None
```

#### Rate Limiter Service
- Checks OTP rate limits (3/10min, 10/hour)
- Checks general notification rate limits (100/hour, 500/day)
- Uses Redis INCR with TTL for atomic counter operations
- Returns detailed rate limit information

```python
class RateLimiterService:
    async def check_otp_rate_limit(self, user_id: UUID) -> RateLimitResult
    async def check_notification_rate_limit(self, user_id: UUID) -> RateLimitResult
    async def increment_counter(self, key: str, ttl: int) -> int
```

#### Auth Service
- Validates JWT signatures using shared secret
- Extracts user_id and roles from token claims
- Checks authorization for delivery log queries
- Generates service-to-service JWTs

```python
class AuthService:
    def validate_jwt(self, token: str) -> TokenPayload
    def extract_user_context(self, token: str) -> UserContext
    def check_authorization(self, user_context: UserContext, resource_user_id: UUID) -> bool
    def generate_service_jwt(self) -> str
```

#### Email Provider Service
- Integrates with Mailjet API using mailjet-rest SDK
- Implements retry logic with exponential backoff
- Handles provider-specific error mapping
- Tracks circuit breaker state

```python
class EmailProviderService:
    async def send_email(self, recipient: str, subject: str, html: str, text: str) -> ProviderResponse
    async def handle_error(self, error: Exception, attempt: int) -> RetryDecision
    def is_circuit_open(self) -> bool
```

#### Push Provider Service
- Integrates with OneSignal API using httpx
- Fetches device tokens from User Management Service
- Handles multi-device delivery
- Manages invalid token cleanup

```python
class PushProviderService:
    async def send_push(self, user_id: UUID, title: str, message: str, data: dict) -> ProviderResponse
    async def fetch_device_tokens(self, user_id: UUID) -> List[DeviceToken]
    async def remove_invalid_token(self, user_id: UUID, token: str) -> None
```

### 3. Celery Workers (Task Processing Layer)

**Responsibility**: Process asynchronous notification delivery and event consumption

**Task Types**:

#### Immediate Delivery Tasks
```python
@shared_task(bind=True, max_retries=3)
def send_email_task(self, notification_id: UUID, recipient: str, template_id: str, data: dict):
    # 1. Fetch and render template
    # 2. Send via Mailjet
    # 3. Log delivery result
    # 4. Emit notification.sent or notification.failed event
    # 5. Retry on transient failures
```

```python
@shared_task(bind=True, max_retries=3)
def send_push_task(self, notification_id: UUID, user_id: UUID, template_id: str, data: dict):
    # 1. Fetch device tokens from User Management Service
    # 2. Fetch and render template
    # 3. Send via OneSignal
    # 4. Log delivery result
    # 5. Handle invalid tokens
    # 6. Emit events
```

#### Event Consumer Tasks
```python
@shared_task
def consume_redis_stream():
    # 1. Read from Redis Stream with consumer group
    # 2. Map event type to notification template
    # 3. Queue appropriate notification tasks
    # 4. Acknowledge processed events
```

#### Scheduled Tasks (Celery Beat)
```python
@shared_task
def cleanup_old_delivery_logs():
    # Delete logs older than 90 days
```

```python
@shared_task
def process_dlq():
    # Monitor DLQ size and alert if threshold exceeded
```

**Queue Configuration**:
- `notifications.high`: OTP, SOS, critical alerts (priority 9)
- `notifications.default`: Standard notifications (priority 5)
- `notifications.low`: Bulk/marketing emails (priority 1)

### 4. Database Layer (PostgreSQL)

**Responsibility**: Persistent storage for templates, logs, and preferences

**Schema Design**:

#### templates Table
```sql
CREATE TABLE templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    template_id VARCHAR(255) NOT NULL,
    channel VARCHAR(50) NOT NULL CHECK (channel IN ('email', 'push')),
    subject TEXT NOT NULL,
    body TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    version INTEGER NOT NULL DEFAULT 1,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (template_id, version)
);

CREATE UNIQUE INDEX idx_templates_template_id_active 
ON templates(template_id) WHERE is_active = true;
```

#### delivery_logs Table
```sql
CREATE TABLE delivery_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    template_id VARCHAR(255) NOT NULL,
    channel VARCHAR(50) NOT NULL CHECK (channel IN ('email', 'push')),
    provider VARCHAR(100) NOT NULL,
    device_token VARCHAR(255),
    status VARCHAR(50) NOT NULL CHECK (status IN ('sent', 'failed', 'pending')),
    provider_message_id VARCHAR(255),
    provider_response JSONB,
    sent_at TIMESTAMP,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_delivery_logs_user_id ON delivery_logs(user_id);
CREATE INDEX idx_delivery_logs_created_at ON delivery_logs(created_at);
CREATE INDEX idx_delivery_logs_status ON delivery_logs(status);
```

#### user_preferences Table
```sql
CREATE TABLE user_preferences (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    channel VARCHAR(50) NOT NULL CHECK (channel IN ('email', 'push')),
    enabled BOOLEAN NOT NULL DEFAULT true,
    metadata JSONB DEFAULT '{}',
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, channel)
);

CREATE INDEX idx_user_preferences_user_id ON user_preferences(user_id);
```

**Connection Pooling**:
- Pool size: 20 connections
- Max overflow: 10 connections
- Pool timeout: 30 seconds
- Connection recycle: 3600 seconds

**Async Operations**:
- Use asyncpg driver for non-blocking I/O
- SQLAlchemy async sessions with context managers
- Async query execution with `await session.execute()`

### 5. Redis Integration (via API Gateway)

**Responsibility**: Message broker, event streaming, and caching

**Usage Patterns**:

#### Redis Streams (Event Bus)
```python
# Consumer group configuration
STREAM_NAME = "platform.events"
CONSUMER_GROUP = "notifications-service"
CONSUMER_NAME = f"worker-{worker_id}"

# Event consumption
async def consume_events():
    while True:
        events = await redis.xreadgroup(
            groupname=CONSUMER_GROUP,
            consumername=CONSUMER_NAME,
            streams={STREAM_NAME: '>'},
            count=10,
            block=5000
        )
        for event in events:
            await process_event(event)
            await redis.xack(STREAM_NAME, CONSUMER_GROUP, event['id'])
```

#### Celery Queues
- Broker: `redis://api-gateway:6379/1`
- Result backend: `redis://api-gateway:6379/2`
- Task serialization: JSON
- Result expiration: 3600 seconds

#### Rate Limiting Keys
```python
# OTP rate limits
key_10min = f"ratelimit:otp:{user_id}:10min"  # TTL: 600 seconds
key_1hour = f"ratelimit:otp:{user_id}:1hour"  # TTL: 3600 seconds

# General notification rate limits
key_hourly = f"ratelimit:notify:{user_id}:1hour"  # TTL: 3600 seconds
key_daily = f"ratelimit:notify:{user_id}:1day"    # TTL: 86400 seconds
```

#### Template Cache
```python
cache_key = f"template:{template_id}:{channel}"
# TTL: 300 seconds (5 minutes)
```

#### Circuit Breaker State
```python
circuit_key = f"circuit:{provider_name}"
# Stores: failure_count, last_failure_time, state (open/closed/half-open)
```



## Data Models

### Pydantic Models (Request/Response)

```python
from pydantic import BaseModel, UUID4, EmailStr, Field
from typing import Literal, Optional, Dict, List
from datetime import datetime

class NotificationRequest(BaseModel):
    user_id: UUID4
    template_id: str = Field(..., min_length=1, max_length=255)
    channel: Literal["email", "push"]
    data: Dict[str, Any] = Field(default_factory=dict)
    priority: Optional[Literal["high", "default", "low"]] = "default"

class NotificationResponse(BaseModel):
    notification_id: UUID4
    status: Literal["queued", "sent"]
    channel: str
    queued_at: datetime

class DeliveryLog(BaseModel):
    id: UUID4
    template_id: str
    channel: str
    status: str
    sent_at: Optional[datetime]
    provider: str

class DeliveryLogsResponse(BaseModel):
    user_id: UUID4
    total: int
    logs: List[DeliveryLog]

class HealthCheck(BaseModel):
    component: str
    status: Literal["ok", "failed", "degraded"]
    message: Optional[str] = None

class HealthResponse(BaseModel):
    status: Literal["healthy", "unhealthy"]
    checks: Dict[str, str]
    timestamp: datetime
```

### SQLAlchemy Models (Database)

```python
from sqlalchemy import Column, String, Boolean, Integer, Text, TIMESTAMP, UUID, Enum, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.declarative import declarative_base
import enum

Base = declarative_base()

class ChannelEnum(str, enum.Enum):
    EMAIL = "email"
    PUSH = "push"

class StatusEnum(str, enum.Enum):
    SENT = "sent"
    FAILED = "failed"
    PENDING = "pending"

class Template(Base):
    __tablename__ = "templates"
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    template_id = Column(String(255), nullable=False)
    channel = Column(Enum(ChannelEnum), nullable=False)
    subject = Column(Text, nullable=False)
    body = Column(Text, nullable=False)
    metadata = Column(JSONB, default={})
    version = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(TIMESTAMP, nullable=False, server_default=text("NOW()"))
    updated_at = Column(TIMESTAMP, nullable=False, server_default=text("NOW()"))
    
    __table_args__ = (
        Index('idx_templates_template_id_active', 'template_id', 
              postgresql_where=(is_active == True), unique=True),
    )

class DeliveryLog(Base):
    __tablename__ = "delivery_logs"
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    template_id = Column(String(255), nullable=False)
    channel = Column(Enum(ChannelEnum), nullable=False)
    provider = Column(String(100), nullable=False)
    device_token = Column(String(255))
    status = Column(Enum(StatusEnum), nullable=False, index=True)
    provider_message_id = Column(String(255))
    provider_response = Column(JSONB)
    sent_at = Column(TIMESTAMP)
    created_at = Column(TIMESTAMP, nullable=False, server_default=text("NOW()"), index=True)

class UserPreference(Base):
    __tablename__ = "user_preferences"
    
    id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), nullable=False, index=True)
    channel = Column(Enum(ChannelEnum), nullable=False)
    enabled = Column(Boolean, nullable=False, default=True)
    metadata = Column(JSONB, default={})
    created_at = Column(TIMESTAMP, nullable=False, server_default=text("NOW()"))
    updated_at = Column(TIMESTAMP, nullable=False, server_default=text("NOW()"))
    
    __table_args__ = (
        UniqueConstraint('user_id', 'channel', name='uq_user_channel'),
    )
```



## Error Handling

### Error Response Structure

All API errors follow a consistent format:

```python
class ErrorDetail(BaseModel):
    code: str
    message: str
    details: Optional[Dict[str, Any]] = None
    request_id: UUID4

class ErrorResponse(BaseModel):
    error: ErrorDetail
```

### Error Codes and HTTP Status Mapping

| Error Code | HTTP Status | Description | Retry? |
|------------|-------------|-------------|--------|
| INVALID_REQUEST | 400 | Malformed request body or validation failure | No |
| TEMPLATE_NOT_FOUND | 400 | Template does not exist | No |
| USER_NOT_FOUND | 400 | User does not exist | No |
| CHANNEL_DISABLED | 400 | User opted out of channel | No |
| INVALID_TOKEN | 401 | JWT invalid or expired | No |
| FORBIDDEN | 403 | User not authorized for resource | No |
| NOT_FOUND | 404 | Resource not found | No |
| RATE_LIMIT_EXCEEDED | 429 | Too many requests | Yes (after backoff) |
| INTERNAL_ERROR | 500 | Unexpected server error | Yes |
| SERVICE_UNAVAILABLE | 503 | Service degraded (DB/Redis down) | Yes |
| PROVIDER_ERROR | 500 | External provider failure | Yes |
| DATABASE_ERROR | 500 | Database connection/query failed | Yes |
| REDIS_ERROR | 500 | Redis connection failed | Yes |
| INVALID_DEVICE_TOKEN | 400 | Push token invalid or expired | No |

### Provider Error Mapping

#### Mailjet Errors
```python
MAILJET_ERROR_MAP = {
    400: ("INVALID_REQUEST", "Invalid email or parameters", False),
    401: ("PROVIDER_ERROR", "Mailjet authentication failed", False),
    429: ("RATE_LIMIT_EXCEEDED", "Mailjet rate limit exceeded", True),
    500: ("PROVIDER_ERROR", "Mailjet server error", True),
    502: ("PROVIDER_ERROR", "Mailjet bad gateway", True),
    503: ("PROVIDER_ERROR", "Mailjet service unavailable", True),
    504: ("PROVIDER_ERROR", "Mailjet gateway timeout", True),
}
```

#### OneSignal Errors
```python
ONESIGNAL_ERROR_MAP = {
    400: ("INVALID_DEVICE_TOKEN", "Invalid device token or payload", False),
    401: ("PROVIDER_ERROR", "OneSignal authentication failed", False),
    404: ("USER_NOT_FOUND", "User or device not found", False),
    429: ("RATE_LIMIT_EXCEEDED", "OneSignal rate limit exceeded", True),
    500: ("PROVIDER_ERROR", "OneSignal server error", True),
    502: ("PROVIDER_ERROR", "OneSignal bad gateway", True),
    503: ("PROVIDER_ERROR", "OneSignal service unavailable", True),
}
```

### Exception Handling Strategy

```python
# FastAPI exception handlers
@app.exception_handler(ValidationError)
async def validation_exception_handler(request: Request, exc: ValidationError):
    return JSONResponse(
        status_code=400,
        content={
            "error": {
                "code": "INVALID_REQUEST",
                "message": "Request validation failed",
                "details": exc.errors(),
                "request_id": request.state.request_id
            }
        }
    )

@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": {
                "code": "RATE_LIMIT_EXCEEDED",
                "message": str(exc),
                "details": {"retry_after": exc.retry_after},
                "request_id": request.state.request_id
            }
        }
    )

# Celery task error handling
@shared_task(bind=True, max_retries=3, autoretry_for=(ProviderError, NetworkError))
def send_email_task(self, **kwargs):
    try:
        # Task logic
        pass
    except NonRetryableError as exc:
        # Log and move to DLQ
        logger.error(f"Non-retryable error: {exc}")
        publish_to_dlq(kwargs, exc)
        raise
    except RetryableError as exc:
        # Retry with exponential backoff
        countdown = 60 * (2 ** self.request.retries)
        raise self.retry(exc=exc, countdown=countdown)
```



## Testing Strategy

### Unit Tests (pytest)

**Coverage Target**: 80%

**Test Categories**:

1. **Template Rendering Tests**
```python
def test_render_email_template_with_variables():
    template = Template(body="Hello {name}, your code is {code}")
    data = {"name": "John", "code": "123456"}
    result = template_service.render(template, data)
    assert result == "Hello John, your code is 123456"

def test_render_template_with_missing_variable():
    template = Template(body="Hello {name}, your code is {code}")
    data = {"name": "John"}  # Missing 'code'
    result = template_service.render(template, data)
    assert result == "Hello John, your code is "
```

2. **Rate Limiting Tests**
```python
@pytest.mark.asyncio
async def test_otp_rate_limit_10_minutes():
    user_id = uuid4()
    # Send 3 OTPs - should succeed
    for i in range(3):
        result = await rate_limiter.check_otp_rate_limit(user_id)
        assert result.allowed is True
    
    # 4th OTP should be rejected
    result = await rate_limiter.check_otp_rate_limit(user_id)
    assert result.allowed is False
    assert result.retry_after > 0
```

3. **Pydantic Validation Tests**
```python
def test_notification_request_validation():
    # Valid request
    request = NotificationRequest(
        user_id=uuid4(),
        template_id="welcome_email",
        channel="email",
        data={"name": "John"}
    )
    assert request.priority == "default"
    
    # Invalid channel
    with pytest.raises(ValidationError):
        NotificationRequest(
            user_id=uuid4(),
            template_id="welcome_email",
            channel="sms",  # Invalid
            data={}
        )
```

4. **Retry Logic Tests**
```python
def test_email_retry_backoff_schedule():
    retry_manager = RetryManager(max_attempts=3)
    
    assert retry_manager.get_backoff(attempt=0) == 0  # Immediate
    assert retry_manager.get_backoff(attempt=1) == 120  # 2 minutes
    assert retry_manager.get_backoff(attempt=2) == 600  # 10 minutes
```

5. **Circuit Breaker Tests**
```python
def test_circuit_breaker_opens_after_threshold():
    circuit = CircuitBreaker(threshold=5, timeout=30)
    
    # Record 5 failures
    for i in range(5):
        circuit.record_failure()
    
    assert circuit.is_open() is True
    assert circuit.can_attempt() is False
```

### Integration Tests

**Test Scope**: End-to-end flows with real database and Redis

1. **Notification Flow Tests**
```python
@pytest.mark.asyncio
async def test_send_email_notification_end_to_end(
    test_client, test_db, mock_mailjet
):
    # Setup: Create template in database
    template = await create_test_template(test_db, "welcome_email")
    
    # Execute: Send notification
    response = await test_client.post("/notify", json={
        "user_id": str(uuid4()),
        "template_id": "welcome_email",
        "channel": "email",
        "data": {"name": "John"}
    })
    
    # Assert: Response is correct
    assert response.status_code == 200
    data = response.json()
    assert "notification_id" in data
    
    # Assert: Mailjet was called
    assert mock_mailjet.send.called
    
    # Assert: Delivery log was created
    logs = await test_db.execute(
        select(DeliveryLog).where(DeliveryLog.user_id == user_id)
    )
    assert len(logs) == 1
    assert logs[0].status == "sent"
```

2. **Event Consumption Tests**
```python
@pytest.mark.asyncio
async def test_consume_user_created_event(test_redis, test_db, mock_mailjet):
    # Setup: Publish event to Redis Stream
    event = {
        "type": "user.created",
        "user_id": str(uuid4()),
        "email": "test@example.com",
        "name": "John Doe"
    }
    await test_redis.xadd("platform.events", event)
    
    # Execute: Consume event
    await consume_events_once()
    
    # Assert: Welcome email was sent
    assert mock_mailjet.send.called
    call_args = mock_mailjet.send.call_args
    assert "Welcome" in call_args["subject"]
```

3. **Rate Limiting Integration Tests**
```python
@pytest.mark.asyncio
async def test_rate_limit_enforcement(test_client, test_redis):
    user_id = uuid4()
    
    # Send 3 OTPs successfully
    for i in range(3):
        response = await test_client.post("/notify", json={
            "user_id": str(user_id),
            "template_id": "otp_email",
            "channel": "email",
            "data": {"code": "123456"}
        })
        assert response.status_code == 200
    
    # 4th OTP should be rate limited
    response = await test_client.post("/notify", json={
        "user_id": str(user_id),
        "template_id": "otp_email",
        "channel": "email",
        "data": {"code": "123456"}
    })
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
```

### Load Testing (Locust)

**Scenarios**:

1. **Sustained Load Test**
```python
class NotificationUser(HttpUser):
    wait_time = between(1, 3)
    
    @task
    def send_notification(self):
        self.client.post("/notify", json={
            "user_id": str(uuid4()),
            "template_id": "trip_update",
            "channel": "push",
            "data": {"status": "started"}
        }, headers={"Authorization": f"Bearer {self.token}"})

# Target: 100 notifications/second sustained for 10 minutes
# Success criteria: p95 < 500ms, error rate < 1%
```

2. **Burst Load Test**
```python
# Target: 500 notifications/second burst for 1 minute
# Success criteria: p95 < 1000ms, error rate < 5%
```

3. **Concurrent API Requests**
```python
# Target: 1000 concurrent users
# Success criteria: No connection errors, p95 < 2000ms
```

### Provider Testing

**Mock Providers for Development**:

```python
class MockMailjetClient:
    def __init__(self, fail_rate=0.0):
        self.fail_rate = fail_rate
        self.calls = []
    
    def send(self, data):
        self.calls.append(data)
        if random.random() < self.fail_rate:
            raise MailjetError(status_code=500)
        return MockResponse(status_code=200, data={"MessageID": "12345"})

class MockOneSignalClient:
    def __init__(self, fail_rate=0.0):
        self.fail_rate = fail_rate
        self.calls = []
    
    async def send_notification(self, payload):
        self.calls.append(payload)
        if random.random() < self.fail_rate:
            raise OneSignalError(status_code=500)
        return {"id": "notification-id", "recipients": 1}
```

**Sandbox Testing**:
- Use Mailjet test mode with + addressing (e.g., test+123@example.com)
- Use OneSignal "Test Users" segment for push testing
- Validate provider responses match expected schema



## Security Considerations

### Authentication and Authorization

**JWT Validation Flow**:
```
1. Extract JWT from Authorization header (Bearer token)
2. Verify signature using shared JWT_SECRET
3. Check expiration timestamp
4. Extract user_id and roles from claims
5. Store user context in request state
```

**Authorization Rules**:
- `/notify` endpoint: Any authenticated user or service
- `/delivery-logs/{user_id}`: User can only query their own logs unless role is "admin"
- `/health` endpoint: No authentication required

**Service-to-Service Authentication**:
```python
# Generate service JWT for calling User Management Service
def generate_service_jwt() -> str:
    payload = {
        "sub": "notification-service",
        "role": "service",
        "exp": datetime.utcnow() + timedelta(minutes=5)
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")
```

### Data Protection

**PII Encryption**:
- Email addresses in delivery_logs encrypted at rest using PostgreSQL pgcrypto
- Device tokens hashed before logging using SHA-256
- Template data sanitized to remove sensitive fields before logging

```python
# Encrypt email before storing
encrypted_email = func.pgp_sym_encrypt(email, encryption_key)

# Decrypt when querying
decrypted_email = func.pgp_sym_decrypt(delivery_log.email, encryption_key)
```

**Data Sanitization**:
```python
SENSITIVE_FIELDS = ["password", "ssn", "credit_card", "api_key"]

def sanitize_template_data(data: dict) -> dict:
    sanitized = data.copy()
    for field in SENSITIVE_FIELDS:
        if field in sanitized:
            sanitized[field] = "[REDACTED]"
    return sanitized
```

### Rate Limiting

**Implementation**:
```python
async def check_rate_limit(user_id: UUID, limit: int, window: int) -> bool:
    key = f"ratelimit:otp:{user_id}:{window}"
    
    # Atomic increment with TTL
    pipe = redis.pipeline()
    pipe.incr(key)
    pipe.expire(key, window)
    results = await pipe.execute()
    
    count = results[0]
    return count <= limit
```

**Rate Limit Headers**:
```python
# Include rate limit info in response headers
response.headers["X-RateLimit-Limit"] = str(limit)
response.headers["X-RateLimit-Remaining"] = str(limit - count)
response.headers["X-RateLimit-Reset"] = str(reset_timestamp)
```

### Secrets Management

**Environment Variables**:
```bash
# Never commit to Git
MAILJET_API_KEY=your_mailjet_key
MAILJET_SECRET_KEY=your_mailjet_secret
ONESIGNAL_API_KEY=your_onesignal_key
JWT_SECRET=shared_secret_with_gateway
DB_PASSWORD=strong_random_password
```

**Loading Secrets**:
```python
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    mailjet_api_key: str
    mailjet_secret_key: str
    onesignal_api_key: str
    jwt_secret: str
    database_url: str
    
    class Config:
        env_file = ".env"
        case_sensitive = False

settings = Settings()
```

### TLS/SSL

- All external API calls use HTTPS (TLS 1.3)
- Redis connection to API Gateway uses TLS
- PostgreSQL connection uses SSL mode "require"

```python
# Redis TLS configuration
redis_client = redis.from_url(
    REDIS_URL,
    ssl=True,
    ssl_cert_reqs="required"
)

# PostgreSQL SSL configuration
DATABASE_URL = "postgresql+asyncpg://user:pass@host/db?ssl=require"
```

## Monitoring and Observability

### Structured Logging

**Log Format**:
```json
{
  "timestamp": "2025-11-16T10:30:00.123Z",
  "level": "INFO",
  "logger": "notification_service",
  "message": "Notification sent successfully",
  "context": {
    "notification_id": "550e8400-e29b-41d4-a716-446655440000",
    "user_id": "123e4567-e89b-12d3-a456-426614174000",
    "channel": "email",
    "template_id": "welcome_email",
    "provider": "mailjet",
    "duration_ms": 245,
    "request_id": "req-abc123"
  },
  "trace_id": "trace-xyz789"
}
```

**Log Levels**:
- **DEBUG**: Request/response payloads (dev only)
- **INFO**: Notification sent, event consumed, template rendered
- **WARN**: Retry attempts, rate limit hits, circuit breaker open
- **ERROR**: Provider failures, database errors, unhandled exceptions

**Implementation**:
```python
import structlog

logger = structlog.get_logger()

# Bind context to logger
logger = logger.bind(
    notification_id=notification_id,
    user_id=user_id,
    channel=channel
)

# Log with context
logger.info("notification_sent", 
    provider="mailjet",
    duration_ms=245
)
```

### Prometheus Metrics

**Metric Definitions**:

```python
from prometheus_client import Counter, Histogram, Gauge

# Delivery metrics
notifications_sent_total = Counter(
    'notifications_sent_total',
    'Total notifications sent',
    ['channel', 'status']
)

notifications_delivery_duration = Histogram(
    'notifications_delivery_duration_seconds',
    'Notification delivery duration',
    ['channel'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
)

notifications_retry_attempts = Counter(
    'notifications_retry_attempts_total',
    'Total retry attempts',
    ['channel']
)

# Provider metrics
provider_requests_total = Counter(
    'provider_requests_total',
    'Total provider API requests',
    ['provider', 'status']
)

provider_response_time = Histogram(
    'provider_response_time_seconds',
    'Provider API response time',
    ['provider'],
    buckets=[0.1, 0.5, 1.0, 2.0, 5.0]
)

# System metrics
celery_workers_active = Gauge(
    'celery_workers_active',
    'Number of active Celery workers'
)

celery_queue_length = Gauge(
    'celery_queue_length',
    'Number of tasks in queue',
    ['queue']
)

notifications_dlq_size = Gauge(
    'notifications_dlq_size',
    'Number of messages in DLQ'
)
```

**Metrics Endpoint**:
```python
from prometheus_client import generate_latest

@app.get("/metrics")
async def metrics():
    return Response(
        content=generate_latest(),
        media_type="text/plain"
    )
```

### Distributed Tracing

**OpenTelemetry Integration**:

```python
from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.instrumentation.redis import RedisInstrumentor

# Initialize tracer
tracer = trace.get_tracer(__name__)

# Instrument FastAPI
FastAPIInstrumentor.instrument_app(app)

# Instrument SQLAlchemy
SQLAlchemyInstrumentor().instrument(engine=engine)

# Instrument Redis
RedisInstrumentor().instrument()

# Manual span creation
async def send_notification(notification_id: UUID):
    with tracer.start_as_current_span("send_notification") as span:
        span.set_attribute("notification.id", str(notification_id))
        span.set_attribute("notification.channel", channel)
        
        # Nested span for template rendering
        with tracer.start_as_current_span("render_template"):
            template = await render_template(template_id, data)
        
        # Nested span for provider call
        with tracer.start_as_current_span("provider_api_call"):
            result = await provider.send(template)
```

**Trace Propagation**:
```python
# Extract trace context from incoming request
from opentelemetry.propagate import extract

context = extract(request.headers)

# Inject trace context into outgoing request
from opentelemetry.propagate import inject

headers = {}
inject(headers)
response = await httpx.post(url, headers=headers)
```

### Alerting

**Critical Alerts (PagerDuty)**:
- Service health check failing for > 2 minutes
- Database connection pool exhausted
- Redis connection lost
- All Celery workers down
- DLQ size > 1000 messages

**Warning Alerts (Slack)**:
- Email delivery failure rate > 5% (5-minute window)
- Push delivery failure rate > 10% (5-minute window)
- Circuit breaker opened
- OTP rate limit hit > 50 times/hour
- Provider response time p95 > 2 seconds

**Alert Configuration**:
```yaml
# Prometheus AlertManager rules
groups:
  - name: notification_service
    rules:
      - alert: HighEmailFailureRate
        expr: rate(notifications_sent_total{channel="email",status="failed"}[5m]) > 0.05
        for: 5m
        labels:
          severity: warning
        annotations:
          summary: "High email failure rate detected"
          
      - alert: DLQSizeExceeded
        expr: notifications_dlq_size > 1000
        for: 1m
        labels:
          severity: critical
        annotations:
          summary: "DLQ size exceeded threshold"
```



## Deployment Architecture

### Container Configuration

**Dockerfile**:
```dockerfile
FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    postgresql-client \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini .

# Create non-root user
RUN useradd -m -u 1000 appuser && chown -R appuser:appuser /app
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD python -c "import requests; requests.get('http://localhost:8000/health')"

# Default command (can be overridden)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Docker Compose (Development)

```yaml
version: '3.8'

services:
  api:
    build: .
    ports:
      - "8000:8000"
    environment:
      - APP_ENV=development
      - DATABASE_URL=postgresql+asyncpg://postgres:password@db:5432/notifications
      - REDIS_URL=redis://redis:6379/0
      - CELERY_BROKER_URL=redis://redis:6379/1
    depends_on:
      - db
      - redis
    volumes:
      - ./app:/app/app
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

  worker:
    build: .
    environment:
      - APP_ENV=development
      - DATABASE_URL=postgresql+asyncpg://postgres:password@db:5432/notifications
      - REDIS_URL=redis://redis:6379/0
      - CELERY_BROKER_URL=redis://redis:6379/1
    depends_on:
      - db
      - redis
    command: celery -A app.celery worker --loglevel=info --concurrency=4

  beat:
    build: .
    environment:
      - APP_ENV=development
      - DATABASE_URL=postgresql+asyncpg://postgres:password@db:5432/notifications
      - REDIS_URL=redis://redis:6379/0
      - CELERY_BROKER_URL=redis://redis:6379/1
    depends_on:
      - db
      - redis
    command: celery -A app.celery beat --loglevel=info

  db:
    image: postgres:15-alpine
    environment:
      - POSTGRES_DB=notifications
      - POSTGRES_USER=postgres
      - POSTGRES_PASSWORD=password
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### Production Deployment (DigitalOcean Droplet)

**System Architecture**:
```
┌─────────────────────────────────────────────┐
│         DigitalOcean Droplet                │
│                                             │
│  ┌──────────────────────────────────────┐  │
│  │  Nginx (Reverse Proxy)               │  │
│  │  - SSL termination                   │  │
│  │  - Rate limiting                     │  │
│  │  - Load balancing                    │  │
│  └──────────────────────────────────────┘  │
│                    │                        │
│  ┌──────────────────────────────────────┐  │
│  │  FastAPI (Port 8000)                 │  │
│  │  - 2 Uvicorn workers                 │  │
│  └──────────────────────────────────────┘  │
│                                             │
│  ┌──────────────────────────────────────┐  │
│  │  Celery Workers                      │  │
│  │  - 2 worker processes                │  │
│  │  - Concurrency: 10 per worker        │  │
│  └──────────────────────────────────────┘  │
│                                             │
│  ┌──────────────────────────────────────┐  │
│  │  Celery Beat (Scheduler)             │  │
│  └──────────────────────────────────────┘  │
│                                             │
│  ┌──────────────────────────────────────┐  │
│  │  PostgreSQL 15                       │  │
│  │  - Local instance                    │  │
│  │  - Daily backups                     │  │
│  └──────────────────────────────────────┘  │
│                                             │
│  Redis Client → API Gateway Redis         │
└─────────────────────────────────────────────┘
```

**Nginx Configuration**:
```nginx
upstream fastapi_backend {
    server 127.0.0.1:8000;
    server 127.0.0.1:8001;
}

server {
    listen 80;
    server_name notifications.example.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name notifications.example.com;

    ssl_certificate /etc/letsencrypt/live/notifications.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/notifications.example.com/privkey.pem;

    # Rate limiting
    limit_req_zone $binary_remote_addr zone=api_limit:10m rate=60r/m;
    limit_req zone=api_limit burst=10 nodelay;

    location / {
        proxy_pass http://fastapi_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Timeouts
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    location /health {
        proxy_pass http://fastapi_backend;
        access_log off;
    }

    location /metrics {
        proxy_pass http://fastapi_backend;
        allow 10.0.0.0/8;  # Internal network only
        deny all;
    }
}
```

**Systemd Service Files**:

```ini
# /etc/systemd/system/notification-api.service
[Unit]
Description=Notification Service API
After=network.target postgresql.service

[Service]
Type=simple
User=appuser
WorkingDirectory=/opt/notification-service
Environment="PATH=/opt/notification-service/venv/bin"
EnvironmentFile=/opt/notification-service/.env
ExecStart=/opt/notification-service/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```ini
# /etc/systemd/system/notification-worker.service
[Unit]
Description=Notification Service Celery Worker
After=network.target postgresql.service

[Service]
Type=simple
User=appuser
WorkingDirectory=/opt/notification-service
Environment="PATH=/opt/notification-service/venv/bin"
EnvironmentFile=/opt/notification-service/.env
ExecStart=/opt/notification-service/venv/bin/celery -A app.celery worker --loglevel=info --concurrency=10
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### Database Migrations

**Alembic Configuration**:

```python
# alembic/env.py
from app.models import Base
from app.config import settings

config.set_main_option("sqlalchemy.url", settings.database_url)

def run_migrations_online():
    connectable = create_async_engine(settings.database_url)
    
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

def do_run_migrations(connection):
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        compare_server_default=True
    )
    
    with context.begin_transaction():
        context.run_migrations()
```

**Migration Workflow**:
```bash
# Create new migration
alembic revision --autogenerate -m "Add delivery_logs table"

# Review generated migration
cat alembic/versions/xxx_add_delivery_logs_table.py

# Apply migration
alembic upgrade head

# Rollback if needed
alembic downgrade -1
```

### Backup and Recovery

**Database Backup**:
```bash
#!/bin/bash
# /opt/notification-service/scripts/backup-db.sh

BACKUP_DIR="/opt/backups/notifications"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/notifications_$TIMESTAMP.sql.gz"

# Create backup
pg_dump -h localhost -U postgres notifications | gzip > $BACKUP_FILE

# Keep only last 7 days
find $BACKUP_DIR -name "notifications_*.sql.gz" -mtime +7 -delete

# Upload to S3 (optional)
aws s3 cp $BACKUP_FILE s3://backups/notifications/
```

**Cron Schedule**:
```cron
# Daily backup at 2 AM
0 2 * * * /opt/notification-service/scripts/backup-db.sh
```

### Scaling Considerations

**Horizontal Scaling**:
- Add more Celery workers to handle increased load
- Use Redis Sentinel for Redis high availability
- Consider managed PostgreSQL (DigitalOcean Managed Database) for better scaling

**Vertical Scaling**:
- Increase droplet size for more CPU/memory
- Adjust connection pool sizes accordingly
- Monitor resource usage via Prometheus

**Performance Optimization**:
- Enable PostgreSQL query caching
- Use Redis for template caching (5-minute TTL)
- Implement connection pooling for external API calls
- Use async/await throughout for non-blocking I/O

