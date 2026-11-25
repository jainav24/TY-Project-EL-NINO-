"""Leakage-free Feature Engineering Pipeline for AgriRisk AI.

Core principle: Every feature for a crop-season policy must depend strictly
on data available on or before the sowing date (inception time t=0).
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from backend.data.oni import fetch_and_load_oni
from backend.data.rainfall import compute_preseason_rainfall_departure, load_district_rainfall

# Audit Trail: maps every feature name to its maximum allowable data timestamp
FEATURE_REGISTRY: Dict[str, str] = {
    "oni_lag1": "sowing_date - 1 month",
    "oni_lag2": "sowing_date - 2 months",
    "oni_lag3": "sowing_date - 3 months",
    "oni_3m_mean": "sowing_date - 1 month",
    "enso_phase_at_inception": "sowing_date - 1 month",
    "enso_trend_lag": "sowing_date - 1 month",
    "preseason_rain_dev_pct": "sowing_date - 1 day",
    "crop": "sowing_date (known at policy inception)",
    "season": "sowing_date (known at policy inception)",
    "district": "sowing_date (known at policy inception)",
    "irrigated_fraction": "sowing_date (known historical district-crop statistic)",
}


class PolicyFeatureSchema(BaseModel):
    """Pydantic schema validating individual feature-engineered records."""

    policy_id: str
    district: str
    crop: str
    season: str
    year: int
    duration_days: int = Field(ge=1)
    event: int = Field(ge=0, le=1)
    oni_lag1: float
    oni_lag2: float
    oni_lag3: float
    oni_3m_mean: float
    enso_phase_at_inception: str
    enso_trend_lag: float
    preseason_rain_dev_pct: float
    irrigated_fraction: float = Field(ge=0.0, le=1.0)
    data_source: str


def classify_enso_phase(oni_val: float) -> str:
    """Classify ENSO phase using standard NOAA CPC threshold (+/- 0.5 C).

    - El Nino: ONI >= +0.5 C (equatorial Pacific SST warming)
    - La Nina: ONI <= -0.5 C (equatorial Pacific SST cooling)
    - Neutral: -0.5 C < ONI < +0.5 C
    """
    if oni_val >= 0.5:
        return "El Nino"
    elif oni_val <= -0.5:
        return "La Nina"
    else:
        return "Neutral"


def build_features(
    df: pd.DataFrame,
    oni_df: Optional[pd.DataFrame] = None,
    rainfall_df: Optional[pd.DataFrame] = None,
) -> pd.DataFrame:
    """Transform raw crop-season records into leakage-free survival features.

    Validates schema and guarantees zero future temporal lookahead.
    """
    # Verify required base columns exist
    required_cols = [
        "policy_id",
        "district",
        "crop",
        "season",
        "year",
        "sowing_date",
        "duration_days",
        "event",
        "data_source",
    ]
    missing = [c for c in required_cols if c not in df.columns]
    if missing:
        raise ValueError(f"Missing required input columns: {missing}")

    if oni_df is None:
        oni_df = fetch_and_load_oni()
    if rainfall_df is None:
        rainfall_df = load_district_rainfall()

    # Pre-index ONI by (year, month)
    oni_dict = {}
    for _, r in oni_df.iterrows():
        oni_dict[(int(r["year"]), int(r["month"]))] = float(r["oni_anomaly"])

    features: List[Dict[str, Any]] = []

    for _, row in df.iterrows():
        sow_dt = datetime.strptime(str(row["sowing_date"]), "%Y-%m-%d").date()
        rec_year = int(row["year"])
        sow_month = sow_dt.month
        dist = str(row["district"])

        # Determine the 3 preceding complete months strictly before sowing month
        # E.g., for June (m=6) sowing: lag1 = May (m=5), lag2 = April (m=4), lag3 = March (m=3)
        lags_ym = []
        for lag in (1, 2, 3):
            m = sow_month - lag
            y = rec_year
            if m <= 0:
                m += 12
                y -= 1
            lags_ym.append((y, m))

        oni_lag1 = oni_dict.get(lags_ym[0], 0.0)
        oni_lag2 = oni_dict.get(lags_ym[1], 0.0)
        oni_lag3 = oni_dict.get(lags_ym[2], 0.0)

        # 3-month running average ending the month prior to sowing
        oni_3m_mean = round(float(np.mean([oni_lag1, oni_lag2, oni_lag3])), 3)

        # ENSO phase at inception based on latest available 3-month anomaly
        enso_phase = classify_enso_phase(oni_3m_mean)

        # Lagged trend/momentum feature: rate of warming into inception (lag1 minus lag3)
        # Built strictly from past data (no future lookahead)
        enso_trend_lag = round(float(oni_lag1 - oni_lag3), 3)

        # Pre-season rainfall departure (% from historical normal before record_year)
        if "antecedent_rf_departure" in row and pd.notna(row["antecedent_rf_departure"]):
            preseason_rf = float(row["antecedent_rf_departure"])
        else:
            preseason_rf = compute_preseason_rainfall_departure(
                rainfall_df,
                district=dist,
                record_year=rec_year,
                sowing_month=sow_month,
                pre_window_months=2,
            )

        # Irrigated fraction
        irr_frac = float(row.get("irrigated_fraction", 0.15))

        rec = {
            "policy_id": row["policy_id"],
            "district": dist,
            "crop": str(row["crop"]),
            "season": str(row["season"]),
            "year": rec_year,
            "sowing_date": str(sow_dt),
            "duration_days": int(row["duration_days"]),
            "event": int(row["event"]),
            "oni_lag1": round(oni_lag1, 3),
            "oni_lag2": round(oni_lag2, 3),
            "oni_lag3": round(oni_lag3, 3),
            "oni_3m_mean": oni_3m_mean,
            "enso_phase_at_inception": enso_phase,
            "enso_trend_lag": enso_trend_lag,
            "preseason_rain_dev_pct": round(preseason_rf, 2),
            "irrigated_fraction": round(irr_frac, 4),
            "data_source": str(row["data_source"]),
        }

        # Validate with Pydantic schema
        validated = PolicyFeatureSchema(**rec)
        features.append(validated.model_dump())

    out_df = pd.DataFrame(features)
    return out_df


def prepare_cox_matrices(
    df: pd.DataFrame,
    scaler_path: Optional[Path] = None,
    fit_scaler: bool = False,
) -> Tuple[pd.DataFrame, pd.Series, pd.Series]:
    """Prepare feature matrix with one-hot encoded categoricals for Cox-PH regression.

    Scales continuous variables (optional) and keeps raw versions for interpretability.
    Akola, Soybean, Kharif are treated as reference baseline categories.
    """
    df_feat = build_features(df)

    # Encode crop dummies (drop Soybean reference)
    crop_dummies = pd.get_dummies(df_feat["crop"], prefix="crop", drop_first=False)
    if "crop_Soybean" in crop_dummies.columns:
        crop_dummies = crop_dummies.drop(columns=["crop_Soybean"])

    # Season dummy (Rabi vs Kharif baseline)
    season_rabi = (df_feat["season"] == "Rabi").astype(int)

    # District dummies (drop Akola reference)
    dist_dummies = pd.get_dummies(df_feat["district"], prefix="dist", drop_first=False)
    if "dist_Akola" in dist_dummies.columns:
        dist_dummies = dist_dummies.drop(columns=["dist_Akola"])

    # Continuous rating features
    X_matrix = pd.DataFrame(
        {
            "oni_3m_mean": df_feat["oni_3m_mean"],
            "preseason_rain_dev_pct": df_feat["preseason_rain_dev_pct"],
            "irrigated_fraction": df_feat["irrigated_fraction"],
            "season_rabi": season_rabi,
        }
    )

    # Join one-hot dummies
    X_matrix = pd.concat([X_matrix, crop_dummies, dist_dummies], axis=1)

    # Persist scaler if requested
    if scaler_path and fit_scaler:
        scaler_path.parent.mkdir(parents=True, exist_ok=True)
        # Save feature column names for aligned prediction
        joblib.dump(list(X_matrix.columns), scaler_path)

    durations = df_feat["duration_days"]
    events = df_feat["event"]

    return X_matrix, durations, events
