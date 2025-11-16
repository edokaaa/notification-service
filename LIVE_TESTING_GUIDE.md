# Live Testing Guide with Supabase

This guide walks you through setting up and running live tests with your Supabase database.

## ✅ What's Already Done

1. **Supabase Project**: "rmc" project is active and healthy
2. **Database Schema**: All tables created (templates, delivery_logs, user_preferences)
3. **Sample Data**: 6 templates inserted (3 email, 3 push)
4. **Test Scripts**: Helper scripts created for testing

## 🚀 Quick Start (5 Steps)

### Step 1: Get Your Database Password

1. Go to Supabase Dashboard: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy
2. Click **Settings** (left sidebar) → **Database**
3. Scroll to **Connection String** section
4. Copy the password (it's in the connection string after `postgres:` and before `@`)

### Step 2: Update .env File

Open `.env` file and replace the DATABASE_URL line:

```bash
# Replace this line:
DATABASE_URL=postgresql+asyncpg://postgres:password@localhost:5432/notifications

# With this (replace [YOUR-PASSWORD] with your actual password):
DATABASE_URL=postgresql+asyncpg://postgres:[YOUR-PASSWORD]@db.hmjllsiiqvsibsluvtgy.supabase.co:5432/postgres
```

**Important:** Keep the `postgresql+asyncpg://` prefix for async support!

### Step 3: Test Database Connection

```bash
# Activate virtual environment
source venv/bin/activate  # Windows: venv\Scripts\activate

# Run connection test
python test_supabase_connection.py
```

Expected output:
```
✅ Database connection: HEALTHY
✅ Found 3 tables
✅ Found 6 templates
✅ ALL TESTS PASSED
```

### Step 4: Start the API Server

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Wait for:
```
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
INFO:     Started reloader process
INFO:     Started server process
INFO:     Waiting for application startup.
INFO:     Application startup complete.
```

### Step 5: Generate Test JWT Token

Open a new terminal:

```bash
python generate_test_jwt.py
```

Copy the JWT token from the output.

## 🧪 Testing Methods

### Method 1: Swagger UI (Easiest)

1. **Open Swagger UI**: http://localhost:8000/docs

2. **Authorize**:
   - Click the **Authorize** button (🔒 icon, top right)
   - Enter: `Bearer YOUR_JWT_TOKEN` (paste the token from Step 5)
   - Click **Authorize** → **Close**

3. **Test Health Endpoint**:
   - Expand `GET /health`
   - Click **Try it out**
   - Click **Execute**
   - Should see: `"status": "healthy"`

4. **Send Test Notification**:
   - Expand `POST /notify`
   - Click **Try it out**
   - Modify the request body:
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
   - Click **Execute**
   - Should see: `"status": "queued"` with a `notification_id`

5. **Query Delivery Logs**:
   - Expand `GET /delivery-logs/{user_id}`
   - Click **Try it out**
   - Enter user_id: `550e8400-e29b-41d4-a716-446655440000`
   - Click **Execute**
   - Should see the notification you just sent

### Method 2: Postman

1. **Import Collection**:
   - Open Postman
   - Click **Import**
   - Select `postman/Notification-Service.postman_collection.json`
   - Click **Import**

2. **Set Environment Variables**:
   - Click environment dropdown (top right)
   - Select **Notification Service**
   - Set variables:
     - `base_url`: `http://localhost:8000`
     - `jwt_token`: Your JWT token from Step 5
     - `user_id`: `550e8400-e29b-41d4-a716-446655440000`

3. **Run Requests**:
   - Select "Health Check" → Click **Send**
   - Select "Send Email Notification" → Click **Send**
   - Select "Get All Delivery Logs" → Click **Send**

### Method 3: cURL Commands

```bash
# Set your JWT token
export JWT_TOKEN="your-jwt-token-here"

# Test health
curl http://localhost:8000/health

# Send email notification
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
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

# Query delivery logs
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000" \
  -H "Authorization: Bearer $JWT_TOKEN"
```

### Method 4: Python Script

Create `test_api.py`:

```python
import requests
import json

# Configuration
BASE_URL = "http://localhost:8000"
JWT_TOKEN = "your-jwt-token-here"
USER_ID = "550e8400-e29b-41d4-a716-446655440000"

headers = {
    "Authorization": f"Bearer {JWT_TOKEN}",
    "Content-Type": "application/json"
}

# Test 1: Health Check
print("Test 1: Health Check")
response = requests.get(f"{BASE_URL}/health")
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")
print()

# Test 2: Send Notification
print("Test 2: Send Notification")
payload = {
    "user_id": USER_ID,
    "template_id": "welcome_email",
    "channel": "email",
    "data": {
        "name": "John Doe",
        "email": "john@example.com"
    },
    "priority": "high"
}
response = requests.post(f"{BASE_URL}/notify", json=payload, headers=headers)
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")
notification_id = response.json().get("notification_id")
print()

# Test 3: Query Logs
print("Test 3: Query Delivery Logs")
response = requests.get(f"{BASE_URL}/delivery-logs/{USER_ID}", headers=headers)
print(f"Status: {response.status_code}")
print(f"Response: {json.dumps(response.json(), indent=2)}")
```

Run it:
```bash
python test_api.py
```

## 📊 Verify in Supabase Dashboard

1. **Go to Table Editor**: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy/editor

2. **View Templates**:
   - Click **templates** table
   - See all 6 templates

3. **View Delivery Logs**:
   - Click **delivery_logs** table
   - See notifications you've sent
   - Check status, timestamps, etc.

4. **Run SQL Queries**:
   - Click **SQL Editor** (left sidebar)
   - Run custom queries:

```sql
-- View recent notifications
SELECT 
    id,
    user_id,
    template_id,
    channel,
    status,
    created_at
FROM delivery_logs
ORDER BY created_at DESC
LIMIT 10;

-- Count notifications by status
SELECT 
    status,
    COUNT(*) as count
FROM delivery_logs
GROUP BY status;

-- View active templates
SELECT 
    template_id,
    channel,
    version
FROM templates
WHERE is_active = true;
```

## 🧪 Test Scenarios

### Scenario 1: Send Multiple Notifications

```bash
# Send welcome email
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {"name": "Alice", "email": "alice@example.com"}
  }'

# Send OTP email
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "otp_email",
    "channel": "email",
    "data": {"code": "123456", "expires_in_minutes": 10},
    "priority": "high"
  }'

# Send push notification
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "trip_update",
    "channel": "push",
    "data": {"driver_name": "Bob", "eta_minutes": 5}
  }'
```

### Scenario 2: Test Error Handling

```bash
# Invalid template
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "invalid_template",
    "channel": "email"
  }'
# Expected: 400 Bad Request - TEMPLATE_NOT_FOUND

# Invalid channel
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer $JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "invalid"
  }'
# Expected: 400 Bad Request - Validation error

# Missing authentication
curl -X POST http://localhost:8000/notify \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email"
  }'
# Expected: 401 Unauthorized
```

### Scenario 3: Query with Filters

```bash
# Get only email notifications
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?channel=email" \
  -H "Authorization: Bearer $JWT_TOKEN"

# Get only sent notifications
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?status=sent" \
  -H "Authorization: Bearer $JWT_TOKEN"

# Get with pagination
curl -X GET "http://localhost:8000/delivery-logs/550e8400-e29b-41d4-a716-446655440000?limit=5&offset=0" \
  -H "Authorization: Bearer $JWT_TOKEN"
```

## 🔍 Monitoring

### View Application Logs

```bash
# In the terminal where uvicorn is running, you'll see:
INFO:     127.0.0.1:xxxxx - "POST /notify HTTP/1.1" 200 OK
INFO:     127.0.0.1:xxxxx - "GET /delivery-logs/... HTTP/1.1" 200 OK
```

### Check Metrics

```bash
curl http://localhost:8000/metrics
```

View Prometheus metrics including:
- `notifications_sent_total`
- `notifications_delivery_duration_seconds`
- `provider_requests_total`

## 🐛 Troubleshooting

### Issue: "Database connection failed"

**Solution:**
1. Verify password in .env is correct
2. Check Supabase project is active
3. Test connection: `python test_supabase_connection.py`

### Issue: "401 Unauthorized"

**Solution:**
1. Generate new JWT: `python generate_test_jwt.py`
2. Verify JWT_SECRET in .env matches the script
3. Check Authorization header format: `Bearer <token>`

### Issue: "Template not found"

**Solution:**
1. Check templates exist: View in Supabase dashboard
2. Verify template_id spelling
3. Ensure template is active: `is_active = true`

### Issue: "Port 8000 already in use"

**Solution:**
```bash
# Find process using port 8000
# Windows:
netstat -ano | findstr :8000

# Kill the process or use different port:
uvicorn app.main:app --port 8001 --reload
```

## 📚 Additional Resources

- **Supabase Dashboard**: https://supabase.com/dashboard/project/hmjllsiiqvsibsluvtgy
- **API Documentation**: [API_DOCUMENTATION.md](API_DOCUMENTATION.md)
- **Postman Guide**: [POSTMAN_SWAGGER_GUIDE.md](POSTMAN_SWAGGER_GUIDE.md)
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## ✅ Success Checklist

- [ ] Database password updated in .env
- [ ] Connection test passed
- [ ] API server started successfully
- [ ] JWT token generated
- [ ] Health check returns "healthy"
- [ ] Notification sent successfully
- [ ] Delivery logs retrieved
- [ ] Data visible in Supabase dashboard

## 🎉 You're Ready!

Your notification service is now connected to Supabase and ready for live testing. Try sending notifications through Swagger UI, Postman, or cURL commands!
