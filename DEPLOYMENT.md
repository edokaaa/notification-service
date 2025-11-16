# Notification Service Deployment Guide

This guide covers deployment options for the Notification Microservice.

## Table of Contents

1. [Local Development](#local-development)
2. [Docker Deployment](#docker-deployment)
3. [Production Deployment](#production-deployment)
4. [Configuration](#configuration)
5. [Monitoring](#monitoring)
6. [Troubleshooting](#troubleshooting)

## Local Development

### Prerequisites

- Python 3.11+
- PostgreSQL 15+
- Redis 7+

### Setup

1. **Clone repository**:
```bash
git clone <repository-url>
cd notification-service
```

2. **Create virtual environment**:
```bash
python3.11 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. **Install dependencies**:
```bash
pip install -r requirements.txt
```

4. **Configure environment**:
```bash
cp .env.example .env
# Edit .env with your local configuration
```

5. **Run database migrations**:
```bash
alembic upgrade head
```

6. **Start services**:

Terminal 1 - API:
```bash
uvicorn app.main:app --reload --port 8000
```

Terminal 2 - Celery Worker:
```bash
celery -A app.celery_app worker --loglevel=info
```

Terminal 3 - Celery Beat:
```bash
celery -A app.celery_app beat --loglevel=info
```

## Docker Deployment

### Using Docker Compose (Recommended for Development)

1. **Configure environment**:
```bash
cp .env.example .env
# Edit .env with your configuration
```

2. **Start all services**:
```bash
docker-compose up -d
```

3. **Run migrations**:
```bash
docker-compose exec api alembic upgrade head
```

4. **View logs**:
```bash
docker-compose logs -f
```

5. **Stop services**:
```bash
docker-compose down
```

### Building Docker Image

```bash
# Build image
docker build -t notification-service:latest .

# Run container
docker run -d \
  --name notification-api \
  -p 8000:8000 \
  --env-file .env \
  notification-service:latest
```

## Production Deployment

### Option 1: DigitalOcean Droplet (Recommended)

#### Prerequisites

- Ubuntu 22.04 LTS droplet (minimum 2GB RAM, 2 vCPUs)
- Domain name with DNS configured
- PostgreSQL 15 installed locally or managed database
- Redis connection to API Gateway

#### Automated Setup

1. **Run setup script**:
```bash
sudo bash deployment/scripts/setup-production.sh
```

2. **Configure environment**:
```bash
sudo nano /opt/notification-service/.env
# Set all production values
```

3. **Run migrations**:
```bash
cd /opt/notification-service
source venv/bin/activate
alembic upgrade head
```

4. **Enable and start services**:
```bash
sudo systemctl enable notification-api notification-worker notification-beat
sudo systemctl start notification-api notification-worker notification-beat
```

5. **Setup SSL certificate**:
```bash
sudo certbot --nginx -d notifications.example.com
```

6. **Configure backups**:
```bash
sudo chmod +x /opt/notification-service/scripts/backup-db.sh
sudo crontab -e
# Add: 0 2 * * * /opt/notification-service/scripts/backup-db.sh
```

#### Manual Setup

See detailed steps in `deployment/README.md`.

### Option 2: Docker in Production

1. **Build and push image**:
```bash
docker build -t your-registry/notification-service:v1.0.0 .
docker push your-registry/notification-service:v1.0.0
```

2. **Deploy with docker-compose**:
```bash
# Use production docker-compose file
docker-compose -f docker-compose.prod.yml up -d
```

### Option 3: Kubernetes

For Kubernetes deployment, create manifests for:
- Deployment (API, Worker, Beat)
- Service (API)
- ConfigMap (environment variables)
- Secret (sensitive credentials)
- Ingress (external access)

Example deployment structure:
```
k8s/
├── deployment-api.yaml
├── deployment-worker.yaml
├── deployment-beat.yaml
├── service.yaml
├── configmap.yaml
├── secret.yaml
└── ingress.yaml
```

## Configuration

### Environment Variables

Required variables:

```bash
# Application
APP_ENV=production
LOG_LEVEL=INFO

# Database
DATABASE_URL=postgresql+asyncpg://user:password@host:5432/notifications

# Redis
REDIS_URL=redis://api-gateway:6379/0
CELERY_BROKER_URL=redis://api-gateway:6379/1
CELERY_RESULT_BACKEND=redis://api-gateway:6379/2

# Authentication
JWT_SECRET=your-strong-secret-key

# Email Provider (Mailjet)
MAILJET_API_KEY=your-mailjet-api-key
MAILJET_SECRET_KEY=your-mailjet-secret-key

# Push Provider (OneSignal)
ONESIGNAL_API_KEY=your-onesignal-api-key

# External Services
USER_MANAGEMENT_SERVICE_URL=http://user-service:8001

# Feature Flags
ENABLE_EMAIL_NOTIFICATIONS=true
ENABLE_PUSH_NOTIFICATIONS=true
ENABLE_RETRY_LOGIC=true
ENABLE_CIRCUIT_BREAKER=true

# Tracing (Optional)
JAEGER_AGENT_HOST=localhost
JAEGER_AGENT_PORT=6831
```

### Security Considerations

1. **Secrets Management**:
   - Never commit `.env` file to Git
   - Use strong, randomly generated secrets
   - Rotate credentials regularly
   - Use environment-specific secrets

2. **File Permissions**:
```bash
chmod 600 /opt/notification-service/.env
chown appuser:appuser /opt/notification-service/.env
```

3. **Firewall Configuration**:
```bash
sudo ufw allow 22/tcp   # SSH
sudo ufw allow 80/tcp   # HTTP
sudo ufw allow 443/tcp  # HTTPS
sudo ufw enable
```

## Monitoring

### Health Checks

```bash
# API health
curl https://notifications.example.com/health

# Expected response:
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

### Metrics

Access Prometheus metrics (internal network only):
```bash
curl http://localhost:8000/metrics
```

### Logs

```bash
# API logs
sudo journalctl -u notification-api -f

# Worker logs
sudo journalctl -u notification-worker -f

# Beat logs
sudo journalctl -u notification-beat -f

# Nginx logs
sudo tail -f /var/log/nginx/notification-service-access.log
sudo tail -f /var/log/nginx/notification-service-error.log
```

### Alerts

Configure alerts for:
- Service health check failures
- High error rates (>5%)
- DLQ size threshold exceeded
- Database connection pool exhausted
- Circuit breaker opened

## Troubleshooting

### Service Won't Start

1. **Check logs**:
```bash
sudo journalctl -u notification-api -n 100
```

2. **Verify configuration**:
```bash
cd /opt/notification-service
source venv/bin/activate
python -c "from app.config import settings; print(settings.dict())"
```

3. **Test database connection**:
```bash
psql -h localhost -U postgres -d notifications
```

### High Memory Usage

1. **Check worker memory**:
```bash
ps aux | grep celery
```

2. **Restart workers**:
```bash
sudo systemctl restart notification-worker
```

3. **Adjust concurrency**:
```bash
# Edit worker service
sudo nano /etc/systemd/system/notification-worker.service
# Change --concurrency value
sudo systemctl daemon-reload
sudo systemctl restart notification-worker
```

### Database Connection Issues

1. **Check connection pool**:
```bash
# Look for "connection pool exhausted" in logs
sudo journalctl -u notification-api | grep "pool"
```

2. **Increase pool size**:
```python
# In app/config.py
db_pool_size: int = 30  # Increase from 20
db_max_overflow: int = 20  # Increase from 10
```

### Provider API Failures

1. **Check circuit breaker status**:
```bash
# Look for circuit breaker logs
sudo journalctl -u notification-worker | grep "circuit"
```

2. **Verify API credentials**:
```bash
# Test Mailjet
curl -X POST https://api.mailjet.com/v3/send \
  -u "$MAILJET_API_KEY:$MAILJET_SECRET_KEY"

# Test OneSignal
curl -X GET https://onesignal.com/api/v1/apps \
  -H "Authorization: Basic $ONESIGNAL_API_KEY"
```

## Deployment Updates

### Rolling Updates

```bash
# Run deployment script
cd /opt/notification-service
sudo -u appuser bash deployment/scripts/deploy.sh
```

### Rollback

```bash
# Stop services
sudo systemctl stop notification-api notification-worker notification-beat

# Restore from backup
cd /opt/notification-service
tar -xzf /opt/backups/notifications/pre-deploy-YYYYMMDD_HHMMSS.tar.gz

# Rollback database (if needed)
alembic downgrade -1

# Start services
sudo systemctl start notification-api notification-worker notification-beat
```

## Performance Tuning

### Database Optimization

```sql
-- Create indexes for common queries
CREATE INDEX CONCURRENTLY idx_delivery_logs_user_created 
ON delivery_logs(user_id, created_at DESC);

-- Vacuum regularly
VACUUM ANALYZE delivery_logs;
```

### Redis Optimization

```bash
# Increase max memory
redis-cli CONFIG SET maxmemory 2gb
redis-cli CONFIG SET maxmemory-policy allkeys-lru
```

### Celery Optimization

```bash
# Increase worker concurrency
celery -A app.celery_app worker --concurrency=20

# Use multiple queues
celery -A app.celery_app worker -Q notifications.high,notifications.default
```

## Backup and Recovery

### Automated Backups

Backups run daily at 2 AM via cron:
```bash
0 2 * * * /opt/notification-service/scripts/backup-db.sh
```

### Manual Backup

```bash
/opt/notification-service/scripts/backup-db.sh
```

### Restore from Backup

```bash
# Stop services
sudo systemctl stop notification-api notification-worker notification-beat

# Restore database
gunzip -c /opt/backups/notifications/notifications_YYYYMMDD_HHMMSS.sql.gz | \
  psql -h localhost -U postgres notifications

# Start services
sudo systemctl start notification-api notification-worker notification-beat
```

## Support

For issues or questions:
1. Check logs first
2. Review this documentation
3. Contact DevOps team
4. Create issue in repository
