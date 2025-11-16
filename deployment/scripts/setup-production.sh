#!/bin/bash
# Production setup script for Notification Service
# Run this script on a fresh Ubuntu 22.04 droplet

set -e

echo "=== Notification Service Production Setup ==="
echo ""

# Check if running as root
if [ "$EUID" -ne 0 ]; then 
    echo "Please run as root (use sudo)"
    exit 1
fi

# Update system
echo "[1/10] Updating system packages..."
apt-get update
apt-get upgrade -y

# Install dependencies
echo "[2/10] Installing system dependencies..."
apt-get install -y \
    python3.11 \
    python3.11-venv \
    python3-pip \
    postgresql-client \
    nginx \
    certbot \
    python3-certbot-nginx \
    git \
    curl

# Create application user
echo "[3/10] Creating application user..."
if ! id -u appuser > /dev/null 2>&1; then
    useradd -m -s /bin/bash appuser
    echo "User 'appuser' created"
else
    echo "User 'appuser' already exists"
fi

# Create application directory
echo "[4/10] Setting up application directory..."
mkdir -p /opt/notification-service
chown -R appuser:appuser /opt/notification-service

# Create backup directory
echo "[5/10] Creating backup directory..."
mkdir -p /opt/backups/notifications
chown -R appuser:appuser /opt/backups

# Setup Python virtual environment
echo "[6/10] Setting up Python virtual environment..."
cd /opt/notification-service
sudo -u appuser python3.11 -m venv venv

# Install Python dependencies (if requirements.txt exists)
if [ -f "requirements.txt" ]; then
    echo "[7/10] Installing Python dependencies..."
    sudo -u appuser /opt/notification-service/venv/bin/pip install -r requirements.txt
else
    echo "[7/10] Skipping Python dependencies (requirements.txt not found)"
fi

# Setup environment file
echo "[8/10] Setting up environment file..."
if [ ! -f "/opt/notification-service/.env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example /opt/notification-service/.env
        chown appuser:appuser /opt/notification-service/.env
        chmod 600 /opt/notification-service/.env
        echo "Created .env file from .env.example"
        echo "WARNING: Please edit /opt/notification-service/.env with production values!"
    else
        echo "WARNING: .env.example not found. Please create .env manually."
    fi
else
    echo ".env file already exists"
fi

# Install systemd services
echo "[9/10] Installing systemd services..."
if [ -d "deployment/systemd" ]; then
    cp deployment/systemd/*.service /etc/systemd/system/
    systemctl daemon-reload
    echo "Systemd services installed"
    echo "Enable with: systemctl enable notification-api notification-worker notification-beat"
else
    echo "WARNING: deployment/systemd directory not found"
fi

# Setup Nginx
echo "[10/10] Setting up Nginx..."
if [ -f "deployment/nginx/notification-service.conf" ]; then
    cp deployment/nginx/notification-service.conf /etc/nginx/sites-available/
    
    # Update server_name placeholder
    read -p "Enter your domain name (e.g., notifications.example.com): " DOMAIN_NAME
    if [ ! -z "$DOMAIN_NAME" ]; then
        sed -i "s/notifications.example.com/$DOMAIN_NAME/g" /etc/nginx/sites-available/notification-service.conf
    fi
    
    # Create symlink if it doesn't exist
    if [ ! -L "/etc/nginx/sites-enabled/notification-service.conf" ]; then
        ln -s /etc/nginx/sites-available/notification-service.conf /etc/nginx/sites-enabled/
    fi
    
    # Test Nginx configuration
    nginx -t
    echo "Nginx configuration installed"
else
    echo "WARNING: Nginx configuration file not found"
fi

echo ""
echo "=== Setup Complete ==="
echo ""
echo "Next steps:"
echo "1. Edit /opt/notification-service/.env with production values"
echo "2. Run database migrations: cd /opt/notification-service && source venv/bin/activate && alembic upgrade head"
echo "3. Enable services: systemctl enable notification-api notification-worker notification-beat"
echo "4. Start services: systemctl start notification-api notification-worker notification-beat"
echo "5. Setup SSL: certbot --nginx -d $DOMAIN_NAME"
echo "6. Setup database backups: crontab -e (add: 0 2 * * * /opt/notification-service/scripts/backup-db.sh)"
echo "7. Configure firewall: ufw allow 80/tcp && ufw allow 443/tcp && ufw allow 22/tcp && ufw enable"
echo ""
