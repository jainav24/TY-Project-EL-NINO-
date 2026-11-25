"""Key Scientific Validation Test: DGP Coefficient Recovery under Cox Proportional Hazards.

Verifies that the estimated parameters from the fitted Cox-PH model match the
ground-truth DGP coefficients within 2 standard errors: |beta_hat - beta_true| <= 2 * SE.
"""

from lifelines import CoxPHFitter

from backend.data.dgp_config import dgp_config
from backend.data.synthetic_claims import load_policies_dataset
from backend.ml.feature_engineering import build_features
from backend.ml.train import prepare_cox_training_dataframe


def test_dgp_coefficient_recovery():
    """Assert recovered Cox-PH coefficients are within 2 SE of ground-truth parameters."""
    policies_df = load_policies_dataset(seed=42)
    feats = build_features(policies_df)
    model_df, _ = prepare_cox_training_dataframe(feats)

    # Fit unpenalized Cox-PH on full dataset for unbiased parameter recovery
    cph = CoxPHFitter(penalizer=0.0001)
    cph.fit(model_df, duration_col="duration_days", event_col="event")

    summary = cph.summary

    # Ground truth mapping from dgp_config.py
    true_betas = {
        "lagged_oni": dgp_config.beta_lagged_oni,  # +0.45
        "antecedent_rf_dev": dgp_config.beta_antecedent_rf,  # -0.015
        "irrigated_fraction": dgp_config.beta_irrigated_fraction,  # -0.75
        "season_rabi": dgp_config.beta_season_rabi,  # -0.20
    }

    comparison_results = []
    print("\n" + "=" * 80)
    hdr = f"{'Covariate':<18} | {'True':<8} | {'Beta Hat':<8} | {'SE':<7} | {'Diff/SE':<7} | Status"
    print(hdr)
    print("=" * 80)

    all_passed = True
    for cov_name, true_beta in true_betas.items():
        assert cov_name in summary.index, f"Covariate {cov_name} missing from Cox summary"
        row = summary.loc[cov_name]
        beta_hat = float(row["coef"])
        se = float(row["se(coef)"])

        diff = abs(beta_hat - true_beta)
        ratio = diff / se
        passed = ratio <= 2.0

        status_str = "PASS (<= 2 SE)" if passed else "FAIL (> 2 SE)"
        if not passed:
            all_passed = False

        row_str = (
            f"{cov_name:<20} | {true_beta:<10.4f} | {beta_hat:<10.4f} | "
            f"{se:<8.4f} | {ratio:<8.2f} | {status_str}"
        )
        print(row_str)

        comparison_results.append(
            {
                "covariate": cov_name,
                "true_beta": true_beta,
                "beta_hat": round(beta_hat, 4),
                "std_error": round(se, 4),
                "abs_difference": round(diff, 4),
                "ratio_diff_se": round(ratio, 2),
                "recovered": passed,
            }
        )

    print("=" * 95)

    assert all_passed, "One or more DGP coefficients were not recovered within 2 standard errors."
