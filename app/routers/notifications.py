"""Notification API endpoints."""

import uuid
from datetime import datetime
import structlog

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.celery_app import celery_app
from app.database import get_db
from app.models import UserPreference
from app.redis_client import get_redis
from app.schemas import NotificationRequest, NotificationResponse
from app.services.rate_limiter_service import RateLimiterService
from redis.asyncio import Redis
from sqlalchemy import select


logger = structlog.get_logger(__name__)
router = APIRouter()


@router.post("/notify", response_model=NotificationResponse, status_code=200)
async def send_notification(
    request: Request,
    notification_req: NotificationRequest,
    db: AsyncSession = Depends(get_db),
    redis: Redis = Depends(get_redis),
):
    """
    Send a notification via email or push channel.
    
    - Validates request body with NotificationRequest schema
    - Checks user preferences for channel opt-out
    - Checks rate limits (OTP or general)
    - Queues notification task to appropriate Celery queue based on priority
    - Returns 200 with notification_id and queued_at timestamp
    """
    # Check user preferences for channel opt-out
    stmt = select(UserPreference).where(
        UserPreference.user_id == notification_req.user_id,
        UserPreference.channel == notification_req.channel
    )
    result = await db.execute(stmt)
    preference = result.scalar_one_or_none()
    
    # If preference exists and channel is disabled, raise error
    if preference and not preference.enabled:
        from app.exceptions import ChannelDisabledError
        raise ChannelDisabledError(
            f"User has disabled {notification_req.channel} notifications"
        )
    
    # Check rate limits
    rate_limiter = RateLimiterService(redis)
    
    # Determine if this is an OTP notification
    is_otp = "otp" in notification_req.template_id.lower()
    
    if is_otp:
        # Check OTP rate limits
        rate_limit_result = await rate_limiter.check_otp_rate_limit(
            notification_req.user_id
        )
    else:
        # Check general notification rate limits
        rate_limit_result = await rate_limiter.check_notification_rate_limit(
            notification_req.user_id
        )
    
    if not rate_limit_result.allowed:
        from app.exceptions import RateLimitExceededError
        raise RateLimitExceededError(
            message=f"Rate limit exceeded. Retry after {rate_limit_result.retry_after} seconds",
            retry_after=rate_limit_result.retry_after
        )
    
    # Generate notification ID
    notification_id = uuid.uuid4()
    queued_at = datetime.utcnow()
    
    # Determine queue based on priority
    queue_map = {
        "high": "notifications.high",
        "default": "notifications.default",
        "low": "notifications.low"
    }
    queue = queue_map.get(notification_req.priority, "notifications.default")
    
    # Queue notification task based on channel
    task_data = {
        "notification_id": str(notification_id),
        "user_id": str(notification_req.user_id),
        "template_id": notification_req.template_id,
        "data": notification_req.data,
    }
    
    if notification_req.channel == "email":
        celery_app.send_task(
            "app.tasks.email_tasks.send_email_task",
            kwargs=task_data,
            queue=queue,
            priority={"high": 9, "default": 5, "low": 1}.get(
                notification_req.priority, 5
            )
        )
    elif notification_req.channel == "push":
        celery_app.send_task(
            "app.tasks.push_tasks.send_push_task",
            kwargs=task_data,
            queue=queue,
            priority={"high": 9, "default": 5, "low": 1}.get(
                notification_req.priority, 5
            )
        )
    
    logger.info(
        "notification_queued",
        notification_id=str(notification_id),
        user_id=str(notification_req.user_id),
        channel=notification_req.channel,
        template_id=notification_req.template_id,
        priority=notification_req.priority,
        queue=queue,
        is_otp=is_otp
    )
    
    return NotificationResponse(
        notification_id=notification_id,
        status="queued",
        channel=notification_req.channel,
        queued_at=queued_at
    )
