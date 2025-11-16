# Technology Stack Reference

Quick reference for key technologies used in the notification service.

---

## FastAPI

### Background Tasks
```python
from fastapi import BackgroundTasks

@app.post("/notify")
async def send_notification(background_tasks: BackgroundTasks):
    background_tasks.add_task(send_email, "user@example.com")
    return {"status": "queued"}
```

### Dependency Injection
```python
from fastapi import Depends

async def get_db():
    db = Database()
    try:
        yield db
    finally:
        await db.close()

@app.get("/users")
async def get_users(db = Depends(get_db)):
    return await db.query("SELECT * FROM users")
```

### Error Handling
```python
from fastapi import HTTPException

@app.get("/items/{item_id}")
async def get_item(item_id: int):
    if item_id not in items:
        raise HTTPException(status_code=404, detail="Item not found")
    return items[item_id]
```

---

## Celery

### Task Definition
```python
from celery import shared_task

@shared_task(bind=True, max_retries=3)
def send_email_task(self, recipient: str):
    try:
        # Send email logic
        pass
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60)
```

### Periodic Tasks (Celery Beat)
```python
from celery.schedules import crontab

app.conf.beat_schedule = {
    'cleanup-every-hour': {
        'task': 'tasks.cleanup',
        'schedule': crontab(minute=0),
    },
}
```


### Task Routing
```python
app.conf.task_routes = {
    'tasks.send_email': {'queue': 'notifications.high'},
    'tasks.send_push': {'queue': 'notifications.default'},
}
```

---

## SQLAlchemy Async

### Async Engine
```python
from sqlalchemy.ext.asyncio import create_async_engine

engine = create_async_engine(
    "postgresql+asyncpg://user:pass@host/db",
    pool_size=20,
    max_overflow=10
)
```

### Async Session
```python
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

async_session = async_sessionmaker(engine, class_=AsyncSession)

async with async_session() as session:
    result = await session.execute(select(User))
    users = result.scalars().all()
```

### Connection Pooling
```python
engine = create_async_engine(
    "postgresql+asyncpg://...",
    pool_size=20,          # Number of connections
    max_overflow=10,       # Extra connections when pool is full
    pool_timeout=30,       # Wait time for connection
    pool_recycle=3600      # Recycle connections after 1 hour
)
```

---

## Redis (via API Gateway)

### Connection
```python
import redis.asyncio as redis

redis_client = redis.from_url(
    "redis://gateway-host:6379/0",
    encoding="utf-8",
    decode_responses=True
)
```

### Rate Limiting
```python
async def check_rate_limit(user_id: str, limit: int, window: int):
    key = f"ratelimit:otp:{user_id}"
    count = await redis_client.incr(key)
    if count == 1:
        await redis_client.expire(key, window)
    return count <= limit
```

---

## Pydantic Models

### Request Validation
```python
from pydantic import BaseModel, EmailStr

class NotificationRequest(BaseModel):
    user_id: str
    template_id: str
    channel: Literal["email", "push"]
    data: dict = {}
```

---

## Documentation Sources

All documentation retrieved via Context7 MCP:
- **Mailjet:** `/mailjet/api-documentation`
- **OneSignal:** `/websites/onesignal`
- **FastAPI:** `/fastapi/fastapi`
- **Celery:** `/websites/celeryq_dev_en_stable`
- **SQLAlchemy:** `/websites/sqlalchemy_en_20`
