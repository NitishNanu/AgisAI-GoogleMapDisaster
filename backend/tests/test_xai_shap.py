import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.modules.ml_intelligence.severity_model import DisasterSeverityModel
from app.modules.ml_intelligence.xai import DisasterXAIExplainer


@pytest.fixture
def auth_headers(client: TestClient):
    # Register/login test commander
    reg_res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "xai_commander@aegis.ai",
            "password": "SecurePassword123!",
            "name": "XAI Commander",
            "role": "COMMANDER",
        },
    )
    if reg_res.status_code == 200:
        token = reg_res.json()["data"]["access_token"]
    else:
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "xai_commander@aegis.ai", "password": "SecurePassword123!"},
        )
        token = login_res.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_shap_additivity():
    """
    Mathematical Additivity Test:
    base_value + sum(contributions) must equal model raw log-odds margin within 1e-4.
    """
    import xgboost as xgb

    model_wrapper = DisasterSeverityModel.get_instance()
    booster = model_wrapper._model.get_booster()
    xai = DisasterXAIExplainer.get_instance()

    test_cases = [
        {"estimated_casualties": 5, "critical_patients": 1, "affected_radius_meters": 200, "wind_speed_kmh": 10, "rainfall_mm": 0, "disaster_type": "FIRE", "priority": 2.0},
        {"estimated_casualties": 25, "critical_patients": 8, "affected_radius_meters": 1200, "wind_speed_kmh": 45, "rainfall_mm": 20, "disaster_type": "FLOOD", "priority": 4.5},
        {"estimated_casualties": 50, "critical_patients": 20, "affected_radius_meters": 2500, "wind_speed_kmh": 70, "rainfall_mm": 80, "disaster_type": "HAZMAT", "priority": 5.0},
    ]

    for tc in test_cases:
        res = xai.explain_prediction(tc)
        assert res["method"] == "TreeSHAP"
        assert res["output_space"] == "log-odds margin"

        features = model_wrapper.extract_features(tc)
        raw_margins = booster.predict(xgb.DMatrix(features), output_margin=True)[0]

        pred_idx = res["predicted_class_index"]
        base_val = res["base_value"]
        contrib_sum = sum(c["contribution"] for c in res["feature_contributions"])

        expected_margin = float(raw_margins[pred_idx])
        computed_margin = base_val + contrib_sum

        diff = abs(computed_margin - expected_margin)
        assert diff < 1e-4, f"Additivity error {diff} exceeded 1e-4 for input {tc}"


def test_shap_version_shape_handling(monkeypatch):
    """
    Test shape handling across SHAP version representations (list of arrays vs 3D array).
    """
    xai = DisasterXAIExplainer.get_instance()
    explainer = xai._get_explainer()

    # Case 1: list of arrays
    payload = {"estimated_casualties": 10, "disaster_type": "FIRE"}
    res1 = xai.explain_prediction(payload)
    assert res1["method"] == "TreeSHAP"
    assert len(res1["feature_contributions"]) == 7

    # Case 2: simulate 3D array return
    orig_shap_values = explainer.shap_values
    try:
        # Mock 3D array (1, 7, 4)
        mock_3d = np.zeros((1, 7, 4), dtype=np.float32)
        mock_3d[0, 0, :] = 0.5
        explainer.shap_values = lambda X: mock_3d

        res2 = xai.explain_prediction(payload)
        assert res2["method"] == "TreeSHAP"
        assert res2["feature_contributions"][0]["contribution"] == 0.5
    finally:
        explainer.shap_values = orig_shap_values


def test_shap_lazy_fallback_when_unavailable(monkeypatch):
    """
    If shap or xgboost is unavailable, return explanation: null with a reason string.
    """
    xai = DisasterXAIExplainer.get_instance()
    monkeypatch.setattr(xai, "_get_explainer", lambda: None)

    res = xai.explain_prediction({"estimated_casualties": 10})
    assert res["explanation"] is None
    assert "TreeSHAP explanation unavailable" in res["reason"]


def test_severity_endpoint_explain_flag(client: TestClient, auth_headers: dict):
    """
    POST /api/v1/ml/severity/predict?explain=true returns additive explanation field.
    """
    payload = {
        "estimated_casualties": 18,
        "critical_patients": 4,
        "affected_radius_meters": 800,
        "disaster_type": "FIRE",
        "wind_speed_kmh": 30.0,
        "rainfall_mm": 0.0,
        "priority": 4.0,
    }

    # 1. explain=false (default): no explanation field
    res_no_explain = client.post("/api/v1/ml/severity/predict", json=payload, headers=auth_headers)
    assert res_no_explain.status_code == 200
    data_no_explain = res_no_explain.json()["data"]
    assert "predicted_severity" in data_no_explain
    assert "explanation" not in data_no_explain

    # 2. explain=true: additive explanation field included
    res_explain = client.post("/api/v1/ml/severity/predict?explain=true", json=payload, headers=auth_headers)
    assert res_explain.status_code == 200
    data_explain = res_explain.json()["data"]
    assert "predicted_severity" in data_explain
    assert "explanation" in data_explain
    exp = data_explain["explanation"]
    assert exp["method"] == "TreeSHAP"
    assert exp["output_space"] == "log-odds margin"
    assert len(exp["feature_contributions"]) == 7
