"""Unit tests for email provider service."""

import pytest
from unittest.mock import Mock, patch, MagicMock
from uuid import uuid4
from datetime import datetime

from app.services.email_provider_service import (
    EmailProviderService,
    ProviderResponse,
    CircuitBreakerState
)


class TestCircuitBreakerState:
    """Test circuit breaker state management."""
    
    def test_initial_state_is_closed(self):
        """Test circuit breaker starts in closed state."""
        circuit = CircuitBreakerState(threshold=5, timeout=30)
        
        assert circuit.state == "closed"
        assert circuit.failure_count == 0
        assert circuit.can_attempt() is True
        assert circuit.is_open() is False
    
    def test_record_success_resets_failure_count(self):
        """Test recording success resets failure count."""
        circuit = CircuitBreakerState(threshold=5, timeout=30)
        
        # Record some failures
        circuit.record_failure()
        circuit.record_failure()
        assert circuit.failure_count == 2
        
        # Record success
        circuit.record_success()
        assert circuit.failure_count == 0
        assert circuit.state == "closed"
    
    def test_circuit_opens_after_threshold(self):
        """Test circuit opens after reaching failure threshold."""
        circuit = CircuitBreakerState(threshold=5, timeout=30)
        
        # Record failures up to threshold
        for i in range(5):
            circuit.record_failure()
        
        assert circuit.state == "open"
        assert circuit.failure_count == 5
        assert circuit.is_open() is True
        assert circuit.can_attempt() is False
    
    def test_circuit_transitions_to_half_open_after_timeout(self):
        """Test circuit transitions to half-open after timeout."""
        circuit = CircuitBreakerState(threshold=5, timeout=1)  # 1 second timeout
        
        # Open the circuit
        for i in range(5):
            circuit.record_failure()
        
        assert circuit.state == "open"
        
        # Wait for timeout (mock the time)
        import time
        time.sleep(1.1)
        
        # Should transition to half-open
        assert circuit.can_attempt() is True
        assert circuit.state == "half_open"
    
    def test_half_open_allows_single_attempt(self):
        """Test half-open state allows single test request."""
        circuit = CircuitBreakerState(threshold=5, timeout=30)
        circuit.state = "half_open"
        
        assert circuit.can_attempt() is True
    
    def test_successful_request_in_half_open_closes_circuit(self):
        """Test successful request in half-open state closes circuit."""
        circuit = CircuitBreakerState(threshold=5, timeout=30)
        circuit.state = "half_open"
        circuit.failure_count = 5
        
        circuit.record_success()
        
        assert circuit.state == "closed"
        assert circuit.failure_count == 0


class TestEmailProviderService:
    """Test email provider service."""
    
    @pytest.fixture
    def email_service(self):
        """Create email provider service instance."""
        return EmailProviderService()
    
    @pytest.fixture
    def mock_mailjet_response(self):
        """Create mock Mailjet response."""
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            'Sent': [
                {
                    'Email': 'test@example.com',
                    'MessageID': '12345678901234567'
                }
            ]
        }
        return mock_response
    
    @pytest.mark.asyncio
    async def test_send_email_success(self, email_service, mock_mailjet_response):
        """Test successful email sending."""
        with patch('asyncio.to_thread', return_value=mock_mailjet_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test Subject",
                html="<p>Test HTML</p>",
                text="Test Text",
                notification_id=uuid4(),
                user_id=uuid4()
            )
        
        assert result.success is True
        assert result.provider_message_id == '12345678901234567'
        assert result.error_code is None
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_email_with_400_error(self, email_service):
        """Test email sending with 400 error (non-retryable)."""
        mock_response = Mock()
        mock_response.status_code = 400
        mock_response.text = '{"error": "Invalid email"}'
        mock_response.json.return_value = {"error": "Invalid email"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await email_service.send_email(
                recipient="invalid-email",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "INVALID_REQUEST"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_email_with_401_error(self, email_service):
        """Test email sending with 401 error (authentication failure)."""
        mock_response = Mock()
        mock_response.status_code = 401
        mock_response.text = '{"error": "Unauthorized"}'
        mock_response.json.return_value = {"error": "Unauthorized"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.error_message == "Mailjet authentication failed"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_send_email_with_429_error(self, email_service):
        """Test email sending with 429 error (rate limit - retryable)."""
        mock_response = Mock()
        mock_response.status_code = 429
        mock_response.text = '{"error": "Rate limit exceeded"}'
        mock_response.json.return_value = {"error": "Rate limit exceeded"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "RATE_LIMIT_EXCEEDED"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_email_with_500_error(self, email_service):
        """Test email sending with 500 error (server error - retryable)."""
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = '{"error": "Internal server error"}'
        mock_response.json.return_value = {"error": "Internal server error"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.error_message == "Mailjet server error"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_email_with_503_error(self, email_service):
        """Test email sending with 503 error (service unavailable - retryable)."""
        mock_response = Mock()
        mock_response.status_code = 503
        mock_response.text = '{"error": "Service unavailable"}'
        mock_response.json.return_value = {"error": "Service unavailable"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_send_email_with_exception(self, email_service):
        """Test email sending with exception."""
        with patch('asyncio.to_thread', side_effect=Exception("Network error")):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "PROVIDER_ERROR"
        assert "Network error" in result.error_message
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_opens_after_failures(self, email_service):
        """Test circuit breaker opens after consecutive failures."""
        mock_response = Mock()
        mock_response.status_code = 500
        mock_response.text = '{"error": "Server error"}'
        mock_response.json.return_value = {"error": "Server error"}
        
        with patch('asyncio.to_thread', return_value=mock_response):
            # Send 5 emails to trigger circuit breaker
            for i in range(5):
                await email_service.send_email(
                    recipient="test@example.com",
                    subject="Test",
                    html="<p>Test</p>",
                    text="Test"
                )
        
        # Circuit should be open
        assert email_service.is_circuit_open() is True
        assert email_service.circuit_breaker.state == "open"
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_blocks_requests_when_open(self, email_service):
        """Test circuit breaker blocks requests when open."""
        # Manually open the circuit
        email_service.circuit_breaker.state = "open"
        email_service.circuit_breaker.failure_count = 5
        
        result = await email_service.send_email(
            recipient="test@example.com",
            subject="Test",
            html="<p>Test</p>",
            text="Test"
        )
        
        assert result.success is False
        assert result.error_code == "CIRCUIT_BREAKER_OPEN"
        assert result.should_retry is True
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_closes_on_success(self, email_service, mock_mailjet_response):
        """Test circuit breaker closes on successful request."""
        # Set circuit to half-open
        email_service.circuit_breaker.state = "half_open"
        email_service.circuit_breaker.failure_count = 5
        
        with patch('asyncio.to_thread', return_value=mock_mailjet_response):
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is True
        assert email_service.circuit_breaker.state == "closed"
        assert email_service.circuit_breaker.failure_count == 0
    
    def test_get_retry_delay(self, email_service):
        """Test retry delay calculation."""
        # First retry: 2 minutes = 120 seconds
        assert email_service.get_retry_delay(0) == 120
        
        # Second retry: 10 minutes = 600 seconds
        assert email_service.get_retry_delay(1) == 600
        
        # Beyond configured retries: use last value
        assert email_service.get_retry_delay(2) == 600
    
    def test_should_retry_logic(self, email_service):
        """Test retry decision logic."""
        # Should retry on retryable error
        response = ProviderResponse(
            success=False,
            error_code="PROVIDER_ERROR",
            should_retry=True
        )
        assert email_service.should_retry(response, attempt=0) is True
        assert email_service.should_retry(response, attempt=1) is True
        
        # Should not retry after max attempts
        assert email_service.should_retry(response, attempt=3) is False
        
        # Should not retry on non-retryable error
        response_non_retryable = ProviderResponse(
            success=False,
            error_code="INVALID_REQUEST",
            should_retry=False
        )
        assert email_service.should_retry(response_non_retryable, attempt=0) is False
    
    def test_get_circuit_state(self, email_service):
        """Test getting circuit breaker state."""
        state = email_service.get_circuit_state()
        
        assert "state" in state
        assert "failure_count" in state
        assert "threshold" in state
        assert "last_failure_time" in state
        
        assert state["state"] == "closed"
        assert state["failure_count"] == 0
        assert state["threshold"] == 5
    
    @pytest.mark.asyncio
    async def test_feature_flag_disabled(self, email_service):
        """Test email sending when feature flag is disabled."""
        with patch('app.services.email_provider_service.settings') as mock_settings:
            mock_settings.enable_email_notifications = False
            
            result = await email_service.send_email(
                recipient="test@example.com",
                subject="Test",
                html="<p>Test</p>",
                text="Test"
            )
        
        assert result.success is False
        assert result.error_code == "FEATURE_DISABLED"
        assert result.should_retry is False
    
    @pytest.mark.asyncio
    async def test_circuit_breaker_disabled(self, email_service, mock_mailjet_response):
        """Test circuit breaker can be disabled via feature flag."""
        with patch('app.services.email_provider_service.settings') as mock_settings:
            mock_settings.enable_circuit_breaker = False
            
            # Manually set circuit to open
            email_service.circuit_breaker.state = "open"
            
            with patch('asyncio.to_thread', return_value=mock_mailjet_response):
                result = await email_service.send_email(
                    recipient="test@example.com",
                    subject="Test",
                    html="<p>Test</p>",
                    text="Test"
                )
            
            # Should succeed even though circuit is open
            assert result.success is True
    
    @pytest.mark.asyncio
    async def test_retry_logic_disabled(self, email_service):
        """Test retry logic can be disabled via feature flag."""
        with patch('app.services.email_provider_service.settings') as mock_settings:
            mock_settings.enable_retry_logic = False
            
            response = ProviderResponse(
                success=False,
                error_code="PROVIDER_ERROR",
                should_retry=True
            )
            
            # Should not retry when disabled
            assert email_service.should_retry(response, attempt=0) is False
            assert email_service.get_retry_delay(0) == 0
