"""Actuarial Quotation Engine for AgriRisk AI.

Evaluates inception crop-season insurance quotes using ONLY information available
on or before the sowing date. Reuses build_features from the existing pipeline to
guarantee zero temporal leakage.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

import numpy as np
import pandas as pd

from backend.data.dgp_config import dgp_config
from backend.data.oni import fetch_and_load_oni
from backend.ml.feature_engineering import build_features, classify_enso_phase
from backend.ml.scenarios import load_trained_cox_model
from backend.ml.train import prepare_cox_training_dataframe
from backend.pricing.config import (
    PricingConfig,
    derive_season_from_sowing_date,
    pricing_config,
    validate_crop_season_compatibility,
)

# ── Exceptions ────────────────────────────────────────────────────────────────


class PricingError(Exception):
    """Base exception for pricing errors."""


class StaleDataError(PricingError):
    """Raised when available climate observation data is too stale relative to sowing date."""


class MissingDataError(PricingError):
    """Raised when required climate or geographical observation data is missing."""


# ── Typed Quote Representation ────────────────────────────────────────────────


@dataclass(frozen=True)
class Quote:
    """Actuarial insurance quotation underwritten at sowing inception."""

    claim_prob: float  # Point estimate claim probability [0.0, 1.0]
    claim_prob_band: Tuple[float, float]  # 80% parameter-uncertainty interval (P10, P90)
    claim_prob_neutral: float  # Holding-specific counterfactual claim probability at ONI=0.0 C
    risk_tier: int  # 1 | 2 | 3
    risk_tier_label: str  # "Tier 1: Standard Cover" | "Tier 2: Elevated Cover" | ...
    expected_loss: float  # Actuarial expected loss (burn cost) in INR
    premium: float  # Gross commercial premium in INR
    loading: float  # Actuarial expense loading factor used (e.g. 0.25)
    severity: float  # Loss severity factor used (e.g. 0.60)
    oni_value: float  # Observed ONI anomaly at inception (°C) (legacy compatibility)
    oni_month: str  # Antecedent observation period (e.g. "ASO 2026")
    latest_observed_oni: float  # Latest published NOAA CPC ONI observation (°C)
    latest_observed_oni_period: str  # e.g. "ASO 2026"
    model_oni_value: float  # 3-month running mean anomaly ingested by the rating model (°C)
    model_oni_period: str  # e.g. "mean of JJA, JAS, ASO 2026"
    model_version: str  # Version identifier of the rating model
    data_source: str  # Data provenance disclosure ("synthetic")
    assumptions: List[str]  # List of labelled assumptions
    # Context attributes
    district: str
    crop: str
    season: str
    sowing_date: str
    sum_insured: float
    area_acres: float
    irrigated_fraction: float
    relative_risk_multiplier: float  # Ratio of claim_prob to claim_prob_neutral
    relative_hazard_multiplier: float  # Alias retained for backward compatibility
    mandatory_advisory: bool
    enso_phase: str = "Neutral"
    is_backtest: bool = False
    backtest_label: Optional[str] = None


# ── Quote Engine ──────────────────────────────────────────────────────────────


def generate_quote(
    district: str,
    crop: str,
    sowing_date: str | date,
    sum_insured: float,
    area_acres: float = 5.0,
    irrigated_fraction: Optional[float] = None,
    loss_severity: Optional[float] = None,
    loading: Optional[float] = None,
    override_oni: Optional[float] = None,
    oni_df: Optional[pd.DataFrame] = None,
    config: Optional[PricingConfig] = None,
    seed: int = 42,
    season: Optional[str] = None,
) -> Quote:
    """Generate an actuarial insurance quote underwritten at sowing inception.

    Enforces:
      1. Zero temporal lookahead: Covariates derived strictly from data prior to sowing date.
      2. Missing data & staleness guard: Raises StaleDataError if ONI data is older than limit.
      3. Non-refusal covenant: High hazard assigns Tier 3 + mandatory advisory, never refuses cover.
      4. Sowing calendar windows: Kharif (1 Jun - 31 Oct), Rabi (1 Nov - 31 Mar).
      5. Holding-specific neutral counterfactual: Evaluates P_neutral at ONI = 0.0 C.
    """
    cfg = config or pricing_config

    # Validate inputs
    if district not in dgp_config.districts:
        raise ValueError(f"District '{district}' is not in calibrated pilot districts.")
    if crop not in dgp_config.crops:
        raise ValueError(f"Crop '{crop}' is not in calibrated pilot crops.")
    if sum_insured <= 0:
        raise ValueError(f"Sum insured must be positive, got {sum_insured}.")
    if area_acres <= 0:
        raise ValueError(f"Area must be positive, got {area_acres}.")

    # Parse sowing date
    if isinstance(sowing_date, str):
        sow_dt = datetime.strptime(sowing_date, "%Y-%m-%d").date()
    else:
        sow_dt = sowing_date

    sow_year = sow_dt.year
    sow_month = sow_dt.month

    today = date.today()
    is_backtest = False
    if sow_dt < today:
        if not cfg.backtest_mode:
            raise ValueError(
                f"Sowing date {sow_dt} is in the past. Prospective sowing dates must be between "
                f"today ({today}) and {today + timedelta(days=cfg.max_sowing_window_days)}. "
                "Enable BACKTEST_MODE to evaluate historical dates."
            )
        is_backtest = True
    elif (sow_dt - today).days > cfg.max_sowing_window_days:
        raise ValueError(
            f"Sowing date {sow_dt} is more than {cfg.max_sowing_window_days} days ahead of current date {today}."
        )

    # Derive and validate season from sowing date
    derived_season = derive_season_from_sowing_date(sow_dt)
    if season is not None and season.strip().capitalize() != derived_season:
        raise ValueError(
            f"Sowing date {sow_dt} falls in the {derived_season} season (1 June - 31 Oct for Kharif; "
            f"1 Nov - 31 Mar for Rabi), but {season} was requested. Season must match the sowing date."
        )
    validate_crop_season_compatibility(crop, derived_season)

    # 1. Check ONI data availability and staleness of the cache against today
    df_oni = oni_df if oni_df is not None else fetch_and_load_oni()
    if df_oni is None or df_oni.empty:
        raise MissingDataError("ONI climate observation records are missing or empty.")

    latest_row = df_oni.iloc[-1]
    latest_y = int(latest_row["year"])
    latest_m = int(latest_row["month"])
    latest_observed_oni = float(latest_row["oni_anomaly"])
    latest_observed_oni_period = f"{latest_row.get('season', f'{latest_m:02d}')} {latest_y}"

    # Measure latest row of the cache against today
    cache_staleness_months = (today.year - latest_y) * 12 + (today.month - latest_m)
    if cache_staleness_months > cfg.max_oni_cache_staleness_months:
        raise StaleDataError(
            f"ONI observation cache is stale: latest observation is {latest_y}-{latest_m:02d}, "
            f"which is {cache_staleness_months} months older than current date {today}. "
            f"Exceeds max allowable cache staleness of {cfg.max_oni_cache_staleness_months} months."
        )

    # Antecedent complete month strictly prior to sowing date (3-month mean ending month before sowing)
    lag1_m = sow_month - 1
    lag1_y = sow_year
    if lag1_m <= 0:
        lag1_m += 12
        lag1_y -= 1

    matched_oni_rows = df_oni[(df_oni["year"] == lag1_y) & (df_oni["month"] == lag1_m)]
    if matched_oni_rows.empty:
        if override_oni is not None:
            oni_obs_val = float(override_oni)
            oni_month_label = f"Month {lag1_m:02d} {lag1_y}"
        elif is_backtest:
            raise MissingDataError(
                f"Required inception ONI observation for {lag1_y}-{lag1_m:02d} is missing from records."
            )
        else:
            # Future sowing date where antecedent month is not yet published: use latest published observation
            r_oni = latest_row
            oni_obs_val = float(r_oni["oni_anomaly"])
            oni_month_label = latest_observed_oni_period
    else:
        r_oni = matched_oni_rows.iloc[0]
        oni_obs_val = float(r_oni["oni_anomaly"])
        oni_month_label = f"{r_oni.get('season', f'{lag1_m:02d}')} {lag1_y}"

    active_oni = float(override_oni) if override_oni is not None else oni_obs_val
    enso_phase = classify_enso_phase(active_oni)

    # Label for the 3 antecedent complete months used by the model
    lag_months = []
    for lag in (1, 2, 3):
        m = sow_month - lag
        y = sow_year
        if m <= 0:
            m += 12
            y -= 1
        lag_months.append((y, m))

    model_seasons = []
    for y, m in reversed(lag_months):
        m_row = df_oni[(df_oni["year"] == y) & (df_oni["month"] == m)]
        if not m_row.empty:
            model_seasons.append(str(m_row.iloc[0].get("season", f"{m:02d}")))
        else:
            model_seasons.append(f"M{m:02d}")
    model_period_str = f"mean of {', '.join(model_seasons)} {lag_months[0][0]}"

    # 2. Build leakage-free features reusing existing pipeline
    crop_cfg = dgp_config.crops[crop]
    irr_frac = float(irrigated_fraction) if irrigated_fraction is not None else 0.20

    raw_policy_df = pd.DataFrame(
        [
            {
                "policy_id": "QUOTE_EVAL",
                "district": district,
                "crop": crop,
                "season": derived_season,
                "year": sow_year,
                "sowing_date": str(sow_dt),
                "duration_days": crop_cfg.admin_censor_days,
                "event": 0,
                "sum_insured_lakh": sum_insured / 100000.0,
                "irrigated_fraction": irr_frac,
                "data_source": cfg.data_source,
            }
        ]
    )

    # Transform through leakage-free feature pipeline
    feat_df = build_features(raw_policy_df, oni_df=df_oni)

    if override_oni is not None:
        feat_df["oni_3m_mean"] = override_oni
        feat_df["oni_lag1"] = override_oni

    model_oni_val = float(feat_df["oni_3m_mean"].iloc[0])

    # 3. Format model matrix and predict survival
    cph, metadata = load_trained_cox_model()
    model_df, _ = prepare_cox_training_dataframe(feat_df)

    # Ensure alignment with fitted feature names
    for col in metadata["features"]:
        if col not in model_df.columns:
            model_df[col] = 0.0

    X_design = model_df[metadata["features"]]

    # Predict survival function S(t)
    surv_curves = cph.predict_survival_function(X_design)
    c_admin = crop_cfg.admin_censor_days

    if c_admin in surv_curves.index:
        s_end = float(surv_curves.loc[c_admin].iloc[0])
    else:
        idx = np.argmin(np.abs(surv_curves.index.values - c_admin))
        s_end = float(surv_curves.iloc[idx, 0])

    claim_prob_pt = max(0.001, min(0.999, round(1.0 - s_end, 4)))

    # Compute counterfactual holding-specific neutral baseline (all features identical, lagged_oni = 0.0)
    X_neutral = X_design.copy()
    X_neutral["lagged_oni"] = 0.0
    surv_neutral = cph.predict_survival_function(X_neutral)
    if c_admin in surv_neutral.index:
        s_neutral = float(surv_neutral.loc[c_admin].iloc[0])
    else:
        idx_n = np.argmin(np.abs(surv_neutral.index.values - c_admin))
        s_neutral = float(surv_neutral.iloc[idx_n, 0])
    claim_prob_neutral = max(0.001, min(0.999, round(1.0 - s_neutral, 4)))

    # 4. Compute 80% asymptotic parameter-uncertainty band from coefficient covariance
    rng = np.random.RandomState(seed)
    coef_hat = cph.params_.values
    cov_matrix = cph.variance_matrix_.values
    n_draws = 500
    coef_draws = rng.multivariate_normal(mean=coef_hat, cov=cov_matrix, size=n_draws)

    base_cum_haz = cph.baseline_cumulative_hazard_
    if c_admin in base_cum_haz.index:
        h0_val = float(base_cum_haz.loc[c_admin].iloc[0])
    else:
        h_idx = np.argmin(np.abs(base_cum_haz.index.values - c_admin))
        h0_val = float(base_cum_haz.iloc[h_idx, 0])

    x_vec = X_design.values[0]
    draw_hazards = np.exp(np.dot(coef_draws, x_vec))
    draw_probs = 1.0 - np.exp(-h0_val * draw_hazards)

    band_low = max(0.0005, round(float(np.percentile(draw_probs, 10)), 4))
    band_high = min(0.9995, round(float(np.percentile(draw_probs, 90)), 4))

    # Guard: band must contain point estimate
    band_low = min(band_low, claim_prob_pt)
    band_high = max(band_high, claim_prob_pt)

    # 5. Risk Tier Assignment via Dynamic Risk Multiplier
    rel_mult = round(claim_prob_pt / claim_prob_neutral, 3)

    if rel_mult >= cfg.tier_multiplier_high:
        risk_tier = 3
        risk_label = "High Risk Cover"
        mandatory_advisory = True
    elif rel_mult >= cfg.tier_multiplier_elevated:
        risk_tier = 2
        risk_label = "Elevated Cover"
        mandatory_advisory = True
    else:
        risk_tier = 1
        risk_label = "Standard Cover"
        mandatory_advisory = False

    # 6. Actuarial Loss & Premium (Exact Paise)
    sev = loss_severity if loss_severity is not None else cfg.loss_severity
    load = loading if loading is not None else cfg.premium_loading

    expected_loss = round(claim_prob_pt * sum_insured * sev, 2)
    premium = round(expected_loss * (1.0 + load), 2)

    return Quote(
        claim_prob=claim_prob_pt,
        claim_prob_band=(band_low, band_high),
        claim_prob_neutral=claim_prob_neutral,
        risk_tier=risk_tier,
        risk_tier_label=risk_label,
        expected_loss=expected_loss,
        premium=premium,
        loading=load,
        severity=sev,
        oni_value=active_oni,
        oni_month=oni_month_label,
        latest_observed_oni=latest_observed_oni,
        latest_observed_oni_period=latest_observed_oni_period,
        model_oni_value=model_oni_val,
        model_oni_period=model_period_str,
        model_version=cfg.model_version,
        data_source=cfg.data_source,
        assumptions=list(cfg.assumptions),
        district=district,
        crop=crop,
        season=derived_season,
        sowing_date=str(sow_dt),
        sum_insured=sum_insured,
        area_acres=area_acres,
        irrigated_fraction=irr_frac,
        relative_risk_multiplier=rel_mult,
        relative_hazard_multiplier=rel_mult,
        mandatory_advisory=mandatory_advisory,
        enso_phase=enso_phase,
        is_backtest=is_backtest,
        backtest_label="Backtest, not issuable" if is_backtest else None,
    )
