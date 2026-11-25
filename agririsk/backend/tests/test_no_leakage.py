"""Tests verifying zero temporal target leakage in feature engineering."""

import pandas as pd

from backend.data.synthetic_claims import generate_synthetic_claims_dataset
from backend.ml.feature_engineering import FEATURE_REGISTRY, build_features


def test_feature_registry_audit_trail():
    """Verify that every feature in FEATURE_REGISTRY depends only on timestamps <= sowing date."""
    for feat_name, max_timestamp_desc in FEATURE_REGISTRY.items():
        desc_lower = max_timestamp_desc.lower()
        # Must explicitly denote on or before sowing date
        assert "sowing_date" in desc_lower or "inception" in desc_lower, (
            f"Feature {feat_name} has invalid timestamp description: {max_timestamp_desc}"
        )
        assert "after" not in desc_lower and "harvest" not in desc_lower, (
            f"Feature {feat_name} appears to leak post-inception data: {max_timestamp_desc}"
        )


def test_perturbing_future_rainfall_does_not_alter_features(monkeypatch):
    """Assert that perturbing or shifting in-season or future rainfall has 0 effect on features."""
    from backend.data import rainfall as rf_module

    # Generate small sample of claims
    raw_df = generate_synthetic_claims_dataset(seed=42).head(50)

    # Base features
    base_feats = build_features(raw_df)

    # Perturb future rainfall (July to December) by +1000mm in all districts
    orig_load_rainfall = rf_module.load_district_rainfall

    def mock_perturbed_rainfall():
        rf = orig_load_rainfall().copy()
        # Alter all in-season and post-inception months
        mask = rf["month"] >= 7
        rf.loc[mask, "rainfall_mm"] += 1000.0
        return rf

    monkeypatch.setattr(rf_module, "load_district_rainfall", mock_perturbed_rainfall)

    perturbed_feats = build_features(raw_df)

    # Assert all rating features are strictly identical
    rating_cols = [
        "oni_lag1",
        "oni_lag2",
        "oni_lag3",
        "oni_3m_mean",
        "enso_phase_at_inception",
        "enso_trend_lag",
        "preseason_rain_dev_pct",
        "irrigated_fraction",
    ]
    pd.testing.assert_frame_equal(base_feats[rating_cols], perturbed_feats[rating_cols])
