"""Tests for graceful shutdown functionality."""

import asyncio
import signal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.main import app, graceful_shutdown, handle_shutdown_signal


@pytest.mark.asyncio
async def test_graceful_shutdown_closes_connections():
    """
    Test that graceful shutdown closes database and Redis connections.
    
    Requirements: 30.3, 30.4
    """
    with patch("app.main.engine") as mock_engine, \
         patch("app.main.close_redis") as mock_close_redis, \
         patch("app.main.tracer_provider") as mock_tracer:
        
        # Setup mocks
        mock_engine.dispose = AsyncMock()
        mock_close_redis.return_value = AsyncMock()
        mock_tracer.shutdown = MagicMock()
        
        # Trigger shutdown event to skip waiting
        from app.main import shutdown_event
        shutdown_event.set()
        
        # Execute graceful shutdown
        await graceful_shutdown()
        
        # Verify database connections were closed
        mock_engine.dispose.assert_called_once()
        
        # Verify Redis connections were closed
        mock_close_redis.assert_called_once()
        
        # Verify tracer provider was shutdown
        mock_tracer.shutdown.assert_called_once()


@pytest.mark.asyncio
async def test_graceful_shutdown_stops_accepting_requests():
    """
    Test that graceful shutdown stops accepting new requests.
    
    Requirements: 30.1
    """
    import app.main
    
    # Save original state and reset to True
    original_state = app.main.accepting_requests
    app.main.accepting_requests = True
    
    try:
        # Initially accepting requests
        assert app.main.accepting_requests is True
        
        with patch("app.main.engine") as mock_engine, \
             patch("app.main.close_redis") as mock_close_redis:
            
            mock_engine.dispose = AsyncMock()
            mock_close_redis.return_value = AsyncMock()
            
            # Trigger shutdown event to skip waiting
            from app.main import shutdown_event
            shutdown_event.set()
            
            # Execute graceful shutdown
            await graceful_shutdown()
            
            # Verify we stopped accepting requests
            assert app.main.accepting_requests is False
    finally:
        # Restore original state
        app.main.accepting_requests = original_state


@pytest.mark.asyncio
async def test_graceful_shutdown_waits_for_inflight_requests():
    """
    Test that graceful shutdown waits for in-flight requests.
    
    Requirements: 30.2
    """
    with patch("app.main.engine") as mock_engine, \
         patch("app.main.close_redis") as mock_close_redis, \
         patch("app.main.shutdown_event") as mock_shutdown_event:
        
        mock_engine.dispose = AsyncMock()
        mock_close_redis.return_value = AsyncMock()
        
        # Simulate timeout waiting for requests
        mock_shutdown_event.wait = AsyncMock(side_effect=asyncio.TimeoutError())
        
        # Execute graceful shutdown
        await graceful_shutdown()
        
        # Verify wait was called
        mock_shutdown_event.wait.assert_called_once()


def test_handle_shutdown_signal_sets_event():
    """
    Test that signal handler sets shutdown event.
    
    Requirements: 30.1
    """
    with patch("app.main.shutdown_event") as mock_event:
        # Call signal handler
        handle_shutdown_signal(signal.SIGTERM, None)
        
        # Verify event was set
        mock_event.set.assert_called_once()


def test_shutdown_middleware_rejects_requests_during_shutdown():
    """
    Test that middleware rejects requests during shutdown.
    
    Requirements: 30.1
    """
    from app.main import app as fastapi_app
    import app.main
    
    # Set accepting_requests to False to simulate shutdown
    original_state = app.main.accepting_requests
    app.main.accepting_requests = False
    
    try:
        client = TestClient(fastapi_app)
        
        # Try to make a request during shutdown to /health (no auth required)
        response = client.get("/health")
        
        # Verify request was rejected with 503
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
        assert "shutting down" in response.json()["error"]["message"].lower()
    finally:
        # Restore original state
        app.main.accepting_requests = original_state


def test_shutdown_middleware_allows_requests_normally():
    """
    Test that middleware allows requests when not shutting down.
    
    Requirements: 30.1
    """
    from app.main import app as fastapi_app
    import app.main
    
    # Ensure we're accepting requests
    app.main.accepting_requests = True
    
    client = TestClient(fastapi_app)
    
    # Make a request to /health (no auth required)
    response = client.get("/health")
    
    # Verify request was processed (not rejected with 503 due to shutdown)
    # It may return 503 if services are down, but not due to shutdown
    assert response.status_code != 503 or "shutting down" not in response.json().get("error", {}).get("message", "").lower()


@pytest.mark.asyncio
async def test_graceful_shutdown_handles_database_close_error():
    """
    Test that graceful shutdown handles database close errors gracefully.
    
    Requirements: 30.3
    """
    with patch("app.main.engine") as mock_engine, \
         patch("app.main.close_redis") as mock_close_redis, \
         patch("app.main.logger") as mock_logger:
        
        # Setup mocks - database close fails
        mock_engine.dispose = AsyncMock(side_effect=Exception("Database error"))
        mock_close_redis.return_value = AsyncMock()
        
        # Trigger shutdown event to skip waiting
        from app.main import shutdown_event
        shutdown_event.set()
        
        # Execute graceful shutdown - should not raise exception
        await graceful_shutdown()
        
        # Verify error was logged
        assert any(
            call[0][0] == "database_connection_close_failed"
            for call in mock_logger.error.call_args_list
        )


@pytest.mark.asyncio
async def test_graceful_shutdown_handles_redis_close_error():
    """
    Test that graceful shutdown handles Redis close errors gracefully.
    
    Requirements: 30.4
    """
    with patch("app.main.engine") as mock_engine, \
         patch("app.main.close_redis") as mock_close_redis, \
         patch("app.main.logger") as mock_logger:
        
        # Setup mocks - Redis close fails
        mock_engine.dispose = AsyncMock()
        mock_close_redis.side_effect = Exception("Redis error")
        
        # Trigger shutdown event to skip waiting
        from app.main import shutdown_event
        shutdown_event.set()
        
        # Execute graceful shutdown - should not raise exception
        await graceful_shutdown()
        
        # Verify error was logged
        assert any(
            call[0][0] == "redis_connection_close_failed"
            for call in mock_logger.error.call_args_list
        )


@pytest.mark.asyncio
async def test_graceful_shutdown_logs_completion():
    """
    Test that graceful shutdown logs completion message.
    
    Requirements: 30.5
    """
    with patch("app.main.engine") as mock_engine, \
         patch("app.main.close_redis") as mock_close_redis, \
         patch("app.main.logger") as mock_logger:
        
        mock_engine.dispose = AsyncMock()
        mock_close_redis.return_value = AsyncMock()
        
        # Trigger shutdown event to skip waiting
        from app.main import shutdown_event
        shutdown_event.set()
        
        # Execute graceful shutdown
        await graceful_shutdown()
        
        # Verify completion was logged
        assert any(
            call[0][0] == "application_shutdown_complete"
            for call in mock_logger.info.call_args_list
        )
