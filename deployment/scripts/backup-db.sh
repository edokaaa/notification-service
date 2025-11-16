#!/bin/bash
# Database backup script for Notification Service
# Run daily via cron: 0 2 * * * /opt/notification-service/scripts/backup-db.sh
# Or via systemd timer: notification-backup.timer

set -euo pipefail

# Configuration - can be overridden by environment variables
BACKUP_DIR="${BACKUP_DIR:-/opt/backups/notifications}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/notifications_$TIMESTAMP.sql.gz"
DB_NAME="${DB_NAME:-notifications}"
DB_USER="${DB_USER:-postgres}"
DB_HOST="${DB_HOST:-localhost}"
DB_PORT="${DB_PORT:-5432}"
RETENTION_DAYS="${RETENTION_DAYS:-7}"
LOG_FILE="${LOG_FILE:-/var/log/notification-backup.log}"

# Cloud storage configuration (optional)
ENABLE_S3_UPLOAD="${ENABLE_S3_UPLOAD:-false}"
S3_BUCKET="${S3_BUCKET:-}"
ENABLE_SPACES_UPLOAD="${ENABLE_SPACES_UPLOAD:-false}"
SPACES_BUCKET="${SPACES_BUCKET:-}"
SPACES_REGION="${SPACES_REGION:-nyc3}"
SPACES_ENDPOINT="${SPACES_ENDPOINT:-https://${SPACES_REGION}.digitaloceanspaces.com}"

# Logging function
log() {
    local message="[$(date '+%Y-%m-%d %H:%M:%S')] $1"
    echo "$message"
    echo "$message" >> "$LOG_FILE"
}

# Error handler
error_exit() {
    log "ERROR: $1"
    exit 1
}

# Create backup directory if it doesn't exist
mkdir -p "$BACKUP_DIR" || error_exit "Failed to create backup directory"

# Create log directory if it doesn't exist
mkdir -p "$(dirname "$LOG_FILE")" || error_exit "Failed to create log directory"

log "Starting database backup for $DB_NAME..."

# Check if pg_dump is available
if ! command -v pg_dump &> /dev/null; then
    error_exit "pg_dump command not found. Please install postgresql-client."
fi

# Check database connectivity before backup
if ! PGPASSWORD="$PGPASSWORD" psql -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" -d "$DB_NAME" -c "SELECT 1" &> /dev/null; then
    error_exit "Cannot connect to database $DB_NAME at $DB_HOST:$DB_PORT"
fi

# Create backup with compression
log "Creating compressed backup..."
if PGPASSWORD="$PGPASSWORD" pg_dump -h "$DB_HOST" -p "$DB_PORT" -U "$DB_USER" "$DB_NAME" | gzip > "$BACKUP_FILE"; then
    log "Backup created successfully: $BACKUP_FILE"
    
    # Get backup size
    BACKUP_SIZE=$(du -h "$BACKUP_FILE" | cut -f1)
    log "Backup size: $BACKUP_SIZE"
    
    # Verify backup file is not empty
    if [ ! -s "$BACKUP_FILE" ]; then
        error_exit "Backup file is empty!"
    fi
else
    error_exit "pg_dump failed!"
fi

# Delete old backups (keep only last N days)
log "Cleaning up old backups (keeping last $RETENTION_DAYS days)..."
DELETED_COUNT=$(find "$BACKUP_DIR" -name "notifications_*.sql.gz" -mtime +$RETENTION_DAYS -type f -delete -print | wc -l)
log "Deleted $DELETED_COUNT old backup(s)"

# Count remaining backups
BACKUP_COUNT=$(find "$BACKUP_DIR" -name "notifications_*.sql.gz" -type f | wc -l)
log "Total backups retained: $BACKUP_COUNT"

# Calculate total backup size
TOTAL_SIZE=$(du -sh "$BACKUP_DIR" | cut -f1)
log "Total backup directory size: $TOTAL_SIZE"

# Upload to AWS S3 (optional)
if [ "$ENABLE_S3_UPLOAD" = "true" ] && [ -n "$S3_BUCKET" ]; then
    if command -v aws &> /dev/null; then
        log "Uploading backup to S3 bucket: $S3_BUCKET..."
        if aws s3 cp "$BACKUP_FILE" "s3://$S3_BUCKET/notifications/$(basename "$BACKUP_FILE")"; then
            log "Backup uploaded to S3 successfully"
        else
            log "WARNING: S3 upload failed (backup still available locally)"
        fi
    else
        log "WARNING: aws CLI not found, skipping S3 upload"
    fi
fi

# Upload to DigitalOcean Spaces (optional)
if [ "$ENABLE_SPACES_UPLOAD" = "true" ] && [ -n "$SPACES_BUCKET" ]; then
    if command -v aws &> /dev/null; then
        log "Uploading backup to DigitalOcean Spaces: $SPACES_BUCKET..."
        if aws s3 cp "$BACKUP_FILE" "s3://$SPACES_BUCKET/notifications/$(basename "$BACKUP_FILE")" \
            --endpoint-url "$SPACES_ENDPOINT"; then
            log "Backup uploaded to Spaces successfully"
        else
            log "WARNING: Spaces upload failed (backup still available locally)"
        fi
    else
        log "WARNING: aws CLI not found, skipping Spaces upload"
    fi
fi

log "Backup process completed successfully"
exit 0
