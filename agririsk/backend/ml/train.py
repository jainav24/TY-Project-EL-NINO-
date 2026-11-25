"""Cox Proportional Hazards model training and cross-validated penalizer tuning.

Persists the trained model, feature metadata, and training diagnostic artifacts.
"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np
import pandas as pd
from lifelines import CoxPHFitter
from lifelines.utils import k_fold_cross_validation

from backend.config import settings
from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.feature_engineering import build_features


def get_models_dir() -> Path:
    models_dir = settings.DATA_DIR.parent / "models"
    models_dir.mkdir(parents=True, exist_ok=True)
    return models_dir


def prepare_cox_training_dataframe(df_features: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Format DataFrame for CoxPHFitter with one-hot encoded crop and district dummies.

    References: Soybean for crop, Akola for district, Kharif for season.
    """
    df = df_features.copy()

    # Create dummy indicators
    crop_dummies = pd.get_dummies(df["crop"], prefix="crop", drop_first=False, dtype=float)
    if "crop_Soybean" in crop_dummies.columns:
        crop_dummies = crop_dummies.drop(columns=["crop_Soybean"])

    dist_dummies = pd.get_dummies(df["district"], prefix="dist", drop_first=False, dtype=float)
    if "dist_Akola" in dist_dummies.columns:
        dist_dummies = dist_dummies.drop(columns=["dist_Akola"])

    season_rabi = (df["season"] == "Rabi").astype(float)

    # Core rating features
    core_df = pd.DataFrame(
        {
            "duration_days": df["duration_days"].astype(float),
            "event": df["event"].astype(int),
            "lagged_oni": df["oni_3m_mean"].astype(float),
            "antecedent_rf_dev": df["preseason_rain_dev_pct"].astype(float),
            "irrigated_fraction": df["irrigated_fraction"].astype(float),
            "season_rabi": season_rabi,
        },
        index=df.index,
    )

    model_df = pd.concat([core_df, crop_dummies, dist_dummies], axis=1)
    feature_cols = [c for c in model_df.columns if c not in ("duration_days", "event")]
    return model_df, feature_cols


def tune_cox_penalizer(
    model_df: pd.DataFrame,
    penalizer_grid: Optional[List[float]] = None,
    k_folds: int = 5,
) -> Tuple[float, List[Dict[str, Any]]]:
    """Tune L2 penalizer for CoxPHFitter via k-fold cross validation on Concordance Index."""
    if penalizer_grid is None:
        penalizer_grid = [0.0, 0.001, 0.01, 0.05, 0.1, 0.2]

    grid_results = []
    best_c_index = -1.0
    best_penalizer = 0.001

    for p in penalizer_grid:
        cph = CoxPHFitter(penalizer=p)
        try:
            scores = k_fold_cross_validation(
                cph,
                model_df,
                duration_col="duration_days",
                event_col="event",
                k=k_folds,
                scoring_method="concordance_index",
            )
            mean_score = float(np.mean(scores))
            std_score = float(np.std(scores))
        except Exception:
            mean_score = 0.50
            std_score = 0.0

        grid_results.append(
            {
                "penalizer": p,
                "mean_c_index": round(mean_score, 4),
                "std_c_index": round(std_score, 4),
            }
        )

        if mean_score > best_c_index:
            best_c_index = mean_score
            best_penalizer = p

    return best_penalizer, grid_results


def train_and_persist_cox_model(
    policies_df: Optional[pd.DataFrame] = None,
    save_model: bool = True,
) -> Dict[str, Any]:
    """Train Cox-PH model, perform penalizer grid search, and persist model artifacts."""
    if policies_df is None:
        policies_df = load_policies_dataset()

    features_df = build_features(policies_df)
    model_df, feature_cols = prepare_cox_training_dataframe(features_df)

    # 1. Cross-validation tuning
    best_penalizer, grid_results = tune_cox_penalizer(model_df)

    # 2. Fit final model with optimal penalizer
    cph = CoxPHFitter(penalizer=best_penalizer)
    cph.fit(model_df, duration_col="duration_days", event_col="event")

    train_c_index = float(cph.concordance_index_)
    log_likelihood = float(cph.log_likelihood_)

    metadata = {
        "trained_at": datetime.now().isoformat(),
        "n_records": int(len(model_df)),
        "n_events": int(model_df["event"].sum()),
        "features": feature_cols,
        "optimal_penalizer": best_penalizer,
        "penalizer_grid_cv": grid_results,
        "train_concordance_index": round(train_c_index, 4),
        "log_likelihood": round(log_likelihood, 2),
        "data_source": "synthetic",
    }

    if save_model:
        models_dir = get_models_dir()
        joblib.dump(cph, models_dir / "cox_model.joblib")
        joblib.dump(metadata, models_dir / "feature_metadata.joblib")

    return {
        "model": cph,
        "metadata": metadata,
        "feature_cols": feature_cols,
        "model_df": model_df,
    }
