"""Climate stress-testing and liquidity reserve estimation module for AgriRisk AI.

Simulates portfolio loss distributions under Neutral, Moderate El Niño, and Strong El Niño
macro-climatic scenarios using the fitted Cox Proportional Hazards model.
"""

from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter

from backend.ml.train import get_models_dir, prepare_cox_training_dataframe


@dataclass(frozen=True)
class ScenarioDefinition:
    name: str
    lagged_oni: float  # Oceanic Nino Index anomaly (deg C)
    antecedent_rf_dev: float  # Pre-season rainfall deviation (% from normal)
    description: str
    oni_source_note: str = "NOAA CPC ENSO definition threshold"
    rf_source_note: str = "Empirically calibrated negative ENSO-rainfall departure link"


SCENARIOS_CONFIG: Dict[str, ScenarioDefinition] = {
    "Neutral": ScenarioDefinition(
        name="Neutral",
        lagged_oni=0.0,
        antecedent_rf_dev=0.0,
        description="Normal conditions. ONI between -0.5 and +0.5 C; normal rainfall.",
    ),
    "Moderate_El_Nino": ScenarioDefinition(
        name="Moderate El Niño",
        lagged_oni=1.0,
        antecedent_rf_dev=-10.0,
        description="Moderate warming. ONI ~ +1.0 C; 10% antecedent rainfall deficit.",
    ),
    "Strong_El_Nino": ScenarioDefinition(
        name="Strong El Niño",
        lagged_oni=2.0,
        antecedent_rf_dev=-20.0,
        description="Severe Pacific warming. ONI ~ +2.0 C; 20% antecedent rainfall deficit.",
    ),
}

DEFAULT_LOSS_SEVERITY: float = 0.60  # Payout assumption: 60% of Sum Insured on loss trigger
NAIVE_BASELINE_LOSS_RATIO: float = 0.075  # Fixed historical 7.5% loss ratio benchmark


def load_trained_cox_model() -> Tuple[CoxPHFitter, Dict[str, Any]]:
    """Load persisted CoxPHFitter model and feature metadata."""
    models_dir = get_models_dir()
    model_path = models_dir / "cox_model.joblib"
    meta_path = models_dir / "feature_metadata.joblib"

    if not model_path.exists() or not meta_path.exists():
        from backend.ml.train import train_and_persist_cox_model

        res = train_and_persist_cox_model(save_model=True)
        return res["model"], res["metadata"]

    cph = joblib.load(model_path)
    metadata = joblib.load(meta_path)
    return cph, metadata


def build_scenario_model_df(
    portfolio_features_df: pd.DataFrame,
    scenario: ScenarioDefinition,
    trained_feature_cols: List[str],
) -> pd.DataFrame:
    """Apply scenario climate shifts to portfolio features and format model matrix."""
    df_scen = portfolio_features_df.copy()

    # Apply scenario counterfactual shocks
    df_scen["oni_3m_mean"] = scenario.lagged_oni
    df_scen["preseason_rain_dev_pct"] = scenario.antecedent_rf_dev

    model_df, feature_cols = prepare_cox_training_dataframe(df_scen)

    # Ensure column alignment with the trained model
    for col in trained_feature_cols:
        if col not in model_df.columns:
            model_df[col] = 0.0

    aligned_cols = ["duration_days", "event"] + trained_feature_cols
    return model_df[aligned_cols].copy()


def predict_survival_curves(
    portfolio_features_df: pd.DataFrame,
    scenario: ScenarioDefinition,
    cph: Optional[CoxPHFitter] = None,
    trained_feature_cols: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Compute per-record survival curve S_i(t) across integer timeline days."""
    if cph is None or trained_feature_cols is None:
        cph, metadata = load_trained_cox_model()
        trained_feature_cols = metadata["features"]

    model_df = build_scenario_model_df(portfolio_features_df, scenario, trained_feature_cols)

    # Predict survival function S(t) for every record: rows are timeline days, cols are unit indices
    surv_curves = cph.predict_survival_function(model_df)
    return surv_curves


def aggregate_portfolio_reserves(
    portfolio_df: pd.DataFrame,
    scenario: ScenarioDefinition,
    loss_severity: float = DEFAULT_LOSS_SEVERITY,
    n_bootstrap: int = 150,
    seed: int = 42,
) -> Dict[str, Any]:
    """Aggregate expected claims, window distributions, reserves, and uncertainty bands."""
    cph, metadata = load_trained_cox_model()
    trained_feature_cols = metadata["features"]

    # Predict baseline survival curves S_i(t)
    model_df = build_scenario_model_df(portfolio_df, scenario, trained_feature_cols)
    surv_curves = cph.predict_survival_function(model_df)

    n_units = len(portfolio_df)
    sum_insured_series = portfolio_df["sum_insured_lakh"].values
    admin_censor_series = portfolio_df["admin_censor_days"].values
    total_sum_insured_lakh = float(np.sum(sum_insured_series))

    # Compute terminal event probability for each unit at its specific harvest maturity C_admin
    terminal_claim_probs = np.zeros(n_units)
    for i in range(n_units):
        c_admin = int(admin_censor_series[i])
        if c_admin in surv_curves.index:
            s_terminal = float(surv_curves.loc[c_admin, i])
        else:
            idx = np.argmin(np.abs(surv_curves.index.values - c_admin))
            s_terminal = float(surv_curves.iloc[idx, i])
        terminal_claim_probs[i] = max(0.0, min(1.0, 1.0 - s_terminal))

    expected_cumulative_claims = float(np.sum(terminal_claim_probs))
    expected_reserve_lakh = float(np.sum(terminal_claim_probs * sum_insured_series * loss_severity))

    # 30-Day Window Distribution
    # Windows: [0-30], [31-60], [61-90], [91-120], [121-150], [151-180]
    windows = [(0, 30), (30, 60), (60, 90), (90, 120), (120, 150), (150, 180)]
    window_results = []

    def get_surv_at(day: int, col_idx: int) -> float:
        if day <= 0:
            return 1.0
        if day in surv_curves.index:
            return float(surv_curves.loc[day, col_idx])
        idx = np.argmin(np.abs(surv_curves.index.values - day))
        return float(surv_curves.iloc[idx, col_idx])

    for start_d, end_d in windows:
        window_claims = 0.0
        for i in range(n_units):
            c_admin = int(admin_censor_series[i])
            eff_start = min(start_d, c_admin)
            eff_end = min(end_d, c_admin)
            if eff_end > eff_start:
                s_start = get_surv_at(eff_start, i)
                s_end = get_surv_at(eff_end, i)
                prob_in_window = max(0.0, s_start - s_end)
                window_claims += prob_in_window

        avg_si = total_sum_insured_lakh / n_units
        exp_payout = round(window_claims * avg_si * loss_severity, 2)
        window_results.append(
            {
                "window_days": f"Days {start_d + 1}-{end_d}",
                "start_day": start_d,
                "end_day": end_d,
                "expected_claims": round(window_claims, 2),
                "expected_payout_lakh": exp_payout,
            }
        )

    # Uncertainty Band: 80% Confidence Interval via Parametric Bootstrap of Cox Coefficients
    rng = np.random.RandomState(seed)
    coef_hat = cph.params_.values
    cov_matrix = cph.variance_matrix_.values

    # Draw perturbed coefficient vectors
    coef_draws = rng.multivariate_normal(mean=coef_hat, cov=cov_matrix, size=n_bootstrap)

    # Compute baseline cumulative hazard H_0(t)
    base_cum_haz = cph.baseline_cumulative_hazard_
    X_design = model_df[trained_feature_cols].values

    bootstrap_reserves = []
    bootstrap_claims = []

    for draw_idx in range(n_bootstrap):
        b_vec = coef_draws[draw_idx]
        partial_hazards = np.exp(np.dot(X_design, b_vec))

        draw_unit_claims = np.zeros(n_units)
        for i in range(n_units):
            c_admin = int(admin_censor_series[i])
            if c_admin in base_cum_haz.index:
                h0_val = float(base_cum_haz.loc[c_admin].iloc[0])
            else:
                idx = np.argmin(np.abs(base_cum_haz.index.values - c_admin))
                h0_val = float(base_cum_haz.iloc[idx, 0])

            s_val = np.exp(-h0_val * partial_hazards[i])
            draw_unit_claims[i] = max(0.0, min(1.0, 1.0 - s_val))

        total_claims_draw = np.sum(draw_unit_claims)
        total_reserve_draw = np.sum(draw_unit_claims * sum_insured_series * loss_severity)
        bootstrap_claims.append(total_claims_draw)
        bootstrap_reserves.append(total_reserve_draw)

    band_lower_claim = float(np.percentile(bootstrap_claims, 10))
    band_upper_claim = float(np.percentile(bootstrap_claims, 90))
    band_lower_reserve = float(np.percentile(bootstrap_reserves, 10))
    band_upper_reserve = float(np.percentile(bootstrap_reserves, 90))

    # Naive Baseline Comparison: Fixed Historical Loss Ratio
    naive_baseline_reserve_lakh = total_sum_insured_lakh * NAIVE_BASELINE_LOSS_RATIO
    under_reserve_gap_lakh = expected_reserve_lakh - naive_baseline_reserve_lakh
    under_reserve_pct = (under_reserve_gap_lakh / naive_baseline_reserve_lakh) * 100.0

    return {
        "scenario": asdict(scenario),
        "assumptions": {
            "loss_severity_pct": round(loss_severity * 100.0, 1),
            "sum_insured_unit": "INR Lakh per notified area unit",
            "loss_severity_note": (
                "ASSUMPTION: 60% loss severity relative to Sum Insured on claim trigger."
            ),
            "naive_baseline_loss_ratio_pct": round(NAIVE_BASELINE_LOSS_RATIO * 100.0, 1),
        },
        "portfolio_summary": {
            "n_insured_units": n_units,
            "total_sum_insured_lakh": round(total_sum_insured_lakh, 2),
            "total_sum_insured_crore": round(total_sum_insured_lakh / 100.0, 2),
        },
        "expected_claims": {
            "point_estimate": round(expected_cumulative_claims, 2),
            "claim_rate_pct": round((expected_cumulative_claims / n_units) * 100.0, 2),
            "ci_80_lower": round(band_lower_claim, 2),
            "ci_80_upper": round(band_upper_claim, 2),
        },
        "reserve_requirement": {
            "point_estimate_lakh": round(expected_reserve_lakh, 2),
            "point_estimate_crore": round(expected_reserve_lakh / 100.0, 2),
            "ci_80_lower_lakh": round(band_lower_reserve, 2),
            "ci_80_upper_lakh": round(band_upper_reserve, 2),
            "ci_80_lower_crore": round(band_lower_reserve / 100.0, 2),
            "ci_80_upper_crore": round(band_upper_reserve / 100.0, 2),
        },
        "naive_baseline_comparison": {
            "naive_baseline_reserve_lakh": round(naive_baseline_reserve_lakh, 2),
            "naive_baseline_reserve_crore": round(naive_baseline_reserve_lakh / 100.0, 2),
            "reserve_gap_lakh": round(under_reserve_gap_lakh, 2),
            "reserve_gap_crore": round(under_reserve_gap_lakh / 100.0, 2),
            "under_reserved_pct": round(under_reserve_pct, 1),
            "verdict": (
                "UNDER-RESERVED: Historical loss ratio fails to cover El Niño hazard shift."
                if under_reserve_gap_lakh > 0
                else "ADEQUATELY RESERVED: Historical loss ratio provides sufficient buffer."
            ),
        },
        "temporal_windows": window_results,
        "data_source": "synthetic",
    }


def compare_all_scenarios(portfolio_df: pd.DataFrame) -> Dict[str, Any]:
    """Execute scenario stress tests across Neutral, Moderate, and Strong El Niño."""
    results = {}
    for key, scen in SCENARIOS_CONFIG.items():
        results[key] = aggregate_portfolio_reserves(portfolio_df, scenario=scen)
    return results


def compute_claim_prob_parameter_uncertainty(
    cph: CoxPHFitter,
    model_df: pd.DataFrame,
    trained_feature_cols: List[str],
    c_admin_days: int,
    n_bootstrap: int = 500,
    seed: int = 42,
) -> Tuple[float, float]:
    """Compute 80% asymptotic parameter-uncertainty interval [P10, P90] from coefficient draws.

    Boundary: Reflects estimation error in Cox coefficients only.
    Excludes uncertainty in loss severity or commercial loading factor.
    """
    rng = np.random.RandomState(seed)
    coef_hat = cph.params_.values
    cov_matrix = cph.variance_matrix_.values

    coef_draws = rng.multivariate_normal(mean=coef_hat, cov=cov_matrix, size=n_bootstrap)
    base_cum_haz = cph.baseline_cumulative_hazard_
    X_design = model_df[trained_feature_cols].values[0]

    if c_admin_days in base_cum_haz.index:
        h0_val = float(base_cum_haz.loc[c_admin_days].iloc[0])
    else:
        idx = np.argmin(np.abs(base_cum_haz.index.values - c_admin_days))
        h0_val = float(base_cum_haz.iloc[idx, 0])

    partial_hazards = np.exp(np.dot(coef_draws, X_design))
    probs = 1.0 - np.exp(-h0_val * partial_hazards)
    p_lower = float(np.percentile(probs, 10)) * 100.0
    p_upper = float(np.percentile(probs, 90)) * 100.0
    return round(max(0.1, p_lower), 2), round(min(100.0, p_upper), 2)
