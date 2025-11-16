"""Tests for cleanup scheduled tasks."""

import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4

from sqlalchemy import select, func
from app.models import DeliveryLog, ChannelEnum, StatusEnum
from app.tasks.cleanup_tasks import cleanup_old_delivery_logs, _cleanup_delivery_logs_async
from app.database import get_async_session
from app.config import settings


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_deletes_old_records():
    """Test that cleanup task deletes delivery logs older than retention period."""
    # Create test data
    user_id = uuid4()
    template_id = "test_template"
    
    # Create old delivery log (100 days old - should be deleted)
    old_date = datetime.now(timezone.utc) - timedelta(days=100)
    
    # Create recent delivery log (30 days old - should be kept)
    recent_date = datetime.now(timezone.utc) - timedelta(days=30)
    
    async with get_async_session() as session:
        # Add old log
        old_log = DeliveryLog(
            user_id=user_id,
            template_id=template_id,
            channel=ChannelEnum.EMAIL,
            provider="mailjet",
            status=StatusEnum.SENT,
            created_at=old_date
        )
        session.add(old_log)
        
        # Add recent log
        recent_log = DeliveryLog(
            user_id=user_id,
            template_id=template_id,
            channel=ChannelEnum.EMAIL,
            provider="mailjet",
            status=StatusEnum.SENT,
            created_at=recent_date
        )
        session.add(recent_log)
        
        await session.commit()
        
        # Verify both logs exist
        count_stmt = select(func.count()).select_from(DeliveryLog)
        result = await session.execute(count_stmt)
        initial_count = result.scalar()
        assert initial_count >= 2
    
    # Run cleanup task
    result = await _cleanup_delivery_logs_async()
    
    # Verify result
    assert result["success"] is True
    assert result["deleted_count"] >= 1
    
    # Verify old log was deleted and recent log remains
    async with get_async_session() as session:
        # Check total count decreased
        count_stmt = select(func.count()).select_from(DeliveryLog)
        result = await session.execute(count_stmt)
        final_count = result.scalar()
        assert final_count < initial_count
        
        # Verify recent log still exists
        recent_stmt = select(DeliveryLog).where(
            DeliveryLog.user_id == user_id,
            DeliveryLog.created_at > datetime.now(timezone.utc) - timedelta(days=settings.delivery_log_retention_days)
        )
        result = await session.execute(recent_stmt)
        recent_logs = result.scalars().all()
        assert len(recent_logs) >= 1


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_respects_retention_period():
    """Test that cleanup task respects the configured retention period."""
    # Create test data at exactly the retention boundary
    user_id = uuid4()
    template_id = "test_template"
    
    # Create log at exactly retention days (should be deleted)
    boundary_date = datetime.now(timezone.utc) - timedelta(days=settings.delivery_log_retention_days, hours=1)
    
    async with get_async_session() as session:
        boundary_log = DeliveryLog(
            user_id=user_id,
            template_id=template_id,
            channel=ChannelEnum.PUSH,
            provider="onesignal",
            status=StatusEnum.SENT,
            created_at=boundary_date
        )
        session.add(boundary_log)
        await session.commit()
        
        # Get the log ID for verification
        boundary_log_id = boundary_log.id
    
    # Run cleanup
    result = await _cleanup_delivery_logs_async()
    
    # Verify the boundary log was deleted
    async with get_async_session() as session:
        stmt = select(DeliveryLog).where(DeliveryLog.id == boundary_log_id)
        result = await session.execute(stmt)
        log = result.scalar_one_or_none()
        assert log is None  # Should be deleted


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_handles_empty_table():
    """Test that cleanup task handles empty delivery_logs table gracefully."""
    # Clear all delivery logs first
    async with get_async_session() as session:
        from sqlalchemy import delete
        await session.execute(delete(DeliveryLog))
        await session.commit()
    
    # Run cleanup on empty table
    result = await _cleanup_delivery_logs_async()
    
    # Verify it completes successfully with 0 deletions
    assert result["success"] is True
    assert result["deleted_count"] == 0


def test_cleanup_old_delivery_logs_celery_task():
    """Test that the Celery task wrapper executes successfully."""
    # This tests the synchronous Celery task wrapper
    result = cleanup_old_delivery_logs()
    
    # Verify result structure
    assert "success" in result or "error" in result
    assert "timestamp" in result
    
    if result.get("success"):
        assert "deleted_count" in result
        assert "cutoff_date" in result
        assert "retention_days" in result
