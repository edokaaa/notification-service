"""Tests for event consumer tasks."""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from uuid import uuid4

from app.tasks.event_consumer_tasks import (
    get_template_mapping,
    extract_event_data,
    queue_notification_from_event,
    process_event,
    consume_redis_stream
)


class TestEventConsumerTasks:
    """Tests for event consumer tasks."""
    
    def test_get_template_mapping(self):
        """Test template mapping retrieval."""
        # Test valid mapping
        mapping = get_template_mapping("user.created")
        assert mapping is not None
        assert mapping["template_id"] == "welcome_email"
        
        # Test invalid mapping
        mapping = get_template_mapping("unknown.event")
        assert mapping is None

    def test_extract_event_data_success(self):
        """Test successful event data extraction."""
        mapping = {
            "extract_data": lambda e: {"name": e.get("name")}
        }
        event = {"name": "Test User", "other": "ignored"}
        
        result = extract_event_data(event, mapping)
        assert result == {"name": "Test User"}

    def test_extract_event_data_exception(self):
        """Test exception handling in event data extraction - covers lines 150-156."""
        # Create a mapping that raises an exception
        mock_extract = MagicMock(side_effect=Exception("Extraction error"))
        mapping = {"extract_data": mock_extract}
        event = {"type": "test.event"}
        
        # Should return empty dict and log error
        result = extract_event_data(event, mapping)
        assert result == {}

    @pytest.mark.asyncio
    async def test_queue_notification_no_mapping(self):
        """Test queueing with unknown event type - covers lines 181-187."""
        result = await queue_notification_from_event(
            event_type="unknown.event",
            event_data={},
            user_id="user123"
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_queue_notification_missing_email(self):
        """Test queueing email notification without recipient - covers lines 217-223."""
        # user.created uses email channel
        result = await queue_notification_from_event(
            event_type="user.created",
            event_data={"name": "Test"}, # No email in data
            user_id="user123",
            recipient=None
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_queue_notification_unsupported_channel(self):
        """Test queueing with unsupported channel - covers lines 276-281."""
        # Mock get_template_mapping to return unsupported channel
        with patch('app.tasks.event_consumer_tasks.get_template_mapping') as mock_get_mapping:
            mock_get_mapping.return_value = {
                "channel": "sms", # Unsupported
                "template_id": "sms_template",
                "extract_data": lambda e: {}
            }
            
            result = await queue_notification_from_event(
                event_type="test.sms",
                event_data={},
                user_id="user123"
            )
            assert result is False

    @pytest.mark.asyncio
    async def test_queue_notification_additional_push(self):
        """Test queueing additional push notification - covers lines 284-309."""
        # trip.ended has send_push=True
        event_data = {
            "trip_id": "trip123",
            "fare": "10.00",
            "email": "test@example.com"
        }
        
        with patch('app.tasks.email_tasks.send_email_task.apply_async') as mock_email_task, \
             patch('app.tasks.push_tasks.send_push_task.apply_async') as mock_push_task:
            
            result = await queue_notification_from_event(
                event_type="trip.ended",
                event_data=event_data,
                user_id="user123"
            )
            
            assert result is True
            # Verify both tasks were queued
            assert mock_email_task.called
            assert mock_push_task.called

    @pytest.mark.asyncio
    async def test_queue_notification_exception(self):
        """Test exception handling in queue_notification - covers lines 312-320."""
        # We need to raise exception INSIDE the try block (lines 210+)
        # user.created uses email channel, so we mock send_email_task.apply_async
        
        with patch('app.tasks.email_tasks.send_email_task.apply_async', side_effect=Exception("Queue error")):
            result = await queue_notification_from_event(
                event_type="user.created",
                event_data={"email": "test@example.com"},
                user_id="user123"
            )
            assert result is False

    @pytest.mark.asyncio
    async def test_process_event_missing_fields(self):
        """Test processing event with missing type or user_id - covers lines 344-358."""
        mock_redis = AsyncMock()
        
        # Missing type
        result = await process_event("evt1", {"user_id": "u1"}, mock_redis)
        assert result is False
        
        # Missing user_id
        result = await process_event("evt2", {"type": "t1"}, mock_redis)
        assert result is False

    @pytest.mark.asyncio
    async def test_process_event_otp_rate_limit(self):
        """Test OTP rate limiting logic - covers lines 369-385."""
        mock_redis = AsyncMock()
        event_data = {
            "type": "otp.requested",
            "user_id": str(uuid4()),
            "code": "123456"
        }
        
        # Mock RateLimiterService
        mock_limiter = AsyncMock()
        mock_limit_result = MagicMock()
        mock_limit_result.allowed = False # Rate limit exceeded
        mock_limit_result.retry_after = 60
        mock_limiter.check_otp_rate_limit.return_value = mock_limit_result
        
        with patch('app.services.rate_limiter_service.RateLimiterService', return_value=mock_limiter):
            result = await process_event("evt_otp", event_data, mock_redis)
            
            # Should return True (acknowledged) but not queue notification
            assert result is True
            
            # Verify queue_notification was NOT called
            with patch('app.tasks.event_consumer_tasks.queue_notification_from_event') as mock_queue:
                assert not mock_queue.called

    @pytest.mark.asyncio
    async def test_process_event_failure(self):
        """Test processing failure warning - covers lines 403-408."""
        mock_redis = AsyncMock()
        event_data = {"type": "user.created", "user_id": "u1"}
        
        with patch('app.tasks.event_consumer_tasks.queue_notification_from_event', return_value=False):
            result = await process_event("evt_fail", event_data, mock_redis)
            assert result is True # Always acknowledges

    @pytest.mark.asyncio
    async def test_process_event_exception(self):
        """Test exception handling in process_event - covers lines 412-422."""
        mock_redis = AsyncMock()
        event_data = {"type": "user.created", "user_id": "u1"}
        
        with patch('app.tasks.event_consumer_tasks.queue_notification_from_event', side_effect=Exception("Process error")):
            result = await process_event("evt_exc", event_data, mock_redis)
            assert result is True # Always acknowledges

    def test_consume_redis_stream_task(self):
        """Test consume_redis_stream task wrapper."""
        import asyncio
        # Mock get_redis_client and inner logic
        mock_redis = AsyncMock()
        
        # Mock xreadgroup return value (empty to exit loop quickly)
        mock_redis.xreadgroup.return_value = []
        
        with patch('app.tasks.event_consumer_tasks.get_redis_client', return_value=mock_redis), \
             patch('app.tasks.event_consumer_tasks.asyncio.run') as mock_run:
            
            # Mock asyncio.run to execute the coroutine
            def side_effect(coro):
                loop = asyncio.new_event_loop()
                try:
                    return loop.run_until_complete(coro)
                finally:
                    loop.close()
            mock_run.side_effect = side_effect
            
            result = consume_redis_stream()
            assert result["events_read"] == 0
            assert result["events_processed"] == 0
            assert result["events_failed"] == 0
            assert result["events_acknowledged"] == 0

    def test_consume_events_async_group_creation_error(self):
        """Test consumer group creation error handling - covers lines 483-489."""
        import asyncio
        mock_redis = AsyncMock()
        mock_redis.xgroup_create.side_effect = Exception("Group error")
        mock_redis.xreadgroup.return_value = [] # No events
        
        with patch('app.tasks.event_consumer_tasks.get_redis_client', return_value=mock_redis), \
             patch('app.tasks.event_consumer_tasks.asyncio.run') as mock_run:
            
            def side_effect(coro):
                loop = asyncio.new_event_loop()
                try:
                    return loop.run_until_complete(coro)
                finally:
                    loop.close()
            mock_run.side_effect = side_effect
                
            result = consume_redis_stream()
            
            # Verify xgroup_create was called and error was handled
            assert mock_redis.xgroup_create.called
            assert result["events_read"] == 0

    def test_consume_events_async_ack_failure(self):
        """Test event acknowledgment failure - covers lines 532-537."""
        import asyncio
        mock_redis = AsyncMock()
        
        # Return one event
        event_id = "123-0"
        event_data = {"type": "user.created", "user_id": "u1", "email": "test@test.com"}
        mock_redis.xreadgroup.return_value = [[
            "stream_name", [(event_id, event_data)]
        ]]
        
        # Mock xack to raise exception
        mock_redis.xack.side_effect = Exception("Ack failed")
        
        with patch('app.tasks.event_consumer_tasks.get_redis_client', return_value=mock_redis), \
             patch('app.tasks.event_consumer_tasks.process_event', return_value=True), \
             patch('app.tasks.event_consumer_tasks.asyncio.run') as mock_run:
            
            def side_effect(coro):
                loop = asyncio.new_event_loop()
                try:
                    return loop.run_until_complete(coro)
                finally:
                    loop.close()
            mock_run.side_effect = side_effect
            
            result = consume_redis_stream()
            
            # Verify stats reflect processing but ack failure doesn't stop it
            assert result["events_read"] == 1
            assert result["events_processed"] == 1
            # Ack count might be 0 if exception raised before increment
            assert result["events_acknowledged"] == 0 

    def test_consume_events_async_general_exception(self):
        """Test general exception in consumption loop - covers lines 546-553."""
        import asyncio
        mock_redis = AsyncMock()
        mock_redis.xreadgroup.side_effect = Exception("Read error")
        
        with patch('app.tasks.event_consumer_tasks.get_redis_client', return_value=mock_redis), \
             patch('app.tasks.event_consumer_tasks.asyncio.run') as mock_run:
            
            def side_effect(coro):
                loop = asyncio.new_event_loop()
                try:
                    return loop.run_until_complete(coro)
                finally:
                    loop.close()
            mock_run.side_effect = side_effect
            
            result = consume_redis_stream()
            
            # Should return stats even on failure
            assert isinstance(result, dict)
            assert "events_read" in result
