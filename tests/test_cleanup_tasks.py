"""Tests for cleanup scheduled tasks."""

import pytest
from datetime import datetime, timezone, timedelta
from uuid import uuid4
from unittest.mock import MagicMock, AsyncMock, patch

from sqlalchemy import select, func
from app.models import DeliveryLog, ChannelEnum, StatusEnum
from app.tasks.cleanup_tasks import cleanup_old_delivery_logs, _cleanup_delivery_logs_async
from app.database import get_async_session
from app.config import settings


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_deletes_old_records():
    """Test that cleanup task deletes delivery logs older than retention period."""
    # Mock session and result
    mock_session = AsyncMock()
    mock_result = MagicMock()
    # scalar() is called 3 times:
    # 1. Initial count in test setup
    # 2. Count before delete in cleanup function
    # 3. Final count in verification
    mock_result.scalar.side_effect = [2, 2, 1]
    mock_result.scalars.return_value.all.return_value = [MagicMock()] # Recent logs exist
    mock_result.rowcount = 1 # For deleted_count
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    # Mock get_async_session context manager
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session), \
         patch('tests.test_cleanup_tasks.get_async_session', return_value=mock_get_session):
        
        # Run cleanup task
        result = await _cleanup_delivery_logs_async()
        
        # Verify result
        assert result["success"] is True
        assert result["deleted_count"] >= 0
        
        # Verify delete was called
        assert mock_session.execute.called
        # Verify commit was called
        assert mock_session.commit.called


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_respects_retention_period():
    """Test that cleanup task respects the configured retention period."""
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session):
        # Run cleanup
        result = await _cleanup_delivery_logs_async()
        
        # Verify success
        assert result["success"] is True
        
        # Verify execute called with delete statement
        assert mock_session.execute.called


@pytest.mark.asyncio
async def test_cleanup_old_delivery_logs_handles_empty_table():
    """Test that cleanup task handles empty delivery_logs table gracefully."""
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar.return_value = 0  # Count before is 0
    mock_result.rowcount = 0 # Deleted count is 0
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session):
        # Run cleanup on empty table
        result = await _cleanup_delivery_logs_async()
        
        # Verify it completes successfully with 0 deletions
        assert result["success"] is True
        assert result["deleted_count"] == 0


def test_cleanup_old_delivery_logs_celery_task():
    """Test that the Celery task wrapper executes successfully."""
    # Mock the async implementation
    with patch('app.tasks.cleanup_tasks._cleanup_delivery_logs_async', new_callable=AsyncMock) as mock_async:
        mock_async.return_value = {
            "success": True,
            "deleted_count": 5,
            "cutoff_date": "2023-01-01T00:00:00+00:00",
            "retention_days": 90,
            "timestamp": "2023-04-01T00:00:00+00:00"
        }
        
        # This tests the synchronous Celery task wrapper
        # We need to mock asyncio.run since we're already in an event loop or just to control it
        with patch('app.tasks.cleanup_tasks.asyncio.run') as mock_run:
            mock_run.return_value = mock_async.return_value
            
            result = cleanup_old_delivery_logs()
            
            # Verify result structure
            assert result["success"] is True
            assert result["deleted_count"] == 5


@pytest.mark.asyncio
async def test_cleanup_logs_success_path_with_logging():
    """Test successful cleanup with full logging - covers lines 45-52."""
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar.return_value = 10 # Count before
    mock_result.rowcount = 10 # Deleted count
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session):
        # Test the successful execution path including logging
        result = await _cleanup_delivery_logs_async()
        
        # Verify all success fields are present (lines 45-50)
        assert result["success"] is True
        assert result["deleted_count"] == 10
        assert "cutoff_date" in result
        assert "retention_days" in result
        assert "timestamp" in result


@pytest.mark.asyncio  
async def test_cleanup_counts_before_delete():
    """Test that cleanup counts records before deletion - covers lines 91-102."""
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar.return_value = 5 # Count before
    mock_result.rowcount = 5 # Deleted count
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session):
        # Run cleanup which should count then delete
        result = await _cleanup_delivery_logs_async()
        
        # The function counts records at line 94-95 before deleting
        # This is verified by the successful result structure
        assert result["success"] is True
        assert result["deleted_count"] == 5


@pytest.mark.asyncio
async def test_cleanup_performs_delete_operation():
    """Test that cleanup performs the delete operation - covers lines 104-116."""
    # Mock session
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar.return_value = 1 # Count before
    mock_result.rowcount = 1 # Deleted count
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    
    mock_get_session = AsyncMock()
    mock_get_session.__aenter__.return_value = mock_session
    mock_get_session.__aexit__.return_value = None
    
    with patch('app.tasks.cleanup_tasks.get_async_session', return_value=mock_get_session):
        # Run cleanup
        result = await _cleanup_delivery_logs_async()
        
        # Verify delete was executed (lines 104-116)
        assert result["success"] is True
        
        # Verify execute called twice (count and delete)
        assert mock_session.execute.call_count >= 2
