#!/usr/bin/env python3
"""
Generate a test JWT token for API authentication.
Usage: python generate_test_jwt.py
"""

import jwt
from datetime import datetime, timedelta
import uuid

# Configuration (matches .env file)
JWT_SECRET = "test_jwt_secret_key_for_development_only_change_in_production"
JWT_ALGORITHM = "HS256"

# Generate test user ID
test_user_id = "550e8400-e29b-41d4-a716-446655440000"

# Create JWT payload
payload = {
    "sub": test_user_id,
    "user_id": test_user_id,
    "roles": ["user"],
    "exp": datetime.utcnow() + timedelta(hours=24),  # Valid for 24 hours
    "iat": datetime.utcnow()
}

# Generate token
token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)

print("=" * 80)
print("TEST JWT TOKEN GENERATED")
print("=" * 80)
print()
print("User ID:", test_user_id)
print("Valid for: 24 hours")
print()
print("JWT Token:")
print("-" * 80)
print(token)
print("-" * 80)
print()
print("Use this token in the Authorization header:")
print(f"Authorization: Bearer {token}")
print()
print("=" * 80)
print()
print("Example cURL command:")
print("-" * 80)
print(f"""
curl -X POST http://localhost:8000/notify \\
  -H "Authorization: Bearer {token}" \\
  -H "Content-Type: application/json" \\
  -d '{{
    "user_id": "{test_user_id}",
    "template_id": "welcome_email",
    "channel": "email",
    "data": {{
      "name": "John Doe",
      "email": "john@example.com"
    }},
    "priority": "high"
  }}'
""")
print("-" * 80)
print()
print("For Postman:")
print("1. Set environment variable 'jwt_token' to the token above")
print("2. Use {{jwt_token}} in your requests")
print()
print("For Swagger UI (http://localhost:8000/docs):")
print("1. Click 'Authorize' button")
print(f"2. Enter: Bearer {token}")
print("3. Click 'Authorize' then 'Close'")
print()
