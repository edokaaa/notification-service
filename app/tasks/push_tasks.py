"""Celery tasks for push notification delivery with retry logic."""

import asyncio
import time
from typing import Dict, Any, Optional, List
from uuid import UUID
from datetime import datetime, timezone
import structlog

from app.celery_app import celery_app
from app.services.push_provider_service import PushProviderService
from app.services.template_service import TemplateService
from app.config import settings
from app.database import get_async_session
from app.models import DeliveryLog, StatusEnum, ChannelEnum
from app.metrics_registry import get_metrics_registry


logger = structlog.get_logger(__name__)


class NonRetryableError(Exception):
    """Exception for errors that should not be retried."""
    pass


async def create_delivery_log(
    user_id: UUID,
    template_id: str,
    channel: str,
    provider: str,
    status: str,
    device_token: Optional[str] = None,
    provider_message_id: Optional[str] = None,
    provider_response: Optional[Dict[str, Any]] = None,
    sent_at: Optional[datetime] = None
) -> UUID:
    """
    Create delivery log record in database.
    
    Args:
        user_id: User ID
        template_id: Template ID
        channel: Notification channel
        provider: Provider name (mailjet, onesignal)
        status: Delivery status (sent, failed, pending)
        device_token: Device token (for push notifications)
        provider_message_id: Provider's message ID
        provider_response: Full provider response
        sent_at: Timestamp when sent
    
    Returns:
        Delivery log ID
    """
    try:
        async with get_async_session() as session:
            delivery_log = DeliveryLog(
                user_id=user_id,
                template_id=template_id,
                channel=ChannelEnum(channel),
                provider=provider,
                device_token=device_token,
                status=StatusEnum(status),
                provider_message_id=provider_message_id,
                provider_response=provider_response,
                sent_at=sent_at
            )
            
            session.add(delivery_log)
            await session.commit()
            await session.refresh(delivery_log)
            
            logger.info(
                "delivery_log_created",
                delivery_log_id=str(delivery_log.id),
                user_id=str(user_id),
                template_id=template_id,
                channel=channel,
                status=status
            )
            
            return delivery_log.id
    
    except Exception as exc:
        logger.error(
            "delivery_log_creation_failed",
            user_id=str(user_id),
            template_id=template_id,
            error=str(exc),
            error_type=type(exc).__name__
        )
        raise


async def emit_notification_event(
    event_type: str,
    notification_id: str,
    user_id: str,
    channel: str,
    template_id: str,
    status: str,
    error_details: Optional[Dict[str, Any]] = None,
    retry_count: int = 0
) -> None:
    """
    Emit notification event to Redis Stream.
    
    Args:
        event_type: Event type (notification.sent or notification.failed)
        notification_id: Notification ID
        user_id: User ID
        channel: Notification channel
        template_id: Template ID
        status: Delivery status
        error_details: Optional error details for failed events
        retry_count: Number of retry attempts
    """
    from app.redis_client import get_redis_client
    
    try:
        redis_client = await get_redis_client()
        
        event_data = {
            "event_type": event_type,
            "notification_id": notification_id,
            "user_id": user_id,
            "channel": channel,
            "template_id": template_id,
            "status": status,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "retry_count": str(retry_count)
        }
        
        # Add error details for failed events
        if error_details:
            event_data["error_code"] = error_details.get("error_code", "")
            event_data["error_message"] = error_details.get("error_message", "")
        
        # Publish to Redis Stream
        stream_name = "platform.events"
        await redis_client.xadd(stream_name, event_data)
        
        logger.info(
            "notification_event_emitted",
            event_type=event_type,
            notification_id=notification_id,
            user_id=user_id,
            channel=channel
        )
        
    except Exception as exc:
        logger.error(
            "notification_event_emission_failed",
            event_type=event_type,
            notification_id=notification_id,
            error=str(exc)
        )


async def publish_to_dlq(
    notification_id: str,
    user_id: str,
    template_id: str,
    channel: str,
    data: Dict[str, Any],
    error_details: Dict[str, Any],
    retry_history: list
) -> None:
    """
    Publish failed notification to Dead Letter Queue.
    
    Args:
        notification_id: Notification ID
        user_id: User ID
        template_id: Template ID
        channel: Notification channel
        data: Original notification data
        error_details: Error information
        retry_history: History of retry attempts
    """
    from app.services.dlq_service import DLQService
    
    try:
        dlq_service = DLQService()
        await dlq_service.publish_to_dlq(
            notification_id=notification_id,
            user_id=user_id,
            template_id=template_id,
            channel=channel,
            data=data,
            error_details=error_details,
            retry_history=retry_history
        )
        
    except Exception as exc:
        logger.error(
            "failed_to_publish_to_dlq",
            notification_id=notification_id,
            error=str(exc)
        )


@celery_app.task(
    bind=True,
    name="app.tasks.push_tasks.send_push_task",
    max_retries=3,
    autoretry_for=(),  # We handle retries manually
    acks_late=True,
    reject_on_worker_lost=True
)
def send_push_task(
    self,
    notification_id: str,
    user_id: str,
    template_id: str,
    data: Dict[str, Any],
    retry_history: Optional[list] = None
) -> Dict[str, Any]:
    """
    Send push notification with retry logic and exponential backoff.
    
    This task implements:
    - Fetch device tokens from User Management Service
    - Fetch and render push template
    - Send push via OneSignal provider service
    - Create delivery_log record with status and provider response
    - Handle invalid device tokens
    - Emit notification.sent or notification.failed event
    - Retry on network timeouts and 5xx errors (1 min, 5 min backoff)
    - No retry on 400 errors (invalid token)
    - Move to DLQ after 3 failed attempts
    
    Args:
        self: Celery task instance (bound)
        notification_id: Unique notification identifier
        user_id: User ID
        template_id: Template ID to fetch and render
        data: Template data for variable substitution
        retry_history: List of previous retry attempts
    
    Returns:
        Dict with delivery status and details
    
    Raises:
        NonRetryableError: For errors that should not be retried
        
    Requirements: 3.1, 3.2, 3.3, 3.4, 8.3, 18.1, 18.2, 27.1
    """
    if retry_history is None:
        retry_history = []
    
    # Get current attempt number (0-indexed)
    attempt = self.request.retries
    
    logger.info(
        "push_task_started",
        notification_id=notification_id,
        user_id=user_id,
        template_id=template_id,
        attempt=attempt,
        task_id=self.request.id
    )
    
    # Track delivery duration
    start_time = time.time()
    
    # Create service instances
    push_service = PushProviderService()
    
    try:
        # Step 1: Fetch and render template
        async def fetch_and_render_template():
            async with get_async_session() as session:
                template_service = TemplateService(session)
                
                # Fetch template
                template = await template_service.get_template(template_id, "push")
                if not template:
                    raise NonRetryableError(f"Template not found: {template_id}")
                
                # Render template
                rendered = template_service.render_template(template, data)
                return rendered.subject, rendered.body  # title, message
        
        title, message = asyncio.run(fetch_and_render_template())
        
        logger.info(
            "push_template_rendered",
            notification_id=notification_id,
            template_id=template_id,
            title=title
        )
        
        # Step 2: Send push via OneSignal (which fetches device tokens internally)
        result = asyncio.run(
            push_service.send_push(
                user_id=UUID(user_id),
                title=title,
                message=message,
                data=data,
                notification_id=UUID(notification_id)
            )
        )
        
        # Record attempt in history
        retry_history.append({
            "attempt": attempt,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "success": result.success,
            "error_code": result.error_code,
            "error_message": result.error_message
        })
        
        if result.success:
            # Step 3: Handle invalid tokens if any
            if result.invalid_tokens:
                asyncio.run(
                    push_service.handle_invalid_tokens(
                        user_id=UUID(user_id),
                        invalid_tokens=result.invalid_tokens,
                        notification_id=UUID(notification_id)
                    )
                )
            
            # Step 4: Create delivery log with status "sent"
            sent_at = datetime.now(timezone.utc)
            delivery_log_id = asyncio.run(
                create_delivery_log(
                    user_id=UUID(user_id),
                    template_id=template_id,
                    channel="push",
                    provider="onesignal",
                    status="sent",
                    provider_message_id=result.provider_message_id,
                    provider_response=result.provider_response,
                    sent_at=sent_at
                )
            )
            
            # Step 5: Emit notification.sent event
            asyncio.run(
                emit_notification_event(
                    event_type="notification.sent",
                    notification_id=notification_id,
                    user_id=user_id,
                    channel="push",
                    template_id=template_id,
                    status="sent",
                    retry_count=attempt
                )
            )
            
            # Record metrics
            duration = time.time() - start_time
            get_metrics_registry().notifications_sent_total.labels(channel="push", status="sent").inc()
            get_metrics_registry().notifications_delivery_duration_seconds.labels(channel="push").observe(duration)
            
            logger.info(
                "push_task_completed",
                notification_id=notification_id,
                user_id=user_id,
                provider_message_id=result.provider_message_id,
                delivery_log_id=str(delivery_log_id),
                invalid_tokens_count=len(result.invalid_tokens),
                attempt=attempt
            )
            
            return {
                "success": True,
                "notification_id": notification_id,
                "provider_message_id": result.provider_message_id,
                "delivery_log_id": str(delivery_log_id),
                "invalid_tokens_count": len(result.invalid_tokens),
                "attempt": attempt,
                "retry_history": retry_history
            }
        
        # Handle failure
        logger.warning(
            "push_task_failed",
            notification_id=notification_id,
            user_id=user_id,
            error_code=result.error_code,
            error_message=result.error_message,
            should_retry=result.should_retry,
            attempt=attempt
        )
        
        # Check if we should retry
        if not settings.enable_retry_logic or not result.should_retry:
            # Non-retryable error - create failed delivery log and move to DLQ
            logger.error(
                "push_task_non_retryable_error",
                notification_id=notification_id,
                user_id=user_id,
                error_code=result.error_code,
                error_message=result.error_message
            )
            
            # Create delivery log with status "failed"
            asyncio.run(
                create_delivery_log(
                    user_id=UUID(user_id),
                    template_id=template_id,
                    channel="push",
                    provider="onesignal",
                    status="failed",
                    provider_message_id=result.provider_message_id,
                    provider_response=result.provider_response
                )
            )
            
            # Emit notification.failed event
            asyncio.run(
                emit_notification_event(
                    event_type="notification.failed",
                    notification_id=notification_id,
                    user_id=user_id,
                    channel="push",
                    template_id=template_id,
                    status="failed",
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message
                    },
                    retry_count=attempt
                )
            )
            
            # Publish to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    template_id=template_id,
                    channel="push",
                    data=data,
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message,
                        "failed_at": datetime.now(timezone.utc).isoformat()
                    },
                    retry_history=retry_history
                )
            )
            
            # Record metrics
            get_metrics_registry().notifications_sent_total.labels(channel="push", status="failed").inc()
            
            raise NonRetryableError(
                f"Non-retryable error: {result.error_code} - {result.error_message}"
            )
        
        # Check if we've exhausted retries
        if attempt >= settings.max_retry_attempts - 1:
            # Max retries reached - create failed delivery log and move to DLQ
            logger.error(
                "push_task_max_retries_exceeded",
                notification_id=notification_id,
                user_id=user_id,
                attempt=attempt,
                max_retries=settings.max_retry_attempts
            )
            
            # Create delivery log with status "failed"
            asyncio.run(
                create_delivery_log(
                    user_id=UUID(user_id),
                    template_id=template_id,
                    channel="push",
                    provider="onesignal",
                    status="failed",
                    provider_message_id=result.provider_message_id,
                    provider_response=result.provider_response
                )
            )
            
            # Emit notification.failed event
            asyncio.run(
                emit_notification_event(
                    event_type="notification.failed",
                    notification_id=notification_id,
                    user_id=user_id,
                    channel="push",
                    template_id=template_id,
                    status="failed",
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message
                    },
                    retry_count=attempt
                )
            )
            
            # Publish to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    template_id=template_id,
                    channel="push",
                    data=data,
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message,
                        "failed_at": datetime.now(timezone.utc).isoformat()
                    },
                    retry_history=retry_history
                )
            )
            
            # Record metrics
            get_metrics_registry().notifications_sent_total.labels(channel="push", status="failed").inc()
            
            raise NonRetryableError(
                f"Max retries exceeded: {result.error_code} - {result.error_message}"
            )
        
        # Calculate retry delay with exponential backoff
        retry_delay = push_service.get_retry_delay(attempt)
        
        logger.info(
            "push_task_scheduling_retry",
            notification_id=notification_id,
            user_id=user_id,
            attempt=attempt,
            next_attempt=attempt + 1,
            retry_delay_seconds=retry_delay
        )
        
        # Retry with exponential backoff
        raise self.retry(
            countdown=retry_delay,
            kwargs={
                "notification_id": notification_id,
                "user_id": user_id,
                "template_id": template_id,
                "data": data,
                "retry_history": retry_history
            }
        )
        
    except NonRetryableError:
        # Re-raise non-retryable errors
        raise
    
    except self.MaxRetriesExceededError:
        # This shouldn't happen as we handle max retries above,
        # but catch it just in case
        logger.error(
            "push_task_max_retries_exceeded_exception",
            notification_id=notification_id,
            user_id=user_id
        )
        
        # Create delivery log with status "failed"
        asyncio.run(
            create_delivery_log(
                user_id=UUID(user_id),
                template_id=template_id,
                channel="push",
                provider="onesignal",
                status="failed"
            )
        )
        
        # Emit notification.failed event
        asyncio.run(
            emit_notification_event(
                event_type="notification.failed",
                notification_id=notification_id,
                user_id=user_id,
                channel="push",
                template_id=template_id,
                status="failed",
                error_details={
                    "error_code": "MAX_RETRIES_EXCEEDED",
                    "error_message": "Maximum retry attempts exceeded"
                },
                retry_count=attempt
            )
        )
        
        asyncio.run(
            publish_to_dlq(
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                channel="push",
                data=data,
                error_details={
                    "error_code": "MAX_RETRIES_EXCEEDED",
                    "error_message": "Maximum retry attempts exceeded",
                    "failed_at": datetime.now(timezone.utc).isoformat()
                },
                retry_history=retry_history
            )
        )
        raise
    
    except Exception as exc:
        # Unexpected exception
        logger.error(
            "push_task_unexpected_exception",
            notification_id=notification_id,
            user_id=user_id,
            error=str(exc),
            error_type=type(exc).__name__,
            attempt=attempt
        )
        
        # Record in history
        retry_history.append({
            "attempt": attempt,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "success": False,
            "error_code": "UNEXPECTED_ERROR",
            "error_message": str(exc)
        })
        
        # Check if we should retry
        if attempt >= settings.max_retry_attempts - 1:
            # Create delivery log with status "failed"
            asyncio.run(
                create_delivery_log(
                    user_id=UUID(user_id),
                    template_id=template_id,
                    channel="push",
                    provider="onesignal",
                    status="failed"
                )
            )
            
            # Emit notification.failed event
            asyncio.run(
                emit_notification_event(
                    event_type="notification.failed",
                    notification_id=notification_id,
                    user_id=user_id,
                    channel="push",
                    template_id=template_id,
                    status="failed",
                    error_details={
                        "error_code": "UNEXPECTED_ERROR",
                        "error_message": str(exc)
                    },
                    retry_count=attempt
                )
            )
            
            # Move to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    template_id=template_id,
                    channel="push",
                    data=data,
                    error_details={
                        "error_code": "UNEXPECTED_ERROR",
                        "error_message": str(exc),
                        "failed_at": datetime.now(timezone.utc).isoformat()
                    },
                    retry_history=retry_history
                )
            )
            raise NonRetryableError(f"Unexpected error after max retries: {str(exc)}")
        
        # Retry with exponential backoff
        push_service = PushProviderService()
        retry_delay = push_service.get_retry_delay(attempt)
        
        raise self.retry(
            exc=exc,
            countdown=retry_delay,
            kwargs={
                "notification_id": notification_id,
                "user_id": user_id,
                "template_id": template_id,
                "data": data,
                "retry_history": retry_history
            }
        )
