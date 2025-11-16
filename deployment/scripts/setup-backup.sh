#!/bin/bash
# Setup script for database backup system
# This script configures either cron or systemd timer for automated backups

set -euo pipefail

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_DIR="/opt/notification-service"
BACKUP_DIR="/opt/backups/notifications"
BACKUP_METHOD="${1:-systemd}"  # systemd or cron

echo -e "${GREEN}=== Notification Service Backup Setup ===${NC}"
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo -e "${RED}ERROR: This script must be run as root${NC}"
    exit 1
fi

# Check if postgresql-client is installed
if ! command -v pg_dump &> /dev/null; then
    echo -e "${YELLOW}Installing postgresql-client...${NC}"
    apt-get update
    apt-get install -y postgresql-client
fi

# Create backup directory
echo "Creating backup directory: $BACKUP_DIR"
mkdir -p "$BACKUP_DIR"
chown postgres:postgres "$BACKUP_DIR"
chmod 750 "$BACKUP_DIR"

# Create log directory
echo "Creating log directory: /var/log"
touch /var/log/notification-backup.log
chown postgres:postgres /var/log/notification-backup.log
chmod 640 /var/log/notification-backup.log

# Copy backup script
echo "Installing backup script..."
mkdir -p "$INSTALL_DIR/scripts"
cp "$SCRIPT_DIR/backup-db.sh" "$INSTALL_DIR/scripts/"
chmod +x "$INSTALL_DIR/scripts/backup-db.sh"
chown postgres:postgres "$INSTALL_DIR/scripts/backup-db.sh"

# Setup based on method
if [ "$BACKUP_METHOD" = "systemd" ]; then
    echo -e "${GREEN}Setting up systemd timer...${NC}"
    
    # Copy systemd files
    cp "$SCRIPT_DIR/../systemd/notification-backup.service" /etc/systemd/system/
    cp "$SCRIPT_DIR/../systemd/notification-backup.timer" /etc/systemd/system/
    
    # Reload systemd
    systemctl daemon-reload
    
    # Enable and start timer
    systemctl enable notification-backup.timer
    systemctl start notification-backup.timer
    
    # Show status
    echo ""
    echo -e "${GREEN}Systemd timer installed successfully!${NC}"
    echo ""
    echo "Timer status:"
    systemctl status notification-backup.timer --no-pager
    echo ""
    echo "Next scheduled run:"
    systemctl list-timers notification-backup.timer --no-pager
    echo ""
    echo "To manually trigger a backup:"
    echo "  sudo systemctl start notification-backup.service"
    echo ""
    echo "To view backup logs:"
    echo "  sudo journalctl -u notification-backup.service"
    echo "  sudo tail -f /var/log/notification-backup.log"
    
elif [ "$BACKUP_METHOD" = "cron" ]; then
    echo -e "${GREEN}Setting up cron job...${NC}"
    
    # Create cron job for postgres user
    CRON_JOB="0 2 * * * $INSTALL_DIR/scripts/backup-db.sh"
    
    # Check if cron job already exists
    if crontab -u postgres -l 2>/dev/null | grep -q "backup-db.sh"; then
        echo -e "${YELLOW}Cron job already exists, skipping...${NC}"
    else
        # Add cron job
        (crontab -u postgres -l 2>/dev/null; echo "$CRON_JOB") | crontab -u postgres -
        echo -e "${GREEN}Cron job added successfully!${NC}"
    fi
    
    echo ""
    echo "Current cron jobs for postgres user:"
    crontab -u postgres -l
    echo ""
    echo "To manually trigger a backup:"
    echo "  sudo -u postgres $INSTALL_DIR/scripts/backup-db.sh"
    echo ""
    echo "To view backup logs:"
    echo "  sudo tail -f /var/log/notification-backup.log"
    
else
    echo -e "${RED}ERROR: Invalid backup method. Use 'systemd' or 'cron'${NC}"
    exit 1
fi

# Test backup script (dry run)
echo ""
echo -e "${YELLOW}Testing backup script...${NC}"
if sudo -u postgres bash -c "source $INSTALL_DIR/.env && $INSTALL_DIR/scripts/backup-db.sh"; then
    echo -e "${GREEN}Test backup completed successfully!${NC}"
    echo ""
    echo "Backup location: $BACKUP_DIR"
    ls -lh "$BACKUP_DIR"
else
    echo -e "${RED}Test backup failed. Please check the configuration.${NC}"
    exit 1
fi

echo ""
echo -e "${GREEN}=== Backup Setup Complete ===${NC}"
echo ""
echo "Configuration:"
echo "  - Backup directory: $BACKUP_DIR"
echo "  - Retention period: 7 days"
echo "  - Schedule: Daily at 2:00 AM"
echo "  - Log file: /var/log/notification-backup.log"
echo ""
echo "Optional: To enable cloud storage uploads, edit:"
if [ "$BACKUP_METHOD" = "systemd" ]; then
    echo "  /etc/systemd/system/notification-backup.service"
else
    echo "  $INSTALL_DIR/.env"
fi
echo ""
