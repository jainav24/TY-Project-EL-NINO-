"""Unit tests and property-based invariance tests for /quote, /policies, and rating.

Validates:
1. Property-based invariant: Govt + CSR + Farmer shares ALWAYS sum to Gross Premium.
2. Worked Example 1 (Cap-binding case) and Worked Example 2 (Uncapped case).
3. Relative Climate Hazard Multiplier (M_i) risk tiers & non-refusal of cover.
4. Monthly amortisation table with 4.0% default financing rate.
5. Inception quote underwriting API and policy register lifecycle.
"""

import random
from decimal import Decimal

from fastapi.testclient import TestClient

from backend.main import app
from backend.ml.rating import (
    assign_risk_tier,
    compute_funding_split,
    compute_instalment_schedule,
    compute_premium,
)

client = TestClient(app)


def test_property_based_paisa_residual_sum_invariance():
    """Property-based test: For 500+ random premiums and acreage/cap variations,

    Government + CSR + Farmer shares MUST sum exactly to Gross Premium down to the paisa.
    """
    rng = random.Random(42)

    for _ in range(500):
        # Premium from ₹50.00 up to ₹50,00,000.00 with fractional paise
        gross_val = round(rng.uniform(50.0, 5000000.0), 2)
        acres = round(rng.uniform(0.5, 50.0), 2)
        cap_rate = round(rng.uniform(50.0, 500.0), 2)

        funding = compute_funding_split(
            premium=gross_val,
            area_acres=acres,
            cap_per_acre_inr=cap_rate,
        )

        sum_dec = (
            Decimal(str(funding.govt_inr))
            + Decimal(str(funding.csr_inr))
            + Decimal(str(funding.farmer_inr))
        )
        expected_dec = Decimal(str(funding.total_premium_inr))

        assert sum_dec == expected_dec, (
            f"Residual invariant violated! Gross: {gross_val}, Govt: {funding.govt_inr}, "
            f"CSR: {funding.csr_inr}, Farmer: {funding.farmer_inr}, Sum: {sum_dec}"
        )


def test_worked_example_1_cap_binding_akola_soybean():
    """Verify Section 2.2 worked example from docs/pricing_design.md.

    Inputs:
      - 5.0 acres, SI = ₹30,000 / acre => Total SI = ₹150,000.00
      - Claim prob P = 12.45% (0.1245)
      - Loss Severity = 60%, Loading = 25%
      - Expected Loss = 0.1245 * 150000 * 0.60 = ₹11,205.00
      - Gross Premium = 11205 * 1.25 = ₹14,006.25
      - Cap = ₹100/acre => total cap ₹500.00 (Binding case)
    Expected outputs:
      - Farmer = ₹500.00 (capped)
      - CSR (30%) = ₹4,201.88
      - Govt (residual) = 14006.25 - 4201.88 - 500.00 = ₹9,304.37
      - Sum = 500.00 + 4201.88 + 9304.37 = ₹14,006.25
    """
    prem = compute_premium(
        claim_prob_pct=12.45,
        sum_insured_inr=150000.0,
        loss_severity_pct=60.0,
        loading_factor=0.25,
    )
    assert prem.expected_loss_inr == 11205.00
    assert prem.gross_premium_inr == 14006.25

    # Enforce ₹100/acre cap to replicate the worked example
    fund = compute_funding_split(
        premium=prem.gross_premium_inr,
        area_acres=5.0,
        cap_per_acre_inr=100.0,
        total_sum_insured_inr=150000.0,
    )

    assert fund.farmer_capped is True
    assert fund.farmer_inr == 500.00
    assert fund.csr_inr == 4201.88
    assert fund.govt_inr == 9304.37
    assert fund.total_premium_inr == 14006.25
    # Exact sum check
    assert fund.farmer_inr + fund.csr_inr + fund.govt_inr == 14006.25
    # Generosity comparison check: 500 / 150000 = 0.3333%
    assert round(fund.farmer_share_of_sum_insured_pct, 2) == 0.33


def test_worked_example_2_uncapped_washim_gram():
    """Verify Section 2.3 worked example from docs/pricing_design.md.

    Inputs:
      - 2.0 acres, SI = ₹18,000 / acre => Total SI = ₹36,000.00
      - Claim prob P = 8.40%
      - Expected Loss = 0.084 * 36000 * 0.60 = ₹1,814.40
      - Gross Premium = 1814.40 * 1.25 = ₹2,268.00
      - Cap = ₹200/acre => total cap ₹400.00
      - Farmer raw 5% = ₹113.40 < ₹400.00 => Cap does NOT bind.
    Expected outputs:
      - Farmer = ₹113.40 (5.0%)
      - CSR (30%) = ₹680.40
      - Govt (residual 65%) = ₹1,474.20
      - Sum = 113.40 + 680.40 + 1474.20 = ₹2,268.00
    """
    prem = compute_premium(
        claim_prob_pct=8.40,
        sum_insured_inr=36000.0,
        loss_severity_pct=60.0,
        loading_factor=0.25,
    )
    assert prem.expected_loss_inr == 1814.40
    assert prem.gross_premium_inr == 2268.00

    fund = compute_funding_split(
        premium=prem.gross_premium_inr,
        area_acres=2.0,
        cap_per_acre_inr=200.0,
        total_sum_insured_inr=36000.0,
    )

    assert fund.farmer_capped is False
    assert fund.farmer_inr == 113.40
    assert fund.csr_inr == 680.40
    assert fund.govt_inr == 1474.20
    assert fund.total_premium_inr == 2268.00
    assert fund.farmer_inr + fund.csr_inr + fund.govt_inr == 2268.00
    assert round(fund.farmer_share_of_sum_insured_pct, 3) == 0.315


def test_relative_hazard_multiplier_risk_tiers():
    """Verify Relative Climate Hazard Multiplier (M_i) tier boundaries & non-refusal."""
    # Tier 1: M_i < 1.15
    t1 = assign_risk_tier(hazard_multiplier=1.05)
    assert t1.tier == 1
    assert "Standard" in t1.label
    assert t1.mandatory_advisory is False

    # Tier 2: 1.15 <= M_i < 1.40
    t2 = assign_risk_tier(hazard_multiplier=1.28)
    assert t2.tier == 2
    assert "Elevated" in t2.label
    assert t2.mandatory_advisory is True

    # Tier 3: M_i >= 1.40 (Cover NEVER refused; mandatory advisory)
    t3 = assign_risk_tier(hazard_multiplier=1.55)
    assert t3.tier == 3
    assert "High Risk" in t3.label
    assert t3.mandatory_advisory is True


def test_instalment_schedule_amortisation_mechanics():
    """Verify Section 3.2 monthly amortisation schedule with 4.0% default rate.

    Principal: ₹500.00, N: 3 months, Rate: 4.0% p.a.
    Monthly payments: ₹167.78 each month, closing to 0.00.
    """
    schedule = compute_instalment_schedule(
        farmer_premium=500.0,
        n=3,
        annual_rate_pct=4.0,
    )
    assert len(schedule) == 3

    # Check monthly scheduled payments
    assert schedule[0].amount_inr == 167.78
    assert schedule[0].interest_inr == 1.67
    assert schedule[0].principal_inr == 166.11
    assert schedule[0].closing_balance_inr == 333.89

    assert schedule[1].amount_inr == 167.78
    assert schedule[1].interest_inr == 1.11
    assert schedule[1].principal_inr == 166.67
    assert schedule[1].closing_balance_inr == 167.22

    assert schedule[2].amount_inr == 167.78
    assert schedule[2].interest_inr == 0.56
    assert schedule[2].principal_inr == 167.22
    assert schedule[2].closing_balance_inr == 0.00

    total_repaid = sum(i.principal_inr for i in schedule)
    assert round(total_repaid, 2) == 500.00


def test_quote_endpoint_full_specification():
    """Test POST /api/quote with complete Part R3 parameters."""
    payload = {
        "district": "Akola",
        "crop": "Soybean",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
        "financing_term_instalments": 3,
        "season": "Kharif",
        "year": 2024,
    }
    resp = client.post("/api/quote", json=payload)
    assert resp.status_code == 200, resp.text
    data = resp.json()

    assert data["quote_id"].startswith("Q-")
    assert data["district"] == "Akola"
    assert data["crop"] == "Soybean"
    assert data["area_acres"] == 5.0
    assert data["sum_insured_per_acre_inr"] == 30000.0
    assert data["total_sum_insured_inr"] == 150000.0
    assert data["total_sum_insured_lakh"] == 1.5

    # Parameter uncertainty interval
    assert "claim_prob_parameter_uncertainty_interval" in data
    ci = data["claim_prob_parameter_uncertainty_interval"]
    assert len(ci) == 2
    assert 0.0 < ci[0] <= ci[1] < 100.0

    # Relative multiplier and tier
    assert "relative_hazard_multiplier" in data
    assert data["risk_tier"] in (1, 2, 3)

    # Funding breakdown exact paisa invariant
    funding = data["funding"]
    sum_funding = round(funding["govt_inr"] + funding["csr_inr"] + funding["farmer_inr"], 2)
    assert sum_funding == round(data["gross_premium_inr"], 2)

    # Instalments
    assert len(data["instalment_schedule"]) == 3
    assert data["instalment_schedule"][-1]["closing_balance_inr"] == 0.00

    # Disclosures & notices
    assert "area_level_notice" in data
    assert "financing_disclosure" in data
    assert data["data_source"] == "synthetic"


def test_policy_binding_and_listing_lifecycle():
    """Test binding quote into policy register and filtering policies."""
    # 1. Quote
    q_resp = client.post(
        "/api/quote",
        json={
            "district": "Buldhana",
            "crop": "Soybean",
            "area_acres": 4.0,
            "sum_insured_per_acre_inr": 40000.0,
            "sowing_date": "2026-12-15",
        },
    )
    assert q_resp.status_code == 200
    q_data = q_resp.json()
    qid = q_data["quote_id"]

    # 2. Issue Policy (if already exists, test list anyway)
    p_resp = client.post("/api/policies", json={"quote_id": qid})
    assert p_resp.status_code in (201, 409)
    p_data = p_resp.json()
    assert p_data["policy_id"].startswith("POL-")
    assert p_data["quote_id"] == qid
    assert p_data["status"] == "Active"

    # 3. List Policies with filter
    list_resp = client.get(f"/api/policies?district={p_data['district']}")
    assert list_resp.status_code == 200
    plist = list_resp.json()
    assert any(p["policy_id"] == p_data["policy_id"] for p in plist)


def test_quote_unknown_district_404():
    resp = client.post(
        "/api/quote",
        json={
            "district": "Atlantis",
            "crop": "Soybean",
            "area_acres": 5.0,
        },
    )
    assert resp.status_code == 404


def test_simulate_season_outcomes_and_register_summary():
    """Verify batch season outcome simulation and register summary aggregation."""
    # 1. Issue a policy
    q_resp = client.post(
        "/api/quote",
        json={
            "district": "Parbhani",
            "crop": "Soybean",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
            "sowing_date": "2026-12-15",
        },
    )
    assert q_resp.status_code == 200
    qid = q_resp.json()["quote_id"]

    p_resp = client.post("/api/policies", json={"quote_id": qid})
    assert p_resp.status_code in (201, 409)

    # 2. Simulate season outcomes for open policies
    sim_resp = client.post("/api/policies/simulate-season-outcomes?force_all=true")
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert sim_data["total_policies_simulated"] >= 1
    assert "quoted_expected_claims" in sim_data
    assert "difference_explanation" in sim_data
    assert len(sim_data["outcomes"]) >= 1

    # Check honest reporting
    exp_text = sim_data["difference_explanation"].lower()
    assert "stochastic" in exp_text or "cohort" in exp_text

    # 3. Check that latest_outcome is populated in /api/policies
    list_resp = client.get("/api/policies")
    assert list_resp.status_code == 200
    policies = list_resp.json()
    assert len(policies) >= 1
    sample_policy = policies[0]
    assert "latest_outcome" in sample_policy
    if sample_policy["latest_outcome"]:
        assert "event_triggered" in sample_policy["latest_outcome"]
        assert "simulated_claim_inr" in sample_policy["latest_outcome"]

    # 4. Check register summary endpoint
    sum_resp = client.get("/api/portfolio/register-summary")
    assert sum_resp.status_code == 200
    sum_data = sum_resp.json()
    assert sum_data["is_empty"] is False
    assert sum_data["total_portfolio_units"] >= 1
    assert sum_data["total_sum_insured_inr"] > 0
    assert "funding" in sum_data
    assert "reserve_requirement" in sum_data
    assert "temporal_windows" in sum_data
    assert len(sum_data["temporal_windows"]) == 5
    assert sum_data["reserve_requirement"]["point_estimate_crore"] >= 0
