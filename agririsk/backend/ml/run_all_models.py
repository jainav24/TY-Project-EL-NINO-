"""Orchestration script to train, evaluate, benchmark, and export metrics.json.

Saves all validated metrics to data/processed/metrics.json with data_source='synthetic'.
"""

import json
from typing import Any, Dict

from backend.config import settings
from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.benchmark import run_benchmark_comparison
from backend.ml.evaluate import (
    build_hazard_ratio_table,
    evaluate_calibration,
    evaluate_temporal_and_spatial_splits,
    test_proportional_hazards,
)
from backend.ml.kaplan_meier import compute_stratified_km
from backend.ml.train import train_and_persist_cox_model


def run_full_ml_pipeline() -> Dict[str, Any]:
    """Execute complete modeling and validation pipeline and persist metrics.json."""
    policies_df = load_policies_dataset()

    # 1. Kaplan-Meier Curves & Log-Rank Test
    km_results = compute_stratified_km(policies_df)

    # 2. Train Cox-PH with Penalizer Grid Search
    train_res = train_and_persist_cox_model(policies_df, save_model=True)
    cph = train_res["model"]
    model_df = train_res["model_df"]
    train_metadata = train_res["metadata"]

    # 3. Splits Evaluation (Temporal & Spatial)
    splits_eval = evaluate_temporal_and_spatial_splits(
        policies_df, penalizer=train_metadata["optimal_penalizer"]
    )

    # 4. Proportional Hazards Schoenfeld Test
    ph_test_res = test_proportional_hazards(cph, model_df)

    # 5. Calibration at 60, 90, 120 Days
    calibration_res = evaluate_calibration(cph, model_df, check_days=[60, 90, 120])

    # 6. Hazard Ratio Table
    hr_table = build_hazard_ratio_table(cph)

    # 7. Benchmark against Binary Logistic Regression
    benchmark_res = run_benchmark_comparison(policies_df)

    # Assemble comprehensive metrics artifact
    metrics_payload = {
        "dataset_summary": {
            "total_records": int(len(policies_df)),
            "total_events": int(policies_df["event"].sum()),
            "overall_event_rate": round(float(policies_df["event"].mean()), 4),
            "overall_censoring_rate": round(1.0 - float(policies_df["event"].mean()), 4),
            "median_follow_up_days": int(policies_df["duration_days"].median()),
        },
        "training_metadata": train_metadata,
        "splits_concordance": splits_eval,
        "proportional_hazards_test": ph_test_res,
        "calibration_by_horizon": calibration_res,
        "hazard_ratios": hr_table,
        "kaplan_meier_strata": km_results["strata"],
        "kaplan_meier_logrank": km_results["logrank_test"],
        "benchmark_comparison": benchmark_res["metrics_comparison"],
        "data_source": "synthetic",
    }

    metrics_path = settings.DATA_DIR / "processed" / "metrics.json"
    metrics_path.parent.mkdir(parents=True, exist_ok=True)
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    return metrics_payload


if __name__ == "__main__":
    run_full_ml_pipeline()
