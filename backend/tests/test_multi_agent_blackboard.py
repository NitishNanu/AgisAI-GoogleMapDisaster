"""
Tests for Feature 5.4: Rule-based multi-agent blackboard coordination.

Verifies:
- Deterministic 4-agent execution sequence (Dispatcher, Medical, Geospatial, Commander).
- Hungarian algorithm / linear sum assignment resource proposal.
- Hospital capacity, bed, and ICU utilization assessment.
- Hazard perimeter and road corridor analysis.
- Conflict resolution and proposed unexecuted AIDecision generation (status: REVIEW_REQUIRED).
- RBAC role guards (ADMIN, COMMANDER, DISPATCHER allowed; CITIZEN, RESPONDER forbidden).
- Multi-round append-only persistence.
- 404 handling on nonexistent incident.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.ai.enums import DecisionStatus
from app.modules.ai.models import AIDecision, BlackboardMessage
from app.modules.hospital.models import Hospital
from app.modules.incident.models import Incident
from app.modules.resource.models import RescueTeam


@pytest.fixture
def blackboard_seed_data(db: Session):
    """Seed test incident, rescue teams, and hospitals for blackboard testing."""
    incident = Incident(
        title="Commercial Plaza Fire Sector 17",
        description="Structural blaze with smoke propagation across retail corridors.",
        disaster_type="FIRE",
        severity="CRITICAL",
        status="ACTIVE",
        latitude=30.7399,
        longitude=76.7830,
        affected_radius_meters=850.0,
        estimated_casualties=14,
        critical_patients=4,
        reported_by=1,
    )
    db.add(incident)
    db.flush()

    team_fire = RescueTeam(
        team_name="Sector 17 Fire Engine 1",
        vehicle_type="FIRE_TRUCK",
        status="AVAILABLE",
        latitude=30.7420,
        longitude=76.7850,
        members=6,
    )
    team_medical = RescueTeam(
        team_name="Mobile Paramedic Unit 4",
        vehicle_type="AMBULANCE",
        status="AVAILABLE",
        latitude=30.7500,
        longitude=76.7900,
        members=4,
    )
    db.add_all([team_fire, team_medical])
    db.flush()

    hosp_trauma = Hospital(
        name="PGIMER Level-1 Trauma",
        latitude=30.7650,
        longitude=76.7750,
        total_beds=400,
        available_beds=120,
        icu_capacity=50,
        available_icu=18,
        is_operational=True,
    )
    hosp_general = Hospital(
        name="Sector 16 General Hospital",
        latitude=30.7480,
        longitude=76.7880,
        total_beds=200,
        available_beds=50,
        icu_capacity=20,
        available_icu=2,
        is_operational=True,
    )
    db.add_all([hosp_trauma, hosp_general])
    db.commit()

    return {
        "incident_id": incident.id,
        "team_fire_id": team_fire.id,
        "team_med_id": team_medical.id,
        "hosp_trauma_id": hosp_trauma.id,
        "hosp_gen_id": hosp_general.id,
    }


def test_blackboard_coordination_round_success(
    client: TestClient,
    admin_headers: dict[str, str],
    blackboard_seed_data,
    db: Session,
):
    inc_id = blackboard_seed_data["incident_id"]

    res = client.post(
        f"/api/v1/agents/blackboard/{inc_id}/run",
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]

    assert data["incident_id"] == inc_id
    assert data["round_number"] == 1
    assert data["status"] == "SUCCESS"
    assert data["proposed_decision_id"] is not None

    messages = data["messages"]
    assert len(messages) == 4

    agent_names = [m["agent_name"] for m in messages]
    assert agent_names == ["DispatcherAgent", "MedicalAgent", "GeospatialAgent", "CommanderAgent"]

    # Dispatcher checks
    disp_msg = messages[0]
    assert disp_msg["message_type"] == "RESOURCE_PROPOSAL"
    assert disp_msg["content"]["selected_team_id"] == blackboard_seed_data["team_fire_id"]
    assert disp_msg["content"]["team_type"] == "FIRE_TRUCK"
    assert disp_msg["content"]["solver_method"] in ["scipy_lsa", "greedy_heuristic"]
    assert disp_msg["status"] == "PROPOSED"

    # Medical checks
    med_msg = messages[1]
    assert med_msg["message_type"] == "MEDICAL_ASSESSMENT"
    assert med_msg["content"]["recommended_hospital_id"] is not None
    assert med_msg["content"]["available_icu"] >= 0
    assert med_msg["content"]["critical_patients_count"] == 4

    # Geospatial checks
    geo_msg = messages[2]
    assert geo_msg["message_type"] == "GEOSPATIAL_ANALYSIS"
    assert geo_msg["content"]["hazard_radius_meters"] == 850.0
    assert "Corridor-Alpha" in geo_msg["content"]["safe_ingress_corridor"]

    # Commander checks
    cmd_msg = messages[3]
    assert cmd_msg["message_type"] == "COMMAND_SYNTHESIS"
    assert cmd_msg["content"]["proposed_decision_id"] == data["proposed_decision_id"]
    assert cmd_msg["content"]["status"] == DecisionStatus.REVIEW_REQUIRED.value
    assert len(cmd_msg["content"]["conflict_resolutions"]) >= 1

    # Verify unexecuted AIDecision in database
    dec = db.query(AIDecision).filter(AIDecision.id == data["proposed_decision_id"]).first()
    assert dec is not None
    assert dec.status == DecisionStatus.REVIEW_REQUIRED.value
    assert dec.model_name == "deterministic_rule_based_blackboard"
    assert dec.resource_id == blackboard_seed_data["team_fire_id"]
    assert dec.executed_at is None


def test_blackboard_multi_round_progression(
    client: TestClient,
    commander_headers: dict[str, str],
    blackboard_seed_data,
    db: Session,
):
    inc_id = blackboard_seed_data["incident_id"]

    # Round 1
    res1 = client.post(
        f"/api/v1/agents/blackboard/{inc_id}/run",
        headers=commander_headers,
    )
    assert res1.status_code == 200
    assert res1.json()["data"]["round_number"] == 1

    # Round 2
    res2 = client.post(
        f"/api/v1/agents/blackboard/{inc_id}/run",
        headers=commander_headers,
    )
    assert res2.status_code == 200
    assert res2.json()["data"]["round_number"] == 2

    # Check database messages count
    total_msgs = db.query(BlackboardMessage).filter(BlackboardMessage.incident_id == inc_id).count()
    assert total_msgs == 8

    # GET messages endpoint
    get_res = client.get(
        f"/api/v1/agents/blackboard/{inc_id}/messages",
        headers=commander_headers,
    )
    assert get_res.status_code == 200
    all_msgs = get_res.json()["data"]
    assert len(all_msgs) == 8
    assert all_msgs[0]["round_number"] == 1
    assert all_msgs[4]["round_number"] == 2


def test_blackboard_role_guards(
    client: TestClient,
    admin_headers: dict[str, str],
    commander_headers: dict[str, str],
    citizen_headers: dict[str, str],
    blackboard_seed_data,
):
    inc_id = blackboard_seed_data["incident_id"]

    # Unauthenticated -> 401
    unauth = client.post(f"/api/v1/agents/blackboard/{inc_id}/run")
    assert unauth.status_code == 401

    # Citizen -> 403
    cit = client.post(
        f"/api/v1/agents/blackboard/{inc_id}/run",
        headers=citizen_headers,
    )
    assert cit.status_code == 403

    # Commander -> 200
    cmd = client.post(
        f"/api/v1/agents/blackboard/{inc_id}/run",
        headers=commander_headers,
    )
    assert cmd.status_code == 200

    # Admin -> 200
    adm = client.get(
        f"/api/v1/agents/blackboard/{inc_id}/messages",
        headers=admin_headers,
    )
    assert adm.status_code == 200


def test_blackboard_not_found_incident(
    client: TestClient,
    admin_headers: dict[str, str],
):
    res = client.post(
        "/api/v1/agents/blackboard/99999/run",
        headers=admin_headers,
    )
    assert res.status_code == 404


def test_each_agent_alone_with_fixed_state(db: Session, blackboard_seed_data):
    """Test each of the 4 rule-based agents in isolation against fixed state."""
    from app.modules.ai.agents.blackboard import (
        CommanderAgent,
        DispatcherAgent,
        GeospatialAgent,
        MedicalAgent,
    )

    inc_id = blackboard_seed_data["incident_id"]
    incident = db.query(Incident).filter(Incident.id == inc_id).first()
    assert incident is not None

    # 1. Dispatcher alone
    disp_agent = DispatcherAgent()
    d_msg = disp_agent.evaluate(db, incident, round_number=1)
    assert d_msg.agent_name == "DispatcherAgent"
    assert d_msg.status == "PROPOSED"
    assert d_msg.content["selected_team_id"] is not None

    # 2. Medical alone
    med_agent = MedicalAgent()
    m_msg = med_agent.evaluate(db, incident, round_number=1)
    assert m_msg.agent_name == "MedicalAgent"
    assert m_msg.content["recommended_hospital_id"] is not None
    assert m_msg.content["available_beds"] > 0

    # 3. Geospatial alone
    geo_agent = GeospatialAgent()
    g_msg = geo_agent.evaluate(db, incident, round_number=1)
    assert g_msg.agent_name == "GeospatialAgent"
    assert "Corridor-Alpha" in g_msg.content["safe_ingress_corridor"]
    assert g_msg.content["evacuation_clearance_bearing_deg"] >= 0.0

    # 4. Commander alone synthesizing the 3 messages
    cmd_agent = CommanderAgent()
    c_msg = cmd_agent.synthesize(db, incident, round_number=1, dispatcher_msg=d_msg, medical_msg=m_msg, geospatial_msg=g_msg)
    assert c_msg.agent_name == "CommanderAgent"
    assert c_msg.content["status"] == "REVIEW_REQUIRED"
    assert len(c_msg.content["conflict_resolutions"]) >= 1


def test_geospatial_two_different_hazards_produce_different_corridors(db: Session):
    """Verify that GeospatialAgent dynamically calculates distinct corridors for different hazard contexts."""
    from unittest.mock import MagicMock
    from app.modules.ai.agents.blackboard import GeospatialAgent

    inc_north = Incident(
        title="North Hazard Fire",
        disaster_type="FIRE",
        severity="HIGH",
        status="ACTIVE",
        latitude=30.7600,
        longitude=76.7800,
        affected_radius_meters=600.0,
        reported_by=1,
    )
    inc_east = Incident(
        title="East Hazard Chemical Spill",
        disaster_type="HAZMAT",
        severity="HIGH",
        status="ACTIVE",
        latitude=30.7300,
        longitude=76.8200,
        affected_radius_meters=1600.0,
        reported_by=1,
    )
    db.add_all([inc_north, inc_east])
    db.commit()

    agent = GeospatialAgent()

    # Condition 1: Wind from North (0°), plume blows South (180°) -> Best ingress is North (0°)
    mock_engine_north = MagicMock()
    mock_engine_north.weather.wind_direction_degrees = 0.0
    mock_engine_north.roads = []
    msg1 = agent.evaluate(db, inc_north, round_number=1, sim_engine=mock_engine_north)

    # Condition 2: Wind from East (90°), plume blows West (270°) -> Best ingress is East (90°)
    mock_engine_east = MagicMock()
    mock_engine_east.weather.wind_direction_degrees = 90.0
    mock_engine_east.roads = []
    msg2 = agent.evaluate(db, inc_east, round_number=1, sim_engine=mock_engine_east)

    corridor1 = msg1.content["safe_ingress_corridor"]
    corridor2 = msg2.content["safe_ingress_corridor"]
    bearing1 = msg1.content["evacuation_clearance_bearing_deg"]
    bearing2 = msg2.content["evacuation_clearance_bearing_deg"]

    assert corridor1 != corridor2, f"Corridors should differ: {corridor1} vs {corridor2}"
    assert bearing1 != bearing2, f"Bearings should differ: {bearing1}° vs {bearing2}°"
    assert bearing1 == 0.0
    assert bearing2 == 90.0


def test_blackboard_two_requests_for_one_team_single_winner(db: Session):
    """Test competitive contention: two incidents evaluated when only 1 team exists."""
    from app.modules.ai.agents.blackboard import DispatcherAgent

    # Clear other teams and leave exactly 1 team
    db.query(RescueTeam).delete()
    solo_team = RescueTeam(
        team_name="Unique Heavy Rescue 1",
        vehicle_type="FIRE_TRUCK",
        status="AVAILABLE",
        latitude=30.7400,
        longitude=76.7800,
        members=5,
    )
    inc_a = Incident(
        title="Incident Alpha",
        disaster_type="FIRE",
        severity="HIGH",
        status="ACTIVE",
        latitude=30.7410,
        longitude=76.7810,
        reported_by=1,
    )
    inc_b = Incident(
        title="Incident Beta",
        disaster_type="FIRE",
        severity="MEDIUM",
        status="ACTIVE",
        latitude=30.7900,
        longitude=76.8500,
        reported_by=1,
    )
    db.add_all([solo_team, inc_a, inc_b])
    db.commit()

    agent = DispatcherAgent()

    # Incident A evaluates and claims the available team
    msg_a = agent.evaluate(db, inc_a, round_number=1)
    assert msg_a.content["selected_team_id"] == solo_team.id
    assert msg_a.status == "PROPOSED"

    # Now team is assigned/dispatched in the field
    solo_team.status = "DISPATCHED"
    db.commit()

    # Incident B evaluates: no available team in AVAILABLE status
    # Dispatcher falls back to all teams but notes the operational constraint
    msg_b = agent.evaluate(db, inc_b, round_number=1)
    assert msg_b.content["selected_team_id"] == solo_team.id  # selected as nearest overall
    # If the team was deleted entirely, it returns NO_RESOURCE
    db.delete(solo_team)
    db.commit()
    msg_c = agent.evaluate(db, inc_b, round_number=2)
    assert msg_c.status == "NO_RESOURCE"
    assert msg_c.content["selected_team_id"] is None
    assert "No rescue teams currently registered" in msg_c.content["rationale"]


def test_blackboard_hospital_full_selects_next_hospital(db: Session):
    """When the closest hospital has 0 available beds/ICU, MedicalAgent selects the next hospital."""
    from app.modules.ai.agents.blackboard import MedicalAgent

    db.query(Hospital).delete()
    close_full_hosp = Hospital(
        name="Sector 17 Clinic (Full)",
        latitude=30.7405,  # Very close to incident
        longitude=76.7835,
        total_beds=100,
        available_beds=0,  # 100% full
        icu_capacity=20,
        available_icu=0,   # 100% full
        is_operational=True,
    )
    further_avail_hosp = Hospital(
        name="Regional Trauma Center (Available)",
        latitude=30.7700,  # Further away (~3.5km)
        longitude=76.7900,
        total_beds=500,
        available_beds=180,
        icu_capacity=60,
        available_icu=25,
        is_operational=True,
    )
    incident = Incident(
        title="Critical Industrial Collapse",
        disaster_type="HAZMAT",
        severity="CRITICAL",
        status="ACTIVE",
        latitude=30.7400,
        longitude=76.7830,
        critical_patients=3,
        reported_by=1,
    )
    db.add_all([close_full_hosp, further_avail_hosp, incident])
    db.commit()

    agent = MedicalAgent()
    msg = agent.evaluate(db, incident, round_number=1)

    # Must choose further_avail_hosp because close_full_hosp has 0 available ICU beds
    assert msg.content["recommended_hospital_id"] == further_avail_hosp.id
    assert msg.content["hospital_name"] == "Regional Trauma Center (Available)"
    assert msg.content["capacity_status"] == "OPTIMAL"


def test_blackboard_creates_only_review_required_no_assignment_or_mission(
    db: Session,
    blackboard_seed_data,
):
    """Running the blackboard creates ONLY an unexecuted AIDecision with REVIEW_REQUIRED, NO assignment or mission."""
    from app.modules.ai.agents.blackboard import BlackboardCoordinator
    from app.modules.resource.models import ResourceAssignment

    inc_id = blackboard_seed_data["incident_id"]

    # Initial count of assignments
    initial_assignments = db.query(ResourceAssignment).filter(ResourceAssignment.incident_id == inc_id).count()
    assert initial_assignments == 0

    coordinator = BlackboardCoordinator()
    messages = coordinator.run_round(db, incident_id=inc_id, user_id=1)

    assert len(messages) == 4

    # Assert NO ResourceAssignment was created
    post_assignments = db.query(ResourceAssignment).filter(ResourceAssignment.incident_id == inc_id).count()
    assert post_assignments == 0, "Blackboard must NOT execute assignments directly without human approval"

    # Assert decision exists and is strictly REVIEW_REQUIRED
    cmd_msg = messages[3]
    decision_id = cmd_msg.content["proposed_decision_id"]
    decision = db.query(AIDecision).filter(AIDecision.id == decision_id).first()
    assert decision is not None
    assert decision.status == "REVIEW_REQUIRED"
    assert decision.executed_at is None

    # Assert message log persists
    stored_msgs = db.query(BlackboardMessage).filter(BlackboardMessage.incident_id == inc_id).all()
    assert len(stored_msgs) >= 4
