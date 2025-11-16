# Deployment Guide

This directory contains deployment configurations for the Notification Microservice.

## Directory Structure

```
deployment/
├── nginx/                      # Nginx reverse proxy configuration
│   └── notification-service.conf
├── systemd/                    # Systemd service files for production
│   ├── notification-api.service
│   ├── notification-worker.service
│   └── notification-beat.service
├── scripts/                    # Deployment and maintenance scripts
│   ├── backup-db.sh
│   ├── deploy.sh
│   └── setup-production.sh
└── README.md                   # This file
```

## Local Development with Docker Compose

### Prerequisites
- Docker and Docker Compose installed
- Environment variables configured (see `.env.example`)

### Quick Start

1. Copy environment file:
```bash
cp .env.example .env
# Edit .env with your configuration
```

2. Start all services:
```bash
docker-compose up -d
```

3. Run database migrations:
```bash
docker-compose exec api alembic upgrade head
```

4. View logs:
```bash
docker-compose logs -f api
docker-compose logs -f worker
```

5. Stop services:
```bash
docker-compose down
```

## Production Deployment (DigitalOcean Droplet)

### Prerequisites
- Ubuntu 22.04 LTS droplet
- PostgreSQL 15 installed
- Redis connection to API Gateway
- Domain name configured with DNS

### Installation Steps

1. **Clone repository and setup**:
```bash
cd /opt
sudo git clone <repository-url> notification-service
cd notification-service
sudo chown -R appuser:appuser /opt/notification-service
```

2. **Create virtual environment**:
```bash
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

3. **Configure environment**:
```bash
sudo cp .env.example /opt/notification-service/.env
sudo nano /opt/notification-service/.env
# Set production values for all variables
```

4. **Run database migrations**:
```bash
alembic upgrade head
```

5. **Install systemd services**:
```bash
sudo cp deployment/systemd/*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable notification-api notification-worker notification-beat
sudo systemctl start notification-api notification-worker notification-beat
```

6. **Install Nginx configuration**:
```bash
sudo cp deployment/nginx/notification-service.conf /etc/nginx/sites-available/
sudo ln -s /etc/nginx/sites-available/notification-service.conf /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

7. **Setup SSL with Let's Encrypt**:
```bash
sudo certbot --nginx -d notifications.example.com
```

8. **Setup database backups**:
```bash
sudo cp deployment/scripts/backup-db.sh /opt/notification-service/scripts/
sudo chmod +x /opt/notification-service/scripts/backup-db.sh
sudo crontab -e
# Add: 0 2 * * * /opt/notification-service/scripts/backup-db.sh
```

### Service Management

```bash
# Check service status
sudo systemctl status notification-api
sudo systemctl status notification-worker
sudo systemctl status notification-beat

# View logs
sudo journalctl -u notification-api -f
sudo journalctl -u notification-worker -f
sudo journalctl -u notification-beat -f

# Restart services
sudo systemctl restart notification-api
sudo systemctl restart notification-worker
sudo systemctl restart notification-beat

# Stop services
sudo systemctl stop notification-api notification-worker notification-beat
```

## Monitoring

### Health Check
```bash
curl https://notifications.example.com/health
```

### Metrics (from internal network)
```bash
curl http://localhost:8000/metrics
```

### Logs
- Application logs: `sudo journalctl -u notification-api -f`
- Nginx access logs: `/var/log/nginx/notification-service-access.log`
- Nginx error logs: `/var/log/nginx/notification-service-error.log`

## Scaling

### Horizontal Scaling (Celery Workers)

Add more worker processes:
```bash
# Edit worker service file
sudo nano /etc/systemd/system/notification-worker.service
# Change --concurrency=10 to desired value

# Or add more worker instances
sudo cp /etc/systemd/system/notification-worker.service /etc/systemd/system/notification-worker-2.service
sudo systemctl daemon-reload
sudo systemctl enable notification-worker-2
sudo systemctl start notification-worker-2
```

### Vertical Scaling

Upgrade droplet size and adjust:
- Database connection pool size in `app/config.py`
- Uvicorn workers in systemd service file
- Celery worker concurrency

## Troubleshooting

### Service won't start
```bash
# Check logs
sudo journalctl -u notification-api -n 50

# Check configuration
source /opt/notification-service/venv/bin/activate
python -c "from app.config import settings; print(settings)"
```

### Database connection issues
```bash
# Test database connection
psql -h localhost -U postgres -d notifications

# Check connection pool
# Look for "connection pool exhausted" in logs
```

### Redis connection issues
```bash
# Test Redis connection
redis-cli -h <api-gateway-host> ping

# Check TLS configuration if using SSL
```

### High memory usage
```bash
# Check worker memory
ps aux | grep celery

# Restart workers to clear memory
sudo systemctl restart notification-worker
```

## Security Checklist

- [ ] All environment variables set in `.env` file
- [ ] `.env` file has restricted permissions (600)
- [ ] JWT_SECRET is strong and unique
- [ ] Database password is strong
- [ ] SSL/TLS enabled with valid certificate
- [ ] Firewall configured (only ports 80, 443, 22 open)
- [ ] Services running as non-root user (appuser)
- [ ] Database backups configured and tested
- [ ] Monitoring and alerting configured

## Backup and Recovery

### Manual Backup
```bash
/opt/notification-service/scripts/backup-db.sh
```

### Restore from Backup
```bash
# Stop services
sudo systemctl stop notification-api notification-worker notification-beat

# Restore database
gunzip -c /opt/backups/notifications/notifications_YYYYMMDD_HHMMSS.sql.gz | psql -h localhost -U postgres notifications

# Start services
sudo systemctl start notification-api notification-worker notification-beat
```

## Updates and Maintenance

### Deploying Updates
```bash
cd /opt/notification-service
sudo -u appuser git pull
source venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
sudo systemctl restart notification-api notification-worker notification-beat
```

### Database Maintenance
```bash
# Vacuum database
psql -h localhost -U postgres -d notifications -c "VACUUM ANALYZE;"

# Check database size
psql -h localhost -U postgres -d notifications -c "SELECT pg_size_pretty(pg_database_size('notifications'));"
```
