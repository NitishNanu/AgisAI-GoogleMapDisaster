"""
Tests for PyTorch LSTM Forecaster (F-17):
- Loading weights safely with weights_only=True
- Multi-horizon forecast output structure (+5m, +15m, +30m, +60m)
- Additive 'method' field ('lstm' | 'analytic')
- Deterministic reproducibility
- Graceful analytic fallback when weights are missing
- API endpoint /api/v1/ml/forecast/series integration
"""

from pathlib import Path
import pytest
from app.modules.ml_intelligence.lstm_forecaster import LSTMDisasterForecaster


def test_lstm_forecaster_weights_loaded():
    """Verify that LSTMDisasterForecaster loads trained weights safely."""
    forecaster = LSTMDisasterForecaster.get_instance()
    assert forecaster._has_trained_weights is True
    assert forecaster._model is not None
    assert forecaster.metadata is not None
    assert forecaster.metadata.get("is_synthetic") is True
    assert "benchmark_evaluation" in forecaster.metadata


def test_lstm_forecaster_multi_horizon_output():
    """Verify multi-horizon output keys and sensible values."""
    forecaster = LSTMDisasterForecaster.get_instance()
    history = [
        {"casualties": 10.0, "critical": 2.0, "radius_meters": 500.0, "active_teams": 3.0},
        {"casualties": 12.0, "critical": 3.0, "radius_meters": 550.0, "active_teams": 3.0},
        {"casualties": 15.0, "critical": 4.0, "radius_meters": 620.0, "active_teams": 4.0},
    ]

    res = forecaster.forecast_trajectory(history=history)

    assert res["engine"] == "PyTorch-LSTM-v1"
    assert res["method"] == "lstm"
    assert res["horizons_minutes"] == [5, 15, 30, 60]

    for hz in ["5m", "15m", "30m", "60m"]:
        assert hz in res["forecast_casualties"]
        assert hz in res["forecast_radius_meters"]
        assert res["forecast_casualties"][hz] >= 0.0
        assert res["forecast_radius_meters"][hz] >= 50.0


def test_lstm_forecaster_deterministic_output():
    """Verify that predictions on identical inputs produce identical deterministic forecasts."""
    forecaster = LSTMDisasterForecaster.get_instance()
    history = [
        {"casualties": 20.0, "critical": 5.0, "radius_meters": 800.0, "active_teams": 2.0},
        {"casualties": 25.0, "critical": 6.0, "radius_meters": 900.0, "active_teams": 2.0},
    ]

    res1 = forecaster.forecast_trajectory(history=history)
    res2 = forecaster.forecast_trajectory(history=history)

    assert res1["forecast_casualties"] == res2["forecast_casualties"]
    assert res1["forecast_radius_meters"] == res2["forecast_radius_meters"]


def test_lstm_forecaster_analytic_fallback():
    """Verify graceful analytic fallback when weights are missing."""
    fake_path = Path("non_existent_lstm_weights.pt")
    forecaster = LSTMDisasterForecaster(weights_path=fake_path)

    assert forecaster._has_trained_weights is False
    assert forecaster._model is None

    res = forecaster.forecast_trajectory(history=[], baseline_casualties=15.0, baseline_radius=600.0)

    assert res["engine"] == "Analytic-Recurrent-Ensemble"
    assert res["method"] == "analytic"
    assert "5m" in res["forecast_casualties"]
    assert res["forecast_casualties"]["5m"] > 15.0


def test_lstm_forecast_api_endpoint(client, citizen_token: str):
    """Verify /api/v1/ml/forecast/series endpoint returns 200 with additive fields."""
    headers = {"Authorization": f"Bearer {citizen_token}"}
    payload = {
        "history": [
            {"casualties": 10.0, "critical": 2.0, "radius_meters": 500.0, "active_teams": 2.0},
            {"casualties": 13.0, "critical": 3.0, "radius_meters": 560.0, "active_teams": 2.0},
        ],
        "baseline_casualties": 10.0,
        "baseline_radius_meters": 500.0,
    }

    resp = client.post("/api/v1/ml/forecast/series", json=payload, headers=headers)
    assert resp.status_code == 200
    data = resp.json()["data"]

    assert "forecast_casualties" in data
    assert "forecast_radius_meters" in data
    assert data["method"] in ["lstm", "analytic"]
    assert data["engine"] in ["PyTorch-LSTM-v1", "Analytic-Recurrent-Ensemble"]
