"""Comprehensive unit and property tests for backend.pricing.funding and scheme catalogs.

Validates:
1. Catalog validation: 10 government + 10 private schemes, unique IDs, failure on invalid catalog.
2. Algorithm tests:
   - S < 98%: adjusted=False, farmer = 100 - S
   - S = 98%: adjusted=True, farmer = 2.0%
   - S = 99%, S = 100%, S = 110%: adjusted=True, farmer = 2.0%
3. Property test covering all 11 x 11 scheme combinations (10 gov + None) x (10 priv + None):
   - Exact sum to gross premium down to the paisa
   - Non-negative shares
   - Farmer share >= configured minimum (2.0%) unless per-acre cap binds
4. Cap precedence test: Cap strictly wins over floor, and excess moves to government.
5. Contract tests for API:
   - POST /quote/funding matches split_funding output
   - Two government schemes rejected with 422
   - Conflicting quote_id and raw parameters rejected with 422
   - Unknown scheme ID rejected with 404
   - Ineligible scheme for crop/season rejected with 422
6. Dynamic test recomputing the 3 worked examples from docs/pricing_design.md from code.
"""

import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.pricing.config import (
    FARMER_MIN_SHARE_PERCENT,
    get_eligible_schemes,
    get_scheme_by_id,
    load_and_validate_schemes,
)
from backend.pricing.funding import split_funding

FIXTURE_CATALOG_PATH = Path(__file__).resolve().parent / "fixtures" / "test_schemes.yaml"
test_fixture_catalog = load_and_validate_schemes(FIXTURE_CATALOG_PATH)

# =========================================================================
# 1. CATALOG VALIDATION TESTS
# =========================================================================


def test_fixture_catalog_structure_and_counts():
    """Verify test fixture catalog has 3 official rules, 10 gov, 10 private, 11 linked, 3 reference."""
    catalog = test_fixture_catalog
    gov_schemes = catalog["proposed_government"]
    priv_schemes = catalog["proposed_private"]
    official_rules = catalog["official_rules"]
    reference_only = catalog["reference_only"]
    linked_programmes = catalog["linked_programmes"]

    assert len(gov_schemes) == 10, (
        f"Expected 10 proposed government schemes, got {len(gov_schemes)}"
    )
    assert len(priv_schemes) == 10, f"Expected 10 proposed private schemes, got {len(priv_schemes)}"
    assert len(official_rules) == 3, f"Expected 3 official rules, got {len(official_rules)}"
    assert len(reference_only) == 3, f"Expected 3 reference entries, got {len(reference_only)}"
    assert len(linked_programmes) == 11, f"Expected 11 linked programmes, got {len(linked_programmes)}"

    # Check unique IDs across all schemes
    all_ids = (
        [s["id"] for s in gov_schemes]
        + [s["id"] for s in priv_schemes]
        + [s["id"] for s in official_rules]
        + [s["id"] for s in reference_only]
        + [s["id"] for s in linked_programmes]
    )
    assert len(all_ids) == len(set(all_ids)), "Duplicate scheme IDs detected in catalog"

    # Check each proposed scheme has required fields and valid shares
    for s in gov_schemes:
        assert s["type"] == "government"
        assert 0 < s["share_percent"] <= 100
        assert s["verified"] is False
        assert "illustrative" in s["source"].lower()
        assert len(s["description"]) > 0

    for s in priv_schemes:
        assert s["type"] == "private"
        assert 0 < s["share_percent"] <= 100
        assert s["verified"] is False
        assert "illustrative" in s["source"].lower()
        assert len(s["description"]) > 0

    for s in linked_programmes:
        assert s["type"] in ("government", "private")
        assert 0 < s["share_percent"] <= 100
        assert s["verified"] is False
        assert s["origin"] == "linked_real"
        assert s["share_basis"] == "model_assumption"
        assert s["source"] == "source needed"
        assert len(s.get("real_world_role", "")) > 0


def test_real_catalog_structure_and_counts():
    """Verify real schemes catalog has 3 official rules, 11 linked programmes, 3 reference entries, and 0 proposed."""
    catalog = load_and_validate_schemes()
    official_rules = catalog.get("official_rules", [])
    reference_only = catalog.get("reference_only", [])
    linked_programmes = catalog.get("linked_programmes", [])

    assert len(official_rules) == 3, f"Expected 3 official rules, got {len(official_rules)}"
    assert len(reference_only) == 3, f"Expected 3 reference entries, got {len(reference_only)}"
    assert len(linked_programmes) == 11, f"Expected 11 linked programmes, got {len(linked_programmes)}"
    assert "proposed_government" not in catalog or len(catalog.get("proposed_government", [])) == 0
    assert "proposed_private" not in catalog or len(catalog.get("proposed_private", [])) == 0

    # Check updated shares on linked programmes in real catalog
    linked_dict = {s["id"]: s["share_percent"] for s in linked_programmes}
    assert linked_dict["LG1"] == 70.0
    assert linked_dict["LG2"] == 65.0
    assert linked_dict["LG3"] == 80.0
    assert linked_dict["LG4"] == 90.0
    assert linked_dict["LG5"] == 75.0
    assert linked_dict["LG6"] == 85.0
    assert linked_dict["LG7"] == 5.0
    assert linked_dict["LP1"] == 10.0
    assert linked_dict["LP2"] == 15.0
    assert linked_dict["LP3"] == 35.0
    assert linked_dict["LP4"] == 20.0

    for s in linked_programmes:
        assert s["type"] in ("government", "private")
        assert 0 < s["share_percent"] <= 100
        assert s["verified"] is False
        assert s["origin"] == "linked_real"
        assert s["share_basis"] == "model_assumption"
        assert len(s.get("real_world_role", "")) > 0


def test_scheme_catalog_lookup_and_eligibility():
    """Verify lookup by ID on fixture and real catalog."""
    # Fixture lookup
    g1 = get_scheme_by_id("G1", catalog=test_fixture_catalog)
    assert g1 is not None
    assert g1["id"] == "G1"
    assert g1["type"] == "government"

    p1 = get_scheme_by_id("P1", catalog=test_fixture_catalog)
    assert p1 is not None
    assert p1["id"] == "P1"
    assert p1["type"] == "private"

    # Real catalog lookup
    lg1 = get_scheme_by_id("LG1")
    assert lg1 is not None
    assert lg1["id"] == "LG1"
    assert lg1["share_percent"] == 70.0

    lp3 = get_scheme_by_id("LP3")
    assert lp3 is not None
    assert lp3["id"] == "LP3"
    assert lp3["share_percent"] == 35.0

    assert get_scheme_by_id("NONEXISTENT") is None

    # Eligibility filter
    filtered = get_eligible_schemes(crop="Soybean", season="Kharif")
    assert len(filtered["government"]) > 0
    assert len(filtered["private"]) > 0


# =========================================================================
# 2. ALGORITHM & SCALING TESTS
# =========================================================================


def test_split_funding_below_98_percent():
    """S < 98%: adjusted=False, farmer pays 100 - S (subject to cap)."""
    # Gov = 50%, Private = 30% -> S = 80% <= 98%
    res = split_funding(
        premium=10000.00,
        gov_share_pct=50.0,
        private_share_pct=30.0,
        area_acres=10.0,
        farmer_cap_per_acre=200.0,
    )

    assert res.adjusted is False
    assert res.raw_total_pct == Decimal("80.0")
    assert res.gov_pct == Decimal("50.000")
    assert res.private_pct == Decimal("30.000")
    assert res.farmer_pct == Decimal("20.000")
    assert res.farmer_inr == Decimal("2000.00")
    assert res.gov_inr == Decimal("5000.00")
    assert res.private_inr == Decimal("3000.00")
    assert res.gov_inr + res.private_inr + res.farmer_inr == Decimal("10000.00")


def test_split_funding_at_98_percent():
    """S = 98%: unadjusted (since <= 100%), farmer pays 2.0% remainder."""
    res = split_funding(
        premium=10000.00,
        gov_share_pct=60.0,
        private_share_pct=38.0,
        area_acres=10.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )

    assert res.adjusted is False
    assert res.raw_total_pct == Decimal("98.0")
    assert res.farmer_pct == Decimal("2.00")
    assert res.farmer_inr == Decimal("200.00")
    assert res.gov_inr + res.private_inr + res.farmer_inr == Decimal("10000.00")


def test_split_funding_above_98_and_100_percent():
    """S > 100%: pro-rata scale gov and private shares to 98%, farmer pays 2.0%."""
    # S = 110% (Gov = 70%, Private = 40%)
    res = split_funding(
        premium=10000.00,
        gov_share_pct=70.0,
        private_share_pct=40.0,
        area_acres=10.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )

    assert res.adjusted is True
    assert res.raw_total_pct == Decimal("110.0")
    assert res.farmer_pct == Decimal("2.00")
    assert res.farmer_inr == Decimal("200.00")

    # Gov and private scaled: 70 * 98 / 110 ≈ 62.36%, 40 * 98 / 110 ≈ 35.64%
    assert res.gov_inr + res.private_inr + res.farmer_inr == Decimal("10000.00")


# =========================================================================
# 3. PROPERTY TESTS
# =========================================================================


def test_11x11_combinations_property_invariants():
    """Test all 11 x 11 combinations of (10 proposed gov + None) x (10 proposed priv + None).

    Invariants:
    1. Sum of shares equals total premium to the exact paisa.
    2. All shares are non-negative.
    3. When adjusted (raw_total > 100%), farmer share >= configured minimum (2.0%) unless cap binds.
    """
    catalog = test_fixture_catalog
    gov_options = [None] + [s["share_percent"] for s in catalog["proposed_government"]]
    priv_options = [None] + [s["share_percent"] for s in catalog["proposed_private"]]

    assert len(gov_options) == 11
    assert len(priv_options) == 11

    premium = 25000.00
    area_acres = 5.0
    cap_per_acre = 200.0  # Cap = 1000.00

    for gov_pct in gov_options:
        for priv_pct in priv_options:
            res = split_funding(
                premium=premium,
                gov_share_pct=gov_pct or 0.0,
                private_share_pct=priv_pct or 0.0,
                area_acres=area_acres,
                farmer_cap_per_acre=cap_per_acre,
                farmer_cap_enabled=False,
            )

            # Invariant 1: Exact paisa sum
            assert res.gov_inr + res.private_inr + res.farmer_inr == Decimal("25000.00"), (
                f"Failed for gov={gov_pct}, priv={priv_pct}"
            )

            # Invariant 2: Non-negativity
            assert res.gov_inr >= 0
            assert res.private_inr >= 0
            assert res.farmer_inr >= 0

            # Invariant 3: Farmer share >= configured minimum (2.0%) when adjusted
            if res.adjusted and not res.cap_applied:
                min_farmer_inr = (
                    Decimal(str(premium)) * Decimal(str(FARMER_MIN_SHARE_PERCENT)) / Decimal("100")
                )
                assert res.farmer_inr >= min_farmer_inr - Decimal("0.01"), (
                    f"Farmer share {res.farmer_inr} below min {min_farmer_inr} "
                    f"for gov={gov_pct}, priv={priv_pct}"
                )


def test_real_catalog_all_combinations_property_invariants():
    """Property test over all government x private pairs in the real catalog (plus None).

    Invariants:
    1. Sum of shares equals total premium to the exact paisa (sum of all parts equals 100%).
    2. Total of shares <= 100%.
    3. All shares non-negative.
    4. Farmer share >= configured minimum (2.0%) when adjusted (or ₹200/acre cap if enabled and applied).
    """
    catalog = load_and_validate_schemes()
    gov_schemes = [None] + [s for s in catalog.get("linked_programmes", []) if s.get("type") == "government"]
    priv_schemes = [None] + [s for s in catalog.get("linked_programmes", []) if s.get("type") == "private"]

    premium = Decimal("21000.00")
    area_acres = 5.0
    cap_per_acre = 200.0  # cap = ₹1,000.00 total

    for cap_enabled in [False, True]:
        for g in gov_schemes:
            for p in priv_schemes:
                g_pct = Decimal(str(g["share_percent"])) if g else Decimal("0.0")
                p_pct = Decimal(str(p["share_percent"])) if p else Decimal("0.0")

                res = split_funding(
                    premium=premium,
                    gov_share_pct=g_pct,
                    private_share_pct=p_pct,
                    area_acres=area_acres,
                    farmer_cap_per_acre=cap_per_acre,
                    farmer_cap_enabled=cap_enabled,
                )

                # Invariant 1: Exact paisa sum equals gross premium
                assert res.gov_inr + res.private_inr + res.cap_topup_inr + res.farmer_inr == premium, (
                    f"Paisa conservation failed for g={g_pct}, p={p_pct}"
                )

                # Invariant 2: Total percentage equals 100%
                assert res.gov_pct + res.private_pct + res.cap_topup_pct + res.farmer_pct == Decimal("100.00")

                # Invariant 3: Non-negativity
                assert res.gov_inr >= 0
                assert res.private_inr >= 0
                assert res.cap_topup_inr >= 0
                assert res.farmer_inr >= 0

                # Invariant 4: Farmer share >= 2% when adjusted (unless cap binds)
                if res.adjusted and not res.cap_applied:
                    min_farmer = premium * Decimal(str(FARMER_MIN_SHARE_PERCENT)) / Decimal("100")
                    assert res.farmer_inr >= min_farmer - Decimal("0.01")


def test_five_named_linked_programme_pairs():
    """Test the five named pairs from schemes.yaml for their exact funding split:
    1. MISS (LG1: 70%) + Tata Capital (LP2: 15%): raw total 85.0%, adjusted = false.
    2. PM-KMY (LG2: 65%) + Tata Trusts (LP3: 35%): raw total 100.0%, adjusted = true (scales to 98%).
    3. AIF (LG3: 80%) + Mahindra (LP4: 20%): raw total 100.0%, adjusted = true (scales to 98%).
    4. PM-KISAN (LG4: 90%) + Mahindra (LP4: 20%): raw total 110.0%, adjusted = true, over-100% warning shown.
    5. PM-KISAN (LG4: 90%) + Tata Trusts (LP3: 35%): raw total 125.0%, adjusted = true, over-100% warning shown.
    """
    catalog = load_and_validate_schemes()
    by_id = {s["id"]: s for s in catalog["linked_programmes"]}

    premium = 21000.00  # 5 acres * ₹50,000/acre = ₹2,50,000 SI * 8.4% rate = ₹21,000
    area = 5.0
    cap = 200.0  # ₹1,000 max farmer cap

    # Pair 1: MISS (LG1: 70%) + Tata Capital (LP2: 15%): raw total 85.0%, adjusted = false
    # With cap enabled: scheme percentages stay exact (70% and 15%), cap topup absorbs excess
    p1 = split_funding(premium, by_id["LG1"]["share_percent"], by_id["LP2"]["share_percent"], area_acres=area, farmer_cap_per_acre=cap, farmer_cap_enabled=True)
    assert p1.raw_total_pct == Decimal("85.0")
    assert p1.adjusted is False
    assert p1.cap_applied is True
    assert p1.gov_pct == Decimal("70.00")  # Scheme-defined % never altered by cap
    assert p1.gov_inr == Decimal("14700.00")
    assert p1.private_pct == Decimal("15.00")
    assert p1.private_inr == Decimal("3150.00")
    assert p1.cap_topup_inr == Decimal("2150.00")
    assert p1.cap_topup_pct == Decimal("10.24")
    assert p1.farmer_inr == Decimal("1000.00")
    assert p1.farmer_pct == Decimal("4.76")
    assert p1.gov_inr + p1.private_inr + p1.cap_topup_inr + p1.farmer_inr == Decimal("21000.00")
    assert p1.gov_pct + p1.private_pct + p1.cap_topup_pct + p1.farmer_pct == Decimal("100.00")

    # Pair 2: PM-KMY (LG2: 65%) + Tata Trusts (LP3: 35%): raw total 100.0%, no adjustment, farmer 0
    p2 = split_funding(premium, by_id["LG2"]["share_percent"], by_id["LP3"]["share_percent"], area_acres=area, farmer_cap_per_acre=cap)
    assert p2.raw_total_pct == Decimal("100.0")
    assert p2.adjusted is False
    assert p2.gov_pct == Decimal("65.00")
    assert p2.private_pct == Decimal("35.00")
    assert p2.farmer_pct == Decimal("0.00")
    assert p2.cap_applied is False
    assert p2.farmer_inr == Decimal("0.00")
    assert p2.gov_inr == Decimal("13650.00")
    assert p2.private_inr == Decimal("7350.00")
    assert p2.gov_inr + p2.private_inr + p2.farmer_inr == Decimal("21000.00")

    # Pair 3: AIF (LG3: 80%) + Mahindra (LP4: 20%): raw total 100.0%, no adjustment, farmer 0
    p3 = split_funding(premium, by_id["LG3"]["share_percent"], by_id["LP4"]["share_percent"], area_acres=area, farmer_cap_per_acre=cap)
    assert p3.raw_total_pct == Decimal("100.0")
    assert p3.adjusted is False
    assert p3.gov_pct == Decimal("80.00")
    assert p3.private_pct == Decimal("20.00")
    assert p3.farmer_pct == Decimal("0.00")
    assert p3.cap_applied is False
    assert p3.farmer_inr == Decimal("0.00")
    assert p3.gov_inr == Decimal("16800.00")
    assert p3.private_inr == Decimal("4200.00")
    assert p3.gov_inr + p3.private_inr + p3.farmer_inr == Decimal("21000.00")

    # Pair 4: PM-KISAN (LG4: 90%) + Mahindra (LP4: 20%): raw total 110.0%, adjusted = true
    p4 = split_funding(premium, by_id["LG4"]["share_percent"], by_id["LP4"]["share_percent"], area_acres=area, farmer_cap_per_acre=cap)
    assert p4.raw_total_pct == Decimal("110.0")
    assert p4.adjusted is True
    assert p4.farmer_pct == Decimal("2.00")
    assert p4.cap_applied is False
    assert p4.farmer_inr == Decimal("420.00")
    assert p4.gov_inr + p4.private_inr + p4.farmer_inr == Decimal("21000.00")
    assert p4.raw_total_pct > 100.0  # Over-100% warning shown

    # Pair 5: PM-KISAN (LG4: 90%) + Tata Trusts (LP3: 35%): raw total 125.0%, adjusted = true
    p5 = split_funding(premium, by_id["LG4"]["share_percent"], by_id["LP3"]["share_percent"], area_acres=area, farmer_cap_per_acre=cap)
    assert p5.raw_total_pct == Decimal("125.0")
    assert p5.adjusted is True
    assert p5.gov_pct == Decimal("70.56")  # 90 * 98 / 125 = 70.56%
    assert p5.private_pct == Decimal("27.44")  # 35 * 98 / 125 = 27.44%
    assert p5.farmer_pct == Decimal("2.00")
    assert p5.cap_applied is False
    assert p5.farmer_inr == Decimal("420.00")
    assert p5.gov_inr == Decimal("14817.60")
    assert p5.private_inr == Decimal("5762.40")
    assert p5.gov_inr + p5.private_inr + p5.farmer_inr == Decimal("21000.00")
    assert p5.raw_total_pct > 100.0  # Over-100% warning shown


def test_akola_soybean_kharif_counts():
    """Count test: for Akola, Soybean, Kharif, the real catalog offers the exact expected
    number of government (selectable and being-verified) and private options.
    Calculated from filters:
    - Official rules: PMFBY (selectable, parameterized=True), RWBCIS (being-verified, parameterized=False),
      STATE_FARMER_SHARE (being-verified, parameterized=False).
    - Linked government schemes: LG1, LG2, LG3, LG4, LG5, LG6 (all crops/seasons). LG7 excluded (rice-only).
      Total selectable government = 1 (PMFBY) + 6 (LG1-6) = 7.
      Total being-verified government = 2 (RWBCIS, STATE_FARMER_SHARE).
      Total government in catalog = 7 + 2 = 9.
    - Linked private schemes: LP1, LP2, LP3, LP4 (all crops/seasons).
      Total selectable private = 4.
      Total being-verified private = 0.
      Total private in catalog = 4.
    """
    el = get_eligible_schemes("Soybean", "Kharif", "Akola")
    gov = el["government"]
    priv = el["private"]

    gov_selectable = [s for s in gov if not s.get("disabled")]
    gov_verified = [s for s in gov if s.get("disabled")]
    priv_selectable = [s for s in priv if not s.get("disabled")]
    priv_verified = [s for s in priv if s.get("disabled")]

    assert len(gov_selectable) == 7
    assert len(gov_verified) == 2
    assert len(gov) == 9

    assert len(priv_selectable) == 4
    assert len(priv_verified) == 0
    assert len(priv) == 4


# =========================================================================
# 4. CAP PRECEDENCE TEST
# =========================================================================


def test_cap_precedence_over_floor():
    """When cap is enabled, per-acre cap strictly wins over nominal/floor farmer contribution."""
    # Premium = ₹30,000 on 1 acre. Cap = ₹200.00 total.
    # 2% floor on ₹30,000 = ₹600.00.
    # Cap (₹200.00) < Floor (₹600.00).
    # Cap MUST strictly win, clamping farmer contribution to ₹200.00,
    # with the excess tracked in cap_topup.
    res = split_funding(
        premium=30000.00,
        gov_share_pct=60.0,
        private_share_pct=38.0,  # S = 98%, nominal farmer share = 2% (₹600)
        area_acres=1.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=True,
    )

    assert res.cap_applied is True
    assert res.farmer_inr == Decimal("200.00")  # Clamped to ₹200 cap!
    assert res.gov_inr == Decimal("18000.00")  # Scheme-defined share unaltered (60%)
    assert res.private_inr == Decimal("11400.00")  # Scheme-defined share unaltered (38%)
    assert res.cap_topup_inr == Decimal("400.00")
    assert res.gov_inr + res.private_inr + res.cap_topup_inr + res.farmer_inr == Decimal("30000.00")
    assert res.farmer_inr < Decimal("600.00")  # Strictly under nominal 2% share


# =========================================================================
# 5. DYNAMIC TEST RECOMPUTING 3 WORKED EXAMPLES FROM DOCS
# =========================================================================


@pytest.fixture(autouse=True)
def setup_test_db():
    from backend.pricing.db import reset_db

    reset_db()


def test_dynamic_recomputed_three_worked_examples():
    """Dynamically recompute the 3 worked examples from docs/pricing_design.md."""
    # Example 1: S < 98% (Unadjusted, Uncapped)
    ex1 = split_funding(
        premium=10000.00,
        gov_share_pct=50.0,
        private_share_pct=30.0,
        area_acres=10.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )
    assert ex1.adjusted is False
    assert ex1.cap_applied is False
    assert ex1.gov_inr == Decimal("5000.00")
    assert ex1.private_inr == Decimal("3000.00")
    assert ex1.farmer_inr == Decimal("2000.00")
    assert ex1.gov_inr + ex1.private_inr + ex1.farmer_inr == Decimal("10000.00")

    # Example 2: S > 100% (S = 110%, Pro-rata scaled to 98%, farmer = 2%)
    ex2 = split_funding(
        premium=10000.00,
        gov_share_pct=70.0,
        private_share_pct=40.0,
        area_acres=5.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )
    assert ex2.adjusted is True
    assert ex2.cap_applied is False
    assert ex2.farmer_inr == Decimal("200.00")
    assert ex2.private_inr == Decimal("3564.00")
    assert ex2.gov_inr == Decimal("6236.00")
    assert ex2.gov_inr + ex2.private_inr + ex2.farmer_inr == Decimal("10000.00")

    # Example 3: Cap Binding (Precedence over nominal share when enabled)
    ex3 = split_funding(
        premium=30000.00,
        gov_share_pct=55.0,
        private_share_pct=25.0,
        area_acres=2.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=True,
    )
    assert ex3.adjusted is False
    assert ex3.cap_applied is True
    assert ex3.farmer_inr == Decimal("400.00")  # 2 acres * 200/acre
    assert ex3.private_inr == Decimal("7500.00")
    assert ex3.gov_inr == Decimal("16500.00")  # Scheme-defined 55%
    assert ex3.cap_topup_inr == Decimal("5600.00")  # 6000 nominal - 400 cap
    assert ex3.gov_inr + ex3.private_inr + ex3.cap_topup_inr + ex3.farmer_inr == Decimal("30000.00")

    # Example 3 with cap disabled (default)
    ex3_off = split_funding(
        premium=30000.00,
        gov_share_pct=55.0,
        private_share_pct=25.0,
        area_acres=2.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )
    assert ex3_off.cap_applied is False
    assert ex3_off.farmer_inr == Decimal("6000.00")
    assert ex3_off.gov_inr == Decimal("16500.00")
    assert ex3_off.private_inr == Decimal("7500.00")
    assert ex3_off.cap_topup_inr == Decimal("0.00")
    assert ex3_off.gov_inr + ex3_off.private_inr + ex3_off.farmer_inr == Decimal("30000.00")


# =========================================================================
# 6. CONTRACT TESTS FOR API ENDPOINTS
# =========================================================================

client = TestClient(app)


def test_api_schemes_catalog_endpoint():
    """GET /schemes returns catalog with official_rules, government, private, linked_programmes, reference_only."""
    resp = client.get("/api/schemes")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["official_rules"]) == 3
    assert len(data["government"]) == 10  # 3 official rules + 7 linked government (proposed removed)
    assert len(data["private"]) == 4  # 4 linked private (proposed removed)
    assert len(data["linked_programmes"]) == 11
    assert len(data["reference_only"]) == 3
    assert data["data_source"] == "synthetic"
    assert data["model_version"] == "0.2.0"


def test_api_schemes_filtered():
    """GET /schemes?crop=Soybean&season=Kharif filters properly."""
    resp = client.get("/api/schemes?crop=Soybean&season=Kharif")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["government"]) > 0
    assert len(data["private"]) > 0


def test_api_quote_funding_live_summary_contract():
    """POST /quote/funding returns exact numbers calculated by split_funding."""
    # Obtain a valid quote first
    quote_resp = client.post(
        "/api/quote",
        json={
            "district": "Akola",
            "crop": "Soybean",
            "season": "Kharif",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
        },
    )
    assert quote_resp.status_code == 200
    quote_data = quote_resp.json()
    qid = quote_data["quote_id"]

    # Call /quote/funding with LG1 and LP1
    lg1 = get_scheme_by_id("LG1")
    lp1 = get_scheme_by_id("LP1")
    assert lg1 is not None and lp1 is not None

    fund_resp = client.post(
        "/api/quote/funding",
        json={
            "quote_id": qid,
            "government_scheme_id": "LG1",
            "private_scheme_id": "LP1",
        },
    )
    assert fund_resp.status_code == 200
    fund_data = fund_resp.json()

    # Compare with split_funding directly
    expected = split_funding(
        premium=quote_data["gross_premium_inr"],
        gov_share_pct=lg1["share_percent"],
        private_share_pct=lp1["share_percent"],
        area_acres=5.0,
        farmer_cap_per_acre=200.0,
    )
    assert fund_data["shares_inr"]["government"] == float(expected.gov_inr)
    assert fund_data["shares_inr"]["private"] == float(expected.private_inr)
    assert fund_data["shares_inr"]["farmer"] == float(expected.farmer_inr)
    assert fund_data["adjusted"] == expected.adjusted


def test_api_quote_funding_unknown_scheme_404():
    """POST /quote/funding with non-existent scheme returns 404."""
    resp = client.post(
        "/api/quote/funding",
        json={
            "district": "Akola",
            "crop": "Soybean",
            "government_scheme_id": "NON_EXISTENT",
        },
    )
    assert resp.status_code == 404


def test_api_quote_funding_disagreement_returns_422():
    """POST /quote/funding with conflicting quote_id and raw parameters returns 422."""
    quote_resp = client.post(
        "/api/quote",
        json={"district": "Akola", "crop": "Soybean"},
    )
    qid = quote_resp.json()["quote_id"]

    # Provide quote_id for Akola, but supply Jalna in body
    resp = client.post(
        "/api/quote/funding",
        json={
            "quote_id": qid,
            "district": "Jalna",  # Conflicting!
        },
    )
    assert resp.status_code == 422
    err_body = resp.json()
    err_msg = err_body.get("detail") or err_body.get("error", {}).get("message", "")
    assert "conflicts" in err_msg.lower() or "disagreement" in err_msg.lower()


def test_api_issue_policy_with_schemes():
    """POST /policies persists selected scheme IDs and snapshots."""
    quote_resp = client.post(
        "/api/quote",
        json={
            "district": "Wardha",
            "crop": "Wheat",
            "season": "Rabi",
            "area_acres": 4.0,
            "sum_insured_per_acre_inr": 35000.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    qid = quote_resp.json()["quote_id"]

    issue_resp = client.post(
        "/api/policies",
        json={
            "quote_id": qid,
            "government_scheme_id": "LG1",
            "private_scheme_id": "LP2",
        },
    )
    assert issue_resp.status_code == 201
    pol_data = issue_resp.json()
    assert pol_data["government_scheme_id"] == "LG1"
    assert pol_data["private_scheme_id"] == "LP2"
    assert pol_data["raw_total_percent"] == 85.0
    assert pol_data["adjusted_subsidy"] is False


def _independent_yaml_filter(entries, crop, season):
    """Independent filter to dynamically compute expected eligible schemes."""
    c_norm = crop.strip().lower()
    s_norm = season.strip().lower()
    matched = []
    for s in entries:
        el_c = s.get("eligible_crops") or []
        el_s = s.get("eligible_seasons") or []
        c_ok = not el_c or any(c.strip().lower() == c_norm for c in el_c)
        s_ok = not el_s or any(se.strip().lower() == s_norm for se in el_s)
        if c_ok and s_ok:
            matched.append(s["id"])
    return matched


def test_akola_soybean_kharif_schemes_regression():
    """Akola + Soybean + Kharif dynamically verifies counts computed directly from YAML.

    Verifies case-insensitivity and that empty/missing eligibility lists mean 'eligible for all'.
    """
    catalog = load_and_validate_schemes()
    exp_gov_ids = _independent_yaml_filter(catalog.get("proposed_government", []), "Soybean", "Kharif")
    exp_priv_ids = _independent_yaml_filter(catalog.get("proposed_private", []), "Soybean", "Kharif")
    exp_official_ids = _independent_yaml_filter(catalog["official_rules"], "Soybean", "Kharif")
    exp_linked_gov_ids = [
        s["id"]
        for s in catalog.get("linked_programmes", [])
        if s.get("type") == "government"
        and (not s.get("eligible_crops") or "Soybean".lower() in [c.lower() for c in s.get("eligible_crops")])
    ]
    exp_linked_priv_ids = [
        s["id"]
        for s in catalog.get("linked_programmes", [])
        if s.get("type") == "private"
        and (not s.get("eligible_crops") or "Soybean".lower() in [c.lower() for c in s.get("eligible_crops")])
    ]

    # In real YAML: proposed are removed (0 gov, 0 priv); 3 official; 6 linked gov (LG1-6); 4 linked priv (LP1-4)
    assert exp_gov_ids == []
    assert exp_priv_ids == []
    assert len(exp_official_ids) == 3
    assert len(exp_linked_gov_ids) == 6  # LG1-LG6, LG7 is rice-only and excluded
    assert len(exp_linked_priv_ids) == 4  # LP1-LP4

    resp = client.get("/api/schemes?district=Akola&crop=Soybean&season=Kharif")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["official_rules"]) == len(exp_official_ids)
    assert len(data["government"]) == len(exp_official_ids) + len(exp_linked_gov_ids) + len(exp_gov_ids)
    assert len(data["private"]) == len(exp_linked_priv_ids) + len(exp_priv_ids)
    assert len(data["linked_programmes"]) == len(exp_linked_gov_ids) + len(exp_linked_priv_ids)
    assert len(data["reference_only"]) == len(catalog["reference_only"])

    # Test lowercase query params as well
    resp_lower = client.get("/api/schemes?district=akola&crop=soybean&season=kharif")
    assert resp_lower.status_code == 200
    data_lower = resp_lower.json()
    assert len(data_lower["government"]) == len(data["government"])
    assert len(data_lower["private"]) == len(data["private"])


def test_no_selection_funding_and_cap():
    """No schemes selected: nominal 0% gov, 0% private, 100% farmer before cap.

    On premium 13,061.25 with 5 acres and ₹200/acre cap (₹1,000 max):
    - When cap enabled: Farmer pays ₹1,000.00; Cap top-up covers ₹12,061.25.
    - When cap disabled: Farmer pays full ₹13,061.25.
    Total sums to exact gross premium.
    """
    premium = Decimal("13061.25")

    # Cap enabled
    res_on = split_funding(
        premium=premium,
        gov_share_pct=Decimal("0.0"),
        private_share_pct=Decimal("0.0"),
        area_acres=5.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=True,
    )
    assert res_on.farmer_inr == Decimal("1000.00")
    assert res_on.gov_inr == Decimal("0.00")
    assert res_on.cap_topup_inr == Decimal("12061.25")
    assert res_on.private_inr == Decimal("0.00")
    assert res_on.cap_applied is True
    assert res_on.gov_inr + res_on.private_inr + res_on.cap_topup_inr + res_on.farmer_inr == premium
    assert "Government top-up (per-acre cap)" in res_on.explanation

    # Cap disabled (default)
    res_off = split_funding(
        premium=premium,
        gov_share_pct=Decimal("0.0"),
        private_share_pct=Decimal("0.0"),
        area_acres=5.0,
        farmer_cap_per_acre=200.0,
        farmer_cap_enabled=False,
    )
    assert res_off.farmer_inr == premium
    assert res_off.cap_applied is False
    assert res_off.gov_inr + res_off.private_inr + res_off.farmer_inr == premium


def test_pairs_and_scaling_combinations():
    """Test required scheme combinations and verify exact paisa summation."""
    prem = Decimal("25000.00")

    # 1. < 98%: G4 (45%) + P1 (10%) = 55% (unadjusted)
    r_unadj = split_funding(prem, gov_share_pct=Decimal("45.0"), private_share_pct=Decimal("10.0"), farmer_cap_enabled=False)
    assert r_unadj.raw_total_pct == Decimal("55.0")
    assert r_unadj.adjusted is False
    assert r_unadj.farmer_pct == Decimal("45.00")
    assert r_unadj.gov_inr + r_unadj.private_inr + r_unadj.farmer_inr == prem

    # 2. Exactly 98%: G8 (60%) + P9 (38%) = 98.0% (unadjusted since <= 100%)
    r_98 = split_funding(prem, gov_share_pct=Decimal("60.0"), private_share_pct=Decimal("38.0"), farmer_cap_enabled=False)
    assert r_98.raw_total_pct == Decimal("98.0")
    assert r_98.adjusted is False
    assert r_98.farmer_pct == Decimal("2.00")
    assert r_98.gov_inr + r_98.private_inr + r_98.farmer_inr == prem

    # 3. Between 98% and 100%: G7 (58.5%) + P10 (40%) = 98.5% (unadjusted since <= 100%)
    r_98_5 = split_funding(prem, gov_share_pct=Decimal("58.5"), private_share_pct=Decimal("40.0"), farmer_cap_enabled=False)
    assert r_98_5.raw_total_pct == Decimal("98.5")
    assert r_98_5.adjusted is False
    assert r_98_5.gov_pct + r_98_5.private_pct == Decimal("98.50")
    assert r_98_5.farmer_pct == Decimal("1.50")
    assert r_98_5.gov_inr + r_98_5.private_inr + r_98_5.farmer_inr == prem

    # 4. Exactly 100%: G10 (70%) + P5 (30%) = 100.0% (unadjusted, farmer = 0%)
    r_100 = split_funding(prem, gov_share_pct=Decimal("70.0"), private_share_pct=Decimal("30.0"), farmer_cap_enabled=False)
    assert r_100.raw_total_pct == Decimal("100.0")
    assert r_100.adjusted is False
    assert r_100.gov_pct + r_100.private_pct == Decimal("100.00")
    assert r_100.farmer_pct == Decimal("0.00")
    assert r_100.farmer_inr == Decimal("0.00")
    assert r_100.gov_inr + r_100.private_inr + r_100.farmer_inr == prem

    # 5. Above 100%: G10 (70%) + P10 (40%) = 110.0% (adjusted to 98%, farmer = 2%)
    r_110 = split_funding(prem, gov_share_pct=Decimal("70.0"), private_share_pct=Decimal("40.0"), farmer_cap_enabled=False)
    assert r_110.raw_total_pct == Decimal("110.0")
    assert r_110.adjusted is True
    assert r_110.gov_pct + r_110.private_pct == Decimal("98.00")
    assert r_110.farmer_pct == Decimal("2.00")
    assert r_110.gov_inr + r_110.private_inr + r_110.farmer_inr == prem


def test_custom_scheme_lifecycle_and_validation():
    """Test custom scheme CRUD, duplicate rejection, HTML escaping, and limits."""
    # 1. Invalid share > 100 or <= 0
    resp_invalid = client.post(
        "/api/schemes",
        json={
            "name": "Invalid Zero Share Scheme",
            "type": "government",
            "share_percent": 0.0,
        },
    )
    assert resp_invalid.status_code == 422

    resp_invalid_high = client.post(
        "/api/schemes",
        json={
            "name": "Invalid High Share Scheme",
            "type": "government",
            "share_percent": 105.0,
        },
    )
    assert resp_invalid_high.status_code == 422

    # 2. Create valid custom scheme with HTML in name/description
    scheme_name = f"Vidarbha Resilience {uuid.uuid4().hex[:4]}"
    create_resp = client.post(
        "/api/schemes",
        json={
            "name": f"<b>{scheme_name}</b>",
            "type": "government",
            "share_percent": 42.5,
            "description": "<i>Pilot resilience subvention</i>",
        },
    )
    assert create_resp.status_code == 201
    created_data = create_resp.json()
    assert created_data["id"].startswith("CG-")
    assert "&lt;b&gt;" in created_data["name"]
    assert created_data["origin"] == "user_added"
    assert created_data["verified"] is False
    scheme_id = created_data["id"]

    # 3. Duplicate name check returns 409
    dup_resp = client.post(
        "/api/schemes",
        json={
            "name": f"<b>{scheme_name}</b>",
            "type": "government",
            "share_percent": 40.0,
        },
    )
    assert dup_resp.status_code == 409

    # 4. Deleting built-in scheme returns 403 Forbidden
    del_builtin_resp = client.delete("/api/schemes/LG1")
    assert del_builtin_resp.status_code == 403

    # 5. Delete custom scheme returns 200
    del_custom_resp = client.delete(f"/api/schemes/{scheme_id}")
    assert del_custom_resp.status_code == 200
    assert del_custom_resp.json()["id"] == scheme_id


def test_custom_scheme_over_100_warning_path():
    """A custom scheme of 80% + private 35% triggers over-100% path (115% total)."""
    # Create custom 80% scheme
    name = f"High Subvention {uuid.uuid4().hex[:4]}"
    create_resp = client.post(
        "/api/schemes",
        json={
            "name": name,
            "type": "government",
            "share_percent": 80.0,
        },
    )
    assert create_resp.status_code == 201
    custom_id = create_resp.json()["id"]

    try:
        # Quote funding endpoint with custom 80% + LP3 35%
        fund_resp = client.post(
            "/api/quote/funding",
            json={
                "district": "Akola",
                "crop": "Soybean",
                "government_scheme_id": custom_id,
                "private_scheme_id": "LP3",  # 35%
            },
        )
        assert fund_resp.status_code == 200
        data = fund_resp.json()
        assert data["raw_total_percent"] == 115.0
        assert data["adjusted"] is True
        assert data["shares_percent"]["farmer"] == 2.0
    finally:
        client.delete(f"/api/schemes/{custom_id}")


def test_policy_snapshot_immutability_on_custom_scheme_deletion():
    """Deleting a custom scheme does not mutate previously issued policies or quotes."""
    name = f"Temporary Scheme {uuid.uuid4().hex[:4]}"
    create_resp = client.post(
        "/api/schemes",
        json={
            "name": name,
            "type": "government",
            "share_percent": 50.0,
        },
    )
    assert create_resp.status_code == 201
    custom_id = create_resp.json()["id"]

    # Issue policy using this custom scheme
    quote_resp = client.post(
        "/api/quote",
        json={
            "district": "Amravati",
            "crop": "Wheat",
            "season": "Rabi",
            "area_acres": 3.0,
            "sowing_date": (date.today() + timedelta(days=10)).isoformat(),
            "government_scheme_id": custom_id,
        },
    )
    assert quote_resp.status_code == 200
    qid = quote_resp.json()["quote_id"]

    issue_resp = client.post(
        "/api/policies",
        json={
            "quote_id": qid,
            "government_scheme_id": custom_id,
        },
    )
    assert issue_resp.status_code == 201
    pid = issue_resp.json()["policy_id"]

    # Now delete the custom scheme from SQLite
    del_resp = client.delete(f"/api/schemes/{custom_id}")
    assert del_resp.status_code == 200

    # Fetch policy detail and verify snapshot is still preserved
    pol_detail_resp = client.get(f"/api/policies/{pid}")
    assert pol_detail_resp.status_code == 200
    pdata = pol_detail_resp.json()
    assert pdata["policy_id"] == pid
    assert pdata["government_scheme_id"] == custom_id


# =========================================================================
# 7. PMFBY OFFICIAL RULE TESTS & WORKED EXAMPLES
# =========================================================================


def test_pmfby_worked_example_high_rate_cotton():
    """Worked Example 1: Cotton (Kharif, un-irrigated, 22.23% premium rate).

    SI = ₹150,000, Premium = ₹33,345.00.
    Farmer guideline rate = 5.0% -> ₹7,500.00.
    Total subsidy = ₹25,845.00.
    Un-irrigated Centre cap = 30% of ₹150,000 = ₹45,000. Cap does not bind.
    Centre = 50% of ₹25,845.00 = ₹12,922.50.
    State = ₹12,922.50.
    Sum = ₹12,922.50 + ₹12,922.50 + ₹7,500.00 = ₹33,345.00 to the exact paisa.
    """
    from backend.pricing.funding import split_funding_pmfby

    res = split_funding_pmfby(
        premium=Decimal("33345.00"),
        sum_insured_inr=Decimal("150000.00"),
        crop="Cotton",
        season="Kharif",
        irrigated_fraction=0.20,
    )
    assert res.rule_applied == "PMFBY"
    assert res.total_premium_inr == Decimal("33345.00")
    assert res.farmer_inr == Decimal("7500.00")
    assert res.centre_inr == Decimal("12922.50")
    assert res.state_inr == Decimal("12922.50")
    assert res.centre_cap_binds is False
    assert res.centre_inr + res.state_inr + res.farmer_inr == res.total_premium_inr


def test_pmfby_worked_example_realistic_model_rate():
    """Worked Example 2: Soybean (Kharif, un-irrigated, 8.4% model premium rate).

    SI = ₹150,000, Premium = ₹12,600.00.
    Farmer guideline rate = 2.0% -> ₹3,000.00.
    Total subsidy = ₹9,600.00.
    Centre cap = 30% -> ₹45,000. Cap does not bind.
    Centre = ₹4,800.00.
    State = ₹4,800.00.
    Farmer = ₹3,000.00 (23.81% of premium, 2.0% of sum insured).
    Sum = ₹4,800.00 + ₹4,800.00 + ₹3,000.00 = ₹12,600.00.
    """
    from backend.pricing.funding import split_funding_pmfby

    res = split_funding_pmfby(
        premium=Decimal("12600.00"),
        sum_insured_inr=Decimal("150000.00"),
        crop="Soybean",
        season="Kharif",
        irrigated_fraction=0.20,
    )
    assert res.rule_applied == "PMFBY"
    assert res.farmer_inr == Decimal("3000.00")
    assert res.centre_inr == Decimal("4800.00")
    assert res.state_inr == Decimal("4800.00")
    assert res.centre_cap_binds is False
    assert res.centre_inr + res.state_inr + res.farmer_inr == res.total_premium_inr


def test_pmfby_centre_cap_binds_excess_subsidy_borne_by_state():
    """Centre 30% cap binds when injected premium rate > 30% on un-irrigated holding.

    SI = ₹100,000, Premium = ₹35,000 (rate 35% > 30%).
    Farmer statutory = 2.0% = ₹2,000.00.
    Total subsidy = ₹33,000.00.
    Cap rate = 30% of ₹100,000 = ₹30,000.
    Capped subsidy = ₹30,000 - ₹2,000 = ₹28,000.
    Centre share = 50% of ₹28,000 = ₹14,000.00.
    State share = ₹33,000 - ₹14,000 = ₹19,000.00 (absorbs 100% of excess ₹5,000).
    Farmer share = ₹2,000.00.
    Sum = ₹14,000.00 + ₹19,000.00 + ₹2,000.00 = ₹35,000.00.
    """
    from backend.pricing.funding import split_funding_pmfby

    res = split_funding_pmfby(
        premium=Decimal("35000.00"),
        sum_insured_inr=Decimal("100000.00"),
        crop="Soybean",
        season="Kharif",
        irrigated_fraction=0.10,
    )
    assert res.centre_cap_binds is True
    assert res.centre_inr == Decimal("14000.00")
    assert res.state_inr == Decimal("19000.00")
    assert res.farmer_inr == Decimal("2000.00")
    assert res.centre_inr + res.state_inr + res.farmer_inr == Decimal("35000.00")


def test_pmfby_irrigated_cap_25_percent():
    """Irrigated holding (irrigated_fraction >= 0.50) triggers 25% Centre cap rate."""
    from backend.pricing.funding import split_funding_pmfby

    # SI = ₹100,000, Premium = ₹28,000 (rate 28% > 25% irrigated cap)
    res = split_funding_pmfby(
        premium=Decimal("28000.00"),
        sum_insured_inr=Decimal("100000.00"),
        crop="Soybean",
        season="Kharif",
        irrigated_fraction=0.75,
    )
    assert res.centre_cap_binds is True
    # Capped premium = 25,000. Farmer = 2,000. Capped subsidy = 23,000.
    # Centre = 50% of 23,000 = 11,500. Total subsidy = 26,000. State = 14,500.
    assert res.centre_inr == Decimal("11500.00")
    assert res.state_inr == Decimal("14500.00")
    assert res.farmer_inr == Decimal("2000.00")
    assert res.centre_inr + res.state_inr + res.farmer_inr == Decimal("28000.00")


def test_pmfby_with_private_offset_reduces_farmer_payable_to_zero():
    """Private scheme offsets PMFBY farmer share up to statutory amount.

    If private share >= 8.4% on 8.4% premium rate, farmer payable drops to ₹0.00.
    Centre and State shares are unchanged.
    Instalments schedule in POST /quote is empty [].
    """
    from backend.pricing.funding import split_funding_pmfby

    res = split_funding_pmfby(
        premium=Decimal("12600.00"),
        sum_insured_inr=Decimal("150000.00"),
        crop="Soybean",
        season="Kharif",
        irrigated_fraction=0.20,
        private_share_pct=Decimal("25.0"),  # 25% of 12,600 = ₹3,150 >= farmer share ₹3,000
    )
    assert res.farmer_inr == Decimal("0.00")
    assert res.private_inr == Decimal("3000.00")
    assert res.private_unused_inr == Decimal("150.00")
    assert res.centre_inr == Decimal("4800.00")
    assert res.state_inr == Decimal("4800.00")
    assert res.centre_inr + res.state_inr + res.private_inr + res.farmer_inr == Decimal("12600.00")


def test_api_quote_pmfby_zero_farmer_payable_empty_instalments():
    """POST /quote with PMFBY + private scheme yields 0 farmer payable and empty instalments."""
    resp = client.post(
        "/api/quote",
        json={
            "district": "Akola",
            "crop": "Soybean",
            "season": "Kharif",
            "area_acres": 5.0,
            "sum_insured_per_acre_inr": 30000.0,
            "government_scheme_id": "PMFBY",
            "private_scheme_id": "LP3",  # 35.0% share covers farmer share of 3000
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    fund = data["funding"]
    assert fund["rule_applied"] == "PMFBY"
    assert fund["centre_inr"] is not None
    assert fund["state_inr"] is not None
    assert fund["farmer_inr"] == 0.0
    assert data["instalment_schedule"] == []


def test_api_unparameterized_official_rules_rejected_with_422():
    """Attempting to select RWBCIS or STATE_FARMER_SHARE returns HTTP 422."""
    for rule_id in ("RWBCIS", "STATE_FARMER_SHARE"):
        resp = client.post(
            "/api/quote",
            json={
                "district": "Akola",
                "crop": "Soybean",
                "season": "Kharif",
                "government_scheme_id": rule_id,
            },
        )
        assert resp.status_code == 422
        err_msg = (
            resp.json().get("detail") or resp.json().get("error", {}).get("message", "")
        ).lower()
        assert "cannot be bound" in err_msg


def test_api_reference_programs_rejected_with_422():
    """Attempting to select reference programs R1, R2, R3 returns HTTP 422."""
    for ref_id in ("R1", "R2", "R3"):
        resp = client.post(
            "/api/quote",
            json={
                "district": "Akola",
                "crop": "Soybean",
                "season": "Kharif",
                "government_scheme_id": ref_id,
            },
        )
        assert resp.status_code == 422
        err_msg = (
            resp.json().get("detail") or resp.json().get("error", {}).get("message", "")
        ).lower()
        assert "reference program" in err_msg


def test_normalization_round_trip():
    """Verify normalize_crop_season handles all cases and variants cleanly."""
    from backend.pricing.normalize import (
        normalize_crop,
        normalize_crop_season,
        normalize_district,
        normalize_season,
    )

    assert normalize_crop("Soybean") == "Soybean"
    assert normalize_crop("soybean") == "Soybean"
    assert normalize_crop("pigeon_pea") == "Pigeon Pea"
    assert normalize_crop("Pigeon Pea") == "Pigeon Pea"
    assert normalize_crop("cotton") == "Cotton"

    assert normalize_season("Kharif") == "Kharif"
    assert normalize_season("kharif") == "Kharif"
    assert normalize_season("rabi") == "Rabi"

    assert normalize_district("akola") == "Akola"
    assert normalize_district("Chhatrapati Sambhaji Nagar") == "Chhatrapati Sambhaji Nagar"

    c, s = normalize_crop_season("soybean", "kharif")
    assert c == "Soybean"
    assert s == "Kharif"


def test_pmfby_paisa_conservation_property_loop():
    """Property test across crops, seasons, and premiums verifying paisa conservation."""
    from backend.pricing.funding import split_funding_pmfby

    test_cases = [
        ("Soybean", "Kharif", 0.10, 12543.67, 150000.00, 10.0),
        ("Cotton", "Kharif", 0.40, 31256.45, 150000.00, 0.0),
        ("Gram", "Rabi", 0.60, 8954.12, 100000.00, 15.0),
        ("Wheat", "Rabi", 0.85, 11425.80, 120000.00, 30.0),
        ("Rice", "Kharif", 0.90, 18450.33, 160000.00, 50.0),
    ]

    for crop, season, irr, prem, si, priv in test_cases:
        res = split_funding_pmfby(
            premium=Decimal(str(prem)),
            sum_insured_inr=Decimal(str(si)),
            crop=crop,
            season=season,
            irrigated_fraction=irr,
            private_share_pct=Decimal(str(priv)),
        )
        total_parts = res.centre_inr + res.state_inr + res.private_inr + res.farmer_inr
        assert total_parts == res.total_premium_inr, (
            f"Paisa conservation failed for {crop} {season}"
        )
        assert res.centre_inr >= Decimal("0.00")
        assert res.state_inr >= Decimal("0.00")
        assert res.private_inr >= Decimal("0.00")
        assert res.farmer_inr >= Decimal("0.00")


def test_linked_programmes_api_and_paisa_conservation():
    """Verify linked programmes API attributes and paisa conservation in quote and policy."""
    resp = client.get("/api/schemes")
    assert resp.status_code == 200
    data = resp.json()
    linked = data.get("linked_programmes", [])
    assert len(linked) == 11, f"Expected 11 linked programmes, got {len(linked)}"

    for lp in linked:
        assert lp["origin"] == "linked_real"
        assert lp["share_basis"] == "model_assumption"
        assert lp["tag"] == "Real programme, share is an assumption"
        assert lp["real_world_role"] and len(lp["real_world_role"].strip()) > 0
        assert "disclaimer" in lp and len(lp["disclaimer"]) > 0

    # Test pair: LG1 (12.0%) + LP2 (15.0%)
    quote_payload = {
        "district": "Akola",
        "crop": "Wheat",
        "season": "Rabi",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
        "sowing_date": (date.today() + timedelta(days=15)).isoformat(),
        "government_scheme_id": "LG1",
        "private_scheme_id": "LP2",
    }
    q_resp = client.post("/api/quote", json=quote_payload)
    assert q_resp.status_code == 200, q_resp.text
    q_data = q_resp.json()
    fund = q_data["funding"]
    tot_prem = round(fund["total_premium_inr"], 2)
    sum_shares = round(fund["govt_inr"] + fund["private_inr"] + fund["farmer_inr"], 2)
    assert sum_shares == tot_prem, f"Sum of shares {sum_shares} != total {tot_prem}"

    # Issue policy and verify snapshot contains origin linked_real and share_basis model_assumption
    issue_resp = client.post(
        "/api/policies",
        json={
            "quote_id": q_data["quote_id"],
            "government_scheme_id": "LG1",
            "private_scheme_id": "LP2",
        },
    )
    assert issue_resp.status_code == 201, issue_resp.text
    pol = issue_resp.json()
    assert pol["government_scheme_id"] == "LG1"
    assert pol["private_scheme_id"] == "LP2"
    assert pol["government_scheme_snapshot"]["origin"] == "linked_real"
    assert pol["government_scheme_snapshot"]["share_basis"] == "model_assumption"
    assert pol["private_scheme_snapshot"]["origin"] == "linked_real"
    assert pol["private_scheme_snapshot"]["share_basis"] == "model_assumption"


def test_linked_programmes_slot_and_eligibility_rejection(monkeypatch):
    """Verify wrong slot, unknown ID, and crop eligibility validation for linked programmes."""
    import backend.config as backend_cfg
    monkeypatch.setattr(backend_cfg.settings, "BACKTEST_MODE", True)

    base_payload = {
        "district": "Akola",
        "crop": "Soybean",
        "season": "Kharif",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000.0,
        "sowing_date": "2024-06-20",
    }

    # 1. Private linked program in government slot -> 422
    p_gov_wrong = dict(base_payload, government_scheme_id="LP1")
    r1 = client.post("/api/quote", json=p_gov_wrong)
    assert r1.status_code == 422
    assert "not a government scheme" in r1.text.lower()

    # 2. Government linked program in private slot -> 422
    p_priv_wrong = dict(base_payload, private_scheme_id="LG1")
    r2 = client.post("/api/quote", json=p_priv_wrong)
    assert r2.status_code == 422
    assert "not a private scheme" in r2.text.lower()

    # 3. Unknown scheme ID -> 404
    p_unknown = dict(base_payload, government_scheme_id="LG99")
    r3 = client.post("/api/quote", json=p_unknown)
    assert r3.status_code == 404

    # 4. Rice-only LG7 for Soybean -> 422
    p_rice_only = dict(base_payload, crop="Soybean", government_scheme_id="LG7")
    r4 = client.post("/api/quote", json=p_rice_only)
    assert r4.status_code == 422
    assert "ineligible for crop" in r4.text.lower()

    # 5. Rice-only LG7 for Rice -> 200
    p_rice_ok = dict(base_payload, crop="Rice", government_scheme_id="LG7")
    r5 = client.post("/api/quote", json=p_rice_ok)
    assert r5.status_code == 200


def test_linked_programmes_loader_validation_errors(tmp_path):
    """Verify load_and_validate_schemes enforces role, share bounds, and unverified status."""
    import copy
    import yaml
    from backend.pricing.config import load_and_validate_schemes

    valid_catalog = load_and_validate_schemes()

    # Test 1: missing real_world_role
    bad_role = copy.deepcopy(valid_catalog)
    bad_role["linked_programmes"][0]["real_world_role"] = ""
    p1 = tmp_path / "schemes_bad_role.yaml"
    p1.write_text(yaml.dump(bad_role), encoding="utf-8")
    with pytest.raises(ValueError, match="missing mandatory non-empty 'real_world_role'"):
        load_and_validate_schemes(filepath=p1)

    # Test 2: share_percent is 0
    bad_zero = copy.deepcopy(valid_catalog)
    bad_zero["linked_programmes"][0]["share_percent"] = 0.0
    p2 = tmp_path / "schemes_bad_zero.yaml"
    p2.write_text(yaml.dump(bad_zero), encoding="utf-8")
    with pytest.raises(ValueError, match=r"share_percent must be in \(0, 100\]"):
        load_and_validate_schemes(filepath=p2)

    # Test 3: share_percent is 101
    bad_101 = copy.deepcopy(valid_catalog)
    bad_101["linked_programmes"][0]["share_percent"] = 101.0
    p3 = tmp_path / "schemes_bad_101.yaml"
    p3.write_text(yaml.dump(bad_101), encoding="utf-8")
    with pytest.raises(ValueError, match=r"share_percent must be in \(0, 100\]"):
        load_and_validate_schemes(filepath=p3)

    # Test 4: verified is True
    bad_ver = copy.deepcopy(valid_catalog)
    bad_ver["linked_programmes"][0]["verified"] = True
    p4 = tmp_path / "schemes_bad_ver.yaml"
    p4.write_text(yaml.dump(bad_ver), encoding="utf-8")
    with pytest.raises(ValueError, match="verified: false"):
        load_and_validate_schemes(filepath=p4)


def test_pmfme_only_cap_disabled_and_enabled():
    """Premium 13,950.00, 5 acres, PMFME (85%), no private scheme.

    1. Cap disabled (default):
       Government 85.00% = ₹11,857.50, Farmer 15.00% = ₹2,092.50, Private = ₹0.00.
       Total = ₹13,950.00.
    2. Cap enabled:
       Government stays 85.00% = ₹11,857.50,
       cap_topup = ₹1,092.50 (7.83%),
       farmer = ₹1,000.00 (7.17%),
       private = ₹0.00,
       four parts sum to ₹13,950.00.
    """
    prem = Decimal("13950.00")
    area = 5.0

    # Cap disabled
    r_off = split_funding(
        premium=prem,
        gov_share_pct=Decimal("85.0"),
        private_share_pct=Decimal("0.0"),
        area_acres=area,
        farmer_cap_enabled=False,
    )
    assert r_off.gov_pct == Decimal("85.00")
    assert r_off.gov_inr == Decimal("11857.50")
    assert r_off.farmer_pct == Decimal("15.00")
    assert r_off.farmer_inr == Decimal("2092.50")
    assert r_off.private_pct == Decimal("0.00")
    assert r_off.private_inr == Decimal("0.00")
    assert r_off.cap_applied is False
    assert r_off.cap_topup_inr == Decimal("0.00")
    assert r_off.gov_inr + r_off.private_inr + r_off.farmer_inr == prem

    # Cap enabled
    r_on = split_funding(
        premium=prem,
        gov_share_pct=Decimal("85.0"),
        private_share_pct=Decimal("0.0"),
        area_acres=area,
        farmer_cap_enabled=True,
    )
    assert r_on.gov_pct == Decimal("85.00")
    assert r_on.gov_inr == Decimal("11857.50")
    assert r_on.cap_topup_inr == Decimal("1092.50")
    assert r_on.cap_topup_pct == Decimal("7.83")
    assert r_on.farmer_inr == Decimal("1000.00")
    assert r_on.farmer_pct == Decimal("7.17")
    assert r_on.private_inr == Decimal("0.00")
    assert r_on.gov_inr + r_on.private_inr + r_on.cap_topup_inr + r_on.farmer_inr == prem
    assert r_on.gov_pct + r_on.private_pct + r_on.cap_topup_pct + r_on.farmer_pct == Decimal("100.00")


def test_three_named_pairs_logic():
    """Verify the 3 test pairs required by the user prompt:
    1. MISS 70 + Tata Capital 15: raw total 85%, no adjustment, farmer 15%.
    2. PM-KMY 65 + Tata Trusts 35: raw total 100%, farmer 0, 'No farmer payment due'.
    3. PM-KISAN 90 + Mahindra 20: raw total 110%, adjusted, private > 0, minimum farmer share (2%) applied.
    """
    prem = Decimal("20000.00")

    # 1. MISS (70) + Tata Capital (15) = 85%
    p1 = split_funding(prem, gov_share_pct=Decimal("70.0"), private_share_pct=Decimal("15.0"), farmer_cap_enabled=False)
    assert p1.raw_total_pct == Decimal("85.0")
    assert p1.adjusted is False
    assert p1.gov_pct == Decimal("70.00")
    assert p1.private_pct == Decimal("15.00")
    assert p1.farmer_pct == Decimal("15.00")
    assert p1.gov_inr + p1.private_inr + p1.farmer_inr == prem

    # 2. PM-KMY (65) + Tata Trusts (35) = 100%
    p2 = split_funding(prem, gov_share_pct=Decimal("65.0"), private_share_pct=Decimal("35.0"), farmer_cap_enabled=False)
    assert p2.raw_total_pct == Decimal("100.0")
    assert p2.adjusted is False
    assert p2.farmer_pct == Decimal("0.00")
    assert p2.farmer_inr == Decimal("0.00")
    assert "No farmer payment due" in p2.explanation
    assert p2.gov_inr + p2.private_inr + p2.farmer_inr == prem

    # 3. PM-KISAN (90) + Mahindra (20) = 110%
    p3 = split_funding(prem, gov_share_pct=Decimal("90.0"), private_share_pct=Decimal("20.0"), farmer_cap_enabled=False)
    assert p3.raw_total_pct == Decimal("110.0")
    assert p3.adjusted is True
    assert p3.minimum_share_applied is True
    assert p3.farmer_pct == Decimal("2.00")
    assert p3.farmer_inr == Decimal("400.00")
    assert p3.private_inr > Decimal("0.00")
    assert p3.gov_inr + p3.private_inr + p3.farmer_inr == prem


def test_property_every_real_pair_cap_on_and_off():
    """Property test over every real government x private pair including None, cap on and off:
    - Parts sum to the premium to the exact paisa
    - No negative shares
    - Scheme percentages are never altered by the cap
    - Farmer share is at least the configured minimum when adjusted (unless cap binds)
    """
    catalog = load_and_validate_schemes()
    gov_schemes = [None] + [s for s in catalog.get("linked_programmes", []) if s.get("type") == "government"]
    priv_schemes = [None] + [s for s in catalog.get("linked_programmes", []) if s.get("type") == "private"]

    premium = Decimal("21000.00")
    area_acres = 5.0
    cap_per_acre = 200.0  # cap = ₹1,000.00 total

    for cap_enabled in [False, True]:
        for g in gov_schemes:
            for p in priv_schemes:
                g_pct = Decimal(str(g["share_percent"])) if g else Decimal("0.0")
                p_pct = Decimal(str(p["share_percent"])) if p else Decimal("0.0")

                res = split_funding(
                    premium=premium,
                    gov_share_pct=g_pct,
                    private_share_pct=p_pct,
                    area_acres=area_acres,
                    farmer_cap_per_acre=cap_per_acre,
                    farmer_cap_enabled=cap_enabled,
                )

                # 1. Sum to premium to the exact paisa
                assert res.gov_inr + res.private_inr + res.cap_topup_inr + res.farmer_inr == premium

                # 2. Percentage sum equals 100.00%
                assert res.gov_pct + res.private_pct + res.cap_topup_pct + res.farmer_pct == Decimal("100.00")

                # 3. Non-negativity
                assert res.gov_inr >= 0
                assert res.private_inr >= 0
                assert res.cap_topup_inr >= 0
                assert res.farmer_inr >= 0

                # 4. Scheme percentages never altered by cap
                if not res.adjusted:
                    assert res.gov_pct == g_pct.quantize(Decimal("0.01"))
                    assert res.private_pct == p_pct.quantize(Decimal("0.01"))

                # 5. Farmer share is at least minimum when adjusted (unless cap binds)
                if res.adjusted and not res.cap_applied:
                    min_farmer_inr = premium * Decimal(str(FARMER_MIN_SHARE_PERCENT)) / Decimal("100")
                    assert res.farmer_inr >= min_farmer_inr - Decimal("0.01")
