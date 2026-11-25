"""Global pytest fixtures and configuration for AgriRisk AI test suite.
"""
import pytest
from backend.config import settings
from backend.pricing.config import pricing_config

@pytest.fixture(autouse=True)
def default_test_settings(monkeypatch, request):
    """
    Ensure BACKTEST_MODE is enabled by default for existing test suite assertions
    that test historical dates (e.g. 2024-06-20), unless explicitly overridden by a test.
    Also creates a mock authenticated user in SessionLocal for endpoints requiring profile/consent,
    except for auth test suites that test registration and session authentication directly.
    """
    monkeypatch.setattr(settings, "BACKTEST_MODE", True)
    # Also patch pricing_config default instance if imported directly
    object.__setattr__(pricing_config, "backtest_mode", True)

    is_auth_test = "test_auth" in str(getattr(request, "fspath", "")) or "test_profile_api" in str(getattr(request, "fspath", ""))
    if not is_auth_test:
        from backend.api.auth import get_current_user_optional, get_current_user
        from backend.pricing.models import UserModel
        from datetime import datetime, timezone

        test_user = UserModel(
            id="test-user-id",
            name="Test Farmer",
            email="farmer@test.com",
            password_hash="argon2id$mock$hash",
            role="farmer",
            created_at=datetime.now(timezone.utc),
            consent_at=datetime.now(timezone.utc),
            consent_text_version="v1.0",
            age=35,
            gender="Male",
            mobile="9876543210",
            preferred_language="en",
            land_reference="Gat 123",
        )

        from backend.api.routes import get_current_user_optional as routes_get_user_opt
        from backend.main import app
        app.dependency_overrides[get_current_user_optional] = lambda: test_user
        app.dependency_overrides[get_current_user] = lambda: test_user
        app.dependency_overrides[routes_get_user_opt] = lambda: test_user

        yield

        app.dependency_overrides.pop(get_current_user_optional, None)
        app.dependency_overrides.pop(get_current_user, None)
        app.dependency_overrides.pop(routes_get_user_opt, None)
    else:
        yield

    object.__setattr__(pricing_config, "backtest_mode", False)
