# Implementation Plan

- [x] 1. Set up project structure and core infrastructure




- [x] 1.1 Create project directory structure with app/, alembic/, tests/ folders

  - Initialize Python package with __init__.py files
  - Create requirements.txt with core dependencies (FastAPI, Celery, SQLAlchemy, asyncpg, redis, httpx, pydantic, alembic)
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5_

- [x] 1.2 Set up configuration management using pydantic-settings

  - Create app/config.py with Settings class for environment variables
  - Define all required config fields (database_url, redis_url, provider API keys, JWT secret)
  - Implement validation for required settings at startup
  - _Requirements: 24.1, 24.2, 24.3, 24.4, 24.5_

- [x] 1.3 Initialize database with Alembic migrations

  - Configure alembic.ini and alembic/env.py for async migrations
  - Create initial migration for templates, delivery_logs, and user_preferences tables
  - Add indexes for user_id, created_at, and template_id columns
  - _Requirements: 5.1, 8.1, 10.1, 28.1, 29.1, 29.2_

- [x] 1.4 Set up async database connection with SQLAlchemy

  - Create app/database.py with async engine and session factory
  - Configure connection pooling (pool_size=20, max_overflow=10, pool_timeout=30, pool_recycle=3600)
  - Implement async session dependency for FastAPI
  - _Requirements: 19.1, 19.2, 19.3, 19.4, 19.5, 20.1, 20.2, 20.5_

- [x] 1.5 Set up Redis client for API Gateway connection

  - Create app/redis.py with async Redis client configuration
  - Implement connection with TLS support
  - Create Redis dependency for FastAPI
  - _Requirements: 6.1, 7.1, 7.2, 7.3_

- [x] 2. Implement database models and schemas




- [x] 2.1 Create SQLAlchemy models for templates, delivery_logs, and user_preferences


  - Define Template model with all fields and indexes
  - Define DeliveryLog model with all fields and indexes
  - Define UserPreference model with all fields and unique constraint
  - _Requirements: 5.1, 8.1, 8.2, 10.1, 28.1, 29.1_

- [x] 2.2 Create Pydantic schemas for API request/response validation


  - Define NotificationRequest, NotificationResponse schemas
  - Define DeliveryLog, DeliveryLogsResponse schemas
  - Define HealthCheck, HealthResponse schemas
  - Add field validation (min_length, max_length, Literal types)
  - _Requirements: 1.1, 1.2, 1.3, 9.1, 9.2, 11.1, 11.4, 11.5_


- [x] 2.3 Write unit tests for Pydantic model validation

  - Test valid notification requests
  - Test invalid channel values
  - Test missing required fields
  - Test default values
  - _Requirements: 1.1, 1.4_

- [x] 3. Implement template service





- [x] 3.1 Create template service with database operations


  - Implement get_template() method to fetch active templates by template_id
  - Implement template caching with 5-minute TTL in Redis
  - Implement cache invalidation method
  - _Requirements: 5.2, 5.3, 28.3, 28.4_

- [x] 3.2 Implement Jinja2 template rendering


  - Create render_template() method with variable substitution
  - Handle missing variables gracefully (render as empty string)
  - Sanitize template data to remove sensitive fields before rendering
  - _Requirements: 5.3, 16.1, 16.2, 16.4, 16.5_

- [x] 3.3 Write unit tests for template rendering


  - Test rendering with all variables present
  - Test rendering with missing variables
  - Test sanitization of sensitive fields
  - _Requirements: 16.1, 16.2_

- [x] 4. Implement rate limiting service




- [x] 4.1 Create rate limiter service with Redis operations

  - Implement check_otp_rate_limit() for 10-minute and 1-hour windows
  - Implement check_notification_rate_limit() for hourly and daily windows
  - Use Redis INCR with TTL for atomic counter operations
  - Return RateLimitResult with allowed status and retry_after
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 6.5, 7.1, 7.2, 7.3, 7.4, 7.5_

- [x] 4.2 Write unit tests for rate limiting logic

  - Test OTP rate limit enforcement (3/10min, 10/hour)
  - Test general notification rate limits (100/hour, 500/day)
  - Test counter expiration with TTL
  - _Requirements: 6.1, 6.2, 6.3, 6.4, 7.1, 7.2, 7.3_

- [x] 5. Implement JWT authentication service




- [x] 5.1 Create auth service for JWT validation


  - Implement validate_jwt() to verify signature and expiration
  - Implement extract_user_context() to get user_id and roles from claims
  - Implement check_authorization() for delivery log access control
  - Implement generate_service_jwt() for service-to-service calls
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5, 9.2, 9.3_

- [x] 5.2 Create FastAPI middleware for JWT authentication


  - Extract JWT from Authorization header
  - Validate token and store user context in request.state
  - Return 401 error for invalid/expired tokens
  - Skip authentication for /health endpoint
  - _Requirements: 15.1, 15.2, 15.3, 11.1_

- [x] 6. Implement email provider service (Mailjet)




- [x] 6.1 Create email provider service with Mailjet integration

  - Initialize Mailjet client with API credentials
  - Implement send_email() method with async httpx calls
  - Map Mailjet error codes to internal error codes
  - Store provider_message_id and full response
  - _Requirements: 2.3, 2.4, 17.1, 17.2_


- [x] 6.2 Implement retry logic with exponential backoff for emails






  - Retry on network timeouts and 5xx errors (2 min, 10 min backoff)
  - Do not retry on 400, 401 errors
  - Move to DLQ after 3 failed attempts
  - _Requirements: 2.5, 12.1, 12.2, 12.3, 12.4_


- [x] 6.3 Implement circuit breaker for Mailjet



  - Track consecutive failures (threshold: 5)
  - Open circuit for 30 seconds after threshold
  - Implement half-open state with single test request
  - Close circuit on successful request

  - _Requirements: 14.1, 14.2, 14.3, 14.4, 14.5_

- [x] 6.4 Write unit tests for email provider service




  - Test successful email sending
  - Test error handling and retry logic
  - Test circuit breaker state transitions
  - _Requirements: 2.3, 2.4, 2.5, 12.1, 14.1_

- [x] 7. Implement push provider service (OneSignal)



- [x] 7.1 Create push provider service with OneSignal integration


  - Implement send_push() method with async httpx calls
  - Map OneSignal error codes to internal error codes
  - Store notification_id and full response
  - _Requirements: 3.2, 3.3, 17.1, 17.2_

- [x] 7.2 Implement device token fetching from User Management Service

  - Make authenticated GET request to /api/users/{user_id}/devices
  - Include service JWT in Authorization header
  - Filter for active devices only
  - Handle 404 and service unavailable errors
  - _Requirements: 27.1, 27.2, 27.3, 27.4, 27.5_

- [x] 7.3 Implement invalid token cleanup


  - Detect 400 errors indicating invalid device token
  - Remove invalid token from user profile
  - Emit notification.device_invalid event to Redis Stream
  - _Requirements: 3.4, 18.3_

- [x] 7.4 Implement retry logic with exponential backoff for push

  - Retry on network timeouts and 5xx errors (1 min, 5 min backoff)
  - Do not retry on 400 errors (invalid token)
  - Move to DLQ after 3 failed attempts
  - _Requirements: 3.5, 12.5_

- [x] 7.5 Write unit tests for push provider service


  - Test successful push sending
  - Test device token fetching
  - Test invalid token handling
  - Test retry logic
  - _Requirements: 3.2, 3.3, 3.4, 27.1_

- [x] 8. Implement FastAPI endpoints




- [x] 8.1 Create POST /notify endpoint


  - Validate request body with NotificationRequest schema
  - Check user preferences for channel opt-out
  - Check rate limits (OTP or general)
  - Queue notification task to appropriate Celery queue based on priority
  - Return 200 with notification_id and queued_at timestamp
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 10.2, 10.3, 6.1, 7.1, 26.1, 26.2, 26.3_

- [x] 8.2 Create GET /health endpoint


  - Check PostgreSQL connectivity with timeout
  - Check Redis connectivity with timeout
  - Check Celery worker availability
  - Return 200 with "healthy" status if all checks pass
  - Return 503 with "unhealthy" status if any check fails
  - _Requirements: 11.1, 11.2, 11.3, 11.4, 11.5_

- [x] 8.3 Create GET /delivery-logs/{user_id} endpoint


  - Validate JWT and extract user context
  - Check authorization (user can only query own logs unless admin)
  - Apply query filters (channel, status, from_date, to_date)
  - Implement pagination with limit and offset
  - Return logs ordered by created_at descending with total count
  - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5, 29.3, 29.4, 29.5_

- [x] 8.4 Implement error handlers for FastAPI


  - Create exception handler for ValidationError (400)
  - Create exception handler for RateLimitExceeded (429)
  - Create exception handler for AuthenticationError (401)
  - Create exception handler for AuthorizationError (403)
  - Return consistent error response format with error code, message, details, request_id
  - _Requirements: 1.4, 1.5, 6.2, 6.3, 7.2, 7.3, 15.2_

- [x] 8.5 Write integration tests for API endpoints


  - Test POST /notify with valid request
  - Test POST /notify with rate limiting
  - Test GET /health endpoint
  - Test GET /delivery-logs with authorization
  - _Requirements: 1.1, 1.3, 9.1, 9.2, 11.4_

- [x] 9. Implement Celery tasks for notification delivery





- [x] 9.1 Create send_email_task for email delivery


  - Fetch and render email template
  - Send email via Mailjet provider service
  - Create delivery_log record with status and provider response
  - Emit notification.sent or notification.failed event
  - Implement retry with exponential backoff (bind=True, max_retries=3)
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 8.3, 18.1, 18.2, 12.1, 12.2_

- [x] 9.2 Create send_push_task for push delivery


  - Fetch device tokens from User Management Service
  - Fetch and render push template
  - Send push via OneSignal provider service
  - Create delivery_log record with status and provider response
  - Handle invalid device tokens
  - Emit notification.sent or notification.failed event
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 8.3, 18.1, 18.2, 27.1_

- [x] 9.3 Implement task routing based on priority


  - Route high priority tasks to notifications.high queue
  - Route default priority tasks to notifications.default queue
  - Route low priority tasks to notifications.low queue
  - Configure Celery to process queues in priority order
  - _Requirements: 26.1, 26.2, 26.3, 26.4, 26.5_

- [x] 9.4 Write integration tests for Celery tasks


  - Test email task with mock Mailjet
  - Test push task with mock OneSignal
  - Test task retry on failure
  - Test delivery log creation
  - _Requirements: 2.1, 2.3, 3.1, 3.3, 8.1, 8.3_

- [x] 10. Implement Redis Stream event consumption






- [x] 10.1 Create event consumer task for Redis Streams



  - Subscribe to platform.events stream with consumer group "notifications-service"
  - Read events in batches (count=10, block=5000ms)
  - Map event types to notification templates (user.created → welcome_email, trip.ended → trip_summary)
  - Queue appropriate notification tasks
  - Acknowledge processed events with XACK
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5_

- [x] 10.2 Implement event-to-template mapping



  - Create mapping configuration for all event types
  - Handle user.created, user.kyc.updated, booking.created, dispatch.offered, dispatch.accepted, trip.created, trip.ended, incident.reported
  - Extract relevant data from events for template rendering
  - _Requirements: 4.2, 4.3_

- [x] 10.3 Write integration tests for event consumption




  - Test consuming user.created event
  - Test event-to-template mapping
  - Test event acknowledgment
  - _Requirements: 4.1, 4.2, 4.3, 4.4_

- [x] 11. Implement Dead Letter Queue (DLQ) management


- [x] 11.1 Create DLQ publisher for failed notifications
  - Publish failed notification details to notifications.dlq Redis Stream
  - Include original request, error details, and retry history
  - Set TTL of 7 days on DLQ messages
  - _Requirements: 13.1, 13.2, 13.3_

- [x] 11.2 Create DLQ monitoring task (Celery Beat)
  - Check DLQ size periodically
  - Trigger critical alert if size exceeds 1000 messages
  - Expose DLQ size via Prometheus gauge
  - _Requirements: 13.4, 13.5_

- [x] 12. Implement structured logging








- [x] 12.1 Configure structlog for JSON logging

  - Set up structlog with JSON renderer
  - Configure log levels (DEBUG, INFO, WARN, ERROR)
  - Add timestamp, level, logger, message, context fields
  - _Requirements: 21.1, 21.4, 21.5_

- [x] 12.2 Add logging to all key operations

  - Log notification sent/failed with context (notification_id, user_id, channel, template_id, provider, duration_ms)
  - Log event consumption with context
  - Log errors with stack trace and request_id
  - Log retry attempts and circuit breaker state changes
  - _Requirements: 21.2, 21.3, 21.4, 21.5_

- [x] 13. Implement Prometheus metrics



- [x] 13.1 Create metrics definitions


  - Define notifications_sent_total counter with channel and status labels
  - Define notifications_delivery_duration_seconds histogram with channel label
  - Define provider_requests_total counter with provider and status labels
  - Define celery_queue_length gauge with queue label
  - Define notifications_dlq_size gauge
  - _Requirements: 22.2, 22.3, 22.4, 22.5, 13.5_

- [x] 13.2 Instrument code with metrics


  - Increment notifications_sent_total on delivery
  - Record delivery duration in histogram
  - Track provider requests and response times
  - Update queue length gauges periodically
  - _Requirements: 22.2, 22.3, 22.4, 22.5_

- [x] 13.3 Create /metrics endpoint for Prometheus scraping


  - Expose metrics in Prometheus format
  - Restrict access to internal network only
  - _Requirements: 22.1_

- [x] 14. Implement distributed tracing




- [x] 14.1 Set up OpenTelemetry instrumentation


  - Instrument FastAPI with FastAPIInstrumentor
  - Instrument SQLAlchemy with SQLAlchemyInstrumentor
  - Instrument Redis with RedisInstrumentor
  - Configure trace exporter (Jaeger or Zipkin)
  - _Requirements: 23.4, 23.5_

- [x] 14.2 Add manual spans for key operations


  - Create spans for template rendering
  - Create spans for provider API calls
  - Create spans for database queries
  - Set span attributes (notification.id, notification.channel)
  - _Requirements: 23.3_

- [x] 14.3 Implement trace context propagation


  - Extract trace context from incoming requests (traceparent header)
  - Inject trace context into outgoing requests
  - _Requirements: 23.1, 23.2_

- [x] 15. Implement Celery Beat scheduled tasks




- [x] 15.1 Create cleanup task for old delivery logs

  - Delete delivery_logs older than 90 days
  - Run daily at 2 AM
  - _Requirements: 8.5_

- [x] 15.2 Create DLQ monitoring task

  - Check DLQ size every 5 minutes
  - Alert if threshold exceeded
  - _Requirements: 13.4_

- [x] 15.3 Create metrics aggregation task

  - Aggregate queue lengths every minute
  - Update Prometheus gauges
  - _Requirements: 22.5_

- [x] 16. Implement feature flags



- [x] 16.1 Add feature flag configuration to Settings

  - Define ENABLE_PUSH_NOTIFICATIONS flag
  - Define ENABLE_EMAIL_NOTIFICATIONS flag
  - Define ENABLE_RETRY_LOGIC flag
  - Define ENABLE_CIRCUIT_BREAKER flag
  - _Requirements: 25.1, 25.2, 25.3, 25.4_

- [x] 16.2 Implement feature flag checks in code

  - Check ENABLE_PUSH_NOTIFICATIONS before sending push
  - Check ENABLE_EMAIL_NOTIFICATIONS before sending email
  - Check ENABLE_RETRY_LOGIC before retrying
  - Check ENABLE_CIRCUIT_BREAKER before circuit breaker logic
  - Log feature flag states at startup
  - _Requirements: 25.1, 25.2, 25.3, 25.4, 25.5_
-

- [x] 17. Implement graceful shutdown






- [x] 17.1 Add signal handlers for SIGTERM

  - Stop accepting new requests on SIGTERM
  - Wait up to 30 seconds for in-flight requests to complete
  - Close database connections cleanly
  - Close Redis connections cleanly
  - Log shutdown complete message
  - _Requirements: 30.1, 30.2, 30.3, 30.4, 30.5_
- [x] 18. Create deployment configuration






- [ ] 18. Create deployment configuration


- [x] 18.1 Create Dockerfile for containerization

  - Use python:3.11-slim base image
  - Install system dependencies (postgresql-client)
  - Copy application code and dependencies
  - Create non-root user
  - Add health check
  - Expose port 8000



- [ ] 18.2 Create docker-compose.yml for local development
  - Define api, worker, beat, db, redis services
  - Configure environment variables
  - Set up volumes for data persistence
  - Configure service dependencies


- [x] 18.3 Create systemd service files for production

  - Create notification-api.service for FastAPI
  - Create notification-worker.service for Celery workers
  - Create notification-beat.service for Celery Beat
  - Configure restart policies and environment files

- [x] 18.4 Create Nginx configuration


  - Configure reverse proxy to FastAPI
  - Set up SSL/TLS with Let's Encrypt
  - Implement rate limiting at Ngi

nx level
  - Configure timeouts and headers
-


- [x] 19. Create database backup scripts




- [x] 19.1 Create backup script for PostgreSQL

  - Use pg_dump to create compressed backups
  - Keep last 7 days of backups
  - Optional: Upload to S3 or Dig

italOcean Spaces

- [x] 19.2 Set up cron job for da

ily backups
  - Schedule backup at 2 AM daily
  - Configure backup retention policy

- [x] 20. Create documentation





- [x] 20.1 Update README.md with setup instructions

  - Document prerequisites
  - Document installation steps
  - Document environment variables
  - Document running locally and with Docker


- [ ] 20.2 Create API documentation
  - Document all endpoints with examples
  - Document authentication requirements
  - Document error responses


- [ ] 20.3 Create deployment guide
  - Document production deployment steps
  - Document Nginx configuration
  - Document systemd service setup
  - Document backup and recovery procedures
