"""
Unit tests for Auth Service

Tests JWT validation, user context extraction, and authorization logic.
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4, UUID

import jwt

from app.services.auth_service import (
    AuthService,
    TokenPayload,
    UserContext,
    AuthenticationError,
    AuthorizationError,
)
from app.config import settings


@pytest.fixture
def auth_service():
    """Provide an AuthService instance."""
    return AuthService()


@pytest.fixture
def valid_user_token():
    """Generate a valid user JWT token."""
    user_id = uuid4()
    payload = {
        "sub": str(user_id),
        "role": "user",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=1)
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, user_id


@pytest.fixture
def valid_admin_token():
    """Generate a valid admin JWT token."""
    user_id = uuid4()
    payload = {
        "sub": str(user_id),
        "role": "admin",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=1)
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, user_id


@pytest.fixture
def valid_service_token():
    """Generate a valid service JWT token."""
    payload = {
        "sub": "notification-service",
        "role": "service",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(minutes=5)
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token


class TestJWTValidation:
    """Test JWT token validation."""
    
    def test_validate_valid_token(self, auth_service, valid_user_token):
        """Test validation of a valid JWT token."""
        token, user_id = valid_user_token
        
        payload = auth_service.validate_jwt(token)
        
        assert isinstance(payload, TokenPayload)
        assert payload.sub == str(user_id)
        assert payload.role == "user"
        assert isinstance(payload.exp, datetime)
    
    def test_validate_expired_token(self, auth_service):
        """Test validation fails for expired token."""
        user_id = uuid4()
        payload = {
            "sub": str(user_id),
            "role": "user",
            "exp": datetime.utcnow() - timedelta(hours=1)  # Expired
        }
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Token has expired"):
            auth_service.validate_jwt(token)
    
    def test_validate_invalid_signature(self, auth_service):
        """Test validation fails for invalid signature."""
        user_id = uuid4()
        payload = {
            "sub": str(user_id),
            "role": "user",
            "exp": datetime.utcnow() + timedelta(hours=1)
        }
        # Sign with wrong secret
        token = jwt.encode(payload, "wrong_secret", algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Invalid token signature"):
            auth_service.validate_jwt(token)
    
    def test_validate_missing_sub_claim(self, auth_service):
        """Test validation fails when 'sub' claim is missing."""
        payload = {
            "role": "user",
            "exp": datetime.utcnow() + timedelta(hours=1)
        }
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Token missing 'sub' claim"):
            auth_service.validate_jwt(token)
    
    def test_validate_missing_role_claim(self, auth_service):
        """Test validation fails when 'role' claim is missing."""
        user_id = uuid4()
        payload = {
            "sub": str(user_id),
            "exp": datetime.utcnow() + timedelta(hours=1)
        }
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Token missing 'role' claim"):
            auth_service.validate_jwt(token)
    
    def test_validate_missing_exp_claim(self, auth_service):
        """Test validation fails when 'exp' claim is missing."""
        user_id = uuid4()
        payload = {
            "sub": str(user_id),
            "role": "user"
        }
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Token missing 'exp' claim"):
            auth_service.validate_jwt(token)
    
    def test_validate_malformed_token(self, auth_service):
        """Test validation fails for malformed token."""
        with pytest.raises(AuthenticationError, match="Token decode failed"):
            auth_service.validate_jwt("not.a.valid.token")


class TestUserContextExtraction:
    """Test user context extraction from JWT."""
    
    def test_extract_user_context_from_user_token(self, auth_service, valid_user_token):
        """Test extracting user context from user token."""
        token, user_id = valid_user_token
        
        context = auth_service.extract_user_context(token)
        
        assert isinstance(context, UserContext)
        assert context.user_id == user_id
        assert context.role == "user"
        assert context.is_service is False
    
    def test_extract_user_context_from_admin_token(self, auth_service, valid_admin_token):
        """Test extracting user context from admin token."""
        token, user_id = valid_admin_token
        
        context = auth_service.extract_user_context(token)
        
        assert isinstance(context, UserContext)
        assert context.user_id == user_id
        assert context.role == "admin"
        assert context.is_service is False
    
    def test_extract_user_context_from_service_token(self, auth_service, valid_service_token):
        """Test extracting user context from service token."""
        token = valid_service_token
        
        context = auth_service.extract_user_context(token)
        
        assert isinstance(context, UserContext)
        assert context.role == "service"
        assert context.is_service is True
        # Service tokens use placeholder UUID
        assert context.user_id == UUID("00000000-0000-0000-0000-000000000000")
    
    def test_extract_user_context_invalid_user_id_format(self, auth_service):
        """Test extraction fails for invalid user_id format."""
        payload = {
            "sub": "not-a-uuid",
            "role": "user",
            "exp": datetime.utcnow() + timedelta(hours=1)
        }
        token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
        
        with pytest.raises(AuthenticationError, match="Invalid user_id format"):
            auth_service.extract_user_context(token)


class TestAuthorization:
    """Test authorization checks."""
    
    def test_user_can_access_own_resource(self, auth_service):
        """Test user can access their own resource."""
        user_id = uuid4()
        context = UserContext(user_id=user_id, role="user", is_service=False)
        
        # Should not raise exception
        result = auth_service.check_authorization(context, user_id)
        assert result is True
    
    def test_user_cannot_access_other_user_resource(self, auth_service):
        """Test user cannot access another user's resource."""
        user_id = uuid4()
        other_user_id = uuid4()
        context = UserContext(user_id=user_id, role="user", is_service=False)
        
        with pytest.raises(AuthorizationError, match="not authorized"):
            auth_service.check_authorization(context, other_user_id)
    
    def test_admin_can_access_any_resource(self, auth_service):
        """Test admin can access any user's resource."""
        admin_id = uuid4()
        other_user_id = uuid4()
        context = UserContext(user_id=admin_id, role="admin", is_service=False)
        
        # Should not raise exception
        result = auth_service.check_authorization(context, other_user_id)
        assert result is True
    
    def test_service_can_access_any_resource(self, auth_service):
        """Test service can access any user's resource."""
        user_id = uuid4()
        context = UserContext(
            user_id=UUID("00000000-0000-0000-0000-000000000000"),
            role="service",
            is_service=True
        )
        
        # Should not raise exception
        result = auth_service.check_authorization(context, user_id)
        assert result is True


class TestServiceJWTGeneration:
    """Test service-to-service JWT generation."""
    
    def test_generate_service_jwt(self, auth_service):
        """Test generating a service JWT token."""
        token = auth_service.generate_service_jwt()
        
        assert isinstance(token, str)
        assert len(token) > 0
        
        # Validate the generated token
        payload = auth_service.validate_jwt(token)
        assert payload.sub == "notification-service"
        assert payload.role == "service"
    
    def test_generate_service_jwt_with_custom_name(self, auth_service):
        """Test generating a service JWT with custom service name."""
        token = auth_service.generate_service_jwt(service_name="custom-service")
        
        payload = auth_service.validate_jwt(token)
        assert payload.sub == "custom-service"
        assert payload.role == "service"
    
    def test_generated_service_jwt_is_short_lived(self, auth_service):
        """Test that generated service JWT has short expiration."""
        token = auth_service.generate_service_jwt()
        
        # Decode without verification to check expiration
        decoded = jwt.decode(token, options={"verify_signature": False})
        exp_timestamp = decoded["exp"]
        iat_timestamp = decoded["iat"]
        
        # Token should expire in 5 minutes (300 seconds)
        duration = exp_timestamp - iat_timestamp
        assert duration == 300  # 5 minutes
