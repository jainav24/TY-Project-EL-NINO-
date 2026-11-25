"""Tests for data generation, DGP calibration, and censoring rates."""

import pandas as pd

from backend.data.synthetic_claims import generate_synthetic_claims_dataset


def test_generator_reproducibility():
    """Assert generator is deterministic with fixed seed."""
    df1 = generate_synthetic_claims_dataset(seed=42)
    df2 = generate_synthetic_claims_dataset(seed=42)

    assert len(df1) == 2584
    assert len(df2) == 2584
    pd.testing.assert_frame_equal(df1, df2)


def test_event_times_positive_and_no_nans():
    """Assert all event times are strictly positive and no NaNs exist in covariates."""
    df = generate_synthetic_claims_dataset(seed=42)

    assert (df["duration_days"] > 0).all()
    assert (df["duration_days"] <= df["admin_censor_days"]).all()

    covariates = ["lagged_oni", "antecedent_rf_departure", "irrigated_fraction", "district_fe"]
    for col in covariates:
        assert not df[col].isna().any(), f"NaN values detected in {col}"


def test_censoring_rate_and_minimum_events():
    """Assert censoring rate falls in analytical range (85%-90%) and events >= 300."""
    df = generate_synthetic_claims_dataset(seed=42)

    total_units = len(df)
    events = int(df["event"].sum())
    censor_rate = 1.0 - (events / total_units)

    # Must have at least 300 events
    assert events >= 300, f"Expected >= 300 events, got {events}"

    # Analytical censoring rate should fall roughly within 85% to 90%
    assert 0.850 <= censor_rate <= 0.900, (
        f"Censoring rate {censor_rate:.3f} outside analytical range [0.850, 0.900]"
    )


def test_stronger_oni_increases_event_rate():
    """Assert positive ONI (El Niño) increases the event rate on average."""
    df = generate_synthetic_claims_dataset(seed=42)

    el_nino_events = df[df["lagged_oni"] >= 0.5]["event"].mean()
    la_nina_events = df[df["lagged_oni"] <= -0.5]["event"].mean()

    assert el_nino_events > la_nina_events, (
        f"Expected El Nino event rate ({el_nino_events:.3f}) > La Nina rate ({la_nina_events:.3f})"
    )
