"""District monthly rainfall loader and antecedent departure calculator.

Computes 30-year rolling climatological normals strictly from historical years (y_prior < y_current)
to prevent forward-looking data leakage.
"""

from pathlib import Path
from typing import Dict, Optional

import numpy as np
import pandas as pd

from backend.config import settings
from backend.data.dgp_config import dgp_config

# Baseline annual normal rainfall (mm) by agro-climatic zone in Maharashtra
DISTRICT_ANNUAL_NORMAL: Dict[str, float] = {
    # Eastern/Central Vidarbha (higher monsoon rainfall)
    "Nagpur": 1050.0,
    "Wardha": 950.0,
    "Amravati": 880.0,
    "Yavatmal": 920.0,
    "Akola": 800.0,
    "Buldhana": 780.0,
    # Marathwada (semi-arid rain-shadow belt)
    "Nanded": 890.0,
    "Parbhani": 820.0,
    "Latur": 790.0,
    "Jalna": 710.0,
    "Beed": 670.0,
    "Chhatrapati Sambhaji Nagar": 690.0,
}

# Climatological monthly rainfall fraction of annual total for Maharashtra
# Peak monsoon: June (18%), July (32%), August (26%), September (16%), October (5%), others (3%)
MONTHLY_WEIGHTS: Dict[int, float] = {
    1: 0.005,
    2: 0.005,
    3: 0.010,
    4: 0.010,
    5: 0.015,
    6: 0.180,
    7: 0.320,
    8: 0.260,
    9: 0.155,
    10: 0.040,
    11: 0.010,
    12: 0.005,
}


def get_rainfall_cache_path() -> Path:
    raw_dir = settings.DATA_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    return raw_dir / "district_monthly_rainfall.parquet"


def generate_district_rainfall_series(
    oni_df: Optional[pd.DataFrame] = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate district monthly rainfall linked to ONI anomalies.

    Negative ONI-rainfall correlation: El Niño (+ONI) reduces monsoon rainfall;
    La Niña (-ONI) increases rainfall. District fixed agro-climatic normals applied.
    """
    rng = np.random.RandomState(seed)
    years = list(range(1960, 2024))  # Starts 1960 so 1990 has full 30-year prior baseline
    districts = dgp_config.districts

    # Index ONI by (year, month) if available
    oni_dict = {}
    if oni_df is not None and not oni_df.empty:
        for _, r in oni_df.iterrows():
            oni_dict[(int(r["year"]), int(r["month"]))] = float(r["oni_anomaly"])

    rows = []
    for y in years:
        for m in range(1, 13):
            oni_val = oni_dict.get((y, m), 0.0)
            weight = MONTHLY_WEIGHTS[m]

            # ENSO sensitivity is strongest during monsoon (Jun-Sep)
            enso_factor = -0.15 * oni_val if 6 <= m <= 9 else -0.05 * oni_val

            for dist in districts:
                annual_normal = DISTRICT_ANNUAL_NORMAL.get(dist, 800.0)
                monthly_normal = annual_normal * weight

                # Add noise: log-normal rainfall shock
                noise = rng.normal(0.0, 0.22)
                # Precipitation factor with physical zero lower bound
                factor = max(0.05, 1.0 + enso_factor + noise)
                rainfall_mm = round(float(monthly_normal * factor), 1)

                rows.append(
                    {
                        "district": dist,
                        "year": y,
                        "month": m,
                        "rainfall_mm": rainfall_mm,
                        "oni_anomaly": oni_val,
                        "data_source": "synthetic",
                    }
                )

    df = pd.DataFrame(rows)
    return df


def load_district_rainfall(force_recompute: bool = False) -> pd.DataFrame:
    """Load cached rainfall dataset or generate and cache it."""
    cache_path = get_rainfall_cache_path()
    if not force_recompute and cache_path.exists():
        try:
            return pd.read_parquet(cache_path)
        except Exception:
            pass

    from backend.data.oni import fetch_and_load_oni

    oni_df = fetch_and_load_oni()
    df = generate_district_rainfall_series(oni_df=oni_df)
    df.to_parquet(cache_path, index=False)
    return df


def compute_preseason_rainfall_departure(
    rainfall_df: pd.DataFrame,
    district: str,
    record_year: int,
    sowing_month: int,
    pre_window_months: int = 2,
) -> float:
    """Compute antecedent rainfall % departure from 30-year historical climatological normal.

    CRITICAL LEAKAGE RULE:
    Uses ONLY years strictly before `record_year` (y_hist < record_year).
    The normal is computed over max(record_year - 30, min_year) to record_year - 1.
    """
    # Pre-sowing window months (e.g. for Kharif June sowing: April and May [months 4, 5])
    window_months = [(sowing_month - i - 1) % 12 + 1 for i in range(pre_window_months)]

    # Historical baseline strictly prior to record_year
    start_hist_year = max(1960, record_year - 30)
    end_hist_year = record_year - 1

    hist_mask = (
        (rainfall_df["district"] == district)
        & (rainfall_df["year"] >= start_hist_year)
        & (rainfall_df["year"] <= end_hist_year)
        & (rainfall_df["month"].isin(window_months))
    )
    hist_sub = rainfall_df[hist_mask]
    if hist_sub.empty:
        return 0.0

    # Total historical pre-season rainfall per year
    hist_annual = hist_sub.groupby("year")["rainfall_mm"].sum()
    climatological_normal = float(hist_annual.mean())
    if climatological_normal <= 1.0:
        return 0.0

    # Current year pre-season rainfall
    curr_mask = (
        (rainfall_df["district"] == district)
        & (rainfall_df["year"] == record_year)
        & (rainfall_df["month"].isin(window_months))
    )
    curr_sub = rainfall_df[curr_mask]
    if curr_sub.empty:
        # If record_year has no observed pre-season rainfall yet, assume 0.0% normal departure
        return 0.0

    curr_rainfall = float(curr_sub["rainfall_mm"].sum())

    # Departure as a percentage: (Actual - Normal) / Normal * 100
    departure_pct = ((curr_rainfall - climatological_normal) / climatological_normal) * 100.0
    return round(float(departure_pct), 2)
