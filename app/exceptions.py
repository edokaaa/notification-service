"""Custom exceptions for the notification service."""


class NotificationServiceError(Exception):
    """Base exception for notification service errors."""
    
    def __init__(self, message: str, code: str = "INTERNAL_ERROR"):
        self.message = message
        self.code = code
        super().__init__(self.message)


class ChannelDisabledError(NotificationServiceError):
    """Raised when user has disabled a notification channel."""
    
    def __init__(self, message: str):
        super().__init__(message, code="CHANNEL_DISABLED")


class RateLimitExceededError(NotificationServiceError):
    """Raised when rate limit is exceeded."""
    
    def __init__(self, message: str, retry_after: int = 0):
        super().__init__(message, code="RATE_LIMIT_EXCEEDED")
        self.retry_after = retry_after


class TemplateNotFoundError(NotificationServiceError):
    """Raised when template is not found."""
    
    def __init__(self, message: str):
        super().__init__(message, code="TEMPLATE_NOT_FOUND")


class AuthenticationError(NotificationServiceError):
    """Raised when authentication fails."""
    
    def __init__(self, message: str):
        super().__init__(message, code="INVALID_TOKEN")


class AuthorizationError(NotificationServiceError):
    """Raised when authorization fails."""
    
    def __init__(self, message: str):
        super().__init__(message, code="FORBIDDEN")


class ProviderError(NotificationServiceError):
    """Raised when external provider fails."""
    
    def __init__(self, message: str, provider: str = None):
        super().__init__(message, code="PROVIDER_ERROR")
        self.provider = provider


class DatabaseError(NotificationServiceError):
    """Raised when database operation fails."""
    
    def __init__(self, message: str):
        super().__init__(message, code="DATABASE_ERROR")


class RedisError(NotificationServiceError):
    """Raised when Redis operation fails."""
    
    def __init__(self, message: str):
        super().__init__(message, code="REDIS_ERROR")
