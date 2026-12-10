"""Data-Generating Process (DGP) Configuration for AgriRisk AI.

Defines the ground-truth parameters, pilot geography, crop combinations,
and survival distribution specifications for simulated PMFBY crop-season records.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class CropConfig:
    crop_name: str
    admin_censor_days: int  # Physiological maturity / harvest cutoff
    beta_crop: float  # Hazard ratio log-multiplier relative to Soybean baseline


@dataclass(frozen=True)
class DGPConfig:
    # Pilot Geography: 12 rain-fed Maharashtra districts (Vidarbha & Marathwada)
    districts: List[str] = field(
        default_factory=lambda: [
            "Akola",
            "Amravati",
            "Buldhana",
            "Yavatmal",
            "Wardha",
            "Nagpur",
            "Chhatrapati Sambhaji Nagar",
            "Jalna",
            "Beed",
            "Nanded",
            "Parbhani",
            "Latur",
        ]
    )

    # Temporal range: 34 crop years
    start_year: int = 1990
    end_year: int = 2023
    dgp_version: str = "1.0.0"
    temporal_holdout_train_label: str = "1990–2014"
    temporal_holdout_test_label: str = "2015–2023"
    spatial_holdout_train_districts: int = 8
    spatial_holdout_test_districts: int = 4
    spatial_holdout_districts: List[str] = field(
        default_factory=lambda: ["Beed", "Nanded", "Parbhani", "Latur"]
    )

    # Baseline Weibull hazard parameters: h_0(t) = lambda * rho * t^(rho - 1)
    # Shape rho > 1: increasing hazard as crop advances through flowering/grain filling
    weibull_rho: float = 1.4
    weibull_lambda: float = 0.00015

    # True regression coefficients (beta) in h(t|x) = h_0(t) * exp(x'beta)
    beta_lagged_oni: float = 0.45  # +0.45 per unit ONI anomaly (El Niño elevates hazard)
    beta_antecedent_rf: float = -0.015  # -0.015 per % rainfall deviation (deficit elevates hazard)
    beta_irrigated_fraction: float = -0.75  # Irrigation buffers moisture stress
    beta_season_rabi: float = -0.20  # Rabi lower baseline hazard vs Kharif

    # Crop parameters: (crop_name, admin_censor_days, beta_crop)
    # Soybean is the reference baseline category (beta = 0.0)
    crops: Dict[str, CropConfig] = field(
        default_factory=lambda: {
            "Soybean": CropConfig("Soybean", 105, 0.0),
            "Cotton": CropConfig("Cotton", 165, 0.15),
            "Pigeon Pea": CropConfig("Pigeon Pea", 160, -0.10),
            "Jowar": CropConfig("Jowar", 115, -0.30),
            "Rice": CropConfig("Rice", 135, 0.20),
            "Gram": CropConfig("Gram", 110, -0.15),
            "Wheat": CropConfig("Wheat", 120, -0.10),
        }
    )

    # Realistic district x crop x season allocations: (district, crop_name, season)
    # 76 combinations/year -> 76 * 34 = 2,584 total units (1,564 Kharif + 1,020 Rabi)
    # Jowar appears in BOTH Kharif and Rabi, ensuring season is non-collinear with crop dummies.
    district_crop_season_tuples: List[Tuple[str, str, str]] = field(
        default_factory=lambda: [
            # Soybean: All 12 districts (Kharif, 12)
            ("Akola", "Soybean", "Kharif"),
            ("Amravati", "Soybean", "Kharif"),
            ("Buldhana", "Soybean", "Kharif"),
            ("Yavatmal", "Soybean", "Kharif"),
            ("Wardha", "Soybean", "Kharif"),
            ("Nagpur", "Soybean", "Kharif"),
            ("Chhatrapati Sambhaji Nagar", "Soybean", "Kharif"),
            ("Jalna", "Soybean", "Kharif"),
            ("Beed", "Soybean", "Kharif"),
            ("Nanded", "Soybean", "Kharif"),
            ("Parbhani", "Soybean", "Kharif"),
            ("Latur", "Soybean", "Kharif"),
            # Cotton: All 12 districts (Kharif, 12)
            ("Akola", "Cotton", "Kharif"),
            ("Amravati", "Cotton", "Kharif"),
            ("Buldhana", "Cotton", "Kharif"),
            ("Yavatmal", "Cotton", "Kharif"),
            ("Wardha", "Cotton", "Kharif"),
            ("Nagpur", "Cotton", "Kharif"),
            ("Chhatrapati Sambhaji Nagar", "Cotton", "Kharif"),
            ("Jalna", "Cotton", "Kharif"),
            ("Beed", "Cotton", "Kharif"),
            ("Nanded", "Cotton", "Kharif"),
            ("Parbhani", "Cotton", "Kharif"),
            ("Latur", "Cotton", "Kharif"),
            # Pigeon Pea (Tur): All 12 districts (Kharif, 12)
            ("Akola", "Pigeon Pea", "Kharif"),
            ("Amravati", "Pigeon Pea", "Kharif"),
            ("Buldhana", "Pigeon Pea", "Kharif"),
            ("Yavatmal", "Pigeon Pea", "Kharif"),
            ("Wardha", "Pigeon Pea", "Kharif"),
            ("Nagpur", "Pigeon Pea", "Kharif"),
            ("Chhatrapati Sambhaji Nagar", "Pigeon Pea", "Kharif"),
            ("Jalna", "Pigeon Pea", "Kharif"),
            ("Beed", "Pigeon Pea", "Kharif"),
            ("Nanded", "Pigeon Pea", "Kharif"),
            ("Parbhani", "Pigeon Pea", "Kharif"),
            ("Latur", "Pigeon Pea", "Kharif"),
            # Kharif Jowar: Marathwada (6) + West Vidarbha (2) = 8 districts
            ("Chhatrapati Sambhaji Nagar", "Jowar", "Kharif"),
            ("Jalna", "Jowar", "Kharif"),
            ("Beed", "Jowar", "Kharif"),
            ("Nanded", "Jowar", "Kharif"),
            ("Parbhani", "Jowar", "Kharif"),
            ("Latur", "Jowar", "Kharif"),
            ("Akola", "Jowar", "Kharif"),
            ("Yavatmal", "Jowar", "Kharif"),
            # Kharif Rice: Eastern Vidarbha high-rainfall pocket (2 districts)
            ("Nagpur", "Rice", "Kharif"),
            ("Wardha", "Rice", "Kharif"),
            # Rabi Gram (Chickpea): All 12 districts (Rabi, 12)
            ("Akola", "Gram", "Rabi"),
            ("Amravati", "Gram", "Rabi"),
            ("Buldhana", "Gram", "Rabi"),
            ("Yavatmal", "Gram", "Rabi"),
            ("Wardha", "Gram", "Rabi"),
            ("Nagpur", "Gram", "Rabi"),
            ("Chhatrapati Sambhaji Nagar", "Gram", "Rabi"),
            ("Jalna", "Gram", "Rabi"),
            ("Beed", "Gram", "Rabi"),
            ("Nanded", "Gram", "Rabi"),
            ("Parbhani", "Gram", "Rabi"),
            ("Latur", "Gram", "Rabi"),
            # Rabi Wheat: 10 districts (Rabi, 10)
            ("Akola", "Wheat", "Rabi"),
            ("Amravati", "Wheat", "Rabi"),
            ("Buldhana", "Wheat", "Rabi"),
            ("Wardha", "Wheat", "Rabi"),
            ("Nagpur", "Wheat", "Rabi"),
            ("Chhatrapati Sambhaji Nagar", "Wheat", "Rabi"),
            ("Jalna", "Wheat", "Rabi"),
            ("Beed", "Wheat", "Rabi"),
            ("Parbhani", "Wheat", "Rabi"),
            ("Latur", "Wheat", "Rabi"),
            # Rabi Jowar: Marathwada (6) + dry Vidarbha (2) = 8 districts
            ("Chhatrapati Sambhaji Nagar", "Jowar", "Rabi"),
            ("Jalna", "Jowar", "Rabi"),
            ("Beed", "Jowar", "Rabi"),
            ("Nanded", "Jowar", "Rabi"),
            ("Parbhani", "Jowar", "Rabi"),
            ("Latur", "Jowar", "Rabi"),
            ("Akola", "Jowar", "Rabi"),
            ("Buldhana", "Jowar", "Rabi"),
        ]
    )

    # Random censoring rule: 4% of units experience independent random loss-to-follow-up
    random_censor_rate: float = 0.04
    random_censor_min_days: int = 10

    # District fixed effects: Normal(0, 0.15) truncated at +/- 0.25 (Akola reference = 0.0)
    district_fe_std: float = 0.15
    district_fe_trunc: float = 0.25

    # Nominal baseline sowing dates (day of year):
    # Kharif: ~June 20 (day 171) +/- 4 days jitter
    # Rabi: ~October 15 (day 288) +/- 5 days jitter
    kharif_sowing_day: int = 171
    kharif_sowing_jitter: int = 4
    rabi_sowing_day: int = 288
    rabi_sowing_jitter: int = 5


dgp_config = DGPConfig()
