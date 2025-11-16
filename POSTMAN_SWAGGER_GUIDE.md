# Postman & Swagger Documentation Guide

This guide explains how to use the Postman collection and Swagger/OpenAPI documentation for the Notification Microservice API.

## Table of Contents

1. [Postman Setup](#postman-setup)
2. [Using the Postman Collection](#using-the-postman-collection)
3. [Swagger/OpenAPI Documentation](#swaggeropenapi-documentation)
4. [Testing Workflows](#testing-workflows)
5. [Troubleshooting](#troubleshooting)

---

## Postman Setup

### Prerequisites

- [Postman Desktop App](https://www.postman.com/downloads/) or Postman Web
- Running instance of the Notification Microservice
- Valid JWT token for authentication

### Import Postman Collection

#### Method 1: Import from File

1. Open Postman
2. Click **Import** button (top left)
3. Select **File** tab
4. Choose `postman/Notification-Service.postman_collection.json`
5. Click **Import**

#### Method 2: Import from URL (if hosted)

1. Open Postman
2. Click **Import** button
3. Select **Link** tab
4. Paste the URL to the collection JSON
5. Click **Continue** → **Import**

### Import Environment

1. Click **Import** button
2. Select `postman/Notification-Service.postman_environment.json`
3. Click **Import**
4. Select the imported environment from the dropdown (top right)

### Configure Environment Variables

After importing, update the environment variables:

1. Click the **eye icon** (top right) to view environments
2. Click **Edit** on the Notification Service environment
3. Update the following variables:

| Variable | Description | Example Value |
|----------|-------------|---------------|
| `base_url` | API base URL | `http://localhost:8000` |
| `jwt_token` | Your JWT authentication token | `eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...` |
| `user_id` | Test user ID | `550e8400-e29b-41d4-a716-446655440000` |

4. Click **Save**

---

## Using the Postman Collection

The collection includes all API endpoints organized by functionality.

### Collection Structure

```
Notification Service
├── Notifications
│   ├── Send Email Notification (High Priority)
│   ├── Send Push Notification
│   └── Send OTP Email
├── Delivery Logs
│   ├── Get All Delivery Logs
│   ├── Get Email Logs Only
│   ├── Get Failed Logs
│   └── Get Logs with Date Range
└── Health & Monitoring
    ├── Health Check
    └── Prometheus Metrics
```

### Running Requests

#### 1. Send Email Notification

**Request:** `POST /notify`

**Pre-configured examples:**
- High priority email
- Standard email
- OTP email

**Steps:**
1. Select "Send Email Notification (High Priority)"
2. Ensure environment is selected
3. Click **Send**
4. View response with `notification_id`

**Expected Response:**
```json
{
  "notification_id": "660e8400-e29b-41d4-a716-446655440001",
  "status": "queued",
  "channel": "email",
  "queued_at": "2025-11-16T10:30:00.123456Z"
}
```

#### 2. Send Push Notification

**Request:** `POST /notify`

**Steps:**
1. Select "Send Push Notification"
2. Modify the request body if needed:
   ```json
   {
     "user_id": "{{user_id}}",
     "template_id": "trip_update",
     "channel": "push",
     "data": {
       "driver_name": "Jane Smith",
       "eta_minutes": 5
     },
     "priority": "default"
   }
   ```
3. Click **Send**

#### 3. Query Delivery Logs

**Request:** `GET /delivery-logs/{user_id}`

**Available filters:**
- Channel (email/push)
- Status (sent/failed/pending)
- Date range (from_date, to_date)
- Pagination (limit, offset)

**Steps:**
1. Select "Get All Delivery Logs"
2. The `user_id` is automatically populated from environment
3. Add query parameters as needed
4. Click **Send**

**Example with filters:**
```
GET /delivery-logs/{{user_id}}?channel=email&status=sent&limit=10
```

#### 4. Health Check

**Request:** `GET /health`

**No authentication required**

**Steps:**
1. Select "Health Check"
2. Click **Send**
3. Verify all checks return "ok"

**Expected Response:**
```json
{
  "status": "healthy",
  "checks": {
    "database": "ok",
    "redis": "ok",
    "celery": "ok"
  },
  "timestamp": "2025-11-16T10:30:00.123456Z"
}
```

### Using Variables

The collection uses Postman variables for flexibility:

**Collection Variables:**
- `{{base_url}}` - API base URL
- `{{user_id}}` - Test user ID
- `{{jwt_token}}` - Authentication token

**To use in requests:**
```json
{
  "user_id": "{{user_id}}",
  "template_id": "welcome_email"
}
```

### Authentication

All requests (except `/health`) automatically include the JWT token from the environment:

```
Authorization: Bearer {{jwt_token}}
```

**To update the token:**
1. Get a new JWT from your auth service
2. Update the `jwt_token` environment variable
3. All requests will use the new token

---

## Swagger/OpenAPI Documentation

The API is fully documented using OpenAPI 3.0 specification.

### OpenAPI Specification File

**File:** `openapi.yaml`

This file contains:
- Complete API endpoint definitions
- Request/response schemas with examples
- Authentication requirements
- Error response formats
- Rate limiting documentation
- All query parameters and path parameters

### Accessing Swagger UI

Interactive API documentation with testing capabilities:

**Local Development:**
```
http://localhost:8000/docs
```

**Production:**
```
https://notifications.example.com/docs
```

**Features:**
- Interactive API testing
- Try out endpoints directly from the browser
- View request/response examples
- See all available parameters and schemas
- Test authentication with JWT tokens

**Using Swagger UI:**

1. **Navigate to the docs URL**
2. **Authorize with JWT:**
   - Click the **Authorize** button (top right)
   - Enter your JWT token: `Bearer <your-token>`
   - Click **Authorize**
   - Click **Close**

3. **Test an endpoint:**
   - Expand an endpoint (e.g., `POST /notify`)
   - Click **Try it out**
   - Modify the request body
   - Click **Execute**
   - View the response

### Alternative Documentation (ReDoc)

A cleaner, more readable documentation interface:

**Local Development:**
```
http://localhost:8000/redoc
```

**Production:**
```
https://notifications.example.com/redoc
```

**Features:**
- Clean, readable layout
- Better for documentation reading
- Printable format
- Searchable content
- Code samples in multiple languages

### Using the OpenAPI Specification

#### 1. Generate Client SDKs

Use OpenAPI Generator to create client libraries:

```bash
# Install OpenAPI Generator
npm install -g @openapitools/openapi-generator-cli

# Generate Python client
openapi-generator-cli generate \
  -i openapi.yaml \
  -g python \
  -o ./client-python

# Generate TypeScript client
openapi-generator-cli generate \
  -i openapi.yaml \
  -g typescript-axios \
  -o ./client-typescript

# Generate Java client
openapi-generator-cli generate \
  -i openapi.yaml \
  -g java \
  -o ./client-java
```

#### 2. Import into API Testing Tools

**Postman:**
1. Click **Import**
2. Select **File** tab
3. Choose `openapi.yaml`
4. Postman will generate a collection automatically

**Insomnia:**
1. Click **Create** → **Import**
2. Select `openapi.yaml`
3. Choose import options
4. Click **Import**

#### 3. Validate API Responses

Use the spec to validate your API implementation:

```bash
# Install Spectral (OpenAPI linter)
npm install -g @stoplight/spectral-cli

# Validate the spec
spectral lint openapi.yaml

# Validate API responses against spec
# (requires additional tooling like Prism)
```

#### 4. Generate Documentation

Create custom documentation using Redocly:

```bash
# Install Redocly CLI
npm install -g @redocly/cli

# Generate static HTML documentation
redocly build-docs openapi.yaml -o docs/index.html

# Preview documentation
redocly preview-docs openapi.yaml
```

---

## Testing Workflows

### Workflow 1: Send and Verify Email Notification

1. **Send notification:**
   ```
   POST /notify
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

2. **Save the `notification_id` from response**

3. **Wait a few seconds for processing**

4. **Query delivery logs:**
   ```
   GET /delivery-logs/550e8400-e29b-41d4-a716-446655440000?channel=email&limit=1
   ```

5. **Verify the notification appears with status "sent"**

### Workflow 2: Test Rate Limiting

1. **Send 3 OTP notifications rapidly:**
   ```
   POST /notify (repeat 3 times)
   {
     "user_id": "550e8400-e29b-41d4-a716-446655440000",
     "template_id": "otp_email",
     "channel": "email",
     "data": {
       "code": "123456"
     },
     "priority": "high"
   }
   ```

2. **Send 4th OTP notification:**
   - Should receive `429 Too Many Requests`
   - Response includes `retry_after` seconds

3. **Wait for the retry period**

4. **Retry the request** - should succeed

### Workflow 3: Test Error Handling

1. **Invalid template:**
   ```
   POST /notify
   {
     "user_id": "550e8400-e29b-41d4-a716-446655440000",
     "template_id": "invalid_template",
     "channel": "email"
   }
   ```
   - Expected: `400 Bad Request` with `TEMPLATE_NOT_FOUND`

2. **Invalid channel:**
   ```
   POST /notify
   {
     "user_id": "550e8400-e29b-41d4-a716-446655440000",
     "template_id": "welcome_email",
     "channel": "invalid"
   }
   ```
   - Expected: `400 Bad Request` with validation error

3. **Missing authentication:**
   - Remove the `Authorization` header
   - Send any request
   - Expected: `401 Unauthorized`

### Workflow 4: Monitor Service Health

1. **Check health:**
   ```
   GET /health
   ```
   - Verify all checks return "ok"

2. **View metrics:**
   ```
   GET /metrics
   ```
   - Review notification counts
   - Check queue lengths
   - Monitor delivery durations

3. **Query recent logs:**
   ```
   GET /delivery-logs/{user_id}?limit=10
   ```
   - Review recent delivery status
   - Check for failures

---

## Troubleshooting

### Common Issues

#### 1. 401 Unauthorized Error

**Problem:** All requests return 401

**Solutions:**
- Verify JWT token is valid and not expired
- Check token is properly set in environment variable
- Ensure token includes required claims (`sub` or `user_id`)
- Verify `Authorization` header format: `Bearer <token>`

**Test token validity:**
```bash
# Decode JWT (without verification)
echo "your-jwt-token" | cut -d. -f2 | base64 -d | jq
```

#### 2. 429 Rate Limit Exceeded

**Problem:** Requests are being rate limited

**Solutions:**
- Wait for the `retry_after` period specified in response
- Reduce request frequency
- Use appropriate priority levels
- Check if you're hitting OTP rate limits (stricter)

**Rate limits:**
- OTP: 3 per 10 minutes, 10 per hour
- General: 100 per hour, 500 per day

#### 3. 400 Template Not Found

**Problem:** Template doesn't exist

**Solutions:**
- Verify template exists in database
- Check template is active (`is_active = true`)
- Ensure correct `template_id` spelling
- Review available templates in database

**Check templates:**
```sql
SELECT template_id, channel, is_active 
FROM templates 
WHERE is_active = true;
```

#### 4. Connection Refused

**Problem:** Cannot connect to API

**Solutions:**
- Verify service is running: `curl http://localhost:8000/health`
- Check correct port (default: 8000)
- Ensure no firewall blocking
- Verify `base_url` in Postman environment

**Check service status:**
```bash
# Docker Compose
docker-compose ps

# Systemd
sudo systemctl status notification-api
```

#### 5. Swagger UI Not Loading

**Problem:** `/docs` endpoint returns 404 or error

**Solutions:**
- Verify FastAPI is serving docs (check `docs_url` in `main.py`)
- Ensure application is running
- Clear browser cache
- Try alternative ReDoc interface at `/redoc`

#### 6. Invalid Request Body

**Problem:** 400 error with validation failure

**Solutions:**
- Check request body matches schema
- Verify all required fields are present
- Ensure correct data types (UUID for `user_id`, etc.)
- Review example requests in Swagger UI

**Valid request structure:**
```json
{
  "user_id": "uuid-format",
  "template_id": "string",
  "channel": "email" | "push",
  "data": {},
  "priority": "high" | "default" | "low"
}
```

### Debugging Tips

#### Enable Verbose Logging

In Postman:
1. Open **Console** (View → Show Postman Console)
2. View detailed request/response information
3. Check headers, body, and timing

#### Test with cURL

Bypass Postman to isolate issues:

```bash
# Test health endpoint
curl http://localhost:8000/health

# Test with authentication
curl -X POST http://localhost:8000/notify \
  -H "Authorization: Bearer your-jwt-token" \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "550e8400-e29b-41d4-a716-446655440000",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {"name": "Test"}
  }'
```

#### Check Service Logs

View application logs for errors:

```bash
# Docker Compose
docker-compose logs -f api

# Systemd
sudo journalctl -u notification-api -f

# Local development
# Check terminal where uvicorn is running
```

#### Verify Environment

Ensure all services are healthy:

```bash
# Check health endpoint
curl http://localhost:8000/health

# Should return:
# {
#   "status": "healthy",
#   "checks": {
#     "database": "ok",
#     "redis": "ok",
#     "celery": "ok"
#   }
# }
```

---

## Additional Resources

- **[API Documentation](API_DOCUMENTATION.md)** - Complete API reference
- **[README.md](README.md)** - Setup and configuration
- **[DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)** - Production deployment
- **OpenAPI Spec:** `openapi.yaml`
- **Postman Collection:** `postman/Notification-Service.postman_collection.json`

## Support

For issues or questions:
1. Check this troubleshooting guide
2. Review service logs
3. Verify configuration in `.env` file
4. Contact the development team with `request_id` from error responses