"""Integration tests for API endpoints."""

import uuid
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import settings
from app.models import Base, DeliveryLog, Template, UserPreference
from app.services.auth_service import auth_service


# Test database setup
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

TestingSessionLocal = sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


@pytest_asyncio.fixture
async def test_db():
    """Create test database and tables."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    async with TestingSessionLocal() as session:
        yield session
    
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def redis_test_client():
    """Provide mock Redis client for testing."""
    mock_redis = AsyncMock()
    mock_redis.ping.return_value = True
    mock_redis.incr.return_value = 1
    mock_redis.expire.return_value = True
    mock_redis.ttl.return_value = 600
    yield mock_redis


@pytest.fixture
def test_client(test_db, redis_test_client):
    """Create test client with dependency overrides."""
    # Import here to avoid circular dependency issues
    from app.main import app
    from app.database import get_db
    from app.redis_client import get_redis
    
    async def override_get_db():
        yield test_db
    
    async def override_get_redis():
        yield redis_test_client
    
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    
    with TestClient(app) as client:
        yield client
    
    app.dependency_overrides.clear()


@pytest.fixture
def valid_jwt_token():
    """Generate a valid JWT token for testing."""
    return auth_service.generate_service_jwt("test-service")


@pytest.fixture
def user_jwt_token():
    """Generate a user JWT token for testing."""
    user_id = "550e8400-e29b-41d4-a716-446655440000"
    payload = {
        "sub": user_id,
        "role": "user",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=1)
    }
    import jwt
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


@pytest.fixture
def admin_jwt_token():
    """Generate an admin JWT token for testing."""
    user_id = "660e8400-e29b-41d4-a716-446655440001"
    payload = {
        "sub": user_id,
        "role": "admin",
        "iat": datetime.utcnow(),
        "exp": datetime.utcnow() + timedelta(hours=1)
    }
    import jwt
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


class TestNotifyEndpoint:
    """Tests for POST /notify endpoint."""
    
    @pytest.mark.asyncio
    async def test_send_notification_success(
        self, test_client, test_db, redis_test_client, valid_jwt_token
    ):
        """Test successful notification queuing."""
        # Create a test template
        template = Template(
            template_id="welcome_email",
            channel="email",
            subject="Welcome!",
            body="Hello {name}",
            is_active=True
        )
        test_db.add(template)
        await test_db.commit()
        
        # Mock Celery task
        with patch("app.routers.notifications.celery_app.send_task") as mock_task:
            response = test_client.post(
                "/notify",
                json={
                    "user_id": "550e8400-e29b-41d4-a716-446655440000",
                    "template_id": "welcome_email",
                    "channel": "email",
                    "data": {"name": "John"},
                    "priority": "high"
                },
                headers={"Authorization": f"Bearer {valid_jwt_token}"}
            )
        
        assert response.status_code == 200
        data = response.json()
        assert "notification_id" in data
        assert data["status"] == "queued"
        assert data["channel"] == "email"
        assert "queued_at" in data
        
        # Verify Celery task was queued
        mock_task.assert_called_once()
        call_kwargs = mock_task.call_args[1]
        assert call_kwargs["queue"] == "notifications.high"
        assert call_kwargs["priority"] == 9
    
    @pytest.mark.asyncio
    async def test_send_notification_channel_disabled(
        self, test_client, test_db, redis_test_client, valid_jwt_token
    ):
        """Test notification with disabled channel."""
        user_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        
        # Create user preference with email disabled
        preference = UserPreference(
            user_id=user_id,
            channel="email",
            enabled=False
        )
        test_db.add(preference)
        await test_db.commit()
        
        response = test_client.post(
            "/notify",
            json={
                "user_id": str(user_id),
                "template_id": "welcome_email",
                "channel": "email",
                "data": {"name": "John"}
            },
            headers={"Authorization": f"Bearer {valid_jwt_token}"}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "CHANNEL_DISABLED"
    
    @pytest.mark.asyncio
    async def test_send_notification_rate_limit_exceeded(
        self, test_client, test_db, redis_test_client, valid_jwt_token
    ):
        """Test notification with rate limit exceeded."""
        # Mock rate limit exceeded
        redis_test_client.incr.return_value = 101  # Over limit
        
        response = test_client.post(
            "/notify",
            json={
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "template_id": "welcome_email",
                "channel": "email",
                "data": {"name": "John"}
            },
            headers={"Authorization": f"Bearer {valid_jwt_token}"}
        )
        
        assert response.status_code == 429
        data = response.json()
        assert data["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        assert "retry_after" in data["error"]["details"]
    
    @pytest.mark.asyncio
    async def test_send_notification_invalid_request(
        self, test_client, valid_jwt_token
    ):
        """Test notification with invalid request body."""
        response = test_client.post(
            "/notify",
            json={
                "user_id": "invalid-uuid",
                "template_id": "welcome_email",
                "channel": "email"
            },
            headers={"Authorization": f"Bearer {valid_jwt_token}"}
        )
        
        assert response.status_code == 400
        data = response.json()
        assert data["error"]["code"] == "INVALID_REQUEST"
    
    @pytest.mark.asyncio
    async def test_send_notification_missing_auth(self, test_client):
        """Test notification without authentication."""
        response = test_client.post(
            "/notify",
            json={
                "user_id": "550e8400-e29b-41d4-a716-446655440000",
                "template_id": "welcome_email",
                "channel": "email",
                "data": {"name": "John"}
            }
        )
        
        assert response.status_code == 401
        data = response.json()
        assert data["error"]["code"] == "INVALID_TOKEN"


class TestHealthEndpoint:
    """Tests for GET /health endpoint."""
    
    @pytest.mark.asyncio
    async def test_health_check_all_healthy(
        self, test_client, test_db, redis_test_client
    ):
        """Test health check when all services are healthy."""
        # Mock Celery inspect
        with patch("app.routers.health.celery_app.control.inspect") as mock_inspect:
            mock_inspect.return_value.active.return_value = {"worker1": []}
            
            response = test_client.get("/health")
        
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert data["checks"]["database"] == "ok"
        assert data["checks"]["redis"] == "ok"
        assert data["checks"]["celery"] == "ok"
        assert "timestamp" in data
    
    @pytest.mark.asyncio
    async def test_health_check_redis_failed(
        self, test_client, test_db, redis_test_client
    ):
        """Test health check when Redis is down."""
        # Mock Redis failure
        redis_test_client.ping.side_effect = Exception("Connection refused")
        
        with patch("app.routers.health.celery_app.control.inspect") as mock_inspect:
            mock_inspect.return_value.active.return_value = {"worker1": []}
            
            response = test_client.get("/health")
        
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["checks"]["redis"] == "failed"
    
    @pytest.mark.asyncio
    async def test_health_check_no_workers(
        self, test_client, test_db, redis_test_client
    ):
        """Test health check when no Celery workers are active."""
        # Mock no active workers
        with patch("app.routers.health.celery_app.control.inspect") as mock_inspect:
            mock_inspect.return_value.active.return_value = None
            
            response = test_client.get("/health")
        
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "unhealthy"
        assert data["checks"]["celery"] == "failed"


class TestDeliveryLogsEndpoint:
    """Tests for GET /delivery-logs/{user_id} endpoint."""
    
    @pytest.mark.asyncio
    async def test_get_delivery_logs_success(
        self, test_client, test_db, user_jwt_token
    ):
        """Test successful retrieval of delivery logs."""
        user_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        
        # Create test delivery logs
        log1 = DeliveryLog(
            user_id=user_id,
            template_id="welcome_email",
            channel="email",
            provider="mailjet",
            status="sent",
            sent_at=datetime.utcnow(),
            provider_message_id="msg-123"
        )
        log2 = DeliveryLog(
            user_id=user_id,
            template_id="trip_update",
            channel="push",
            provider="onesignal",
            status="sent",
            sent_at=datetime.utcnow()
        )
        test_db.add_all([log1, log2])
        await test_db.commit()
        
        response = test_client.get(
            f"/delivery-logs/{user_id}",
            headers={"Authorization": f"Bearer {user_jwt_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["user_id"] == str(user_id)
        assert data["total"] == 2
        assert len(data["logs"]) == 2
    
    @pytest.mark.asyncio
    async def test_get_delivery_logs_with_filters(
        self, test_client, test_db, user_jwt_token
    ):
        """Test delivery logs with channel filter."""
        user_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        
        # Create test delivery logs
        log1 = DeliveryLog(
            user_id=user_id,
            template_id="welcome_email",
            channel="email",
            provider="mailjet",
            status="sent"
        )
        log2 = DeliveryLog(
            user_id=user_id,
            template_id="trip_update",
            channel="push",
            provider="onesignal",
            status="sent"
        )
        test_db.add_all([log1, log2])
        await test_db.commit()
        
        response = test_client.get(
            f"/delivery-logs/{user_id}?channel=email",
            headers={"Authorization": f"Bearer {user_jwt_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert data["logs"][0]["channel"] == "email"
    
    @pytest.mark.asyncio
    async def test_get_delivery_logs_unauthorized(
        self, test_client, test_db, user_jwt_token
    ):
        """Test accessing logs for different user (unauthorized)."""
        # Try to access logs for a different user
        other_user_id = "660e8400-e29b-41d4-a716-446655440001"
        
        response = test_client.get(
            f"/delivery-logs/{other_user_id}",
            headers={"Authorization": f"Bearer {user_jwt_token}"}
        )
        
        assert response.status_code == 403
        data = response.json()
        assert data["error"]["code"] == "FORBIDDEN"
    
    @pytest.mark.asyncio
    async def test_get_delivery_logs_admin_access(
        self, test_client, test_db, admin_jwt_token
    ):
        """Test admin can access any user's logs."""
        user_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        
        # Create test delivery log
        log = DeliveryLog(
            user_id=user_id,
            template_id="welcome_email",
            channel="email",
            provider="mailjet",
            status="sent"
        )
        test_db.add(log)
        await test_db.commit()
        
        response = test_client.get(
            f"/delivery-logs/{user_id}",
            headers={"Authorization": f"Bearer {admin_jwt_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
    
    @pytest.mark.asyncio
    async def test_get_delivery_logs_pagination(
        self, test_client, test_db, user_jwt_token
    ):
        """Test pagination of delivery logs."""
        user_id = uuid.UUID("550e8400-e29b-41d4-a716-446655440000")
        
        # Create multiple test delivery logs
        for i in range(10):
            log = DeliveryLog(
                user_id=user_id,
                template_id=f"template_{i}",
                channel="email",
                provider="mailjet",
                status="sent"
            )
            test_db.add(log)
        await test_db.commit()
        
        # Test first page
        response = test_client.get(
            f"/delivery-logs/{user_id}?limit=5&offset=0",
            headers={"Authorization": f"Bearer {user_jwt_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 10
        assert len(data["logs"]) == 5
        
        # Test second page
        response = test_client.get(
            f"/delivery-logs/{user_id}?limit=5&offset=5",
            headers={"Authorization": f"Bearer {user_jwt_token}"}
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 10
        assert len(data["logs"]) == 5
