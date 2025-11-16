# Production Deployment Guide

## Overview

This guide covers deploying the Notification Microservice to a production environment on a DigitalOcean Droplet running Ubuntu 22.04 LTS.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Server Setup](#server-setup)
3. [Application Installation](#application-installation)
4. [Nginx Configuration](#nginx-configuration)
5. [Systemd Service Setup](#systemd-service-setup)
6. [SSL/TLS Configuration](#ssltls-configuration)
7. [Database Backup and Recovery](#database-backup-and-recovery)
8. [Monitoring and Logging](#monitoring-and-logging)
9. [Scaling](#scaling)
10. [Troubleshooting](#troubleshooting)

## Prerequisites

### Infrastructure Requirements

- **Droplet**: Ubuntu 22.04 LTS (minimum 2 vCPUs, 4GB RAM)
- **PostgreSQL 15**: Dedicated database instance or managed database
- **Redis**: Connection to API Gateway Redis cluster
- **Domain**: Configured DNS pointing to droplet IP
- **Firewall**: Ports 80, 443, and 22 open

### External Services

- **Mailjet Account**: API key and secret key
- **OneSignal Account**: REST API key and app ID
- **User Management Service**: Accessible endpoint for device tokens

### Local Requirements

- SSH access to the droplet
- `sudo` privileges on the droplet

## Server Setup

### 1. Initial Server Configuration

```bash
# Update system packages
sudo apt-get update
sudo apt-get upgrade -y

# Install required system packages
sudo apt-get install -y \
  python3.11 \
  python3.11-venv \
  python3-pip \
  postgresql-client \
  redis-tools \
  nginx \
  certbot \
  python3-certbot-nginx \
  git \
  curl \
  htop \
  vim

# Create application user
sudo useradd -m -s /bin/bash appuser
sudo usermod -aG sudo appuser
```

### 2. Configure Firewall

```bash
# Enable UFW firewall
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable

# Verify firewall status
sudo ufw status
```

### 3. Set Up PostgreSQL Database

**Option A: Using Managed Database (Recommended)**

```bash
# No installation needed - use DigitalOcean Managed Database
# Note the connection string from DigitalOcean dashboard
```

**Option B: Local PostgreSQL Installation**

```bash
# Install PostgreSQL 15
sudo apt-get install -y postgresql-15 postgresql-contrib-15

# Start and enable PostgreSQL
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Create database and user
sudo -u postgres psql << EOF
CREATE DATABASE notifications;
CREATE USER notif_user WITH ENCRYPTED PASSWORD 'secure_password_here';
GRANT ALL PRIVILEGES ON DATABASE notifications TO notif_user;
\c notifications
GRANT ALL ON SCHEMA public TO notif_user;
EOF

# Configure PostgreSQL for remote connections (if needed)
sudo nano /etc/postgresql/15/main/postgresql.conf
# Set: listen_addresses = '*'

sudo nano /etc/postgresql/15/main/pg_hba.conf
# Add: host notifications notif_user 0.0.0.0/0 md5

sudo systemctl restart postgresql
```

## Application Installation

### 1. Clone Repository

```bash
# Create application directory
sudo mkdir -p /opt/notification-service
sudo chown appuser:appuser /opt/notification-service

# Switch to application user
sudo su - appuser

# Clone repository
cd /opt
git clone <repository-url> notification-service
cd notification-service
```

### 2. Create Virtual Environment

```bash
# Create virtual environment
python3.11 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install dependencies
pip install -r requirements.txt
```

### 3. Configure Environment Variables

```bash
# Create production environment file
sudo nano /opt/notification-service/.env
```

Add the following configuration:

```bash
# Application Configuration
APP_ENV=production
APP_NAME=notification-service

# Database Configuration
DATABASE_URL=postgresql+asyncpg://notif_user:secure_password@localhost:5432/notifications

# Redis Configuration (API Gateway)
REDIS_URL=redis://api-gateway-host:6379/0
REDIS_USE_TLS=true

# JWT Authentication
JWT_SECRET=your-very-secure-secret-key-min-32-characters
JWT_ALGORITHM=HS256
JWT_EXPIRATION_MINUTES=60

# Mailjet Configuration
MAILJET_API_KEY=your_mailjet_api_key
MAILJET_SECRET_KEY=your_mailjet_secret_key

# OneSignal Configuration
ONESIGNAL_API_KEY=your_onesignal_api_key
ONESIGNAL_APP_ID=your_onesignal_app_id

# User Management Service
USER_SERVICE_URL=https://users.example.com

# Rate Limiting
OTP_RATE_LIMIT_10MIN=3
OTP_RATE_LIMIT_1HOUR=10
NOTIFICATION_RATE_LIMIT_HOURLY=100
NOTIFICATION_RATE_LIMIT_DAILY=500

# Feature Flags
ENABLE_PUSH_NOTIFICATIONS=true
ENABLE_EMAIL_NOTIFICATIONS=true
ENABLE_RETRY_LOGIC=true
ENABLE_CIRCUIT_BREAKER=true

# Database Connection Pool
DB_POOL_SIZE=20
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=3600

# Retry Configuration
EMAIL_RETRY_BACKOFF_MINUTES=2,10
PUSH_RETRY_BACKOFF_MINUTES=1,5
MAX_RETRY_ATTEMPTS=3

# Circuit Breaker
CIRCUIT_BREAKER_THRESHOLD=5
CIRCUIT_BREAKER_TIMEOUT=30

# Caching
TEMPLATE_CACHE_TTL=300

# Logging and Monitoring
LOG_LEVEL=INFO
ENABLE_TRACING=true
JAEGER_AGENT_HOST=localhost
JAEGER_AGENT_PORT=6831
TRACE_SAMPLE_RATE=0.1
```

**Secure the environment file:**

```bash
sudo chmod 600 /opt/notification-service/.env
sudo chown appuser:appuser /opt/notification-service/.env
```

### 4. Run Database Migrations

```bash
# Activate virtual environment
cd /opt/notification-service
source venv/bin/activate

# Run migrations
alembic upgrade head

# Verify tables were created
PGPASSWORD=secure_password psql -h localhost -U notif_user -d notifications -c "\dt"
```

## Nginx Configuration

### 1. Create Nginx Configuration File

```bash
sudo nano /etc/nginx/sites-available/notification-service
```

Add the following configuration:

```nginx
# Rate limiting zones
limit_req_zone $binary_remote_addr zone=notify_limit:10m rate=10r/s;
limit_req_zone $binary_remote_addr zone=api_limit:10m rate=100r/s;

# Upstream backend
upstream notification_backend {
    server 127.0.0.1:8000 max_fails=3 fail_timeout=30s;
    keepalive 32;
}

# HTTP server - redirect to HTTPS
server {
    listen 80;
    listen [::]:80;
    server_name notifications.example.com;

    # Let's Encrypt challenge
    location /.well-known/acme-challenge/ {
        root /var/www/html;
    }

    # Redirect all other traffic to HTTPS
    location / {
        return 301 https://$server_name$request_uri;
    }
}

# HTTPS server
server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name notifications.example.com;

    # SSL certificates (will be configured by certbot)
    ssl_certificate /etc/letsencrypt/live/notifications.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/notifications.example.com/privkey.pem;

    # SSL configuration
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers 'ECDHE-ECDSA-AES128-GCM-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384';
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 10m;
    ssl_stapling on;
    ssl_stapling_verify on;

    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    # Logging
    access_log /var/log/nginx/notification-service-access.log;
    error_log /var/log/nginx/notification-service-error.log;

    # Client body size limit
    client_max_body_size 1M;

    # Timeouts
    proxy_connect_timeout 60s;
    proxy_send_timeout 60s;
    proxy_read_timeout 60s;

    # Health check endpoint (no rate limiting)
    location /health {
        proxy_pass http://notification_backend;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        access_log off;
    }

    # Metrics endpoint (restrict to internal network)
    location /metrics {
        allow 10.0.0.0/8;      # Internal network
        allow 172.16.0.0/12;   # Internal network
        allow 192.168.0.0/16;  # Internal network
        deny all;

        proxy_pass http://notification_backend;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
    }

    # Notify endpoint (stricter rate limiting)
    location /notify {
        limit_req zone=notify_limit burst=20 nodelay;
        limit_req_status 429;

        proxy_pass http://notification_backend;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
    }

    # All other API endpoints
    location / {
        limit_req zone=api_limit burst=50 nodelay;
        limit_req_status 429;

        proxy_pass http://notification_backend;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Request-ID $request_id;
    }
}
```

### 2. Enable Nginx Configuration

```bash
# Create symbolic link
sudo ln -s /etc/nginx/sites-available/notification-service /etc/nginx/sites-enabled/

# Remove default site
sudo rm /etc/nginx/sites-enabled/default

# Test Nginx configuration
sudo nginx -t

# Reload Nginx
sudo systemctl reload nginx
```

## Systemd Service Setup

### 1. Create API Service File

```bash
sudo nano /etc/systemd/system/notification-api.service
```

Add the following:

```ini
[Unit]
Description=Notification Service API
After=network.target postgresql.service

[Service]
Type=notify
User=appuser
Group=appuser
WorkingDirectory=/opt/notification-service
Environment="PATH=/opt/notification-service/venv/bin"
EnvironmentFile=/opt/notification-service/.env
ExecStart=/opt/notification-service/venv/bin/uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 4 \
    --log-level info \
    --access-log \
    --use-colors
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
KillSignal=SIGTERM
TimeoutStopSec=30
Restart=always
RestartSec=5

# Security
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/opt/notification-service

[Install]
WantedBy=multi-user.target
```

### 2. Create Celery Worker Service File

```bash
sudo nano /etc/systemd/system/notification-worker.service
```

Add the following:

```ini
[Unit]
Description=Notification Service Celery Worker
After=network.target redis.service

[Service]
Type=forking
User=appuser
Group=appuser
WorkingDirectory=/opt/notification-service
Environment="PATH=/opt/notification-service/venv/bin"
EnvironmentFile=/opt/notification-service/.env
ExecStart=/opt/notification-service/venv/bin/celery -A app.celery_app worker \
    --loglevel=info \
    --concurrency=10 \
    --max-tasks-per-child=1000 \
    --time-limit=300 \
    --soft-time-limit=270 \
    -Q notifications.high,notifications.default,notifications.low \
    --pidfile=/var/run/celery/worker.pid \
    --logfile=/var/log/celery/worker.log
ExecReload=/bin/kill -s HUP $MAINPID
ExecStop=/bin/kill -s TERM $MAINPID
KillMode=mixed
TimeoutStopSec=60
Restart=always
RestartSec=10

# Create runtime directories
RuntimeDirectory=celery
RuntimeDirectoryMode=0755
LogsDirectory=celery
LogsDirectoryMode=0755

# Security
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

### 3. Create Celery Beat Service File

```bash
sudo nano /etc/systemd/system/notification-beat.service
```

Add the following:

```ini
[Unit]
Description=Notification Service Celery Beat
After=network.target redis.service

[Service]
Type=simple
User=appuser
Group=appuser
WorkingDirectory=/opt/notification-service
Environment="PATH=/opt/notification-service/venv/bin"
EnvironmentFile=/opt/notification-service/.env
ExecStart=/opt/notification-service/venv/bin/celery -A app.celery_app beat \
    --loglevel=info \
    --pidfile=/var/run/celery/beat.pid \
    --logfile=/var/log/celery/beat.log
ExecReload=/bin/kill -s HUP $MAINPID
ExecStop=/bin/kill -s TERM $MAINPID
Restart=always
RestartSec=10

# Create runtime directories
RuntimeDirectory=celery
RuntimeDirectoryMode=0755
LogsDirectory=celery
LogsDirectoryMode=0755

# Security
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

### 4. Enable and Start Services

```bash
# Reload systemd daemon
sudo systemctl daemon-reload

# Enable services to start on boot
sudo systemctl enable notification-api
sudo systemctl enable notification-worker
sudo systemctl enable notification-beat

# Start services
sudo systemctl start notification-api
sudo systemctl start notification-worker
sudo systemctl start notification-beat

# Check service status
sudo systemctl status notification-api
sudo systemctl status notification-worker
sudo systemctl status notification-beat
```

### 5. Verify Services

```bash
# Check API is responding
curl http://localhost:8000/health

# View logs
sudo journalctl -u notification-api -f
sudo journalctl -u notification-worker -f
sudo journalctl -u notification-beat -f
```

## SSL/TLS Configuration

### 1. Install SSL Certificate with Let's Encrypt

```bash
# Obtain certificate
sudo certbot --nginx -d notifications.example.com

# Follow prompts:
# - Enter email address
# - Agree to terms of service
# - Choose whether to redirect HTTP to HTTPS (recommended: yes)
```

### 2. Test SSL Configuration

```bash
# Test SSL certificate
sudo certbot certificates

# Test auto-renewal
sudo certbot renew --dry-run
```

### 3. Configure Auto-Renewal

Certbot automatically configures a systemd timer for renewal. Verify it:

```bash
# Check renewal timer
sudo systemctl status certbot.timer

# View next renewal time
sudo systemctl list-timers certbot.timer
```

## Database Backup and Recovery

### 1. Automated Backup Setup

**Option A: Using Systemd Timer (Recommended)**

```bash
# Run setup script
sudo /opt/notification-service/deployment/scripts/setup-backup.sh systemd

# Verify timer is active
sudo systemctl status notification-backup.timer
sudo systemctl list-timers notification-backup.timer
```

**Option B: Using Cron**

```bash
# Run setup script
sudo /opt/notification-service/deployment/scripts/setup-backup.sh cron

# Verify cron job
sudo crontab -u postgres -l
```

### 2. Manual Backup

```bash
# Run backup script manually
sudo -u postgres /opt/notification-service/scripts/backup-db.sh

# Verify backup was created
ls -lh /opt/backups/notifications/
```

### 3. Restore from Backup

```bash
# Stop services
sudo systemctl stop notification-api notification-worker notification-beat

# Restore database
sudo -u postgres /opt/notification-service/scripts/restore-db.sh \
  /opt/backups/notifications/notifications_20251116_020000.sql.gz

# Start services
sudo systemctl start notification-api notification-worker notification-beat

# Verify restoration
curl http://localhost:8000/health
```

### 4. Cloud Storage Integration

**For AWS S3:**

```bash
# Install AWS CLI
sudo apt-get install awscli

# Configure credentials
sudo -u postgres aws configure

# Enable S3 upload in backup service
sudo nano /etc/systemd/system/notification-backup.service
# Add environment variables:
# Environment="ENABLE_S3_UPLOAD=true"
# Environment="S3_BUCKET=your-bucket-name"

sudo systemctl daemon-reload
sudo systemctl restart notification-backup.timer
```

**For DigitalOcean Spaces:**

```bash
# Install AWS CLI (Spaces uses S3-compatible API)
sudo apt-get install awscli

# Configure Spaces credentials
sudo -u postgres aws configure
# Access Key: Your Spaces access key
# Secret Key: Your Spaces secret key

# Enable Spaces upload
sudo nano /etc/systemd/system/notification-backup.service
# Add environment variables:
# Environment="ENABLE_SPACES_UPLOAD=true"
# Environment="SPACES_BUCKET=your-spaces-bucket"
# Environment="SPACES_REGION=nyc3"

sudo systemctl daemon-reload
sudo systemctl restart notification-backup.timer
```

## Monitoring and Logging

### 1. Application Logs

```bash
# View API logs
sudo journalctl -u notification-api -f

# View worker logs
sudo journalctl -u notification-worker -f

# View beat logs
sudo journalctl -u notification-beat -f

# View Nginx access logs
sudo tail -f /var/log/nginx/notification-service-access.log

# View Nginx error logs
sudo tail -f /var/log/nginx/notification-service-error.log
```

### 2. Prometheus Metrics

Configure Prometheus to scrape metrics:

```yaml
# prometheus.yml
scrape_configs:
  - job_name: 'notification-service'
    static_configs:
      - targets: ['localhost:8000']
    metrics_path: '/metrics'
    scrape_interval: 15s
```

### 3. Health Monitoring

Set up a health check monitor:

```bash
# Create health check script
sudo nano /usr/local/bin/check-notification-health.sh
```

Add:

```bash
#!/bin/bash
HEALTH_URL="http://localhost:8000/health"
RESPONSE=$(curl -s -o /dev/null -w "%{http_code}" $HEALTH_URL)

if [ "$RESPONSE" != "200" ]; then
    echo "Health check failed with status $RESPONSE"
    # Send alert (email, Slack, PagerDuty, etc.)
    exit 1
fi

echo "Health check passed"
exit 0
```

```bash
# Make executable
sudo chmod +x /usr/local/bin/check-notification-health.sh

# Add to cron (every 5 minutes)
sudo crontab -e
# Add: */5 * * * * /usr/local/bin/check-notification-health.sh
```

### 4. Log Rotation

Nginx logs are automatically rotated. Configure application log rotation:

```bash
sudo nano /etc/logrotate.d/notification-service
```

Add:

```
/var/log/celery/*.log {
    daily
    rotate 14
    compress
    delaycompress
    notifempty
    missingok
    create 0640 appuser appuser
    sharedscripts
    postrotate
        systemctl reload notification-worker notification-beat > /dev/null 2>&1 || true
    endscript
}
```

## Scaling

### 1. Horizontal Scaling - Add More Workers

```bash
# Create additional worker service
sudo cp /etc/systemd/system/notification-worker.service \
     /etc/systemd/system/notification-worker-2.service

# Edit the new service file
sudo nano /etc/systemd/system/notification-worker-2.service
# Change pidfile and logfile paths to avoid conflicts

# Enable and start
sudo systemctl daemon-reload
sudo systemctl enable notification-worker-2
sudo systemctl start notification-worker-2
```

### 2. Vertical Scaling - Increase Worker Concurrency

```bash
# Edit worker service
sudo nano /etc/systemd/system/notification-worker.service
# Change --concurrency=10 to desired value (e.g., --concurrency=20)

# Restart worker
sudo systemctl daemon-reload
sudo systemctl restart notification-worker
```

### 3. API Server Scaling

```bash
# Edit API service
sudo nano /etc/systemd/system/notification-api.service
# Change --workers 4 to desired value (e.g., --workers 8)

# Restart API
sudo systemctl daemon-reload
sudo systemctl restart notification-api
```

### 4. Database Connection Pool Tuning

```bash
# Edit environment file
sudo nano /opt/notification-service/.env
# Adjust:
# DB_POOL_SIZE=40
# DB_MAX_OVERFLOW=20

# Restart services
sudo systemctl restart notification-api notification-worker
```

## Troubleshooting

### Service Won't Start

```bash
# Check service status
sudo systemctl status notification-api

# View detailed logs
sudo journalctl -u notification-api -n 100 --no-pager

# Check configuration
sudo -u appuser bash
cd /opt/notification-service
source venv/bin/activate
python -c "from app.config import settings; print(settings)"
```

### Database Connection Issues

```bash
# Test database connection
PGPASSWORD=your_password psql -h localhost -U notif_user -d notifications

# Check connection pool
sudo journalctl -u notification-api | grep "pool"

# Verify DATABASE_URL format
cat /opt/notification-service/.env | grep DATABASE_URL
```

### Redis Connection Issues

```bash
# Test Redis connection
redis-cli -h api-gateway-host ping

# Check TLS configuration
redis-cli -h api-gateway-host --tls ping

# View Redis errors in logs
sudo journalctl -u notification-worker | grep -i redis
```

### High Memory Usage

```bash
# Check memory usage
free -h
ps aux | grep celery | awk '{sum+=$6} END {print sum/1024 " MB"}'

# Restart workers to clear memory
sudo systemctl restart notification-worker

# Reduce worker concurrency if needed
sudo nano /etc/systemd/system/notification-worker.service
```

### Celery Tasks Not Processing

```bash
# Check worker status
sudo systemctl status notification-worker

# View worker logs
sudo journalctl -u notification-worker -f

# Check queue lengths
redis-cli -h api-gateway-host LLEN notifications.high
redis-cli -h api-gateway-host LLEN notifications.default
redis-cli -h api-gateway-host LLEN notifications.low

# Purge queues if needed (CAUTION: deletes all pending tasks)
celery -A app.celery_app purge
```

### SSL Certificate Issues

```bash
# Check certificate status
sudo certbot certificates

# Renew certificate manually
sudo certbot renew

# Test Nginx configuration
sudo nginx -t

# Reload Nginx
sudo systemctl reload nginx
```

### Performance Issues

```bash
# Check system resources
htop

# Check database performance
sudo -u postgres psql -d notifications -c "SELECT * FROM pg_stat_activity;"

# Check slow queries
sudo -u postgres psql -d notifications -c "SELECT query, calls, total_time FROM pg_stat_statements ORDER BY total_time DESC LIMIT 10;"

# Analyze database
sudo -u postgres psql -d notifications -c "VACUUM ANALYZE;"
```

## Security Checklist

Before going live, verify:

- [ ] All environment variables are set correctly
- [ ] `.env` file has restricted permissions (600)
- [ ] JWT_SECRET is strong and unique (min 32 characters)
- [ ] Database password is strong
- [ ] SSL/TLS is enabled with valid certificate
- [ ] Firewall is configured (only ports 80, 443, 22 open)
- [ ] Services are running as non-root user (appuser)
- [ ] Database backups are configured and tested
- [ ] Monitoring and alerting are configured
- [ ] Rate limiting is enabled in Nginx
- [ ] Security headers are configured in Nginx
- [ ] Metrics endpoint is restricted to internal network
- [ ] Log rotation is configured
- [ ] Auto-renewal for SSL certificates is working

## Maintenance

### Deploying Updates

```bash
# Switch to application user
sudo su - appuser

# Navigate to application directory
cd /opt/notification-service

# Pull latest changes
git pull origin main

# Activate virtual environment
source venv/bin/activate

# Install updated dependencies
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Exit application user
exit

# Restart services
sudo systemctl restart notification-api
sudo systemctl restart notification-worker
sudo systemctl restart notification-beat

# Verify deployment
curl https://notifications.example.com/health
```

### Database Maintenance

```bash
# Vacuum database
sudo -u postgres psql -d notifications -c "VACUUM ANALYZE;"

# Check database size
sudo -u postgres psql -d notifications -c "SELECT pg_size_pretty(pg_database_size('notifications'));"

# Check table sizes
sudo -u postgres psql -d notifications -c "SELECT schemaname, tablename, pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) AS size FROM pg_tables WHERE schemaname = 'public' ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC;"
```

### Log Cleanup

```bash
# Clean old journal logs (keep last 7 days)
sudo journalctl --vacuum-time=7d

# Clean old Nginx logs
sudo find /var/log/nginx -name "*.gz" -mtime +30 -delete
```

## Support

For deployment issues:
1. Check the troubleshooting section above
2. Review service logs with `journalctl`
3. Verify configuration with health check endpoint
4. Contact the development team with error details and `request_id`
