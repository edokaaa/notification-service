

# ** TPRD – Notification Microservice (Email, Push via OneSignal)**

**Service:** `rmc-notifications`
**Channels:** Email, Push
**Dependencies:** 
* Redis (hosted within API Gateway microservice)
* PostgreSQL (dedicated database for this service)

# **1. Executive Summary**

The Notification Service centralizes the delivery of **email, and push notifications** across the entire platform. It processes both synchronous notification requests (API calls) and asynchronous domain events (Redis Streams), using templates, user preferences, and multi-provider redundancy for reliable delivery.

## **Technology Stack**

* **Language:** Python 3.11+
* **Web Framework:** FastAPI
* **Task Queue:** Celery
* **Message Broker:** Redis (hosted in API Gateway)
* **Result Backend:** Redis
* **Database:** PostgreSQL (dedicated instance for this service)

This service **does NOT host its own Redis**; instead, it **depends on the Redis cluster provided by the API Gateway microservice**, which functions as the shared messaging backbone for the entire platform.

Push notifications are integrated using **OneSignal**, a multi-channel push provider that handles FCM, APNs, and web push through a unified API.

---

# **2. Scope & Goals**

## **In Scope**

* Email, and Push (OneSignal) delivery
* Push notification orchestration via OneSignal
* Unified `/notify` endpoint
* Event-driven notifications via Redis Streams
* Templates for email/SMS/push
* OTP delivery (SMS/email)
* KYC notifications
* Booking/trip lifecycle notifications
* SOS/Incident notifications
* Delivery logs + provider response storage
* Retry/fallback logic
* Channel preference enforcement

## **Out of Scope**

* Push topic subscriptions UI (Future)
* Template editor UI (Future)
* Multi-language templating (Future)



# **3. Architectural Updates (Important)**

## **Database Architecture**

### **PostgreSQL (Dedicated)**

The service **deploys its own PostgreSQL database** for:

* **Template storage** (email/push templates with versioning)
* **Delivery logs** (notification history, provider responses)
* **User preferences** (channel preferences, opt-outs)
* **Audit trails** (notification attempts, failures, retries)

This ensures:

* Data isolation and service autonomy
* Independent scaling and backup strategies
* Service-specific schema evolution

### **Database Schema Ownership**

* Managed via Alembic migrations
* Async queries using SQLAlchemy + asyncpg
* Connection pooling for FastAPI and Celery workers

## **Redis Architecture**

The service **does not deploy Redis**.
Instead:

### **Redis is deployed within the API Gateway microservice**, and:

* **rmc-notifications uses it remotely**
* API Gateway redis cluster hosts:

  * Redis Streams (event bus)
  * Queues for async jobs
  * TTL-based OTP rate limits
  * Deduplication keys
  * Retry queues

This ensures:

* Single source of truth for system events
* Lower operational overhead
* Consistency across microservices

## **Push Notifications (OneSignal)**

Push notifications rely on **OneSignal**, which unifies:

* **FCM** (Android)
* **APNs** (iOS)
* **Web push** (Browser)
* **Topic-based notifications**
* **Device registration**

Push events are sent through:

* **OneSignal direct API** for user/device messages
* **OneSignal topic API** for global messages (future)

---

# **4. Responsibilities of rmc-notifications**

### **Core Responsibilities (Updated)**

* Template rendering for email/push
* Delivery via:

  * **Email providers:** mailjet
  * **Push:** OneSignal
* Event consumption via Redis Streams (from API gateway Redis)
* Logging and storage of messages + provider responses
* Managing rate limits (OTP) using shared Redis keys
* Fallback and retry pipeline using Redis Streams
* Emitting `notification.sent` and `notification.failed`

---

# **5. API Endpoints**

## **POST /notify**

Unified endpoint for email and push notifications.

**Authentication:** Required (JWT via API Gateway)

**Request Body:**

```json
{
  "user_id": "UUID",
  "template_id": "string",
  "channel": "email | push",
  "data": {
    // Template variables
  },
  "priority": "high | default | low"  // Optional, defaults to "default"
}
```

**Response (200 OK):**

```json
{
  "notification_id": "UUID",
  "status": "queued | sent",
  "channel": "email",
  "queued_at": "2025-11-16T10:30:00Z"
}
```

**Error Responses:**

* `400 Bad Request` - Invalid request body or template not found
* `401 Unauthorized` - Missing or invalid JWT
* `429 Too Many Requests` - Rate limit exceeded
* `500 Internal Server Error` - Service error

---

## **GET /health**

Health check endpoint for load balancers and monitoring.

**Authentication:** None

**Response (200 OK):**

```json
{
  "status": "healthy",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "celery_workers": "ok"
  },
  "timestamp": "2025-11-16T10:30:00Z"
}
```

**Response (503 Service Unavailable):**

```json
{
  "status": "unhealthy",
  "checks": {
    "database": "ok",
    "redis": "failed",
    "celery_workers": "degraded"
  }
}
```

---

## **GET /delivery-logs/{user_id}**

Query notification delivery history for a user.

**Authentication:** Required (JWT via API Gateway)

**Query Parameters:**

* `channel` (optional): Filter by channel (email, push)
* `status` (optional): Filter by status (sent, failed, pending)
* `from_date` (optional): ISO 8601 date
* `to_date` (optional): ISO 8601 date
* `limit` (optional): Max results (default: 50, max: 200)
* `offset` (optional): Pagination offset

**Response (200 OK):**

```json
{
  "user_id": "UUID",
  "total": 150,
  "logs": [
    {
      "id": "UUID",
      "template_id": "trip_accepted_push",
      "channel": "push",
      "status": "sent",
      "sent_at": "2025-11-16T10:30:00Z",
      "provider": "OneSignal"
    }
  ]
}
```

---

# **6. Channels & Providers (Updated)**

## **Email Providers**

* Primary: mailjet

## **Push Notifications**

* **OneSignal → FCM/APNs/Web Push**

---

# **7. Events Consumed**

From Redis Streams (hosted in API Gateway service), including:

* `user.created`
* `user.kyc.updated`
* `booking.created`
* `dispatch.offered`
* `dispatch.accepted`
* `trip.created`
* `trip.ended`
* `incident.reported`

Notifications are triggered based on mapping rules.

---

# **8. Data Model (PostgreSQL Schema)**

All tables are stored in the **dedicated PostgreSQL database** for this service.

### **templates Table**

Includes channel type (email/push)

| Field       | Type      | Notes                 |
| ----------- | --------- | --------------------- |
| id          | uuid      | primary key           |
| template_id | string    | slug (unique)         |
| channel     | enum      | email, push           |
| subject     | text      | used by email/push    |
| body        | text      | supports placeholders |
| metadata    | jsonb     | push-specific fields  |
| version     | int       | versioning            |
| is_active   | boolean   | template status       |
| created_at  | timestamp | —                     |
| updated_at  | timestamp | —                     |

### **delivery_logs Table**

Includes push-specific provider responses (OneSignal)

| Field               | Type      | Notes                   |
| ------------------- | --------- | ----------------------- |
| id                  | uuid      | primary key             |
| user_id             | uuid      | recipient               |
| template_id         | string    | template used           |
| channel             | enum      | email, push             |
| provider            | string    | email/push provider     |
| device_token        | string    | For push                |
| status              | enum      | sent, failed, pending   |
| provider_message_id | string    | returned from provider  |
| provider_response   | jsonb     | raw JSON                |
| sent_at             | timestamp | delivery timestamp      |
| created_at          | timestamp | —                       |

### **user_preferences Table**

| Field       | Type      | Notes                      |
| ----------- | --------- | -------------------------- |
| id          | uuid      | primary key                |
| user_id     | uuid      | user identifier (indexed)  |
| channel     | enum      | email, push                |
| enabled     | boolean   | opt-in/opt-out             |
| metadata    | jsonb     | additional preferences     |
| created_at  | timestamp | —                          |
| updated_at  | timestamp | —                          |

**Indexes:**
* `idx_delivery_logs_user_id` on `delivery_logs(user_id)`
* `idx_delivery_logs_created_at` on `delivery_logs(created_at)`
* `idx_user_preferences_user_id` on `user_preferences(user_id)`
* `idx_templates_template_id` on `templates(template_id)`

---

# **9. Push Notification Workflows**

## **Push Trigger Scenarios**

* Driver accepted trip → notify rider
* Trip started → notify user
* Trip ended → notify user
* Incident alert → notify Ops team

## **Push Delivery Flow**

1. rmc-notifications receives event or API call
2. Fetch user device tokens from user-management service
3. Select appropriate push template
4. Render and send via **OneSignal push API**
5. Log delivery
6. Emit `notification.sent`

---

# **10. Redis Usage (Important Update)**

Since Redis is deployed in API Gateway:

### **rmc-notifications uses the shared Redis for:**

* Redis Streams (event ingestion)
* Background job queues
* OTP throttle keys
* Deduplication keys
* Retry queues
* Push batching queues (optional feature)

---

# **11. Retry & Fallback Logic**

## **Retry Strategy**

### **Email Notifications**

* **Max Attempts:** 3
* **Backoff Schedule:**
  * Attempt 1: Immediate
  * Attempt 2: 2 minutes after failure
  * Attempt 3: 10 minutes after failure
* **Retry Conditions:**
  * Network timeouts
  * Provider 5xx errors
  * Rate limit errors (429)
* **No Retry Conditions:**
  * Invalid email address (400)
  * Authentication failures (401)
  * Template not found

### **Push Notifications**

* **Max Attempts:** 3
* **Backoff Schedule:**
  * Attempt 1: Immediate
  * Attempt 2: 1 minute after failure
  * Attempt 3: 5 minutes after failure
* **Retry Conditions:**
  * Network timeouts
  * OneSignal 5xx errors
  * Temporary device unavailability
* **No Retry Conditions:**
  * Invalid device token (remove from user profile)
  * User unsubscribed
  * App uninstalled

## **Dead Letter Queue (DLQ)**

After max retry attempts:

* Failed notifications moved to `notifications.dlq` Redis Stream
* DLQ retention: 7 days
* Manual investigation required

## **Fallback Logic**

### **Email Provider Fallback**

Currently single provider (Mailjet). Future implementation:

* Primary: Mailjet
* Fallback: SMTP2GO (if Mailjet fails 3 times in 5 minutes)
* Circuit breaker: 30-second cooldown before retry

### **Device Token Cleanup**

* Invalid push tokens automatically removed from user profile
* User-management service notified via event: `notification.device_invalid`

---

# **12. Security**

## **Authentication & Authorization**

* **API Authentication:** JWT tokens issued by API Gateway
* **Token Validation:** Service validates JWT signature and expiry
* **User Context:** Extracts `user_id` and `roles` from JWT claims
* **Authorization Rules:**
  * Users can only query their own delivery logs
  * Admin role can query any user's logs
  * System services can send notifications on behalf of users

## **Secrets Management (MVP)**

### **Storage**

All secrets stored in `.env` file on the droplet:

```bash
# .env (NEVER commit to Git!)
MAILJET_API_KEY=your_mailjet_key
MAILJET_SECRET_KEY=your_mailjet_secret
OneSignal_API_KEY=your_OneSignal_key
JWT_SECRET=shared_secret_with_gateway
DB_PASSWORD=strong_random_password_here
GATEWAY_REDIS_HOST=api-gateway-droplet-ip
```


## **Rate Limiting**

### **Per-User Rate Limits**

* **OTP Notifications:**
  * Max 3 OTPs per 10 minutes per user
  * Max 10 OTPs per hour per user
  * Enforced via Redis TTL keys: `ratelimit:otp:{user_id}`

* **General Notifications:**
  * Max 100 notifications per hour per user
  * Max 500 notifications per day per user

### **Per-IP Rate Limits (API Gateway)**

* Max 60 requests per minute per IP
* Enforced at gateway level

### **Provider Rate Limits**

* **Mailjet:** 200 emails/second (configured in Celery)
* **OneSignal:** 1000 push/second (configured in Celery)

## **Data Protection**

### **PII Handling**

* **Email addresses:** Encrypted at rest in delivery logs
* **Phone numbers:** Not stored (OTP sent via user-service)
* **Device tokens:** Hashed in logs for privacy
* **Template data:** Sanitized before logging (no sensitive fields)

### **Data Retention**

* **Delivery logs:** 90 days
* **Failed notifications (DLQ):** 7 days
* **Templates:** Indefinite (versioned)
* **User preferences:** Indefinite (until user deletion)

### **Encryption**

* **In Transit:** TLS 1.3 for all external API calls
* **At Rest:** PostgreSQL encryption enabled
* **Redis:** TLS connection to API Gateway Redis


# **13. Error Handling**

## **Error Response Format**

All API errors follow this structure:

```json
{
  "error": {
    "code": "TEMPLATE_NOT_FOUND",
    "message": "Template 'welcome_email' does not exist",
    "details": {
      "template_id": "welcome_email"
    },
    "request_id": "UUID"
  }
}
```

## **HTTP Status Codes**

* `200 OK` - Notification queued/sent successfully
* `400 Bad Request` - Invalid request body, template not found, validation error
* `401 Unauthorized` - Missing or invalid JWT
* `403 Forbidden` - User not authorized to perform action
* `404 Not Found` - Resource not found (e.g., delivery log)
* `429 Too Many Requests` - Rate limit exceeded
* `500 Internal Server Error` - Unexpected service error
* `503 Service Unavailable` - Service degraded (DB/Redis down)

## **Error Codes**

| Code                      | Description                          |
| ------------------------- | ------------------------------------ |
| `INVALID_REQUEST`         | Malformed request body               |
| `TEMPLATE_NOT_FOUND`      | Template does not exist              |
| `USER_NOT_FOUND`          | User does not exist                  |
| `CHANNEL_DISABLED`        | User opted out of channel            |
| `RATE_LIMIT_EXCEEDED`     | Too many requests                    |
| `PROVIDER_ERROR`          | External provider failure            |
| `DATABASE_ERROR`          | Database connection/query failed     |
| `REDIS_ERROR`             | Redis connection failed              |
| `INVALID_DEVICE_TOKEN`    | Push token invalid or expired        |

## **Provider Error Mapping**

### **Mailjet Errors**

| Mailjet Error         | Our Error Code       | Action              |
| --------------------- | -------------------- | ------------------- |
| 400 (Invalid email)   | `INVALID_REQUEST`    | No retry            |
| 401 (Auth failed)     | `PROVIDER_ERROR`     | Alert ops, no retry |
| 429 (Rate limit)      | `RATE_LIMIT_EXCEEDED`| Retry with backoff  |
| 5xx (Server error)    | `PROVIDER_ERROR`     | Retry               |

### **OneSignal Errors**

| OneSignal Error      | Our Error Code          | Action              |
| --------------------- | ----------------------- | ------------------- |
| 400 (Invalid token)   | `INVALID_DEVICE_TOKEN`  | Remove token        |
| 401 (Auth failed)     | `PROVIDER_ERROR`        | Alert ops, no retry |
| 429 (Rate limit)      | `RATE_LIMIT_EXCEEDED`   | Retry with backoff  |
| 5xx (Server error)    | `PROVIDER_ERROR`        | Retry               |

## **Circuit Breaker Pattern**

* **Threshold:** 5 consecutive failures to a provider
* **Open State:** Stop sending to provider for 30 seconds
* **Half-Open State:** Try 1 request after cooldown
* **Closed State:** Resume normal operation if successful

---

# **14. Configuration Management**

## **Environment Variables**

```bash
# Application
APP_ENV=production
APP_DEBUG=false
LOG_LEVEL=info

# Database
DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/notifications
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=10

# Redis (API Gateway)
REDIS_URL=redis://api-gateway:6379/0
REDIS_STREAM_CONSUMER_GROUP=notifications-service

# Celery
CELERY_BROKER_URL=redis://api-gateway:6379/1
CELERY_RESULT_BACKEND=redis://api-gateway:6379/2
CELERY_WORKER_CONCURRENCY=10

# Providers
MAILJET_API_KEY=your_key
MAILJET_SECRET_KEY=your_secret
OneSignal_API_KEY=your_key

# JWT (shared with API Gateway)
JWT_SECRET=shared_secret
JWT_ALGORITHM=HS256

# Rate Limiting
OTP_RATE_LIMIT_PER_10MIN=3
OTP_RATE_LIMIT_PER_HOUR=10
NOTIFICATION_RATE_LIMIT_PER_HOUR=100

# Monitoring
SENTRY_DSN=https://...
PROMETHEUS_PORT=9090

# Feature Flags
ENABLE_PUSH_NOTIFICATIONS=true
ENABLE_EMAIL_NOTIFICATIONS=true
ENABLE_RETRY_LOGIC=true
```

## **Feature Flags**

Managed via environment variables:

* `ENABLE_PUSH_NOTIFICATIONS` - Toggle push delivery
* `ENABLE_EMAIL_NOTIFICATIONS` - Toggle email delivery
* `ENABLE_RETRY_LOGIC` - Toggle retry mechanism
* `ENABLE_CIRCUIT_BREAKER` - Toggle circuit breaker

## **Template Versioning Strategy**

* Templates stored in database with version numbers
* Active template marked with `is_active=true`
* Old versions retained for audit trail
* Template changes require new version (immutable)
* Rollback: Set previous version as active

---

# **15. Monitoring & Observability**

## **Metrics (Prometheus)**

### **Delivery Metrics**

* `notifications_sent_total{channel, status}` - Counter
* `notifications_delivery_duration_seconds{channel}` - Histogram
* `notifications_retry_attempts_total{channel}` - Counter
* `notifications_dlq_size` - Gauge

### **Provider Metrics**

* `provider_requests_total{provider, status}` - Counter
* `provider_response_time_seconds{provider}` - Histogram
* `provider_errors_total{provider, error_type}` - Counter

### **System Metrics**

* `celery_workers_active` - Gauge
* `celery_queue_length{queue}` - Gauge
* `redis_connection_errors_total` - Counter
* `database_connection_pool_size` - Gauge

## **Logging Strategy**

### **Log Levels**

* **ERROR:** Provider failures, database errors, unhandled exceptions
* **WARN:** Retry attempts, rate limit hits, circuit breaker open
* **INFO:** Notification sent, event consumed, template rendered
* **DEBUG:** Request/response payloads (dev only)

### **Structured Logging**

```json
{
  "timestamp": "2025-11-16T10:30:00Z",
  "level": "INFO",
  "message": "Notification sent",
  "context": {
    "notification_id": "UUID",
    "user_id": "UUID",
    "channel": "email",
    "template_id": "welcome_email",
    "provider": "mailjet",
    "duration_ms": 245,
    "request_id": "UUID"
  }
}
```

### **Log Destinations**

* **Stdout:** All logs (captured by Nomad)
* **Sentry:** ERROR level only
* **ELK Stack:** All logs for search/analysis

## **Alerting Thresholds**

### **Critical Alerts (PagerDuty)**

* Service health check failing for > 2 minutes
* Database connection pool exhausted
* Redis connection lost
* Celery workers all down
* DLQ size > 1000 messages

### **Warning Alerts (Slack)**

* Email delivery failure rate > 5% (5-minute window)
* Push delivery failure rate > 10% (5-minute window)
* Circuit breaker opened
* OTP rate limit hit > 50 times/hour
* Provider response time > 2 seconds (p95)

## **Distributed Tracing**

* **Trace ID:** Propagated from API Gateway via `traceparent` header
* **Spans:**
  * API request handling
  * Template rendering
  * Provider API call
  * Database queries
  * Redis operations
* **Trace Backend:** Jaeger/Zipkin
* **Sampling Rate:** 10% in production, 100% in dev

---

# **16. Inter-Service Communication**

## **Fetching Device Tokens**

**Service:** User Management Service

**Endpoint:** `GET /api/users/{user_id}/devices`

**Request Headers:**

```
Authorization: Bearer {service_jwt}
X-Request-ID: {trace_id}
```

**Response:**

```json
{
  "user_id": "UUID",
  "devices": [
    {
      "device_id": "UUID",
      "platform": "ios",
      "token": "fcm_token_here",
      "active": true
    }
  ]
}
```

**Error Handling:**

* User not found → Skip notification, log warning
* Service unavailable → Retry 3 times, then DLQ

## **Service Discovery**

* **Method:** Environment variable configuration
* **User Service URL:** `USER_SERVICE_URL=http://rmc-user-management:8000`
* **Future:** Consul/Nomad service discovery

## **API Contracts**

* **Versioning:** Not required (internal services)
* **Breaking Changes:** Coordinated deployments
* **Backward Compatibility:** Maintained for 1 release cycle

---

# **17. OTP Notification Specifics**

## **OTP Generation**

* **Not handled by this service** - OTP generated by user-service
* Notification service only delivers the OTP

## **OTP Delivery Flow**

1. User-service generates OTP and stores in Redis
2. User-service publishes `otp.requested` event to Redis Stream
3. Notification service consumes event
4. Checks rate limit: `ratelimit:otp:{user_id}`
5. Sends OTP via email or SMS
6. Logs delivery

## **OTP Rate Limiting**

* **Per User:**
  * Max 3 OTPs per 10 minutes
  * Max 10 OTPs per hour
* **Implementation:** Redis keys with TTL
  * Key: `ratelimit:otp:{user_id}:{window}`
  * TTL: 10 minutes or 1 hour
  * Increment on each request
  * Reject if limit exceeded

## **OTP Expiry**

* **Expiry Time:** 10 minutes (managed by user-service)
* **Notification:** Includes expiry time in message
* **Template Variable:** `{otp_expiry}` → "10 minutes"

## **OTP Templates**

* `otp_email` - Email OTP delivery
* `otp_sms` - SMS OTP delivery (future)

**Example Email Template:**

```
Subject: Your verification code

Your verification code is: {otp_code}

This code will expire in {otp_expiry}.

If you didn't request this code, please ignore this email.
```

---

# **18. Testing Strategy**

## **Unit Tests**

* **Coverage Target:** 80%
* **Framework:** pytest
* **Scope:**
  * Template rendering logic
  * Pydantic model validation
  * Retry logic
  * Rate limiting logic
  * Error handling

## **Integration Tests**

* **Mock External Services:**
  * Mailjet API (httpx mock)
  * OneSignal API (httpx mock)
  * User-service API (httpx mock)
* **Real Dependencies:**
  * PostgreSQL (test database)
  * Redis (test instance)
* **Scope:**
  * End-to-end notification flow
  * Event consumption from Redis Streams
  * Database operations
  * Celery task execution

## **Load Testing**

* **Tool:** Locust
* **Scenarios:**
  * 100 notifications/second sustained
  * 500 notifications/second burst
  * 1000 concurrent API requests
* **Success Criteria:**
  * p95 latency < 500ms
  * Error rate < 1%
  * No memory leaks

## **Provider Testing**

* **Sandbox Environments:**
  * Mailjet sandbox mode
  * OneSignal test API
* **Test Scenarios:**
  * Valid delivery
  * Invalid recipient
  * Rate limit handling
  * Provider downtime

---

# **19. Implementation Details**

# **12. Non-functional Requirements (Updated)**

### **Performance**

* Push dispatch latency < 150ms
* Email within 5–10 seconds


### **Scalability**

* Horizontally scalable async workers
* Push API queue supports 100–500 msg/sec

---

# **13. Implementation Details**

## **FastAPI Application Structure**

* **API Layer:** FastAPI handles synchronous `/notify` endpoint
* **Async Processing:** Celery workers consume Redis Streams and process background tasks
* **Dependency Injection:** FastAPI's DI system for services (template engine, providers, logging)
* **Pydantic Models:** Request/response validation and serialization
* **OpenAPI Documentation:** Auto-generated API docs at `/docs`

## **Celery Task Architecture**

### **Task Types**

* **Immediate Tasks:** Direct notification delivery (email, push)
* **Event Consumers:** Redis Stream listeners for domain events
* **Retry Tasks:** Failed notification retry logic
* **Scheduled Tasks:** Periodic cleanup, metrics aggregation

### **Worker Configuration**

* **Concurrency:** Gevent/threading for I/O-bound tasks
* **Queues:**
  * `notifications.high` - OTP, SOS, critical alerts
  * `notifications.default` - Standard notifications
  * `notifications.low` - Bulk/marketing emails
* **Rate Limiting:** Per-provider rate limits configured in Celery
* **Task Routing:** Route tasks to specific queues based on priority

### **Celery Beat (Scheduler)**

* Periodic tasks for cleanup and monitoring
* Retry queue processing
* Metrics collection and aggregation

## **Python Dependencies**

```python
# Core Framework
fastapi>=0.104.0
uvicorn[standard]>=0.24.0
celery[redis]>=5.3.0

# Redis
redis>=5.0.0
hiredis>=2.2.0

# HTTP Clients
httpx>=0.25.0  # For provider APIs (mailjet, OneSignal)

# Template Engine
jinja2>=3.1.0

# Database (PostgreSQL)
asyncpg>=0.29.0  # PostgreSQL async driver
sqlalchemy[asyncio]>=2.0.0
alembic>=1.12.0  # Database migrations

# Validation
pydantic>=2.0.0
pydantic-settings>=2.0.0

## **Health Monitoring**

### **Service Health Checks**

* **FastAPI:** `GET /health` endpoint
  * Checks: Database, Redis, Celery workers
  * Interval: 30 seconds
  * Timeout: 10 seconds

* **Celery Workers:** Heartbeat via Flower (optional monitoring UI)
  ```bash
  # Install Flower for monitoring
  pip install flower
  celery -A app.celery flower --port=5555
  ```

