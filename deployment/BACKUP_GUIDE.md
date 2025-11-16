# Database Backup and Recovery Guide

This guide covers the database backup and recovery system for the Notification Microservice.

## Overview

The backup system provides:
- **Automated daily backups** at 2:00 AM
- **7-day retention policy** (configurable)
- **Compressed backups** using gzip
- **Optional cloud storage** integration (AWS S3 or DigitalOcean Spaces)
- **Systemd timer or cron** scheduling options
- **Automated restore** with verification

## Quick Start

### Setup Automated Backups

**Using systemd timer (recommended):**
```bash
sudo deployment/scripts/setup-backup.sh systemd
```

**Using cron:**
```bash
sudo deployment/scripts/setup-backup.sh cron
```

### Manual Backup
```bash
sudo -u postgres /opt/notification-service/scripts/backup-db.sh
```

### Restore from Backup
```bash
sudo -u postgres /opt/notification-service/scripts/restore-db.sh /opt/backups/notifications/notifications_20250116_020000.sql.gz
```

## Backup System Components

### 1. Backup Script (`backup-db.sh`)

**Location:** `/opt/notification-service/scripts/backup-db.sh`

**Features:**
- Creates compressed PostgreSQL dumps using `pg_dump`
- Validates database connectivity before backup
- Verifies backup file integrity
- Implements retention policy (deletes old backups)
- Supports cloud storage uploads (S3/Spaces)
- Comprehensive logging

**Configuration via environment variables:**
```bash
BACKUP_DIR=/opt/backups/notifications    # Backup directory
DB_NAME=notifications                     # Database name
DB_HOST=localhost                         # Database host
DB_PORT=5432                              # Database port
DB_USER=postgres                          # Database user
PGPASSWORD=your_password                  # Database password
RETENTION_DAYS=7                          # Days to keep backups
LOG_FILE=/var/log/notification-backup.log # Log file location

# Optional cloud storage
ENABLE_S3_UPLOAD=false                    # Enable S3 uploads
S3_BUCKET=your-bucket                     # S3 bucket name
ENABLE_SPACES_UPLOAD=false                # Enable Spaces uploads
SPACES_BUCKET=your-spaces-bucket          # Spaces bucket name
SPACES_REGION=nyc3                        # Spaces region
```

### 2. Systemd Timer (`notification-backup.timer`)

**Location:** `/etc/systemd/system/notification-backup.timer`

**Schedule:** Daily at 2:00 AM with 15-minute randomization

**Commands:**
```bash
# Enable timer
sudo systemctl enable notification-backup.timer
sudo systemctl start notification-backup.timer

# Check status
sudo systemctl status notification-backup.timer

# View next scheduled run
sudo systemctl list-timers notification-backup.timer

# Manually trigger backup
sudo systemctl start notification-backup.service

# View logs
sudo journalctl -u notification-backup.service -f
```

### 3. Systemd Service (`notification-backup.service`)

**Location:** `/etc/systemd/system/notification-backup.service`

Defines how the backup script is executed by systemd.

### 4. Restore Script (`restore-db.sh`)

**Location:** `/opt/notification-service/scripts/restore-db.sh`

**Features:**
- Interactive restore with confirmation prompt
- Terminates existing database connections
- Drops and recreates database
- Restores from compressed backup
- Verifies restore success
- Shows database statistics

**Usage:**
```bash
# List available backups
ls -lh /opt/backups/notifications/

# Restore from specific backup
sudo -u postgres /opt/notification-service/scripts/restore-db.sh notifications_20250116_020000.sql.gz

# Or with full path
sudo -u postgres /opt/notification-service/scripts/restore-db.sh /opt/backups/notifications/notifications_20250116_020000.sql.gz
```

### 5. Setup Script (`setup-backup.sh`)

**Location:** `deployment/scripts/setup-backup.sh`

Automates the installation and configuration of the backup system.

**Usage:**
```bash
# Setup with systemd timer
sudo deployment/scripts/setup-backup.sh systemd

# Setup with cron
sudo deployment/scripts/setup-backup.sh cron
```

## Backup Procedures

### Daily Automated Backups

Backups run automatically at 2:00 AM daily. No manual intervention required.

**Monitor backup status:**
```bash
# Check last backup
ls -lt /opt/backups/notifications/ | head -n 2

# View backup log
sudo tail -f /var/log/notification-backup.log

# Check for errors
grep ERROR /var/log/notification-backup.log
```

### Manual On-Demand Backups

**Trigger immediate backup:**
```bash
# Using systemd
sudo systemctl start notification-backup.service

# Or run script directly
sudo -u postgres /opt/notification-service/scripts/backup-db.sh
```

**Custom backup location:**
```bash
sudo -u postgres BACKUP_DIR=/custom/path /opt/notification-service/scripts/backup-db.sh
```

### Backup Verification

**Check backup integrity:**
```bash
# Test gzip file
gunzip -t /opt/backups/notifications/notifications_20250116_020000.sql.gz

# View backup contents (first 20 lines)
gunzip -c /opt/backups/notifications/notifications_20250116_020000.sql.gz | head -n 20

# Check backup size
ls -lh /opt/backups/notifications/
```

## Restore Procedures

### Full Database Restore

**Step 1: Stop application services**
```bash
sudo systemctl stop notification-api notification-worker notification-beat
```

**Step 2: Run restore script**
```bash
sudo -u postgres /opt/notification-service/scripts/restore-db.sh /opt/backups/notifications/notifications_20250116_020000.sql.gz
```

The script will:
1. Prompt for confirmation
2. Terminate existing connections
3. Drop and recreate the database
4. Restore from backup
5. Verify restore success
6. Display database statistics

**Step 3: Start application services**
```bash
sudo systemctl start notification-api notification-worker notification-beat
```

**Step 4: Verify application**
```bash
curl http://localhost:8000/health
```

### Manual Restore (Alternative)

```bash
# Stop services
sudo systemctl stop notification-api notification-worker notification-beat

# Drop database
sudo -u postgres dropdb notifications

# Create database
sudo -u postgres createdb notifications

# Restore from backup
gunzip -c /opt/backups/notifications/notifications_20250116_020000.sql.gz | \
  sudo -u postgres psql notifications

# Start services
sudo systemctl start notification-api notification-worker notification-beat
```

### Point-in-Time Recovery

Since backups are taken daily at 2:00 AM, you can restore to any backup point:

```bash
# List available backups with dates
ls -lh /opt/backups/notifications/

# Restore to specific date
sudo -u postgres /opt/notification-service/scripts/restore-db.sh \
  /opt/backups/notifications/notifications_20250115_020000.sql.gz
```

## Cloud Storage Integration

### AWS S3 Setup

**1. Install AWS CLI:**
```bash
sudo apt-get update
sudo apt-get install awscli
```

**2. Configure AWS credentials:**
```bash
aws configure
# Enter:
# - AWS Access Key ID
# - AWS Secret Access Key
# - Default region (e.g., us-east-1)
# - Default output format (json)
```

**3. Create S3 bucket:**
```bash
aws s3 mb s3://your-notification-backups
```

**4. Enable S3 uploads:**

For systemd:
```bash
sudo nano /etc/systemd/system/notification-backup.service
```

Add these lines in the `[Service]` section:
```ini
Environment="ENABLE_S3_UPLOAD=true"
Environment="S3_BUCKET=your-notification-backups"
```

For cron, add to `/opt/notification-service/.env`:
```bash
ENABLE_S3_UPLOAD=true
S3_BUCKET=your-notification-backups
```

**5. Reload and test:**
```bash
sudo systemctl daemon-reload
sudo systemctl start notification-backup.service
```

### DigitalOcean Spaces Setup

**1. Install AWS CLI:**
```bash
sudo apt-get update
sudo apt-get install awscli
```

**2. Configure Spaces credentials:**
```bash
aws configure
# Enter your Spaces:
# - Access Key
# - Secret Key
# - Region: leave blank
# - Output: json
```

**3. Create Spaces bucket:**
```bash
# Via DigitalOcean control panel or API
```

**4. Enable Spaces uploads:**

For systemd:
```bash
sudo nano /etc/systemd/system/notification-backup.service
```

Add these lines in the `[Service]` section:
```ini
Environment="ENABLE_SPACES_UPLOAD=true"
Environment="SPACES_BUCKET=your-spaces-bucket"
Environment="SPACES_REGION=nyc3"
```

**5. Reload and test:**
```bash
sudo systemctl daemon-reload
sudo systemctl start notification-backup.service
```

### Download from Cloud Storage

**From S3:**
```bash
aws s3 ls s3://your-notification-backups/notifications/
aws s3 cp s3://your-notification-backups/notifications/notifications_20250116_020000.sql.gz /tmp/
```

**From Spaces:**
```bash
aws s3 ls s3://your-spaces-bucket/notifications/ --endpoint-url https://nyc3.digitaloceanspaces.com
aws s3 cp s3://your-spaces-bucket/notifications/notifications_20250116_020000.sql.gz /tmp/ \
  --endpoint-url https://nyc3.digitaloceanspaces.com
```

## Monitoring and Alerts

### Check Backup Health

**Last backup time:**
```bash
ls -lt /opt/backups/notifications/ | head -n 2
```

**Backup sizes:**
```bash
du -sh /opt/backups/notifications/*
```

**Total backup directory size:**
```bash
du -sh /opt/backups/notifications/
```

**Backup count:**
```bash
ls -1 /opt/backups/notifications/notifications_*.sql.gz | wc -l
```

### Log Monitoring

**View recent logs:**
```bash
sudo tail -n 50 /var/log/notification-backup.log
```

**Follow logs in real-time:**
```bash
sudo tail -f /var/log/notification-backup.log
```

**Check for errors:**
```bash
grep ERROR /var/log/notification-backup.log
```

**Check for warnings:**
```bash
grep WARNING /var/log/notification-backup.log
```

### Systemd Journal

**View backup service logs:**
```bash
sudo journalctl -u notification-backup.service
```

**Follow logs:**
```bash
sudo journalctl -u notification-backup.service -f
```

**View logs from last 24 hours:**
```bash
sudo journalctl -u notification-backup.service --since "24 hours ago"
```

### Alerting

Set up monitoring alerts for:
- Backup failures (check exit code or log errors)
- Missing backups (no new backup in 25 hours)
- Backup size anomalies (too small or too large)
- Disk space issues in backup directory

**Example monitoring script:**
```bash
#!/bin/bash
# Check if backup ran in last 25 hours
LAST_BACKUP=$(find /opt/backups/notifications/ -name "notifications_*.sql.gz" -mtime -1 | wc -l)
if [ $LAST_BACKUP -eq 0 ]; then
    echo "ALERT: No backup found in last 24 hours"
    # Send alert (email, Slack, PagerDuty, etc.)
fi
```

## Troubleshooting

### Backup Fails with "Cannot connect to database"

**Check database connectivity:**
```bash
sudo -u postgres psql -h localhost -d notifications -c "SELECT 1"
```

**Verify credentials in `.env` file:**
```bash
sudo cat /opt/notification-service/.env | grep DB_
```

### Backup File is Empty

**Check disk space:**
```bash
df -h /opt/backups/notifications/
```

**Check permissions:**
```bash
ls -ld /opt/backups/notifications/
```

**Run backup manually with verbose output:**
```bash
sudo -u postgres bash -x /opt/notification-service/scripts/backup-db.sh
```

### Restore Fails

**Check backup file integrity:**
```bash
gunzip -t /opt/backups/notifications/notifications_20250116_020000.sql.gz
```

**Verify database exists:**
```bash
sudo -u postgres psql -l | grep notifications
```

**Check PostgreSQL logs:**
```bash
sudo tail -f /var/log/postgresql/postgresql-15-main.log
```

### Cloud Upload Fails

**Test AWS CLI:**
```bash
aws s3 ls
```

**Check credentials:**
```bash
aws configure list
```

**Test upload manually:**
```bash
aws s3 cp /tmp/test.txt s3://your-bucket/test.txt
```

### Timer Not Running

**Check timer status:**
```bash
sudo systemctl status notification-backup.timer
```

**Enable timer:**
```bash
sudo systemctl enable notification-backup.timer
sudo systemctl start notification-backup.timer
```

**View timer schedule:**
```bash
sudo systemctl list-timers notification-backup.timer
```

## Best Practices

1. **Test restores regularly** - Verify backups can be restored successfully
2. **Monitor backup sizes** - Sudden changes may indicate issues
3. **Use cloud storage** - Protect against local disk failures
4. **Document procedures** - Keep this guide updated
5. **Automate monitoring** - Set up alerts for backup failures
6. **Secure backups** - Restrict access to backup files (chmod 600)
7. **Encrypt sensitive data** - Consider encrypting backups at rest
8. **Test disaster recovery** - Practice full restore procedures
9. **Keep multiple copies** - Local + cloud storage
10. **Review retention policy** - Adjust based on compliance requirements

## Retention Policy

**Default:** 7 days

**Customize retention:**
```bash
# For systemd
sudo nano /etc/systemd/system/notification-backup.service
# Change: Environment="RETENTION_DAYS=14"

# For cron
sudo nano /opt/notification-service/.env
# Add: RETENTION_DAYS=14
```

**Compliance considerations:**
- Adjust retention based on regulatory requirements
- Consider longer retention for production environments
- Archive important backups before major changes

## Security Considerations

1. **Backup file permissions:**
```bash
sudo chmod 600 /opt/backups/notifications/*.sql.gz
sudo chown postgres:postgres /opt/backups/notifications/*.sql.gz
```

2. **Encrypt backups:**
```bash
# Encrypt backup
gpg --symmetric --cipher-algo AES256 backup.sql.gz

# Decrypt backup
gpg --decrypt backup.sql.gz.gpg > backup.sql.gz
```

3. **Secure cloud storage:**
- Enable bucket encryption
- Use IAM roles with minimal permissions
- Enable versioning for backup files
- Set up bucket lifecycle policies

4. **Audit access:**
```bash
# Check who accessed backups
sudo ausearch -f /opt/backups/notifications/
```

## Additional Resources

- [PostgreSQL Backup Documentation](https://www.postgresql.org/docs/current/backup.html)
- [AWS S3 CLI Reference](https://docs.aws.amazon.com/cli/latest/reference/s3/)
- [DigitalOcean Spaces Documentation](https://docs.digitalocean.com/products/spaces/)
- [Systemd Timer Documentation](https://www.freedesktop.org/software/systemd/man/systemd.timer.html)
