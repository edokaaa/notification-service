#!/bin/bash
# Deployment script for updating Notification Service
# Run this script to deploy updates to production

set -e

APP_DIR="/opt/notification-service"
BACKUP_DIR="/opt/backups/notifications"

echo "=== Notification Service Deployment ==="
echo ""

# Check if running as appuser
if [ "$USER" != "appuser" ]; then
    echo "Please run as appuser"
    exit 1
fi

# Navigate to app directory
cd "$APP_DIR"

# Backup current version
echo "[1/8] Creating backup of current version..."
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="$BACKUP_DIR/pre-deploy-$TIMESTAMP.tar.gz"
tar -czf "$BACKUP_FILE" --exclude='venv' --exclude='.git' --exclude='__pycache__' .
echo "Backup created: $BACKUP_FILE"

# Pull latest code
echo "[2/8] Pulling latest code from repository..."
git fetch origin
CURRENT_BRANCH=$(git rev-parse --abbrev-ref HEAD)
echo "Current branch: $CURRENT_BRANCH"
git pull origin "$CURRENT_BRANCH"

# Activate virtual environment
echo "[3/8] Activating virtual environment..."
source venv/bin/activate

# Update dependencies
echo "[4/8] Updating Python dependencies..."
pip install -r requirements.txt

# Run database migrations
echo "[5/8] Running database migrations..."
alembic upgrade head

# Stop services
echo "[6/8] Stopping services..."
sudo systemctl stop notification-api notification-worker notification-beat

# Wait for services to stop
sleep 5

# Start services
echo "[7/8] Starting services..."
sudo systemctl start notification-api notification-worker notification-beat

# Wait for services to start
sleep 10

# Check service status
echo "[8/8] Checking service status..."
echo ""
echo "API Service:"
sudo systemctl status notification-api --no-pager | head -n 10
echo ""
echo "Worker Service:"
sudo systemctl status notification-worker --no-pager | head -n 10
echo ""
echo "Beat Service:"
sudo systemctl status notification-beat --no-pager | head -n 10
echo ""

# Health check
echo "Running health check..."
HEALTH_RESPONSE=$(curl -s http://localhost:8000/health || echo "FAILED")
if echo "$HEALTH_RESPONSE" | grep -q "healthy"; then
    echo "✓ Health check passed"
else
    echo "✗ Health check failed!"
    echo "Response: $HEALTH_RESPONSE"
    echo ""
    echo "WARNING: Deployment may have issues. Check logs:"
    echo "  sudo journalctl -u notification-api -n 50"
    exit 1
fi

echo ""
echo "=== Deployment Complete ==="
echo ""
echo "Monitor logs with:"
echo "  sudo journalctl -u notification-api -f"
echo "  sudo journalctl -u notification-worker -f"
echo "  sudo journalctl -u notification-beat -f"
echo ""
