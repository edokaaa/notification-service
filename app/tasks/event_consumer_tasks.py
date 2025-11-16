"""Celery tasks for consuming Redis Stream events and triggering notifications."""

import asyncio
from typing import Dict, Any, Optional
from uuid import uuid4
import structlog

from app.celery_app import celery_app, route_task_by_priority
from app.redis_client import get_redis_client
from app.config import settings


logger = structlog.get_logger(__name__)


# Event-to-template mapping configuration
# Maps event types to notification templates and channels
EVENT_TEMPLATE_MAPPING = {
    "user.created": {
        "template_id": "welcome_email",
        "channel": "email",
        "priority": "default",
        "extract_data": lambda event: {
            "name": event.get("name", ""),
            "email": event.get("email", "")
        }
    },
    "user.kyc.updated": {
        "template_id": "kyc_status_update",
        "channel": "push",
        "priority": "high",
        "extract_data": lambda event: {
            "status": event.get("kyc_status", ""),
            "name": event.get("name", "")
        }
    },
    "booking.created": {
        "template_id": "booking_confirmation",
        "channel": "email",
        "priority": "high",
        "extract_data": lambda event: {
            "booking_id": event.get("booking_id", ""),
            "pickup_location": event.get("pickup_location", ""),
            "dropoff_location": event.get("dropoff_location", ""),
            "scheduled_time": event.get("scheduled_time", "")
        }
    },
    "dispatch.offered": {
        "template_id": "dispatch_offer",
        "channel": "push",
        "priority": "high",
        "extract_data": lambda event: {
            "booking_id": event.get("booking_id", ""),
            "pickup_location": event.get("pickup_location", ""),
            "estimated_earnings": event.get("estimated_earnings", "")
        }
    },
    "dispatch.accepted": {
        "template_id": "dispatch_accepted",
        "channel": "push",
        "priority": "high",
        "extract_data": lambda event: {
            "booking_id": event.get("booking_id", ""),
            "driver_name": event.get("driver_name", ""),
            "driver_phone": event.get("driver_phone", ""),
            "vehicle_info": event.get("vehicle_info", "")
        }
    },
    "trip.created": {
        "template_id": "trip_started",
        "channel": "push",
        "priority": "high",
        "extract_data": lambda event: {
            "trip_id": event.get("trip_id", ""),
            "driver_name": event.get("driver_name", ""),
            "estimated_arrival": event.get("estimated_arrival", "")
        }
    },
    "trip.ended": {
        "template_id": "trip_summary",
        "channel": "email",
        "priority": "default",
        "extract_data": lambda event: {
            "trip_id": event.get("trip_id", ""),
            "fare": event.get("fare", ""),
            "distance": event.get("distance", ""),
            "duration": event.get("duration", ""),
            "pickup_location": event.get("pickup_location", ""),
            "dropoff_location": event.get("dropoff_location", "")
        },
        "send_push": True,  # Also send push notification
        "push_template_id": "trip_completed_push"
    },
    "incident.reported": {
        "template_id": "incident_notification",
        "channel": "push",
        "priority": "high",
        "extract_data": lambda event: {
            "incident_id": event.get("incident_id", ""),
            "incident_type": event.get("incident_type", ""),
            "trip_id": event.get("trip_id", ""),
            "status": event.get("status", "")
        }
    },
    "otp.requested": {
        "template_id": "otp_email",
        "channel": "email",
        "priority": "high",
        "extract_data": lambda event: {
            "code": event.get("code", ""),
            "expires_in": event.get("expires_in", "5")
        }
    }
}


def get_template_mapping(event_type: str) -> Optional[Dict[str, Any]]:
    """
    Get template mapping configuration for an event type.
    
    Args:
        event_type: Event type (e.g., "user.created")
    
    Returns:
        Optional[Dict]: Template mapping configuration or None if not found
        
    Requirements: 4.2, 4.3
    """
    return EVENT_TEMPLATE_MAPPING.get(event_type)


def extract_event_data(event: Dict[str, Any], mapping: Dict[str, Any]) -> Dict[str, Any]:
    """
    Extract relevant data from event for template rendering.
    
    Args:
        event: Event data dictionary
        mapping: Template mapping configuration
    
    Returns:
        Dict: Extracted data for template rendering
        
    Requirements: 4.2, 4.3
    """
    try:
        extract_fn = mapping.get("extract_data")
        if extract_fn and callable(extract_fn):
            return extract_fn(event)
        return {}
    except Exception as exc:
        logger.error(
            "event_data_extraction_failed",
            event_type=event.get("type"),
            error=str(exc)
        )
        return {}


async def queue_notification_from_event(
    event_type: str,
    event_data: Dict[str, Any],
    user_id: str,
    recipient: Optional[str] = None
) -> bool:
    """
    Queue notification task based on event type and data.
    
    Args:
        event_type: Event type (e.g., "user.created")
        event_data: Event data dictionary
        user_id: User ID to send notification to
        recipient: Optional email recipient (for email notifications)
    
    Returns:
        bool: True if notification was queued successfully
        
    Requirements: 4.2, 4.3, 4.4
    """
    # Get template mapping for event type
    mapping = get_template_mapping(event_type)
    if not mapping:
        logger.warning(
            "no_template_mapping_for_event",
            event_type=event_type,
            user_id=user_id
        )
        return False
    
    # Extract data for template rendering
    template_data = extract_event_data(event_data, mapping)
    
    # Generate notification ID
    notification_id = str(uuid4())
    
    # Get routing configuration
    priority = mapping.get("priority", "default")
    channel = mapping.get("channel")
    template_id = mapping.get("template_id")
    
    logger.info(
        "queueing_notification_from_event",
        event_type=event_type,
        user_id=user_id,
        channel=channel,
        template_id=template_id,
        priority=priority,
        notification_id=notification_id
    )
    
    try:
        # Queue appropriate notification task based on channel
        if channel == "email":
            from app.tasks.email_tasks import send_email_task
            
            # Get recipient email from event data or parameter
            email_recipient = recipient or event_data.get("email")
            if not email_recipient:
                logger.error(
                    "missing_email_recipient",
                    event_type=event_type,
                    user_id=user_id
                )
                return False
            
            # Get queue routing
            routing = route_task_by_priority("send_email_task", priority)
            
            # Queue email task
            send_email_task.apply_async(
                kwargs={
                    "notification_id": notification_id,
                    "user_id": user_id,
                    "recipient": email_recipient,
                    "template_id": template_id,
                    "data": template_data
                },
                queue=routing["queue"],
                priority=routing["priority"]
            )
            
            logger.info(
                "email_notification_queued",
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                queue=routing["queue"]
            )
            
        elif channel == "push":
            from app.tasks.push_tasks import send_push_task
            
            # Get queue routing
            routing = route_task_by_priority("send_push_task", priority)
            
            # Queue push task
            send_push_task.apply_async(
                kwargs={
                    "notification_id": notification_id,
                    "user_id": user_id,
                    "template_id": template_id,
                    "data": template_data
                },
                queue=routing["queue"],
                priority=routing["priority"]
            )
            
            logger.info(
                "push_notification_queued",
                notification_id=notification_id,
                user_id=user_id,
                template_id=template_id,
                queue=routing["queue"]
            )
        
        else:
            logger.error(
                "unsupported_notification_channel",
                event_type=event_type,
                channel=channel
            )
            return False
        
        # Check if we should also send push notification (for trip.ended)
        if mapping.get("send_push") and channel == "email":
            from app.tasks.push_tasks import send_push_task
            
            push_template_id = mapping.get("push_template_id")
            if push_template_id:
                push_notification_id = str(uuid4())
                routing = route_task_by_priority("send_push_task", priority)
                
                send_push_task.apply_async(
                    kwargs={
                        "notification_id": push_notification_id,
                        "user_id": user_id,
                        "template_id": push_template_id,
                        "data": template_data
                    },
                    queue=routing["queue"],
                    priority=routing["priority"]
                )
                
                logger.info(
                    "additional_push_notification_queued",
                    notification_id=push_notification_id,
                    user_id=user_id,
                    template_id=push_template_id
                )
        
        return True
        
    except Exception as exc:
        logger.error(
            "failed_to_queue_notification",
            event_type=event_type,
            user_id=user_id,
            error=str(exc),
            error_type=type(exc).__name__
        )
        return False


async def process_event(
    event_id: str,
    event_data: Dict[str, Any],
    redis_client
) -> bool:
    """
    Process a single event from Redis Stream.
    
    Args:
        event_id: Redis Stream event ID
        event_data: Event data dictionary
        redis_client: Redis client instance
    
    Returns:
        bool: True if event was processed successfully
        
    Requirements: 4.1, 4.2, 4.3, 4.4
    """
    event_type = event_data.get("type") or event_data.get("event_type")
    user_id = event_data.get("user_id")
    
    if not event_type:
        logger.error(
            "event_missing_type",
            event_id=event_id,
            event_data=event_data
        )
        return False
    
    if not user_id:
        logger.error(
            "event_missing_user_id",
            event_id=event_id,
            event_type=event_type
        )
        return False
    
    logger.info(
        "processing_event",
        event_id=event_id,
        event_type=event_type,
        user_id=user_id
    )
    
    try:
        # Check if this is an OTP request - apply rate limiting
        if event_type == "otp.requested":
            from app.services.rate_limiter_service import RateLimiterService
            from uuid import UUID
            
            rate_limiter = RateLimiterService(redis_client)
            rate_limit_result = await rate_limiter.check_otp_rate_limit(UUID(user_id))
            
            if not rate_limit_result.allowed:
                logger.warning(
                    "otp_rate_limit_exceeded_for_event",
                    event_id=event_id,
                    user_id=user_id,
                    retry_after=rate_limit_result.retry_after
                )
                # Still acknowledge the event, but don't send notification
                return True
        
        # Queue notification based on event type
        recipient = event_data.get("email") or event_data.get("recipient")
        success = await queue_notification_from_event(
            event_type=event_type,
            event_data=event_data,
            user_id=user_id,
            recipient=recipient
        )
        
        if success:
            logger.info(
                "event_processed_successfully",
                event_id=event_id,
                event_type=event_type,
                user_id=user_id
            )
        else:
            logger.warning(
                "event_processing_failed",
                event_id=event_id,
                event_type=event_type,
                user_id=user_id
            )
        
        return True  # Always return True to acknowledge the event
        
    except Exception as exc:
        logger.error(
            "event_processing_exception",
            event_id=event_id,
            event_type=event_type,
            user_id=user_id,
            error=str(exc),
            error_type=type(exc).__name__
        )
        # Return True to acknowledge the event and prevent reprocessing
        return True


@celery_app.task(
    name="app.tasks.event_consumer_tasks.consume_redis_stream",
    bind=False
)
def consume_redis_stream() -> Dict[str, Any]:
    """
    Consume events from Redis Stream and queue notification tasks.
    
    This task:
    - Subscribes to platform.events stream with consumer group "notifications-service"
    - Reads events in batches (count=10, block=5000ms)
    - Maps event types to notification templates
    - Queues appropriate notification tasks
    - Acknowledges processed events with XACK
    
    This task should be run continuously by a dedicated Celery worker or
    scheduled frequently via Celery Beat.
    
    Returns:
        Dict: Processing statistics
        
    Requirements: 4.1, 4.2, 4.3, 4.4, 4.5
    """
    async def consume_events_async():
        redis_client = await get_redis_client()
        
        stream_name = settings.redis_stream_name
        consumer_group = settings.redis_consumer_group
        consumer_name = f"worker-{uuid4().hex[:8]}"
        
        logger.info(
            "starting_event_consumption",
            stream=stream_name,
            consumer_group=consumer_group,
            consumer_name=consumer_name
        )
        
        stats = {
            "events_read": 0,
            "events_processed": 0,
            "events_failed": 0,
            "events_acknowledged": 0
        }
        
        try:
            # Ensure consumer group exists
            try:
                await redis_client.xgroup_create(
                    name=stream_name,
                    groupname=consumer_group,
                    id='0',
                    mkstream=True
                )
                logger.info(
                    "consumer_group_created",
                    stream=stream_name,
                    consumer_group=consumer_group
                )
            except Exception as exc:
                # Group might already exist, which is fine
                if "BUSYGROUP" not in str(exc):
                    logger.warning(
                        "consumer_group_creation_warning",
                        error=str(exc)
                    )
            
            # Read events from stream
            events = await redis_client.xreadgroup(
                groupname=consumer_group,
                consumername=consumer_name,
                streams={stream_name: '>'},
                count=10,
                block=5000
            )
            
            if not events:
                logger.debug("no_events_available")
                return stats
            
            # Process events
            for stream, event_list in events:
                for event_id, event_data in event_list:
                    stats["events_read"] += 1
                    
                    logger.debug(
                        "event_received",
                        event_id=event_id,
                        event_type=event_data.get("type") or event_data.get("event_type")
                    )
                    
                    # Process event
                    success = await process_event(event_id, event_data, redis_client)
                    
                    if success:
                        stats["events_processed"] += 1
                    else:
                        stats["events_failed"] += 1
                    
                    # Always acknowledge the event to prevent reprocessing
                    try:
                        await redis_client.xack(stream_name, consumer_group, event_id)
                        stats["events_acknowledged"] += 1
                        
                        logger.debug(
                            "event_acknowledged",
                            event_id=event_id
                        )
                    except Exception as ack_exc:
                        logger.error(
                            "event_acknowledgment_failed",
                            event_id=event_id,
                            error=str(ack_exc)
                        )
            
            logger.info(
                "event_consumption_completed",
                stats=stats
            )
            
            return stats
            
        except Exception as exc:
            logger.error(
                "event_consumption_failed",
                error=str(exc),
                error_type=type(exc).__name__,
                stats=stats
            )
            return stats
    
    # Run async function
    return asyncio.run(consume_events_async())
