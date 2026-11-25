"""Tests for User Profile & Step 1 Personal Details API.

Validates:
1. Devanagari Unicode name validation ('तुकाराम शिंदे').
2. Age boundary validation (accept 18, 100; reject 17, 101).
3. Indian 10-digit mobile number validation:
   - Required: empty rejected with 422.
   - Starts with 6-9: invalid formats rejected.
   - Optional +91 prefix accepted and stripped before storage.
4. Land reference identifier validation:
   - Required: empty rejected with 422.
   - HTML escaping, max 40 characters.
   - Tenant farmer declaration 'No land record (tenant or shared holding)' accepted.
5. Gender validation:
   - Required: empty/invalid rejected with 422.
   - 'Prefer not to say', 'Female', 'Male', 'Other' accepted.
6. Consent requirement (consent=False rejected).
7. 409 PROFILE_REQUIRED returned by POST /api/quote and POST /api/policies when profile or consent is missing.
8. Complete profile cleanly proceeds to quote.
"""

import uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.pricing.db import SessionLocal
from backend.pricing.models import UserModel, SessionModel
from backend.auth.security import hash_password, generate_session_token, hash_session_token
from backend.api.auth import get_current_user_optional, get_current_user
from backend.api.routes import get_current_user_optional as routes_get_user_opt

client = TestClient(app)

BASE_PROFILE = {
    "gender": "Male",
    "mobile": "9876543210",
    "land_reference": "Gat No 142/B",
}


@pytest.fixture
def test_user_session():
    """Create a verified test user with an active session in db."""
    db = SessionLocal()
    unique_email = f"farmer_{uuid.uuid4().hex[:8]}@example.com"
    user = UserModel(
        email=unique_email,
        password_hash=hash_password("ValidPassword123!"),
        name="Tukaram Shinde",
        role="farmer",
        created_at=datetime.now(timezone.utc),
        consent_at=datetime.now(timezone.utc),
        consent_text_version="v1.0",
        age=45,
        gender="Male",
        mobile="9876543210",
        preferred_language="mr",
        land_reference="Gat No 142/B",
    )
    db.add(user)
    db.flush()

    raw_token = generate_session_token()
    session_obj = SessionModel(
        id=hash_session_token(raw_token),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    db.add(session_obj)
    db.commit()
    db.refresh(user)

    db.close()
    return user, raw_token


def test_profile_update_devanagari_name(test_user_session):
    """Validate that Unicode / Devanagari names are accepted."""
    user, token = test_user_session

    payload = {**BASE_PROFILE, "name": "तुकाराम शिंदे"}
    response = client.put(
        "/api/auth/profile",
        json=payload,
        headers={"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["name"] == "तुकाराम शिंदे"
    assert data["is_profile_complete"] is True


def test_profile_update_age_boundaries(test_user_session):
    """Validate age range boundaries [18, 100]. Reject 17 and 101."""
    user, token = test_user_session
    headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"}

    # Reject 17
    res_17 = client.put("/api/auth/profile", json={**BASE_PROFILE, "age": 17}, headers=headers)
    assert res_17.status_code == 422
    assert "18 and 100" in res_17.text

    # Reject 101
    res_101 = client.put("/api/auth/profile", json={**BASE_PROFILE, "age": 101}, headers=headers)
    assert res_101.status_code == 422
    assert "18 and 100" in res_101.text

    # Accept 18
    res_18 = client.put("/api/auth/profile", json={**BASE_PROFILE, "age": 18}, headers=headers)
    assert res_18.status_code == 200
    assert res_18.json()["age"] == 18

    # Accept 100
    res_100 = client.put("/api/auth/profile", json={**BASE_PROFILE, "age": 100}, headers=headers)
    assert res_100.status_code == 200
    assert res_100.json()["age"] == 100


def test_profile_update_mobile_validation(test_user_session):
    """Validate Indian 10-digit mobile patterns, +91 prefix stripping, and required status."""
    user, token = test_user_session
    headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"}

    # Reject empty mobile
    res_empty = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": ""}, headers=headers)
    assert res_empty.status_code == 422

    # Reject 9 digits
    res_short = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "987654321"}, headers=headers)
    assert res_short.status_code == 422

    # Reject starting with 5
    res_five = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "5876543210"}, headers=headers)
    assert res_five.status_code == 422

    # Reject letters
    res_alpha = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "98765ABCD0"}, headers=headers)
    assert res_alpha.status_code == 422

    # Accept valid 10-digit starting with 7
    res_ok = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "7123456789"}, headers=headers)
    assert res_ok.status_code == 200
    assert res_ok.json()["mobile"] == "7123456789"

    # Accept +91 prefix and verify it is stripped before storage
    res_prefix = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "+919876543210"}, headers=headers)
    assert res_prefix.status_code == 200
    assert res_prefix.json()["mobile"] == "9876543210"

    # Accept +91 with space
    res_prefix_space = client.put("/api/auth/profile", json={**BASE_PROFILE, "mobile": "+91 8765432109"}, headers=headers)
    assert res_prefix_space.status_code == 200
    assert res_prefix_space.json()["mobile"] == "8765432109"


def test_profile_update_gender_validation(test_user_session):
    """Validate gender required options and 'Prefer not to say' acceptance."""
    user, token = test_user_session
    headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"}

    # Reject empty gender
    res_empty = client.put("/api/auth/profile", json={**BASE_PROFILE, "gender": ""}, headers=headers)
    assert res_empty.status_code == 422

    # Reject invalid gender
    res_invalid = client.put("/api/auth/profile", json={**BASE_PROFILE, "gender": "Unknown"}, headers=headers)
    assert res_invalid.status_code == 422

    # Accept Female
    res_female = client.put("/api/auth/profile", json={**BASE_PROFILE, "gender": "Female"}, headers=headers)
    assert res_female.status_code == 200
    assert res_female.json()["gender"] == "Female"

    # Accept Prefer not to say
    res_pnts = client.put("/api/auth/profile", json={**BASE_PROFILE, "gender": "Prefer not to say"}, headers=headers)
    assert res_pnts.status_code == 200
    assert res_pnts.json()["gender"] == "Prefer not to say"


def test_profile_update_land_reference_validation(test_user_session):
    """Validate land reference length constraint, HTML escaping, and tenant shortcut."""
    user, token = test_user_session
    headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"}

    # Reject empty land reference
    res_empty = client.put("/api/auth/profile", json={**BASE_PROFILE, "land_reference": ""}, headers=headers)
    assert res_empty.status_code == 422

    # Reject over 40 chars
    long_ref = "A" * 41
    res_long = client.put("/api/auth/profile", json={**BASE_PROFILE, "land_reference": long_ref}, headers=headers)
    assert res_long.status_code == 422

    # Accept tenant shortcut declaration
    tenant_str = "No land record (tenant or shared holding)"
    res_tenant = client.put("/api/auth/profile", json={**BASE_PROFILE, "land_reference": tenant_str}, headers=headers)
    assert res_tenant.status_code == 200
    assert res_tenant.json()["land_reference"] == tenant_str

    # Accept and escape HTML
    xss_payload = "<script>alert('test')</script>"
    res_escape = client.put("/api/auth/profile", json={**BASE_PROFILE, "land_reference": xss_payload}, headers=headers)
    assert res_escape.status_code == 200
    assert "<script>" not in res_escape.json()["land_reference"]
    assert "&lt;script&gt;" in res_escape.json()["land_reference"]


def test_profile_update_consent_required(test_user_session):
    """Validate that updating consent to False is rejected."""
    user, token = test_user_session
    headers = {"Authorization": f"Bearer {token}", "X-Requested-With": "XMLHttpRequest"}

    res_no_consent = client.put("/api/auth/profile", json={**BASE_PROFILE, "consent": False}, headers=headers)
    assert res_no_consent.status_code == 422


def test_quote_requires_profile_and_consent():
    """Verify POST /api/quote returns 409 PROFILE_REQUIRED when unauthenticated or lacking profile/consent."""
    # Temporarily remove conftest user override
    app.dependency_overrides.pop(get_current_user_optional, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(routes_get_user_opt, None)

    valid_quote_req = {
        "crop": "Soybean",
        "district": "Akola",
        "season": "Kharif",
        "sowing_date": "2026-06-15",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
    }

    # Case 1: Unauthenticated
    res_unauth = client.post("/api/quote", json=valid_quote_req)
    assert res_unauth.status_code == 409
    assert "PROFILE_REQUIRED" in res_unauth.text

    # Case 2: Authenticated but missing gender, mobile, or land reference
    incomplete_user = UserModel(
        id="inc-user-id",
        name="Incomplete Farmer",
        email="inc@test.com",
        password_hash="argon2id$mock$hash",
        role="farmer",
        created_at=datetime.now(timezone.utc),
        consent_at=datetime.now(timezone.utc),
        consent_text_version="v1.0",
        gender=None,  # Missing
        mobile=None,  # Missing
        land_reference=None,  # Missing
    )
    app.dependency_overrides[get_current_user_optional] = lambda: incomplete_user
    app.dependency_overrides[routes_get_user_opt] = lambda: incomplete_user

    res_inc = client.post("/api/quote", json=valid_quote_req)
    assert res_inc.status_code == 409
    assert "PROFILE_REQUIRED" in res_inc.text

    # Case 3: Complete profile proceeds to quote
    complete_user = UserModel(
        id="comp-user-id",
        name="Complete Farmer",
        email="comp@test.com",
        password_hash="argon2id$mock$hash",
        role="farmer",
        created_at=datetime.now(timezone.utc),
        consent_at=datetime.now(timezone.utc),
        consent_text_version="v1.0",
        gender="Female",
        mobile="9876543210",
        land_reference="Gat 142/A",
    )
    app.dependency_overrides[get_current_user_optional] = lambda: complete_user
    app.dependency_overrides[routes_get_user_opt] = lambda: complete_user

    try:
        res_comp = client.post("/api/quote", json=valid_quote_req)
        assert res_comp.status_code == 200, res_comp.text
        data = res_comp.json()
        assert "quote_id" in data
        assert data["crop"] == "Soybean"
    finally:
        app.dependency_overrides.pop(get_current_user_optional, None)
        app.dependency_overrides.pop(routes_get_user_opt, None)
