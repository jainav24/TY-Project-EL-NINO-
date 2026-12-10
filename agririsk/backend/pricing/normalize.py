"""Canonical Normalisation Utilities for AgriRisk AI.

Provides single-source-of-truth normalisation for crops, seasons, and districts
across all API, pricing, ML, and database layers.
"""

from __future__ import annotations

import re
from typing import Optional

from backend.data.dgp_config import dgp_config

# Canonical crop names in DGP
CROP_CANONICAL_MAP = {
    "soybean": "Soybean",
    "cotton": "Cotton",
    "pigeon pea": "Pigeon Pea",
    "pigeon_pea": "Pigeon Pea",
    "pigeon-pea": "Pigeon Pea",
    "pigeonpea": "Pigeon Pea",
    "tur": "Pigeon Pea",
    "arhar": "Pigeon Pea",
    "jowar": "Jowar",
    "sorghum": "Jowar",
    "rice": "Rice",
    "paddy": "Rice",
    "gram": "Gram",
    "chickpea": "Gram",
    "chana": "Gram",
    "wheat": "Wheat",
}

# Canonical seasons
SEASON_CANONICAL_MAP = {
    "kharif": "Kharif",
    "rabi": "Rabi",
}

# Canonical districts (12 pilot districts in Maharashtra)
DISTRICT_CANONICAL_MAP = {d.strip().lower(): d for d in dgp_config.districts}


def normalize_crop(crop: Optional[str]) -> str:
    """Return canonical crop name or raise ValueError if unrecognized."""
    if not crop or not isinstance(crop, str):
        raise ValueError("Crop name must be a non-empty string.")
    cleaned = re.sub(r"[\s\-_]+", " ", crop.strip().lower())
    if cleaned in CROP_CANONICAL_MAP:
        return CROP_CANONICAL_MAP[cleaned]
    # Check direct case-insensitive match on dgp_config crops
    for canonical in dgp_config.crops:
        if canonical.lower() == crop.strip().lower():
            return canonical
    raise ValueError(f"Unrecognized crop: '{crop}'. Supported: {list(dgp_config.crops.keys())}")


def normalize_season(season: Optional[str]) -> str:
    """Return canonical season ('Kharif' or 'Rabi') or raise ValueError."""
    if not season or not isinstance(season, str):
        raise ValueError("Season must be a non-empty string.")
    cleaned = season.strip().lower()
    if cleaned in SEASON_CANONICAL_MAP:
        return SEASON_CANONICAL_MAP[cleaned]
    raise ValueError(f"Unrecognized season: '{season}'. Supported: ['Kharif', 'Rabi']")


def normalize_district(district: Optional[str]) -> str:
    """Return canonical pilot district name or raise ValueError."""
    if not district or not isinstance(district, str):
        raise ValueError("District must be a non-empty string.")
    cleaned = district.strip().lower()
    if cleaned in DISTRICT_CANONICAL_MAP:
        return DISTRICT_CANONICAL_MAP[cleaned]
    raise ValueError(f"Unrecognized district: '{district}'. Supported: {dgp_config.districts}")


def normalize_crop_season(crop: Optional[str], season: Optional[str]) -> tuple[str, str]:
    """Jointly normalize crop and season, enforcing valid season for season-locked crops."""
    c = normalize_crop(crop)
    kharif_crops = {
        cr for _, cr, seas in dgp_config.district_crop_season_tuples if seas == "Kharif"
    }
    rabi_crops = {
        cr for _, cr, seas in dgp_config.district_crop_season_tuples if seas == "Rabi"
    }
    rabi_only = rabi_crops - kharif_crops
    kharif_only = kharif_crops - rabi_crops
    s = normalize_season(season) if season else ("Rabi" if c in rabi_only else "Kharif")
    # Gram and Wheat are Rabi only
    if c in rabi_only and s != "Rabi":
        raise ValueError(f"Crop '{c}' is only cultivated in 'Rabi' season, got '{s}'.")
    # Rice, Cotton, Pigeon Pea, Soybean are Kharif only in the calibrated geography
    if c in kharif_only and s != "Kharif":
        raise ValueError(
            f"Crop '{c}' is only cultivated in 'Kharif' season in pilot geography, got '{s}'."
        )
    return c, s
