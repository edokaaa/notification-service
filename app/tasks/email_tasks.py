"""Celery tasks for email notification delivery with retry logic."""

import asyncio
from typing import Dict, Any, Optional
from uuid import UUID
import structlog

from app.celery_app import celery_app
from app.services.email_provider_service import EmailProviderService
from app.config import settings


logger = structlog.get_logger(__name__)


class NonRetryableError(Exception):
    """Exception for errors that should not be retried."""
    pass


async def publish_to_dlq(
    notification_id: str,
    user_id: str,
    recipient: str,
    subject: str,
    template_id: str,
    error_details: Dict[str, Any],
    retry_history: list
) -> None:
    """
    Publish failed notification to Dead Letter Queue.
    
    Args:
        notification_id: Notification ID
        user_id: User ID
        recipient: Email recipient
        subject: Email subject
        template_id: Template ID
        error_details: Error information
        retry_history: History of retry attempts
    """
    from app.redis_client import get_redis_client
    
    try:
        redis_client = await get_redis_client()
        
        dlq_message = {
            "notification_id": notification_id,
            "user_id": user_id,
            "channel": "email",
            "recipient": recipient,
            "subject": subject,
            "template_id": template_id,
            "error_code": error_details.get("error_code"),
            "error_message": error_details.get("error_message"),
            "retry_history": retry_history,
            "failed_at": error_details.get("failed_at")
        }
        
        # Add to DLQ stream
        await redis_client.xadd(
            settings.dlq_stream_name,
            dlq_message
        )
        
        logger.info(
            "notification_moved_to_dlq",
            notification_id=notification_id,
            user_id=user_id,
            channel="email",
            error_code=error_details.get("error_code")
        )
        
    except Exception as exc:
        logger.error(
            "failed_to_publish_to_dlq",
            notification_id=notification_id,
            error=str(exc)
        )


@celery_app.task(
    bind=True,
    name="app.tasks.email_tasks.send_email_task",
    max_retries=3,
    autoretry_for=(),  # We handle retries manually
    acks_late=True,
    reject_on_worker_lost=True
)
def send_email_task(
    self,
    notification_id: str,
    user_id: str,
    recipient: str,
    subject: str,
    html: str,
    text: str,
    template_id: Optional[str] = None,
    retry_history: Optional[list] = None
) -> Dict[str, Any]:
    """
    Send email notification with retry logic and exponential backoff.
    
    This task implements:
    - Retry on network timeouts and 5xx errors (2 min, 10 min backoff)
    - No retry on 400, 401 errors
    - Move to DLQ after 3 failed attempts
    
    Args:
        self: Celery task instance (bound)
        notification_id: Unique notification identifier
        user_id: User ID
        recipient: Email recipient address
        subject: Email subject
        html: HTML email body
        text: Plain text email body
        template_id: Optional template ID for logging
        retry_history: List of previous retry attempts
    
    Returns:
        Dict with delivery status and details
    
    Raises:
        NonRetryableError: For errors that should not be retried
    """
    if retry_history is None:
        retry_history = []
    
    # Get current attempt number (0-indexed)
    attempt = self.request.retries
    
    logger.info(
        "email_task_started",
        notification_id=notification_id,
        user_id=user_id,
        recipient=recipient,
        attempt=attempt,
        task_id=self.request.id
    )
    
    # Create email service instance
    email_service = EmailProviderService()
    
    # Send email asynchronously
    try:
        result = asyncio.run(
            email_service.send_email(
                recipient=recipient,
                subject=subject,
                html=html,
                text=text,
                notification_id=UUID(notification_id),
                user_id=UUID(user_id)
            )
        )
        
        # Record attempt in history
        retry_history.append({
            "attempt": attempt,
            "timestamp": str(asyncio.run(_get_current_timestamp())),
            "success": result.success,
            "error_code": result.error_code,
            "error_message": result.error_message
        })
        
        if result.success:
            logger.info(
                "email_task_completed",
                notification_id=notification_id,
                user_id=user_id,
                provider_message_id=result.provider_message_id,
                attempt=attempt
            )
            
            return {
                "success": True,
                "notification_id": notification_id,
                "provider_message_id": result.provider_message_id,
                "attempt": attempt,
                "retry_history": retry_history
            }
        
        # Handle failure
        logger.warning(
            "email_task_failed",
            notification_id=notification_id,
            user_id=user_id,
            error_code=result.error_code,
            error_message=result.error_message,
            should_retry=result.should_retry,
            attempt=attempt
        )
        
        # Check if we should retry
        if not settings.enable_retry_logic or not result.should_retry:
            # Non-retryable error - move to DLQ immediately
            logger.error(
                "email_task_non_retryable_error",
                notification_id=notification_id,
                user_id=user_id,
                error_code=result.error_code,
                error_message=result.error_message
            )
            
            # Publish to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient=recipient,
                    subject=subject,
                    template_id=template_id or "unknown",
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message,
                        "failed_at": str(asyncio.run(_get_current_timestamp()))
                    },
                    retry_history=retry_history
                )
            )
            
            raise NonRetryableError(
                f"Non-retryable error: {result.error_code} - {result.error_message}"
            )
        
        # Check if we've exhausted retries
        if attempt >= settings.max_retry_attempts - 1:
            # Max retries reached - move to DLQ
            logger.error(
                "email_task_max_retries_exceeded",
                notification_id=notification_id,
                user_id=user_id,
                attempt=attempt,
                max_retries=settings.max_retry_attempts
            )
            
            # Publish to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient=recipient,
                    subject=subject,
                    template_id=template_id or "unknown",
                    error_details={
                        "error_code": result.error_code,
                        "error_message": result.error_message,
                        "failed_at": str(asyncio.run(_get_current_timestamp()))
                    },
                    retry_history=retry_history
                )
            )
            
            raise NonRetryableError(
                f"Max retries exceeded: {result.error_code} - {result.error_message}"
            )
        
        # Calculate retry delay with exponential backoff
        retry_delay = email_service.get_retry_delay(attempt)
        
        logger.info(
            "email_task_scheduling_retry",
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
                "recipient": recipient,
                "subject": subject,
                "html": html,
                "text": text,
                "template_id": template_id,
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
            "email_task_max_retries_exceeded_exception",
            notification_id=notification_id,
            user_id=user_id
        )
        
        asyncio.run(
            publish_to_dlq(
                notification_id=notification_id,
                user_id=user_id,
                recipient=recipient,
                subject=subject,
                template_id=template_id or "unknown",
                error_details={
                    "error_code": "MAX_RETRIES_EXCEEDED",
                    "error_message": "Maximum retry attempts exceeded",
                    "failed_at": str(asyncio.run(_get_current_timestamp()))
                },
                retry_history=retry_history
            )
        )
        raise
    
    except Exception as exc:
        # Unexpected exception
        logger.error(
            "email_task_unexpected_exception",
            notification_id=notification_id,
            user_id=user_id,
            error=str(exc),
            error_type=type(exc).__name__,
            attempt=attempt
        )
        
        # Record in history
        retry_history.append({
            "attempt": attempt,
            "timestamp": str(asyncio.run(_get_current_timestamp())),
            "success": False,
            "error_code": "UNEXPECTED_ERROR",
            "error_message": str(exc)
        })
        
        # Check if we should retry
        if attempt >= settings.max_retry_attempts - 1:
            # Move to DLQ
            asyncio.run(
                publish_to_dlq(
                    notification_id=notification_id,
                    user_id=user_id,
                    recipient=recipient,
                    subject=subject,
                    template_id=template_id or "unknown",
                    error_details={
                        "error_code": "UNEXPECTED_ERROR",
                        "error_message": str(exc),
                        "failed_at": str(asyncio.run(_get_current_timestamp()))
                    },
                    retry_history=retry_history
                )
            )
            raise NonRetryableError(f"Unexpected error after max retries: {str(exc)}")
        
        # Retry with exponential backoff
        email_service = EmailProviderService()
        retry_delay = email_service.get_retry_delay(attempt)
        
        raise self.retry(
            exc=exc,
            countdown=retry_delay,
            kwargs={
                "notification_id": notification_id,
                "user_id": user_id,
                "recipient": recipient,
                "subject": subject,
                "html": html,
                "text": text,
                "template_id": template_id,
                "retry_history": retry_history
            }
        )


async def _get_current_timestamp():
    """Get current UTC timestamp as ISO format string."""
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
