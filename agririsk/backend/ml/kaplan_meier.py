"""Kaplan-Meier survival estimation stratified by ENSO phases.

Computes non-parametric survival curves S(t) with 95% confidence intervals
and log-rank hypothesis tests comparing El Niño, Neutral, and La Niña cohorts.
Returns pure JSON-serializable Python data structures.
"""

from typing import Any, Dict, List

import numpy as np
import pandas as pd
from lifelines import KaplanMeierFitter
from lifelines.statistics import logrank_test, multivariate_logrank_test


def compute_stratified_km(
    df: pd.DataFrame,
    duration_col: str = "duration_days",
    event_col: str = "event",
    strata_col: str = "enso_phase_at_inception",
) -> Dict[str, Any]:
    """Compute Kaplan-Meier survival curves and log-rank statistics stratified by ENSO phase.

    Returns pure dictionary structure:
    {
        "strata": {
            phase_name: {
                "n_observations": int,
                "n_events": int,
                "event_rate": float,
                "median_survival_days": Optional[float],
                "timeline": [
                    {"time_days": int, "survival_prob": float, "ci_lower": float, "ci_upper": float}
                ]
            }
        },
        "logrank_test": {
            "test_statistic": float,
            "p_value": float,
            "degrees_of_freedom": int,
            "is_significant": bool
        },
        "pairwise_tests": {
            "El_Nino_vs_Neutral": {"test_statistic": float, "p_value": float},
            "El_Nino_vs_La_Nina": {"test_statistic": float, "p_value": float},
        }
    }
    """
    if strata_col not in df.columns:
        from backend.ml.feature_engineering import build_features

        df = build_features(df)

    clean_df = df[[duration_col, event_col, strata_col]].dropna().copy()
    phases = [str(p) for p in clean_df[strata_col].unique()]

    strata_results: Dict[str, Any] = {}

    for phase in sorted(phases):
        sub = clean_df[clean_df[strata_col] == phase]
        kmf = KaplanMeierFitter()
        kmf.fit(durations=sub[duration_col], event_observed=sub[event_col], label=phase)

        timeline_points: List[Dict[str, float]] = []
        surv_table = kmf.survival_function_
        ci_table = kmf.confidence_interval_survival_function_

        # Sample at integer days where survival probability changes
        for t in kmf.timeline:
            t_int = int(t)
            s_val = float(surv_table.loc[t, phase])
            ci_low = float(ci_table.iloc[:, 0].loc[t])
            ci_up = float(ci_table.iloc[:, 1].loc[t])
            timeline_points.append(
                {
                    "time_days": t_int,
                    "survival_prob": round(s_val, 4),
                    "ci_lower": round(ci_low, 4),
                    "ci_upper": round(ci_up, 4),
                }
            )

        n_obs = int(len(sub))
        n_ev = int(sub[event_col].sum())
        med_val = kmf.median_survival_time_
        med_days = float(med_val) if np.isfinite(med_val) else None

        strata_results[phase] = {
            "n_observations": n_obs,
            "n_events": n_ev,
            "event_rate": round(n_ev / n_obs, 4) if n_obs > 0 else 0.0,
            "median_survival_days": med_days,
            "timeline": timeline_points,
        }

    # Multivariate log-rank test across all phases
    mv_test = multivariate_logrank_test(
        clean_df[duration_col],
        clean_df[strata_col],
        clean_df[event_col],
    )
    p_val = float(mv_test.p_value)

    # Pairwise tests
    pairwise: Dict[str, Any] = {}
    phase_pairs = [("El Niño", "Neutral"), ("El Niño", "La Niña"), ("Neutral", "La Niña")]
    for p1, p2 in phase_pairs:
        if p1 in phases and p2 in phases:
            sub1 = clean_df[clean_df[strata_col] == p1]
            sub2 = clean_df[clean_df[strata_col] == p2]
            res = logrank_test(
                sub1[duration_col],
                sub2[duration_col],
                sub1[event_col],
                sub2[event_col],
            )
            pairwise[f"{p1}_vs_{p2}"] = {
                "test_statistic": round(float(res.test_statistic), 4),
                "p_value": float(res.p_value),
                "is_significant": bool(res.p_value < 0.05),
            }

    return {
        "strata": strata_results,
        "logrank_test": {
            "test_statistic": round(float(mv_test.test_statistic), 4),
            "p_value": p_val,
            "degrees_of_freedom": int(mv_test.degrees_of_freedom),
            "is_significant": bool(p_val < 0.05),
        },
        "pairwise_tests": pairwise,
    }
