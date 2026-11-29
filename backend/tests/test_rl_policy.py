import pytest
from app.modules.ml_intelligence.rl_env import (
    RuleBasedDispatchPolicy,
    PPORLDispatchPolicy,
    TrainedPPODispatchPolicy,
    DisasterResponseGymEnv,
)


def test_rule_based_dispatch_policy_labels():
    """Assert RuleBasedDispatchPolicy outputs honest labels and policy_type."""
    state = {
        "estimated_casualties": 25,
        "critical_patients": 6,
        "affected_radius_meters": 400,
        "disaster_type": "FIRE",
    }
    result = RuleBasedDispatchPolicy.select_action(state)

    assert result["policy"] == "RuleBasedDispatchPolicy-v1"
    assert result["policy_type"] == "rule_based"
    assert "Gymnasium-PPO-Agent-v1" not in result["policy"]
    assert result["action_index"] in RuleBasedDispatchPolicy.ACTION_LABELS
    assert result["recommended_action"] == RuleBasedDispatchPolicy.ACTION_LABELS[result["action_index"]]


def test_deprecated_ppo_alias_backwards_compatibility():
    """Assert deprecated PPORLDispatchPolicy alias points to RuleBasedDispatchPolicy."""
    state = {"estimated_casualties": 5, "critical_patients": 0}
    res1 = RuleBasedDispatchPolicy.select_action(state)
    res2 = PPORLDispatchPolicy.select_action(state)
    assert res1 == res2


def test_trained_ppo_policy_execution_and_fallback(monkeypatch):
    """Test trained PPO policy execution and fallback if weights are absent."""
    state = {"estimated_casualties": 30, "critical_patients": 5, "affected_radius_meters": 600}

    # 1. Real trained model execution
    res = TrainedPPODispatchPolicy.select_action(state)
    assert res["policy_type"] in ("ppo", "rule_based")
    if res["policy_type"] == "ppo":
        assert res["policy"] == "PPO-StableBaselines3-v1"
        assert res["action_index"] in range(5)

    # 2. Test fallback when model is None
    monkeypatch.setattr(TrainedPPODispatchPolicy, "get_model", lambda: None)
    fallback_res = TrainedPPODispatchPolicy.select_action(state)
    assert fallback_res["policy_type"] == "rule_based"
    assert fallback_res["policy"] == "RuleBasedDispatchPolicy-v1"


def test_gym_env_step_and_reward():
    """Test Gymnasium environment dynamics and reward calculation."""
    env = DisasterResponseGymEnv(max_steps=10)
    obs, info = env.reset(seed=42)
    assert obs.shape == (8,)
    assert info["casualties"] == 12.0

    # Step action 4 (multi-agency)
    obs, reward, terminated, truncated, step_info = env.step(4)
    assert step_info["remaining_casualties"] == 0.0
    assert step_info["resolved"] is True
    assert terminated is True
    assert reward > 20.0  # Includes resolution bonus


def test_predictions_recommend_api_contract(client, commander_token: str, db):
    """
    Contract test for POST /api/v1/predictions/recommend:
    Verifies response schema adheres to RLRecommendationResponse contract:
    incident_id, state_vector, recommended_actions, policy_version, ai_metadata.
    """
    from app.modules.incident.models import Incident
    from app.modules.incident.enums import DisasterType, SeverityLevel, IncidentStatus

    # Create test incident
    inc = Incident(
        title="Seismic Rupture North Sector",
        disaster_type=DisasterType.EARTHQUAKE,
        severity=SeverityLevel.CRITICAL,
        status=IncidentStatus.ACTIVE,
        latitude=19.0760,
        longitude=72.8777,
        estimated_casualties=15,
        affected_radius_meters=800.0,
        reported_by=998,
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)

    headers = {"Authorization": f"Bearer {commander_token}"}
    payload = {
        "incident_id": inc.id,
        "active_incident_count": 5,
        "available_team_count": 2,
        "shelter_capacity_percent": 65.0,
    }

    res = client.post("/api/v1/predictions/recommend", json=payload, headers=headers)
    assert res.status_code == 200
    data = res.json()["data"]

    assert data["incident_id"] == inc.id
    assert "state_vector" in data
    assert "recommended_actions" in data
    assert isinstance(data["recommended_actions"], list)
    assert len(data["recommended_actions"]) > 0
    assert "policy_version" in data

    first_act = data["recommended_actions"][0]
    assert "action_type" in first_act
    assert "priority" in first_act
    assert "confidence" in first_act
    assert "rationale" in first_act


def test_trained_ppo_policy_monitor_safety_guard_fallback(monkeypatch):
    """
    Assert that if PPO predicts MONITOR (action 0) when active casualties > 0 or critical > 0,
    the operational safety guard intercepts and falls back to rule-based policy.
    """
    class MockPPO:
        def predict(self, obs, deterministic=True):
            return 0, None  # Returns MONITOR (Action 0)

    monkeypatch.setattr(TrainedPPODispatchPolicy, "get_model", lambda: MockPPO())
    state = {"estimated_casualties": 12, "critical_patients": 3, "affected_radius_meters": 500}
    res = TrainedPPODispatchPolicy.select_action(state)

    assert res["policy_type"] == "rule_based"
    assert res["guard_triggered"] == "monitor_fallback_to_rule_based"
    assert res["action_index"] != 0  # Does not recommend MONITOR when casualties exist


def test_trained_ppo_policy_trivial_incident_taskforce_guard(monkeypatch):
    """
    Assert that if PPO predicts TASKFORCE (action 4) for a trivial incident
    (casualties <= 2 and critical == 0), the operational safety guard intercepts
    and falls back to rule-based policy (action != 4).
    """
    class MockPPO:
        def predict(self, obs, deterministic=True):
            return 4, None  # Returns TASKFORCE (Action 4)

    monkeypatch.setattr(TrainedPPODispatchPolicy, "get_model", lambda: MockPPO())
    # Trivial incident: 1 casualty, 0 critical patients
    state = {"estimated_casualties": 1, "critical_patients": 0, "affected_radius_meters": 100}
    res = TrainedPPODispatchPolicy.select_action(state)

    assert res["policy_type"] == "rule_based"
    assert res["guard_triggered"] == "taskforce_trivial_incident_fallback"
    assert res["action_index"] != 4  # Does NOT recommend multi-agency taskforce for trivial incident


def test_predictions_recommend_api_default_rule_based_and_ppo_opt_in(client, commander_token: str, db):
    """
    Verify POST /api/v1/predictions/recommend:
    - Default policy served is rule-based (policy_version="heuristic-v1").
    - Explicit opt-in policy="ppo" serves experimental PPO (policy_version="ppo-experimental-v1").
    """
    from app.modules.incident.models import Incident
    from app.modules.incident.enums import DisasterType, SeverityLevel, IncidentStatus

    inc = Incident(
        title="Minor Hazard Test Sector",
        disaster_type=DisasterType.FIRE,
        severity=SeverityLevel.LOW,
        status=IncidentStatus.ACTIVE,
        latitude=19.0760,
        longitude=72.8777,
        estimated_casualties=1,
        affected_radius_meters=150.0,
        reported_by=997,
    )
    db.add(inc)
    db.commit()
    db.refresh(inc)

    headers = {"Authorization": f"Bearer {commander_token}"}

    # 1. Default call (no policy specified): serves rule-based
    res_default = client.post("/api/v1/predictions/recommend", json={"incident_id": inc.id}, headers=headers)
    assert res_default.status_code == 200
    data_default = res_default.json()["data"]
    assert data_default["policy_version"] == "heuristic-v1"
    assert data_default["ai_metadata"]["type"] == "heuristic_rl"

    # 2. Opt-in call (policy="ppo"): serves experimental PPO
    res_ppo = client.post(
        "/api/v1/predictions/recommend",
        json={"incident_id": inc.id, "policy": "ppo"},
        headers=headers,
    )
    assert res_ppo.status_code == 200
    data_ppo = res_ppo.json()["data"]
    assert data_ppo["policy_version"] == "ppo-experimental-v1"
    assert data_ppo["ai_metadata"]["type"] == "ppo_experimental"



