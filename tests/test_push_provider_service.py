"""Unit tests for push provider service."""

import pytest
from unittest.mock import Mock, patch, AsyncMock
from uuid import uuid4

from app.services.push_provider_service import (
    PushProviderService,
    ProviderResponse,
    DeviceToken
)


class TestPushProviderService:
    """Test push provider service."""
    
    @pytest.fixture
    def push_service(self):
        """Create push provider service instance."""
        return PushProviderService()
    
    @pytest.fixture
    def mock_device_tokens(self):
        """Create mock device tokens."""
        return [
            DeviceToken(token="token1", platform="ios", is_active=True),
            DeviceToken(token="token2", platform="android", is_active=True)
        ]
    
    @pytest.fixture
    def mock_onesignal_success_response(self):
        """Create mock OneSignal success response."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "notification-id-123",
            "recipients": 2,
            "errors": {}
        }
        return mock_response
    
    @pytest.mark.asyncio
    async def test_fetch_device_tokens_success(self, push_service):
        """Test successful device token fetching."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "devices": [
                {"token": "token1", "platform": "ios", "is_active": True},
                {"token": "token2", "platform": "android", "is_active": True},
                {"token": "token3", "platform": "ios", "is_active": False}  # Inactive
            ]
        }
        
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.get.return_value = mock_response
            mock_client_class.return_value = mock_client
            
            tokens = await push_service.fetch_device_tokens(user_id)
        
        # Should only return active tokens
        assert len(tokens) == 2
        assert tokens[0].token == "token1"
        assert tokens[1].token == "token2"
    
    @pytest.mark.asyncio
    async def test_fetch_device_tokens_user_not_found(self, push_service):
        """Test device token fetching when user not found."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 404
        
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.get.return_value = mock_response
            mock_client_class.return_value = mock_client
            
            tokens = await push_service.fetch_device_tokens(user_id)
        
        assert len(tokens) == 0
    
    @pytest.mark.asyncio
    async def test_fetch_device_tokens_service_unavailable(self, push_service):
        """Test device token fetching when service unavailable."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 503
        mock_response.text = "Service unavailable"
        
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.get.return_value = mock_response
            mock_client_class.return_value = mock_client
            
            tokens = await push_service.fetch_device_tokens(user_id)
        
        assert len(tokens) == 0
    
    @pytest.mark.asyncio
    async def test_send_push_success(self, push_service, mock_device_tokens, mock_onesignal_success_response):
        """Test successful push notification sending."""
        user_id = uuid4()
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_onesignal_success_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message",
                    data={"key": "value"},
                    notification_id=uuid4()
                )
        
        assert result.success is True
        assert result.provider_message_id == "notification-id-123"
        assert result.error_code is None
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_push_no_device_tokens(self, push_service):
        """Test push sending when no device tokens found."""
        user_id = uuid4()
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=[]):
            result = await push_service.send_push(
                user_id=user_id,
                title="Test Title",
                message="Test Message"
            )
        
        assert result.success is False
        assert result.error_code == "NO_DEVICE_TOKENS"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_push_with_invalid_tokens(self, push_service, mock_device_tokens):
        """Test push sending with invalid tokens in response."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "id": "notification-id-123",
            "recipients": 1,
            "errors": {
                "invalid_player_ids": ["token2"]
            }
        }
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is True
        assert len(result.invalid_tokens) == 1
        assert "token2" in result.invalid_tokens
    
    @pytest.mark.asyncio
    async def test_send_push_with_400_error(self, push_service, mock_device_tokens):
        """Test push sending with 400 error (invalid token - non-retryable)."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = '{"error": "Invalid device token"}'
        mock_response.json.return_value = {"error": "Invalid device token"}
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "INVALID_DEVICE_TOKEN"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_push_with_401_error(self, push_service, mock_device_tokens):
        """Test push sending with 401 error (authentication failure)."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.text = '{"error": "Unauthorized"}'
        mock_response.json.return_value = {"error": "Unauthorized"}
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.error_message == "OneSignal authentication failed"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_push_with_429_error(self, push_service, mock_device_tokens):
        """Test push sending with 429 error (rate limit - retryable)."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.text = '{"error": "Rate limit exceeded"}'
        mock_response.json.return_value = {"error": "Rate limit exceeded"}
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "RATE_LIMIT_EXCEEDED"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_push_with_500_error(self, push_service, mock_device_tokens):
        """Test push sending with 500 error (server error - retryable)."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = '{"error": "Internal server error"}'
        mock_response.json.return_value = {"error": "Internal server error"}
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.error_message == "OneSignal server error"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_push_with_503_error(self, push_service, mock_device_tokens):
        """Test push sending with 503 error (service unavailable - retryable)."""
        user_id = uuid4()
        
        mock_response = Mock()
        mock_response.status_code = 503
        mock_response.text = '{"error": "Service unavailable"}'
        mock_response.json.return_value = {"error": "Service unavailable"}
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', return_value=mock_response):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_push_with_timeout(self, push_service, mock_device_tokens):
        """Test push sending with timeout exception."""
        user_id = uuid4()
        
        import httpx
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', side_effect=httpx.TimeoutException("Timeout")):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert "timeout" in result.error_message.lower()
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_push_with_exception(self, push_service, mock_device_tokens):
        """Test push sending with general exception."""
        user_id = uuid4()
        
        with patch.object(push_service, 'fetch_device_tokens', return_value=mock_device_tokens):
            with patch.object(push_service.http_client, 'post', side_effect=Exception("Network error")):
                result = await push_service.send_push(
                    user_id=user_id,
                    title="Test Title",
                    message="Test Message"
                )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert "Network error" in result.error_message
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_remove_invalid_token(self, push_service):
        """Test removing invalid device token."""
        user_id = uuid4()
        token = "invalid-token-123"
        
        mock_response = Mock()
        mock_response.status_code = 204
        
        with patch('httpx.AsyncClient') as mock_client_class:
            mock_client = AsyncMock()
            mock_client.__aenter__.return_value = mock_client
            mock_client.delete.return_value = mock_response
            mock_client_class.return_value = mock_client
            
            # Should not raise exception
            await push_service.remove_invalid_token(user_id, token)
    
    @pytest.mark.asyncio
    async def test_emit_device_invalid_event(self, push_service):
        """Test emitting device invalid event."""
        user_id = uuid4()
        token = "invalid-token-123"
        
        mock_redis = AsyncMock()
        mock_redis.xadd = AsyncMock()
        
        with patch('app.services.push_provider_service.get_redis_client', return_value=mock_redis):
            await push_service.emit_device_invalid_event(user_id, token)
        
        # Verify xadd was called
        mock_redis.xadd.assert_called_once()
        call_args = mock_redis.xadd.call_args
        assert call_args[0][0] == "platform.events"
        assert call_args[0][1]["event_type"] == "notification.device_invalid"
        assert call_args[0][1]["user_id"] == str(user_id)
    
    @pytest.mark.asyncio
    async def test_handle_invalid_tokens(self, push_service):
        """Test handling multiple invalid tokens."""
        user_id = uuid4()
        invalid_tokens = ["token1", "token2"]
        
        with patch.object(push_service, 'remove_invalid_token', new_callable=AsyncMock) as mock_remove:
            with patch.object(push_service, 'emit_device_invalid_event', new_callable=AsyncMock) as mock_emit:
                await push_service.handle_invalid_tokens(user_id, invalid_tokens)
        
        # Should call remove and emit for each token
        assert mock_remove.call_count == 2
        assert mock_emit.call_count == 2
    
    def test_get_retry_delay(self, push_service):
        """Test retry delay calculation."""
        # First retry: 1 minute = 60 seconds
        assert push_service.get_retry_delay(0) == 60
        
        # Second retry: 5 minutes = 300 seconds
        assert push_service.get_retry_delay(1) == 300
        
        # Beyond configured retries: use last value
        assert push_service.get_retry_delay(2) == 300
    
    def test_should_retry_logic(self, push_service):
        """Test retry decision logic."""
        # Should retry on retryable error
        response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            should_retry=True
        )
        assert push_service.should_retry(response, attempt=0) is True
        assert push_service.should_retry(response, attempt=1) is True
        
        # Should not retry after max attempts
        assert push_service.should_retry(response, attempt=3) is False
        
        # Should not retry on non-retryable error
        response_non_retryable = ProviderResponse(
            success=False,
            error_code="INVALID_DEVICE_TOKEN",
            should_retry=False
        )
        assert push_service.should_retry(response_non_retryable, attempt=0) is False
    
    @pytest.mark.asyncio
    async def test_feature_flag_disabled(self, push_service):
        """Test push sending when feature flag is disabled."""
        user_id = uuid4()
        
        with patch('app.services.push_provider_service.settings') as mock_settings:
            mock_settings.enable_push_notifications = False
            
            result = await push_service.send_push(
                user_id=user_id,
                title="Test Title",
                message="Test Message"
            )
        
        assert result.success is False
        assert result.error_code == "FEATURE_DISABLED"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_retry_logic_disabled(self, push_service):
        """Test retry logic can be disabled via feature flag."""
        with patch('app.services.push_provider_service.settings') as mock_settings:
            mock_settings.enable_retry_logic = False
            
            response = ProviderResponse(
                success=False,
                error_code="PROVIDER_ERROR",
                should_retry=True
            )
            
            # Should not retry when disabled
            assert push_service.should_retry(response, attempt=0) is False
            assert push_service.get_retry_delay(0) == 0
