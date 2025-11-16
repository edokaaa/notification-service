# Requirements Document

## Introduction

The Notification Microservice (rmc-notifications) is a centralized notification delivery system for a ride-hailing platform. The system processes both synchronous API requests and asynchronous domain events to deliver email and push notifications through external providers (Mailjet for email, OneSignal for push). The service manages notification templates, user preferences, delivery logging, retry logic, and rate limiting to ensure reliable multi-channel communication across the platform.

## Glossary

- **Notification_Service**: The rmc-notifications microservice responsible for delivering notifications
- **API_Gateway**: The upstream service that routes requests and hosts the shared Redis cluster
- **User_Management_Service**: The service that manages user data and device tokens
- **Mailjet**: The external email delivery provider
- **OneSignal**: The external push notification provider supporting FCM, APNs, and web push
- **Redis_Cluster**: The message broker and cache hosted in API_Gateway
- **PostgreSQL_Database**: The dedicated database instance for Notification_Service
- **Celery_Worker**: Background task processor for asynchronous notification delivery
- **Template**: A reusable notification message structure with variable placeholders
- **Delivery_Log**: A record of notification attempts and provider responses
- **OTP**: One-Time Password for user authentication
- **DLQ**: Dead Letter Queue for failed notifications after retry exhaustion
- **JWT**: JSON Web Token for authentication
- **Redis_Stream**: Event streaming mechanism for inter-service communication
- **Circuit_Breaker**: Fault tolerance pattern to prevent cascading failures

## Requirements

### Requirement 1: Notification API Endpoint

**User Story:** As a platform service, I want to send notifications via a unified API endpoint, so that I can deliver messages to users without managing provider integrations directly.

#### Acceptance Criteria

1. WHEN a valid notification request is received at POST /notify, THE Notification_Service SHALL validate the request body against the defined schema
2. WHEN the request contains a valid user_id, template_id, and channel, THE Notification_Service SHALL queue the notification for delivery
3. WHEN the notification is queued successfully, THE Notification_Service SHALL return a 200 response with notification_id and queued_at timestamp within 100 milliseconds
4. IF the request body is malformed or missing required fields, THEN THE Notification_Service SHALL return a 400 error with error code INVALID_REQUEST
5. IF the specified template_id does not exist in the database, THEN THE Notification_Service SHALL return a 400 error with error code TEMPLATE_NOT_FOUND

### Requirement 2: Email Notification Delivery

**User Story:** As a user, I want to receive email notifications about platform events, so that I stay informed about my account and trips.

#### Acceptance Criteria

1. WHEN an email notification is queued with priority "high", THE Notification_Service SHALL route the task to the notifications.high Celery queue
2. WHEN processing an email notification, THE Notification_Service SHALL render the template with provided data variables using Jinja2
3. WHEN the rendered email is ready, THE Notification_Service SHALL send the email via Mailjet API within 10 seconds
4. WHEN Mailjet returns a 200 status code, THE Notification_Service SHALL log the delivery with status "sent" and store the provider_message_id
5. IF Mailjet returns a 5xx error, THEN THE Notification_Service SHALL retry the delivery up to 3 times with exponential backoff (immediate, 2 minutes, 10 minutes)

### Requirement 3: Push Notification Delivery

**User Story:** As a mobile app user, I want to receive push notifications about trip updates, so that I can respond to time-sensitive events immediately.

#### Acceptance Criteria

1. WHEN a push notification is queued, THE Notification_Service SHALL fetch active device tokens from User_Management_Service
2. WHEN device tokens are retrieved, THE Notification_Service SHALL send the notification via OneSignal API within 150 milliseconds
3. WHEN OneSignal returns a 200 status code, THE Notification_Service SHALL log the delivery with status "sent" and store the notification_id
4. IF OneSignal returns a 400 error indicating invalid device token, THEN THE Notification_Service SHALL remove the token from the user profile and emit a notification.device_invalid event
5. IF OneSignal returns a 5xx error, THEN THE Notification_Service SHALL retry the delivery up to 3 times with exponential backoff (immediate, 1 minute, 5 minutes)

### Requirement 4: Event-Driven Notifications

**User Story:** As a platform service, I want to trigger notifications by publishing events to Redis Streams, so that I can decouple notification logic from business logic.

#### Acceptance Criteria

1. WHEN the Notification_Service starts, THE Notification_Service SHALL subscribe to Redis Streams with consumer group "notifications-service"
2. WHEN a user.created event is consumed, THE Notification_Service SHALL send a welcome email using the welcome_email template
3. WHEN a trip.ended event is consumed, THE Notification_Service SHALL send both email and push notifications to the rider
4. WHEN an otp.requested event is consumed, THE Notification_Service SHALL check OTP rate limits before sending
5. WHEN event processing fails, THE Notification_Service SHALL acknowledge the event and log the error without blocking the stream

### Requirement 5: Template Management

**User Story:** As a platform administrator, I want to manage notification templates with versioning, so that I can update messaging without code deployments.

#### Acceptance Criteria

1. THE Notification_Service SHALL store templates in the PostgreSQL_Database with fields: id, template_id, channel, subject, body, metadata, version, is_active, created_at, updated_at
2. WHEN retrieving a template by template_id, THE Notification_Service SHALL return the template where is_active equals true
3. WHEN rendering a template, THE Notification_Service SHALL replace placeholders in the format {variable_name} with provided data values
4. THE Notification_Service SHALL support template versioning where each template_id can have multiple versions
5. WHEN a template is updated, THE Notification_Service SHALL create a new version and mark the previous version as inactive

### Requirement 6: OTP Rate Limiting

**User Story:** As a security administrator, I want to limit OTP delivery frequency per user, so that I can prevent abuse and reduce costs.

#### Acceptance Criteria

1. WHEN an OTP notification is requested, THE Notification_Service SHALL check the Redis key ratelimit:otp:{user_id}:10min
2. IF the 10-minute counter exceeds 3, THEN THE Notification_Service SHALL reject the request with error code RATE_LIMIT_EXCEEDED
3. WHEN an OTP notification is requested, THE Notification_Service SHALL check the Redis key ratelimit:otp:{user_id}:1hour
4. IF the 1-hour counter exceeds 10, THEN THE Notification_Service SHALL reject the request with error code RATE_LIMIT_EXCEEDED
5. WHEN an OTP is sent successfully, THE Notification_Service SHALL increment both rate limit counters with appropriate TTL values

### Requirement 7: General Notification Rate Limiting

**User Story:** As a platform administrator, I want to limit notification frequency per user, so that I can prevent spam and ensure fair resource usage.

#### Acceptance Criteria

1. WHEN a notification is requested for a user, THE Notification_Service SHALL check the hourly rate limit counter in Redis
2. IF the user has received 100 notifications in the past hour, THEN THE Notification_Service SHALL reject the request with error code RATE_LIMIT_EXCEEDED
3. WHEN a notification is requested for a user, THE Notification_Service SHALL check the daily rate limit counter in Redis
4. IF the user has received 500 notifications in the past 24 hours, THEN THE Notification_Service SHALL reject the request with error code RATE_LIMIT_EXCEEDED
5. WHEN a notification is sent successfully, THE Notification_Service SHALL increment both hourly and daily counters with appropriate TTL values

### Requirement 8: Delivery Logging

**User Story:** As a platform administrator, I want to track all notification attempts and outcomes, so that I can audit delivery and troubleshoot issues.

#### Acceptance Criteria

1. WHEN a notification is sent, THE Notification_Service SHALL create a delivery_log record with user_id, template_id, channel, provider, status, and created_at
2. WHEN a provider returns a response, THE Notification_Service SHALL store the provider_message_id and full provider_response as JSONB
3. WHEN a notification delivery succeeds, THE Notification_Service SHALL update the delivery_log status to "sent" and record sent_at timestamp
4. WHEN a notification delivery fails after all retries, THE Notification_Service SHALL update the delivery_log status to "failed"
5. THE Notification_Service SHALL retain delivery_log records for 90 days before automatic deletion

### Requirement 9: Delivery Log Query API

**User Story:** As a user, I want to view my notification history, so that I can verify what communications I received.

#### Acceptance Criteria

1. WHEN a GET request is made to /delivery-logs/{user_id} with valid JWT, THE Notification_Service SHALL return delivery logs for that user_id
2. WHEN the JWT user_id matches the requested user_id, THE Notification_Service SHALL return logs with pagination (default 50, max 200 per page)
3. IF the JWT user_id does not match the requested user_id and the role is not admin, THEN THE Notification_Service SHALL return a 403 error
4. WHEN query parameters include channel, status, from_date, or to_date, THE Notification_Service SHALL filter results accordingly
5. THE Notification_Service SHALL return results ordered by created_at descending with total count

### Requirement 10: User Preference Management

**User Story:** As a user, I want to opt out of specific notification channels, so that I can control how I receive communications.

#### Acceptance Criteria

1. THE Notification_Service SHALL store user preferences in the PostgreSQL_Database with fields: id, user_id, channel, enabled, metadata, created_at, updated_at
2. WHEN sending a notification, THE Notification_Service SHALL check if the user has enabled the target channel
3. IF the user has disabled the channel, THEN THE Notification_Service SHALL skip delivery and return error code CHANNEL_DISABLED
4. THE Notification_Service SHALL create a default preference record with enabled equals true for new users
5. WHEN a user updates preferences, THE Notification_Service SHALL update the existing record and set updated_at to current timestamp

### Requirement 11: Health Check Endpoint

**User Story:** As a DevOps engineer, I want to monitor service health, so that I can detect and respond to failures quickly.

#### Acceptance Criteria

1. WHEN a GET request is made to /health, THE Notification_Service SHALL check PostgreSQL_Database connectivity within 5 seconds
2. WHEN a GET request is made to /health, THE Notification_Service SHALL check Redis_Cluster connectivity within 5 seconds
3. WHEN a GET request is made to /health, THE Notification_Service SHALL check Celery_Worker availability within 5 seconds
4. IF all checks pass, THEN THE Notification_Service SHALL return 200 with status "healthy" and individual check results
5. IF any check fails, THEN THE Notification_Service SHALL return 503 with status "unhealthy" and individual check results

### Requirement 12: Retry Logic with Exponential Backoff

**User Story:** As a platform administrator, I want failed notifications to retry automatically, so that transient errors do not result in lost messages.

#### Acceptance Criteria

1. WHEN an email delivery fails with a network timeout or 5xx error, THE Notification_Service SHALL schedule a retry after 2 minutes
2. WHEN the first retry fails, THE Notification_Service SHALL schedule a second retry after 10 minutes
3. WHEN the second retry fails, THE Notification_Service SHALL mark the notification as failed and move it to the DLQ
4. IF an email delivery fails with a 400 or 401 error, THEN THE Notification_Service SHALL not retry and mark it as failed immediately
5. WHEN a push delivery fails with a 5xx error, THE Notification_Service SHALL retry with backoff intervals of 1 minute and 5 minutes

### Requirement 13: Dead Letter Queue Management

**User Story:** As a platform administrator, I want failed notifications stored in a DLQ, so that I can investigate and manually retry them.

#### Acceptance Criteria

1. WHEN a notification fails after 3 retry attempts, THE Notification_Service SHALL publish the notification details to the notifications.dlq Redis Stream
2. THE Notification_Service SHALL include the original request, error details, and retry history in the DLQ message
3. THE Notification_Service SHALL set a TTL of 7 days on DLQ messages
4. WHEN the DLQ size exceeds 1000 messages, THE Notification_Service SHALL trigger a critical alert
5. THE Notification_Service SHALL provide metrics on DLQ size via Prometheus gauge notifications_dlq_size

### Requirement 14: Circuit Breaker for Provider Failures

**User Story:** As a platform administrator, I want the service to stop calling failing providers temporarily, so that I can prevent cascading failures and allow providers to recover.

#### Acceptance Criteria

1. WHEN a provider returns 5 consecutive failures, THE Notification_Service SHALL open the circuit breaker for that provider
2. WHILE the circuit breaker is open, THE Notification_Service SHALL reject new requests to that provider for 30 seconds
3. WHEN 30 seconds have elapsed, THE Notification_Service SHALL transition to half-open state and attempt 1 request
4. IF the half-open request succeeds, THEN THE Notification_Service SHALL close the circuit breaker and resume normal operation
5. IF the half-open request fails, THEN THE Notification_Service SHALL reopen the circuit breaker for another 30 seconds

### Requirement 15: JWT Authentication

**User Story:** As a security administrator, I want all API requests authenticated with JWT, so that only authorized services and users can send notifications.

#### Acceptance Criteria

1. WHEN a request is received at /notify or /delivery-logs, THE Notification_Service SHALL validate the JWT signature using the shared JWT_SECRET
2. IF the JWT signature is invalid or expired, THEN THE Notification_Service SHALL return a 401 error with code INVALID_TOKEN
3. WHEN the JWT is valid, THE Notification_Service SHALL extract user_id and roles from the token claims
4. THE Notification_Service SHALL use the extracted user_id for authorization checks and audit logging
5. THE Notification_Service SHALL support JWT algorithm HS256 as configured in environment variables

### Requirement 16: Template Variable Rendering

**User Story:** As a content manager, I want to use dynamic variables in templates, so that I can personalize notifications for each recipient.

#### Acceptance Criteria

1. WHEN rendering a template, THE Notification_Service SHALL replace all placeholders in the format {variable_name} with corresponding data values
2. IF a required variable is missing from the data object, THEN THE Notification_Service SHALL log a warning and render an empty string
3. WHEN rendering email templates, THE Notification_Service SHALL support both plain text and HTML body rendering
4. WHEN rendering push templates, THE Notification_Service SHALL populate the subject field as the notification title
5. THE Notification_Service SHALL sanitize template data to prevent injection attacks before rendering

### Requirement 17: Provider Response Storage

**User Story:** As a platform administrator, I want to store full provider responses, so that I can debug delivery issues and track provider behavior.

#### Acceptance Criteria

1. WHEN Mailjet returns a response, THE Notification_Service SHALL store the complete JSON response in the provider_response JSONB field
2. WHEN OneSignal returns a response, THE Notification_Service SHALL store the complete JSON response in the provider_response JSONB field
3. THE Notification_Service SHALL extract and store the provider_message_id in a separate indexed column for fast lookups
4. WHEN storing provider responses, THE Notification_Service SHALL sanitize any PII data before persisting
5. THE Notification_Service SHALL compress provider_response data if the JSON exceeds 10 KB

### Requirement 18: Event Emission for Notification Outcomes

**User Story:** As a platform service, I want to receive events when notifications succeed or fail, so that I can track delivery status and trigger follow-up actions.

#### Acceptance Criteria

1. WHEN a notification is delivered successfully, THE Notification_Service SHALL publish a notification.sent event to Redis_Stream
2. WHEN a notification fails after all retries, THE Notification_Service SHALL publish a notification.failed event to Redis_Stream
3. WHEN an invalid device token is detected, THE Notification_Service SHALL publish a notification.device_invalid event to Redis_Stream
4. THE Notification_Service SHALL include notification_id, user_id, channel, and timestamp in all emitted events
5. THE Notification_Service SHALL include error details and retry count in notification.failed events

### Requirement 19: Database Connection Pooling

**User Story:** As a DevOps engineer, I want efficient database connection management, so that the service can handle high throughput without exhausting connections.

#### Acceptance Criteria

1. THE Notification_Service SHALL configure SQLAlchemy with a connection pool size of 20 connections
2. THE Notification_Service SHALL allow up to 10 overflow connections when the pool is exhausted
3. THE Notification_Service SHALL set a connection timeout of 30 seconds for acquiring connections from the pool
4. THE Notification_Service SHALL recycle connections after 3600 seconds to prevent stale connections
5. WHEN the connection pool is exhausted, THE Notification_Service SHALL trigger a critical alert

### Requirement 20: Asynchronous Database Operations

**User Story:** As a developer, I want database operations to be non-blocking, so that the service can handle concurrent requests efficiently.

#### Acceptance Criteria

1. THE Notification_Service SHALL use asyncpg driver for all PostgreSQL operations
2. THE Notification_Service SHALL use SQLAlchemy async sessions for all database queries
3. WHEN executing database queries, THE Notification_Service SHALL use async/await syntax to prevent blocking
4. THE Notification_Service SHALL configure FastAPI endpoints with async def for all route handlers
5. THE Notification_Service SHALL use async context managers for database session lifecycle management

### Requirement 21: Structured Logging

**User Story:** As a DevOps engineer, I want structured JSON logs, so that I can easily parse and analyze logs in centralized logging systems.

#### Acceptance Criteria

1. THE Notification_Service SHALL output all logs in JSON format with fields: timestamp, level, message, and context
2. WHEN logging notification events, THE Notification_Service SHALL include notification_id, user_id, channel, and template_id in context
3. WHEN logging errors, THE Notification_Service SHALL include error type, stack trace, and request_id in context
4. THE Notification_Service SHALL log at INFO level for successful deliveries and event consumption
5. THE Notification_Service SHALL log at ERROR level for provider failures, database errors, and unhandled exceptions

### Requirement 22: Prometheus Metrics Exposure

**User Story:** As a DevOps engineer, I want to collect service metrics, so that I can monitor performance and set up alerts.

#### Acceptance Criteria

1. THE Notification_Service SHALL expose a /metrics endpoint for Prometheus scraping
2. THE Notification_Service SHALL track notifications_sent_total counter with labels for channel and status
3. THE Notification_Service SHALL track notifications_delivery_duration_seconds histogram with channel label
4. THE Notification_Service SHALL track provider_requests_total counter with labels for provider and status
5. THE Notification_Service SHALL track celery_queue_length gauge for each queue (high, default, low)

### Requirement 23: Distributed Tracing Support

**User Story:** As a DevOps engineer, I want to trace requests across services, so that I can diagnose performance bottlenecks and failures.

#### Acceptance Criteria

1. WHEN receiving a request with a traceparent header, THE Notification_Service SHALL extract and propagate the trace_id
2. WHEN making requests to external services, THE Notification_Service SHALL include the trace_id in request headers
3. THE Notification_Service SHALL create spans for API request handling, template rendering, provider API calls, and database queries
4. THE Notification_Service SHALL send trace data to the configured trace backend (Jaeger or Zipkin)
5. THE Notification_Service SHALL sample 10 percent of traces in production and 100 percent in development

### Requirement 24: Environment-Based Configuration

**User Story:** As a DevOps engineer, I want to configure the service via environment variables, so that I can deploy to different environments without code changes.

#### Acceptance Criteria

1. THE Notification_Service SHALL load all configuration from environment variables using pydantic-settings
2. THE Notification_Service SHALL validate required environment variables at startup and fail fast if missing
3. THE Notification_Service SHALL support environment-specific settings for APP_ENV (development, staging, production)
4. THE Notification_Service SHALL load database connection strings from DATABASE_URL environment variable
5. THE Notification_Service SHALL load provider API keys from MAILJET_API_KEY, MAILJET_SECRET_KEY, and ONESIGNAL_API_KEY

### Requirement 25: Feature Flags

**User Story:** As a platform administrator, I want to toggle features via configuration, so that I can enable or disable functionality without deployments.

#### Acceptance Criteria

1. WHEN ENABLE_PUSH_NOTIFICATIONS is set to false, THE Notification_Service SHALL reject all push notification requests
2. WHEN ENABLE_EMAIL_NOTIFICATIONS is set to false, THE Notification_Service SHALL reject all email notification requests
3. WHEN ENABLE_RETRY_LOGIC is set to false, THE Notification_Service SHALL not retry failed notifications
4. WHEN ENABLE_CIRCUIT_BREAKER is set to false, THE Notification_Service SHALL disable circuit breaker logic
5. THE Notification_Service SHALL log feature flag states at startup for audit purposes

### Requirement 26: Celery Task Priority Routing

**User Story:** As a platform administrator, I want critical notifications prioritized, so that time-sensitive messages are delivered first.

#### Acceptance Criteria

1. WHEN a notification has priority "high", THE Notification_Service SHALL route the task to the notifications.high queue
2. WHEN a notification has priority "default", THE Notification_Service SHALL route the task to the notifications.default queue
3. WHEN a notification has priority "low", THE Notification_Service SHALL route the task to the notifications.low queue
4. THE Notification_Service SHALL configure Celery workers to process high priority queue before default and low queues
5. THE Notification_Service SHALL assign priority "high" to OTP and SOS notifications automatically

### Requirement 27: Device Token Fetching from User Service

**User Story:** As the notification service, I want to fetch user device tokens from the User Management Service, so that I can deliver push notifications to the correct devices.

#### Acceptance Criteria

1. WHEN sending a push notification, THE Notification_Service SHALL make a GET request to User_Management_Service at /api/users/{user_id}/devices
2. THE Notification_Service SHALL include a service JWT in the Authorization header for authentication
3. WHEN User_Management_Service returns device tokens, THE Notification_Service SHALL filter for active devices only
4. IF User_Management_Service returns 404, THEN THE Notification_Service SHALL skip the notification and log a warning
5. IF User_Management_Service is unavailable, THEN THE Notification_Service SHALL retry 3 times before moving to DLQ

### Requirement 28: Template Indexing for Fast Lookup

**User Story:** As a developer, I want fast template retrieval, so that notification rendering does not introduce latency.

#### Acceptance Criteria

1. THE Notification_Service SHALL create a unique index on the template_id column in the templates table
2. WHEN querying templates by template_id, THE Notification_Service SHALL use the index for O(1) lookup performance
3. THE Notification_Service SHALL cache active templates in memory with a TTL of 5 minutes
4. WHEN a template is updated, THE Notification_Service SHALL invalidate the cache for that template_id
5. THE Notification_Service SHALL measure template lookup time and expose it via Prometheus histogram

### Requirement 29: Delivery Log Indexing for Query Performance

**User Story:** As a user, I want fast access to my notification history, so that I can quickly review past communications.

#### Acceptance Criteria

1. THE Notification_Service SHALL create an index on user_id column in the delivery_logs table
2. THE Notification_Service SHALL create an index on created_at column in the delivery_logs table
3. WHEN querying delivery logs by user_id, THE Notification_Service SHALL use the user_id index
4. WHEN querying delivery logs with date filters, THE Notification_Service SHALL use the created_at index
5. THE Notification_Service SHALL ensure query response time is under 200 milliseconds for paginated results

### Requirement 30: Graceful Shutdown

**User Story:** As a DevOps engineer, I want the service to shut down gracefully, so that in-flight requests complete before termination.

#### Acceptance Criteria

1. WHEN receiving a SIGTERM signal, THE Notification_Service SHALL stop accepting new requests
2. WHEN shutting down, THE Notification_Service SHALL wait up to 30 seconds for in-flight requests to complete
3. WHEN shutting down, THE Notification_Service SHALL close all database connections cleanly
4. WHEN shutting down, THE Notification_Service SHALL close all Redis connections cleanly
5. WHEN shutting down, THE Notification_Service SHALL log a shutdown complete message before exiting
