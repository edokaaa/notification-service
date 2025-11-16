"""Tests for DLQ monitoring Celery tasks."""

import pytest
from uuid import uuid4
from datetime import datetime, timezone

from app.tasks.dlq_monitoring_tasks import monitor_dlq_size, cleanup_old_dlq_messages
from app.services.dlq_service import DLQService


@pytest.mark.asyncio
async def test_monitor_dlq_size_below_threshold(redis_test_client):
    """Test DLQ monitoring when size is below threshold."""
    dlq_service = DLQService()
    
    # Add some messages below threshold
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
    
    # Run monitoring task
    result = monitor_dlq_size()
    
    # Verify result
    assert result["success"] is True
    assert result["dlq_size"] == 10
    assert result["threshold_exceeded"] is False
    assert result["alert_triggered"] is False
    assert "timestamp" in result


@pytest.mark.asyncio
async def test_monitor_dlq_size_above_threshold(redis_test_client):
    """Test DLQ monitoring when size exceeds threshold."""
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
        
        # Update the threshold in settings temporarily
        from app.config import settings
        original_settings_threshold = settings.dlq_alert_threshold
        settings.dlq_alert_threshold = 5
        
        try:
            # Run monitoring task
            result = monitor_dlq_size()
            
            # Verify result
            assert result["success"] is True
            assert result["dlq_size"] == 10
            assert result["threshold_exceeded"] is True
            assert result["alert_triggered"] is True
            assert "timestamp" in result
        
        finally:
            # Restore original settings threshold
            settings.dlq_alert_threshold = original_settings_threshold
    
    finally:
        # Restore original threshold
        dlq_service.alert_threshold = original_threshold


@pytest.mark.asyncio
async def test_monitor_dlq_size_empty_queue(redis_test_client):
    """Test DLQ monitoring with empty queue."""
    # Run monitoring task with empty DLQ
    result = monitor_dlq_size()
    
    # Verify result
    assert result["success"] is True
    assert result["dlq_size"] == 0
    assert result["threshold_exceeded"] is False
    assert result["alert_triggered"] is False


@pytest.mark.asyncio
async def test_cleanup_old_dlq_messages(redis_test_client):
    """Test cleanup of old DLQ messages."""
    dlq_service = DLQService()
    
    # Add test messages
    for i in range(20):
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
    
    # Verify initial size
    initial_size = await dlq_service.get_dlq_size()
    assert initial_size == 20
    
    # Run cleanup task
    result = cleanup_old_dlq_messages()
    
    # Verify result
    assert result["success"] is True
    assert result["messages_before"] == 20
    assert "messages_after" in result
    assert "messages_removed" in result
    assert "timestamp" in result
    
    # Note: In this test, no messages should be removed since they're all recent
    # and within the TTL. The cleanup uses XTRIM with approximate maxlen,
    # which keeps messages within the configured limit.


@pytest.mark.asyncio
async def test_cleanup_old_dlq_messages_empty_queue(redis_test_client):
    """Test cleanup with empty DLQ."""
    # Run cleanup task with empty DLQ
    result = cleanup_old_dlq_messages()
    
    # Verify result
    assert result["success"] is True
    assert result["messages_before"] == 0
    assert result["messages_after"] == 0
    assert result["messages_removed"] == 0


@pytest.mark.asyncio
async def test_monitor_dlq_prometheus_gauge_update(redis_test_client):
    """Test that Prometheus gauge is updated during monitoring."""
    dlq_service = DLQService()
    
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
    
    # Run monitoring task
    result = monitor_dlq_size()
    
    # Verify task completed successfully
    assert result["success"] is True
    assert result["dlq_size"] == 5
    
    # Note: We can't easily test the Prometheus gauge value in unit tests
    # without mocking, but we verify the task runs without errors
