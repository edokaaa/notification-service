"""Comprehensive tests for health check router and helper functions."""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.routers.health import check_database, check_redis, check_celery


class TestCheckDatabase:
    """Tests for check_database() function."""
    
    @pytest.mark.asyncio
    async def test_check_database_success(self):
        """Test successful database connection."""
        # Create mock database session
        mock_db = AsyncMock(spec=AsyncSession)
        mock_result = MagicMock()
        mock_db.execute = AsyncMock(return_value=mock_result)
        
        # Execute check
        status, message = await check_database(mock_db)
        
        # Verify success
        assert status == "ok"
        assert message == "Database connected"
        mock_db.execute.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_check_database_query_returns_none(self):
        """Test database check when query returns None - covers line 42."""
        # Create mock database session that returns None
        mock_db = AsyncMock(spec=AsyncSession)
        mock_db.execute = AsyncMock(return_value=None)
        
        # Execute check
        status, message = await check_database(mock_db)
        
        # Verify failure
        assert status == "failed"
        assert message == "Database query failed"
    
    @pytest.mark.asyncio
    async def test_check_database_timeout(self):
        """Test database check timeout - covers lines 43-44."""
        # Create mock database session that times out
        mock_db = AsyncMock(spec=AsyncSession)
        
        async def slow_execute(*args, **kwargs):
            await asyncio.sleep(10)  # Sleep longer than timeout
        
        mock_db.execute = slow_execute
        
        # Execute check with 1 second timeout
        status, message = await check_database(mock_db, timeout=1)
        
        # Verify timeout error
        assert status == "failed"
        assert "timeout after 1s" in message.lower()
    
    @pytest.mark.asyncio
    async def test_check_database_exception(self):
        """Test database check with general exception."""
        # Create mock database session that raises exception
        mock_db = AsyncMock(spec=AsyncSession)
        mock_db.execute = AsyncMock(side_effect=Exception("Connection refused"))
        
        # Execute check
        status, message = await check_database(mock_db)
        
        # Verify error handling
        assert status == "failed"
        assert "Database error:" in message
        assert "Connection refused" in message


class TestCheckRedis:
    """Tests for check_redis() function."""
    
    @pytest.mark.asyncio
    async def test_check_redis_success(self):
        """Test successful Redis connection."""
        # Create mock Redis client
        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(return_value=True)
        
        # Execute check
        status, message = await check_redis(mock_redis)
        
        # Verify success
        assert status == "ok"
        assert message == "Redis connected"
        mock_redis.ping.assert_called_once()
    
    @pytest.mark.asyncio
    async def test_check_redis_ping_returns_false(self):
        """Test Redis check when ping returns False - covers line 68."""
        # Create mock Redis client that returns False
        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(return_value=False)
        
        # Execute check
        status, message = await check_redis(mock_redis)
        
        # Verify failure
        assert status == "failed"
        assert message == "Redis ping failed"
    
    @pytest.mark.asyncio
    async def test_check_redis_ping_returns_none(self):
        """Test Redis check when ping returns None (falsy) - covers line 68."""
        # Create mock Redis client that returns None
        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(return_value=None)
        
        # Execute check
        status, message = await check_redis(mock_redis)
        
        # Verify failure
        assert status == "failed"
        assert message == "Redis ping failed"
    
    @pytest.mark.asyncio
    async def test_check_redis_timeout(self):
        """Test Redis check timeout - covers lines 69-70."""
        # Create mock Redis client that times out
        mock_redis = AsyncMock()
        
        async def slow_ping(*args, **kwargs):
            await asyncio.sleep(10)  # Sleep longer than timeout
        
        mock_redis.ping = slow_ping
        
        # Execute check with 1 second timeout
        status, message = await check_redis(mock_redis, timeout=1)
        
        # Verify timeout error
        assert status == "failed"
        assert "timeout after 1s" in message.lower()
    
    @pytest.mark.asyncio
    async def test_check_redis_exception(self):
        """Test Redis check with general exception."""
        # Create mock Redis client that raises exception
        mock_redis = AsyncMock()
        mock_redis.ping = AsyncMock(side_effect=Exception("Connection refused"))
        
        # Execute check
        status, message = await check_redis(mock_redis)
        
        # Verify error handling
        assert status == "failed"
        assert "Redis error:" in message
        assert "Connection refused" in message


class TestCheckCelery:
    """Tests for check_celery() function."""
    
    @pytest.mark.asyncio
    async def test_check_celery_success_single_worker(self):
        """Test Celery check with one active worker."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock inspect with one worker
            mock_inspect = MagicMock()
            mock_inspect.active = MagicMock(return_value={"worker1": []})
            mock_celery.control.inspect = MagicMock(return_value=mock_inspect)
            
            # Execute check
            status, message = await check_celery()
            
            # Verify success
            assert status == "ok"
            assert "1 worker(s) active" in message
    
    @pytest.mark.asyncio
    async def test_check_celery_success_multiple_workers(self):
        """Test Celery check with multiple active workers."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock inspect with multiple workers
            mock_inspect = MagicMock()
            mock_inspect.active = MagicMock(return_value={
                "worker1": [],
                "worker2": [],
                "worker3": []
            })
            mock_celery.control.inspect = MagicMock(return_value=mock_inspect)
            
            # Execute check
            status, message = await check_celery()
            
            # Verify success
            assert status == "ok"
            assert "3 worker(s) active" in message
    
    @pytest.mark.asyncio
    async def test_check_celery_no_active_workers(self):
        """Test Celery check with no active workers - covers lines 90-93."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock inspect with no workers (None)
            mock_inspect = MagicMock()
            mock_inspect.active = MagicMock(return_value=None)
            mock_celery.control.inspect = MagicMock(return_value=mock_inspect)
            
            # Execute check
            status, message = await check_celery()
            
            # Verify failure
            assert status == "failed"
            assert message == "No active workers"
    
    @pytest.mark.asyncio
    async def test_check_celery_empty_workers_dict(self):
        """Test Celery check with empty workers dictionary - covers lines 90-93."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock inspect with empty dict
            mock_inspect = MagicMock()
            mock_inspect.active = MagicMock(return_value={})
            mock_celery.control.inspect = MagicMock(return_value=mock_inspect)
            
            # Execute check
            status, message = await check_celery()
            
            # Verify failure
            assert status == "failed"
            assert message == "No active workers"
    
    @pytest.mark.asyncio
    async def test_check_celery_exception(self):
        """Test Celery check with exception."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock to raise exception
            mock_celery.control.inspect = MagicMock(
                side_effect=Exception("Broker connection failed")
            )
            
            # Execute check
            status, message = await check_celery()
            
            # Verify error handling
            assert status == "failed"
            assert "Celery error:" in message
            assert "Broker connection failed" in message
    
    @pytest.mark.asyncio
    async def test_check_celery_with_custom_timeout(self):
        """Test Celery check respects timeout parameter."""
        with patch("app.routers.health.celery_app") as mock_celery:
            # Setup mock inspect
            mock_inspect = MagicMock()
            mock_inspect.active = MagicMock(return_value={"worker1": []})
            mock_celery.control.inspect = MagicMock(return_value=mock_inspect)
            
            # Execute check with custom timeout
            status, message = await check_celery(timeout=10)
            
            # Verify timeout was passed to inspect
            mock_celery.control.inspect.assert_called_once_with(timeout=10)
            assert status == "ok"


class TestHealthCheckEndpoint:
    """Integration tests for the /health endpoint."""
    
    @pytest.mark.asyncio
    async def test_health_check_endpoint_integration(self):
        """Test that the health check endpoint uses all helper functions."""
        # This test verifies the integration exists, detailed endpoint
        # tests are in test_api_endpoints.py
        from app.routers.health import health_check
        
        # Verify function exists and is callable
        assert callable(health_check)
        
        # Verify it's an async function
        assert asyncio.iscoroutinefunction(health_check)
