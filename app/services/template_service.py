"""Template service for fetching, caching, and rendering notification templates."""

import json
from typing import Optional, Dict, Any
from uuid import UUID
import structlog
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from jinja2 import Template as Jinja2Template, TemplateError, Environment, StrictUndefined

from app.models import Template
from app.redis_client import get_redis_client
from app.tracing import get_tracer


logger = structlog.get_logger(__name__)
tracer = get_tracer(__name__)


class SilentUndefined(StrictUndefined):
    """Custom Jinja2 undefined class that renders missing variables as empty strings."""
    
    def __str__(self):
        """Return empty string for undefined variables."""
        return ""
    
    def __unicode__(self):
        """Return empty string for undefined variables."""
        return ""


class RenderedTemplate:
    """Container for rendered template content."""
    
    def __init__(self, subject: str, body: str):
        """Initialize rendered template.
        
        Args:
            subject: Rendered subject/title
            body: Rendered body content
        """
        self.subject = subject
        self.body = body


class TemplateService:
    """Service for managing notification templates with caching and rendering."""
    
    CACHE_TTL = 300  # 5 minutes in seconds
    CACHE_KEY_PREFIX = "template"
    SENSITIVE_FIELDS = ["password", "ssn", "credit_card", "api_key", "secret", "token"]
    
    def __init__(self, db_session: AsyncSession):
        """Initialize template service with database session.
        
        Args:
            db_session: Async SQLAlchemy database session
        """
        self.db_session = db_session
        self.jinja_env = Environment(undefined=SilentUndefined)
    
    async def get_template(self, template_id: str, channel: str) -> Optional[Template]:
        """Fetch active template by template_id and channel with Redis caching.
        
        This method implements a cache-aside pattern:
        1. Check Redis cache first
        2. If not found, query database
        3. Cache the result with 5-minute TTL
        
        Args:
            template_id: Unique identifier for the template
            channel: Notification channel (email or push)
            
        Returns:
            Template object if found and active, None otherwise
            
        Requirements: 5.2, 5.3, 28.3, 28.4
        """
        # Try to get from cache first
        cache_key = self._get_cache_key(template_id, channel)
        redis_client = await get_redis_client()
        
        cached_data = await redis_client.get(cache_key)
        if cached_data:
            # Deserialize from JSON and reconstruct Template object
            template_dict = json.loads(cached_data)
            logger.debug(
                "template_cache_hit",
                template_id=template_id,
                channel=channel
            )
            return self._dict_to_template(template_dict)
        
        # Cache miss - query database
        logger.debug(
            "template_cache_miss",
            template_id=template_id,
            channel=channel
        )
        
        query = select(Template).where(
            Template.template_id == template_id,
            Template.channel == channel,
            Template.is_active == True
        )
        result = await self.db_session.execute(query)
        template = result.scalar_one_or_none()
        
        if template:
            # Cache the template
            await self._cache_template(template)
            logger.info(
                "template_fetched_from_database",
                template_id=template_id,
                channel=channel,
                version=template.version
            )
        else:
            logger.warning(
                "template_not_found",
                template_id=template_id,
                channel=channel
            )
        
        return template
    
    async def invalidate_cache(self, template_id: str, channel: str) -> None:
        """Invalidate cached template.
        
        This should be called when a template is updated to ensure
        the cache doesn't serve stale data.
        
        Args:
            template_id: Unique identifier for the template
            channel: Notification channel (email or push)
            
        Requirements: 28.4
        """
        cache_key = self._get_cache_key(template_id, channel)
        redis_client = await get_redis_client()
        await redis_client.delete(cache_key)
    
    def _get_cache_key(self, template_id: str, channel: str) -> str:
        """Generate Redis cache key for template.
        
        Args:
            template_id: Unique identifier for the template
            channel: Notification channel
            
        Returns:
            Redis cache key in format "template:{template_id}:{channel}"
        """
        return f"{self.CACHE_KEY_PREFIX}:{template_id}:{channel}"
    
    async def _cache_template(self, template: Template) -> None:
        """Store template in Redis cache with TTL.
        
        Args:
            template: Template object to cache
        """
        cache_key = self._get_cache_key(template.template_id, template.channel)
        redis_client = await get_redis_client()
        
        # Serialize template to JSON
        template_dict = self._template_to_dict(template)
        template_json = json.dumps(template_dict)
        
        # Store with TTL
        await redis_client.setex(cache_key, self.CACHE_TTL, template_json)
    
    def _template_to_dict(self, template: Template) -> Dict[str, Any]:
        """Convert Template object to dictionary for caching.
        
        Args:
            template: Template object
            
        Returns:
            Dictionary representation of template
        """
        return {
            "id": str(template.id),
            "template_id": template.template_id,
            "channel": template.channel,
            "subject": template.subject,
            "body": template.body,
            "metadata": template.metadata,
            "version": template.version,
            "is_active": template.is_active,
            "created_at": template.created_at.isoformat() if template.created_at else None,
            "updated_at": template.updated_at.isoformat() if template.updated_at else None,
        }
    
    def _dict_to_template(self, template_dict: Dict[str, Any]) -> Template:
        """Reconstruct Template object from dictionary.
        
        Args:
            template_dict: Dictionary representation of template
            
        Returns:
            Template object
        """
        template = Template()
        template.id = UUID(template_dict["id"])
        template.template_id = template_dict["template_id"]
        template.channel = template_dict["channel"]
        template.subject = template_dict["subject"]
        template.body = template_dict["body"]
        template.metadata = template_dict["metadata"]
        template.version = template_dict["version"]
        template.is_active = template_dict["is_active"]
        return template
    
    def render_template(self, template: Template, data: Dict[str, Any]) -> RenderedTemplate:
        """Render template with variable substitution using Jinja2.
        
        This method:
        1. Sanitizes template data to remove sensitive fields
        2. Renders subject and body with Jinja2
        3. Handles missing variables gracefully (renders as empty string)
        
        Args:
            template: Template object to render
            data: Dictionary of variables for substitution
            
        Returns:
            RenderedTemplate with subject and body
            
        Raises:
            TemplateError: If template syntax is invalid
            
        Requirements: 5.3, 16.1, 16.2, 16.4, 16.5, 23.3
        """
        with tracer.start_as_current_span("render_template") as span:
            # Set span attributes
            span.set_attribute("template.id", template.template_id)
            span.set_attribute("template.channel", template.channel)
            span.set_attribute("template.version", template.version)
            
            try:
                # Sanitize data to remove sensitive fields
                sanitized_data = self._sanitize_template_data(data)
                
                # Render subject with error handling for undefined variables
                rendered_subject = self._safe_render(template.subject, sanitized_data)
                
                # Render body with error handling for undefined variables
                rendered_body = self._safe_render(template.body, sanitized_data)
                
                logger.info(
                    "template_rendered",
                    template_id=template.template_id,
                    channel=template.channel,
                    data_keys=list(data.keys())
                )
                
                span.set_attribute("template.render.success", True)
                return RenderedTemplate(subject=rendered_subject, body=rendered_body)
            
            except TemplateError as e:
                logger.error(
                    "template_rendering_failed",
                    template_id=template.template_id,
                    channel=template.channel,
                    error=str(e),
                    error_type=type(e).__name__
                )
                span.set_attribute("template.render.success", False)
                span.set_attribute("template.render.error", str(e))
                raise
    
    def _safe_render(self, template_string: str, data: Dict[str, Any]) -> str:
        """Safely render a template string with undefined variable handling.
        
        Args:
            template_string: The template string to render
            data: Dictionary of variables for substitution
            
        Returns:
            Rendered string with undefined variables as empty strings
        """
        try:
            # Try with strict undefined first to catch real template errors
            strict_env = Environment(undefined=StrictUndefined)
            template = strict_env.from_string(template_string)
            return template.render(**data)
        except Exception:
            # If there are undefined variables, use silent undefined
            template = self.jinja_env.from_string(template_string)
            return template.render(**data)
    
    def _sanitize_template_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Sanitize template data to remove sensitive fields.
        
        This prevents sensitive information from being logged or exposed
        in rendered templates.
        
        Args:
            data: Original template data
            
        Returns:
            Sanitized copy of data with sensitive fields redacted
            
        Requirements: 16.5
        """
        sanitized = data.copy()
        
        for field in self.SENSITIVE_FIELDS:
            if field in sanitized:
                sanitized[field] = "[REDACTED]"
        
        # Also check nested dictionaries
        for key, value in sanitized.items():
            if isinstance(value, dict):
                sanitized[key] = self._sanitize_template_data(value)
        
        return sanitized
