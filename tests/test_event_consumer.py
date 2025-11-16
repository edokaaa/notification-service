"""Integration tests for Redis Stream event consumption."""

import pytest
import pytest_asyncio
from uuid import uuid4
from unittest.mock import patch, AsyncMock, MagicMock
from datetime import datetime, timezone

from app.tasks.event_consumer_tasks import (
    consume_redis_stream,
    get_template_mapping,
    extract_event_data,
    queue_notification_from_event,
    process_event,
    EVENT_TEMPLATE_MAPPING
)
from app.config import settings


class TestEventTemplateMapping:
    """Test event-to-template mapping configuration."""
    
    def test_get_template_mapping_user_created(self):
        """Test mapping for user.created event."""
        mapping = get_template_mapping("user.created")
        
        assert mapping is not None
        assert mapping["template_id"] == "welcome_email"
        assert mapping["channel"] == "email"
        assert mapping["priority"] == "default"
        assert "extract_data" in mapping
    
    def test_get_template_mapping_trip_ended(self):
        """Test mapping for trip.ended event."""
        mapping = get_template_mapping("trip.ended")
        
        assert mapping is not None
        assert mapping["template_id"] == "trip_summary"
        assert mapping["channel"] == "email"
        assert mapping["priority"] == "default"
        assert mapping.get("send_push") is True
        assert mapping.get("push_template_id") == "trip_completed_push"
    
    def test_get_template_mapping_otp_requested(self):
        """Test mapping for otp.requested event."""
        mapping = get_template_mapping("otp.requested")
        
        assert mapping is not None
        assert mapping["template_id"] == "otp_email"
        assert mapping["channel"] == "email"
        assert mapping["priority"] == "high"
    
    def test_get_template_mapping_unknown_event(self):
        """Test mapping for unknown event type."""
        mapping = get_template_mapping("unknown.event")
        
        assert mapping is None
    
    def test_extract_event_data_user_created(self):
        """Test data extraction for user.created event."""
        event = {
            "type": "user.created",
            "user_id": str(uuid4()),
            "name": "John Doe",
            "email": "john@example.com"
        }
        
        mapping = get_template_mapping("user.created")
        data = extract_event_data(event, mapping)
        
        assert data["name"] == "John Doe"
        assert data["email"] == "john@example.com"
    
    def test_extract_event_data_trip_ended(self):
        """Test data extraction for trip.ended event."""
        event = {
            "type": "trip.ended",
            "user_id": str(uuid4()),
            "trip_id": "trip-123",
            "fare": "25.50",
            "distance": "10.5",
            "duration": "25",
            "pickup_location": "123 Main St",
            "dropoff_location": "456 Oak Ave"
        }
        
        mapping = get_template_mapping("trip.ended")
        data = extract_event_data(event, mapping)
        
        assert data["trip_id"] == "trip-123"
        assert data["fare"] == "25.50"
        assert data["distance"] == "10.5"
        assert data["duration"] == "25"
        assert data["pickup_location"] == "123 Main St"
        assert data["dropoff_location"] == "456 Oak Ave"
    
    def test_extract_event_data_missing_fields(self):
        """Test data extraction with missing fields."""
        event = {
            "type": "user.created",
            "user_id": str(uuid4())
            # Missing name and email
        }
        
        mapping = get_template_mapping("user.created")
        data = extract_event_data(event, mapping)
        
        # Should return empty strings for missing fields
        assert data["name"] == ""
        assert data["email"] == ""


class TestQueueNotificationFromEvent:
    """Test queueing notifications from events."""
    
    @pytest.mark.asyncio
    async def test_queue_email_notification(self):
        """Test queueing email notification from event."""
        # Import the module to patch
        import app.tasks.event_consumer_tasks as event_consumer
        
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task:
            user_id = str(uuid4())
            event_data = {
                "type": "user.created",
                "user_id": user_id,
                "name": "John Doe",
                "email": "john@example.com"
            }
            
            # Mock apply_async
            mock_email_task.apply_async = MagicMock()
            
            success = await queue_notification_from_event(
                event_type="user.created",
                event_data=event_data,
                user_id=user_id,
                recipient="john@example.com"
            )
            
            assert success is True
            assert mock_email_task.apply_async.called
            
            # Verify task was called with correct arguments
            call_kwargs = mock_email_task.apply_async.call_args
            assert call_kwargs[1]["kwargs"]["user_id"] == user_id
            assert call_kwargs[1]["kwargs"]["recipient"] == "john@example.com"
            assert call_kwargs[1]["kwargs"]["template_id"] == "welcome_email"
            assert call_kwargs[1]["queue"] == "notifications.default"
    
    @pytest.mark.asyncio
    async def test_queue_push_notification(self):
        """Test queueing push notification from event."""
        # Import the module to patch
        import app.tasks.event_consumer_tasks as event_consumer
        
        with patch.object(event_consumer, "send_push_task", create=True) as mock_push_task:
            user_id = str(uuid4())
            event_data = {
                "type": "dispatch.offered",
                "user_id": user_id,
                "booking_id": "booking-123",
                "pickup_location": "123 Main St",
                "estimated_earnings": "50.00"
            }
            
            # Mock apply_async
            mock_push_task.apply_async = MagicMock()
            
            success = await queue_notification_from_event(
                event_type="dispatch.offered",
                event_data=event_data,
                user_id=user_id
            )
            
            assert success is True
            assert mock_push_task.apply_async.called
            
            # Verify task was called with correct arguments
            call_kwargs = mock_push_task.apply_async.call_args
            assert call_kwargs[1]["kwargs"]["user_id"] == user_id
            assert call_kwargs[1]["kwargs"]["template_id"] == "dispatch_offer"
            assert call_kwargs[1]["queue"] == "notifications.high"
    
    @pytest.mark.asyncio
    async def test_queue_both_email_and_push(self):
        """Test queueing both email and push for trip.ended event."""
        # Import the module to patch
        import app.tasks.event_consumer_tasks as event_consumer
        
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task, \
             patch.object(event_consumer, "send_push_task", create=True) as mock_push_task:
            user_id = str(uuid4())
            event_data = {
                "type": "trip.ended",
                "user_id": user_id,
                "email": "john@example.com",
                "trip_id": "trip-123",
                "fare": "25.50",
                "distance": "10.5",
                "duration": "25",
                "pickup_location": "123 Main St",
                "dropoff_location": "456 Oak Ave"
            }
            
            # Mock apply_async
            mock_email_task.apply_async = MagicMock()
            mock_push_task.apply_async = MagicMock()
            
            success = await queue_notification_from_event(
                event_type="trip.ended",
                event_data=event_data,
                user_id=user_id,
                recipient="john@example.com"
            )
            
            assert success is True
            assert mock_email_task.apply_async.called
            assert mock_push_task.apply_async.called
            
            # Verify email task
            email_call_kwargs = mock_email_task.apply_async.call_args
            assert email_call_kwargs[1]["kwargs"]["template_id"] == "trip_summary"
            
            # Verify push task
            push_call_kwargs = mock_push_task.apply_async.call_args
            assert push_call_kwargs[1]["kwargs"]["template_id"] == "trip_completed_push"
    
    @pytest.mark.asyncio
    async def test_queue_notification_unknown_event(self):
        """Test queueing notification for unknown event type."""
        user_id = str(uuid4())
        event_data = {
            "type": "unknown.event",
            "user_id": user_id
        }
        
        success = await queue_notification_from_event(
            event_type="unknown.event",
            event_data=event_data,
            user_id=user_id
        )
        
        assert success is False
    
    @pytest.mark.asyncio
    async def test_queue_email_notification_missing_recipient(self):
        """Test queueing email notification without recipient."""
        user_id = str(uuid4())
        event_data = {
            "type": "user.created",
            "user_id": user_id,
            "name": "John Doe"
            # Missing email
        }
        
        success = await queue_notification_from_event(
            event_type="user.created",
            event_data=event_data,
            user_id=user_id
            # No recipient parameter
        )
        
        assert success is False


@pytest.mark.asyncio
class TestProcessEvent:
    """Test event processing logic."""
    
    @patch("app.tasks.event_consumer_tasks.queue_notification_from_event")
    async def test_process_event_success(self, mock_queue):
        """Test successful event processing."""
        mock_redis = AsyncMock()
        event_id = "1234567890-0"
        event_data = {
            "type": "user.created",
            "user_id": str(uuid4()),
            "name": "John Doe",
            "email": "john@example.com"
        }
        
        mock_queue.return_value = True
        
        success = await process_event(event_id, event_data, mock_redis)
        
        assert success is True
        assert mock_queue.called
    
    async def test_process_event_missing_type(self):
        """Test processing event without type field."""
        mock_redis = AsyncMock()
        event_id = "1234567890-0"
        event_data = {
            "user_id": str(uuid4()),
            "name": "John Doe"
            # Missing type
        }
        
        success = await process_event(event_id, event_data, mock_redis)
        
        assert success is False
    
    async def test_process_event_missing_user_id(self):
        """Test processing event without user_id field."""
        mock_redis = AsyncMock()
        event_id = "1234567890-0"
        event_data = {
            "type": "user.created",
            "name": "John Doe"
            # Missing user_id
        }
        
        success = await process_event(event_id, event_data, mock_redis)
        
        assert success is False
    
    @patch("app.tasks.event_consumer_tasks.queue_notification_from_event")
    @patch("app.services.rate_limiter_service.RateLimiterService.check_otp_rate_limit")
    async def test_process_otp_event_with_rate_limit(
        self, mock_rate_limit, mock_queue
    ):
        """Test processing OTP event with rate limiting."""
        from app.services.rate_limiter_service import RateLimitResult
        
        mock_redis = AsyncMock()
        event_id = "1234567890-0"
        user_id = str(uuid4())
        event_data = {
            "type": "otp.requested",
            "user_id": user_id,
            "email": "john@example.com",
            "code": "123456"
        }
        
        # Mock rate limit exceeded
        mock_rate_limit.return_value = RateLimitResult(
            allowed=False,
            retry_after=600,
            current_count=4,
            limit=3
        )
        
        success = await process_event(event_id, event_data, mock_redis)
        
        # Should still return True (acknowledge event)
        assert success is True
        # But should not queue notification
        assert not mock_queue.called


class TestConsumeRedisStream:
    """Test Redis Stream consumption."""
    
    def test_consume_events_with_acknowledgment(self):
        """Test event acknowledgment after processing."""
        # Import the module to patch
        import app.tasks.event_consumer_tasks as event_consumer
        
        with patch.object(event_consumer, "get_redis_client") as mock_get_redis, \
             patch.object(event_consumer, "send_email_task", create=True) as mock_email_task:
            mock_redis = AsyncMock()
            mock_get_redis.return_value = mock_redis
            
            # Mock consumer group creation
            mock_redis.xgroup_create = AsyncMock()
            
            # Mock event reading
            user_id = str(uuid4())
            mock_redis.xreadgroup = AsyncMock(return_value=[
                (
                    settings.redis_stream_name,
                    [
                        (
                            "1234567890-0",
                            {
                                "type": "user.created",
                                "user_id": user_id,
                                "name": "John Doe",
                                "email": "john@example.com"
                            }
                        )
                    ]
                )
            ])
            
            # Mock acknowledgment
            mock_redis.xack = AsyncMock()
            
            # Mock task queueing
            mock_email_task.apply_async = MagicMock()
            
            # Run consumer
            stats = consume_redis_stream()
            
            # Verify acknowledgment was called
            assert mock_redis.xack.called
            assert stats["events_acknowledged"] == 1
    
    @patch("app.tasks.event_consumer_tasks.get_redis_client")
    def test_consume_events_no_events_available(self, mock_get_redis):
        """Test consuming when no events are available."""
        mock_redis = AsyncMock()
        mock_get_redis.return_value = mock_redis
        
        # Mock consumer group creation
        mock_redis.xgroup_create = AsyncMock()
        
        # Mock empty event reading
        mock_redis.xreadgroup = AsyncMock(return_value=[])
        
        # Run consumer
        stats = consume_redis_stream()
        
        # Verify stats
        assert stats["events_read"] == 0
        assert stats["events_processed"] == 0
        assert stats["events_acknowledged"] == 0
    
    @patch("app.tasks.event_consumer_tasks.get_redis_client")
    def test_consume_events_creates_consumer_group(self, mock_get_redis):
        """Test consumer group creation on first run."""
        mock_redis = AsyncMock()
        mock_get_redis.return_value = mock_redis
        
        # Mock consumer group creation
        mock_redis.xgroup_create = AsyncMock()
        
        # Mock empty event reading
        mock_redis.xreadgroup = AsyncMock(return_value=[])
        
        # Run consumer
        consume_redis_stream()
        
        # Verify consumer group was created
        assert mock_redis.xgroup_create.called
        call_args = mock_redis.xgroup_create.call_args
        assert call_args[1]["name"] == settings.redis_stream_name
        assert call_args[1]["groupname"] == settings.redis_consumer_group


@pytest.mark.asyncio
class TestEventConsumptionIntegration:
    """Integration tests for Redis Stream event consumption with real Redis."""
    
    async def test_consume_user_created_event_integration(self, redis_test_client):
        """
        Integration test: Consume user.created event from real Redis Stream.
        
        Tests:
        - Publishing event to Redis Stream
        - Consumer group creation
        - Event consumption and processing
        - Event acknowledgment
        
        Requirements: 4.1, 4.2, 4.3, 4.4
        """
        # Import the module to patch task queueing
        import app.tasks.event_consumer_tasks as event_consumer
        
        # Setup: Create test stream and event
        stream_name = settings.redis_stream_name
        consumer_group = settings.redis_consumer_group
        
        # Clean up any existing stream/group
        try:
            await redis_test_client.delete(stream_name)
        except Exception:
            pass
        
        # Publish user.created event to stream
        user_id = str(uuid4())
        event_data = {
            "type": "user.created",
            "user_id": user_id,
            "name": "John Doe",
            "email": "john@example.com"
        }
        
        event_id = await redis_test_client.xadd(stream_name, event_data)
        
        # Verify event was added
        stream_length = await redis_test_client.xlen(stream_name)
        assert stream_length == 1
        
        # Mock task queueing to prevent actual Celery task execution
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task, \
             patch.object(event_consumer, "get_redis_client") as mock_get_redis:
            mock_email_task.apply_async = MagicMock()
            mock_get_redis.return_value = redis_test_client
            
            # Execute: Run consumer
            stats = consume_redis_stream()
            
            # Assert: Event was consumed
            assert stats["events_read"] == 1
            assert stats["events_processed"] == 1
            assert stats["events_acknowledged"] == 1
            assert stats["events_failed"] == 0
            
            # Assert: Email task was queued
            assert mock_email_task.apply_async.called
            call_kwargs = mock_email_task.apply_async.call_args[1]
            assert call_kwargs["kwargs"]["user_id"] == user_id
            assert call_kwargs["kwargs"]["recipient"] == "john@example.com"
            assert call_kwargs["kwargs"]["template_id"] == "welcome_email"
            assert call_kwargs["kwargs"]["data"]["name"] == "John Doe"
            assert call_kwargs["kwargs"]["data"]["email"] == "john@example.com"
            assert call_kwargs["queue"] == "notifications.default"
        
        # Verify event was acknowledged (pending entries should be 0)
        pending_info = await redis_test_client.xpending(stream_name, consumer_group)
        assert pending_info["pending"] == 0
    
    async def test_event_to_template_mapping_integration(self, redis_test_client):
        """
        Integration test: Verify event-to-template mapping with multiple event types.
        
        Tests:
        - Different event types map to correct templates
        - Correct channels are selected (email vs push)
        - Priority routing works correctly
        
        Requirements: 4.2, 4.3
        """
        import app.tasks.event_consumer_tasks as event_consumer
        
        stream_name = settings.redis_stream_name
        
        # Clean up stream
        try:
            await redis_test_client.delete(stream_name)
        except Exception:
            pass
        
        # Test cases: event_type -> expected template_id, channel, priority
        test_events = [
            {
                "type": "user.created",
                "user_id": str(uuid4()),
                "name": "John Doe",
                "email": "john@example.com",
                "expected_template": "welcome_email",
                "expected_channel": "email",
                "expected_priority": "default",
                "expected_queue": "notifications.default"
            },
            {
                "type": "dispatch.offered",
                "user_id": str(uuid4()),
                "booking_id": "booking-123",
                "pickup_location": "123 Main St",
                "estimated_earnings": "50.00",
                "expected_template": "dispatch_offer",
                "expected_channel": "push",
                "expected_priority": "high",
                "expected_queue": "notifications.high"
            },
            {
                "type": "otp.requested",
                "user_id": str(uuid4()),
                "email": "test@example.com",
                "code": "123456",
                "expected_template": "otp_email",
                "expected_channel": "email",
                "expected_priority": "high",
                "expected_queue": "notifications.high"
            }
        ]
        
        # Add all events to stream
        for event in test_events:
            event_copy = {k: v for k, v in event.items() if not k.startswith("expected_")}
            await redis_test_client.xadd(stream_name, event_copy)
        
        # Mock task queueing
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task, \
             patch.object(event_consumer, "send_push_task", create=True) as mock_push_task, \
             patch.object(event_consumer, "get_redis_client") as mock_get_redis:
            mock_email_task.apply_async = MagicMock()
            mock_push_task.apply_async = MagicMock()
            mock_get_redis.return_value = redis_test_client
            
            # Execute: Run consumer
            stats = consume_redis_stream()
            
            # Assert: All events were processed
            assert stats["events_read"] == 3
            assert stats["events_processed"] == 3
            assert stats["events_acknowledged"] == 3
            
            # Verify email tasks (user.created and otp.requested)
            assert mock_email_task.apply_async.call_count == 2
            
            # Verify push task (dispatch.offered)
            assert mock_push_task.apply_async.call_count == 1
            
            # Verify specific mappings
            email_calls = mock_email_task.apply_async.call_args_list
            push_calls = mock_push_task.apply_async.call_args_list
            
            # Check user.created mapping
            user_created_call = [c for c in email_calls 
                                if c[1]["kwargs"]["template_id"] == "welcome_email"][0]
            assert user_created_call[1]["queue"] == "notifications.default"
            
            # Check otp.requested mapping
            otp_call = [c for c in email_calls 
                       if c[1]["kwargs"]["template_id"] == "otp_email"][0]
            assert otp_call[1]["queue"] == "notifications.high"
            
            # Check dispatch.offered mapping
            dispatch_call = push_calls[0]
            assert dispatch_call[1]["kwargs"]["template_id"] == "dispatch_offer"
            assert dispatch_call[1]["queue"] == "notifications.high"
    
    async def test_event_acknowledgment_integration(self, redis_test_client):
        """
        Integration test: Verify events are properly acknowledged after processing.
        
        Tests:
        - Events are acknowledged even if processing fails
        - Acknowledged events are not reprocessed
        - Consumer group tracks pending messages correctly
        
        Requirements: 4.4, 4.5
        """
        import app.tasks.event_consumer_tasks as event_consumer
        
        stream_name = settings.redis_stream_name
        consumer_group = settings.redis_consumer_group
        
        # Clean up stream
        try:
            await redis_test_client.delete(stream_name)
        except Exception:
            pass
        
        # Add multiple events
        user_id = str(uuid4())
        event_ids = []
        for i in range(3):
            event_data = {
                "type": "user.created",
                "user_id": user_id,
                "name": f"User {i}",
                "email": f"user{i}@example.com"
            }
            event_id = await redis_test_client.xadd(stream_name, event_data)
            event_ids.append(event_id)
        
        # Verify events were added
        stream_length = await redis_test_client.xlen(stream_name)
        assert stream_length == 3
        
        # Mock task queueing
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task, \
             patch.object(event_consumer, "get_redis_client") as mock_get_redis:
            mock_email_task.apply_async = MagicMock()
            mock_get_redis.return_value = redis_test_client
            
            # Execute: Run consumer first time
            stats = consume_redis_stream()
            
            # Assert: All events were processed and acknowledged
            assert stats["events_read"] == 3
            assert stats["events_processed"] == 3
            assert stats["events_acknowledged"] == 3
            
            # Verify no pending messages in consumer group
            pending_info = await redis_test_client.xpending(stream_name, consumer_group)
            assert pending_info["pending"] == 0
            
            # Reset mock
            mock_email_task.apply_async.reset_mock()
            
            # Execute: Run consumer second time
            stats2 = consume_redis_stream()
            
            # Assert: No events were reprocessed (already acknowledged)
            assert stats2["events_read"] == 0
            assert stats2["events_processed"] == 0
            assert mock_email_task.apply_async.call_count == 0
    
    async def test_consume_trip_ended_event_with_dual_notifications(self, redis_test_client):
        """
        Integration test: Verify trip.ended event triggers both email and push.
        
        Tests:
        - Single event can trigger multiple notifications
        - Both email and push tasks are queued
        - Data is correctly extracted for both channels
        
        Requirements: 4.2, 4.3
        """
        import app.tasks.event_consumer_tasks as event_consumer
        
        stream_name = settings.redis_stream_name
        
        # Clean up stream
        try:
            await redis_test_client.delete(stream_name)
        except Exception:
            pass
        
        # Add trip.ended event
        user_id = str(uuid4())
        event_data = {
            "type": "trip.ended",
            "user_id": user_id,
            "email": "rider@example.com",
            "trip_id": "trip-123",
            "fare": "25.50",
            "distance": "10.5",
            "duration": "25",
            "pickup_location": "123 Main St",
            "dropoff_location": "456 Oak Ave"
        }
        
        await redis_test_client.xadd(stream_name, event_data)
        
        # Mock task queueing
        with patch.object(event_consumer, "send_email_task", create=True) as mock_email_task, \
             patch.object(event_consumer, "send_push_task", create=True) as mock_push_task, \
             patch.object(event_consumer, "get_redis_client") as mock_get_redis:
            mock_email_task.apply_async = MagicMock()
            mock_push_task.apply_async = MagicMock()
            mock_get_redis.return_value = redis_test_client
            
            # Execute: Run consumer
            stats = consume_redis_stream()
            
            # Assert: Event was processed
            assert stats["events_read"] == 1
            assert stats["events_processed"] == 1
            assert stats["events_acknowledged"] == 1
            
            # Assert: Both email and push tasks were queued
            assert mock_email_task.apply_async.call_count == 1
            assert mock_push_task.apply_async.call_count == 1
            
            # Verify email task
            email_call = mock_email_task.apply_async.call_args
            assert email_call[1]["kwargs"]["template_id"] == "trip_summary"
            assert email_call[1]["kwargs"]["recipient"] == "rider@example.com"
            assert email_call[1]["kwargs"]["data"]["trip_id"] == "trip-123"
            assert email_call[1]["kwargs"]["data"]["fare"] == "25.50"
            
            # Verify push task
            push_call = mock_push_task.apply_async.call_args
            assert push_call[1]["kwargs"]["template_id"] == "trip_completed_push"
            assert push_call[1]["kwargs"]["user_id"] == user_id
            assert push_call[1]["kwargs"]["data"]["trip_id"] == "trip-123"
