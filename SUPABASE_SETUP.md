# Supabase Database Setup Complete ✅

## Database Information

**Project Name**: rmc  
**Project ID**: hmjllsiiqvsibsluvtgy  
**Region**: eu-north-1  
**Status**: ACTIVE_HEALTHY  
**PostgreSQL Version**: 17.6.1  
**API URL**: https://hmjllsiiqvsibsluvtgy.supabase.co

## Database Schema Created

The following tables have been created:

### 1. templates
- Stores notification templates with versioning
- Supports both email and push channels
- Includes Jinja2 template variables

**Columns:**
- id (UUID, Primary Key)
- template_id (VARCHAR)
- channel (ENUM: email, push)
- version (INTEGER)
- subject (TEXT, nullable)
- body (TEXT)
- is_active (BOOLEAN)
- created_at, updated_at (TIMESTAMP)

### 2. delivery_logs
- Tracks all notification deliveries
- Stores provider responses and errors
- Supports retry tracking

**Columns:**
- id (UUID, Primary Key)
- user_id (UUID)
- template_id (VARCHAR)
- channel (ENUM: email, push)
- status (ENUM: pending, sent, failed)
- provider (VARCHAR)
- provider_message_id (VARCHAR)
- provider_response (JSONB)
- error_message (TEXT)
- retry_count (INTEGER)
- sent_at (TIMESTAMP, nullable)
- created_at, updated_at (TIMESTAMP)

### 3. user_preferences
- Stores user notification preferences
- Controls which channels are enabled per user

**Columns:**
- id (UUID, Primary Key)
- user_id (UUID, UNIQUE)
- email_enabled (BOOLEAN)
- push_enabled (BOOLEAN)
- created_at, updated_at (TIMESTAMP)

## Sample Templates Inserted

### Email Templates (3)
1. **welcome_email** - Welcome message for new users
2. **otp_email** - OTP verification code
3. **trip_confirmation** - Trip booking confirmation

### Push Templates (3)
1. **trip_update** - Driver ETA update
2. **driver_arrived** - Driver arrival notification
3. **trip_completed** - Trip completion with fare

## Connection Configuration

### Get Your Database Password

1. Go to Supabase Dashboard: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy
2. Navigate to **Settings** → **Database**
3. Find the **Connection String** section
4. Copy the password from the connection string

### Update .env File

Replace the DATABASE_URL in your `.env` file with:

```bash
# Supabase PostgreSQL Connection (Direct Connection)
DATABASE_URL=postgresql+asyncpg://postgres:[YOUR-PASSWORD]@db.hmjllsiiqvsibsluvtgy.supabase.co:5432/postgres

# Alternative: Connection Pooler (Recommended for production)
DATABASE_URL=postgresql+asyncpg://postgres:[YOUR-PASSWORD]@db.hmjllsiiqvsibsluvtgy.supabase.co:6543/postgres?sslmode=require
```

**Note:** Replace `[YOUR-PASSWORD]` with your actual database password from Supabase dashboard.

### Connection Options

**Direct Connection (Port 5432):**
- Use for development and testing
- Lower latency
- Limited connections (max 60)

**Connection Pooler (Port 6543):**
- Recommended for production
- Handles connection pooling
- Supports more concurrent connections
- Add `?sslmode=require` for SSL

## Testing the Connection

### 1. Update .env file with your password

### 2. Test database connection

```bash
# Activate virtual environment
source venv/bin/activate  # Windows: venv\Scripts\activate

# Test connection
python -c "from app.database import check_db_health; import asyncio; print('DB Health:', asyncio.run(check_db_health()))"
```

### 3. Verify tables exist

```bash
python -c "
from app.database import engine
from sqlalchemy import text
import asyncio

async def check_tables():
    async with engine.begin() as conn:
        result = await conn.execute(text(\"SELECT tablename FROM pg_tables WHERE schemaname='public'\"))
        tables = [row[0] for row in result]
        print('Tables:', tables)
        return tables

asyncio.run(check_tables())
"
```

### 4. Query sample templates

```bash
python -c "
from app.database import engine
from sqlalchemy import text
import asyncio

async def get_templates():
    async with engine.begin() as conn:
        result = await conn.execute(text('SELECT template_id, channel FROM templates'))
        for row in result:
            print(f'Template: {row[0]} ({row[1]})')

asyncio.run(get_templates())
"
```

## Running the Application

### 1. Start the API server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. Access Swagger UI

Open your browser: http://localhost:8000/docs

### 3. Test the health endpoint

```bash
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
  },
  "timestamp": "2025-11-16T21:45:00.000000Z"
}
```

## Live Testing Workflow

### 1. Get a JWT Token

You'll need a JWT token for authentication. For testing, you can generate one:

```python
import jwt
from datetime import datetime, timedelta

# Generate test JWT
payload = {
    "sub": "550e8400-e29b-41d4-a716-446655440000",
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "exp": datetime.utcnow() + timedelta(hours=1),
    "iat": datetime.utcnow()
}

token = jwt.encode(payload, "test_jwt_secret_key_for_development_only_change_in_production", algorithm="HS256")
print(f"JWT Token: {token}")
```

### 2. Send a Test Notification

```bash
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {
      "name": "John Doe",
      "email": "john@example.com"
    },
    "priority": "high"
  }'
```

### 3. Query Delivery Logs

```bash
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

### 4. Check Database Directly

You can also query the database directly from Supabase dashboard:

1. Go to: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy/editor
2. Run SQL queries:

```sql
-- View all templates
SELECT * FROM templates;

-- View delivery logs
SELECT * FROM delivery_logs ORDER BY created_at DESC LIMIT 10;

-- View user preferences
SELECT * FROM user_preferences;
```

## Supabase Dashboard Features

### SQL Editor
- Run custom queries
- View table data
- Execute migrations

### Table Editor
- Visual table editing
- Add/edit/delete rows
- View relationships

### Database Settings
- Connection strings
- Connection pooling
- SSL configuration
- Backups

### API Documentation
- Auto-generated REST API
- PostgREST endpoints
- Real-time subscriptions

## Next Steps

1. ✅ Database schema created
2. ✅ Sample templates inserted
3. ⏳ Update .env with your database password
4. ⏳ Test database connection
5. ⏳ Start the API server
6. ⏳ Run live tests with Postman or Swagger UI

## Troubleshooting

### Connection Issues

**Error: "password authentication failed"**
- Verify password is correct from Supabase dashboard
- Check connection string format

**Error: "SSL connection required"**
- Add `?sslmode=require` to connection string
- Use port 6543 (connection pooler)

**Error: "too many connections"**
- Use connection pooler (port 6543)
- Reduce DB_POOL_SIZE in .env

### Query Issues

**Error: "relation does not exist"**
- Verify tables were created
- Check schema name (should be 'public')
- Run migrations again if needed

## Support

For Supabase-specific issues:
- Dashboard: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy
- Documentation: https://supabase.com/docs
- Support: https://supabase.com/support

For application issues:
- Check logs: `docker-compose logs -f api`
- Review: [TROUBLESHOOTING.md](DEPLOYMENT_GUIDE.md#troubleshooting)
- Test health: `curl http://localhost:8000/health`
