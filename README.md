# Notification Microservice (rmc-notifications)

A centralized notification delivery system for a ride-hailing platform. Handles email and push notifications through external providers (Mailjet and OneSignal).

## Features

- **Multi-channel delivery**: Email (Mailjet) and Push (OneSignal)
- **Event-driven architecture**: Consumes events from Redis Streams
- **Rate limiting**: OTP and general notification rate limits
- **Retry logic**: Exponential backoff for failed deliveries
- **Circuit breaker**: Fault tolerance for provider failures
- **Template management**: Versioned templates with Jinja2 rendering
- **Delivery tracking**: Comprehensive logging and audit trail
- **Health monitoring**: Prometheus metrics and distributed tracing

## Tech Stack

- **Framework**: FastAPI (async)
- **Task Queue**: Celery with Redis broker
- **Database**: PostgreSQL 15 with asyncpg
- **Cache/Broker**: Redis
- **Migrations**: Alembic
- **Authentication**: JWT
- **Logging**: structlog (JSON format)
- **Monitoring**: Prometheus + OpenTelemetry

## Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Redis 7+
- Mailjet account with API credentials
- OneSignal account with API credentials

## Installation

### 1. Clone the repository

```bash
git clone <repository-url>
cd rmc-notifications
```

### 2. Create virtual environment

```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

```bash
cp .env.example .env
# Edit .env with your configuration
```

### 5. Run database migrations

```bash
alembic upgrade head
```

## Running Locally

### Start all services with Docker Compose

```bash
docker-compose up -d
```

This starts:
- FastAPI application (port 8000)
- Celery worker
- Celery beat scheduler
- PostgreSQL database
- Redis

### Or run services individually

**API Server:**
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Celery Worker:**
```bash
celery -A app.celery worker --loglevel=info --concurrency=4
```

**Celery Beat:**
```bash
celery -A app.celery beat --loglevel=info
```

## Project Structure

```
rmc-notifications/
├── app/
│   ├── __init__.py
│   ├── config.py           # Configuration management
│   ├── database.py         # Database connection
│   ├── redis_client.py     # Redis client
│   ├── models.py           # SQLAlchemy models
│   ├── main.py             # FastAPI application (to be created)
│   ├── routers/            # API endpoints (to be created)
│   ├── services/           # Business logic (to be created)
│   └── tasks/              # Celery tasks (to be created)
├── alembic/
│   ├── versions/
│   │   └── 001_initial_schema.py
│   ├── env.py
│   └── script.py.mako
├── tests/
│   └── __init__.py
├── alembic.ini
├── requirements.txt
├── .env.example
└── README.md
```

## API Endpoints

### POST /notify
Send a notification via email or push.

**Request:**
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

**Response:**
```json
{
  "notification_id": "660e8400-e29b-41d4-a716-446655440001",
  "status": "queued",
  "channel": "email",
  "queued_at": "2025-11-16T10:30:00Z"
}
```

### GET /health
Check service health status.

**Response:**
```json
{
  "status": "healthy",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "celery": "ok"
  },
  "timestamp": "2025-11-16T10:30:00Z"
}
```

### GET /delivery-logs/{user_id}
Query notification delivery history.

**Query Parameters:**
- `channel`: Filter by channel (email/push)
- `status`: Filter by status (sent/failed/pending)
- `from_date`: Start date (ISO 8601)
- `to_date`: End date (ISO 8601)
- `limit`: Results per page (default: 50, max: 200)
- `offset`: Pagination offset

## Database Migrations

### Create a new migration

```bash
alembic revision --autogenerate -m "Description of changes"
```

### Apply migrations

```bash
alembic upgrade head
```

### Rollback migration

```bash
alembic downgrade -1
```

## Testing

Run tests with pytest:

```bash
pytest tests/ -v --cov=app
```

## Configuration

All configuration is managed through environment variables. See `.env.example` for available options.

### Key Configuration Options

- **Rate Limits**: Configure OTP and general notification limits
- **Feature Flags**: Enable/disable push, email, retry logic, circuit breaker
- **Connection Pools**: Adjust database and Redis connection settings
- **Retry Behavior**: Configure backoff intervals and max attempts
- **Cache TTL**: Set template cache duration

## Monitoring

### Prometheus Metrics

Metrics are exposed at `/metrics` endpoint:

- `notifications_sent_total`: Total notifications sent by channel and status
- `notifications_delivery_duration_seconds`: Delivery duration histogram
- `provider_requests_total`: Provider API request counter
- `celery_queue_length`: Queue length gauge
- `notifications_dlq_size`: Dead letter queue size

### Structured Logging

All logs are output in JSON format with contextual information:

```json
{
  "timestamp": "2025-11-16T10:30:00.123Z",
  "level": "INFO",
  "message": "Notification sent successfully",
  "context": {
    "notification_id": "550e8400-e29b-41d4-a716-446655440000",
    "user_id": "123e4567-e89b-12d3-a456-426614174000",
    "channel": "email",
    "provider": "mailjet",
    "duration_ms": 245
  }
}
```

## Development

### Code Style

Follow PEP 8 guidelines. Use type hints for all function signatures.

### Adding New Templates

Templates are stored in the database. Use the admin interface or direct SQL to add new templates:

```sql
INSERT INTO templates (template_id, channel, subject, body, is_active)
VALUES (
  'welcome_email',
  'email',
  'Welcome to our platform, {name}!',
  '<html><body>Hello {name}, welcome aboard!</body></html>',
  true
);
```

## Deployment

See deployment documentation for production setup instructions including:
- Nginx configuration
- Systemd service files
- Database backup scripts
- SSL/TLS setup

## License

[Your License Here]

## Support

For issues and questions, please contact the development team.
