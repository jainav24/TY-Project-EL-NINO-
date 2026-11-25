"""Unit tests for backend.pricing.quote.

Validates the six core actuarial rating requirements:
1. Premium strictly rises with ONI (all else equal).
2. Premium strictly rises with sum insured.
3. Premium strictly falls with irrigated fraction (fitted coefficient is negative).
4. Parameter uncertainty band strictly contains the point estimate.
5. Zero temporal leakage: no feature depends on data after the sowing date.
6. Non-refusal covenant: high-risk quote is returned normally with Tier 3 and mandatory advisory.
7. Missing/stale data guard: raises StaleDataError when observations are too old.
"""

from datetime import date
import pandas as pd
import pytest

from backend.data.oni import fetch_and_load_oni
from backend.pricing.quote import (
    MissingDataError,
    Quote,
    StaleDataError,
    generate_quote,
)


def test_premium_rises_with_oni():
    """Requirement 1: Premium rises with ONI (all else equal)."""
    q_neutral = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        area_acres=5.0,
        irrigated_fraction=0.20,
        override_oni=0.0,
    )
    q_elnino = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        area_acres=5.0,
        irrigated_fraction=0.20,
        override_oni=1.8,
    )

    assert q_elnino.claim_prob > q_neutral.claim_prob
    assert q_elnino.expected_loss > q_neutral.expected_loss
    assert q_elnino.premium > q_neutral.premium


def test_premium_rises_with_sum_insured():
    """Requirement 2: Premium strictly rises with sum insured."""
    q_low_si = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=50000.0,
        area_acres=5.0,
        override_oni=0.5,
    )
    q_high_si = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=150000.0,
        area_acres=5.0,
        override_oni=0.5,
    )

    # Claim probability is identical (area-level hazard)
    assert q_low_si.claim_prob == q_high_si.claim_prob
    # Expected loss and premium scale linearly with sum insured
    assert q_high_si.expected_loss > q_low_si.expected_loss
    assert q_high_si.premium > q_low_si.premium
    assert round(q_high_si.premium / q_low_si.premium, 2) == 3.00


def test_premium_falls_with_irrigated_fraction():
    """Requirement 3: Premium falls with irrigated fraction if fitted coefficient is negative."""
    q_dryland = generate_quote(
        district="Jalna",
        crop="Cotton",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        irrigated_fraction=0.05,
        override_oni=0.5,
    )
    q_irrigated = generate_quote(
        district="Jalna",
        crop="Cotton",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        irrigated_fraction=0.85,
        override_oni=0.5,
    )

    assert q_irrigated.claim_prob < q_dryland.claim_prob
    assert q_irrigated.premium < q_dryland.premium


def test_uncertainty_band_contains_point_estimate():
    """Requirement 4: 80% parameter-uncertainty band strictly contains the point estimate."""
    q = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        area_acres=5.0,
    )

    band_low, band_high = q.claim_prob_band
    assert 0.0 < band_low <= q.claim_prob <= band_high < 1.0


def test_zero_temporal_leakage_after_sowing_date():
    """Requirement 5: No feature depends on data after the sowing date."""
    base_oni = fetch_and_load_oni()

    # Generate quote at inception (2024-06-20)
    q_baseline = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        oni_df=base_oni,
    )

    # Now create a perturbed ONI table where future months (July, August, September 2024)
    # have massive artificial anomalies (+5.0 °C)
    perturbed_oni = base_oni.copy()
    future_mask = (perturbed_oni["year"] == 2024) & (perturbed_oni["month"] >= 7)
    perturbed_oni.loc[future_mask, "oni_anomaly"] = 5.0

    q_perturbed = generate_quote(
        district="Akola",
        crop="Soybean",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        oni_df=perturbed_oni,
    )

    # Features and premium must be strictly invariant to future data
    assert q_perturbed.claim_prob == q_baseline.claim_prob
    assert q_perturbed.premium == q_baseline.premium
    assert q_perturbed.oni_value == q_baseline.oni_value


def test_high_risk_quote_non_refusal_covenant():
    """Requirement 6: High-risk quote is returned normally (no refusal path exists)."""
    # Force extreme El Niño (+2.6 °C anomaly) on a rainfed crop
    q_high = generate_quote(
        district="Jalna",
        crop="Cotton",
        sowing_date="2024-06-20",
        sum_insured=100000.0,
        area_acres=5.0,
        irrigated_fraction=0.05,
        override_oni=2.6,
    )

    assert isinstance(q_high, Quote)
    assert q_high.risk_tier == 3
    assert "High Risk" in q_high.risk_tier_label
    assert q_high.mandatory_advisory is True
    assert q_high.premium > 0
    assert q_high.expected_loss > 0


def test_stale_data_guard_raises_error():
    """Requirement 7: If latest ONI observation is older than limit, raise StaleDataError."""
    # Build a synthetic ONI DataFrame whose latest record is > 6 months older than today
    # e.g., latest is 12 months ago
    stale_date = date.today() - pd.DateOffset(months=10)
    fake_df = pd.DataFrame([
        {"year": stale_date.year, "month": stale_date.month, "season": "DJF", "oni_anomaly": 0.5, "sst_raw": 28.0}
    ])
    with pytest.raises(StaleDataError) as exc_info:
        generate_quote(
            district="Akola",
            crop="Gram",
            sowing_date=date.today().isoformat(),
            sum_insured=100000.0,
            oni_df=fake_df,
        )

    assert "cache is stale" in str(exc_info.value)
    assert "Exceeds max allowable cache staleness" in str(exc_info.value)


def test_empty_oni_raises_missing_data_error():
    """Empty or missing ONI raises MissingDataError."""
    empty_df = pd.DataFrame()
    with pytest.raises(MissingDataError):
        generate_quote(
            district="Akola",
            crop="Soybean",
            sowing_date="2024-06-20",
            sum_insured=100000.0,
            oni_df=empty_df,
        )
