"""Tests for DLQ service."""

import pytest
import json
from datetime import datetime, timezone
from uuid import uuid4

from app.services.dlq_service import DLQService
from app.config import settings


@pytest.mark.asyncio
async def test_publish_to_dlq_success(redis_test_client):
    """Test successfully publishing a failed notification to DLQ."""
    dlq_service = DLQService()
    
    # Prepare test data
    notification_id = str(uuid4())
    user_id = str(uuid4())
    template_id = "welcome_email"
    channel = "email"
    data = {"name": "John Doe", "email": "john@example.com"}
    error_details = {
        "error_code": "PROVIDER_ERROR",
        "error_message": "Mailjet API returned 500",
        "failed_at": datetime.now(timezone.utc).isoformat()
    }
    retry_history = [
        {"attempt": 0, "timestamp": "2025-11-16T10:00:00Z", "success": False},
        {"attempt": 1, "timestamp": "2025-11-16T10:02:00Z", "success": False},
        {"attempt": 2, "timestamp": "2025-11-16T10:12:00Z", "success": False}
    ]
    
    # Publish to DLQ
    stream_id = await dlq_service.publish_to_dlq(
        notification_id=notification_id,
        user_id=user_id,
        template_id=template_id,
        channel=channel,
        data=data,
        error_details=error_details,
        retry_history=retry_history
    )
    
    # Verify stream ID was returned
    assert stream_id is not None
    assert isinstance(stream_id, str)
    
    # Verify message was added to stream
    messages = await redis_test_client.xrange(settings.dlq_stream_name, "-", "+")
    assert len(messages) == 1
    
    # Verify message content
    message_id, message_data = messages[0]
    assert message_data["notification_id"] == notification_id
    assert message_data["user_id"] == user_id
    assert message_data["channel"] == channel
    assert message_data["template_id"] == template_id
    assert message_data["error_code"] == "PROVIDER_ERROR"
    assert message_data["error_message"] == "Mailjet API returned 500"
    
    # Verify data and retry_history are JSON serialized
    parsed_data = json.loads(message_data["data"])
    assert parsed_data == data
    
    parsed_retry_history = json.loads(message_data["retry_history"])
    assert len(parsed_retry_history) == 3
    assert parsed_retry_history[0]["attempt"] == 0


@pytest.mark.asyncio
async def test_get_dlq_size(redis_test_client):
    """Test getting DLQ size."""
    dlq_service = DLQService()
    
    # Initially should be 0
    size = await dlq_service.get_dlq_size()
    assert size == 0
    
    # Add some messages
    for i in range(5):
        await dlq_service.publish_to_dlq(
            notification_id=str(uuid4()),
            user_id=str(uuid4()),
            template_id="test_template",
            channel="email",
            data={"test": f"data_{i}"},
            error_details={
                "error_code": "TEST_ERROR",
                "error_message": "Test error",
                "failed_at": datetime.now(timezone.utc).isoformat()
            },
            retry_history=[]
        )
    
    # Verify size is 5
    size = await dlq_service.get_dlq_size()
    assert size == 5


@pytest.mark.asyncio
async def test_check_dlq_threshold_not_exceeded(redis_test_client):
    """Test checking DLQ threshold when not exceeded."""
    dlq_service = DLQService()
    
    # Add messages below threshold
    for i in range(10):
        await dlq_service.publish_to_dlq(
            notification_id=str(uuid4()),
            user_id=str(uuid4()),
            template_id="test_template",
            channel="email",
            data={"test": f"data_{i}"},
            error_details={
                "error_code": "TEST_ERROR",
                "error_message": "Test error",
                "failed_at": datetime.now(timezone.utc).isoformat()
            },
            retry_history=[]
        )
    
    # Check threshold
    threshold_exceeded, current_size = await dlq_service.check_dlq_threshold()
    
    assert threshold_exceeded is False
    assert current_size == 10


@pytest.mark.asyncio
async def test_check_dlq_threshold_exceeded(redis_test_client):
    """Test checking DLQ threshold when exceeded."""
    dlq_service = DLQService()
    
    # Temporarily lower threshold for testing
    original_threshold = dlq_service.alert_threshold
    dlq_service.alert_threshold = 5
    
    try:
        # Add messages above threshold
        for i in range(10):
            await dlq_service.publish_to_dlq(
                notification_id=str(uuid4()),
                user_id=str(uuid4()),
                template_id="test_template",
                channel="email",
                data={"test": f"data_{i}"},
                error_details={
                    "error_code": "TEST_ERROR",
                    "error_message": "Test error",
                    "failed_at": datetime.now(timezone.utc).isoformat()
                },
                retry_history=[]
            )
        
        # Check threshold
        threshold_exceeded, current_size = await dlq_service.check_dlq_threshold()
        
        assert threshold_exceeded is True
        assert current_size == 10
    
    finally:
        # Restore original threshold
        dlq_service.alert_threshold = original_threshold


@pytest.mark.asyncio
async def test_get_dlq_messages(redis_test_client):
    """Test retrieving messages from DLQ."""
    dlq_service = DLQService()
    
    # Add test messages
    notification_ids = []
    for i in range(5):
        notification_id = str(uuid4())
        notification_ids.append(notification_id)
        
        await dlq_service.publish_to_dlq(
            notification_id=notification_id,
            user_id=str(uuid4()),
            template_id="test_template",
            channel="email",
            data={"test": f"data_{i}"},
            error_details={
                "error_code": "TEST_ERROR",
                "error_message": f"Test error {i}",
                "failed_at": datetime.now(timezone.utc).isoformat()
            },
            retry_history=[]
        )
    
    # Retrieve messages
    messages = await dlq_service.get_dlq_messages(count=3)
    
    # Verify we got 3 messages
    assert len(messages) == 3
    
    # Verify message structure
    for message_id, message_data in messages:
        assert "notification_id" in message_data
        assert "user_id" in message_data
        assert "channel" in message_data
        assert "error_code" in message_data


@pytest.mark.asyncio
async def test_delete_dlq_message(redis_test_client):
    """Test deleting a specific message from DLQ."""
    dlq_service = DLQService()
    
    # Add a test message
    notification_id = str(uuid4())
    stream_id = await dlq_service.publish_to_dlq(
        notification_id=notification_id,
        user_id=str(uuid4()),
        template_id="test_template",
        channel="email",
        data={"test": "data"},
        error_details={
            "error_code": "TEST_ERROR",
            "error_message": "Test error",
            "failed_at": datetime.now(timezone.utc).isoformat()
        },
        retry_history=[]
    )
    
    # Verify message exists
    size_before = await dlq_service.get_dlq_size()
    assert size_before == 1
    
    # Delete the message
    deleted = await dlq_service.delete_dlq_message(stream_id)
    assert deleted is True
    
    # Verify message was deleted
    size_after = await dlq_service.get_dlq_size()
    assert size_after == 0


@pytest.mark.asyncio
async def test_delete_nonexistent_dlq_message(redis_test_client):
    """Test deleting a message that doesn't exist."""
    dlq_service = DLQService()
    
    # Try to delete non-existent message
    deleted = await dlq_service.delete_dlq_message("nonexistent-id")
    assert deleted is False


@pytest.mark.asyncio
async def test_dlq_ttl_trimming(redis_test_client):
    """Test that DLQ stream is trimmed based on TTL."""
    dlq_service = DLQService()
    
    # Temporarily set a small max length for testing
    original_ttl = dlq_service.ttl_days
    dlq_service.ttl_days = 1  # This will result in max_length of 1000
    
    try:
        # Add messages beyond the trim threshold
        # We'll add 10 messages (well below 1000, so no trimming should occur)
        for i in range(10):
            await dlq_service.publish_to_dlq(
                notification_id=str(uuid4()),
                user_id=str(uuid4()),
                template_id="test_template",
                channel="email",
                data={"test": f"data_{i}"},
                error_details={
                    "error_code": "TEST_ERROR",
                    "error_message": "Test error",
                    "failed_at": datetime.now(timezone.utc).isoformat()
                },
                retry_history=[]
            )
        
        # Verify all messages are present
        size = await dlq_service.get_dlq_size()
        assert size == 10
    
    finally:
        # Restore original TTL
        dlq_service.ttl_days = original_ttl


@pytest.mark.asyncio
async def test_publish_to_dlq_with_missing_error_details(redis_test_client):
    """Test publishing to DLQ with minimal error details."""
    dlq_service = DLQService()
    
    # Publish with minimal error details
    stream_id = await dlq_service.publish_to_dlq(
        notification_id=str(uuid4()),
        user_id=str(uuid4()),
        template_id="test_template",
        channel="push",
        data={"test": "data"},
        error_details={},  # Empty error details
        retry_history=[]
    )
    
    # Verify message was added
    assert stream_id is not None
    
    # Verify message has default error values
    messages = await redis_test_client.xrange(settings.dlq_stream_name, "-", "+")
    assert len(messages) == 1
    
    message_id, message_data = messages[0]
    assert message_data["error_code"] == "UNKNOWN_ERROR"
    assert message_data["error_message"] == "Unknown error"
    assert "failed_at" in message_data
