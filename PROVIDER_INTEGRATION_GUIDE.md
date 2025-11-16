# Provider Integration Guide

This document provides implementation examples for Mailjet and OneSignal based on their official documentation.

---

## Mailjet Email Integration

### Python SDK Installation

```bash
pip install mailjet-rest
```

### Basic Email Sending

```python
from mailjet_rest import Client
import os

# Initialize client
api_key = os.environ['MAILJET_API_KEY']
api_secret = os.environ['MAILJET_SECRET_KEY']
mailjet = Client(auth=(api_key, api_secret))

# Send email
data = {
    'FromEmail': 'notifications@yourdomain.com',
    'FromName': 'Your App',
    'Subject': 'Welcome!',
    'Text-part': 'Welcome to our platform!',
    'Html-part': '<h3>Welcome to our platform!</h3>',
    'Recipients': [{'Email': 'user@example.com'}]
}

result = mailjet.send.create(data=data)
print(result.status_code)
print(result.json())
```

### Email with Template Variables

```python
data = {
    'FromEmail': 'notifications@yourdomain.com',
    'FromName': 'Your App',
    'Subject': 'Trip Update',
    'Text-part': 'Hello [[var:name]], your trip is confirmed!',
    'Html-part': '<h3>Hello [[var:name]]</h3><p>Your trip is confirmed!</p>',
    'Vars': {
        'name': 'John',
        'trip_id': 'TRIP123'
    },
    'Recipients': [{'Email': 'user@example.com'}]
}

result = mailjet.send.create(data=data)
```

### Email with Attachments

```python
import base64

# Read and encode file
with open('document.pdf', 'rb') as f:
    content = base64.b64encode(f.read()).decode()

data = {
    'FromEmail': 'notifications@yourdomain.com',
    'FromName': 'Your App',
    'Subject': 'Your Receipt',
    'Text-part': 'Please find your receipt attached.',
    'Html-part': '<p>Please find your receipt attached.</p>',
    'Recipients': [{'Email': 'user@example.com'}],
    'Attachments': [{
        'Content-type': 'application/pdf',
        'Filename': 'receipt.pdf',
        'content': content
    }]
}

result = mailjet.send.create(data=data)
```

### Error Handling

```python
try:
    result = mailjet.send.create(data=data)
    
    if result.status_code == 200:
        response = result.json()
        message_id = response['Sent'][0]['MessageID']
        print(f"Email sent successfully: {message_id}")
    else:
        print(f"Error: {result.status_code}")
        print(result.json())
        
except Exception as e:
    print(f"Exception: {str(e)}")
```

### Common Mailjet Error Codes

| Status Code | Meaning | Action |
|------------|---------|--------|
| 200 | Success | Email queued |
| 400 | Bad Request | Invalid email or parameters |
| 401 | Unauthorized | Invalid API credentials |
| 429 | Too Many Requests | Rate limit exceeded, retry with backoff |
| 500 | Server Error | Retry with exponential backoff |

---

## OneSignal Push Notification Integration

### Python HTTP Client (No Official SDK)

OneSignal doesn't have an official Python SDK, so we use HTTP requests:

```bash
pip install httpx  # or requests
```

### Basic Push Notification

```python
import httpx
import os

ONESIGNAL_API_KEY = os.environ['ONESIGNAL_API_KEY']
ONESIGNAL_APP_ID = os.environ['ONESIGNAL_APP_ID']

async def send_push_notification(user_id: str, title: str, message: str):
    """Send push notification to a specific user by external ID"""
    
    url = "https://api.onesignal.com/notifications"
    
    headers = {
        "Authorization": f"Key {ONESIGNAL_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "app_id": ONESIGNAL_APP_ID,
        "target_channel": "push",
        "include_aliases": {
            "external_id": [user_id]
        },
        "headings": {
            "en": title
        },
        "contents": {
            "en": message
        }
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json=payload, headers=headers)
        
        if response.status_code == 200:
            result = response.json()
            return {
                "notification_id": result.get("id"),
                "recipients": result.get("recipients")
            }
        else:
            raise Exception(f"OneSignal error: {response.status_code} - {response.text}")
```

### Push with Custom Data

```python
async def send_push_with_data(user_id: str, title: str, message: str, custom_data: dict):
    """Send push notification with custom data payload"""
    
    payload = {
        "app_id": ONESIGNAL_APP_ID,
        "target_channel": "push",
        "include_aliases": {
            "external_id": [user_id]
        },
        "headings": {"en": title},
        "contents": {"en": message},
        "data": custom_data  # Custom data for app to handle
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.onesignal.com/notifications",
            json=payload,
            headers={
                "Authorization": f"Key {ONESIGNAL_API_KEY}",
                "Content-Type": "application/json"
            }
        )
        return response.json()

# Example usage
await send_push_with_data(
    user_id="user123",
    title="Trip Update",
    message="Your driver has arrived!",
    custom_data={
        "trip_id": "TRIP123",
        "driver_id": "DRIVER456",
        "action": "open_trip_details"
    }
)
```

### Push to Multiple Users

```python
async def send_push_to_multiple_users(user_ids: list, title: str, message: str):
    """Send push notification to multiple users"""
    
    payload = {
        "app_id": ONESIGNAL_APP_ID,
        "target_channel": "push",
        "include_aliases": {
            "external_id": user_ids  # List of user IDs
        },
        "headings": {"en": title},
        "contents": {"en": message}
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.onesignal.com/notifications",
            json=payload,
            headers={
                "Authorization": f"Key {ONESIGNAL_API_KEY}",
                "Content-Type": "application/json"
            }
        )
        return response.json()
```

### Push with Image

```python
async def send_push_with_image(user_id: str, title: str, message: str, image_url: str):
    """Send push notification with image attachment"""
    
    payload = {
        "app_id": ONESIGNAL_APP_ID,
        "target_channel": "push",
        "include_aliases": {
            "external_id": [user_id]
        },
        "headings": {"en": title},
        "contents": {"en": message},
        "big_picture": image_url,  # Android
        "ios_attachments": {
            "image": image_url  # iOS
        }
    }
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.onesignal.com/notifications",
            json=payload,
            headers={
                "Authorization": f"Key {ONESIGNAL_API_KEY}",
                "Content-Type": "application/json"
            }
        )
        return response.json()
```

### Error Handling

```python
async def send_push_with_retry(user_id: str, title: str, message: str, max_retries: int = 3):
    """Send push notification with retry logic"""
    
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    "https://api.onesignal.com/notifications",
                    json={
                        "app_id": ONESIGNAL_APP_ID,
                        "target_channel": "push",
                        "include_aliases": {"external_id": [user_id]},
                        "headings": {"en": title},
                        "contents": {"en": message}
                    },
                    headers={
                        "Authorization": f"Key {ONESIGNAL_API_KEY}",
                        "Content-Type": "application/json"
                    }
                )
                
                if response.status_code == 200:
                    return response.json()
                elif response.status_code == 400:
                    # Bad request - don't retry
                    raise ValueError(f"Invalid request: {response.text}")
                elif response.status_code == 429:
                    # Rate limit - wait and retry
                    await asyncio.sleep(2 ** attempt)
                    continue
                else:
                    # Server error - retry
                    if attempt < max_retries - 1:
                        await asyncio.sleep(2 ** attempt)
                        continue
                    raise Exception(f"OneSignal error: {response.status_code}")
                    
        except httpx.TimeoutException:
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)
                continue
            raise
```

### Common OneSignal Error Codes

| Status Code | Meaning | Action |
|------------|---------|--------|
| 200 | Success | Notification sent |
| 400 | Bad Request | Invalid payload or user ID |
| 401 | Unauthorized | Invalid API key |
| 404 | Not Found | User/device not found |
| 429 | Too Many Requests | Rate limit exceeded, retry with backoff |
| 500 | Server Error | Retry with exponential backoff |

---

## Integration with Celery

### Celery Task for Email

```python
from celery import shared_task
from mailjet_rest import Client
import os

@shared_task(bind=True, max_retries=3)
def send_email_task(self, recipient: str, subject: str, html_content: str):
    """Celery task to send email via Mailjet"""
    
    try:
        mailjet = Client(
            auth=(os.environ['MAILJET_API_KEY'], os.environ['MAILJET_SECRET_KEY'])
        )
        
        data = {
            'FromEmail': 'notifications@yourdomain.com',
            'FromName': 'Your App',
            'Subject': subject,
            'Html-part': html_content,
            'Recipients': [{'Email': recipient}]
        }
        
        result = mailjet.send.create(data=data)
        
        if result.status_code == 200:
            return result.json()
        else:
            raise Exception(f"Mailjet error: {result.status_code}")
            
    except Exception as exc:
        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
```

### Celery Task for Push

```python
from celery import shared_task
import httpx
import os

@shared_task(bind=True, max_retries=3)
def send_push_task(self, user_id: str, title: str, message: str, data: dict = None):
    """Celery task to send push notification via OneSignal"""
    
    try:
        payload = {
            "app_id": os.environ['ONESIGNAL_APP_ID'],
            "target_channel": "push",
            "include_aliases": {"external_id": [user_id]},
            "headings": {"en": title},
            "contents": {"en": message}
        }
        
        if data:
            payload["data"] = data
        
        response = httpx.post(
            "https://api.onesignal.com/notifications",
            json=payload,
            headers={
                "Authorization": f"Key {os.environ['ONESIGNAL_API_KEY']}",
                "Content-Type": "application/json"
            },
            timeout=10.0
        )
        
        if response.status_code == 200:
            return response.json()
        else:
            raise Exception(f"OneSignal error: {response.status_code}")
            
    except Exception as exc:
        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
```

---

## Testing

### Mailjet Sandbox Mode

Mailjet doesn't have a true sandbox, but you can use test email addresses:

```python
# Use + addressing for testing
test_email = "yourname+test@gmail.com"
```

### OneSignal Test Users

OneSignal has a "Test Users" segment for testing:

```python
payload = {
    "app_id": ONESIGNAL_APP_ID,
    "included_segments": ["Test Users"],  # Only sends to test users
    "headings": {"en": "Test Notification"},
    "contents": {"en": "This is a test"}
}
```

---

## Rate Limits

### Mailjet
- **Free tier:** 200 emails/day, 6,000 emails/month
- **Paid tier:** 200 emails/second (configurable)

### OneSignal
- **Free tier:** Unlimited push notifications
- **Rate limit:** ~1,000 requests/minute per app

---

## Best Practices

1. **Always use environment variables** for API keys
2. **Implement retry logic** with exponential backoff
3. **Log all provider responses** for debugging
4. **Use async/await** for better performance
5. **Validate user data** before sending
6. **Handle rate limits** gracefully
7. **Monitor delivery rates** and errors
8. **Use templates** for consistent messaging
9. **Test thoroughly** before production
10. **Keep provider SDKs updated**
