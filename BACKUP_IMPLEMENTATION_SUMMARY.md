# Database Backup System Implementation Summary

## Overview

A comprehensive database backup and recovery system has been implemented for the Notification Microservice, providing automated daily backups with optional cloud storage integration.

## What Was Implemented

### 1. Enhanced Backup Script (`deployment/scripts/backup-db.sh`)

**Features:**
- ✅ Compressed PostgreSQL backups using `pg_dump` and gzip
- ✅ 7-day retention policy (configurable)
- ✅ Database connectivity validation before backup
- ✅ Backup file integrity verification
- ✅ Comprehensive error handling and logging
- ✅ Optional AWS S3 upload support
- ✅ Optional DigitalOcean Spaces upload support
- ✅ Environment variable configuration
- ✅ Detailed logging to `/var/log/notification-backup.log`

**Configuration:**
All settings can be customized via environment variables:
- `BACKUP_DIR` - Backup directory location
- `RETENTION_DAYS` - Number of days to keep backups
- `DB_NAME`, `DB_HOST`, `DB_PORT`, `DB_USER` - Database connection
- `ENABLE_S3_UPLOAD`, `S3_BUCKET` - AWS S3 integration
- `ENABLE_SPACES_UPLOAD`, `SPACES_BUCKET`, `SPACES_REGION` - DigitalOcean Spaces integration

### 2. Systemd Timer (`deployment/systemd/notification-backup.timer`)

**Features:**
- ✅ Scheduled daily at 2:00 AM
- ✅ 15-minute randomization to avoid load spikes
- ✅ Persistent (runs on next boot if system was off)
- ✅ Modern alternative to cron

**Usage:**
```bash
sudo systemctl enable notification-backup.timer
sudo systemctl start notification-backup.timer
sudo systemctl status notification-backup.timer
```

### 3. Systemd Service (`deployment/systemd/notification-backup.service`)

**Features:**
- ✅ Runs as postgres user for security
- ✅ Automatic restart on failure
- ✅ Security hardening (NoNewPrivileges, PrivateTmp, ProtectSystem)
- ✅ Environment file support

### 4. Restore Script (`deployment/scripts/restore-db.sh`)

**Features:**
- ✅ Interactive restore with confirmation prompt
- ✅ Automatic connection termination
- ✅ Database drop and recreate
- ✅ Backup integrity verification
- ✅ Post-restore verification
- ✅ Database statistics display
- ✅ Comprehensive error handling

**Usage:**
```bash
sudo -u postgres /opt/notification-service/scripts/restore-db.sh <backup_file>
```

### 5. Automated Setup Script (`deployment/scripts/setup-backup.sh`)

**Features:**
- ✅ One-command installation
- ✅ Supports both systemd timer and cron
- ✅ Automatic dependency installation (postgresql-client)
- ✅ Directory and permission setup
- ✅ Test backup execution
- ✅ Status verification

**Usage:**
```bash
# Setup with systemd timer (recommended)
sudo deployment/scripts/setup-backup.sh systemd

# Setup with cron
sudo deployment/scripts/setup-backup.sh cron
```

### 6. Documentation

**Created:**
- ✅ `deployment/BACKUP_GUIDE.md` - Comprehensive backup and recovery guide
- ✅ Updated `deployment/README.md` - Integration with deployment documentation
- ✅ `BACKUP_IMPLEMENTATION_SUMMARY.md` - This file

## Quick Start

### Setup Automated Backups

```bash
# Clone repository and navigate to project
cd /opt/notification-service

# Run setup script (requires root)
sudo deployment/scripts/setup-backup.sh systemd
```

This will:
1. Install postgresql-client if needed
2. Create backup directories with proper permissions
3. Install backup and restore scripts
4. Configure systemd timer for daily backups at 2:00 AM
5. Run a test backup to verify configuration

### Manual Backup

```bash
sudo -u postgres /opt/notification-service/scripts/backup-db.sh
```

### Restore from Backup

```bash
# List available backups
ls -lh /opt/backups/notifications/

# Restore from specific backup
sudo -u postgres /opt/notification-service/scripts/restore-db.sh \
  /opt/backups/notifications/notifications_20250116_020000.sql.gz
```

## File Locations

```
deployment/
├── scripts/
│   ├── backup-db.sh          # Main backup script
│   ├── restore-db.sh         # Database restore script
│   └── setup-backup.sh       # Automated setup script
├── systemd/
│   ├── notification-backup.service  # Systemd service definition
│   └── notification-backup.timer    # Systemd timer definition
├── BACKUP_GUIDE.md           # Comprehensive documentation
└── README.md                 # Updated with backup instructions

Backup Storage:
├── /opt/backups/notifications/      # Local backup directory
└── /var/log/notification-backup.log # Backup log file
```

## Configuration Options

### Local Backups Only (Default)

No additional configuration needed. Backups are stored locally in `/opt/backups/notifications/`.

### AWS S3 Integration

Edit `/etc/systemd/system/notification-backup.service`:
```ini
Environment="ENABLE_S3_UPLOAD=true"
Environment="S3_BUCKET=your-bucket-name"
```

### DigitalOcean Spaces Integration

Edit `/etc/systemd/system/notification-backup.service`:
```ini
Environment="ENABLE_SPACES_UPLOAD=true"
Environment="SPACES_BUCKET=your-spaces-bucket"
Environment="SPACES_REGION=nyc3"
```

### Custom Retention Period

Edit `/etc/systemd/system/notification-backup.service`:
```ini
Environment="RETENTION_DAYS=14"
```

## Monitoring

### Check Backup Status

```bash
# View timer status
sudo systemctl status notification-backup.timer

# View next scheduled backup
sudo systemctl list-timers notification-backup.timer

# View backup logs
sudo journalctl -u notification-backup.service
sudo tail -f /var/log/notification-backup.log

# List backups
ls -lh /opt/backups/notifications/
```

### Verify Backup Health

```bash
# Check last backup time
ls -lt /opt/backups/notifications/ | head -n 2

# Verify backup integrity
gunzip -t /opt/backups/notifications/notifications_*.sql.gz

# Check for errors in logs
grep ERROR /var/log/notification-backup.log
```

## Testing

### Test Backup

```bash
# Manually trigger backup
sudo systemctl start notification-backup.service

# Or run script directly
sudo -u postgres /opt/notification-service/scripts/backup-db.sh

# Verify backup was created
ls -lh /opt/backups/notifications/
```

### Test Restore

```bash
# Create test database
sudo -u postgres createdb notifications_test

# Restore to test database
gunzip -c /opt/backups/notifications/notifications_*.sql.gz | \
  sudo -u postgres psql notifications_test

# Verify restore
sudo -u postgres psql notifications_test -c "\dt"

# Cleanup
sudo -u postgres dropdb notifications_test
```

## Troubleshooting

### Common Issues

**Backup fails with "Cannot connect to database":**
- Check database is running: `sudo systemctl status postgresql`
- Verify credentials in `/opt/notification-service/.env`
- Test connection: `sudo -u postgres psql -d notifications -c "SELECT 1"`

**Timer not running:**
- Enable timer: `sudo systemctl enable notification-backup.timer`
- Start timer: `sudo systemctl start notification-backup.timer`
- Check status: `sudo systemctl status notification-backup.timer`

**Backup file is empty:**
- Check disk space: `df -h /opt/backups/notifications/`
- Check permissions: `ls -ld /opt/backups/notifications/`
- Run manually with verbose: `sudo -u postgres bash -x /opt/notification-service/scripts/backup-db.sh`

**Cloud upload fails:**
- Verify AWS CLI installed: `aws --version`
- Check credentials: `aws configure list`
- Test upload: `aws s3 ls`

## Security Considerations

1. **Backup file permissions:** Files are created with restricted permissions (postgres user only)
2. **Systemd security:** Service runs with security hardening (NoNewPrivileges, PrivateTmp, ProtectSystem)
3. **Cloud storage:** Use IAM roles with minimal permissions for S3/Spaces access
4. **Encryption:** Consider encrypting backups at rest for sensitive data
5. **Access control:** Restrict access to backup directory and log files

## Next Steps

1. **Setup automated backups** using the setup script
2. **Configure cloud storage** if needed for off-site backups
3. **Test restore procedure** to ensure backups are valid
4. **Setup monitoring alerts** for backup failures
5. **Document recovery procedures** for your team
6. **Schedule regular restore tests** (monthly recommended)

## Additional Resources

- Full documentation: `deployment/BACKUP_GUIDE.md`
- Deployment guide: `deployment/README.md`
- PostgreSQL backup docs: https://www.postgresql.org/docs/current/backup.html

## Support

For issues or questions:
1. Check logs: `/var/log/notification-backup.log`
2. Review systemd journal: `sudo journalctl -u notification-backup.service`
3. Consult `deployment/BACKUP_GUIDE.md` for detailed troubleshooting
