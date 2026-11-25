"""Synthetic PMFBY Crop Insurance Claims Generator following the calibrated Weibull DGP.

Generates 2,584 insured notified crop-season area units across 12 Maharashtra districts (1990-2023).
Outputs data/processed/policies.parquet with explicit data_source='synthetic' tagging.
"""

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from backend.config import settings
from backend.data.dgp_config import CropConfig, dgp_config
from backend.data.oni import fetch_and_load_oni
from backend.data.rainfall import compute_preseason_rainfall_departure, load_district_rainfall


def get_processed_policies_path() -> Path:
    proc_dir = settings.DATA_DIR / "processed"
    proc_dir.mkdir(parents=True, exist_ok=True)
    return proc_dir / "policies.parquet"


def generate_synthetic_claims_dataset(seed: int = 42) -> pd.DataFrame:
    """Generate synthetic crop insurance dataset following the approved Weibull DGP."""
    rng = np.random.RandomState(seed)

    # 1. Load ONI and Rainfall bases
    oni_df = fetch_and_load_oni()
    rainfall_df = load_district_rainfall()

    # Create ONI lookup table by (year, month)
    oni_lookup = {}
    for _, r in oni_df.iterrows():
        oni_lookup[(int(r["year"]), int(r["month"]))] = float(r["oni_anomaly"])

    # 2. Draw fixed district effects: Normal(0, 0.15) truncated at [-0.25, +0.25]
    district_fe_dict = {}
    for dist in dgp_config.districts:
        if dist == "Akola":
            fe = 0.0  # Reference baseline
        else:
            val = rng.normal(0.0, dgp_config.district_fe_std)
            fe = float(np.clip(val, -dgp_config.district_fe_trunc, dgp_config.district_fe_trunc))
        district_fe_dict[dist] = round(fe, 4)

    # Base crop irrigation affinities (rainfed base)
    crop_irr_base = {
        "Soybean": 0.08,
        "Cotton": 0.18,
        "Pigeon Pea": 0.05,
        "Jowar": 0.10,
        "Rice": 0.35,
        "Gram": 0.22,
        "Wheat": 0.58,
    }

    records = []
    # 3. Iterate through years and crop-district-season combinations
    for year in range(dgp_config.start_year, dgp_config.end_year + 1):
        for dist, crop_name, season in dgp_config.district_crop_season_tuples:
            crop_cfg: CropConfig = dgp_config.crops[crop_name]

            # Sowing calendar day with small jitter (strictly independent of monsoon)
            if season == "Kharif":
                jitter = rng.randint(
                    -dgp_config.kharif_sowing_jitter, dgp_config.kharif_sowing_jitter + 1
                )
                day_of_year = dgp_config.kharif_sowing_day + jitter
                sowing_dt = date(year, 1, 1) + timedelta(days=day_of_year - 1)
                sowing_month = sowing_dt.month
                # Lagged ONI: 3-month mean ending month before sowing (MAM for June sowing)
                # End month is sowing_month - 1
                end_m = sowing_month - 1
                lag_months = [(year, end_m), (year, end_m - 1), (year, end_m - 2)]
                oni_vals = [oni_lookup.get(ym, 0.0) for ym in lag_months]
                lagged_oni = round(float(np.mean(oni_vals)), 3)
            else:
                # Rabi sowing
                jitter = rng.randint(
                    -dgp_config.rabi_sowing_jitter, dgp_config.rabi_sowing_jitter + 1
                )
                day_of_year = dgp_config.rabi_sowing_day + jitter
                sowing_dt = date(year, 1, 1) + timedelta(days=day_of_year - 1)
                sowing_month = sowing_dt.month
                # Lagged ONI: 3-month mean ending month before sowing (JAS for October sowing)
                end_m = sowing_month - 1
                lag_months = [(year, end_m), (year, end_m - 1), (year, end_m - 2)]
                oni_vals = [oni_lookup.get(ym, 0.0) for ym in lag_months]
                lagged_oni = round(float(np.mean(oni_vals)), 3)

            # Antecedent rainfall departure from historical normal (strictly prior years)
            ant_rf_dev = compute_preseason_rainfall_departure(
                rainfall_df,
                district=dist,
                record_year=year,
                sowing_month=sowing_month,
                pre_window_months=2,
            )

            # Irrigated fraction: crop baseline + district variation + trend (+0.3%/yr) + noise
            irr_base = crop_irr_base.get(crop_name, 0.15)
            yr_trend = 0.003 * (year - dgp_config.start_year)
            irr_noise = rng.normal(0.0, 0.02)
            irrigated_fraction = float(np.clip(irr_base + yr_trend + irr_noise, 0.02, 0.95))
            irrigated_fraction = round(irrigated_fraction, 4)

            # 4. Compute Linear Predictor: x'beta
            # (ONI + Antecedent RF + Irrigation + Season + Crop + District FE)
            season_beta = dgp_config.beta_season_rabi if season == "Rabi" else 0.0
            crop_beta = crop_cfg.beta_crop
            dist_fe = district_fe_dict[dist]

            eta = (
                dgp_config.beta_lagged_oni * lagged_oni
                + dgp_config.beta_antecedent_rf * ant_rf_dev
                + dgp_config.beta_irrigated_fraction * irrigated_fraction
                + season_beta
                + crop_beta
                + dist_fe
            )
            # Hazard multiplier
            hazard_mult = np.exp(eta)

            # 5. Draw Weibull Event Time: T_event = (-ln(U) / (lambda * exp(x'beta)))^(1/rho)
            u = rng.uniform(1e-7, 1.0 - 1e-7)
            numerator = -np.log(u)
            denominator = dgp_config.weibull_lambda * hazard_mult
            t_event = (numerator / denominator) ** (1.0 / dgp_config.weibull_rho)

            # 6. Apply Administrative and Random Censoring
            c_admin = crop_cfg.admin_censor_days

            # 4% random censoring
            is_random_censored = rng.uniform(0.0, 1.0) < dgp_config.random_censor_rate
            if is_random_censored:
                c_random = rng.uniform(dgp_config.random_censor_min_days, c_admin)
            else:
                c_random = 999999.0

            # Observed follow-up time
            censor_time = min(float(c_admin), float(c_random))
            if t_event <= censor_time:
                duration_days = int(np.ceil(t_event))
                event_occurred = 1
                censor_type = "event"
            else:
                duration_days = int(censor_time)
                event_occurred = 0
                is_rand = is_random_censored and c_random < c_admin
                censor_type = "random_censor" if is_rand else "admin_censor"

            # Guaranteed positive duration
            duration_days = max(1, duration_days)

            # Sum insured and claim amount in INR Lakh per notified unit (area-level aggregation)
            base_sum_insured_lakh = {
                "Soybean": 45.0,
                "Cotton": 65.0,
                "Pigeon Pea": 40.0,
                "Jowar": 30.0,
                "Rice": 50.0,
                "Gram": 38.0,
                "Wheat": 48.0,
            }.get(crop_name, 40.0)

            # Modest inflation trend over 34 years
            sum_insured_lakh = round(base_sum_insured_lakh * (1.0 + 0.02 * (year - 1990)), 2)

            if event_occurred:
                # Severity depends on timing: mid-season loss vs terminal loss
                loss_ratio = round(float(np.clip(rng.beta(2.5, 2.0), 0.20, 0.95)), 3)
                claim_amount_lakh = round(sum_insured_lakh * loss_ratio, 2)
            else:
                claim_amount_lakh = 0.0

            p_id = f"POL_{year}_{dist[:3].upper()}_{crop_name[:3].upper()}_{season[0]}"
            records.append(
                {
                    "policy_id": p_id,
                    "district": dist,
                    "crop": crop_name,
                    "season": season,
                    "year": year,
                    "sowing_date": str(sowing_dt),
                    "duration_days": duration_days,
                    "event": event_occurred,
                    "censor_type": censor_type,
                    "admin_censor_days": c_admin,
                    "lagged_oni": lagged_oni,
                    "antecedent_rf_departure": ant_rf_dev,
                    "irrigated_fraction": irrigated_fraction,
                    "district_fe": dist_fe,
                    "sum_insured_lakh": sum_insured_lakh,
                    "claim_amount_lakh": claim_amount_lakh,
                    "data_source": "synthetic",
                }
            )

    df = pd.DataFrame(records)
    return df


def load_policies_dataset(force_recompute: bool = False, seed: int = 42) -> pd.DataFrame:
    """Load or generate cached policies parquet dataset."""
    path = get_processed_policies_path()
    if not force_recompute and path.exists():
        try:
            return pd.read_parquet(path)
        except Exception:
            pass

    df = generate_synthetic_claims_dataset(seed=seed)
    df.to_parquet(path, index=False)
    return df
