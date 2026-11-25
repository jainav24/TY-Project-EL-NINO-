import pytest
from datetime import date, timedelta
from backend.ml.feature_engineering import classify_enso_phase
from backend.main import app
from fastapi.testclient import TestClient

client = TestClient(app)

def test_classify_enso_phase_thresholds():
    """
    Test exact threshold values as required:
    ONI >= 0.5 -> El Nino
    ONI <= -0.5 -> La Nina
    otherwise -> Neutral
    Test at -0.5, -0.49, 0.49, 0.5, 0.77, and 2.0.
    """
    assert classify_enso_phase(-0.5) == "La Nina"
    assert classify_enso_phase(-0.49) == "Neutral"
    assert classify_enso_phase(0.0) == "Neutral"
    assert classify_enso_phase(0.49) == "Neutral"
    assert classify_enso_phase(0.5) == "El Nino"
    assert classify_enso_phase(0.77) == "El Nino"
    assert classify_enso_phase(2.0) == "El Nino"
    assert classify_enso_phase(-1.8) == "La Nina"

def test_sowing_date_rejection_in_past_when_backtest_false(monkeypatch):
    """
    Past sowing date must be rejected when backtest_mode is False.
    """
    import backend.config as backend_cfg
    from backend.pricing.config import pricing_config
    monkeypatch.setattr(backend_cfg.settings, "BACKTEST_MODE", False)
    object.__setattr__(pricing_config, "backtest_mode", False)

    past_date = (date.today() - timedelta(days=10)).isoformat()
    req = {
        "district": "Akola",
        "crop": "Soybean",
        "season": "Kharif",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000,
        "sowing_date": past_date,
    }
    response = client.post("/api/quote", json=req)
    assert response.status_code == 400
    msg = response.json()["error"]["message"]
    assert "in the past" in msg

def test_sowing_date_rejection_beyond_max_window():
    """
    Sowing date > 120 days ahead must be rejected.
    """
    far_future_date = (date.today() + timedelta(days=125)).isoformat()
    req = {
        "district": "Akola",
        "crop": "Soybean",
        "season": "Kharif",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000,
        "sowing_date": far_future_date,
    }
    response = client.post("/api/quote", json=req)
    assert response.status_code == 400
    msg = response.json()["error"]["message"]
    assert "more than 120 days ahead" in msg

def test_sowing_date_backtest_mode_allowed_and_policy_blocked(monkeypatch):
    """
    When BACKTEST_MODE is True in config:
    - past date produces quote with is_backtest=True and label "Backtest, not issuable"
    - issuing policy from this quote is blocked (400)
    """
    import backend.config as backend_cfg
    monkeypatch.setattr(backend_cfg.settings, "BACKTEST_MODE", True)

    past_date = "2024-06-20"
    req = {
        "district": "Akola",
        "crop": "Soybean",
        "season": "Kharif",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000,
        "sowing_date": past_date,
    }
    response = client.post("/api/quote", json=req)
    assert response.status_code == 200
    data = response.json()
    assert data["is_backtest"] is True
    assert data["backtest_label"] == "Backtest, not issuable"
    assert data["quote_validity_days"] == 14
    quote_id = data["quote_id"]

    # Attempt to issue policy
    issue_resp = client.post("/api/policies", json={"quote_id": quote_id})
    assert issue_resp.status_code == 400
    issue_msg = issue_resp.json()["error"]["message"]
    assert "historical backtest quote" in issue_msg or "Backtest, not issuable" in issue_msg

def test_prospective_sowing_date_quote():
    """
    Prospective sowing date within 120 days must succeed, is_backtest=False.
    """
    from backend.pricing.config import derive_season_from_sowing_date
    sow = date.today() + timedelta(days=15)
    future_season = derive_season_from_sowing_date(sow)
    crop = "Wheat" if future_season == "Rabi" else "Soybean"
    req = {
        "district": "Akola",
        "crop": crop,
        "season": future_season,
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000,
        "sowing_date": sow.isoformat(),
    }
    response = client.post("/api/quote", json=req)
    assert response.status_code == 200
    data = response.json()
    assert data["is_backtest"] is False
    assert data["backtest_label"] is None
    assert data["quote_validity_days"] == 14
    assert data["enso_phase"] in ["El Nino", "La Nina", "Neutral"]


def test_season_rejection_for_mismatched_sowing_date():
    """
    2026-11-29 with Kharif must be rejected because late November is in Rabi.
    """
    req = {
        "district": "Akola",
        "crop": "Soybean",
        "season": "Kharif",
        "area_acres": 5.0,
        "sum_insured_per_acre_inr": 30000,
        "sowing_date": "2026-11-29",
    }
    response = client.post("/api/quote", json=req)
    assert response.status_code == 400
    msg = response.json()["error"]["message"]
    assert "falls in the Rabi season" in msg or "Season must match the sowing date" in msg


def test_season_window_boundaries():
    """
    Test calendar window boundary dates:
    - 31 October: Kharif
    - 1 November: Rabi
    """
    from backend.pricing.config import derive_season_from_sowing_date
    assert derive_season_from_sowing_date("2026-10-31") == "Kharif"
    assert derive_season_from_sowing_date("2026-11-01") == "Rabi"
    assert derive_season_from_sowing_date("2027-03-31") == "Rabi"
    assert derive_season_from_sowing_date("2026-06-01") == "Kharif"


def test_april_and_may_sowing_dates_rejected():
    """
    Dates in April and May fall outside Kharif (1 Jun - 31 Oct) and Rabi (1 Nov - 31 Mar).
    """
    import backend.config as backend_cfg
    from backend.pricing.quote import generate_quote
    from backend.pricing.config import PricingConfig

    cfg = PricingConfig(backtest_mode=True)
    with pytest.raises(ValueError) as exc1:
        generate_quote(
            district="Akola",
            crop="Soybean",
            sowing_date="2026-04-15",
            sum_insured=50000.0,
            config=cfg,
        )
    assert "outside the Kharif" in str(exc1.value) and "Rabi" in str(exc1.value)

    with pytest.raises(ValueError) as exc2:
        generate_quote(
            district="Akola",
            crop="Soybean",
            sowing_date="2026-05-20",
            sum_insured=50000.0,
            config=cfg,
        )
    assert "outside the Kharif" in str(exc2.value) and "Rabi" in str(exc2.value)


def test_rabi_only_crop_rejected_in_kharif():
    """
    Gram is a Rabi-only crop; evaluating it for a Kharif sowing date must be rejected.
    """
    from backend.pricing.quote import generate_quote
    from backend.pricing.config import PricingConfig

    cfg = PricingConfig(backtest_mode=True)
    with pytest.raises(ValueError) as exc:
        generate_quote(
            district="Akola",
            crop="Gram",
            sowing_date="2024-06-20",
            sum_insured=50000.0,
            config=cfg,
        )
    assert "Crop 'Gram' is not grown/priced in Kharif season" in str(exc.value)

