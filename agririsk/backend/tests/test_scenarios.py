"""Tests for climate stress-testing, reserve estimation, and monotonicity guarantees."""

import numpy as np
import pytest

from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.scenarios import (
    SCENARIOS_CONFIG,
    aggregate_portfolio_reserves,
    load_trained_cox_model,
    predict_survival_curves,
)


@pytest.fixture(scope="module")
def sample_portfolio():
    """Load a representative sample portfolio of insured crop units (e.g. 2022-2023 season)."""
    df = load_policies_dataset()
    # Filter to the recent 2 years (152 units)
    recent = df[df["year"] >= 2022].copy().reset_index(drop=True)
    return recent


def test_monotonicity_guarantee(sample_portfolio):
    """Holding all else constant, stronger El Niño must never lower cumulative claim probability."""
    cph, metadata = load_trained_cox_model()
    oni_coef = float(cph.params_["lagged_oni"])

    # First assert that the fitted model exhibits positive ONI hazard shift
    assert oni_coef > 0, f"Expected positive ONI coefficient in fitted model, got {oni_coef}"

    scen_neutral = SCENARIOS_CONFIG["Neutral"]
    scen_mod = SCENARIOS_CONFIG["Moderate_El_Nino"]
    scen_strong = SCENARIOS_CONFIG["Strong_El_Nino"]

    res_neutral = aggregate_portfolio_reserves(sample_portfolio, scen_neutral)
    res_mod = aggregate_portfolio_reserves(sample_portfolio, scen_mod)
    res_strong = aggregate_portfolio_reserves(sample_portfolio, scen_strong)

    claims_neutral = res_neutral["expected_claims"]["point_estimate"]
    claims_mod = res_mod["expected_claims"]["point_estimate"]
    claims_strong = res_strong["expected_claims"]["point_estimate"]

    # Monotonicity check
    assert claims_strong >= claims_mod, (
        f"Monotonicity violation: Strong ({claims_strong}) < Moderate ({claims_mod})"
    )
    assert claims_mod >= claims_neutral, (
        f"Monotonicity violation: Moderate ({claims_mod}) < Neutral ({claims_neutral})"
    )


def test_survival_curves_validity(sample_portfolio):
    """Survival curves must be bounded in [0, 1] and strictly non-increasing over time."""
    for scen_name, scen in SCENARIOS_CONFIG.items():
        surv_df = predict_survival_curves(sample_portfolio, scen)

        # 1. Bounds check
        assert (surv_df.values >= 0.0).all(), f"Negative survival probability in {scen_name}"
        assert (surv_df.values <= 1.0001).all(), f"Survival probability > 1 in {scen_name}"

        # 2. Non-increasing check
        diffs = np.diff(surv_df.values, axis=0)
        # diffs should be <= 1e-7 (non-increasing)
        assert (diffs <= 1e-7).all(), f"Survival function is increasing in {scen_name}"


def test_window_counts_sum_to_cumulative_total(sample_portfolio):
    """30-day window expected claims must sum to the cumulative total by season end."""
    for scen_name, scen in SCENARIOS_CONFIG.items():
        res = aggregate_portfolio_reserves(sample_portfolio, scen)

        cumulative_claims = res["expected_claims"]["point_estimate"]
        window_sum = sum(w["expected_claims"] for w in res["temporal_windows"])

        # Allow slight rounding difference from summing rounded window strings
        msg = f"Window sum ({window_sum:.2f}) does not match cumulative ({cumulative_claims:.2f})"
        assert abs(cumulative_claims - window_sum) <= 0.25, msg


def test_uncertainty_bands_contain_point_estimate(sample_portfolio):
    """80% bootstrap uncertainty band must contain the point estimate for claims and reserves."""
    for scen_name, scen in SCENARIOS_CONFIG.items():
        res = aggregate_portfolio_reserves(sample_portfolio, scen, n_bootstrap=100)

        # Claims
        claims_pt = res["expected_claims"]["point_estimate"]
        c_low = res["expected_claims"]["ci_80_lower"]
        c_high = res["expected_claims"]["ci_80_upper"]
        assert c_low <= claims_pt <= c_high, (
            f"Claims point estimate {claims_pt} outside band [{c_low}, {c_high}] in {scen_name}"
        )

        # Reserves
        res_pt = res["reserve_requirement"]["point_estimate_lakh"]
        r_low = res["reserve_requirement"]["ci_80_lower_lakh"]
        r_high = res["reserve_requirement"]["ci_80_upper_lakh"]
        assert r_low <= res_pt <= r_high, (
            f"Reserve point estimate {res_pt} outside band [{r_low}, {r_high}] in {scen_name}"
        )
