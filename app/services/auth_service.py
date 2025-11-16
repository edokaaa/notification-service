"""JWT authentication service for token validation and authorization."""

from datetime import datetime, timedelta
from typing import Optional
from uuid import UUID

import jwt
from pydantic import BaseModel, ValidationError

from app.config import settings


class TokenPayload(BaseModel):
    """JWT token payload structure."""
    
    sub: str  # Subject (user_id or service name)
    role: str  # User role (user, admin, service)
    exp: datetime  # Expiration timestamp
    iat: Optional[datetime] = None  # Issued at timestamp


class UserContext(BaseModel):
    """User context extracted from JWT."""
    
    user_id: UUID
    role: str
    is_service: bool = False


class AuthenticationError(Exception):
    """Raised when JWT validation fails."""
    
    pass


class AuthorizationError(Exception):
    """Raised when user is not authorized for a resource."""
    
    pass


class AuthService:
    """Service for JWT authentication and authorization."""
    
    def __init__(self):
        """Initialize auth service with JWT configuration."""
        self.jwt_secret = settings.jwt_secret
        self.jwt_algorithm = settings.jwt_algorithm
    
    def validate_jwt(self, token: str) -> TokenPayload:
        """
        Validate JWT signature and expiration.
        
        Args:
            token: JWT token string
            
        Returns:
            TokenPayload with decoded claims
            
        Raises:
            AuthenticationError: If token is invalid or expired
        """
        try:
            # Decode and verify JWT
            payload = jwt.decode(
                token,
                self.jwt_secret,
                algorithms=[self.jwt_algorithm]
            )
            
            # Validate required fields
            if "sub" not in payload:
                raise AuthenticationError("Token missing 'sub' claim")
            
            if "role" not in payload:
                raise AuthenticationError("Token missing 'role' claim")
            
            if "exp" not in payload:
                raise AuthenticationError("Token missing 'exp' claim")
            
            # Parse payload into TokenPayload model
            token_payload = TokenPayload(
                sub=payload["sub"],
                role=payload["role"],
                exp=datetime.fromtimestamp(payload["exp"]),
                iat=datetime.fromtimestamp(payload["iat"]) if "iat" in payload else None
            )
            
            return token_payload
            
        except jwt.ExpiredSignatureError:
            raise AuthenticationError("Token has expired")
        except jwt.InvalidSignatureError:
            raise AuthenticationError("Invalid token signature")
        except jwt.DecodeError:
            raise AuthenticationError("Token decode failed")
        except ValidationError as e:
            raise AuthenticationError(f"Invalid token payload: {e}")
        except Exception as e:
            raise AuthenticationError(f"Token validation failed: {e}")
    
    def extract_user_context(self, token: str) -> UserContext:
        """
        Extract user context from JWT token.
        
        Args:
            token: JWT token string
            
        Returns:
            UserContext with user_id and role
            
        Raises:
            AuthenticationError: If token is invalid or cannot extract context
        """
        # Validate token first
        payload = self.validate_jwt(token)
        
        # Check if this is a service token
        is_service = payload.role == "service"
        
        # For service tokens, sub is the service name, not a UUID
        if is_service:
            # Service tokens don't have a user_id, use a placeholder
            # In practice, service calls should be handled differently
            return UserContext(
                user_id=UUID("00000000-0000-0000-0000-000000000000"),
                role=payload.role,
                is_service=True
            )
        
        # For user tokens, sub should be a valid UUID
        try:
            user_id = UUID(payload.sub)
        except ValueError:
            raise AuthenticationError(f"Invalid user_id format in token: {payload.sub}")
        
        return UserContext(
            user_id=user_id,
            role=payload.role,
            is_service=False
        )
    
    def check_authorization(
        self,
        user_context: UserContext,
        resource_user_id: UUID
    ) -> bool:
        """
        Check if user is authorized to access a resource.
        
        For delivery logs, users can only access their own logs unless they are admin.
        
        Args:
            user_context: User context from JWT
            resource_user_id: User ID of the resource being accessed
            
        Returns:
            True if authorized, False otherwise
            
        Raises:
            AuthorizationError: If user is not authorized
        """
        # Admin role can access any resource
        if user_context.role == "admin":
            return True
        
        # Service role can access any resource
        if user_context.is_service:
            return True
        
        # Regular users can only access their own resources
        if user_context.user_id == resource_user_id:
            return True
        
        raise AuthorizationError(
            f"User {user_context.user_id} not authorized to access "
            f"resource for user {resource_user_id}"
        )
    
    def generate_service_jwt(self, service_name: str = "notification-service") -> str:
        """
        Generate a service-to-service JWT token.
        
        Used for authenticated calls to other microservices (e.g., User Management Service).
        
        Args:
            service_name: Name of the service making the request
            
        Returns:
            JWT token string
        """
        now = datetime.utcnow()
        payload = {
            "sub": service_name,
            "role": "service",
            "iat": now,
            "exp": now + timedelta(minutes=5)  # Short-lived token
        }
        
        token = jwt.encode(
            payload,
            self.jwt_secret,
            algorithm=self.jwt_algorithm
        )
        
        return token


# Global auth service instance
auth_service = AuthService()
