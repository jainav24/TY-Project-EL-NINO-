"""Contract tests and integration checks for all AgriRisk AI API endpoints."""

from fastapi.testclient import TestClient

from backend.main import app

client = TestClient(app)


def test_health_contract():
    """GET /health must return 200 with data_source_note."""
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "data_source_note" in data


def test_portfolio_risk_endpoint():
    """GET /portfolio/risk must return hazard rankings and baseline vs current claims."""
    res = client.get("/portfolio/risk?season=Kharif&state=Maharashtra")
    assert res.status_code == 200
    data = res.json()

    assert data["state"] == "Maharashtra"
    assert data["season"] == "Kharif"
    assert "current_enso_phase" in data
    assert "district_rankings" in data
    assert len(data["district_rankings"]) == 12
    assert data["data_source"] == "synthetic"
    assert data["model_version"] == "0.2.0"

    first_dist = data["district_rankings"][0]
    assert "hazard_multiplier" in first_dist
    assert "baseline_expected_claims" in first_dist
    assert "current_enso_expected_claims" in first_dist

    # Regression test: district multipliers must vary based on district covariates
    multipliers = [d["hazard_multiplier"] for d in data["district_rankings"]]
    assert len(set(multipliers)) > 1, f"Multipliers must vary; got {multipliers[0]}"
    assert max(multipliers) > min(multipliers)


def test_what_if_endpoint_valid():
    """POST /what-if must calculate reserve estimate, 80% band, and 30-day windows."""
    payload = {
        "district": "Akola",
        "crop": "Soybean",
        "scenario": "moderate",
        "portfolio_size": 100,
        "sum_insured_inr": 45000000.0,
    }
    res = client.post("/what-if", json=payload)
    assert res.status_code == 200
    data = res.json()

    assert data["district"] == "Akola"
    assert data["crop"] == "Soybean"
    assert data["scenario_applied"] == "Moderate El Niño"
    assert "reserve_requirement" in data
    assert data["reserve_requirement"]["point_estimate_lakh"] > 0
    assert "ci_80_lower_lakh" in data["reserve_requirement"]
    assert "temporal_windows" in data
    assert len(data["temporal_windows"]) >= 5
    assert len(data["representative_survival_curve"]) > 0
    assert data["data_source"] == "synthetic"


def test_what_if_validation_error():
    """POST /what-if must return 422 for invalid scenario or portfolio_size."""
    # Invalid scenario
    bad_scen = {
        "district": "Akola",
        "crop": "Soybean",
        "scenario": "super_catastrophic",
        "portfolio_size": 100,
        "sum_insured_inr": 45000000.0,
    }
    res = client.post("/what-if", json=bad_scen)
    assert res.status_code == 422
    assert "error" in res.json()

    # Negative portfolio size
    neg_p = {
        "district": "Akola",
        "crop": "Soybean",
        "scenario": "neutral",
        "portfolio_size": -5,
        "sum_insured_inr": 45000000.0,
    }
    res = client.post("/what-if", json=neg_p)
    assert res.status_code == 422


def test_unknown_district_and_crop_404():
    """POST /what-if and GET /advisory must return 404 for unknown district or crop."""
    # Unknown district
    res1 = client.post(
        "/what-if",
        json={
            "district": "Atlantis",
            "crop": "Soybean",
            "scenario": "neutral",
            "portfolio_size": 50,
            "sum_insured_inr": 1000000.0,
        },
    )
    assert res1.status_code == 404
    assert "error" in res1.json()

    # Unknown crop
    res2 = client.post(
        "/what-if",
        json={
            "district": "Akola",
            "crop": "VanillaBeans",
            "scenario": "neutral",
            "portfolio_size": 50,
            "sum_insured_inr": 1000000.0,
        },
    )
    assert res2.status_code == 404

    # Advisory 404
    res3 = client.get("/advisory/Atlantis/Soybean")
    assert res3.status_code == 404


def test_farmer_advisory_endpoint():
    """GET /advisory/{district}/{crop} must return agronomic guidance and risk level."""
    res = client.get("/advisory/Akola/Soybean")
    assert res.status_code == 200
    data = res.json()

    assert data["district"] == "Akola"
    assert data["crop"] == "Soybean"
    assert data["climate_hazard_level"] in ("Low", "Moderate", "Elevated", "Severe")
    assert len(data["agronomic_recommendations"]) >= 3
    assert "critical_vulnerability_window_days" in data
    assert data["data_source"] == "synthetic"


def test_model_card_endpoint():
    """GET /model/card must return specifications, hazard ratios, and limitations."""
    res = client.get("/model/card")
    assert res.status_code == 200
    data = res.json()

    assert "Cox Proportional Hazards" in data["model_type"]
    assert len(data["hazard_ratios"]) > 0
    assert "validation_metrics" in data
    assert len(data["known_limitations"]) >= 3
    assert data["data_source"] == "synthetic"


def test_missing_model_503():
    """Endpoints requiring model must return 503 if model is missing or disabled."""
    app.state.simulate_missing_model = True
    try:
        res = client.post(
            "/what-if",
            json={
                "district": "Akola",
                "crop": "Soybean",
                "scenario": "neutral",
                "portfolio_size": 10,
                "sum_insured_inr": 500000.0,
            },
        )
        assert res.status_code == 503
        assert "error" in res.json()
    finally:
        app.state.simulate_missing_model = False


def test_chat_with_mocked_gemini(monkeypatch):
    """POST /chat must explain metrics and reject hallucinated numbers."""

    # 1. Normal compliant response
    def mock_generate_compliant(*args, **kwargs):
        class MockResp:
            text = "Under the moderate scenario, the expected claims are 15.81%."

        return MockResp()

    monkeypatch.setattr("google.genai.models.Models.generate_content", mock_generate_compliant)

    res = client.post(
        "/chat",
        json={
            "query": "What is my claim rate?",
            "audience": "insurer",
            "context_type": "what_if",
            "context_params": {
                "district": "Akola",
                "crop": "Soybean",
                "scenario": "moderate",
                "portfolio_size": 100,
                "sum_insured_inr": 45000000.0,
            },
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["explanation_source"] in ("gemini", "template_fallback")

    # 2. Hallucination test: Mock returns an ungrounded number (e.g. 987654.32)
    def mock_generate_hallucinated(*args, **kwargs):
        class MockResp:
            text = "Your reserve requirement will surge to 987654.32 Crore!"

        return MockResp()

    monkeypatch.setattr("google.genai.models.Models.generate_content", mock_generate_hallucinated)

    res_halluc = client.post(
        "/chat",
        json={
            "query": "Tell me the reserve.",
            "audience": "insurer",
            "context_type": "what_if",
            "context_params": {
                "district": "Akola",
                "crop": "Soybean",
                "scenario": "moderate",
                "portfolio_size": 100,
                "sum_insured_inr": 45000000.0,
            },
        },
    )
    assert res_halluc.status_code == 200
    data_halluc = res_halluc.json()
    assert data_halluc["explanation_source"] == "template_fallback"
    assert "Audit Notice" in data_halluc["reply"] or "Template Fallback" in data_halluc["reply"]
