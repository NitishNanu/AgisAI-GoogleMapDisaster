"""
AegisAI Multi-Agent Blackboard Module — Deterministic Rule-Based Architecture.

Implements a shared-memory blackboard coordination architecture where specialized
domain agents collaborate iteratively to solve complex disaster incident scenarios:
- DispatcherAgent: Solves optimal resource assignment via Hungarian algorithm (scipy.optimize.linear_sum_assignment).
- MedicalAgent: Analyzes hospital bed capacities, ICU thresholds, and critical patient saturation.
- GeospatialAgent: Evaluates hazard perimeter envelopes, blocked roads, and safe ingress corridors.
- CommanderAgent: Reconciles inter-agent constraints, resolves operational conflicts, and formulates
  an unexecuted AIDecision with status REVIEW_REQUIRED for human-in-the-loop validation.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np
import structlog
from sqlalchemy import func
from sqlalchemy.orm import Session

try:
    from scipy.optimize import linear_sum_assignment  # type: ignore[import-untyped]
    _SCIPY_AVAILABLE = True
except ImportError:
    _SCIPY_AVAILABLE = False

from app.modules.ai.enums import DecisionPriority, DecisionStatus, DecisionType
from app.modules.ai.models import AIDecision, BlackboardMessage
from app.modules.audit.service import AuditService
from app.modules.hospital.models import Hospital
from app.modules.incident.models import Incident
from app.modules.resource.models import RescueTeam
from app.services.geospatial_service import haversine_distance_meters

logger = structlog.get_logger("aegis_ai.agents.blackboard")


class DispatcherAgent:
    """
    Deterministic Dispatcher Agent: Computes optimal rescue team assignment
    using bipartite matching (Hungarian algorithm via scipy.optimize.linear_sum_assignment).
    """

    AGENT_NAME = "DispatcherAgent"

    TYPE_PENALTIES: dict[str, dict[str, float]] = {
        "FIRE": {"FIRE_TRUCK": 0.0, "HAZMAT_UNIT": 5.0, "RESCUE_VAN": 10.0, "AMBULANCE": 20.0, "COMMAND_VEHICLE": 25.0},
        "FLOOD": {"BOAT": 0.0, "RESCUE_VAN": 5.0, "AMBULANCE": 10.0, "HELICOPTER": 10.0, "FIRE_TRUCK": 20.0},
        "EARTHQUAKE": {"RESCUE_VAN": 0.0, "CRANE_TRUCK": 5.0, "AMBULANCE": 5.0, "FIRE_TRUCK": 10.0},
        "HAZMAT": {"HAZMAT_UNIT": 0.0, "FIRE_TRUCK": 10.0, "RESCUE_VAN": 15.0, "AMBULANCE": 20.0},
        "INDUSTRIAL": {"HAZMAT_UNIT": 0.0, "FIRE_TRUCK": 5.0, "RESCUE_VAN": 10.0, "AMBULANCE": 15.0},
    }

    def evaluate(self, db: Session, incident: Incident, round_number: int) -> BlackboardMessage:
        teams = db.query(RescueTeam).filter(RescueTeam.status == "AVAILABLE").all()
        if not teams:
            teams = db.query(RescueTeam).all()

        if not teams:
            content = {
                "selected_team_id": None,
                "team_name": "None Available",
                "team_type": "N/A",
                "distance_km": 0.0,
                "estimated_eta_seconds": 0,
                "assignment_score": 0.0,
                "solver_method": "scipy_lsa" if _SCIPY_AVAILABLE else "greedy_heuristic",
                "rationale": "No rescue teams currently registered in system fleet.",
            }
            msg = BlackboardMessage(
                incident_id=incident.id,
                agent_name=self.AGENT_NAME,
                round_number=round_number,
                message_type="RESOURCE_PROPOSAL",
                content=content,
                status="NO_RESOURCE",
            )
            db.add(msg)
            return msg

        disaster_type = (incident.disaster_type or "FIRE").upper()
        type_weights = self.TYPE_PENALTIES.get(disaster_type, {})

        from app.modules.incident.models import FieldIntelligence

        snap = db.query(FieldIntelligence).filter(FieldIntelligence.incident_id == incident.id).first()
        req_vehicles = {str(v).upper() for v in (snap.requested_vehicles or [])} if snap else set()
        field_conf = float(snap.confidence or 0.0) if snap else 0.0

        num_teams = len(teams)
        cost_matrix = np.zeros((1, num_teams))
        for j, t in enumerate(teams):
            dist_m = haversine_distance_meters(incident.latitude, incident.longitude, t.latitude, t.longitude)
            dist_km = dist_m / 1000.0
            v_type = getattr(t, "vehicle_type", getattr(t, "team_type", "RESCUE_VAN"))
            penalty = type_weights.get(v_type.upper(), 15.0)
            if v_type.upper() in req_vehicles and field_conf > 0:
                penalty = max(0.0, penalty - (6.0 * field_conf))
            cost_matrix[0, j] = dist_km + penalty

        if _SCIPY_AVAILABLE:
            _, col_ind = linear_sum_assignment(cost_matrix)
            best_idx = int(col_ind[0])
            solver_method = "scipy_lsa"
        else:
            best_idx = int(np.argmin(cost_matrix[0]))
            solver_method = "greedy_heuristic"

        best_team = teams[best_idx]
        best_cost = float(cost_matrix[0, best_idx])
        best_dist_km = haversine_distance_meters(
            incident.latitude, incident.longitude, best_team.latitude, best_team.longitude
        ) / 1000.0

        eta_seconds = int((best_dist_km / 40.0) * 3600) + 120
        score = max(0.1, min(0.99, 1.0 - (best_cost / 100.0)))

        t_name = getattr(best_team, "team_name", getattr(best_team, "name", f"Team #{best_team.id}"))
        t_type = getattr(best_team, "vehicle_type", getattr(best_team, "team_type", "RESCUE_VAN"))

        content = {
            "selected_team_id": best_team.id,
            "team_name": t_name,
            "team_type": t_type,
            "distance_km": round(best_dist_km, 2),
            "estimated_eta_seconds": eta_seconds,
            "assignment_score": round(score, 3),
            "solver_method": solver_method,
            "rationale": (
                f"Hungarian bipartite matching selected {t_name} ({t_type}) "
                f"at {best_dist_km:.2f} km. Estimated ETA: {eta_seconds // 60} min."
            ),
        }

        msg = BlackboardMessage(
            incident_id=incident.id,
            agent_name=self.AGENT_NAME,
            round_number=round_number,
            message_type="RESOURCE_PROPOSAL",
            content=content,
            status="PROPOSED",
        )
        db.add(msg)
        return msg


@dataclass
class _HospitalMetric:
    hospital: Hospital
    distance_km: float
    available_beds: int
    available_icu: int
    bed_util: float
    icu_util: float


class MedicalAgent:
    """
    Deterministic Medical Agent: Assesses hospital operational status, available
    bed capacity, ICU vacancy thresholds, and patient triage requirements.
    """

    AGENT_NAME = "MedicalAgent"

    def evaluate(self, db: Session, incident: Incident, round_number: int) -> BlackboardMessage:
        hospitals = db.query(Hospital).filter(Hospital.is_operational == True).all()
        if not hospitals:
            hospitals = db.query(Hospital).all()

        if not hospitals:
            content = {
                "recommended_hospital_id": None,
                "hospital_name": "None Available",
                "available_beds": 0,
                "available_icu": 0,
                "bed_utilization_pct": 0.0,
                "icu_utilization_pct": 0.0,
                "capacity_status": "SATURATED",
                "critical_patients_count": incident.critical_patients or 0,
                "rationale": "No operational hospital facilities registered in region.",
            }
            msg = BlackboardMessage(
                incident_id=incident.id,
                agent_name=self.AGENT_NAME,
                round_number=round_number,
                message_type="MEDICAL_ASSESSMENT",
                content=content,
                status="CONSTRAINED",
            )
            db.add(msg)
            return msg

        critical_count = incident.critical_patients or 0

        hospital_metrics: list[_HospitalMetric] = []
        for h in hospitals:
            dist_km = haversine_distance_meters(
                incident.latitude, incident.longitude, h.latitude, h.longitude
            ) / 1000.0
            total_beds = h.total_beds or 1
            avail_beds = getattr(h, "available_beds", max(0, total_beds - getattr(h, "occupied_beds", 0)))
            total_icu = getattr(h, "icu_capacity", getattr(h, "total_icu", 0)) or 1
            avail_icu = getattr(h, "available_icu", max(0, total_icu - getattr(h, "occupied_icu", 0)))

            occupied_b = max(0, total_beds - avail_beds)
            occupied_i = max(0, total_icu - avail_icu)

            bed_util = (occupied_b / max(1, total_beds)) * 100.0
            icu_util = (occupied_i / max(1, total_icu)) * 100.0

            hospital_metrics.append(_HospitalMetric(
                hospital=h,
                distance_km=dist_km,
                available_beds=avail_beds,
                available_icu=avail_icu,
                bed_util=bed_util,
                icu_util=icu_util,
            ))

        if critical_count > 0:
            icu_capable = [m for m in hospital_metrics if m.available_icu >= critical_count]
            if icu_capable:
                icu_capable.sort(key=lambda m: (m.distance_km + (m.icu_util * 0.1)))
                chosen = icu_capable[0]
                status_val = "OPTIMAL"
            else:
                hospital_metrics.sort(key=lambda m: -m.available_icu)
                chosen = hospital_metrics[0]
                status_val = "CONSTRAINED"
        else:
            hospital_metrics.sort(key=lambda m: (m.distance_km + (m.bed_util * 0.1)))
            chosen = hospital_metrics[0]
            status_val = "OPTIMAL" if chosen.bed_util < 90.0 else "CONSTRAINED"

        h_obj = chosen.hospital
        content = {
            "recommended_hospital_id": h_obj.id,
            "hospital_name": h_obj.name,
            "distance_km": round(chosen.distance_km, 2),
            "available_beds": chosen.available_beds,
            "available_icu": chosen.available_icu,
            "bed_utilization_pct": round(chosen.bed_util, 1),
            "icu_utilization_pct": round(chosen.icu_util, 1),
            "capacity_status": status_val,
            "critical_patients_count": critical_count,
            "rationale": (
                f"Selected {h_obj.name} ({chosen.distance_km:.2f} km). "
                f"Available beds: {chosen.available_beds}, ICU vacancy: {chosen.available_icu}. "
                f"ICU utilization: {chosen.icu_util:.1f}%."
            ),
        }

        msg = BlackboardMessage(
            incident_id=incident.id,
            agent_name=self.AGENT_NAME,
            round_number=round_number,
            message_type="MEDICAL_ASSESSMENT",
            content=content,
            status="VERIFIED" if status_val == "OPTIMAL" else "CONSTRAINED",
        )
        db.add(msg)
        return msg


class GeospatialAgent:
    """
    Deterministic Geospatial Agent: Checks hazard envelope perimeters, blocked
    road infrastructure, and computes safe ingress corridors dynamically based on
    wind direction, hazard propagation, and road obstructions.
    """

    AGENT_NAME = "GeospatialAgent"

    def evaluate(
        self,
        db: Session,
        incident: Incident,
        round_number: int,
        sim_engine: Any = None,
    ) -> BlackboardMessage:
        radius_m = float(incident.affected_radius_meters or 500.0)

        blocked_roads_count = 0
        blocked_bearings = []
        wind_dir = 270.0  # default meteorological wind from west

        if sim_engine is None:
            try:
                from app.modules.simulation.engine import engine as global_engine
                sim_engine = global_engine
            except Exception:
                sim_engine = None

        if sim_engine:
            try:
                if getattr(sim_engine, "weather", None):
                    raw_w = getattr(sim_engine.weather, "wind_direction_degrees", None)
                    if raw_w is not None:
                        wind_dir = float(raw_w)
                roads = getattr(sim_engine, "roads", None) or getattr(sim_engine, "road_segments", None) or []
                for seg in roads:
                    if getattr(seg, "is_blocked", False):
                        blocked_roads_count += 1
                        s_lat = getattr(seg, "start_latitude", incident.latitude)
                        s_lon = getattr(seg, "start_longitude", incident.longitude)
                        dlat = s_lat - incident.latitude
                        dlon = s_lon - incident.longitude
                        if abs(dlat) > 1e-6 or abs(dlon) > 1e-6:
                            bearing = (math.degrees(math.atan2(dlon, dlat))) % 360.0
                            blocked_bearings.append(bearing)
            except Exception:
                pass

        # Include field-reported blocked roads from FieldIntelligence and Blackboard feed
        field_blocked_roads: list[str] = []
        try:
            from app.modules.incident.models import FieldIntelligence

            snap = db.query(FieldIntelligence).filter(FieldIntelligence.incident_id == incident.id).first()
            if snap and snap.blocked_roads:
                field_blocked_roads.extend(str(r) for r in snap.blocked_roads)
                blocked_roads_count += len(snap.blocked_roads)
        except Exception:
            pass

        # Downwind plume propagation heading (meteorological convention: wind blows from wind_dir)
        plume_heading = (wind_dir + 180.0) % 360.0

        # Evaluate candidate 8-compass corridors [0, 45, 90, 135, 180, 225, 270, 315]
        candidate_bearings = [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0]
        best_bearing = candidate_bearings[0]
        min_penalty = float("inf")

        for theta in candidate_bearings:
            # Angle difference with plume heading (ingress upwind or perpendicular, away from downwind plume)
            diff_plume = abs(theta - plume_heading)
            diff_plume = min(diff_plume, 360.0 - diff_plume)
            plume_penalty = (180.0 - diff_plume)  # High penalty if entering directly downwind

            # Angle difference with blocked roads
            road_penalty = 0.0
            for b_road in blocked_bearings:
                diff_road = abs(theta - b_road)
                diff_road = min(diff_road, 360.0 - diff_road)
                if diff_road < 45.0:
                    road_penalty += (45.0 - diff_road) * 2.0

            total_penalty = plume_penalty + road_penalty
            if total_penalty < min_penalty:
                min_penalty = total_penalty
                best_bearing = theta

        safe_bearing = round(best_bearing, 1)
        corridor_name = f"Corridor-Alpha-{int(safe_bearing)}deg"
        detour_required = (blocked_roads_count > 0) or (radius_m >= 1500.0)
        perimeter_status = "COMPROMISED" if detour_required else "SECURE"

        content = {
            "hazard_radius_meters": radius_m,
            "blocked_roads_detected": blocked_roads_count,
            "field_blocked_roads": field_blocked_roads,
            "safe_ingress_corridor": corridor_name,
            "evacuation_clearance_bearing_deg": safe_bearing,
            "perimeter_status": perimeter_status,
            "detour_required": detour_required,
            "rationale": (
                f"Hazard perimeter assessed at {radius_m:.0f}m with wind from {wind_dir}°. "
                f"Blocked road segments: {blocked_roads_count}. "
                + (f"Field-reported obstructions: {', '.join(field_blocked_roads)}. " if field_blocked_roads else "")
                + f"Safe ingress routing designated along {corridor_name} ({safe_bearing}° bearing)."
            ),
        }

        msg = BlackboardMessage(
            incident_id=incident.id,
            agent_name=self.AGENT_NAME,
            round_number=round_number,
            message_type="GEOSPATIAL_ANALYSIS",
            content=content,
            status="CLEAR" if not detour_required else "WARNING",
        )
        db.add(msg)
        return msg


class CommanderAgent:
    """
    Deterministic Commander Agent: Synthesizes multi-agent proposals, resolves
    conflicts between speed and safety, and creates an unexecuted AIDecision.
    """

    AGENT_NAME = "CommanderAgent"

    def synthesize(
        self,
        db: Session,
        incident: Incident,
        round_number: int,
        dispatcher_msg: BlackboardMessage,
        medical_msg: BlackboardMessage,
        geospatial_msg: BlackboardMessage,
    ) -> BlackboardMessage:
        d_content = dispatcher_msg.content or {}
        m_content = medical_msg.content or {}
        g_content = geospatial_msg.content or {}

        conflict_resolutions: list[str] = []

        # Conflict 1: Road detour vs Emergency ETA
        if g_content.get("detour_required"):
            conflict_resolutions.append(
                f"Hazard envelope intersects direct transit: enforced tactical detour via {g_content.get('safe_ingress_corridor')}."
            )

        # Conflict 2: Medical capacity constraint
        if m_content.get("capacity_status") == "CONSTRAINED":
            conflict_resolutions.append(
                f"Receiving hospital {m_content.get('hospital_name')} near capacity: triage team instructed to coordinate secondary facility staging."
            )

        # Conflict 3: Severity vs Team type
        if (incident.severity or "").upper() in ["HIGH", "CRITICAL"] and (d_content.get("team_type") or "").upper() == "POLICE":
            conflict_resolutions.append(
                "Critical incident assigned security unit: auxiliary fire and medical units requested as secondary wave."
            )

        if not conflict_resolutions:
            conflict_resolutions.append("Nominal execution: all domain constraints satisfied with zero active conflicts.")

        directive_text = (
            f"Deploy {d_content.get('team_name')} ({d_content.get('team_type')}) to Incident #{incident.id} "
            f"via {g_content.get('safe_ingress_corridor')}. Primary triage receiving: {m_content.get('hospital_name')}."
        )

        team_id = d_content.get("selected_team_id")
        hospital_id = m_content.get("recommended_hospital_id")

        decision = AIDecision(
            decision_uuid=str(uuid.uuid4()),
            incident_id=incident.id,
            decision_type=DecisionType.DISPATCH_RESOURCE.value,
            action={
                "incident_id": incident.id,
                "resource_id": team_id,
                "resource_name": d_content.get("team_name"),
                "selected_team_id": team_id,
                "team_name": d_content.get("team_name"),
                "destination_hospital_id": hospital_id,
                "destination_hospital_name": m_content.get("hospital_name"),
                "hospital_id": hospital_id,
                "hospital_name": m_content.get("hospital_name"),
                "safe_corridor": g_content.get("safe_ingress_corridor"),
                "detour_required": g_content.get("detour_required", False),
                "directive": directive_text,
            },
            resource_id=team_id,
            hospital_id=hospital_id,
            priority=(
                DecisionPriority.CRITICAL.value
                if (incident.severity or "").upper() == "CRITICAL"
                else DecisionPriority.HIGH.value
                if (incident.severity or "").upper() == "HIGH"
                else DecisionPriority.MEDIUM.value
            ),
            score=float(d_content.get("assignment_score", 0.85)),
            confidence=0.88,
            reasoning=[
                d_content.get("rationale", ""),
                m_content.get("rationale", ""),
                g_content.get("rationale", ""),
            ],
            constraints={
                "detour_required": g_content.get("detour_required", False),
                "capacity_status": m_content.get("capacity_status", "OPTIMAL"),
            },
            status=DecisionStatus.REVIEW_REQUIRED.value,
            policy_name="MULTI_AGENT_BLACKBOARD",
            policy_version="1.0.0",
            model_name="deterministic_rule_based_blackboard",
            model_version="1.0.0",
        )
        db.add(decision)
        db.flush()

        synthesis_content = {
            "proposed_decision_id": decision.id,
            "proposed_decision_uuid": decision.decision_uuid,
            "selected_team_id": team_id,
            "receiving_hospital_id": hospital_id,
            "conflict_resolutions": conflict_resolutions,
            "directive": directive_text,
            "status": DecisionStatus.REVIEW_REQUIRED.value,
            "rationale": f"Commander formulated tactical response decision #{decision.id} after cross-agent deliberation.",
        }

        msg = BlackboardMessage(
            incident_id=incident.id,
            agent_name=self.AGENT_NAME,
            round_number=round_number,
            message_type="COMMAND_SYNTHESIS",
            content=synthesis_content,
            status="SYNTHESIZED",
        )
        db.add(msg)
        return msg


class BlackboardCoordinator:
    """
    Orchestrates execution of the 4 rule-based agents over the blackboard.
    """

    def __init__(self) -> None:
        self.dispatcher = DispatcherAgent()
        self.medical = MedicalAgent()
        self.geospatial = GeospatialAgent()
        self.commander = CommanderAgent()

    @staticmethod
    def publish_field_event(
        db: Session,
        incident_id: int,
        event_type: str,
        content: dict[str, Any],
    ) -> BlackboardMessage:
        """
        Publish typed field intelligence events (`FIELD_UPDATE`, `ROAD_BLOCKED`,
        `ESCALATION_PROPOSED`, `HAZARD_REPORTED`) onto the shared blackboard.
        """
        latest_round = (
            db.query(func.max(BlackboardMessage.round_number))
            .filter(BlackboardMessage.incident_id == incident_id)
            .scalar()
            or 0
        )
        msg = BlackboardMessage(
            incident_id=incident_id,
            agent_name="FieldIntelligenceFeed",
            round_number=latest_round,
            message_type=event_type,
            content=content,
            status="ACTIVE",
        )
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return msg

    def run_round(self, db: Session, incident_id: int, user_id: int | None = None) -> list[BlackboardMessage]:
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if not incident:
            raise ValueError(f"Incident #{incident_id} not found.")

        # Determine next round number
        latest_round = (
            db.query(func.max(BlackboardMessage.round_number))
            .filter(BlackboardMessage.incident_id == incident_id)
            .scalar()
            or 0
        )
        round_number = latest_round + 1

        logger.info("blackboard_round_started", incident_id=incident_id, round=round_number)

        # 1. Dispatcher Agent
        d_msg = self.dispatcher.evaluate(db, incident, round_number)
        db.flush()

        # 2. Medical Agent
        m_msg = self.medical.evaluate(db, incident, round_number)
        db.flush()

        # 3. Geospatial Agent
        g_msg = self.geospatial.evaluate(db, incident, round_number)
        db.flush()

        # 4. Commander Agent
        c_msg = self.commander.synthesize(db, incident, round_number, d_msg, m_msg, g_msg)
        db.flush()

        # Audit logging
        AuditService.log(
            db=db,
            action="MULTI_AGENT_BLACKBOARD_ROUND_EXECUTED",
            entity_type="blackboard_messages",
            entity_id=incident_id,
            user_id=user_id,
            details={
                "incident_id": incident_id,
                "round_number": round_number,
                "proposed_decision_id": c_msg.content.get("proposed_decision_id"),
                "agents": [
                    self.dispatcher.AGENT_NAME,
                    self.medical.AGENT_NAME,
                    self.geospatial.AGENT_NAME,
                    self.commander.AGENT_NAME,
                ],
            },
        )

        db.commit()

        return [d_msg, m_msg, g_msg, c_msg]
