"""Benchmark comparison: Survival Analysis (Cox-PH) vs Binary Logistic Regression.

Compares statistical discrimination while articulating the fundamental actuarial
advantages of time-to-event survival modelling over binary cross-sectional classifiers.
"""

from typing import Any, Dict

import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.feature_engineering import build_features
from backend.ml.train import prepare_cox_training_dataframe


def run_benchmark_comparison(policies_df: pd.DataFrame | None = None) -> Dict[str, Any]:
    """Compare Cox Proportional Hazards against a baseline Logistic Regression model.

    Evaluated on a held-out temporal split:
    - Train: 1990-2014 (25 years)
    - Test: 2015-2023 (9 years)
    """
    if policies_df is None:
        policies_df = load_policies_dataset()

    feats = build_features(policies_df)
    model_df, feature_cols = prepare_cox_training_dataframe(feats)

    # Temporal split
    train_mask = feats["year"] <= 2014
    test_mask = feats["year"] >= 2015

    X_train = model_df.loc[train_mask, feature_cols]
    y_train = model_df.loc[train_mask, "event"]
    X_test = model_df.loc[test_mask, feature_cols]
    y_test = model_df.loc[test_mask, "event"]

    # 1. Fit Binary Logistic Regression
    clf = LogisticRegression(max_iter=1000, random_state=42)
    clf.fit(X_train, y_train)
    y_pred_proba_train = clf.predict_proba(X_train)[:, 1]
    y_pred_proba_test = clf.predict_proba(X_test)[:, 1]

    logreg_auc_train = float(roc_auc_score(y_train, y_pred_proba_train))
    logreg_auc_test = float(roc_auc_score(y_test, y_pred_proba_test))

    # 2. Fit Cox Proportional Hazards on same train split
    train_cox_df = model_df[train_mask].copy()
    test_cox_df = model_df[test_mask].copy()

    from lifelines import CoxPHFitter

    cph = CoxPHFitter(penalizer=0.001)
    cph.fit(train_cox_df, duration_col="duration_days", event_col="event")

    cox_cindex_train = float(cph.score(train_cox_df, scoring_method="concordance_index"))
    cox_cindex_test = float(cph.score(test_cox_df, scoring_method="concordance_index"))

    # Also compute partial hazard risk score AUC for fair comparison
    test_risk_scores = cph.predict_partial_hazard(test_cox_df)
    cox_auc_test = float(roc_auc_score(y_test, test_risk_scores))

    return {
        "metrics_comparison": {
            "logistic_regression": {
                "train_roc_auc": round(logreg_auc_train, 4),
                "test_roc_auc": round(logreg_auc_test, 4),
            },
            "cox_proportional_hazards": {
                "train_concordance_index": round(cox_cindex_train, 4),
                "test_concordance_index": round(cox_cindex_test, 4),
                "test_binary_risk_auc": round(cox_auc_test, 4),
            },
        },
        "actuarial_methodology_comparison": {
            "comparability_caveat": (
                "ROC-AUC and Harrell's Concordance Index are NOT directly interchangeable. "
                "ROC-AUC evaluates cross-sectional binary discrimination at a fixed horizon, "
                "treating an early vegetative loss (day 25) identically to a late loss (day 150). "
                "In contrast, Harrell's C-index evaluates rank concordance of event timing "
                "across pairs of records while properly handling right-censored intervals."
            ),
            "key_advantages_of_survival_analysis": [
                {
                    "dimension": "Loss Timing vs Binary Event",
                    "logistic_regression": "Predicts claim occurrence (0/1). Ignores crop stage.",
                    "survival_analysis": (
                        "Models exact time-to-loss T. Allows reserving actuaries to distinguish "
                        "early-season adversity from late terminal yield shortfall."
                    ),
                },
                {
                    "dimension": "Censoring Handling",
                    "logistic_regression": (
                        "Treats administrative harvest cutoff and early dropout as non-events (0), "
                        "biasing risk downward."
                    ),
                    "survival_analysis": (
                        "Mathematically conditions on survival up to censoring time C without "
                        "distorting underlying hazard."
                    ),
                },
                {
                    "dimension": "Dynamic Reserving",
                    "logistic_regression": "Static single payout probability.",
                    "survival_analysis": (
                        "Generates full survival curves S(t) and instantaneous hazard h(t), "
                        "enabling weekly liquidity adjustments as monsoon anomalies unfold."
                    ),
                },
            ],
        },
        "data_source": "synthetic",
    }
