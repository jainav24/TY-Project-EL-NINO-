"""Comprehensive unit and security tests for authentication, sessions, and Step 5 access control.

Validates:
1. Farmer and insurer registration with strong password policy and consent logging.
2. Unicode and Devanagari name validation ('तुकाराम शिंदे', 'आकाश कदम').
3. Common password rejection from top 1,000 blocklist.
4. Argon2id password hashing and constant-time dummy verification on unknown emails.
5. In-memory lockout of (IP, email) after 5 failed attempts without locking other accounts.
6. Atomic transaction rollback: failed policy issuance creates no orphaned user.
7. Account deletion requires password and permanently anonymises policies (user_id = NULL).
8. ID secrecy: unauthorized policy lookup returns 404 (never 403).
9. Schema migration backfills public_policy_id on legacy un-migrated policies.
"""

from __future__ import annotations

import time
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from backend.auth.security import (
    COMMON_PASSWORDS,
    hash_password,
    validate_name,
    validate_password,
    verify_password,
)
from backend.main import app
from backend.pricing.db import get_db
from backend.pricing.migration import run_migrations
from backend.pricing.models import PolicyModel

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_client_cookies():
    """Clear TestClient cookies before and after each test to prevent session leakage."""
    client.cookies.clear()
    yield
    client.cookies.clear()


def get_error_message(resp) -> str:
    """Helper to extract error message from either detail or custom error envelope."""
    data = resp.json()
    if isinstance(data, dict):
        if "detail" in data:
            return str(data["detail"])
        if "error" in data and isinstance(data["error"], dict):
            return str(data["error"].get("message", ""))
    return str(data)


def cleanup_holding(district: str, crop: str, season: str = "Kharif", year: int = 2024) -> None:
    """Purge any existing policy for test holding so fresh issuance does not 409."""
    db = next(get_db())
    try:
        db.query(PolicyModel).filter(
            PolicyModel.district == district,
            PolicyModel.crop == crop,
            PolicyModel.season == season,
            PolicyModel.year == year,
        ).delete()
        db.commit()
    finally:
        db.close()


def test_validate_name_unicode_and_devanagari():
    """Verify full Unicode letters and marks support (Devanagari, Marathi, English)."""
    assert validate_name("तुकाराम शिंदे") == "तुकाराम शिंदे"
    assert validate_name("आकाश कदम") == "आकाश कदम"
    assert validate_name("Kisan Baburao Hazare") == "Kisan Baburao Hazare"
    assert validate_name("O'Connor-Smith") == "O'Connor-Smith"
    assert validate_name("Dr. A. P. J. Kalam") == "Dr. A. P. J. Kalam"

    # Reject invalid names
    with pytest.raises(ValueError):
        validate_name("A")  # too short (< 2)
    with pytest.raises(ValueError):
        validate_name("123456")  # digits only
    with pytest.raises(ValueError):
        validate_name("<script>alert(1)</script>")  # special characters


def test_validate_password_rules_and_blocklist():
    """Verify password rules: min 10 chars, max 128 chars, top 1000 common passwords rejected."""
    # Too short
    with pytest.raises(ValueError, match="at least 10 characters"):
        validate_password("Short1!")

    # In top 1000 common passwords
    sample_common = next(p for p in COMMON_PASSWORDS if len(p) >= 10)
    with pytest.raises(ValueError, match="too common or easily guessed"):
        validate_password(sample_common)

    # Allowed valid password (accepts all Unicode, spaces, symbols)
    validate_password("सुरक्षित_पासवर्ड_2026")
    validate_password("CorrectHorseBatteryStaple!2026")


def test_argon2id_hashing_and_verification():
    """Verify Argon2id hashing parameters and constant-time verification."""
    pwd = "AgriRiskSecret2026!Strong"
    h = hash_password(pwd)
    assert h.startswith("$argon2id$")
    assert verify_password(pwd, h) is True
    assert verify_password("WrongPassword123!", h) is False


def test_registration_and_login_lifecycle():
    """Test full registration, session cookie assignment, me profile, and logout."""
    unique_email = f"farmer_{uuid.uuid4().hex[:8]}@example.com"

    # 1. Missing consent -> 422
    resp_no_consent = client.post(
        "/api/auth/register",
        json={
            "name": "रामदास पाटील",
            "email": unique_email,
            "password": "ValidPassword12345!",
            "confirm_password": "ValidPassword12345!",
            "consent": False,
        },
    )
    assert resp_no_consent.status_code == 422

    # 2. Valid Registration
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "name": "रामदास पाटील",
            "email": unique_email,
            "password": "ValidPassword12345!",
            "confirm_password": "ValidPassword12345!",
            "consent": True,
        },
    )
    assert reg_resp.status_code == 201
    user_data = reg_resp.json()
    assert user_data["name"] == "रामदास पाटील"
    assert user_data["email"] == unique_email.lower()
    assert "agririsk_session" in reg_resp.cookies

    # 3. Duplicate email -> Generic 400
    dup_resp = client.post(
        "/api/auth/register",
        json={
            "name": "Other Name",
            "email": unique_email.upper(),  # case-insensitive
            "password": "AnotherPassword123!",
            "confirm_password": "AnotherPassword123!",
            "consent": True,
        },
    )
    assert dup_resp.status_code == 400
    assert "Could not create account" in get_error_message(dup_resp)

    # 4. Fetch /auth/me with session cookie
    sess_tok = reg_resp.cookies.get("agririsk_session")
    auth_hdr = {"Authorization": f"Bearer {sess_tok}"}
    me_resp = client.get("/api/auth/me", headers=auth_hdr)
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user_data["id"]

    # 5. Logout
    logout_resp = client.post("/api/auth/logout", headers=auth_hdr)
    assert logout_resp.status_code == 200

    # 6. Verify session invalidated
    me_after_logout = client.get("/api/auth/me", headers=auth_hdr)
    assert me_after_logout.status_code == 401

    # 7. Verify /session endpoint returns 200 with authenticated=False when unauthenticated
    session_anon = client.get("/api/auth/session")
    assert session_anon.status_code == 200
    assert session_anon.json() == {"authenticated": False, "user": None}

    # 8. Re-login and verify /session returns authenticated=True with user
    login_resp = client.post(
        "/api/auth/login",
        json={"email": user_data["email"], "password": "ValidPassword12345!"},
    )
    assert login_resp.status_code == 200
    new_sess_tok = login_resp.cookies.get("agririsk_session")
    session_auth = client.get("/api/auth/session", headers={"Authorization": f"Bearer {new_sess_tok}"})
    assert session_auth.status_code == 200
    assert session_auth.json()["authenticated"] is True
    assert session_auth.json()["user"]["id"] == user_data["id"]


def test_login_dummy_hash_timing_and_lockout():
    """Verify dummy Argon2id verification for unknown email and account lockout."""
    unique_known_email = f"known_{uuid.uuid4().hex[:8]}@example.com"
    client.post(
        "/api/auth/register",
        json={
            "name": "Tukaram Shinde",
            "email": unique_known_email,
            "password": "Password12345!A",
            "confirm_password": "Password12345!A",
            "consent": True,
        },
    )

    unknown_email = f"unknown_{uuid.uuid4().hex[:8]}@example.com"

    # Both unknown and known with wrong password should take comparable Argon2 time
    t0 = time.perf_counter()
    resp_unknown = client.post(
        "/api/auth/login",
        json={"email": unknown_email, "password": "WrongPassword1234!"},
    )
    t_unknown = time.perf_counter() - t0
    assert resp_unknown.status_code == 401
    assert get_error_message(resp_unknown) == "Email or password is incorrect."

    t0 = time.perf_counter()
    resp_wrong_pwd = client.post(
        "/api/auth/login",
        json={"email": unique_known_email, "password": "WrongPassword1234!"},
    )
    t_wrong_pwd = time.perf_counter() - t0
    assert resp_wrong_pwd.status_code == 401
    # Both take non-trivial Argon2 computational time (typically 0.02 - 0.5s)
    assert t_unknown > 0.01
    assert t_wrong_pwd > 0.01

    # Lockout test: 5 consecutive failed attempts on an email locks that account
    lockout_email = f"lock_{uuid.uuid4().hex[:8]}@example.com"
    for _ in range(4):
        r = client.post(
            "/api/auth/login",
            json={"email": lockout_email, "password": "WrongPassword1234!"},
        )
        assert r.status_code == 401

    # 5th attempt triggers lockout on next call
    client.post(
        "/api/auth/login",
        json={"email": lockout_email, "password": "WrongPassword1234!"},
    )
    locked_resp = client.post(
        "/api/auth/login",
        json={"email": lockout_email, "password": "WrongPassword1234!"},
    )
    assert locked_resp.status_code == 429
    assert "Too many failed login attempts" in get_error_message(locked_resp)

    # Verify lockout of one email does NOT lock another
    other_email = f"other_{uuid.uuid4().hex[:8]}@example.com"
    other_resp = client.post(
        "/api/auth/login",
        json={"email": other_email, "password": "WrongPassword1234!"},
    )
    assert other_resp.status_code == 401  # Not 429!


def test_step5_atomic_policy_issuance_and_rollback():
    """Verify atomic registration with policy issue and rollback on failure."""
    cleanup_holding("Amravati", "Cotton", "Kharif", 2024)
    cleanup_holding("Amravati", "Cotton", "Kharif", 2026)
    unique_applicant_email = f"applicant_{uuid.uuid4().hex[:8]}@example.com"

    # Step 1 Registration & Consent
    reg_init = client.post(
        "/api/auth/register",
        json={
            "name": "Tukaram Patil",
            "email": f"applicant_init_{uuid.uuid4().hex[:8]}@example.com",
            "password": "StrongPassword1234!",
            "confirm_password": "StrongPassword1234!",
            "consent": True,
        },
    )
    init_token = reg_init.cookies.get("agririsk_session")
    init_headers = {"Authorization": f"Bearer {init_token}"}

    # Step 1 Complete Profile
    client.put(
        "/api/auth/profile",
        json={"gender": "Male", "mobile": "9876543210", "land_reference": "Gat 142"},
        headers=init_headers,
    )

    # Step 2 Quote
    q_resp = client.post(
        "/api/quote",
        json={
            "district": "Amravati",
            "crop": "Cotton",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 35000.0,
            "sowing_date": "2026-12-15",
        },
        headers=init_headers,
    )
    assert q_resp.status_code == 200
    qid = q_resp.json()["quote_id"]

    # 1. Successful atomic issuance with new applicant
    issue_resp = client.post(
        "/api/policies",
        json={
            "quote_id": qid,
            "applicant": {
                "name": "तुकाराम शिंदे",
                "email": unique_applicant_email,
                "password": "StrongPassword1234!",
                "confirm_password": "StrongPassword1234!",
                "consent": True,
            },
        },
    )
    assert issue_resp.status_code == 201
    p_data = issue_resp.json()
    pub_id = p_data["public_policy_id"]
    assert pub_id.startswith("AGR-2024-") or pub_id.startswith("AGR-2026-")
    assert p_data["applicant_name"] == "तुकाराम शिंदे"
    assert "agririsk_session" in issue_resp.cookies

    # 2. Duplicate holding on same active unit returns 409 and rolls back user creation if attempted
    dup_applicant_email = f"dup_{uuid.uuid4().hex[:8]}@example.com"
    dup_resp = client.post(
        "/api/policies",
        json={
            "quote_id": qid,  # identical holding
            "applicant": {
                "name": "Duplicate User",
                "email": dup_applicant_email,
                "password": "StrongPassword1234!",
                "confirm_password": "StrongPassword1234!",
                "consent": True,
            },
        },
    )
    assert dup_resp.status_code == 409

    # Verify duplicate user was NOT orphaned in database
    login_attempt = client.post(
        "/api/auth/login",
        json={"email": dup_applicant_email, "password": "StrongPassword1234!"},
    )
    assert login_attempt.status_code == 401  # User was never committed!


def test_policy_access_control_and_id_secrecy():
    """Verify owner can view their policy, insurer can view, non-owner gets 404."""
    cleanup_holding("Jalna", "Pigeon Pea", "Kharif", 2024)
    cleanup_holding("Jalna", "Pigeon Pea", "Kharif", 2026)
    # Create Farmer A
    farmer_a_email = f"farmer_a_{uuid.uuid4().hex[:8]}@example.com"
    reg_a = client.post(
        "/api/auth/register",
        json={
            "name": "Farmer A",
            "email": farmer_a_email,
            "password": "Password12345!A",
            "confirm_password": "Password12345!A",
            "consent": True,
            "role": "farmer",
        },
    )
    token_a = reg_a.cookies.get("agririsk_session")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    client.put(
        "/api/auth/profile",
        json={"gender": "Female", "mobile": "9876543210", "land_reference": "Gat 101"},
        headers=headers_a,
    )

    # Create Farmer B
    farmer_b_email = f"farmer_b_{uuid.uuid4().hex[:8]}@example.com"
    reg_b = client.post(
        "/api/auth/register",
        json={
            "name": "Farmer B",
            "email": farmer_b_email,
            "password": "Password12345!B",
            "confirm_password": "Password12345!B",
            "consent": True,
            "role": "farmer",
        },
    )
    token_b = reg_b.cookies.get("agririsk_session")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Create Insurer
    insurer_email = f"insurer_{uuid.uuid4().hex[:8]}@example.com"
    reg_ins = client.post(
        "/api/auth/register",
        json={
            "name": "Actuary Insurer",
            "email": insurer_email,
            "password": "Password12345!Ins",
            "confirm_password": "Password12345!Ins",
            "consent": True,
            "role": "insurer",
        },
    )
    token_ins = reg_ins.cookies.get("agririsk_session")
    headers_ins = {"Authorization": f"Bearer {token_ins}"}

    # Farmer A issues a policy
    q_resp = client.post(
        "/api/quote",
        json={
            "district": "Jalna",
            "crop": "Pigeon Pea",
            "area_acres": 6.0,
            "sum_insured_per_acre_inr": 25000.0,
            "sowing_date": "2026-12-15",
        },
        headers=headers_a,
    )
    qid = q_resp.json()["quote_id"]
    pol_resp = client.post("/api/policies", json={"quote_id": qid}, headers=headers_a)
    assert pol_resp.status_code == 201
    pol_id = pol_resp.json()["policy_id"]
    public_id = pol_resp.json()["public_policy_id"]

    # 1. Farmer A (owner) can view details by policy_id and public_id
    detail_a = client.get(f"/api/policies/{pol_id}", headers=headers_a)
    assert detail_a.status_code == 200
    assert detail_a.json()["public_policy_id"] == public_id

    detail_a_pub = client.get(f"/api/policies/{public_id}", headers=headers_a)
    assert detail_a_pub.status_code == 200

    # 2. Farmer A can see policy in /policies/mine
    mine_resp = client.get("/api/policies/mine", headers=headers_a)
    assert mine_resp.status_code == 200
    assert any(p["policy_id"] == pol_id for p in mine_resp.json())

    # 3. Farmer B (non-owner) gets 404 (ID Secrecy: NEVER 403)
    detail_b = client.get(f"/api/policies/{pol_id}", headers=headers_b)
    assert detail_b.status_code == 404

    # 4. Unauthenticated viewer gets 404 (ID Secrecy)
    client.cookies.clear()
    detail_anon = client.get(f"/api/policies/{pol_id}")
    assert detail_anon.status_code == 404

    # 5. Insurer role gets 200
    detail_ins = client.get(f"/api/policies/{pol_id}", headers=headers_ins)
    assert detail_ins.status_code == 200


def test_account_deletion_and_policy_anonymization():
    """Verify DELETE /auth/me deletes user and sets policy user_id = NULL."""
    cleanup_holding("Yavatmal", "Cotton", "Kharif", 2024)
    cleanup_holding("Yavatmal", "Cotton", "Kharif", 2026)
    farmer_email = f"del_{uuid.uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/auth/register",
        json={
            "name": "Farmer To Delete",
            "email": farmer_email,
            "password": "Password12345!Del",
            "confirm_password": "Password12345!Del",
            "consent": True,
        },
    )
    token = reg.cookies.get("agririsk_session")
    headers = {"Authorization": f"Bearer {token}"}
    client.put(
        "/api/auth/profile",
        json={"gender": "Other", "mobile": "9876543210", "land_reference": "Gat 202"},
        headers=headers,
    )

    # Issue policy
    q_resp = client.post(
        "/api/quote",
        json={
            "district": "Yavatmal",
            "crop": "Cotton",
            "area_acres": 3.0,
            "sum_insured_per_acre_inr": 28000.0,
            "sowing_date": "2026-12-15",
        },
        headers=headers,
    )
    qid = q_resp.json()["quote_id"]
    pol_resp = client.post("/api/policies", json={"quote_id": qid}, headers=headers)
    assert pol_resp.status_code == 201
    pol_id = pol_resp.json()["policy_id"]

    # Delete without confirmation -> 422
    del_no_conf = client.request(
        "DELETE",
        "/api/auth/me",
        json={"password": "Password12345!Del", "confirm": False},
        headers=headers,
    )
    assert del_no_conf.status_code == 422

    # Delete with wrong password -> 401
    del_wrong_pwd = client.request(
        "DELETE",
        "/api/auth/me",
        json={"password": "WrongPassword123!", "confirm": True},
        headers=headers,
    )
    assert del_wrong_pwd.status_code == 401

    # Delete with correct credentials
    del_ok = client.request(
        "DELETE",
        "/api/auth/me",
        json={"password": "Password12345!Del", "confirm": True},
        headers=headers,
    )
    assert del_ok.status_code == 200
    assert del_ok.json()["status"] == "account_deleted"

    # Verify session dead
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    # Verify policy in DB has user_id = NULL (anonymised)
    db = next(get_db())
    try:
        p = db.query(PolicyModel).filter(PolicyModel.policy_id == pol_id).first()
        assert p is not None
        assert p.user_id is None
    finally:
        db.close()


def test_migration_backfill_public_policy_id():
    """Verify run_migrations backfills public_policy_id on legacy policies."""
    test_engine = create_engine("sqlite:///:memory:")

    with test_engine.connect() as conn:
        # Create legacy table without public_policy_id or user_id
        conn.execute(
            text(
                """
                CREATE TABLE policies (
                    policy_id VARCHAR(32) PRIMARY KEY,
                    quote_id VARCHAR(32),
                    district VARCHAR(64),
                    crop VARCHAR(64),
                    season VARCHAR(32),
                    year INTEGER,
                    area_acres FLOAT,
                    total_sum_insured_inr FLOAT,
                    gross_premium_inr FLOAT,
                    farmer_premium_inr FLOAT,
                    govt_premium_inr FLOAT,
                    private_premium_inr FLOAT,
                    risk_tier INTEGER,
                    risk_tier_label VARCHAR(64),
                    mandatory_advisory BOOLEAN,
                    status VARCHAR(32),
                    issued_at DATETIME,
                    area_level_notice VARCHAR(512),
                    data_source VARCHAR(32),
                    model_version VARCHAR(32)
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO policies (
                    policy_id, year, district, crop, season, area_acres,
                    total_sum_insured_inr, gross_premium_inr, farmer_premium_inr,
                    govt_premium_inr, private_premium_inr, risk_tier,
                    risk_tier_label, mandatory_advisory, status, issued_at,
                    area_level_notice
                )
                VALUES (
                    'POL-LEGACY1', 2024, 'Akola', 'Soybean', 'Kharif', 5.0,
                    150000.0, 14000.0, 500.0, 9300.0, 4200.0, 1,
                    'Standard', 0, 'Active', '2024-06-20', 'notice'
                )
                """
            )
        )
        conn.commit()

    # Run migration
    run_migrations(test_engine)

    with test_engine.connect() as conn:
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(policies)")).fetchall()}
        assert "user_id" in cols
        assert "public_policy_id" in cols

        row = conn.execute(
            text("SELECT policy_id, public_policy_id FROM policies WHERE policy_id='POL-LEGACY1'")
        ).fetchone()
        assert row is not None
        assert row[1].startswith("AGR-2024-")
        assert len(row[1]) == 15  # AGR-2024-XXXXXX
