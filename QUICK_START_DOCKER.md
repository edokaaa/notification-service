# Quick Start with Docker & Supabase

## Prerequisites

1. **Start Docker Desktop**
   - Open Docker Desktop application
   - Wait for it to fully start (whale icon in system tray should be steady)
   - You should see "Docker Desktop is running" in the app

## Start the Application

```cmd
# Build and start services with Supabase
docker-compose -f docker-compose.yml -f docker-compose.supabase.yml up -d --build
```

This will:
- Build the Docker image (first time takes 2-3 minutes)
- Start API server on port 8000
- Start Celery worker for background tasks
- Start Celery beat for scheduled tasks
- Start Redis for caching and message broker
- Connect to your Supabase database

## Check if Services are Running

```cmd
docker-compose ps
```

You should see:
- `rmc-notifications-api-1` - Running
- `rmc-notifications-worker-1` - Running
- `rmc-notifications-beat-1` - Running
- `rmc-notifications-redis-1` - Running

## View Logs

```cmd
# View all logs
docker-compose logs -f

# View API logs only
docker-compose logs -f api

# View worker logs only
docker-compose logs -f worker
```

## Test the API

### 1. Check Health

```cmd
curl http://localhost:8000/health
```

Expected response:
```json
{
  "status": "healthy",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "celery": "ok"
  }
}
```

### 2. Open Swagger UI

Open in your browser:
```
http://localhost:8000/docs
```

### 3. Generate JWT Token

```cmd
docker-compose exec api python generate_test_jwt.py
```

Copy the JWT token from the output.

### 4. Test in Swagger UI

1. Go to http://localhost:8000/docs
2. Click the **Authorize** button (🔒 icon)
3. Enter: `Bearer YOUR_JWT_TOKEN`
4. Click **Authorize** → **Close**
5. Try the `/health` endpoint
6. Try the `POST /notify` endpoint with:
   ```json
   {
     "user_id": "550e8400-e29b-41d4-a716-446655440000",
     "template_id": "welcome_email",
     "channel": "email",
     "data": {
       "name": "John Doe",
       "email": "john@example.com"
     },
     "priority": "high"
   }
   ```

## Run Commands Inside Container

```cmd
# Test database connection
docker-compose exec api python test_supabase_connection.py

# Generate JWT token
docker-compose exec api python generate_test_jwt.py

# Run Python shell
docker-compose exec api python

# Access container shell
docker-compose exec api bash
```

## Stop Services

```cmd
# Stop all services
docker-compose down

# Stop and remove volumes
docker-compose down -v
```

## Rebuild After Code Changes

```cmd
# Rebuild and restart
docker-compose -f docker-compose.yml -f docker-compose.supabase.yml up -d --build

# Or just restart without rebuild (faster)
docker-compose restart api
```

## Troubleshooting

### "Docker Desktop is not running"

1. Open Docker Desktop application
2. Wait for it to fully start
3. Try the command again

### "Port 8000 already in use"

```cmd
# Find what's using port 8000
netstat -ano | findstr :8000

# Stop the conflicting service or use different port
docker-compose -f docker-compose.yml -f docker-compose.supabase.yml down
```

### "Database connection failed"

1. Check Supabase project is active: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy
2. Verify password in `docker-compose.supabase.yml` is correct
3. Check logs: `docker-compose logs api`

### "Build failed"

```cmd
# Clean build
docker-compose down
docker system prune -f
docker-compose -f docker-compose.yml -f docker-compose.supabase.yml up -d --build
```

## Quick Reference

| Command | Description |
|---------|-------------|
| `docker-compose up -d` | Start services in background |
| `docker-compose down` | Stop all services |
| `docker-compose ps` | List running services |
| `docker-compose logs -f api` | View API logs |
| `docker-compose exec api bash` | Access API container shell |
| `docker-compose restart api` | Restart API service |
| `docker-compose build` | Rebuild images |

## Next Steps

1. ✅ Start Docker Desktop
2. ✅ Run: `docker-compose -f docker-compose.yml -f docker-compose.supabase.yml up -d --build`
3. ✅ Wait 2-3 minutes for build
4. ✅ Check: `docker-compose ps`
5. ✅ Test: `curl http://localhost:8000/health`
6. ✅ Open: http://localhost:8000/docs
7. ✅ Generate JWT: `docker-compose exec api python generate_test_jwt.py`
8. ✅ Test API in Swagger UI

## Success!

Once you see "healthy" from the health check, your notification service is running and connected to Supabase! 🎉

You can now:
- Send notifications via the API
- View delivery logs
- Monitor with Prometheus metrics
- Check data in Supabase dashboard
