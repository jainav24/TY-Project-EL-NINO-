"""Regression tests for GET /meta and static non-hardcoding guards across backend/."""

import ast
from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import settings
from backend.data.dgp_config import dgp_config
from backend.main import app
from backend.pricing.config import get_crops_for_season, pricing_config

client = TestClient(app)

BACKEND_ROOT = Path(__file__).resolve().parent.parent
# Modules allowed to declare or import domain config lists/constants
ALLOWED_CONFIG_MODULES = {
    (BACKEND_ROOT / "config.py").resolve(),
    (BACKEND_ROOT / "pricing" / "config.py").resolve(),
    (BACKEND_ROOT / "data" / "dgp_config.py").resolve(),
    (BACKEND_ROOT / "data" / "rainfall.py").resolve(),
    (BACKEND_ROOT / "data" / "irr_fraction.py").resolve(),
    (BACKEND_ROOT / "ml" / "scenarios.py").resolve(),
}

CANONICAL_DISTRICTS = set(dgp_config.districts)
CANONICAL_CROPS = set(dgp_config.crops.keys())
KNOWN_SCHEME_IDS = {
    "PMFBY", "RWBCIS", "STATE_FARMER_SHARE",
    "LG1", "LG2", "LG3", "LG4", "LG5", "LG6", "LG7",
    "LP1", "LP2", "LP3", "LP4",
    "R1", "R2", "R3",
}
CONFIG_MODULE_NAMES = (
    "backend.config",
    "backend.pricing.config",
    "backend.data.dgp_config",
)
CONSTANT_LIST_NAMES = (
    "DISTRICTS",
    "CROPS",
    "CROPS_BY_SEASON",
    "NEUTRAL_CROP_BASELINES",
    "SCHEMES",
)


def test_get_meta_contract_and_cache_headers():
    """GET /meta and GET /api/meta return full typed config metadata with Cache-Control."""
    for path in ("/meta", "/api/meta"):
        res = client.get(path)
        assert res.status_code == 200, res.text
        assert "max-age=" in res.headers.get("cache-control", "")
        data = res.json()

        assert data["data_source"] == pricing_config.data_source
        assert data["model_version"] == pricing_config.model_version
        assert data["pilot_state"] == settings.PILOT_STATE
        assert data["districts"] == list(dgp_config.districts)
        assert data["seasons"] == ["Kharif", "Rabi"]
        assert data["crops_by_season"]["Kharif"] == get_crops_for_season("Kharif")
        assert data["crops_by_season"]["Rabi"] == get_crops_for_season("Rabi")
        assert data["quote_validity_days"] == pricing_config.quote_validity_days
        assert (
            data["sowing_window_limits"]["max_days_ahead"]
            == pricing_config.max_sowing_window_days
        )
        assert (
            data["assumptions"]["loss_severity_pct"]
            == round(pricing_config.loss_severity * 100.0, 2)
        )
        assert (
            data["assumptions"]["loading_pct"]
            == round(pricing_config.premium_loading * 100.0, 2)
        )
        assert (
            data["assumptions"]["farmer_cap_enabled"]
            == pricing_config.farmer_cap_enabled
        )
        assert (
            data["assumptions"]["farmer_cap_per_acre_inr"]
            == pricing_config.farmer_cap_per_acre_inr
        )
        assert len(data["risk_tiers"]) == 3
        assert data["validation"]["area_acres"]["min"] == pricing_config.area_acres_min
        assert data["validation"]["area_acres"]["max"] == pricing_config.area_acres_max
        assert (
            data["validation"]["sum_insured_per_acre_inr"]["min"]
            == pricing_config.sum_insured_per_acre_min_inr
        )
        assert (
            data["validation"]["sum_insured_per_acre_inr"]["max"]
            == pricing_config.sum_insured_per_acre_max_inr
        )
        assert data["validation"]["age"]["min"] == pricing_config.age_min
        assert data["validation"]["age"]["max"] == pricing_config.age_max
        assert (
            data["validation"]["password_len"]["min"]
            == pricing_config.password_min_len
        )
        assert (
            data["validation"]["password_len"]["max"]
            == pricing_config.password_max_len
        )
        assert "latest_observed_oni" in data["climate_banner"]
        assert "latest_observed_oni_period" in data["climate_banner"]
        assert "current_enso_phase" in data["climate_banner"]


def test_no_hardcoded_domain_lists_outside_config():
    """Fail if any module outside config declares or imports domain constant lists."""
    violations = []

    for py_path in BACKEND_ROOT.rglob("*.py"):
        resolved = py_path.resolve()
        if "tests" in resolved.parts or "__pycache__" in resolved.parts:
            continue
        if resolved in ALLOWED_CONFIG_MODULES:
            continue

        rel_path = py_path.relative_to(BACKEND_ROOT)
        source = resolved.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(resolved))

        for node in ast.walk(tree):
            if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
                str_vals = {
                    elt.value
                    for elt in node.elts
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                }
                if len(str_vals & CANONICAL_DISTRICTS) >= 4:
                    matches = sorted(str_vals & CANONICAL_DISTRICTS)
                    violations.append(
                        f"{rel_path}:{node.lineno} literal district list {matches}"
                    )
                if len(str_vals & CANONICAL_CROPS) >= 4:
                    matches = sorted(str_vals & CANONICAL_CROPS)
                    violations.append(
                        f"{rel_path}:{node.lineno} literal crop list {matches}"
                    )
                if len(str_vals & KNOWN_SCHEME_IDS) >= 4:
                    matches = sorted(str_vals & KNOWN_SCHEME_IDS)
                    violations.append(
                        f"{rel_path}:{node.lineno} literal scheme list {matches}"
                    )

            if isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    if alias.name in CONSTANT_LIST_NAMES and node.module not in CONFIG_MODULE_NAMES:
                        violations.append(
                            f"{rel_path}:{node.lineno} imports {alias.name} from {node.module}"
                        )

    assert not violations, (
        "Hardcoded domain lists found outside config:\n" + "\n".join(violations)
    )


def test_routes_has_no_sample_preview_quote():
    """Ensure Q-PREVIEW-AKOLA sample fixture and NEUTRAL_CROP_BASELINES are removed."""
    routes_src = (BACKEND_ROOT / "api" / "routes.py").read_text(encoding="utf-8")
    assert "Q-PREVIEW-AKOLA" not in routes_src
    assert "NEUTRAL_CROP_BASELINES" not in routes_src
