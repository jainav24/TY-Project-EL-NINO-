"""Unit tests for backend.pricing.funding and backend.pricing.instalments.

Validates:
1. Property-based invariant: Shares sum to 100% and gross premium across inputs.
2. Cap behavior: Excess moved to government with cap_applied=True and explanation.
3. Configuration validation: Non-100% or out-of-bound configurations rejected.
4. Hand-computed amortisation: Matches docs/pricing_design.md to the paisa.
5. Property-based amortisation: Schedule closes to zero balance across terms.
6. Zero interest rate case handled cleanly.
7. Statutory rate ceiling: Rates exceeding cap are strictly rejected.
"""

import random
from decimal import Decimal

import pytest

from backend.pricing.funding import split
from backend.pricing.instalments import amortise


def test_property_based_shares_sum_to_exact_total_and_100pct():
    """Property-based test: For 500+ random premiums and valid share combinations,

    Government + Sponsor + Farmer shares MUST sum to gross premium to the exact paisa.
    """
    rng = random.Random(42)

    for _ in range(500):
        # Premium from ₹10.00 up to ₹1,00,00,000.00
        prem = round(rng.uniform(10.0, 10000000.0), 2)
        # Gov in [60.0, 70.0], Sponsor in [25.0, 35.0] such that sum <= 100
        gov_share = round(rng.uniform(60.0, 68.0), 1)
        # Max sponsor allowed so gov + sponsor <= 100
        max_spon = min(35.0, 100.0 - gov_share)
        sponsor_share = round(rng.uniform(25.0, max_spon), 1)
        cap = round(rng.uniform(100.0, 10000.0), 2)

        res = split(
            premium=prem,
            gov_share=gov_share,
            sponsor_share=sponsor_share,
            farmer_cap=cap,
        )

        # Invariant 1: Paisa sum equals total premium exactly
        assert res.gov_inr + res.sponsor_inr + res.cap_topup_inr + res.farmer_inr == res.total_premium_inr
        # Invariant 2: Percentage sum equals 100% exactly
        assert res.gov_pct + res.sponsor_pct + res.cap_topup_pct + res.farmer_pct == Decimal("100.00")


def test_funding_cap_behaviour_and_explanation():
    """Verify cap binding behavior and separate cap top-up tracking."""
    # Premium = ₹10,000.00, Gov = 65%, Sponsor = 30%, Farmer remainder = 5% (₹500.00)
    # Set cap = ₹300.00 -> Cap binds, excess ₹200.00 tracked as cap_topup
    res_capped = split(
        premium=10000.00,
        gov_share=65.0,
        sponsor_share=30.0,
        farmer_cap=300.00,
    )

    assert res_capped.cap_applied is True
    assert res_capped.farmer_inr == Decimal("300.00")
    assert res_capped.sponsor_inr == Decimal("3000.00")
    # Scheme-defined gov share remains 65% (6500), cap top-up is separate 200 (2%)
    assert res_capped.gov_inr == Decimal("6500.00")
    assert res_capped.gov_pct == Decimal("65.00")
    assert res_capped.cap_topup_inr == Decimal("200.00")
    assert res_capped.cap_topup_pct == Decimal("2.00")
    total_shares = res_capped.gov_inr + res_capped.sponsor_inr + res_capped.cap_topup_inr + res_capped.farmer_inr
    assert total_shares == Decimal("10000.00")
    assert "capped at INR 300.00" in res_capped.explanation

    # Uncapped case: Farmer raw share ₹500 <= cap ₹800
    res_uncapped = split(
        premium=10000.00,
        gov_share=65.0,
        sponsor_share=30.0,
        farmer_cap=800.00,
    )
    assert res_uncapped.cap_applied is False
    assert res_uncapped.farmer_inr == Decimal("500.00")
    assert res_uncapped.gov_inr == Decimal("6500.00")
    assert res_uncapped.sponsor_inr == Decimal("3000.00")


def test_invalid_share_configurations_rejected():
    """Reject invalid share configurations (out of range or > 100%)."""
    # Gov below 60%
    with pytest.raises(ValueError, match="Government share must be between 60% and 70%"):
        split(premium=5000.0, gov_share=55.0, sponsor_share=30.0)

    # Gov above 70%
    with pytest.raises(ValueError, match="Government share must be between 60% and 70%"):
        split(premium=5000.0, gov_share=75.0, sponsor_share=25.0)

    # Sponsor below 25%
    with pytest.raises(ValueError, match="Sponsor share must be between 25% and 35%"):
        split(premium=5000.0, gov_share=65.0, sponsor_share=20.0)

    # Sponsor above 35%
    with pytest.raises(ValueError, match="Sponsor share must be between 25% and 35%"):
        split(premium=5000.0, gov_share=65.0, sponsor_share=40.0)

    # Sum exceeds 100% (Gov 70% + Sponsor 35% = 105%)
    with pytest.raises(ValueError, match="exceeds 100%"):
        split(premium=5000.0, gov_share=70.0, sponsor_share=35.0)


def test_amortisation_matches_hand_computed_example_to_paisa():
    """Verify hand-computed amortisation from docs/pricing_design.md Section 3.2.

    Inputs: P = ₹500.00, N = 3 months, R = 4.0% p.a., monthly.
    Expected schedule:
      Month 1: Open=500.00, Int=1.67, Prin=166.11, Pmt=167.78, Close=333.89
      Month 2: Open=333.89, Int=1.11, Prin=166.67, Pmt=167.78, Close=167.22
      Month 3: Open=167.22, Int=0.56, Prin=167.22, Pmt=167.78, Close=0.00
      Totals: Interest=3.34, Principal=500.00, Instalments=503.34
    """
    rows, totals = amortise(
        principal=500.00,
        annual_rate=4.0,
        n_instalments=3,
        frequency="monthly",
    )

    assert len(rows) == 3

    # Month 1
    assert rows[0].date_index == 1
    assert rows[0].opening_balance == Decimal("500.00")
    assert rows[0].interest == Decimal("1.67")
    assert rows[0].principal == Decimal("166.11")
    assert rows[0].instalment == Decimal("167.78")
    assert rows[0].closing_balance == Decimal("333.89")

    # Month 2
    assert rows[1].date_index == 2
    assert rows[1].opening_balance == Decimal("333.89")
    assert rows[1].interest == Decimal("1.11")
    assert rows[1].principal == Decimal("166.67")
    assert rows[1].instalment == Decimal("167.78")
    assert rows[1].closing_balance == Decimal("167.22")

    # Month 3
    assert rows[2].date_index == 3
    assert rows[2].opening_balance == Decimal("167.22")
    assert rows[2].interest == Decimal("0.56")
    assert rows[2].principal == Decimal("167.22")
    assert rows[2].instalment == Decimal("167.78")
    assert rows[2].closing_balance == Decimal("0.00")

    # Totals
    assert totals.total_interest == Decimal("3.34")
    assert totals.total_principal == Decimal("500.00")
    assert totals.total_instalments == Decimal("503.34")


def test_amortisation_schedule_closes_to_zero_across_property_range():
    """Property-based test: For 200+ random loans and terms, schedule closes to zero."""
    rng = random.Random(42)

    for _ in range(200):
        principal = round(rng.uniform(100.0, 50000.0), 2)
        rate = round(rng.uniform(0.5, 9.9), 2)
        n = rng.randint(1, 12)

        schedule = amortise(principal=principal, annual_rate=rate, n_instalments=n)

        # Invariant 1: Final closing balance must be strictly 0.00
        assert schedule.rows[-1].closing_balance == Decimal("0.00")
        # Invariant 2: Total principal repaid must equal loan principal
        assert schedule.totals.total_principal == Decimal(str(principal)).quantize(Decimal("0.01"))
        # Invariant 3: Total instalments must equal principal + interest
        assert schedule.totals.total_instalments == (
            schedule.totals.total_principal + schedule.totals.total_interest
        )


def test_zero_percent_rate_case():
    """Handle 0% interest rate without divide-by-zero, closing to zero balance."""
    rows, totals = amortise(
        principal=1000.00,
        annual_rate=0.0,
        n_instalments=4,
    )

    assert len(rows) == 4
    assert totals.total_interest == Decimal("0.00")
    assert totals.total_principal == Decimal("1000.00")
    assert totals.total_instalments == Decimal("1000.00")

    for r in rows:
        assert r.interest == Decimal("0.00")
        assert r.instalment == r.principal

    assert rows[-1].closing_balance == Decimal("0.00")


def test_rate_above_cap_rejected():
    """Statutory rate cap enforcement: Rates above 10.0% rejected with ValueError."""
    with pytest.raises(ValueError, match="exceeds maximum statutory cap of 10.0%"):
        amortise(principal=1000.00, annual_rate=12.0, n_instalments=3)

    with pytest.raises(ValueError, match="Annual rate cannot be negative"):
        amortise(principal=1000.00, annual_rate=-2.0, n_instalments=3)
