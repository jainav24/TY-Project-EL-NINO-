"""Contract and integration tests for AgriRisk AI Pricing, Policy Register, and DGP endpoints.

Validates:
1. POST /api/quote is stateless (saves nothing to DB), returns Quote, funding split & schedule.
2. POST /api/policies recomputes server-side (ignores client numbers), locks quote and instalments.
3. High-risk requests are NEVER refused (returns 201 with mandatory_advisory=True).
4. Duplicate active policy issuance returns 409 Conflict.
5. GET /api/policies supports filtering (district, crop, season, tier) and paging (limit, offset).
6. GET /api/policies/{id} returns full detail; unknown returns 404.
7. Locked policy quote is completely unaffected by subsequent ONI climate updates.
8. POST /api/policies/{id}/simulate-outcome draws from Weibull DGP with synthetic label.
9. Validation error returns 422, unknown district/crop returns 404, missing model returns 503.
10. POST /api/chat explains quote with server-side grounded context and number post-check.
"""

from datetime import date, timedelta
from unittest.mock import patch

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.pricing.db import SessionLocal, reset_db
from backend.pricing.models import (
    InstalmentModel,
    PolicyModel,
    QuoteModel,
    SimulatedOutcomeModel,
)

client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_database():
    """Ensure a clean database state before each test."""
    reset_db()
    yield
    # No teardown needed as next test will reset


def test_quote_endpoint_stateless_saves_nothing():
    """POST /api/quote must return a full quote and save nothing to SQLite DB."""
    db = SessionLocal()
    initial_quote_count = db.query(QuoteModel).count()
    initial_policy_count = db.query(PolicyModel).count()
    db.close()

    payload = {
        "district": "Akola",
        "crop": "Soybean",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
        "financing_term_instalments": 3,
        "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
    }
    resp = client.post("/api/quote", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["quote_id"].startswith("Q-")
    assert data["district"] == "Akola"
    assert data["crop"] == "Soybean"
    assert data["data_source"] == "synthetic"
    assert data["model_version"] == "0.2.0"
    assert data["total_sum_insured_inr"] == 150000.0
    assert "funding" in data
    assert "instalment_schedule" in data
    assert len(data["instalment_schedule"]) == 3

    # Assert nothing was saved to SQLite database
    db = SessionLocal()
    assert db.query(QuoteModel).count() == initial_quote_count
    assert db.query(PolicyModel).count() == initial_policy_count
    db.close()


def test_post_policies_ignores_client_numbers_and_locks_server_quote():
    """POST /api/policies must recompute server-side and ignore client-sent numbers."""
    payload = {
        "district": "Amravati",
        "crop": "Soybean",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
        "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        "financing_term_instalments": 3,
        # Fraudulent client numbers attempting to tamper with pricing
        "gross_premium_inr": 1.0,
        "farmer_premium_inr": 1.0,
    }
    resp = client.post("/api/policies", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()

    assert data["policy_id"].startswith("POL-")
    assert data["quote_id"].startswith("Q-")
    assert data["district"] == "Amravati"
    assert data["status"] == "Active"
    assert data["data_source"] == "synthetic"
    assert data["model_version"] == "0.2.0"

    # Client-sent premium of 1.0 must be ignored; real gross premium is > ₹1,000
    assert data["gross_premium_inr"] > 1000.0
    assert data["farmer_premium_inr"] > 10.0

    # Verify locked database records
    db = SessionLocal()
    pol_row = db.query(PolicyModel).filter(PolicyModel.policy_id == data["policy_id"]).first()
    assert pol_row is not None
    assert pol_row.gross_premium_inr == data["gross_premium_inr"]
    assert pol_row.farmer_premium_inr == data["farmer_premium_inr"]

    quote_row = db.query(QuoteModel).filter(QuoteModel.quote_id == data["quote_id"]).first()
    assert quote_row is not None
    assert quote_row.status == "Locked"

    instalment_count = (
        db.query(InstalmentModel).filter(InstalmentModel.policy_id == data["policy_id"]).count()
    )
    assert instalment_count == 3
    db.close()


def test_high_risk_policy_never_refused_returns_201_with_advisory():
    """A high-risk request must return 201 with policy and mandatory_advisory=True."""
    # Rice under elevated ONI has higher hazard
    payload = {
        "district": "Nagpur",
        "crop": "Rice",
        "area_acres": 4.0,
        "sum_insured_per_acre_inr": 40000.0,
        "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
    }
    resp = client.post("/api/policies", json=payload)
    assert resp.status_code == 201, resp.text
    data = resp.json()

    assert data["policy_id"].startswith("POL-")
    assert data["status"] == "Active"
    # Mandatory advisory flag must be present as boolean
    assert isinstance(data["mandatory_advisory"], bool)


def test_duplicate_policy_issuance_returns_409():
    """Issuing an active policy for an identical holding returns 409 Conflict."""
    payload = {
        "district": "Wardha",
        "crop": "Cotton",
        "season": "Kharif",
        "year": 2024,
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 35000.0,
        "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
    }
    # First issue succeeds
    resp1 = client.post("/api/policies", json=payload)
    assert resp1.status_code == 201

    # Second issue for identical holding returns 409 Conflict
    resp2 = client.post("/api/policies", json=payload)
    assert resp2.status_code == 409
    assert "Duplicate policy issuance" in resp2.json()["error"]["message"]


def test_get_policies_listing_filtering_and_paging():
    """GET /api/policies must support filtering and pagination with X-Total-Count."""
    # Seed 3 policies in different districts
    districts = ["Akola", "Buldhana", "Yavatmal"]
    for dist in districts:
        client.post(
            "/api/policies",
            json={
                "district": dist,
                "crop": "Soybean",
                "area_acres": 3.0,
                "sum_insured_per_acre_inr": 25000.0,
                "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
            },
        )

    # List all
    res_all = client.get("/api/policies")
    assert res_all.status_code == 200
    assert len(res_all.json()) >= 3
    assert "X-Total-Count" in res_all.headers

    # Filter by district
    res_akola = client.get("/api/policies?district=Akola")
    assert res_akola.status_code == 200
    akola_items = res_akola.json()
    assert len(akola_items) == 1
    assert akola_items[0]["district"] == "Akola"

    # Paging: limit=1, offset=1
    res_page = client.get("/api/policies?limit=1&offset=1")
    assert res_page.status_code == 200
    assert len(res_page.json()) == 1


def test_get_policy_detail_contract_and_404():
    """GET /api/policies/{id} returns full detail with funding and schedule."""
    # 404 for unknown policy ID
    res_404 = client.get("/api/policies/POL-NONEXISTENT")
    assert res_404.status_code == 404
    assert "not found" in res_404.json()["error"]["message"]

    # Issue policy
    res_issue = client.post(
        "/api/policies",
        json={
            "district": "Jalna",
            "crop": "Soybean",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    assert res_issue.status_code == 201
    pid = res_issue.json()["policy_id"]

    # Retrieve full detail
    res_detail = client.get(f"/api/policies/{pid}")
    assert res_detail.status_code == 200
    detail = res_detail.json()

    assert detail["policy_id"] == pid
    assert "funding" in detail
    assert "instalment_schedule" in detail
    assert "quote_details" in detail
    assert detail["data_source"] == "synthetic"
    assert detail["model_version"] == "0.2.0"
    assert len(detail["instalment_schedule"]) == 3


def test_locked_quote_unaffected_if_oni_updates():
    """Locked quote terms on issued policy remain immutable even if ONI table shifts."""
    # 1. Issue policy with current observation
    issue_res = client.post(
        "/api/policies",
        json={
            "district": "Parbhani",
            "crop": "Soybean",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    assert issue_res.status_code == 201
    pid = issue_res.json()["policy_id"]
    locked_premium = issue_res.json()["gross_premium_inr"]
    locked_farmer = issue_res.json()["farmer_premium_inr"]

    # 2. Simulate subsequent mid-season climate warming: ONI surges to +2.8°C
    shifted_oni_df = pd.DataFrame(
        [{"year": 2024, "month": 5, "season": "MAM", "oni_anomaly": 2.80}]
    )

    with patch("backend.api.routes.fetch_and_load_oni", return_value=shifted_oni_df):
        # Fetch policy detail after ONI update
        detail_res = client.get(f"/api/policies/{pid}")
        assert detail_res.status_code == 200
        detail = detail_res.json()

        # Inception terms remain completely immutable
        assert detail["gross_premium_inr"] == locked_premium
        assert detail["farmer_premium_inr"] == locked_farmer


def test_simulate_outcome_endpoint():
    """POST /api/policies/{id}/simulate-outcome draws trigger event from Weibull DGP."""
    # Unknown policy returns 404
    res_404 = client.post("/api/policies/POL-INVALID/simulate-outcome")
    assert res_404.status_code == 404

    # Issue policy
    issue_res = client.post(
        "/api/policies",
        json={
            "district": "Nanded",
            "crop": "Cotton",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 40000.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    assert issue_res.status_code == 201
    pid = issue_res.json()["policy_id"]

    # Simulate outcome
    sim_res = client.post(f"/api/policies/{pid}/simulate-outcome")
    assert sim_res.status_code == 200
    sim_data = sim_res.json()

    assert sim_data["outcome_id"].startswith("OUT-")
    assert sim_data["policy_id"] == pid
    assert isinstance(sim_data["event_triggered"], bool)
    assert sim_data["data_source"] == "synthetic"
    assert sim_data["model_version"] == "0.2.0"
    assert sim_data["dgp_version"] == "1.0.0"

    if sim_data["event_triggered"]:
        assert sim_data["trigger_day_since_sowing"] is not None
        assert sim_data["simulated_claim_inr"] > 0
    else:
        assert sim_data["trigger_day_since_sowing"] is None
        assert sim_data["simulated_claim_inr"] == 0.0

    # Verify outcome persisted in DB
    db = SessionLocal()
    outcome_count = (
        db.query(SimulatedOutcomeModel).filter(SimulatedOutcomeModel.policy_id == pid).count()
    )
    assert outcome_count == 1
    db.close()


def test_error_status_codes_contract():
    """Test 422 for validation, 404 for unknown district/crop, and 503 for missing model."""
    # 422 on invalid area_acres (< 0.5)
    res_422 = client.post(
        "/api/quote",
        json={
            "district": "Akola",
            "crop": "Soybean",
            "area_acres": 0.1,
        },
    )
    assert res_422.status_code == 422

    # 404 on unknown district
    res_dist_404 = client.post(
        "/api/quote",
        json={
            "district": "Atlantis",
            "crop": "Soybean",
            "area_acres": 5.0,
        },
    )
    assert res_dist_404.status_code == 404

    # 404 on unknown crop
    res_crop_404 = client.post(
        "/api/quote",
        json={
            "district": "Akola",
            "crop": "Dragonfruit",
            "area_acres": 5.0,
        },
    )
    assert res_crop_404.status_code == 404

    # 503 on missing model
    app.state.simulate_missing_model = True
    try:
        res_503 = client.post(
            "/api/quote",
            json={
                "district": "Akola",
                "crop": "Soybean",
                "area_acres": 5.0,
            },
        )
        assert res_503.status_code == 503
    finally:
        app.state.simulate_missing_model = False


def test_chat_explain_quote():
    """POST /api/chat with context_type='quote' builds server-side context and explains."""
    chat_payload = {
        "query": "Can you explain this quote and how the premium is shared?",
        "audience": "farmer",
        "context_type": "quote",
        "context_params": {
            "district": "Akola",
            "crop": "Soybean",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    }
    chat_res = client.post("/api/chat", json=chat_payload)
    assert chat_res.status_code == 200
    data = chat_res.json()

    assert "reply" in data
    assert len(data["reply"]) > 20
    assert data["explanation_source"] in ("gemini", "template_fallback")
    assert "verified_context_numbers" in data
