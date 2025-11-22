"""Tests for main application module."""

import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from fastapi.testclient import TestClient
from fastapi import Request, FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from app.main import (
    app, 
    graceful_shutdown, 
    handle_shutdown_signal, 
    shutdown_middleware,
    lifespan
)
from app.exceptions import (
    AuthenticationError,
    AuthorizationError,
    ChannelDisabledError,
    TemplateNotFoundError,
    NotificationServiceError,
    RateLimitExceededError
)

# Mock dependencies for TestClient to avoid real connections during import/startup
with patch('app.main.engine', AsyncMock()), \
     patch('app.main.instrument_sqlalchemy'), \
     patch('app.main.instrument_redis'), \
     patch('app.main.instrument_fastapi'):
    # raise_server_exceptions=False allows us to test exception handlers
    client = TestClient(app, raise_server_exceptions=False)

# Mock JWTAuthMiddleware dispatch to bypass authentication
async def mock_dispatch(self, request, call_next):
    return await call_next(request)

@pytest.fixture(autouse=True)
def mock_auth_middleware():
    with patch('app.middleware.auth_middleware.JWTAuthMiddleware.dispatch', side_effect=mock_dispatch, autospec=True):
        yield

class TestMainApplication:
    """Tests for main application components."""
    
    def test_root_endpoint(self):
        """Test root endpoint returns correct status."""
        response = client.get("/")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "running"
        assert "version" in data
        assert "timestamp" in data

    def test_metrics_endpoint(self):
        """Test metrics endpoint returns prometheus data."""
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        # Should contain some standard python metrics
        assert "python_gc_objects_collected_total" in response.text

    @pytest.mark.asyncio
    async def test_shutdown_middleware_accepting(self):
        """Test middleware allows requests when accepting."""
        # Mock request and call_next
        request = MagicMock(spec=Request)
        call_next = AsyncMock(return_value="response")
        
        # Ensure accepting_requests is True (default)
        with patch('app.main.accepting_requests', True):
            response = await shutdown_middleware(request, call_next)
            assert response == "response"
            assert call_next.called

    @pytest.mark.asyncio
    async def test_shutdown_middleware_rejecting(self):
        """Test middleware rejects requests when shutting down - covers lines 204-220."""
        request = MagicMock(spec=Request)
        request.url.path = "/test"
        request.method = "GET"
        call_next = AsyncMock()
        
        # Set accepting_requests to False
        with patch('app.main.accepting_requests', False):
            response = await shutdown_middleware(request, call_next)
            
            assert response.status_code == 503
            body = response.body.decode()
            assert "SERVICE_UNAVAILABLE" in body
            assert not call_next.called

    def test_exception_handlers(self):
        """Test custom exception handlers - covers lines 231-391."""
        # Create a temporary app to test handlers without affecting main app state too much
        # or just use the main app with specific routes that raise exceptions
        
        # We'll define dynamic routes on the main app for testing purposes
        # This is safe as it's in a test environment
        
        @app.get("/test/auth_error")
        def raise_auth_error():
            raise AuthenticationError("Auth failed")

        @app.get("/test/authz_error")
        def raise_authz_error():
            raise AuthorizationError("Forbidden")

        @app.get("/test/channel_error")
        def raise_channel_error():
            raise ChannelDisabledError("Channel off")

        @app.get("/test/template_error")
        def raise_template_error():
            raise TemplateNotFoundError("No template")

        @app.get("/test/service_error")
        def raise_service_error():
            raise NotificationServiceError("Service fail", "SERV_ERR")
            
        @app.get("/test/rate_limit_error")
        def raise_rate_limit_error():
            raise RateLimitExceededError("Too many", retry_after=60)

        @app.get("/test/generic_error")
        def raise_generic_error():
            raise Exception("Unexpected boom")

        # Test AuthenticationError
        response = client.get("/test/auth_error")
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "INVALID_TOKEN"

        # Test AuthorizationError
        response = client.get("/test/authz_error")
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"

        # Test ChannelDisabledError
        response = client.get("/test/channel_error")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "CHANNEL_DISABLED"

        # Test TemplateNotFoundError
        response = client.get("/test/template_error")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "TEMPLATE_NOT_FOUND"

        # Test NotificationServiceError
        response = client.get("/test/service_error")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "SERV_ERR"
        
        # Test RateLimitExceededError
        response = client.get("/test/rate_limit_error")
        assert response.status_code == 429
        assert response.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert response.headers["Retry-After"] == "60"

        # Test Generic Exception
        response = client.get("/test/generic_error")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INTERNAL_ERROR"

    @pytest.mark.asyncio
    async def test_graceful_shutdown_success(self):
        """Test graceful shutdown success path - covers lines 52-130."""
        # Mock dependencies
        # We must patch the engine object itself, not the method
        mock_engine = AsyncMock()
        
        with patch('app.main.engine', mock_engine), \
             patch('app.main.close_redis', new_callable=AsyncMock) as mock_redis_close, \
             patch('app.main.tracer_provider') as mock_tracer, \
             patch('app.main.shutdown_event') as mock_event:
            
            # Mock wait to be an async function
            mock_event.wait = AsyncMock()
            
            await graceful_shutdown()
            
            assert mock_engine.dispose.called
            assert mock_redis_close.called
            assert mock_tracer.shutdown.called

    @pytest.mark.asyncio
    async def test_graceful_shutdown_errors(self):
        """Test graceful shutdown error handling - covers lines 98-103, 110-115, 122-127."""
        mock_engine = AsyncMock()
        mock_engine.dispose.side_effect = Exception("DB Error")
        
        # Mock dependencies to raise exceptions
        with patch('app.main.engine', mock_engine), \
             patch('app.main.close_redis', side_effect=Exception("Redis Error")), \
             patch('app.main.tracer_provider') as mock_tracer, \
             patch('app.main.shutdown_event') as mock_event:
            
            mock_tracer.shutdown.side_effect = Exception("Tracer Error")
            mock_event.wait = AsyncMock()
            
            # Should not raise exception, just log errors
            await graceful_shutdown()

    @pytest.mark.asyncio
    async def test_graceful_shutdown_timeout(self):
        """Test graceful shutdown timeout - covers lines 86-91."""
        mock_engine = AsyncMock()
        
        with patch('app.main.engine', mock_engine), \
             patch('app.main.close_redis', new_callable=AsyncMock), \
             patch('app.main.asyncio.wait_for', side_effect=asyncio.TimeoutError):
            
            await graceful_shutdown()
            # Should complete without error

    def test_handle_shutdown_signal(self):
        """Test signal handler - covers lines 133-154."""
        import signal
        with patch('app.main.shutdown_event') as mock_event:
            handle_shutdown_signal(signal.SIGTERM, None)
            assert mock_event.set.called

    @pytest.mark.asyncio
    async def test_lifespan(self):
        """Test lifespan context manager - covers lines 164-180."""
        app_mock = MagicMock(spec=FastAPI)
        
        with patch('app.main.settings') as mock_settings, \
             patch('app.main.instrument_fastapi') as mock_instr_fastapi, \
             patch('app.main.instrument_sqlalchemy') as mock_instr_sql, \
             patch('app.main.instrument_redis') as mock_instr_redis, \
             patch('app.main.graceful_shutdown', new_callable=AsyncMock) as mock_shutdown:
            
            mock_settings.enable_tracing = True
            
            async with lifespan(app_mock):
                # Startup checks
                assert mock_settings.log_startup_config.called
                assert mock_instr_fastapi.called
                assert mock_instr_sql.called
                assert mock_instr_redis.called
            
            # Shutdown checks
            assert mock_shutdown.called
