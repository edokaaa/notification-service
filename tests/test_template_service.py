"""Unit tests for template service."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from app.services.template_service import TemplateService, RenderedTemplate
from app.models import Template


class TestTemplateRendering:
    """Tests for template rendering functionality."""
    
    @pytest.fixture
    def mock_db_session(self):
        """Create mock database session."""
        return AsyncMock()
    
    @pytest.fixture
    def template_service(self, mock_db_session):
        """Create template service instance."""
        return TemplateService(mock_db_session)
    
    @pytest.fixture
    def sample_template(self):
        """Create sample template for testing."""
        template = Template()
        template.id = uuid4()
        template.template_id = "welcome_email"
        template.channel = "email"
        template.subject = "Welcome {{name}}!"
        template.body = "Hello {{name}}, your verification code is {{code}}."
        template.metadata = {}
        template.version = 1
        template.is_active = True
        return template
    
    def test_render_template_with_all_variables(self, template_service, sample_template):
        """Test rendering template with all variables present.
        
        Requirements: 16.1
        """
        data = {
            "name": "John Doe",
            "code": "123456"
        }
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome John Doe!"
        assert result.body == "Hello John Doe, your verification code is 123456."
    
    def test_render_template_with_missing_variables(self, template_service, sample_template):
        """Test rendering template with missing variables renders as empty string.
        
        Requirements: 16.1, 16.2
        """
        data = {
            "name": "John Doe"
            # Missing 'code' variable
        }
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome John Doe!"
        # Missing variable should render as empty string
        assert result.body == "Hello John Doe, your verification code is ."
    
    def test_render_template_with_all_missing_variables(self, template_service, sample_template):
        """Test rendering template with all variables missing."""
        data = {}
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome !"
        assert result.body == "Hello , your verification code is ."
    
    def test_render_template_with_extra_variables(self, template_service, sample_template):
        """Test rendering template ignores extra variables not in template."""
        data = {
            "name": "John Doe",
            "code": "123456",
            "extra_field": "ignored"
        }
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome John Doe!"
        assert result.body == "Hello John Doe, your verification code is 123456."
    
    def test_sanitize_sensitive_fields(self, template_service, sample_template):
        """Test sanitization of sensitive fields before rendering.
        
        Requirements: 16.2
        """
        data = {
            "name": "John Doe",
            "code": "123456",
            "password": "secret123",
            "api_key": "sk_live_12345"
        }
        
        # Create template with sensitive field
        sample_template.body = "Hello {{name}}, code: {{code}}, password: {{password}}, key: {{api_key}}"
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        # Sensitive fields should be redacted
        assert "[REDACTED]" in result.body
        assert "secret123" not in result.body
        assert "sk_live_12345" not in result.body
        # Non-sensitive fields should be present
        assert "John Doe" in result.body
        assert "123456" in result.body
    
    def test_sanitize_nested_sensitive_fields(self, template_service, sample_template):
        """Test sanitization of sensitive fields in nested dictionaries."""
        data = {
            "name": "John Doe",
            "user": {
                "email": "john@example.com",
                "password": "secret123"
            }
        }
        
        # Create template with nested field
        sample_template.body = "Hello {{name}}, email: {{user.email}}, password: {{user.password}}"
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        # Nested sensitive field should be redacted
        assert "[REDACTED]" in result.body or "secret123" not in result.body
    
    def test_sanitize_all_sensitive_field_types(self, template_service):
        """Test all sensitive field types are sanitized."""
        data = {
            "password": "pass123",
            "ssn": "123-45-6789",
            "credit_card": "4111111111111111",
            "api_key": "key123",
            "secret": "secret123",
            "token": "token123"
        }
        
        sanitized = template_service._sanitize_template_data(data)
        
        # All sensitive fields should be redacted
        assert sanitized["password"] == "[REDACTED]"
        assert sanitized["ssn"] == "[REDACTED]"
        assert sanitized["credit_card"] == "[REDACTED]"
        assert sanitized["api_key"] == "[REDACTED]"
        assert sanitized["secret"] == "[REDACTED]"
        assert sanitized["token"] == "[REDACTED]"
    
    def test_render_template_with_special_characters(self, template_service, sample_template):
        """Test rendering template with special characters in data."""
        data = {
            "name": "John O'Brien",
            "code": "ABC-123"
        }
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome John O'Brien!"
        assert "John O'Brien" in result.body
        assert "ABC-123" in result.body
    
    def test_render_template_with_unicode_characters(self, template_service, sample_template):
        """Test rendering template with unicode characters."""
        data = {
            "name": "José García",
            "code": "123456"
        }
        
        result = template_service.render_template(sample_template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Welcome José García!"
        assert "José García" in result.body
    
    def test_render_template_preserves_original_data(self, template_service, sample_template):
        """Test that rendering doesn't modify original data dictionary."""
        data = {
            "name": "John Doe",
            "code": "123456",
            "password": "secret"
        }
        
        original_data = data.copy()
        template_service.render_template(sample_template, data)
        
        # Original data should be unchanged
        assert data == original_data
    
    def test_render_push_notification_template(self, template_service):
        """Test rendering push notification template."""
        template = Template()
        template.id = uuid4()
        template.template_id = "trip_update"
        template.channel = "push"
        template.subject = "Trip Update"
        template.body = "Your trip to {{destination}} has started."
        template.metadata = {}
        template.version = 1
        template.is_active = True
        
        data = {
            "destination": "Downtown"
        }
        
        result = template_service.render_template(template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Trip Update"
        assert result.body == "Your trip to Downtown has started."
    
    def test_render_template_with_numeric_values(self, template_service):
        """Test rendering template with numeric values."""
        template = Template()
        template.id = uuid4()
        template.template_id = "receipt"
        template.channel = "email"
        template.subject = "Receipt #{{order_id}}"
        template.body = "Total: ${{amount}}"
        template.metadata = {}
        template.version = 1
        template.is_active = True
        
        data = {
            "order_id": 12345,
            "amount": 99.99
        }
        
        result = template_service.render_template(template, data)
        
        assert isinstance(result, RenderedTemplate)
        assert result.subject == "Receipt #12345"
        assert result.body == "Total: $99.99"

