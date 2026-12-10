"""Actuarial rating configuration, risk tier cut-offs, and labelled assumptions.

Central repository for all underwriting and pricing rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

from backend.data.dgp_config import dgp_config
from backend.pricing.normalize import (
    normalize_crop_season,
    normalize_district,
)


@dataclass(frozen=True)
class PricingConfig:
    """Actuarial assumptions, tier cut-offs, and data quality limits."""

    # ── Actuarial assumptions ────────────────────────────────────────────────
    loss_severity: float = 0.60  # 60% average loss on triggered policies
    premium_loading: float = 0.25  # 25% actuarial expense & capital reserve loading

    # ── Proposed Funding Scheme Selection Parameters ──────────────────────────
    # Configured minimum farmer contribution in the proposed model
    farmer_min_share_percent: float = 2.0
    farmer_cap_per_acre_inr: float = 200.0
    farmer_cap_enabled: bool = False

    # Legacy default share fallbacks for backward compatibility
    funding_gov_default_pct: float = 65.0
    funding_private_default_pct: float = 30.0

    # ── Financing / Instalment Parameters ────────────────────────────────────
    instalment_rate_default_pct: float = 4.0  # Annual interest rate default (4.0%)
    instalment_rate_cap_pct: float = 10.0  # Maximum interest rate cap (10.0%)

    # ── Missing & Stale Data Limits ──────────────────────────────────────────
    max_oni_staleness_months: int = 4  # Maximum allowable gap between latest ONI and sowing date
    max_oni_cache_staleness_months: int = 6  # Maximum allowable gap between latest cache row and today
    max_sowing_window_days: int = 120  # Maximum days ahead for prospective sowing date
    backtest_mode: bool = False  # Permit historical sowing dates for backtesting

    # ── Sowing Season Windows (Assumptions) ───────────────────────────────────
    # Kharif sowing: 1 June (month 6, day 1) to 31 October (month 10, day 31)
    # Rabi sowing: 1 November (month 11, day 1) to 31 March (month 3, day 31)
    # 1 April to 31 May is outside both windows
    kharif_start_month: int = 6
    kharif_start_day: int = 1
    kharif_end_month: int = 10
    kharif_end_day: int = 31

    rabi_start_month: int = 11
    rabi_start_day: int = 1
    rabi_end_month: int = 3
    rabi_end_day: int = 31

    # ── Risk Tier Cut-Offs ───────────────────────────────────────────────────
    # Defined on Relative Climate Risk Multiplier (M_i = P_current / P_neutral)
    tier_multiplier_elevated: float = 1.15
    tier_multiplier_high: float = 1.40

    # Absolute trigger probability reference cutoffs (for fallback)
    tier2_prob_cutoff: float = 0.10
    tier3_prob_cutoff: float = 0.18

    # ── Reference baseline claim probabilities under Neutral ENSO (Deprecated test fixture)
    # Held for testing and benchmark comparisons only; quote engine evaluates counterfactual ONI=0 holding directly
    neutral_crop_baselines: Dict[str, float] = field(
        default_factory=lambda: {
            "Soybean": 0.095,
            "Cotton": 0.186,
            "Pigeon Pea": 0.182,
            "Jowar": 0.100,
            "Rice": 0.154,
            "Gram": 0.094,
            "Wheat": 0.098,
        }
    )

    # ── Model & Data Provenance ──────────────────────────────────────────────
    model_version: str = "0.2.0"
    data_source: str = "synthetic"
    model_family: str = "Cox Proportional Hazards"
    quote_validity_days: int = 14
    parameter_uncertainty_band_pct: int = 80
    vulnerability_window_days: str = "Days 60 to 120"
    enso_el_nino_threshold: float = 0.5
    enso_la_nina_threshold: float = -0.5

    # ── Validation & UI Option Bounds (Single Source of Truth) ───────────────
    area_acres_min: float = 0.5
    area_acres_max: float = 100.0
    area_acres_default: float = 5.0
    sum_insured_per_acre_min_inr: float = 10000.0
    sum_insured_per_acre_max_inr: float = 100000.0
    sum_insured_per_acre_default_inr: float = 30000.0
    advisory_oni_severe_threshold: float = 1.5
    advisory_risk_severe_pct: float = 22.5
    advisory_risk_elevated_pct: float = 16.8
    advisory_risk_low_pct: float = 8.2
    advisory_risk_moderate_pct: float = 11.5
    instalments_min: int = 1
    instalments_max: int = 12
    instalments_default: int = 3
    financing_term_options: List[int] = field(default_factory=lambda: [1, 2, 3, 4, 6])
    financing_rate_options: List[Dict[str, Any]] = field(
        default_factory=lambda: [
            {"rate_pct": 0.0, "label": "0.0% (Zero-Interest Extension Scheme)"},
            {"rate_pct": 2.0, "label": "2.0% (Subsidised Priority Sector Rate)"},
            {"rate_pct": 4.0, "label": "4.0% (Default Smallholder Actuarial Rate)"},
            {"rate_pct": 6.0, "label": "6.0% (Standard Agricultural Lending Rate)"},
            {"rate_pct": 10.0, "label": "10.0% (Upper Cap Ceiling)"},
        ]
    )
    custom_scheme_share_min_pct: float = 0.1
    custom_scheme_share_max_pct: float = 100.0
    custom_scheme_name_min_len: int = 3
    custom_scheme_name_max_len: int = 60
    age_min: int = 18
    age_max: int = 100
    password_min_len: int = 10
    password_max_len: int = 128
    full_name_min_len: int = 2
    full_name_max_len: int = 80
    land_ref_max_len: int = 40
    no_land_record_value: str = "No land record (tenant or shared holding)"
    consent_version: str = "v1.0"
    supported_languages: List[str] = field(default_factory=lambda: ["English", "Hindi", "Marathi"])
    gender_options: List[str] = field(
        default_factory=lambda: ["Female", "Male", "Other", "Prefer not to say"]
    )
    what_if_portfolio_size_min: int = 1
    what_if_portfolio_size_max: int = 50000
    what_if_portfolio_size_default: int = 100
    what_if_sum_insured_min_inr: float = 100000.0
    what_if_sum_insured_max_inr: float = 5000000000.0
    what_if_sum_insured_default_inr: float = 45000000.0
    assistant_max_chars: int = 1000
    demo_account_label: str = "Demonstration farmer account"

    # ── Custom Schemes Settings (Part R10 Change 2) ──────────────────────────
    custom_schemes_enabled: bool = True
    max_custom_schemes_per_type: int = 20

    # ── Mandatory Disclosed Assumptions ──────────────────────────────────────
    assumptions: List[str] = field(
        default_factory=lambda: [
            "Loss Severity: Assumed average loss on a claim trigger. Not based on payout data.",
            "Expense Loading: Fixed at 25.0% for administrative costs and capital reserve",
            "Area-Level Rating: Risk evaluated at district x crop level, not individual farm",
            "Survival Horizon: Linear predictor evaluated at harvest maturity",
            "Parameter Uncertainty: Reflects uncertainty in the model coefficients only. It does not include uncertainty in severity, loading or the model itself.",
            "Design rule: Cover is never refused regardless of risk tier",
            "Season Windows: Kharif sowing 1 June to 31 October; Rabi sowing 1 November to 31 March; 1 April to 31 May is outside both windows",
            "Climate Index: NOAA CPC legacy ONI (ERSST.v5), prior to NOAA's February 2026 RONI transition",
            "Neutral Baseline: Evaluated directly from the fitted Cox model for the identical holding with ONI set to 0.0 C",
            "Funding Model: Multi-scheme co-financing architecture (2% minimum, ₹200/acre cap)",
        ]
    )


pricing_config = PricingConfig()
FARMER_MIN_SHARE_PERCENT = pricing_config.farmer_min_share_percent
FARMER_CAP_ENABLED = pricing_config.farmer_cap_enabled


def derive_season_from_sowing_date(sow_dt: date | str) -> str:
    """Derive crop season from sowing date based on configured agricultural windows.

    Windows (Assumptions):
      - Kharif sowing: 1 June to 31 October
      - Rabi sowing: 1 November to 31 March
      - 1 April to 31 May: Outside both windows (raises ValueError)
    """
    if isinstance(sow_dt, str):
        sow_dt = datetime.strptime(sow_dt, "%Y-%m-%d").date()

    m = sow_dt.month
    # Kharif: June (6) to October (10)
    if 6 <= m <= 10:
        return "Kharif"
    # Rabi: November (11) to March (3)
    elif m in (11, 12, 1, 2, 3):
        return "Rabi"
    else:
        # April (4) and May (5)
        raise ValueError("Sowing date is outside the Kharif and Rabi windows")


def get_crops_for_season(season: str) -> List[str]:
    """Return distinct crops that can be priced in the given season from dgp_config."""
    norm_s = season.strip().capitalize()
    crops = set()
    for _, crop, s in dgp_config.district_crop_season_tuples:
        if s.strip().capitalize() == norm_s:
            crops.add(crop)
    return sorted(list(crops))


def validate_crop_season_compatibility(crop: str, season: str) -> None:
    """Validate that the specified crop is grown and calibrated for the given season."""
    allowed = get_crops_for_season(season)
    if crop not in allowed:
        raise ValueError(
            f"Crop '{crop}' is not grown/priced in {season} season. "
            f"Calibrated crops for {season}: {', '.join(allowed)}."
        )


# ── Scheme Catalog Loading & Startup Validation ───────────────────────────────

SCHEMES_FILE_PATH = Path(__file__).resolve().parent / "schemes.yaml"


def load_and_validate_schemes(filepath: Optional[Path] = None) -> Dict[str, Any]:
    """Load and validate the scheme catalog from YAML.

    Fails loudly at startup if schema, uniqueness, verification metadata,
    or entry counts are invalid.
    """
    path = filepath or SCHEMES_FILE_PATH
    if not path.exists():
        raise FileNotFoundError(f"Scheme catalog file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)

    if not isinstance(data, dict):
        raise ValueError("Scheme catalog root must be a dictionary")

    # 1. PMFBY Parameters validation
    pmfby_params = data.get("pmfby_parameters")
    if not isinstance(pmfby_params, dict):
        raise ValueError("Scheme catalog missing 'pmfby_parameters' configuration block")

    crop_categories = pmfby_params.get("crop_categories", {})
    for crop_name in crop_categories:
        if crop_name == "source":
            continue
        if crop_name not in dgp_config.crops:
            raise ValueError(
                f"PMFBY crop category '{crop_name}' is not in DGP calibrated crops: "
                f"{list(dgp_config.crops.keys())}"
            )

    # 2. Section extraction
    official_rules = data.get("official_rules", [])
    gov_proposed = data.get("proposed_government", [])
    priv_proposed = data.get("proposed_private", [])
    reference_only = data.get("reference_only", [])
    linked_programmes = data.get("linked_programmes", [])

    # Validate linked_programmes entries: unique ids, 0 < share <= 100, non-empty real_world_role, verified false, share_basis model_assumption.
    for lp in linked_programmes:
        if not isinstance(lp, dict):
            raise ValueError(f"Invalid linked programme record: {lp}")
        lp_id = lp.get("id")
        if not lp_id or not isinstance(lp_id, str):
            raise ValueError(f"Linked programme missing valid 'id': {lp}")
        role = lp.get("real_world_role")
        if not role or not isinstance(role, str) or not role.strip():
            raise ValueError(f"Linked programme '{lp_id}' missing mandatory non-empty 'real_world_role'")
        if lp.get("verified") is not False:
            raise ValueError(f"Linked programme '{lp_id}' must have verified: false")
        if lp.get("share_basis") != "model_assumption":
            raise ValueError(f"Linked programme '{lp_id}' must have share_basis: 'model_assumption'")
        share = lp.get("share_percent")
        if share is None:
            raise ValueError(f"Linked programme '{lp_id}' missing 'share_percent'")
        try:
            share_val = float(share)
        except (ValueError, TypeError):
            raise ValueError(f"Linked programme '{lp_id}' invalid share_percent: {share}")
        if not (0.0 < share_val <= 100.0):
            raise ValueError(f"Linked programme '{lp_id}' share_percent must be in (0, 100], got {share_val}")

    all_entries = official_rules + gov_proposed + priv_proposed + reference_only + linked_programmes
    seen_ids = set()

    for s in all_entries:
        if not isinstance(s, dict):
            raise ValueError(f"Invalid scheme record: {s}")
        s_id = s.get("id")
        if not s_id or not isinstance(s_id, str):
            raise ValueError(f"Scheme missing valid 'id': {s}")
        if s_id in seen_ids:
            raise ValueError(f"Duplicate scheme id detected: '{s_id}'")
        seen_ids.add(s_id)

        # Source requirement
        if not s.get("source"):
            raise ValueError(f"Scheme '{s_id}' missing mandatory 'source' field")

        # Kind and Origin validation
        kind = s.get("kind")
        if kind not in ("rule", "fixed_share", "info"):
            raise ValueError(f"Scheme '{s_id}' has invalid kind: '{kind}'")

        if kind == "fixed_share":
            share = s.get("share_percent")
            if share is None or not (0.0 < float(share) <= 100.0):
                raise ValueError(f"Scheme '{s_id}' share_percent must be in (0, 100], got {share}")

        # Verification rule: if verified is True, document_name, section, access_date are mandatory
        if s.get("verified") is True:
            doc = s.get("document_name")
            sec = s.get("section")
            acc = s.get("access_date")
            if not doc or not sec or not acc:
                raise ValueError(
                    f"Scheme '{s_id}' is marked verified: true but missing required verification "
                    "metadata (document_name, section, access_date)"
                )

    return data


# Load catalog on module import (fails loudly if invalid)
SCHEMES_CATALOG: Dict[str, Any] = load_and_validate_schemes()


def get_scheme_by_id(
    scheme_id: str,
    db: Any = None,
    catalog: Optional[Dict[str, Any]] = None,
) -> Optional[Dict[str, Any]]:
    """Retrieve a scheme record by unique identifier across all tiers and SQLite."""
    cat = catalog if catalog is not None else SCHEMES_CATALOG

    # 1. Official rules
    for s in cat.get("official_rules", []):
        if s["id"] == scheme_id:
            res = dict(s)
            res["origin"] = "official"
            res["type"] = "government"
            return res

    # 2. Proposed government
    for s in cat.get("proposed_government", []):
        if s["id"] == scheme_id:
            res = dict(s)
            res["origin"] = "proposed"
            return res

    # 3. Proposed private
    for s in cat.get("proposed_private", []):
        if s["id"] == scheme_id:
            res = dict(s)
            res["origin"] = "proposed"
            return res

    # 4. Linked programmes (modelled share)
    for s in cat.get("linked_programmes", []):
        if s["id"] == scheme_id:
            res = dict(s)
            res["origin"] = "linked_real"
            res["share_basis"] = s.get("share_basis", "model_assumption")
            res["tag"] = "Real programme, share is an assumption"
            res["disclaimer"] = (
                "Real-world programme with no standing premium share rule. "
                "Share percentage is an illustrative model assumption."
            )
            return res

    # 5. Reference only
    for s in cat.get("reference_only", []):
        if s["id"] == scheme_id:
            res = dict(s)
            res["origin"] = "reference"
            return res

    # 5. Check custom schemes in SQLite
    owns_db = False
    session = db
    if session is None:
        try:
            from backend.pricing.db import SessionLocal

            session = SessionLocal()
            owns_db = True
        except Exception:
            session = None

    if session is not None:
        try:
            import json

            from backend.pricing.models import CustomSchemeModel

            c_row = (
                session.query(CustomSchemeModel).filter(CustomSchemeModel.id == scheme_id).first()
            )
            if c_row:
                crops = json.loads(c_row.eligible_crops) if c_row.eligible_crops else []
                seasons = json.loads(c_row.eligible_seasons) if c_row.eligible_seasons else []
                districts = json.loads(c_row.eligible_districts) if c_row.eligible_districts else []
                return {
                    "id": c_row.id,
                    "name": c_row.name,
                    "kind": "fixed_share",
                    "type": c_row.type,
                    "share_percent": float(c_row.share_percent),
                    "description": c_row.description or "",
                    "eligible_crops": crops,
                    "eligible_seasons": seasons,
                    "eligible_districts": districts,
                    "verified": False,
                    "source": "User-added, unverified",
                    "origin": "user_added",
                }
        except Exception:
            pass
        finally:
            if owns_db:
                session.close()

    return None


def get_eligible_schemes(
    crop: Optional[str] = None,
    season: Optional[str] = None,
    district: Optional[str] = None,
    db: Any = None,
    catalog: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Filter catalog and custom schemes by crop, season, and district eligibility.

    Rules:
    - Empty, missing, or None eligibility list means eligible for ALL.
    - Uses canonical normalisation for crop, season, and district.
    """
    cat = catalog if catalog is not None else SCHEMES_CATALOG
    # Normalize inputs if provided
    norm_crop: Optional[str] = None
    norm_season: Optional[str] = None
    norm_district: Optional[str] = None

    if crop:
        try:
            norm_crop, _ = normalize_crop_season(crop, season)
        except Exception:
            norm_crop = crop.strip()

    if season:
        try:
            _, norm_season = normalize_crop_season(crop or "Soybean", season)
        except Exception:
            norm_season = season.strip()

    if district:
        try:
            norm_district = normalize_district(district)
        except Exception:
            norm_district = district.strip()

    def is_eligible(s: Dict[str, Any]) -> bool:
        import json

        # 1. Crop eligibility check
        el_crops = s.get("eligible_crops")
        if isinstance(el_crops, str):
            try:
                el_crops = json.loads(el_crops)
            except Exception:
                el_crops = []
        elif el_crops is None:
            el_crops = []

        if el_crops and norm_crop:
            c_low = norm_crop.lower()
            if not any(isinstance(c, str) and c.strip().lower() == c_low for c in el_crops):
                return False

        # 2. Season eligibility check
        el_seasons = s.get("eligible_seasons")
        if isinstance(el_seasons, str):
            try:
                el_seasons = json.loads(el_seasons)
            except Exception:
                el_seasons = []
        elif el_seasons is None:
            el_seasons = []

        if el_seasons and norm_season:
            s_low = norm_season.lower()
            if not any(isinstance(se, str) and se.strip().lower() == s_low for se in el_seasons):
                return False

        # 3. District eligibility check
        el_districts = s.get("eligible_districts")
        if isinstance(el_districts, str):
            try:
                el_districts = json.loads(el_districts)
            except Exception:
                el_districts = []
        elif el_districts is None:
            el_districts = []

        if el_districts and norm_district:
            d_low = norm_district.lower()
            if not any(isinstance(d, str) and d.strip().lower() == d_low for d in el_districts):
                return False

        return True

    # 1. Official rules (Tier 1)
    official_eligible = []
    for s in cat.get("official_rules", []):
        entry = dict(s)
        entry["origin"] = "official"
        entry["type"] = "government"
        entry["disabled"] = not entry.get("parameterized", False)
        if is_eligible(entry):
            official_eligible.append(entry)

    # 2. Linked programmes (modelled share)
    linked_gov_eligible = []
    linked_priv_eligible = []
    for s in cat.get("linked_programmes", []):
        entry = dict(s)
        entry["origin"] = "linked_real"
        entry["share_basis"] = s.get("share_basis", "model_assumption")
        entry["disabled"] = False
        entry["tag"] = "Real programme, share is an assumption"
        entry["disclaimer"] = (
            "Real-world programme with no standing premium share rule. "
            "Share percentage is an illustrative model assumption."
        )
        if is_eligible(entry):
            if entry.get("type") == "government":
                linked_gov_eligible.append(entry)
            else:
                linked_priv_eligible.append(entry)

    # 3. Proposed government schemes (Tier 2)
    gov_proposed_eligible = []
    for s in cat.get("proposed_government", []):
        entry = dict(s)
        entry["origin"] = "proposed"
        entry["type"] = "government"
        entry["disabled"] = False
        if is_eligible(entry):
            gov_proposed_eligible.append(entry)

    # 3. Proposed private schemes (Tier 2)
    priv_proposed_eligible = []
    for s in cat.get("proposed_private", []):
        entry = dict(s)
        entry["origin"] = "proposed"
        entry["type"] = "private"
        entry["disabled"] = False
        if is_eligible(entry):
            priv_proposed_eligible.append(entry)

    # 4. Custom user-added schemes from SQLite
    gov_custom: List[Dict[str, Any]] = []
    priv_custom: List[Dict[str, Any]] = []

    owns_db = False
    session = db
    if session is None:
        try:
            from backend.pricing.db import SessionLocal

            session = SessionLocal()
            owns_db = True
        except Exception:
            session = None

    if session is not None:
        try:
            import json

            from backend.pricing.models import CustomSchemeModel

            custom_rows = (
                session.query(CustomSchemeModel).order_by(CustomSchemeModel.created_at.asc()).all()
            )
            for cr in custom_rows:
                crops = json.loads(cr.eligible_crops) if cr.eligible_crops else []
                seasons = json.loads(cr.eligible_seasons) if cr.eligible_seasons else []
                districts = json.loads(cr.eligible_districts) if cr.eligible_districts else []
                c_dict = {
                    "id": cr.id,
                    "name": cr.name,
                    "kind": "fixed_share",
                    "type": cr.type,
                    "share_percent": float(cr.share_percent),
                    "description": cr.description or "",
                    "eligible_crops": crops,
                    "eligible_seasons": seasons,
                    "eligible_districts": districts,
                    "verified": False,
                    "source": "User-added, unverified",
                    "origin": "user_added",
                    "disabled": False,
                }
                if is_eligible(c_dict):
                    if cr.type == "government":
                        gov_custom.append(c_dict)
                    else:
                        priv_custom.append(c_dict)
        except Exception:
            pass
        finally:
            if owns_db:
                session.close()

    return {
        "version": cat.get("version", "2.0.0"),
        "pmfby_parameters": cat.get("pmfby_parameters", {}),
        "official_rules": official_eligible,
        "linked_programmes": linked_gov_eligible + linked_priv_eligible,
        "government": official_eligible + linked_gov_eligible + gov_proposed_eligible + gov_custom,
        "private": linked_priv_eligible + priv_proposed_eligible + priv_custom,
        "reference_only": cat.get("reference_only", []),
    }
