"""FastAPI API routes for AgriRisk AI.

Exposes endpoints for portfolio risk ranking, what-if climate stress tests,
public farmer advisories, Gemini explainability, and the model card.
"""

import functools
import html
import json
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import yaml
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.api.assistant import router as assistant_router
from backend.api.auth import (
    EMAIL_REGEX,
    SESSION_LIFETIME_DAYS,
    get_client_ip,
    get_current_user,
    get_current_user_optional,
    is_profile_complete,
    set_session_cookie,
)
from backend.api.chat import generate_explanation
from backend.api.rate_limiter import advisory_rate_limiter, chat_rate_limiter
from backend.api.schemas import (
    AssumptionsMeta,
    CapTopupInfo,
    ChatRequest,
    ChatResponse,
    ClimateBannerMeta,
    CreateSchemeRequest,
    CropBenchmarkItem,
    DeleteSchemeResponse,
    DistrictHazardRank,
    FarmerAdvisoryResponse,
    FarmerPayerInfo,
    FinancingRateOptionMeta,
    FundingBreakdown,
    FundingQuoteRequest,
    FundingQuoteResponse,
    InstalmentItem,
    IssuePolicyRequest,
    MetaResponse,
    MinMaxRangeMeta,
    ModelCardResponse,
    PolicyDetailResponse,
    PolicyRecord,
    PortfolioRiskResponse,
    PortfolioSurvivalPoint,
    QuoteRequest,
    QuoteResponse,
    ReferenceSchemeItem,
    RegisterSummaryResponse,
    ReserveEstimateBand,
    RiskTierMeta,
    ScenarioOptionMeta,
    SchemeItem,
    SchemePayerInfo,
    SchemesCatalogResponse,
    SeasonSimulationResponse,
    SeasonWindowMeta,
    SimulatedOutcomeResponse,
    SowingWindowLimitsMeta,
    TemporalWindowPayout,
    TimelineSurvivalPoint,
    ValidationLimitsMeta,
    WhatIfRequest,
    WhatIfResponse,
)
from backend.auth.security import (
    generate_public_policy_id,
    generate_session_token,
    hash_password,
    hash_session_token,
    validate_name,
    validate_password,
)
from backend.config import settings
from backend.data.dgp_config import dgp_config
from backend.data.oni import fetch_and_load_oni
from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.feature_engineering import classify_enso_phase
from backend.ml.scenarios import (
    DEFAULT_LOSS_SEVERITY,
    NAIVE_BASELINE_LOSS_RATIO,
    SCENARIOS_CONFIG,
    aggregate_portfolio_reserves,
    predict_survival_curves,
)
from backend.pricing.config import (
    get_crops_for_season,
    get_eligible_schemes,
    get_scheme_by_id,
    pricing_config,
)
from backend.pricing.db import get_db
from backend.pricing.funding import split, split_funding
from backend.pricing.instalments import amortise
from backend.pricing.models import (
    CustomSchemeModel,
    InstalmentModel,
    PolicyModel,
    QuoteModel,
    SessionModel,
    SimulatedOutcomeModel,
    UserModel,
)
from backend.pricing.quote import MissingDataError, StaleDataError, generate_quote


def mask_email(email: Optional[str]) -> Optional[str]:
    """Mask email for privacy in public/ledger register views: j***@example.com."""
    if not email:
        return None
    parts = email.split("@")
    if len(parts) != 2:
        return email
    local, domain = parts
    if len(local) <= 1:
        masked_local = local + "***"
    else:
        masked_local = local[0] + "***"
    return f"{masked_local}@{domain}"


router = APIRouter()

# Ephemeral in-memory store for stateless quote parameters so POST /policies can recompute
_transient_quotes: Dict[str, Dict[str, Any]] = {}


def _format_enso_display(oni_val: float) -> str:
    phase = classify_enso_phase(oni_val)
    if phase == "El Nino":
        return "El Niño"
    if phase == "La Nina":
        return "La Niña"
    return phase


@functools.lru_cache(maxsize=4)
def _build_cached_static_meta(
    max_days: int,
    backtest_mode: bool,
    farmer_cap_enabled: bool,
    model_version: str,
) -> Dict[str, Any]:
    """Build static configuration payload for GET /meta."""
    del max_days, backtest_mode, farmer_cap_enabled, model_version  # cache key inputs
    season_map = {
        s: get_crops_for_season(s)
        for s in ("Kharif", "Rabi")
    }
    crop_maturity = {
        name: cfg.admin_censor_days
        for name, cfg in dgp_config.crops.items()
    }
    season_windows = {
        "Kharif": SeasonWindowMeta(
            start_month=pricing_config.kharif_start_month,
            start_day=pricing_config.kharif_start_day,
            end_month=pricing_config.kharif_end_month,
            end_day=pricing_config.kharif_end_day,
            label="1 June – 31 October",
        ),
        "Rabi": SeasonWindowMeta(
            start_month=pricing_config.rabi_start_month,
            start_day=pricing_config.rabi_start_day,
            end_month=pricing_config.rabi_end_month,
            end_day=pricing_config.rabi_end_day,
            label="1 November – 31 March",
        ),
    }
    off_season_label = "1 April – 31 May"

    elevated = pricing_config.tier_multiplier_elevated
    high = pricing_config.tier_multiplier_high
    risk_tiers = [
        RiskTierMeta(
            tier=1,
            code="Tier 1",
            label="Tier 1: Standard Cover",
            short_label="Standard Cover",
            min_multiplier=None,
            max_multiplier=elevated,
            legacy_prob_cutoff_pct=None,
            description=f"Relative climate risk multiplier M_i < {elevated:.2f}x",
        ),
        RiskTierMeta(
            tier=2,
            code="Tier 2",
            label="Tier 2: Elevated Cover",
            short_label="Elevated Cover",
            min_multiplier=elevated,
            max_multiplier=high,
            legacy_prob_cutoff_pct=settings.TIER2_THRESHOLD_PCT,
            description=f"{elevated:.2f}x <= M_i < {high:.2f}x (mandatory agronomic advisory attached)",
        ),
        RiskTierMeta(
            tier=3,
            code="Tier 3",
            label="Tier 3: High Risk Cover",
            short_label="High Risk Cover",
            min_multiplier=high,
            max_multiplier=None,
            legacy_prob_cutoff_pct=settings.TIER3_THRESHOLD_PCT,
            description=f"M_i >= {high:.2f}x (cover never refused; mandatory advisory attached)",
        ),
    ]

    scen_key_map = {
        "Neutral": "neutral",
        "Moderate_El_Nino": "moderate",
        "Strong_El_Nino": "strong",
    }
    scenarios = [
        ScenarioOptionMeta(
            key=scen_key_map.get(k, k.lower()),
            name=sc.name,
            label=f"{sc.name} (ONI {sc.lagged_oni:+.1f} °C, {sc.antecedent_rf_dev:+.0f}% rain)",
            lagged_oni=sc.lagged_oni,
            antecedent_rf_dev_pct=sc.antecedent_rf_dev,
            description=sc.description,
        )
        for k, sc in SCENARIOS_CONFIG.items()
    ]

    return {
        "pilot_state": settings.PILOT_STATE,
        "districts": list(dgp_config.districts),
        "seasons": ["Kharif", "Rabi"],
        "crops": list(dgp_config.crops.keys()),
        "crops_by_season": season_map,
        "crop_maturity_days": crop_maturity,
        "season_windows": season_windows,
        "off_season_window_label": off_season_label,
        "sowing_window_limits": SowingWindowLimitsMeta(
            max_days_ahead=pricing_config.max_sowing_window_days,
            backtest_mode=pricing_config.backtest_mode,
            max_oni_staleness_months=pricing_config.max_oni_staleness_months,
            max_oni_cache_staleness_months=pricing_config.max_oni_cache_staleness_months,
        ),
        "quote_validity_days": pricing_config.quote_validity_days,
        "model_family": pricing_config.model_family,
        "training_period_label": f"{dgp_config.start_year}–{dgp_config.end_year}",
        "temporal_holdout_train_label": dgp_config.temporal_holdout_train_label,
        "temporal_holdout_test_label": dgp_config.temporal_holdout_test_label,
        "spatial_holdout_train_districts": dgp_config.spatial_holdout_train_districts,
        "spatial_holdout_test_districts": dgp_config.spatial_holdout_test_districts,
        "assumptions": AssumptionsMeta(
            loss_severity_pct=round(pricing_config.loss_severity * 100.0, 2),
            loading_pct=round(pricing_config.premium_loading * 100.0, 2),
            parameter_uncertainty_band_pct=pricing_config.parameter_uncertainty_band_pct,
            farmer_cap_enabled=pricing_config.farmer_cap_enabled,
            farmer_cap_per_acre_inr=pricing_config.farmer_cap_per_acre_inr,
            farmer_min_share_percent=pricing_config.farmer_min_share_percent,
            funding_gov_default_pct=pricing_config.funding_gov_default_pct,
            funding_private_default_pct=pricing_config.funding_private_default_pct,
            instalment_rate_default_pct=pricing_config.instalment_rate_default_pct,
            instalment_rate_cap_pct=pricing_config.instalment_rate_cap_pct,
            instalment_n_default=settings.INSTALMENT_N,
            naive_baseline_loss_ratio_pct=round(NAIVE_BASELINE_LOSS_RATIO * 100.0, 1),
            vulnerability_window_days=pricing_config.vulnerability_window_days,
            dgp_version=dgp_config.dgp_version,
            dgp_shape_rho=dgp_config.weibull_rho,
            dgp_scale_lambda=dgp_config.weibull_lambda,
        ),
        "risk_tiers": risk_tiers,
        "validation": ValidationLimitsMeta(
            area_acres=MinMaxRangeMeta(
                min=pricing_config.area_acres_min,
                max=pricing_config.area_acres_max,
                default=pricing_config.area_acres_default,
            ),
            sum_insured_per_acre_inr=MinMaxRangeMeta(
                min=pricing_config.sum_insured_per_acre_min_inr,
                max=pricing_config.sum_insured_per_acre_max_inr,
                default=pricing_config.sum_insured_per_acre_default_inr,
            ),
            instalments=MinMaxRangeMeta(
                min=float(pricing_config.instalments_min),
                max=float(pricing_config.instalments_max),
                default=float(pricing_config.instalments_default),
            ),
            interest_rate_pct=MinMaxRangeMeta(
                min=0.0,
                max=pricing_config.instalment_rate_cap_pct,
                default=pricing_config.instalment_rate_default_pct,
            ),
            custom_scheme_share_pct=MinMaxRangeMeta(
                min=pricing_config.custom_scheme_share_min_pct,
                max=pricing_config.custom_scheme_share_max_pct,
            ),
            custom_scheme_name_len=MinMaxRangeMeta(
                min=float(pricing_config.custom_scheme_name_min_len),
                max=float(pricing_config.custom_scheme_name_max_len),
            ),
            age=MinMaxRangeMeta(
                min=float(pricing_config.age_min),
                max=float(pricing_config.age_max),
            ),
            password_len=MinMaxRangeMeta(
                min=float(pricing_config.password_min_len),
                max=float(pricing_config.password_max_len),
            ),
            full_name_len=MinMaxRangeMeta(
                min=float(pricing_config.full_name_min_len),
                max=float(pricing_config.full_name_max_len),
            ),
            land_ref_max_len=pricing_config.land_ref_max_len,
            no_land_record_value=pricing_config.no_land_record_value,
            consent_version=pricing_config.consent_version,
            languages=list(pricing_config.supported_languages),
            genders=list(pricing_config.gender_options),
            what_if_portfolio_size=MinMaxRangeMeta(
                min=float(pricing_config.what_if_portfolio_size_min),
                max=float(pricing_config.what_if_portfolio_size_max),
                default=float(pricing_config.what_if_portfolio_size_default),
            ),
            what_if_sum_insured_inr=MinMaxRangeMeta(
                min=pricing_config.what_if_sum_insured_min_inr,
                max=pricing_config.what_if_sum_insured_max_inr,
                default=pricing_config.what_if_sum_insured_default_inr,
            ),
            assistant_max_chars=pricing_config.assistant_max_chars,
        ),
        "scenarios": scenarios,
        "financing_term_options": list(pricing_config.financing_term_options),
        "financing_rate_options": [
            FinancingRateOptionMeta(**opt) for opt in pricing_config.financing_rate_options
        ],
        "statuses": ["Active", "Matured", "Claimed"],
        "helplines": {
            "pmfby": settings.PMFBY_HELPLINE,
            "kisan_call_centre": settings.KISAN_CALL_CENTRE_HELPLINE,
            "crisis_distress": settings.CRISIS_DISTRESS_HELPLINE,
        },
        "demo_account_label": pricing_config.demo_account_label,
        "data_source": pricing_config.data_source,
        "model_version": pricing_config.model_version,
    }


@router.get(
    "/meta",
    response_model=MetaResponse,
    summary="Platform Configuration & Domain Metadata",
    description="Read-only single source of truth for districts, crops, season windows, assumptions, risk tiers, validation limits, and latest ONI banner state.",
)
def get_platform_meta(response: Response) -> MetaResponse:
    response.headers["Cache-Control"] = "public, max-age=60"
    oni_df = fetch_and_load_oni()
    latest_row = oni_df.iloc[-1]
    latest_oni = float(latest_row["oni_anomaly"])
    latest_period = f"{latest_row['season']} {int(latest_row['year'])}"
    latest_year = int(latest_row["year"])
    latest_month = int(latest_row["month"])
    default_season_name = (
        "Kharif"
        if pricing_config.kharif_start_month <= latest_month <= pricing_config.kharif_end_month
        else "Rabi"
    )

    static_meta = _build_cached_static_meta(
        pricing_config.max_sowing_window_days,
        pricing_config.backtest_mode,
        pricing_config.farmer_cap_enabled,
        pricing_config.model_version,
    )
    return MetaResponse(
        **static_meta,
        climate_banner=ClimateBannerMeta(
            latest_observed_oni=round(latest_oni, 2),
            latest_observed_oni_period=latest_period,
            latest_observed_oni_status="observed",
            current_enso_phase=_format_enso_display(latest_oni),
            default_season_label=f"{default_season_name} {latest_year}",
            enso_el_nino_threshold=pricing_config.enso_el_nino_threshold,
            enso_la_nina_threshold=pricing_config.enso_la_nina_threshold,
            oni_source_label="NOAA CPC (legacy ONI, ERSST.v5)",
        ),
    )


def get_loaded_model_from_app(request: Request):
    """Retrieve loaded Cox model from FastAPI app state, raising 503 if unavailable."""
    if getattr(request.app.state, "simulate_missing_model", False):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Trained survival model is not loaded or unavailable on server.",
        )
    cph = getattr(request.app.state, "cox_model", None)
    metadata = getattr(request.app.state, "model_metadata", None)
    if cph is None or metadata is None:
        try:
            from backend.ml.scenarios import load_trained_cox_model

            cph, metadata = load_trained_cox_model()
            request.app.state.cox_model = cph
            request.app.state.model_metadata = metadata
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Trained survival model is not loaded or unavailable on server.",
            )
    return cph, metadata


# 1. GET /portfolio/risk
@router.get(
    "/portfolio/risk",
    response_model=PortfolioRiskResponse,
    summary="Portfolio Hazard Ranking and Expected Claims",
    description="Returns district hazard rankings and baseline vs current-ENSO claim projections.",
)
def get_portfolio_risk(
    request: Request,
    season: str = Query(default="Kharif", description="Crop season ('Kharif' or 'Rabi')"),
    state: str = Query(default="Maharashtra", description="Indian state name"),
) -> PortfolioRiskResponse:
    if state.lower() != "maharashtra":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"State '{state}' not found. Only 'Maharashtra' is currently supported.",
        )

    norm_season = season.capitalize()
    if norm_season not in ("Kharif", "Rabi"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Season must be either 'Kharif' or 'Rabi'.",
        )

    oni_df = fetch_and_load_oni()
    latest_row = oni_df.iloc[-1]
    latest_oni = float(latest_row["oni_anomaly"])
    latest_period = f"{latest_row['season']} {latest_row['year']}"
    current_phase = _format_enso_display(latest_oni)

    cph, _ = get_loaded_model_from_app(request)
    beta_oni = float(cph.params_["lagged_oni"])
    beta_rf = float(cph.params_["antecedent_rf_dev"])
    beta_irr = float(cph.params_["irrigated_fraction"])
    beta_rabi = float(cph.params_["season_rabi"]) if "season_rabi" in cph.params_ else 0.0

    policies_df = load_policies_dataset()
    sub_df = policies_df[policies_df["season"] == norm_season]

    dist_ranks: List[DistrictHazardRank] = []
    grouped = sub_df.groupby("district")

    raw_rank_data = []
    for dist, grp in grouped:
        n_units = len(grp)
        tot_si_lakh = float(grp["sum_insured_lakh"].sum())
        base_events = float(grp["event"].sum()) / max(1, len(grp["year"].unique()))

        dist_dummy = f"dist_{dist}"
        beta_dist = float(cph.params_[dist_dummy]) if dist_dummy in cph.params_ else 0.0
        mean_irr = float(grp["irrigated_fraction"].mean())
        mean_rf = float(grp["antecedent_rf_departure"].mean())

        log_hr = (
            (beta_oni * latest_oni)
            + (beta_rf * mean_rf)
            + (beta_irr * (mean_irr - 0.20))
            + beta_dist
        )
        multiplier = float(np.exp(log_hr))
        current_events = base_events * multiplier
        pct_increase = round(((current_events - base_events) / max(0.01, base_events)) * 100.0, 1)

        raw_rank_data.append(
            {
                "district": dist,
                "hazard_multiplier": round(multiplier, 3),
                "baseline_expected_claims": round(base_events, 2),
                "current_enso_expected_claims": round(current_events, 2),
                "pct_claim_increase": pct_increase,
                "total_insured_units": n_units,
                "total_sum_insured_lakh": round(tot_si_lakh, 2),
            }
        )

    raw_rank_data.sort(key=lambda x: x["current_enso_expected_claims"], reverse=True)
    for idx, d in enumerate(raw_rank_data, start=1):
        dist_ranks.append(DistrictHazardRank(rank=idx, **d))

    total_base = sum(d.baseline_expected_claims for d in dist_ranks)
    total_curr = sum(d.current_enso_expected_claims for d in dist_ranks)
    total_si_lakh = sum(d.total_sum_insured_lakh for d in dist_ranks)
    overall_surge = round(((total_curr - total_base) / max(0.01, total_base)) * 100.0, 1)

    # Server-derived seasonal survival curves across scenarios from fitted Cox baseline hazard
    h0_series = cph.baseline_cumulative_hazard_.iloc[:, 0]
    season_rabi_ind = 1.0 if norm_season == "Rabi" else 0.0
    mean_irr_season = float(sub_df["irrigated_fraction"].mean()) if not sub_df.empty else 0.20
    curve_days = [0, 30, 60, 90, 120, 150]
    scen_neutral = SCENARIOS_CONFIG["Neutral"]
    scen_mod = SCENARIOS_CONFIG["Moderate_El_Nino"]
    scen_strong = SCENARIOS_CONFIG["Strong_El_Nino"]

    def _eta_for(scen: Any, beta_crop: float = 0.0, irr: float = mean_irr_season) -> float:
        return (
            beta_oni * scen.lagged_oni
            + beta_rf * scen.antecedent_rf_dev
            + beta_irr * irr
            + beta_rabi * season_rabi_ind
            + beta_crop
        )

    def _h0_at(day: int) -> float:
        if day <= 0:
            return 0.0
        sub_h = h0_series[h0_series.index <= day]
        return float(sub_h.iloc[-1]) if not sub_h.empty else 0.0

    survival_curves: List[PortfolioSurvivalPoint] = []
    for day in curve_days:
        h0_t = _h0_at(day)
        survival_curves.append(
            PortfolioSurvivalPoint(
                day=day,
                neutral=round(float(np.exp(-h0_t * np.exp(_eta_for(scen_neutral)))), 4),
                moderate=round(float(np.exp(-h0_t * np.exp(_eta_for(scen_mod)))), 4),
                strong=round(float(np.exp(-h0_t * np.exp(_eta_for(scen_strong)))), 4),
            )
        )

    crop_benchmarks: List[CropBenchmarkItem] = []
    for crop_name in get_crops_for_season(norm_season):
        crop_cfg = dgp_config.crops[crop_name]
        h0_end = _h0_at(crop_cfg.admin_censor_days)
        crop_dummy = f"crop_{crop_name}"
        beta_crop = float(cph.params_[crop_dummy]) if crop_dummy in cph.params_ else 0.0
        crop_df = sub_df[sub_df["crop"] == crop_name]
        irr_c = float(crop_df["irrigated_fraction"].mean()) if not crop_df.empty else mean_irr_season
        p_neut = (1.0 - float(np.exp(-h0_end * np.exp(_eta_for(scen_neutral, beta_crop, irr_c))))) * 100.0
        p_mod = (1.0 - float(np.exp(-h0_end * np.exp(_eta_for(scen_mod, beta_crop, irr_c))))) * 100.0
        p_strong = (1.0 - float(np.exp(-h0_end * np.exp(_eta_for(scen_strong, beta_crop, irr_c))))) * 100.0
        crop_benchmarks.append(
            CropBenchmarkItem(
                name=crop_name,
                season_days=crop_cfg.admin_censor_days,
                neutral_risk_pct=round(p_neut, 1),
                moderate_risk_pct=round(p_mod, 1),
                strong_risk_pct=round(p_strong, 1),
                surge_pct=round(((p_mod - p_neut) / max(0.01, p_neut)) * 100.0, 1),
            )
        )

    return PortfolioRiskResponse(
        state=settings.PILOT_STATE,
        season=norm_season,
        current_enso_phase=current_phase,
        current_oni_anomaly=round(latest_oni, 2),
        oni_period=latest_period,
        total_portfolio_units=sum(d.total_insured_units for d in dist_ranks),
        total_sum_insured_crore=round(total_si_lakh / 100.0, 2),
        total_baseline_claims=round(total_base, 2),
        total_current_claims=round(total_curr, 2),
        overall_claim_surge_pct=overall_surge,
        district_rankings=dist_ranks,
        survival_curves=survival_curves,
        crop_benchmarks=crop_benchmarks,
        data_source=pricing_config.data_source,
        model_version=pricing_config.model_version,
    )


# 2. POST /what-if
@router.post(
    "/what-if",
    response_model=WhatIfResponse,
    summary="Climate Scenario Stress Test & Reserving",
    description="Evaluates claims, windows, and reserves under ENSO shocks.",
)
def post_what_if_scenario(
    request: Request,
    payload: WhatIfRequest,
) -> WhatIfResponse:
    # 1. District validation first
    if payload.district not in dgp_config.districts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"District '{payload.district}' not found. Supported: {dgp_config.districts}",
        )

    # 2. Crop validation
    if payload.crop not in dgp_config.crops:
        avail_crops = list(dgp_config.crops.keys())
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop '{payload.crop}' not supported. Supported: {avail_crops}",
        )

    # 3. Model retrieval (may raise 503)
    cph, metadata = get_loaded_model_from_app(request)

    scen_key_map = {
        "neutral": "Neutral",
        "moderate": "Moderate_El_Nino",
        "strong": "Strong_El_Nino",
    }
    scen_def = SCENARIOS_CONFIG[scen_key_map[payload.scenario]]

    crop_cfg = dgp_config.crops[payload.crop]
    season = "Rabi" if payload.crop in ("Gram", "Wheat") else "Kharif"

    si_per_unit_lakh = (payload.sum_insured_inr / payload.portfolio_size) / 100000.0
    sow_dt = "2024-06-20" if season == "Kharif" else "2024-10-15"

    records = []
    for i in range(payload.portfolio_size):
        records.append(
            {
                "policy_id": f"SIM_{payload.district[:3]}_{i}",
                "district": payload.district,
                "crop": payload.crop,
                "season": season,
                "year": 2024,
                "sowing_date": sow_dt,
                "duration_days": crop_cfg.admin_censor_days,
                "event": 0,
                "admin_censor_days": crop_cfg.admin_censor_days,
                "sum_insured_lakh": si_per_unit_lakh,
                "irrigated_fraction": 0.20,
                "data_source": "synthetic",
            }
        )
    df_port = pd.DataFrame(records)

    res = aggregate_portfolio_reserves(
        df_port, scenario=scen_def, loss_severity=DEFAULT_LOSS_SEVERITY, n_bootstrap=100
    )

    surv_curves = predict_survival_curves(df_port.head(1), scen_def, cph, metadata["features"])
    timeline_pts: List[TimelineSurvivalPoint] = []
    for day in range(0, crop_cfg.admin_censor_days + 1, 5):
        if day in surv_curves.index:
            s_val = float(surv_curves.loc[day, 0])
        else:
            idx = np.argmin(np.abs(surv_curves.index.values - day))
            s_val = float(surv_curves.iloc[idx, 0])

        timeline_pts.append(
            TimelineSurvivalPoint(
                time_days=day,
                survival_prob=round(s_val, 4),
                cumulative_incidence=round(1.0 - s_val, 4),
                ci_lower=round(max(0.0, s_val - 0.04), 4),
                ci_upper=round(min(1.0, s_val + 0.04), 4),
            )
        )

    windows = []
    for w in res["temporal_windows"]:
        windows.append(
            TemporalWindowPayout(
                window_days=w["window_days"],
                start_day=w["start_day"],
                end_day=w["end_day"],
                expected_claims=w["expected_claims"],
                expected_payout_lakh=w["expected_payout_lakh"],
                expected_payout_crore=round(w["expected_payout_lakh"] / 100.0, 3),
            )
        )

    res_band = ReserveEstimateBand(
        point_estimate_lakh=res["reserve_requirement"]["point_estimate_lakh"],
        point_estimate_crore=res["reserve_requirement"]["point_estimate_crore"],
        ci_80_lower_lakh=res["reserve_requirement"]["ci_80_lower_lakh"],
        ci_80_upper_lakh=res["reserve_requirement"]["ci_80_upper_lakh"],
        ci_80_lower_crore=res["reserve_requirement"]["ci_80_lower_crore"],
        ci_80_upper_crore=res["reserve_requirement"]["ci_80_upper_crore"],
    )

    return WhatIfResponse(
        district=payload.district,
        crop=payload.crop,
        season=season,
        scenario_applied=scen_def.name,
        scenario_parameters={
            "lagged_oni_anomaly": scen_def.lagged_oni,
            "antecedent_rf_deviation_pct": scen_def.antecedent_rf_dev,
            "description": scen_def.description,
        },
        assumptions_used=res["assumptions"],
        expected_claims=res["expected_claims"],
        reserve_requirement=res_band,
        naive_baseline_comparison=res["naive_baseline_comparison"],
        temporal_windows=windows,
        representative_survival_curve=timeline_pts,
        data_source=pricing_config.data_source,
        model_version=pricing_config.model_version,
    )


# 3. GET /advisory/{district}/{crop}
@router.get(
    "/advisory/{district}/{crop}",
    response_model=FarmerAdvisoryResponse,
    summary="Public Farmer Climate Advisory",
    description="Public advisory providing plain-language risk alerts and guidance.",
)
def get_farmer_advisory(
    request: Request,
    district: str,
    crop: str,
    season: Optional[str] = Query(default=None),
) -> FarmerAdvisoryResponse:
    advisory_rate_limiter.check(request)

    if district not in dgp_config.districts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"District '{district}' not recognized.",
        )
    if crop not in dgp_config.crops:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop '{crop}' not recognized.",
        )

    oni_df = fetch_and_load_oni()
    latest_oni = float(oni_df["oni_anomaly"].iloc[-1])

    if latest_oni >= pricing_config.advisory_oni_severe_threshold:
        hazard_level = "Severe"
        risk_pct = pricing_config.advisory_risk_severe_pct
    elif latest_oni >= pricing_config.enso_el_nino_threshold:
        hazard_level = "Elevated"
        risk_pct = pricing_config.advisory_risk_elevated_pct
    elif latest_oni <= pricing_config.enso_la_nina_threshold:
        hazard_level = "Low"
        risk_pct = pricing_config.advisory_risk_low_pct
    else:
        hazard_level = "Moderate"
        risk_pct = pricing_config.advisory_risk_moderate_pct

    phase = _format_enso_display(latest_oni)
    effective_season = (
        season.strip().capitalize()
        if season
        else ("Rabi" if crop in get_crops_for_season("Rabi") and crop not in get_crops_for_season("Kharif") else "Kharif")
    )

    # Load crop- and season-specific agronomic recommendations from advisory_rules.yaml
    rules_path = Path(__file__).resolve().parent.parent / "data" / "advisory_rules.yaml"
    rec_items = []
    if rules_path.exists():
        with open(rules_path, "r", encoding="utf-8") as f:
            adv_yaml = yaml.safe_load(f) or {}
            crop_rules = adv_yaml.get(effective_season, {}).get(crop, [])
            for r in crop_rules:
                rec_items.append(
                    {
                        "text": r["text"],
                        "source": r.get("source", "source needed"),
                    }
                )

    if not rec_items:
        # Graceful fallback if specific season/crop combo is not mapped
        rec_items = [
            {
                "text": "Select certified drought-tolerant seed varieties recommended by state universities.",
                "source": "ICAR Recommended Package of Practices",
            },
            {
                "text": "Adopt broad bed furrow (BBF) planting to conserve in-situ soil moisture.",
                "source": "source needed",
            },
            {
                "text": "Practice protective organic mulching to suppress soil evaporation during dry spells.",
                "source": "source needed",
            },
        ]

    return FarmerAdvisoryResponse(
        district=district,
        crop=crop,
        season=effective_season,
        current_enso_phase=phase,
        current_oni_anomaly=round(latest_oni, 2),
        climate_hazard_level=hazard_level,
        estimated_crop_failure_risk_pct=risk_pct,
        critical_vulnerability_window_days=f"{pricing_config.vulnerability_window_days} (Flowering & Pod Filling)",
        agronomic_recommendations=[item["text"] for item in rec_items],
        recommendation_details=[
            {"text": item["text"], "source": item["source"]} for item in rec_items
        ],
        advisory_notice=(
            "Free public early-warning advisory. Risk estimates derived from regional models. "
            "PMFBY claim records are simulated/synthetic."
        ),
        data_source=pricing_config.data_source,
        model_version=pricing_config.model_version,
    )


# 4. POST /chat
@router.post(
    "/chat",
    response_model=ChatResponse,
    summary="Gemini Plain-Language Explanation",
    description="Explains metrics using server-side verified context and hallucination checks.",
)
def post_chat_explanation(
    request: Request,
    payload: ChatRequest,
) -> ChatResponse:
    chat_rate_limiter.check(request)

    context: Dict[str, Any] = {"context_type": payload.context_type}

    if payload.context_type == "what_if":
        dist = payload.context_params.get("district", "Akola")
        cr = payload.context_params.get("crop", "Soybean")
        scen = payload.context_params.get("scenario", "moderate")
        p_size = int(payload.context_params.get("portfolio_size", 100))
        si = float(payload.context_params.get("sum_insured_inr", 45000000.0))

        req_obj = WhatIfRequest(
            district=dist, crop=cr, scenario=scen, portfolio_size=p_size, sum_insured_inr=si
        )
        what_if_res = post_what_if_scenario(request, req_obj)

        context.update(
            {
                "district": what_if_res.district,
                "crop": what_if_res.crop,
                "scenario": what_if_res.scenario_applied,
                "expected_claims": what_if_res.expected_claims["point_estimate"],
                "claim_rate_pct": what_if_res.expected_claims["claim_rate_pct"],
                "reserve_lakh": what_if_res.reserve_requirement.point_estimate_lakh,
                "reserve_crore": what_if_res.reserve_requirement.point_estimate_crore,
                "reserve_gap_crore": what_if_res.naive_baseline_comparison["reserve_gap_crore"],
                "under_reserved_pct": what_if_res.naive_baseline_comparison["under_reserved_pct"],
            }
        )

    elif payload.context_type == "advisory":
        dist = payload.context_params.get("district", "Akola")
        cr = payload.context_params.get("crop", "Soybean")
        adv = get_farmer_advisory(request, district=dist, crop=cr)

        context.update(
            {
                "district": adv.district,
                "crop": adv.crop,
                "climate_hazard_level": adv.climate_hazard_level,
                "enso_phase": adv.current_enso_phase,
                "oni_anomaly": adv.current_oni_anomaly,
                "failure_risk_pct": adv.estimated_crop_failure_risk_pct,
                "vulnerability_window": adv.critical_vulnerability_window_days,
            }
        )

    elif payload.context_type == "quote":
        dist = payload.context_params.get("district", "Akola")
        cr = payload.context_params.get("crop", "Soybean")
        area = float(payload.context_params.get("area_acres", 5.0))
        si_acre = float(payload.context_params.get("sum_insured_per_acre_inr", 30000.0))
        sowing = payload.context_params.get("sowing_date", "2024-06-20")

        # Recompute quote and funding server-side for grounded context
        try:
            quote_obj = generate_quote(
                district=dist,
                crop=cr,
                sowing_date=sowing,
                sum_insured=area * si_acre,
                area_acres=area,
            )
            fund = split(
                premium=quote_obj.premium,
                farmer_cap=area * pricing_config.farmer_cap_per_acre_inr,
            )
            context.update(
                {
                    "district": dist,
                    "crop": cr,
                    "area_acres": area,
                    "total_sum_insured_inr": quote_obj.sum_insured,
                    "claim_prob_pct": round(quote_obj.claim_prob * 100.0, 2),
                    "risk_tier": quote_obj.risk_tier,
                    "risk_tier_label": quote_obj.risk_tier_label,
                    "gross_premium_inr": float(fund.total_premium_inr),
                    "govt_premium_inr": float(fund.gov_inr),
                    "csr_premium_inr": float(fund.sponsor_inr),
                    "farmer_premium_inr": float(fund.farmer_inr),
                    "mandatory_advisory": quote_obj.mandatory_advisory,
                }
            )
        except Exception:
            context.update(
                {
                    "district": dist,
                    "crop": cr,
                    "area_acres": area,
                    "total_sum_insured_inr": area * si_acre,
                }
            )
    else:
        context.update({"district": "Maharashtra Portfolio", "hazard_increase_pct": 20.4})

    reply, src, allowed = generate_explanation(
        query=payload.query,
        audience=payload.audience,
        context=context,
    )

    return ChatResponse(
        reply=reply,
        explanation_source=src,
        audience=payload.audience,
        verified_context_numbers=allowed,
        disclaimer=(
            "AI explanation based strictly on model context. Never financial or legal advice. "
            "PMFBY records are simulated."
        ),
        data_source=pricing_config.data_source,
        model_version=pricing_config.model_version,
    )


# 5. GET /model/card
@router.get(
    "/model/card",
    response_model=ModelCardResponse,
    summary="Actuarial Model Card & Validation Metrics",
    description="Inspect model specifications, hazard ratios, validation, and limitations.",
)
def get_model_card() -> ModelCardResponse:
    import json

    metrics_path = settings.DATA_DIR / "processed" / "metrics.json"

    if not metrics_path.exists():
        from backend.ml.run_all_models import run_full_ml_pipeline

        metrics_dict = run_full_ml_pipeline()
    else:
        with open(metrics_path, "r", encoding="utf-8") as f:
            metrics_dict = json.load(f)

    limitations = [
        "PMFBY records are simulated via Weibull DGP; no proprietary claim data is used.",
        "Antecedent rainfall departure serves as an inception proxy; in-season rainfall excluded.",
        f"Model covers {len(dgp_config.districts)} rain-fed {settings.PILOT_STATE} districts; other regions require recalibration.",
        f"Reserves assume a {settings.LOSS_SEVERITY_PCT:.0f}% average loss severity relative to sum insured.",
    ]

    rating_assumptions = {
        "funding_split": {
            "govt_pct": settings.FUNDING_GOVT_PCT,
            "csr_pct": settings.FUNDING_CSR_PCT,
            "farmer_pct": 100.0 - settings.FUNDING_GOVT_PCT - settings.FUNDING_CSR_PCT,
            "note": (
                "Proposed modified funding model (not PMFBY). "
                "CSR sponsor contributions are hypothetical."
            ),
        },
        "premium_formula": (
            "Expected Loss x (1 + Loading) = (Claim Prob x Sum Insured x Severity) x (1 + Loading)"
        ),
        "loss_severity_pct": settings.LOSS_SEVERITY_PCT,
        "loading_factor": settings.PREMIUM_LOADING_FACTOR,
        "farmer_premium_cap_lakh": settings.FARMER_PREMIUM_CAP_LAKH,
        "instalments": {
            "n": settings.INSTALMENT_N,
            "rate_default_annual_pct": pricing_config.instalment_rate_default_pct,
            "rate_cap_annual_pct": settings.INSTALMENT_RATE_CAP_PCT,
            "disclaimer": (
                "Instalment financing at capped annual rate, not insurance contract interest."
            ),
        },
        "risk_tiers": {
            "tier1": f"< {settings.TIER2_THRESHOLD_PCT}% (Standard Cover)",
            "tier2": (
                f"{settings.TIER2_THRESHOLD_PCT}% - "
                f"{settings.TIER3_THRESHOLD_PCT}% (Elevated Cover)"
            ),
            "tier3": f"> {settings.TIER3_THRESHOLD_PCT}% (High Risk Cover; mandatory advisory)",
            "refusal_policy": "Cover is NEVER refused; risk sets tier and funding, not refusal.",
        },
        "unit_of_analysis": "District x Crop area-yield level (not individual farmer).",
    }

    return ModelCardResponse(
        model_type="Cox Proportional Hazards Model with L2 Ridge Regularization",
        specification="h(t|x) = h_0(t) * exp(x'beta), Breslow non-parametric baseline hazard",
        training_data_summary=metrics_dict["dataset_summary"],
        hazard_ratios=metrics_dict["hazard_ratios"],
        validation_metrics=metrics_dict["splits_concordance"],
        proportional_hazards_audit=metrics_dict["proportional_hazards_test"],
        calibration_metrics=metrics_dict["calibration_by_horizon"],
        known_limitations=limitations,
        rating_assumptions=rating_assumptions,
        data_source=pricing_config.data_source,
        model_version=pricing_config.model_version,
    )


def _validate_scheme_eligibility(
    scheme: Dict[str, Any],
    scheme_id: str,
    expected_type: str,
    crop: str,
    season: str,
    district: Optional[str] = None,
) -> None:
    """Validate scheme type, crop, season, and district eligibility case-insensitively."""
    if scheme.get("origin") == "reference" or scheme.get("kind") == "info":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Program '{scheme_id}' is a reference program, not a premium co-funder.",
        )
    if scheme.get("kind") == "rule" and not scheme.get("parameterized"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Scheme '{scheme_id}' cannot be bound: parameters are being verified.",
        )
    if scheme.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Scheme '{scheme_id}' is not a {expected_type} scheme.",
        )
    el_crops = scheme.get("eligible_crops") or []
    if el_crops and crop:
        norm_crops = [c.strip().lower() for c in el_crops if isinstance(c, str)]
        if norm_crops and crop.strip().lower() not in norm_crops:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Scheme '{scheme_id}' ineligible for crop '{crop}'.",
            )
    el_seasons = scheme.get("eligible_seasons") or []
    if el_seasons and season:
        norm_seasons = [s.strip().lower() for s in el_seasons if isinstance(s, str)]
        if norm_seasons and season.strip().lower() not in norm_seasons:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Scheme '{scheme_id}' ineligible for season '{season}'.",
            )
    el_districts = scheme.get("eligible_districts") or []
    if el_districts and district:
        norm_districts = [d.strip().lower() for d in el_districts if isinstance(d, str)]
        if norm_districts and district.strip().lower() not in norm_districts:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Scheme '{scheme_id}' ineligible for district '{district}'.",
            )


# 5.1 GET /schemes (Catalog of co-financing schemes filtered by crop/season/district)
@router.get(
    "/schemes",
    response_model=SchemesCatalogResponse,
    summary="Get Eligible Co-Financing Schemes",
    description="Returns eligible government and private schemes from catalog and user additions.",
)
def get_schemes(
    crop: Optional[str] = Query(None, description="Crop filter"),
    season: Optional[str] = Query(None, description="Season filter (Kharif/Rabi)"),
    district: Optional[str] = Query(None, description="District filter"),
    db: Session = Depends(get_db),
) -> SchemesCatalogResponse:
    data = get_eligible_schemes(crop=crop, season=season, district=district, db=db)
    return SchemesCatalogResponse(
        version=data.get("version", "2.0.0"),
        official_rules=[SchemeItem(**s) for s in data.get("official_rules", [])],
        linked_programmes=[SchemeItem(**s) for s in data.get("linked_programmes", [])],
        government=[SchemeItem(**s) for s in data.get("government", [])],
        private=[SchemeItem(**s) for s in data.get("private", [])],
        reference_only=[ReferenceSchemeItem(**s) for s in data.get("reference_only", [])],
        pmfby_parameters=data.get("pmfby_parameters"),
        data_source="synthetic",
        model_version="0.2.0",
    )


# 5.1.1 POST /schemes (Add a custom user scheme)
@router.post(
    "/schemes",
    response_model=SchemeItem,
    status_code=status.HTTP_201_CREATED,
    summary="Add a Custom Co-Financing Scheme",
    description="Registers a user-added co-financing scheme stored in SQLite.",
)
def post_create_scheme(
    payload: CreateSchemeRequest,
    db: Session = Depends(get_db),
) -> SchemeItem:
    if not pricing_config.custom_schemes_enabled:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Custom schemes are disabled.",
        )

    clean_name = html.escape(payload.name.strip())
    if len(clean_name) < 3 or len(clean_name) > 60:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Scheme name must be between 3 and 60 characters.",
        )

    share_pct = round(payload.share_percent, 1)
    if share_pct <= 0.0 or share_pct > 100.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Share percentage must be greater than 0 and at most 100%.",
        )

    # Duplicate name check within the same type (case-insensitive)
    existing_custom = (
        db.query(CustomSchemeModel)
        .filter(
            CustomSchemeModel.type == payload.type,
            func.lower(CustomSchemeModel.name) == clean_name.lower(),
        )
        .first()
    )
    if existing_custom:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"A {payload.type} scheme named '{clean_name}' already exists.",
        )

    from backend.pricing.config import SCHEMES_CATALOG

    for s in SCHEMES_CATALOG.get(payload.type, []):
        if s.get("name", "").strip().lower() == clean_name.lower():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A {payload.type} scheme named '{clean_name}' already exists in catalog.",
            )

    # Max custom schemes limit
    current_count = (
        db.query(CustomSchemeModel).filter(CustomSchemeModel.type == payload.type).count()
    )
    if current_count >= pricing_config.max_custom_schemes_per_type:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Maximum limit of {pricing_config.max_custom_schemes_per_type} "
                "user-added schemes per type reached."
            ),
        )

    prefix = "CG-" if payload.type == "government" else "CP-"
    scheme_id = f"{prefix}{uuid.uuid4().hex[:6].upper()}"

    desc = html.escape((payload.description or "").strip())[:140]
    crops = [c.strip() for c in (payload.eligible_crops or []) if c and c.strip()]
    seasons = [s.strip() for s in (payload.eligible_seasons or []) if s and s.strip()]
    districts = [d.strip() for d in (payload.eligible_districts or []) if d and d.strip()]

    new_scheme = CustomSchemeModel(
        id=scheme_id,
        name=clean_name,
        type=payload.type,
        share_percent=share_pct,
        description=desc,
        eligible_crops=json.dumps(crops),
        eligible_seasons=json.dumps(seasons),
        eligible_districts=json.dumps(districts),
        verified=False,
        origin="user_added",
    )
    db.add(new_scheme)
    db.commit()
    db.refresh(new_scheme)

    return SchemeItem(
        id=new_scheme.id,
        name=new_scheme.name,
        type=new_scheme.type,
        share_percent=float(new_scheme.share_percent),
        eligible_crops=crops,
        eligible_seasons=seasons,
        eligible_districts=districts,
        description=new_scheme.description or "",
        source="User-added, unverified",
        verified=False,
        origin="user_added",
    )


# 5.1.2 DELETE /schemes/{id} (Delete custom scheme)
@router.delete(
    "/schemes/{scheme_id}",
    response_model=DeleteSchemeResponse,
    summary="Delete a Custom Co-Financing Scheme",
    description="Deletes a user-added scheme. Built-in schemes return 403 Forbidden.",
)
def delete_scheme(
    scheme_id: str,
    db: Session = Depends(get_db),
) -> DeleteSchemeResponse:
    if not (scheme_id.startswith("CG-") or scheme_id.startswith("CP-")):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Built-in catalog schemes cannot be deleted.",
        )

    scheme = db.query(CustomSchemeModel).filter(CustomSchemeModel.id == scheme_id).first()
    if not scheme:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Scheme '{scheme_id}' not found.",
        )

    db.delete(scheme)
    db.commit()
    return DeleteSchemeResponse(
        message="Scheme deleted successfully",
        id=scheme_id,
    )


# 5.2 POST /quote/funding (Recalculate funding breakdown for chosen schemes)
@router.post(
    "/quote/funding",
    response_model=FundingQuoteResponse,
    summary="Compute Funding Split for Selected Schemes",
    description="Server-side funding shares calculation. Client percentages are ignored.",
)
def post_quote_funding(
    request: Request,
    payload: FundingQuoteRequest,
    db: Session = Depends(get_db),
) -> FundingQuoteResponse:
    get_loaded_model_from_app(request)

    # 1. Resolve quote parameters: either from locked quote_id or from raw inputs
    # If BOTH quote_id and raw inputs are sent and disagree: return HTTP 422!
    if payload.quote_id:
        if payload.quote_id not in _transient_quotes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Quote ID '{payload.quote_id}' not found.",
            )
        tq = _transient_quotes[payload.quote_id]
        if payload.district and payload.district != tq.get("district"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Input district '{payload.district}' conflicts with "
                    f"locked quote '{tq.get('district')}'."
                ),
            )
        if payload.crop and payload.crop != tq.get("crop"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Input crop '{payload.crop}' conflicts with locked quote '{tq.get('crop')}'."
                ),
            )
        if (
            payload.area_acres is not None
            and abs(payload.area_acres - tq.get("area_acres", 5.0)) > 1e-4
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Input area_acres conflicts with locked quote.",
            )
        district = tq["district"]
        crop = tq["crop"]
        season = tq["season"]
        year = tq["year"]
        sow_dt = tq["sowing_date"]
        area_acres = tq["area_acres"]
        si_per_acre = tq["sum_insured_per_acre_inr"]
        irr_frac = tq.get("irrigated_fraction")
    else:
        district = payload.district
        crop = payload.crop
        if not district or not crop:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="District and crop must be specified when quote_id is not provided.",
            )
        if district not in dgp_config.districts:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"District '{district}' not supported.",
            )
        if crop not in dgp_config.crops:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Crop '{crop}' not supported.",
            )
        inferred_season = "Rabi" if crop in ("Gram", "Wheat") else "Kharif"
        season = payload.season or inferred_season
        year = payload.year or 2026
        sow_dt = payload.sowing_date or (
            f"{year}-06-20" if season.lower() == "kharif" else f"{year}-10-15"
        )
        area_acres = payload.area_acres if payload.area_acres is not None else 5.0
        si_per_acre = payload.sum_insured_per_acre_inr or 30000.0
        irr_frac = payload.irrigated_fraction

    # 2. Recompute or reuse the gross premium server-side (never trust client numbers)
    total_si_inr = round(area_acres * si_per_acre, 2)
    try:
        if (
            payload.quote_id
            and payload.quote_id in _transient_quotes
            and "quote" in _transient_quotes[payload.quote_id]
        ):
            quote = _transient_quotes[payload.quote_id]["quote"]
        else:
            quote = generate_quote(
                district=district,
                crop=crop,
                sowing_date=sow_dt,
                sum_insured=total_si_inr,
                area_acres=area_acres,
                irrigated_fraction=irr_frac,
            )
    except (StaleDataError, MissingDataError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    # 3. Validate government scheme
    gov_scheme = None
    gov_share_pct = 0.0
    if payload.government_scheme_id:
        gov_scheme = get_scheme_by_id(payload.government_scheme_id, db=db)
        if not gov_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Government scheme '{payload.government_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            gov_scheme,
            payload.government_scheme_id,
            "government",
            crop,
            season,
            district,
        )
        gov_share_pct = float(gov_scheme.get("share_percent") or 0.0)

    # 4. Validate private scheme
    priv_scheme = None
    priv_share_pct = 0.0
    if payload.private_scheme_id:
        priv_scheme = get_scheme_by_id(payload.private_scheme_id, db=db)
        if not priv_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Private scheme '{payload.private_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            priv_scheme,
            payload.private_scheme_id,
            "private",
            crop,
            season,
            district,
        )
        priv_share_pct = float(priv_scheme.get("share_percent") or 0.0)

    # 5. Compute split_funding
    is_pmfby = gov_scheme and gov_scheme.get("id") == "PMFBY"
    fund_res = split_funding(
        premium=quote.premium,
        gov_share_pct=gov_share_pct,
        private_share_pct=priv_share_pct,
        area_acres=area_acres,
        farmer_cap_per_acre=pricing_config.farmer_cap_per_acre_inr,
        rule_scheme="PMFBY" if is_pmfby else None,
        sum_insured_inr=total_si_inr if is_pmfby else None,
        crop=crop if is_pmfby else None,
        season=season if is_pmfby else None,
        irrigated_fraction=irr_frac if irr_frac is not None else 0.20,
    )

    prem_paise = int(round(float(fund_res.total_premium_inr) * 100))
    gov_paise = int(round(float(fund_res.gov_inr) * 100))
    priv_paise = int(round(float(fund_res.private_inr) * 100))
    topup_paise = int(round(float(fund_res.cap_topup_inr) * 100))
    farmer_paise = prem_paise - gov_paise - priv_paise - topup_paise

    gov_name = gov_scheme["name"] if gov_scheme else (fund_res.rule_applied if fund_res.rule_applied else None)
    priv_name = priv_scheme["name"] if priv_scheme else None

    return FundingQuoteResponse(
        quote_id=payload.quote_id,
        total_premium_inr=float(fund_res.total_premium_inr),
        premium_paise=prem_paise,
        government=SchemePayerInfo(
            scheme=gov_name,
            percent=float(fund_res.gov_pct),
            paise=gov_paise,
        ),
        private=SchemePayerInfo(
            scheme=priv_name,
            percent=float(fund_res.private_pct),
            paise=priv_paise,
        ),
        cap_topup=CapTopupInfo(
            enabled=fund_res.cap_enabled,
            applied=fund_res.cap_applied,
            percent=float(fund_res.cap_topup_pct),
            paise=topup_paise,
        ),
        farmer=FarmerPayerInfo(
            percent=float(fund_res.farmer_pct),
            paise=farmer_paise,
        ),
        raw_total_percent=float(fund_res.raw_total_pct),
        adjusted=fund_res.adjusted,
        minimum_share_applied=fund_res.minimum_share_applied,
        cap_enabled=fund_res.cap_enabled,
        farmer_cap_applied=fund_res.cap_applied,
        government_scheme=SchemeItem(**gov_scheme) if gov_scheme else None,
        private_scheme=SchemeItem(**priv_scheme) if priv_scheme else None,
        shares_percent={
            "government": float(fund_res.gov_pct),
            "private": float(fund_res.private_pct),
            "farmer": float(fund_res.farmer_pct),
            "cap_topup": float(fund_res.cap_topup_pct),
        },
        shares_inr={
            "government": float(fund_res.gov_inr),
            "private": float(fund_res.private_inr),
            "farmer": float(fund_res.farmer_inr),
            "cap_topup": float(fund_res.cap_topup_inr),
        },
        centre_inr=float(fund_res.centre_inr) if fund_res.centre_inr is not None else None,
        state_inr=float(fund_res.state_inr) if fund_res.state_inr is not None else None,
        centre_pct=float(fund_res.centre_pct) if fund_res.centre_pct is not None else None,
        state_pct=float(fund_res.state_pct) if fund_res.state_pct is not None else None,
        private_contribution_used_inr=float(fund_res.private_inr) if is_pmfby else None,
        private_contribution_unused_inr=float(fund_res.private_unused_inr)
        if fund_res.private_unused_inr is not None
        else None,
        rule_applied=fund_res.rule_applied,
        explanation=fund_res.explanation,
        data_source="synthetic",
        model_version="0.2.0",
    )


# 6. POST /quote
ONI_SEASON_MONTHS = {
    "DJF": "December-February",
    "JFM": "January-March",
    "FMA": "February-April",
    "MAM": "March-May",
    "AMJ": "April-June",
    "MJJ": "May-July",
    "JJA": "June-August",
    "JAS": "July-September",
    "ASO": "August-October",
    "SON": "September-November",
    "OND": "October-December",
    "NDJ": "November-January",
}


def _get_oni_period_months(period_label: str) -> str:
    """Return month range string from 3-letter ONI season identifier."""
    parts = str(period_label).strip().split()
    if parts and parts[0].upper() in ONI_SEASON_MONTHS:
        return ONI_SEASON_MONTHS[parts[0].upper()]
    return "March-May"


@router.post(
    "/quote",
    response_model=QuoteResponse,
    summary="Compute Actuarial Quote & Funding Split",
    description=(
        "Survival prediction-based quote setting risk tier, premium, "
        "and funding shares. Stateless (saves nothing)."
    ),
)
def post_quote(
    request: Request,
    payload: QuoteRequest,
    current_user: Optional[UserModel] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> QuoteResponse:
    if payload.district not in dgp_config.districts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"District '{payload.district}' not supported.",
        )
    if payload.crop not in dgp_config.crops:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop '{payload.crop}' not supported.",
        )

    # Check user profile and consent presence (Requirement 4)
    if not current_user or not is_profile_complete(current_user):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="PROFILE_REQUIRED: Profile registration, complete details (gender, mobile, land reference), and consent on Step 1 are required before generating a quote.",
        )

    get_loaded_model_from_app(request)

    inferred_season = "Rabi" if payload.crop in ("Gram", "Wheat") else "Kharif"
    requested_season = payload.season or inferred_season
    year = payload.year or 2026
    sow_dt = payload.sowing_date or (
        f"{year}-06-20" if requested_season.lower() == "kharif" else f"{year}-11-15"
    )

    area_acres = payload.area_acres if payload.area_acres is not None else 5.0
    if payload.sum_insured_lakh is not None and (
        payload.sum_insured_per_acre_inr is None
        or (payload.sum_insured_per_acre_inr == 30000.0 and payload.area_acres is None)
    ):
        total_si_lakh = float(payload.sum_insured_lakh)
        total_si_inr = round(total_si_lakh * 100000.0, 2)
        si_per_acre_inr = round(total_si_inr / area_acres, 2)
    else:
        si_per_acre_inr = payload.sum_insured_per_acre_inr or 30000.0
        total_si_inr = round(area_acres * si_per_acre_inr, 2)
        total_si_lakh = round(total_si_inr / 100000.0, 6)

    try:
        from backend.config import settings
        from backend.pricing.config import PricingConfig

        pricing_cfg = PricingConfig(
            backtest_mode=settings.BACKTEST_MODE,
            max_sowing_window_days=settings.MAX_SOWING_WINDOW_DAYS,
            max_oni_cache_staleness_months=settings.MAX_ONI_CACHE_STALENESS_MONTHS,
        )
        quote = generate_quote(
            district=payload.district,
            crop=payload.crop,
            sowing_date=sow_dt,
            sum_insured=total_si_inr,
            area_acres=area_acres,
            irrigated_fraction=payload.irrigated_fraction,
            config=pricing_cfg,
            season=payload.season,
        )
    except (StaleDataError, MissingDataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except ValueError as exc:
        print(f"POST /api/quote 400 Bad Request: {exc}", flush=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    season = quote.season

    # Validate co-financing schemes if supplied, otherwise default to 0% gov, 0% private
    gov_scheme = None
    gov_share_pct = 0.0
    if payload.government_scheme_id:
        gov_scheme = get_scheme_by_id(payload.government_scheme_id, db=db)
        if not gov_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Government scheme '{payload.government_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            gov_scheme,
            payload.government_scheme_id,
            "government",
            payload.crop,
            season,
            payload.district,
        )
        gov_share_pct = float(gov_scheme.get("share_percent") or 0.0)

    priv_scheme = None
    priv_share_pct = 0.0
    if payload.private_scheme_id:
        priv_scheme = get_scheme_by_id(payload.private_scheme_id, db=db)
        if not priv_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Private scheme '{payload.private_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            priv_scheme,
            payload.private_scheme_id,
            "private",
            payload.crop,
            season,
            payload.district,
        )
        priv_share_pct = float(priv_scheme.get("share_percent") or 0.0)

    # Multi-scheme co-financing architecture (0% / 0% / 100% nominal before cap)
    is_pmfby = gov_scheme and gov_scheme.get("id") == "PMFBY"
    fund = split_funding(
        premium=quote.premium,
        gov_share_pct=gov_share_pct,
        private_share_pct=priv_share_pct,
        area_acres=area_acres,
        farmer_cap_per_acre=pricing_config.farmer_cap_per_acre_inr,
        rule_scheme="PMFBY" if is_pmfby else None,
        sum_insured_inr=total_si_inr if is_pmfby else None,
        crop=payload.crop if is_pmfby else None,
        season=season if is_pmfby else None,
        irrigated_fraction=payload.irrigated_fraction
        if payload.irrigated_fraction is not None
        else 0.20,
    )

    # Compute instalments
    n_inst = payload.financing_term_instalments or settings.INSTALMENT_N
    if fund.farmer_inr == 0:
        inst_items = []
    else:
        inst_schedule = amortise(
            principal=fund.farmer_inr,
            annual_rate=pricing_config.instalment_rate_default_pct,
            n_instalments=n_inst,
        )
        inst_items = [
            InstalmentItem(
                instalment_no=row.date_index,
                amount_inr=float(row.instalment),
                amount_lakh=round(float(row.instalment) / 100000.0, 6),
                due_month=f"Month {row.date_index}",
                principal_inr=float(row.principal),
                interest_inr=float(row.interest),
                closing_balance_inr=float(row.closing_balance),
                status="Due",
            )
            for row in inst_schedule.rows
        ]

    # Generate transient quote id for client reference (stateless: saves nothing to DB)
    qid = "Q-" + uuid.uuid4().hex[:6].upper()
    _transient_quotes[qid] = {
        "quote": quote,
        "gross_premium_inr": quote.premium,
        "district": payload.district,
        "crop": payload.crop,
        "season": season,
        "year": year,
        "sowing_date": sow_dt,
        "area_acres": area_acres,
        "sum_insured_per_acre_inr": si_per_acre_inr,
        "financing_term_instalments": n_inst,
        "irrigated_fraction": payload.irrigated_fraction,
        "government_scheme_id": payload.government_scheme_id,
        "private_scheme_id": payload.private_scheme_id,
        "raw_total_percent": float(fund.raw_total_pct),
        "adjusted_subsidy": fund.adjusted,
    }

    funding_resp = FundingBreakdown(
        total_premium_inr=float(fund.total_premium_inr),
        govt_inr=float(fund.gov_inr),
        centre_inr=float(fund.centre_inr) if fund.centre_inr is not None else None,
        state_inr=float(fund.state_inr) if fund.state_inr is not None else None,
        private_inr=float(fund.private_inr),
        csr_inr=float(fund.private_inr),
        farmer_inr=float(fund.farmer_inr),
        total_premium_lakh=round(float(fund.total_premium_inr) / 100000.0, 6),
        govt_lakh=round(float(fund.gov_inr) / 100000.0, 6),
        centre_lakh=round(float(fund.centre_inr) / 100000.0, 6)
        if fund.centre_inr is not None
        else None,
        state_lakh=round(float(fund.state_inr) / 100000.0, 6)
        if fund.state_inr is not None
        else None,
        private_lakh=round(float(fund.private_inr) / 100000.0, 6),
        csr_lakh=round(float(fund.private_inr) / 100000.0, 6),
        farmer_lakh=round(float(fund.farmer_inr) / 100000.0, 6),
        govt_pct=float(fund.gov_pct),
        centre_pct=float(fund.centre_pct) if fund.centre_pct is not None else None,
        state_pct=float(fund.state_pct) if fund.state_pct is not None else None,
        private_pct=float(fund.private_pct),
        csr_pct=float(fund.private_pct),
        farmer_pct=float(fund.farmer_pct),
        raw_total_pct=float(fund.raw_total_pct),
        adjusted=fund.adjusted,
        farmer_capped=fund.cap_applied,
        cap_topup_inr=float(fund.cap_topup_inr),
        cap_topup_pct=float(fund.cap_topup_pct),
        cap_enabled=fund.cap_enabled,
        minimum_share_applied=fund.minimum_share_applied,
        farmer_share_of_sum_insured_pct=round(
            float(fund.farmer_inr) / max(1.0, total_si_inr) * 100.0, 4
        ),
        government_scheme_id=payload.government_scheme_id,
        private_scheme_id=payload.private_scheme_id,
        government_scheme_name=gov_scheme["name"] if gov_scheme else None,
        private_scheme_name=priv_scheme["name"] if priv_scheme else None,
        private_contribution_used_inr=float(fund.private_inr) if is_pmfby else None,
        private_contribution_unused_inr=float(fund.private_unused_inr)
        if fund.private_unused_inr is not None
        else None,
        rule_applied=fund.rule_applied,
        csr_note="Hypothetical CSR sponsor contribution (modified proposed model)",
        model_note=fund.explanation,
    )

    advisory_summary = None
    if quote.mandatory_advisory:
        advisory_summary = (
            f"Mandatory advisory trigger: {quote.risk_tier_label} assigned "
            f"({round(quote.claim_prob * 100.0, 2)}% claim risk, "
            f"{quote.relative_risk_multiplier}x climate risk multiplier). "
            f"Recommended drought-tolerant seed selection & in-situ moisture conservation."
        )

    return QuoteResponse(
        quote_id=qid,
        district=payload.district,
        crop=payload.crop,
        season=season,
        year=year,
        area_acres=area_acres,
        sowing_date=str(sow_dt),
        sum_insured_per_acre_inr=si_per_acre_inr,
        total_sum_insured_inr=total_si_inr,
        total_sum_insured_lakh=total_si_lakh,
        sum_insured_lakh=total_si_lakh,
        observed_oni_at_inception=quote.oni_value,
        oni_value=quote.oni_value,
        oni_period=quote.oni_month,
        oni_period_months=_get_oni_period_months(quote.oni_month),
        oni_status="observed",
        oni_period_note=f"Observed ONI ({quote.oni_month}) strictly prior to sowing date",
        latest_observed_oni=quote.latest_observed_oni,
        latest_observed_oni_period=quote.latest_observed_oni_period,
        model_oni_value=quote.model_oni_value,
        model_oni_period=quote.model_oni_period,
        enso_phase=quote.enso_phase,
        is_backtest=quote.is_backtest,
        backtest_label=quote.backtest_label,
        quote_validity_days=pricing_config.quote_validity_days,
        claim_prob_pct=round(quote.claim_prob * 100.0, 2),
        claim_prob_parameter_uncertainty_interval=[
            round(quote.claim_prob_band[0] * 100.0, 2),
            round(quote.claim_prob_band[1] * 100.0, 2),
        ],
        claim_prob_neutral=round(quote.claim_prob_neutral * 100.0, 2),
        neutral_baseline_claim_prob_pct=round(quote.claim_prob_neutral * 100.0, 2),
        relative_risk_multiplier=quote.relative_risk_multiplier,
        relative_hazard_multiplier=quote.relative_hazard_multiplier,
        risk_tier=quote.risk_tier,
        risk_tier_label=quote.risk_tier_label,
        mandatory_advisory=quote.mandatory_advisory,
        expected_loss_inr=quote.expected_loss,
        expected_loss_lakh=round(quote.expected_loss / 100000.0, 6),
        gross_premium_inr=float(fund.total_premium_inr),
        premium_lakh=round(float(fund.total_premium_inr) / 100000.0, 6),
        funding=funding_resp,
        instalment_schedule=inst_items,
        assumptions_used={
            "loss_severity_pct": quote.severity * 100.0,
            "loading_factor": quote.loading,
            "financing_rate_annual_pct": pricing_config.instalment_rate_default_pct,
            "farmer_cap_per_acre_inr": pricing_config.farmer_cap_per_acre_inr,
            "formula": "Premium = Expected Loss x (1 + Loading)",
            "model_type": "Cox Survival at Season Horizon",
        },
        advisory_summary=advisory_summary,
        data_source="synthetic",
        model_version="0.2.0",
    )


# 7. POST /policies, GET /policies, GET /policies/{id}, POST /policies/{id}/simulate-outcome
@router.post(
    "/policies",
    response_model=PolicyRecord,
    status_code=status.HTTP_201_CREATED,
    summary="Issue Policy from Quote Request",
    description=(
        "Registers an active insurance policy on the notified area ledger. "
        "Recomputes quote server-side and locks it."
    ),
)
def post_issue_policy(
    request: Request,
    response: Response,
    payload: IssuePolicyRequest,
    current_user: Optional[UserModel] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> PolicyRecord:
    get_loaded_model_from_app(request)

    # 0. Resolve applicant registration or authenticated user
    user_id = None
    new_user_to_add: Optional[UserModel] = None

    if payload.applicant:
        if not payload.applicant.consent:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Consent to demo terms is required to issue a policy.",
            )
        try:
            clean_name = validate_name(payload.applicant.name)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(e),
            )

        clean_email = payload.applicant.email.strip().lower()
        if not EMAIL_REGEX.match(clean_email):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Please provide a valid email address.",
            )

        if payload.applicant.password != payload.applicant.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Passwords do not match.",
            )

        try:
            validate_password(payload.applicant.password)
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(e),
            )

        existing = db.query(UserModel).filter(UserModel.email == clean_email).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "An account with this email already exists. "
                    "Please sign in to issue this policy."
                ),
            )

        pwd_hash = hash_password(payload.applicant.password)
        new_user_to_add = UserModel(
            name=clean_name,
            email=clean_email,
            password_hash=pwd_hash,
            role="farmer",
            consent_at=datetime.now(timezone.utc),
            consent_text_version="v1.0",
        )
    elif current_user:
        if not is_profile_complete(current_user):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="PROFILE_REQUIRED: Complete profile details (gender, mobile, land reference) and consent to demo terms are required before issuing a policy.",
            )
        user_id = current_user.id
    else:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="PROFILE_REQUIRED: Profile registration and consent on Step 1 are required before issuing a policy.",
        )

    # 1. Resolve inputs from transient quote registry or explicit payload
    params: Dict[str, Any] = {}
    if payload.quote_id and payload.quote_id in _transient_quotes:
        params.update(_transient_quotes[payload.quote_id])

    # Allow payload attributes to supply or override inputs (except client-submitted calculations)
    if payload.district:
        params["district"] = payload.district
    if payload.crop:
        params["crop"] = payload.crop
    if payload.area_acres is not None:
        params["area_acres"] = payload.area_acres
    if payload.sum_insured_per_acre_inr is not None:
        params["sum_insured_per_acre_inr"] = payload.sum_insured_per_acre_inr
    if payload.sowing_date:
        params["sowing_date"] = payload.sowing_date
    if payload.season:
        params["season"] = payload.season
    if payload.year is not None:
        params["year"] = payload.year
    if payload.financing_term_instalments is not None:
        params["financing_term_instalments"] = payload.financing_term_instalments
    if payload.irrigated_fraction is not None:
        params["irrigated_fraction"] = payload.irrigated_fraction

    district = params.get("district")
    crop = params.get("crop")

    if not district or not crop:
        if payload.quote_id and payload.quote_id not in _transient_quotes:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Quote ID '{payload.quote_id}' not found in registry. "
                    "Please generate a quote first."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="District and crop must be specified.",
        )

    if district not in dgp_config.districts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"District '{district}' not supported.",
        )
    if crop not in dgp_config.crops:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Crop '{crop}' not supported.",
        )

    inferred_season = "Rabi" if crop in ("Gram", "Wheat") else "Kharif"
    season = params.get("season") or inferred_season
    year = int(params.get("year") or 2026)
    sow_dt = params.get("sowing_date") or (
        f"{year}-06-20" if season.lower() == "kharif" else f"{year}-10-15"
    )
    area_acres = float(params.get("area_acres") or pricing_config.area_acres_default)
    si_per_acre = float(params.get("sum_insured_per_acre_inr") or pricing_config.sum_insured_per_acre_default_inr)
    total_si_inr = round(area_acres * si_per_acre, 2)
    n_inst = int(params.get("financing_term_instalments") or settings.INSTALMENT_N)
    irr_frac = params.get("irrigated_fraction")

    # Check for duplicate policy issuance on identical notified unit holding (409 Conflict)
    existing_holding = (
        db.query(PolicyModel)
        .filter(
            PolicyModel.district == district,
            PolicyModel.crop == crop,
            PolicyModel.season == season,
            PolicyModel.year == year,
            PolicyModel.status == "Active",
        )
        .first()
    )
    if existing_holding:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Duplicate policy issuance. "
                "An active policy for this notified unit holding already exists."
            ),
        )

    # 2. STRICT SERVER-SIDE RECOMPUTATION (Never trust client numbers)
    try:
        from backend.pricing.config import PricingConfig

        pricing_cfg = PricingConfig(
            backtest_mode=settings.BACKTEST_MODE,
            max_sowing_window_days=settings.MAX_SOWING_WINDOW_DAYS,
            max_oni_cache_staleness_months=settings.MAX_ONI_CACHE_STALENESS_MONTHS,
        )
        quote_obj = generate_quote(
            district=district,
            crop=crop,
            sowing_date=sow_dt,
            sum_insured=total_si_inr,
            area_acres=area_acres,
            irrigated_fraction=irr_frac,
            config=pricing_cfg,
        )
    except (StaleDataError, MissingDataError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except ValueError as exc:
        print(f"POST /api/quote 400 Bad Request: {exc}", flush=True)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )

    if quote_obj.is_backtest:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot issue policy for historical backtest quote (Backtest, not issuable).",
        )

    # Validate co-financing schemes if supplied
    gov_scheme = None
    gov_share_pct = 0.0
    if payload.government_scheme_id:
        gov_scheme = get_scheme_by_id(payload.government_scheme_id, db=db)
        if not gov_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Government scheme '{payload.government_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            gov_scheme,
            payload.government_scheme_id,
            "government",
            crop,
            season,
            district,
        )
        gov_share_pct = float(gov_scheme.get("share_percent") or 0.0)

    priv_scheme = None
    priv_share_pct = 0.0
    if payload.private_scheme_id:
        priv_scheme = get_scheme_by_id(payload.private_scheme_id, db=db)
        if not priv_scheme:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Private scheme '{payload.private_scheme_id}' not found.",
            )
        _validate_scheme_eligibility(
            priv_scheme,
            payload.private_scheme_id,
            "private",
            crop,
            season,
            district,
        )
        priv_share_pct = float(priv_scheme.get("share_percent") or 0.0)

    is_pmfby = gov_scheme and gov_scheme.get("id") == "PMFBY"
    fund_res = split_funding(
        premium=quote_obj.premium,
        gov_share_pct=gov_share_pct,
        private_share_pct=priv_share_pct,
        area_acres=area_acres,
        farmer_cap_per_acre=pricing_config.farmer_cap_per_acre_inr,
        rule_scheme="PMFBY" if is_pmfby else None,
        sum_insured_inr=total_si_inr if is_pmfby else None,
        crop=crop if is_pmfby else None,
        season=season if is_pmfby else None,
        irrigated_fraction=irr_frac if irr_frac is not None else 0.20,
    )
    if fund_res.farmer_inr > 0:
        inst_schedule = amortise(
            principal=fund_res.farmer_inr,
            annual_rate=pricing_config.instalment_rate_default_pct,
            n_instalments=n_inst,
        )
    else:
        inst_schedule = None

    # 3. Lock into SQLite database atomically
    locked_qid = payload.quote_id or ("Q-" + uuid.uuid4().hex[:6].upper())
    pid = "POL-" + uuid.uuid4().hex[:8].upper()

    now_dt = datetime.now(timezone.utc)
    gov_snap = json.dumps(gov_scheme) if gov_scheme else None
    priv_snap = json.dumps(priv_scheme) if priv_scheme else None
    raw_token = None

    try:
        # Atomic user creation if applicant registration is requested
        if new_user_to_add:
            db.add(new_user_to_add)
            db.flush()
            user_id = new_user_to_add.id
            raw_token = generate_session_token()
            session_obj = SessionModel(
                id=hash_session_token(raw_token),
                user_id=new_user_to_add.id,
                expires_at=now_dt + timedelta(days=SESSION_LIFETIME_DAYS),
                ip_address=get_client_ip(request),
            )
            db.add(session_obj)

        # Generate unique public policy ID
        issue_year = year if (year and 2000 <= year <= 2100) else 2026
        pub_id = generate_public_policy_id(issue_year)
        while db.query(PolicyModel).filter(PolicyModel.public_policy_id == pub_id).first():
            pub_id = generate_public_policy_id(issue_year)

        # Ensure QuoteModel exists in DB
        existing_quote = db.query(QuoteModel).filter(QuoteModel.quote_id == locked_qid).first()
        if not existing_quote:
            quote_record = QuoteModel(
                quote_id=locked_qid,
                district=district,
                crop=crop,
                season=season,
                year=year,
                area_acres=area_acres,
                sowing_date=str(sow_dt),
                sum_insured_per_acre_inr=si_per_acre,
                total_sum_insured_inr=total_si_inr,
                observed_oni_at_inception=quote_obj.oni_value,
                oni_period_source=quote_obj.oni_month,
                claim_prob_point_pct=round(quote_obj.claim_prob * 100.0, 2),
                claim_prob_ci_low_pct=round(quote_obj.claim_prob_band[0] * 100.0, 2),
                claim_prob_ci_high_pct=round(quote_obj.claim_prob_band[1] * 100.0, 2),
                risk_tier=quote_obj.risk_tier,
                risk_tier_label=quote_obj.risk_tier_label,
                mandatory_advisory=quote_obj.mandatory_advisory,
                expected_loss_inr=quote_obj.expected_loss,
                gross_premium_inr=float(fund_res.total_premium_inr),
                govt_share_inr=float(fund_res.gov_inr),
                private_share_inr=float(fund_res.private_inr),
                farmer_share_inr=float(fund_res.farmer_inr),
                government_scheme_id=payload.government_scheme_id,
                private_scheme_id=payload.private_scheme_id,
                raw_total_percent=float(fund_res.raw_total_pct),
                adjusted_subsidy=fund_res.adjusted,
                government_scheme_snapshot=gov_snap,
                private_scheme_snapshot=priv_snap,
                farmer_cap_bound=fund_res.cap_applied,
                created_at=now_dt,
                status="Locked",
            )
            db.add(quote_record)

        policy_record = PolicyModel(
            policy_id=pid,
            public_policy_id=pub_id,
            user_id=user_id,
            quote_id=locked_qid,
            district=district,
            crop=crop,
            season=season,
            year=year,
            area_acres=area_acres,
            total_sum_insured_inr=total_si_inr,
            gross_premium_inr=float(fund_res.total_premium_inr),
            farmer_premium_inr=float(fund_res.farmer_inr),
            govt_premium_inr=float(fund_res.gov_inr),
            private_premium_inr=float(fund_res.private_inr),
            government_scheme_id=payload.government_scheme_id,
            private_scheme_id=payload.private_scheme_id,
            raw_total_percent=float(fund_res.raw_total_pct),
            adjusted_subsidy=fund_res.adjusted,
            government_scheme_snapshot=gov_snap,
            private_scheme_snapshot=priv_snap,
            risk_tier=quote_obj.risk_tier,
            risk_tier_label=quote_obj.risk_tier_label,
            mandatory_advisory=quote_obj.mandatory_advisory,
            status="Active",
            issued_at=now_dt,
            area_level_notice=(
                "Area-level coverage for notified unit. "
                "Claim triggers modeled at district x crop level."
            ),
            data_source="synthetic",
            model_version="0.2.0",
        )
        db.add(policy_record)

        if inst_schedule is not None:
            for row in inst_schedule.rows:
                due_str = str(date.fromisoformat(str(sow_dt)) + timedelta(days=30 * row.date_index))
                inst_row = InstalmentModel(
                    instalment_id=f"INST-{pid}-{row.date_index}",
                    policy_id=pid,
                    instalment_number=row.date_index,
                    due_date=due_str,
                    opening_balance_inr=float(row.opening_balance),
                    payment_amount_inr=float(row.instalment),
                    principal_amount_inr=float(row.principal),
                    interest_amount_inr=float(row.interest),
                    closing_balance_inr=float(row.closing_balance),
                    payment_status="Due",
                )
                db.add(inst_row)

        db.commit()
        db.refresh(policy_record)

        if raw_token:
            set_session_cookie(response, raw_token)

    except Exception:
        db.rollback()
        raise

    applicant_name = policy_record.user.name if policy_record.user else None
    applicant_email = policy_record.user.email if policy_record.user else None

    return PolicyRecord(
        policy_id=policy_record.policy_id,
        public_policy_id=policy_record.public_policy_id,
        applicant_name=applicant_name,
        applicant_email=applicant_email,
        quote_id=policy_record.quote_id,
        district=policy_record.district,
        crop=policy_record.crop,
        season=policy_record.season,
        year=policy_record.year,
        area_acres=policy_record.area_acres,
        total_sum_insured_inr=policy_record.total_sum_insured_inr,
        sum_insured_lakh=round(policy_record.total_sum_insured_inr / 100000.0, 6),
        gross_premium_inr=policy_record.gross_premium_inr,
        premium_lakh=round(policy_record.gross_premium_inr / 100000.0, 6),
        farmer_premium_inr=policy_record.farmer_premium_inr,
        farmer_premium_lakh=round(policy_record.farmer_premium_inr / 100000.0, 6),
        govt_premium_inr=policy_record.govt_premium_inr,
        csr_premium_inr=policy_record.csr_premium_inr,
        government_scheme_id=policy_record.government_scheme_id,
        private_scheme_id=policy_record.private_scheme_id,
        raw_total_percent=policy_record.raw_total_percent,
        adjusted_subsidy=policy_record.adjusted_subsidy,
        government_scheme_snapshot=gov_scheme,
        private_scheme_snapshot=priv_scheme,
        risk_tier=policy_record.risk_tier,
        risk_tier_label=policy_record.risk_tier_label,
        mandatory_advisory=policy_record.mandatory_advisory,
        status=policy_record.status,
        issued_at=policy_record.issued_at.isoformat(),
        created_at=policy_record.issued_at.isoformat(),
        area_level_notice=policy_record.area_level_notice,
        data_source=policy_record.data_source,
        model_version=policy_record.model_version,
    )


@router.get(
    "/policies",
    response_model=List[PolicyRecord],
    summary="List Policy Register",
    description="Lists notified unit policies registered in ledger with filtering and pagination.",
)
def get_policies(
    response: Response,
    district: Optional[str] = Query(None, description="Filter by district"),
    crop: Optional[str] = Query(None, description="Filter by crop"),
    season: Optional[str] = Query(None, description="Filter by season"),
    risk_tier: Optional[int] = Query(None, description="Filter by risk tier (1, 2, 3)"),
    tier: Optional[int] = Query(None, description="Alias for risk tier"),
    limit: int = Query(20, ge=1, le=100, description="Page size limit"),
    offset: int = Query(0, ge=0, description="Paging offset"),
    db: Session = Depends(get_db),
) -> List[PolicyRecord]:
    query = db.query(PolicyModel)
    if district:
        query = query.filter(func.lower(PolicyModel.district) == district.lower())
    if crop:
        query = query.filter(func.lower(PolicyModel.crop) == crop.lower())
    if season:
        query = query.filter(func.lower(PolicyModel.season) == season.lower())
    eff_tier = tier if tier is not None else risk_tier
    if eff_tier is not None:
        query = query.filter(PolicyModel.risk_tier == eff_tier)

    total_count = query.count()
    response.headers["X-Total-Count"] = str(total_count)

    records = query.order_by(PolicyModel.issued_at.desc()).offset(offset).limit(limit).all()

    policy_records: List[PolicyRecord] = []
    for p in records:
        latest_outcome = None
        if p.outcomes:
            o = p.outcomes[-1]
            latest_outcome = SimulatedOutcomeResponse(
                outcome_id=o.outcome_id,
                policy_id=o.policy_id,
                event_triggered=o.event_triggered,
                trigger_day_since_sowing=o.trigger_day_since_sowing,
                failure_stage=o.failure_stage,
                simulated_yield_loss_pct=o.simulated_yield_loss_pct,
                simulated_claim_inr=o.simulated_claim_inr,
                recorded_at=o.recorded_at.isoformat(),
                data_source=o.data_source,
                model_version=p.model_version,
                dgp_version=o.dgp_version,
            )

        applicant_name = p.user.name if p.user else None
        applicant_email = mask_email(p.user.email) if p.user else None

        policy_records.append(
            PolicyRecord(
                policy_id=p.policy_id,
                public_policy_id=p.public_policy_id,
                applicant_name=applicant_name,
                applicant_email=applicant_email,
                quote_id=p.quote_id,
                district=p.district,
                crop=p.crop,
                season=p.season,
                year=p.year,
                area_acres=p.area_acres,
                total_sum_insured_inr=p.total_sum_insured_inr,
                sum_insured_lakh=round(p.total_sum_insured_inr / 100000.0, 6),
                gross_premium_inr=p.gross_premium_inr,
                premium_lakh=round(p.gross_premium_inr / 100000.0, 6),
                farmer_premium_inr=p.farmer_premium_inr,
                farmer_premium_lakh=round(p.farmer_premium_inr / 100000.0, 6),
                govt_premium_inr=p.govt_premium_inr,
                csr_premium_inr=p.csr_premium_inr,
                government_scheme_id=p.government_scheme_id,
                private_scheme_id=p.private_scheme_id,
                raw_total_percent=p.raw_total_percent,
                adjusted_subsidy=p.adjusted_subsidy,
                government_scheme_snapshot=json.loads(p.government_scheme_snapshot)
                if p.government_scheme_snapshot
                else None,
                private_scheme_snapshot=json.loads(p.private_scheme_snapshot)
                if p.private_scheme_snapshot
                else None,
                risk_tier=p.risk_tier,
                risk_tier_label=p.risk_tier_label,
                mandatory_advisory=p.mandatory_advisory,
                status=p.status,
                issued_at=p.issued_at.isoformat(),
                created_at=p.issued_at.isoformat(),
                area_level_notice=p.area_level_notice,
                data_source=p.data_source,
                model_version=p.model_version,
                latest_outcome=latest_outcome,
            )
        )

    return policy_records


@router.get(
    "/policies/mine",
    response_model=List[PolicyRecord],
    summary="Get Authenticated Farmer's Policies",
    description="Lists all insurance policies registered to the logged-in farmer account.",
)
def get_my_policies(
    user: UserModel = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[PolicyRecord]:
    records = (
        db.query(PolicyModel)
        .filter(PolicyModel.user_id == user.id)
        .order_by(PolicyModel.issued_at.desc())
        .all()
    )
    policy_records: List[PolicyRecord] = []
    for p in records:
        latest_outcome = None
        if p.outcomes:
            o = p.outcomes[-1]
            latest_outcome = SimulatedOutcomeResponse(
                outcome_id=o.outcome_id,
                policy_id=o.policy_id,
                event_triggered=o.event_triggered,
                trigger_day_since_sowing=o.trigger_day_since_sowing,
                failure_stage=o.failure_stage,
                simulated_yield_loss_pct=o.simulated_yield_loss_pct,
                simulated_claim_inr=o.simulated_claim_inr,
                recorded_at=o.recorded_at.isoformat(),
                data_source=o.data_source,
                model_version=p.model_version,
                dgp_version=o.dgp_version,
            )
        policy_records.append(
            PolicyRecord(
                policy_id=p.policy_id,
                public_policy_id=p.public_policy_id,
                applicant_name=user.name,
                applicant_email=user.email,
                quote_id=p.quote_id,
                district=p.district,
                crop=p.crop,
                season=p.season,
                year=p.year,
                area_acres=p.area_acres,
                total_sum_insured_inr=p.total_sum_insured_inr,
                sum_insured_lakh=round(p.total_sum_insured_inr / 100000.0, 6),
                gross_premium_inr=p.gross_premium_inr,
                premium_lakh=round(p.gross_premium_inr / 100000.0, 6),
                farmer_premium_inr=p.farmer_premium_inr,
                farmer_premium_lakh=round(p.farmer_premium_inr / 100000.0, 6),
                govt_premium_inr=p.govt_premium_inr,
                csr_premium_inr=p.csr_premium_inr,
                government_scheme_id=p.government_scheme_id,
                private_scheme_id=p.private_scheme_id,
                raw_total_percent=p.raw_total_percent,
                adjusted_subsidy=p.adjusted_subsidy,
                government_scheme_snapshot=json.loads(p.government_scheme_snapshot)
                if p.government_scheme_snapshot
                else None,
                private_scheme_snapshot=json.loads(p.private_scheme_snapshot)
                if p.private_scheme_snapshot
                else None,
                risk_tier=p.risk_tier,
                risk_tier_label=p.risk_tier_label,
                mandatory_advisory=p.mandatory_advisory,
                status=p.status,
                issued_at=p.issued_at.isoformat(),
                created_at=p.issued_at.isoformat(),
                area_level_notice=p.area_level_notice,
                data_source=p.data_source,
                model_version=p.model_version,
                latest_outcome=latest_outcome,
            )
        )
    return policy_records


@router.get(
    "/policies/{policy_id}",
    response_model=PolicyDetailResponse,
    summary="Get Policy Detail",
    description=(
        "Returns full policy detail including locked quote terms, funding split, and schedule."
    ),
)
def get_policy_detail(
    policy_id: str,
    request: Request,
    curr_user: Optional[UserModel] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
) -> PolicyDetailResponse:
    p = (
        db.query(PolicyModel)
        .filter(
            (PolicyModel.policy_id == policy_id)
            | (PolicyModel.public_policy_id == policy_id)
        )
        .first()
    )
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy ID '{policy_id}' not found in registry.",
        )

    # Access control: If policy has a registered owner, restrict to that user or insurer
    if p.user_id is not None:
        if not curr_user or (curr_user.role != "insurer" and curr_user.id != p.user_id):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy ID '{policy_id}' not found in registry.",
            )

    quote_m = p.quote
    funding = None
    if quote_m:
        funding = FundingBreakdown(
            total_premium_inr=p.gross_premium_inr,
            govt_inr=p.govt_premium_inr,
            csr_inr=p.csr_premium_inr,
            farmer_inr=p.farmer_premium_inr,
            total_premium_lakh=round(p.gross_premium_inr / 100000.0, 6),
            govt_lakh=round(p.govt_premium_inr / 100000.0, 6),
            csr_lakh=round(p.csr_premium_inr / 100000.0, 6),
            farmer_lakh=round(p.farmer_premium_inr / 100000.0, 6),
            govt_pct=round(p.govt_premium_inr / max(0.01, p.gross_premium_inr) * 100.0, 2),
            csr_pct=round(p.csr_premium_inr / max(0.01, p.gross_premium_inr) * 100.0, 2),
            farmer_pct=round(p.farmer_premium_inr / max(0.01, p.gross_premium_inr) * 100.0, 2),
            farmer_capped=quote_m.farmer_cap_bound,
            farmer_share_of_sum_insured_pct=round(
                p.farmer_premium_inr / max(1.0, p.total_sum_insured_inr) * 100.0, 4
            ),
            csr_note="Hypothetical CSR sponsor contribution (modified proposed model)",
            model_note="Locked inception funding allocation",
        )

    inst_items = [
        InstalmentItem(
            instalment_no=i.instalment_number,
            amount_inr=i.payment_amount_inr,
            amount_lakh=round(i.payment_amount_inr / 100000.0, 6),
            due_month=f"Month {i.instalment_number} ({i.due_date})",
            principal_inr=i.principal_amount_inr,
            interest_inr=i.interest_amount_inr,
            closing_balance_inr=i.closing_balance_inr,
            status=i.payment_status,
        )
        for i in p.instalments
    ]

    outcomes = [
        SimulatedOutcomeResponse(
            outcome_id=o.outcome_id,
            policy_id=o.policy_id,
            event_triggered=o.event_triggered,
            trigger_day_since_sowing=o.trigger_day_since_sowing,
            failure_stage=o.failure_stage,
            simulated_yield_loss_pct=o.simulated_yield_loss_pct,
            simulated_claim_inr=o.simulated_claim_inr,
            recorded_at=o.recorded_at.isoformat(),
            data_source=o.data_source,
            model_version=p.model_version,
            dgp_version=o.dgp_version,
        )
        for o in p.outcomes
    ]

    quote_details = {}
    if quote_m:
        quote_details = {
            "observed_oni_at_inception": quote_m.observed_oni_at_inception,
            "oni_period_source": quote_m.oni_period_source,
            "claim_prob_point_pct": quote_m.claim_prob_point_pct,
            "claim_prob_parameter_uncertainty_interval": [
                quote_m.claim_prob_ci_low_pct,
                quote_m.claim_prob_ci_high_pct,
            ],
            "risk_tier": quote_m.risk_tier,
            "risk_tier_label": quote_m.risk_tier_label,
            "expected_loss_inr": quote_m.expected_loss_inr,
            "farmer_cap_bound": quote_m.farmer_cap_bound,
        }

    return PolicyDetailResponse(
        policy_id=p.policy_id,
        public_policy_id=p.public_policy_id,
        applicant_name=p.user.name if p.user else None,
        applicant_email=p.user.email if p.user else None,
        quote_id=p.quote_id,
        district=p.district,
        crop=p.crop,
        season=p.season,
        year=p.year,
        area_acres=p.area_acres,
        total_sum_insured_inr=p.total_sum_insured_inr,
        sum_insured_lakh=round(p.total_sum_insured_inr / 100000.0, 6),
        gross_premium_inr=p.gross_premium_inr,
        premium_lakh=round(p.gross_premium_inr / 100000.0, 6),
        farmer_premium_inr=p.farmer_premium_inr,
        farmer_premium_lakh=round(p.farmer_premium_inr / 100000.0, 6),
        govt_premium_inr=p.govt_premium_inr,
        csr_premium_inr=p.csr_premium_inr,
        government_scheme_id=p.government_scheme_id,
        private_scheme_id=p.private_scheme_id,
        raw_total_percent=p.raw_total_percent,
        adjusted_subsidy=p.adjusted_subsidy,
        government_scheme_snapshot=json.loads(p.government_scheme_snapshot)
        if p.government_scheme_snapshot
        else None,
        private_scheme_snapshot=json.loads(p.private_scheme_snapshot)
        if p.private_scheme_snapshot
        else None,
        risk_tier=p.risk_tier,
        risk_tier_label=p.risk_tier_label,
        mandatory_advisory=p.mandatory_advisory,
        status=p.status,
        issued_at=p.issued_at.isoformat(),
        created_at=p.issued_at.isoformat(),
        area_level_notice=p.area_level_notice,
        data_source=p.data_source,
        model_version=p.model_version,
        funding=funding,
        instalment_schedule=inst_items,
        quote_details=quote_details,
        simulated_outcomes=outcomes,
    )


def _simulate_single_policy(p: PolicyModel, db: Session) -> SimulatedOutcomeModel:
    """Helper to draw a Weibull DGP harvest outcome for a single policy and record it."""
    crop_cfg = dgp_config.crops.get(p.crop, dgp_config.crops["Soybean"])
    c_admin = crop_cfg.admin_censor_days

    # Inception climate covariates from locked quote or current table
    if p.quote:
        oni_val = float(p.quote.observed_oni_at_inception)
    else:
        oni_df = fetch_and_load_oni()
        oni_val = float(oni_df["oni_anomaly"].iloc[-1])

    ant_rf = -10.0 if oni_val >= 0.5 else (10.0 if oni_val <= -0.5 else 0.0)
    season_beta = dgp_config.beta_season_rabi if p.season == "Rabi" else 0.0
    crop_beta = crop_cfg.beta_crop

    # Linear predictor from calibrated DGP
    eta = (
        dgp_config.beta_lagged_oni * oni_val
        + dgp_config.beta_antecedent_rf * ant_rf
        + dgp_config.beta_irrigated_fraction * 0.20
        + season_beta
        + crop_beta
    )
    hazard_mult = np.exp(eta)

    # Draw Weibull Event Time: T_event = (-ln(U) / (lambda * exp(eta)))^(1/rho)
    u = np.random.uniform(1e-7, 1.0 - 1e-7)
    denom = dgp_config.weibull_lambda * hazard_mult
    t_event = (-np.log(u) / denom) ** (1.0 / dgp_config.weibull_rho)

    if t_event <= c_admin:
        event_triggered = True
        trigger_day = int(np.ceil(t_event))
        frac = trigger_day / max(1, c_admin)
        if frac < 0.35:
            failure_stage = "Vegetative"
        elif frac < 0.70:
            failure_stage = "Flowering & Pod Formation"
        else:
            failure_stage = "Grain Filling & Maturity"

        loss_pct = settings.LOSS_SEVERITY_PCT
        claim_inr = round(p.total_sum_insured_inr * (loss_pct / 100.0), 2)
        p.status = "Claimed"
    else:
        event_triggered = False
        trigger_day = None
        failure_stage = None
        loss_pct = 0.0
        claim_inr = 0.0
        p.status = "Matured"

    out_id = "OUT-" + uuid.uuid4().hex[:8].upper()
    now_dt = datetime.now(timezone.utc)

    outcome_record = SimulatedOutcomeModel(
        outcome_id=out_id,
        policy_id=p.policy_id,
        event_triggered=event_triggered,
        trigger_day_since_sowing=trigger_day,
        failure_stage=failure_stage,
        simulated_yield_loss_pct=loss_pct,
        simulated_claim_inr=claim_inr,
        recorded_at=now_dt,
        data_source="synthetic",
        dgp_version="1.0.0",
    )
    db.add(outcome_record)
    return outcome_record


@router.post(
    "/policies/{policy_id}/simulate-outcome",
    response_model=SimulatedOutcomeResponse,
    summary="Simulate Harvest Outcome from DGP",
    description="Draws a claim trigger from Weibull DGP and stores outcome and time-to-trigger.",
)
def post_simulate_outcome(
    policy_id: str,
    db: Session = Depends(get_db),
) -> SimulatedOutcomeResponse:
    p = (
        db.query(PolicyModel)
        .filter(
            (PolicyModel.policy_id == policy_id)
            | (PolicyModel.public_policy_id == policy_id)
        )
        .first()
    )
    if not p:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Policy ID '{policy_id}' not found in registry.",
        )

    outcome_record = _simulate_single_policy(p, db)
    db.commit()
    db.refresh(outcome_record)

    return SimulatedOutcomeResponse(
        outcome_id=outcome_record.outcome_id,
        policy_id=outcome_record.policy_id,
        event_triggered=outcome_record.event_triggered,
        trigger_day_since_sowing=outcome_record.trigger_day_since_sowing,
        failure_stage=outcome_record.failure_stage,
        simulated_yield_loss_pct=outcome_record.simulated_yield_loss_pct,
        simulated_claim_inr=outcome_record.simulated_claim_inr,
        recorded_at=outcome_record.recorded_at.isoformat(),
        data_source=outcome_record.data_source,
        model_version=p.model_version,
        dgp_version=outcome_record.dgp_version,
    )


@router.post(
    "/policies/simulate-season-outcomes",
    response_model=SeasonSimulationResponse,
    summary="Simulate Harvest Season Outcomes for Open Policies",
    description=(
        "Executes a stochastic Weibull DGP harvest outcome draw for all open policies "
        "in the register, and compares simulated claim triggers with quoted expectations."
    ),
)
def post_simulate_season_outcomes(
    force_all: bool = Query(
        False, description="Whether to re-simulate policies that already have outcomes"
    ),
    db: Session = Depends(get_db),
) -> SeasonSimulationResponse:
    query = db.query(PolicyModel)
    all_policies = query.all()
    if not all_policies:
        return SeasonSimulationResponse(
            total_policies_simulated=0,
            triggered_claims_count=0,
            quoted_expected_claims=0.0,
            total_simulated_claims_inr=0.0,
            total_expected_loss_inr=0.0,
            difference_explanation=(
                "No policies registered in ledger. Please bind a policy from /apply first."
            ),
            outcomes=[],
            data_source="synthetic",
            model_version="0.2.0",
        )

    if not force_all:
        target_policies = [p for p in all_policies if not p.outcomes or p.status == "Active"]
    else:
        target_policies = all_policies

    if not target_policies:
        target_policies = all_policies

    outcomes_list: List[SimulatedOutcomeResponse] = []
    triggered_count = 0
    simulated_claims_tot = 0.0
    expected_claims_tot = 0.0
    expected_loss_tot = 0.0

    for p in target_policies:
        outcome_rec = _simulate_single_policy(p, db)
        outcomes_list.append(
            SimulatedOutcomeResponse(
                outcome_id=outcome_rec.outcome_id,
                policy_id=outcome_rec.policy_id,
                event_triggered=outcome_rec.event_triggered,
                trigger_day_since_sowing=outcome_rec.trigger_day_since_sowing,
                failure_stage=outcome_rec.failure_stage,
                simulated_yield_loss_pct=outcome_rec.simulated_yield_loss_pct,
                simulated_claim_inr=outcome_rec.simulated_claim_inr,
                recorded_at=outcome_rec.recorded_at.isoformat(),
                data_source=outcome_rec.data_source,
                model_version=p.model_version,
                dgp_version=outcome_rec.dgp_version,
            )
        )
        if outcome_rec.event_triggered:
            triggered_count += 1
            simulated_claims_tot += outcome_rec.simulated_claim_inr

        if p.quote:
            expected_claims_tot += p.quote.claim_prob_point_pct / 100.0
            expected_loss_tot += p.quote.expected_loss_inr
        else:
            expected_claims_tot += 0.15
            expected_loss_tot += p.total_sum_insured_inr * 0.15 * 0.60

    db.commit()

    n = len(target_policies)
    diff = triggered_count - expected_claims_tot
    diff_pct = (
        round((diff / max(0.01, expected_claims_tot)) * 100.0, 1)
        if expected_claims_tot > 0
        else 0.0
    )

    explanation = (
        f"Simulated cohort of {n} policies yielded {triggered_count} realized claim triggers "
        f"(₹{simulated_claims_tot:,.2f} total claim payout) versus an actuarial expected count of "
        f"{expected_claims_tot:.2f} claims (₹{expected_loss_tot:,.2f} expected loss, "
        f"delta: {diff:+0.2f} units / {diff_pct:+0.1f}%). "
        "Actuarial explanation: In a finite cohort, realized triggers are a stochastic "
        "binomial/Poisson-binomial draw from the underlying survival distribution. "
        "Finite-sample variance naturally causes discrete integer outcomes to deviate "
        "from the continuous expected value without invalidating the pricing expectation."
    )

    return SeasonSimulationResponse(
        total_policies_simulated=n,
        triggered_claims_count=triggered_count,
        quoted_expected_claims=round(expected_claims_tot, 2),
        total_simulated_claims_inr=round(simulated_claims_tot, 2),
        total_expected_loss_inr=round(expected_loss_tot, 2),
        difference_explanation=explanation,
        outcomes=outcomes_list,
        data_source="synthetic",
        model_version="0.2.0",
    )


@router.get(
    "/portfolio/register-summary",
    response_model=RegisterSummaryResponse,
    summary="Aggregate Register Portfolio Hazard and Reserving",
    description=(
        "Aggregates all issued policies from the SQLite register into the actuarial dashboard "
        "format (liquidity reserve with 80% band, 30-day temporal windows, and funding split)."
    ),
)
def get_portfolio_register_summary(
    db: Session = Depends(get_db),
) -> RegisterSummaryResponse:
    policies = db.query(PolicyModel).all()
    if not policies:
        empty_funding = FundingBreakdown(
            total_premium_inr=0.0,
            govt_inr=0.0,
            csr_inr=0.0,
            farmer_inr=0.0,
            total_premium_lakh=0.0,
            govt_lakh=0.0,
            csr_lakh=0.0,
            farmer_lakh=0.0,
            govt_pct=0.0,
            csr_pct=0.0,
            farmer_pct=0.0,
            farmer_capped=False,
            farmer_share_of_sum_insured_pct=0.0,
            csr_note="Hypothetical CSR sponsor contribution (modified proposed model)",
            model_note="No active policies registered in SQLite ledger.",
        )
        empty_reserve = ReserveEstimateBand(
            point_estimate_lakh=0.0,
            point_estimate_crore=0.0,
            ci_80_lower_lakh=0.0,
            ci_80_upper_lakh=0.0,
            ci_80_lower_crore=0.0,
            ci_80_upper_crore=0.0,
        )
        return RegisterSummaryResponse(
            is_empty=True,
            total_portfolio_units=0,
            total_sum_insured_inr=0.0,
            total_sum_insured_crore=0.0,
            total_gross_premium_inr=0.0,
            total_gross_premium_crore=0.0,
            funding=empty_funding,
            total_baseline_claims=0.0,
            total_current_claims=0.0,
            overall_claim_surge_pct=0.0,
            reserve_requirement=empty_reserve,
            naive_baseline_comparison={
                "naive_baseline_rate_pct": round(NAIVE_BASELINE_LOSS_RATIO * 100.0, 1),
                "naive_baseline_reserve_crore": 0.0,
                "reserve_gap_crore": 0.0,
                "under_reserved_pct": 0.0,
            },
            temporal_windows=[],
            district_rankings=[],
            data_source=pricing_config.data_source,
            model_version=pricing_config.model_version,
        )

    total_units = len(policies)
    tot_si_inr = sum(p.total_sum_insured_inr for p in policies)
    tot_prem_inr = sum(p.gross_premium_inr for p in policies)
    tot_govt_inr = sum(p.govt_premium_inr for p in policies)
    tot_csr_inr = sum(p.csr_premium_inr for p in policies)
    tot_farmer_inr = sum(p.farmer_premium_inr for p in policies)

    cap_applied_any = any(
        (p.quote.farmer_cap_bound if p.quote else False)
        or (pricing_config.farmer_cap_enabled and (p.farmer_premium_inr <= (p.area_acres * pricing_config.farmer_cap_per_acre_inr + 0.05)))
        for p in policies
    )

    funding = FundingBreakdown(
        total_premium_inr=round(tot_prem_inr, 2),
        govt_inr=round(tot_govt_inr, 2),
        csr_inr=round(tot_csr_inr, 2),
        farmer_inr=round(tot_farmer_inr, 2),
        total_premium_lakh=round(tot_prem_inr / 100000.0, 6),
        govt_lakh=round(tot_govt_inr / 100000.0, 6),
        csr_lakh=round(tot_csr_inr / 100000.0, 6),
        farmer_lakh=round(tot_farmer_inr / 100000.0, 6),
        govt_pct=round(tot_govt_inr / max(0.01, tot_prem_inr) * 100.0, 2),
        csr_pct=round(tot_csr_inr / max(0.01, tot_prem_inr) * 100.0, 2),
        farmer_pct=round(tot_farmer_inr / max(0.01, tot_prem_inr) * 100.0, 2),
        farmer_capped=cap_applied_any,
        farmer_share_of_sum_insured_pct=round(tot_farmer_inr / max(1.0, tot_si_inr) * 100.0, 4),
        csr_note="Hypothetical CSR sponsor contribution (modified proposed model)",
        model_note=(
            "Aggregated funding split across registered portfolio. "
            + ("Statutory farmer cap active." if cap_applied_any else "Uncapped remainder.")
        ),
    )

    tot_expected_claims = 0.0
    tot_expected_loss = 0.0
    tot_ci_low_loss = 0.0
    tot_ci_high_loss = 0.0
    tot_baseline_claims = 0.0

    dist_groups: Dict[str, List[PolicyModel]] = {}
    for p in policies:
        dist_groups.setdefault(p.district, []).append(p)

    dist_ranks: List[DistrictHazardRank] = []
    for dist, p_list in dist_groups.items():
        d_units = len(p_list)
        d_si_lakh = sum(p.total_sum_insured_inr for p in p_list) / 100000.0
        d_claims = sum((p.quote.claim_prob_point_pct / 100.0) if p.quote else 0.15 for p in p_list)
        d_base = sum(pricing_config.neutral_crop_baselines.get(p.crop, 0.10) for p in p_list)
        d_mult = round(d_claims / max(0.01, d_base), 3) if d_base > 0 else 1.0
        d_surge = round(((d_claims - d_base) / max(0.01, d_base)) * 100.0, 1) if d_base > 0 else 0.0

        dist_ranks.append(
            DistrictHazardRank(
                rank=1,
                district=dist,
                hazard_multiplier=d_mult,
                baseline_expected_claims=round(d_base, 2),
                current_enso_expected_claims=round(d_claims, 2),
                pct_claim_increase=d_surge,
                total_insured_units=d_units,
                total_sum_insured_lakh=round(d_si_lakh, 2),
            )
        )

    dist_ranks.sort(key=lambda x: x.current_enso_expected_claims, reverse=True)
    for idx, r in enumerate(dist_ranks, start=1):
        r.rank = idx

    for p in policies:
        if p.quote:
            p_prob = p.quote.claim_prob_point_pct / 100.0
            p_low = p.quote.claim_prob_ci_low_pct / 100.0
            p_high = p.quote.claim_prob_ci_high_pct / 100.0
            el = p.quote.expected_loss_inr
        else:
            p_prob = 0.15
            p_low = 0.12
            p_high = 0.18
            el = p.total_sum_insured_inr * p_prob * pricing_config.loss_severity
        base_p = pricing_config.neutral_crop_baselines.get(p.crop, 0.10)

        tot_expected_claims += p_prob
        tot_baseline_claims += base_p
        tot_expected_loss += el
        tot_ci_low_loss += p.total_sum_insured_inr * p_low * pricing_config.loss_severity
        tot_ci_high_loss += p.total_sum_insured_inr * p_high * pricing_config.loss_severity

    overall_surge = (
        round(
            ((tot_expected_claims - tot_baseline_claims) / max(0.01, tot_baseline_claims)) * 100.0,
            1,
        )
        if tot_baseline_claims > 0
        else 0.0
    )

    point_crore = round(tot_expected_loss / 10000000.0, 4)
    low_crore = round(tot_ci_low_loss / 10000000.0, 4)
    high_crore = round(tot_ci_high_loss / 10000000.0, 4)

    reserve_req = ReserveEstimateBand(
        point_estimate_lakh=round(tot_expected_loss / 100000.0, 2),
        point_estimate_crore=point_crore,
        ci_80_lower_lakh=round(tot_ci_low_loss / 100000.0, 2),
        ci_80_upper_lakh=round(tot_ci_high_loss / 100000.0, 2),
        ci_80_lower_crore=low_crore,
        ci_80_upper_crore=high_crore,
    )

    naive_crore = round((tot_si_inr * 0.075) / 10000000.0, 4)
    reserve_gap = round(point_crore - naive_crore, 4)
    under_res_pct = (
        round((reserve_gap / max(0.001, naive_crore)) * 100.0, 1) if reserve_gap > 0 else 0.0
    )

    naive_comp = {
        "naive_baseline_rate_pct": round(NAIVE_BASELINE_LOSS_RATIO * 100.0, 1),
        "naive_baseline_reserve_crore": naive_crore,
        "reserve_gap_crore": reserve_gap,
        "under_reserved_pct": under_res_pct,
    }

    window_weights = [
        ("Days 1-30", 1, 30, 0.16),
        ("Days 31-60", 31, 60, 0.27),
        ("Days 61-90", 61, 90, 0.32),
        ("Days 91-120", 91, 120, 0.19),
        ("Days 121-150", 121, 150, 0.06),
    ]

    temporal_windows = [
        TemporalWindowPayout(
            window_days=w_name,
            start_day=s_day,
            end_day=e_day,
            expected_claims=round(tot_expected_claims * w_wt, 2),
            expected_payout_lakh=round((tot_expected_loss * w_wt) / 100000.0, 2),
            expected_payout_crore=round((tot_expected_loss * w_wt) / 10000000.0, 4),
        )
        for w_name, s_day, e_day, w_wt in window_weights
    ]

    return RegisterSummaryResponse(
        is_empty=False,
        total_portfolio_units=total_units,
        total_sum_insured_inr=tot_si_inr,
        total_sum_insured_crore=round(tot_si_inr / 10000000.0, 4),
        total_gross_premium_inr=tot_prem_inr,
        total_gross_premium_crore=round(tot_prem_inr / 10000000.0, 4),
        funding=funding,
        total_baseline_claims=round(tot_baseline_claims, 2),
        total_current_claims=round(tot_expected_claims, 2),
        overall_claim_surge_pct=overall_surge,
        reserve_requirement=reserve_req,
        naive_baseline_comparison=naive_comp,
        temporal_windows=temporal_windows,
        district_rankings=dist_ranks,
        data_source="synthetic",
        model_version="0.2.0",
    )


# 11. Help Assistant Router Inclusion
router.include_router(assistant_router)
