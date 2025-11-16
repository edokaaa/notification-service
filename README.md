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
- **Dead Letter Queue**: Failed notification management
- **Graceful shutdown**: Clean service termination

## Tech Stack

- **Framework**: FastAPI (async)
- **Task Queue**: Celery with Redis broker
- **Database**: PostgreSQL 15 with asyncpg
- **Cache/Broker**: Redis
- **Migrations**: Alembic
- **Authentication**: JWT
- **Logging**: structlog (JSON format)
- **Monitoring**: Prometheus + OpenTelemetry (Jaeger)
- **Email Provider**: Mailjet
- **Push Provider**: OneSignal

## Prerequisites

### Required Software

- **Python 3.11+**: Application runtime
- **PostgreSQL 15+**: Primary database
- **Redis 7+**: Message broker and cache
- **Docker & Docker Compose** (optional): For containerized deployment

### External Services

- **Mailjet Account**: Email delivery provider
  - Sign up at https://www.mailjet.com/
  - Obtain API Key and Secret Key from account settings
  
- **OneSignal Account**: Push notification provider
  - Sign up at https://onesignal.com/
  - Create an app and obtain REST API Key
  
- **User Management Service**: For device token retrieval
  - Must expose `/api/users/{user_id}/devices` endpoint
  - Must accept service-to-service JWT authentication

## Installation

### Local Development Setup

#### 1. Clone the repository

```bash
git clone <repository-url>
cd rmc-notifications
```

#### 2. Create and activate virtual environment

**Linux/macOS:**
```bash
python3.11 -m venv venv
source venv/bin/activate
```

**Windows:**
```cmd
python -m venv venv
venv\Scripts\activate
```

#### 3. Install dependencies

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

#### 4. Set up PostgreSQL database

**Option A - Using Docker:**
```bash
docker run -d \
  --name notifications-db \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=your_password \
  -e POSTGRES_DB=notifications \
  -p 5432:5432 \
  postgres:15-alpine
```

**Option B - Local PostgreSQL installation:**
```bash
# Create database
createdb notifications

# Or using psql
psql -U postgres -c "CREATE DATABASE notifications;"
```

#### 5. Set up Redis

**Option A - Using Docker:**
```bash
docker run -d \
  --name notifications-redis \
  -p 6379:6379 \
  redis:7-alpine
```

**Option B - Local Redis installation:**
```bash
# Ubuntu/Debian
sudo apt-get install redis-server
sudo systemctl start redis-server

# macOS
brew install redis
brew services start redis
```

#### 6. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` file with your configuration:

```bash
# Required Configuration
APP_ENV=development
DATABASE_URL=postgresql+asyncpg://postgres:your_password@localhost:5432/notifications
REDIS_URL=redis://localhost:6379/0

# JWT Authentication
JWT_SECRET=your-secret-key-min-32-chars
JWT_ALGORITHM=HS256

# Mailjet Configuration
MAILJET_API_KEY=your_mailjet_api_key
MAILJET_SECRET_KEY=your_mailjet_secret_key

# OneSignal Configuration
ONESIGNAL_API_KEY=your_onesignal_api_key
ONESIGNAL_APP_ID=your_onesignal_app_id

# User Management Service
USER_SERVICE_URL=http://localhost:8001

# Optional: Feature Flags (default: true)
ENABLE_PUSH_NOTIFICATIONS=true
ENABLE_EMAIL_NOTIFICATIONS=true
ENABLE_RETRY_LOGIC=true
ENABLE_CIRCUIT_BREAKER=true

# Optional: Rate Limits
OTP_RATE_LIMIT_10MIN=3
OTP_RATE_LIMIT_1HOUR=10
NOTIFICATION_RATE_LIMIT_HOURLY=100
NOTIFICATION_RATE_LIMIT_DAILY=500
```

#### 7. Run database migrations

```bash
alembic upgrade head
```

This creates the following tables:
- `templates`: Notification templates with versioning
- `delivery_logs`: Delivery tracking and audit trail
- `user_preferences`: User channel preferences

#### 8. Verify installation

```bash
# Test database connection
python -c "from app.database import check_db_health; import asyncio; print('DB:', asyncio.run(check_db_health()))"

# Test Redis connection
python -c "from app.redis_client import redis_client; import asyncio; print('Redis:', asyncio.run(redis_client.check_health()))"

# Test configuration loading
python -c "from app.config import settings; print('Config loaded:', settings.app_name)"
```

## Running Locally

### Option 1: Docker Compose (Recommended)

Start all services with a single command:

```bash
docker-compose up -d
```

This starts:
- **API Server**: FastAPI application (port 8000)
- **Celery Worker**: Background task processor
- **Celery Beat**: Scheduled task scheduler
- **PostgreSQL**: Database (port 5432)
- **Redis**: Message broker and cache (port 6379)

**Useful Docker Compose commands:**

```bash
# View logs
docker-compose logs -f api
docker-compose logs -f worker
docker-compose logs -f beat

# Stop services
docker-compose down

# Rebuild after code changes
docker-compose up -d --build

# Run migrations
docker-compose exec api alembic upgrade head

# Access API container shell
docker-compose exec api bash
```

### Option 2: Run Services Individually

For development with hot-reload:

**Terminal 1 - API Server:**
```bash
source venv/bin/activate  # Windows: venv\Scripts\activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 - Celery Worker:**
```bash
source venv/bin/activate
celery -A app.celery_app worker --loglevel=info --concurrency=4 -Q notifications.high,notifications.default,notifications.low
```

**Terminal 3 - Celery Beat (Scheduled Tasks):**
```bash
source venv/bin/activate
celery -A app.celery_app beat --loglevel=info
```

**Terminal 4 - Monitor Celery (Optional):**
```bash
source venv/bin/activate
celery -A app.celery_app flower --port=5555
# Access at http://localhost:5555
```

### Accessing the Application

- **API Documentation**: http://localhost:8000/docs (Swagger UI)
- **Alternative API Docs**: http://localhost:8000/redoc (ReDoc)
- **Health Check**: http://localhost:8000/health
- **Metrics**: http://localhost:8000/metrics (Prometheus format)
- **Celery Flower** (if running): http://localhost:5555

### Testing the API

**Send a test notification:**

```bash
# Get a JWT token first (from your auth service)
export TOKEN="your-jwt-token"

# Send email notification
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $TOKEN" \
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

# Check health
curl http://localhost:8000/health

# Query delivery logs
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?limit=10" \
  -H "Authorization: Bearer $TOKEN"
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

## Environment Variables

All configuration is managed through environment variables. See `.env.example` for a complete template.

### Core Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `APP_ENV` | Yes | - | Environment: `development`, `staging`, `production` |
| `APP_NAME` | No | `notification-service` | Application name for logging |
| `DATABASE_URL` | Yes | - | PostgreSQL connection string (asyncpg format) |
| `REDIS_URL` | Yes | - | Redis connection string |
| `REDIS_USE_TLS` | No | `false` | Enable TLS for Redis connection |

### Authentication

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `JWT_SECRET` | Yes | - | Secret key for JWT validation (min 32 chars) |
| `JWT_ALGORITHM` | No | `HS256` | JWT signing algorithm |
| `JWT_EXPIRATION_MINUTES` | No | `60` | JWT token expiration time |

### Provider Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `MAILJET_API_KEY` | Yes | - | Mailjet API key |
| `MAILJET_SECRET_KEY` | Yes | - | Mailjet secret key |
| `ONESIGNAL_API_KEY` | Yes | - | OneSignal REST API key |
| `ONESIGNAL_APP_ID` | Yes | - | OneSignal application ID |
| `USER_SERVICE_URL` | Yes | - | User Management Service base URL |

### Rate Limiting

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `OTP_RATE_LIMIT_10MIN` | No | `3` | Max OTP notifications per 10 minutes |
| `OTP_RATE_LIMIT_1HOUR` | No | `10` | Max OTP notifications per hour |
| `NOTIFICATION_RATE_LIMIT_HOURLY` | No | `100` | Max notifications per hour |
| `NOTIFICATION_RATE_LIMIT_DAILY` | No | `500` | Max notifications per day |

### Feature Flags

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `ENABLE_PUSH_NOTIFICATIONS` | No | `true` | Enable/disable push notifications |
| `ENABLE_EMAIL_NOTIFICATIONS` | No | `true` | Enable/disable email notifications |
| `ENABLE_RETRY_LOGIC` | No | `true` | Enable/disable retry on failures |
| `ENABLE_CIRCUIT_BREAKER` | No | `true` | Enable/disable circuit breaker |

### Database Connection Pool

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `DB_POOL_SIZE` | No | `20` | Connection pool size |
| `DB_MAX_OVERFLOW` | No | `10` | Max overflow connections |
| `DB_POOL_TIMEOUT` | No | `30` | Pool timeout in seconds |
| `DB_POOL_RECYCLE` | No | `3600` | Connection recycle time in seconds |

### Retry Configuration

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `EMAIL_RETRY_BACKOFF_MINUTES` | No | `2,10` | Comma-separated backoff intervals |
| `PUSH_RETRY_BACKOFF_MINUTES` | No | `1,5` | Comma-separated backoff intervals |
| `MAX_RETRY_ATTEMPTS` | No | `3` | Maximum retry attempts |

### Circuit Breaker

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `CIRCUIT_BREAKER_THRESHOLD` | No | `5` | Failures before opening circuit |
| `CIRCUIT_BREAKER_TIMEOUT` | No | `30` | Timeout in seconds before half-open |

### Caching

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `TEMPLATE_CACHE_TTL` | No | `300` | Template cache TTL in seconds (5 min) |

### Logging and Monitoring

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `LOG_LEVEL` | No | `INFO` | Logging level: `DEBUG`, `INFO`, `WARN`, `ERROR` |
| `ENABLE_TRACING` | No | `false` | Enable distributed tracing |
| `JAEGER_AGENT_HOST` | No | `localhost` | Jaeger agent hostname |
| `JAEGER_AGENT_PORT` | No | `6831` | Jaeger agent port |
| `TRACE_SAMPLE_RATE` | No | `0.1` | Trace sampling rate (0.0-1.0) |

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
