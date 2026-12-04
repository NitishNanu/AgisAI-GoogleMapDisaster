"""
AegisAI Live Field Intelligence Aggregation & Escalation Service.

Transforms raw citizen/field updates (`incident_updates`) into a derived,
verification-weighted, time-decayed `FieldIntelligence` snapshot per incident,
and creates Human-in-the-Loop `EscalationProposal` records when thresholds trip.

Base `Incident` columns are NEVER mutated directly from raw citizen updates.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import structlog
from sqlalchemy.orm import Session

from app.core.config.settings import settings
from app.modules.incident.models import (
    EscalationProposal,
    FieldIntelligence,
    Incident,
    IncidentUpdateLog,
)

logger = structlog.get_logger("aegis_ai.incident.field_intelligence")

SEVERITY_ORDER = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
SEVERITY_RANK = {s: idx for idx, s in enumerate(SEVERITY_ORDER)}


def _to_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


@dataclass
class RecomputeOutcome:
    """Summary returned by FieldIntelligenceService.recompute."""

    snapshot: FieldIntelligence
    materially_changed: bool
    new_proposal: EscalationProposal | None
    newly_reported_blocked_roads: list[str]
    newly_reported_hazards: list[str]


class FieldIntelligenceService:
    """Computes derived FieldIntelligence snapshots and escalation proposals."""

    @staticmethod
    def deduplicate_updates(
        updates: list[IncidentUpdateLog],
        window_seconds: int | None = None,
    ) -> list[IncidentUpdateLog]:
        """
        Collapse near-duplicate updates from the same reporter/type or near-identical text
        within `window_seconds`. Preserves VERIFIED over UNVERIFIED when collapsing.
        """
        win = settings.FIELD_INTEL_DEDUP_WINDOW_SECONDS if window_seconds is None else window_seconds
        if not updates:
            return []

        ordered = sorted(updates, key=lambda u: (_to_utc(u.created_at), u.id or 0))
        kept: list[IncidentUpdateLog] = []
        kept_tokens: list[set[str]] = []

        for upd in ordered:
            tokens = _tokenize(upd.message)
            upd_ts = _to_utc(upd.created_at)
            matched_idx: int | None = None

            for idx, existing in enumerate(kept):
                delta = abs((upd_ts - _to_utc(existing.created_at)).total_seconds())
                if delta > win:
                    continue
                same_author_type = (
                    existing.user_id == upd.user_id and existing.update_type == upd.update_type
                )
                sim = _jaccard(tokens, kept_tokens[idx])
                if sim >= 0.85 or (same_author_type and sim >= 0.55):
                    matched_idx = idx
                    break

            if matched_idx is None:
                kept.append(upd)
                kept_tokens.append(tokens)
            else:
                existing = kept[matched_idx]
                # Prefer VERIFIED entry over UNVERIFIED; otherwise keep fresher entry
                if existing.verification_status != "VERIFIED" or upd.verification_status == "VERIFIED":
                    kept[matched_idx] = upd
                    kept_tokens[matched_idx] = tokens

        return kept

    @staticmethod
    def compute_update_weight(
        verification_status: str,
        created_at: datetime | None,
        now: datetime | None = None,
    ) -> float:
        """
        Compute verification-weighted, exponentially time-decayed influence weight.
        REJECTED -> 0.0
        VERIFIED -> 1.0 * decay
        UNVERIFIED -> FIELD_INTEL_UNVERIFIED_WEIGHT * decay
        """
        status_upper = (verification_status or "UNVERIFIED").upper()
        if status_upper == "REJECTED":
            return 0.0
        base_w = 1.0 if status_upper == "VERIFIED" else float(settings.FIELD_INTEL_UNVERIFIED_WEIGHT)
        ref_now = _to_utc(now)
        ts = _to_utc(created_at)
        age_minutes = max(0.0, (ref_now - ts).total_seconds() / 60.0)
        half_life = max(1.0, float(settings.FIELD_INTEL_HALF_LIFE_MINUTES))
        decay = math.pow(0.5, age_minutes / half_life)
        return round(base_w * decay, 6)

    @classmethod
    def get_snapshot(cls, db: Session, incident_id: int) -> FieldIntelligence | None:
        return (
            db.query(FieldIntelligence)
            .filter(FieldIntelligence.incident_id == incident_id)
            .first()
        )

    @classmethod
    def get_snapshots_map(cls, db: Session, incident_ids: list[int]) -> dict[int, FieldIntelligence]:
        if not incident_ids:
            return {}
        rows = (
            db.query(FieldIntelligence)
            .filter(FieldIntelligence.incident_id.in_(incident_ids))
            .all()
        )
        return {row.incident_id: row for row in rows}

    @classmethod
    def recompute(
        cls,
        db: Session,
        incident_id: int,
        now: datetime | None = None,
    ) -> RecomputeOutcome | None:
        """
        Recompute and persist the FieldIntelligence snapshot for `incident_id`.
        Evaluates escalation proposal thresholds idempotently.
        """
        incident = db.query(Incident).filter(Incident.id == incident_id).first()
        if incident is None:
            return None

        ref_now = _to_utc(now)
        all_updates = (
            db.query(IncidentUpdateLog)
            .filter(IncidentUpdateLog.incident_id == incident_id)
            .order_by(IncidentUpdateLog.created_at.asc(), IncidentUpdateLog.id.asc())
            .all()
        )

        active_updates = [
            u for u in all_updates if (u.verification_status or "UNVERIFIED").upper() != "REJECTED"
        ]
        deduped = cls.deduplicate_updates(active_updates)

        verified_count = sum(1 for u in deduped if (u.verification_status or "").upper() == "VERIFIED")
        unverified_count = sum(1 for u in deduped if (u.verification_status or "UNVERIFIED").upper() == "UNVERIFIED")

        weighted_sum = 0.0
        severity_votes: dict[str, float] = {}
        hazards_seen: list[str] = []
        roads_seen: list[str] = []
        vehicles_seen: list[str] = []
        max_trapped = 0
        max_nlp_casualties = 0
        people_weighted_num = 0.0
        people_weighted_den = 0.0
        max_people_verified: int | None = None
        last_update_at: datetime | None = None

        base_sev = (incident.severity or "MEDIUM").upper()
        base_rank = SEVERITY_RANK.get(base_sev, 1)

        for u in deduped:
            w = cls.compute_update_weight(u.verification_status, u.created_at, now=ref_now)
            if w <= 0:
                continue
            weighted_sum += w
            ts = _to_utc(u.created_at)
            if last_update_at is None or ts > last_update_at:
                last_update_at = ts

            # Severity voting
            if u.severity_report and u.severity_report.upper() in SEVERITY_RANK:
                sev_key = u.severity_report.upper()
                severity_votes[sev_key] = severity_votes.get(sev_key, 0.0) + w
            elif u.update_type == "ESCALATION":
                next_sev = SEVERITY_ORDER[min(len(SEVERITY_ORDER) - 1, base_rank + 1)]
                severity_votes[next_sev] = severity_votes.get(next_sev, 0.0) + w
            elif u.update_type == "ALL_CLEAR" and base_rank > 0:
                lower_sev = SEVERITY_ORDER[max(0, base_rank - 1)]
                severity_votes[lower_sev] = severity_votes.get(lower_sev, 0.0) + (w * 0.5)

            # People affected aggregation
            if u.people_affected_estimate is not None:
                people_weighted_num += u.people_affected_estimate * w
                people_weighted_den += w
                if (u.verification_status or "").upper() == "VERIFIED":
                    if max_people_verified is None or u.people_affected_estimate > max_people_verified:
                        max_people_verified = u.people_affected_estimate

            # Vehicle hints from structured update_type
            if u.update_type == "MEDICAL_NEEDED" and "AMBULANCE" not in vehicles_seen:
                vehicles_seen.append("AMBULANCE")

            # Merge NLP extraction payload if present
            nlp = u.nlp_extraction or {}
            if isinstance(nlp, dict):
                trapped_val = int(nlp.get("trapped_count") or 0)
                if trapped_val > max_trapped:
                    max_trapped = trapped_val
                cas_val = int(nlp.get("estimated_casualties") or 0)
                if cas_val > max_nlp_casualties:
                    max_nlp_casualties = cas_val

                for hz in nlp.get("hazards") or []:
                    if hz not in hazards_seen:
                        hazards_seen.append(hz)
                for rd in nlp.get("blocked_roads") or []:
                    if rd not in roads_seen:
                        roads_seen.append(rd)
                for vh in nlp.get("requested_vehicles") or []:
                    if vh not in vehicles_seen:
                        vehicles_seen.append(vh)

            # Explicit ROAD_BLOCKED fallback label if no street name matched
            if u.update_type == "ROAD_BLOCKED" and not (isinstance(nlp, dict) and nlp.get("blocked_roads")):
                fallback_road = f"Reported corridor near incident #{incident_id}"
                if fallback_road not in roads_seen:
                    roads_seen.append(fallback_road)

        advisory_severity: str | None = None
        if severity_votes:
            advisory_severity = max(
                severity_votes.items(),
                key=lambda kv: (kv[1], SEVERITY_RANK.get(kv[0], 0)),
            )[0]

        advisory_people: int | None = None
        if max_people_verified is not None:
            advisory_people = max_people_verified
        elif people_weighted_den > 0:
            advisory_people = int(round(people_weighted_num / people_weighted_den))

        advisory_casualties: int | None = None
        if max_trapped > 0 or max_nlp_casualties > 0:
            advisory_casualties = max(max_trapped, max_nlp_casualties)

        confidence = round(min(1.0, weighted_sum / 2.0), 4) if weighted_sum > 0 else 0.0

        # Escalation threshold checks
        window_start = ref_now - timedelta(minutes=int(settings.ESCALATION_WINDOW_MINUTES))
        recent_escalations = [
            u
            for u in deduped
            if _to_utc(u.created_at) >= window_start
            and (
                u.update_type in ("ESCALATION", "MEDICAL_NEEDED")
                or (
                    u.severity_report
                    and SEVERITY_RANK.get(u.severity_report.upper(), 0) > base_rank
                )
            )
        ]

        current_people = incident.estimated_affected_people or 0
        pct_threshold = 1.0 + (float(settings.ESCALATION_PEOPLE_PCT_INCREASE) / 100.0)
        people_spike = False
        if advisory_people is not None:
            if current_people > 0:
                people_spike = advisory_people >= math.ceil(current_people * pct_threshold)
            else:
                people_spike = advisory_people >= 10

        escalation_triggered = (
            len(recent_escalations) >= int(settings.ESCALATION_MIN_UPDATES)
            or people_spike
        )

        # Upsert snapshot
        existing_snap = cls.get_snapshot(db, incident_id)
        prev_roads = set(existing_snap.blocked_roads or []) if existing_snap else set()
        prev_hazards = set(existing_snap.hazards or []) if existing_snap else set()
        prev_sig = (
            existing_snap.advisory_severity if existing_snap else None,
            existing_snap.advisory_people_affected if existing_snap else None,
            existing_snap.escalation_recommended if existing_snap else False,
            len(prev_roads),
            len(prev_hazards),
            round(existing_snap.confidence, 2) if existing_snap else 0.0,
        )

        if existing_snap is None:
            existing_snap = FieldIntelligence(incident_id=incident_id)
            db.add(existing_snap)

        existing_snap.total_updates_count = len(deduped)
        existing_snap.verified_updates_count = verified_count
        existing_snap.unverified_updates_count = unverified_count
        existing_snap.weighted_signal_score = round(weighted_sum, 4)
        existing_snap.confidence = confidence
        existing_snap.escalation_recommended = escalation_triggered
        existing_snap.advisory_severity = advisory_severity
        existing_snap.advisory_people_affected = advisory_people
        existing_snap.advisory_casualties = advisory_casualties
        existing_snap.advisory_trapped_count = max_trapped
        existing_snap.hazards = hazards_seen
        existing_snap.blocked_roads = roads_seen
        existing_snap.requested_vehicles = vehicles_seen
        existing_snap.source_update_ids = [u.id for u in deduped if u.id is not None]
        existing_snap.last_update_at = last_update_at

        new_sig = (
            advisory_severity,
            advisory_people,
            escalation_triggered,
            len(roads_seen),
            len(hazards_seen),
            round(confidence, 2),
        )
        materially_changed = prev_sig != new_sig

        # Create EscalationProposal if threshold crossed and no matching PENDING proposal exists
        new_proposal: EscalationProposal | None = None
        if escalation_triggered:
            proposed_sev = advisory_severity
            if proposed_sev is None or SEVERITY_RANK.get(proposed_sev, 0) <= base_rank:
                proposed_sev = SEVERITY_ORDER[min(len(SEVERITY_ORDER) - 1, base_rank + 1)]

            reasons: list[str] = []
            if len(recent_escalations) >= int(settings.ESCALATION_MIN_UPDATES):
                reasons.append(
                    f"{len(recent_escalations)} escalation/medical updates within {settings.ESCALATION_WINDOW_MINUTES}m"
                )
            if people_spike and advisory_people is not None:
                reasons.append(
                    f"estimated affected increased from {current_people} to {advisory_people}"
                )

            existing_pending = (
                db.query(EscalationProposal)
                .filter(
                    EscalationProposal.incident_id == incident_id,
                    EscalationProposal.status == "PENDING",
                )
                .first()
            )
            supporting_ids = [
                u.id for u in (recent_escalations or deduped) if u.id is not None
            ]
            if existing_pending is None:
                new_proposal = EscalationProposal(
                    incident_id=incident_id,
                    status="PENDING",
                    proposed_severity=proposed_sev,
                    proposed_estimated_affected_people=advisory_people,
                    proposed_estimated_casualties=advisory_casualties,
                    trigger_reason="; ".join(reasons) or "Field threshold crossed",
                    supporting_update_ids=supporting_ids,
                )
                db.add(new_proposal)
            else:
                # Keep pending proposal up-to-date without creating duplicate rows
                existing_pending.proposed_severity = proposed_sev
                if advisory_people is not None:
                    existing_pending.proposed_estimated_affected_people = advisory_people
                if advisory_casualties is not None:
                    existing_pending.proposed_estimated_casualties = advisory_casualties
                existing_pending.trigger_reason = "; ".join(reasons) or existing_pending.trigger_reason
                existing_pending.supporting_update_ids = supporting_ids

        db.commit()
        db.refresh(existing_snap)
        if new_proposal is not None:
            db.refresh(new_proposal)

        if materially_changed:
            try:
                from app.modules.prediction.service import PredictionService

                PredictionService.invalidate_cache(incident_id)
            except Exception as exc:
                logger.warning("prediction_cache_invalidation_failed", error=str(exc))

        return RecomputeOutcome(
            snapshot=existing_snap,
            materially_changed=materially_changed,
            new_proposal=new_proposal,
            newly_reported_blocked_roads=[r for r in roads_seen if r not in prev_roads],
            newly_reported_hazards=[h for h in hazards_seen if h not in prev_hazards],
        )


def _default_session_factory() -> Session:
    from app.core.database.session import SessionLocal

    return SessionLocal()


async def run_field_intelligence_pipeline(
    incident_id: int,
    session_factory: Callable[[], Session] | None = None,
    trigger_verified_regen: bool = False,
    close_session: bool = True,
) -> None:
    """
    Background runner executed after POST /updates or /verify:
    recomputes FieldIntelligence, publishes Blackboard events, broadcasts WebSocket updates,
    and schedules debounced IAP/SITREP regeneration when warranted.
    """
    factory = session_factory or _default_session_factory
    db = factory()
    try:
        outcome = FieldIntelligenceService.recompute(db, incident_id)
        if outcome is None:
            return

        snap = outcome.snapshot
        snap_payload = {
            "incident_id": snap.incident_id,
            "total_updates_count": snap.total_updates_count,
            "verified_updates_count": snap.verified_updates_count,
            "unverified_updates_count": snap.unverified_updates_count,
            "confidence": snap.confidence,
            "escalation_recommended": snap.escalation_recommended,
            "advisory_severity": snap.advisory_severity,
            "advisory_people_affected": snap.advisory_people_affected,
            "advisory_casualties": snap.advisory_casualties,
            "advisory_trapped_count": snap.advisory_trapped_count,
            "hazards": snap.hazards or [],
            "blocked_roads": snap.blocked_roads or [],
            "requested_vehicles": snap.requested_vehicles or [],
            "last_update_at": snap.last_update_at.isoformat() if snap.last_update_at else None,
        }

        # Publish typed Blackboard events (Phase 5 integration)
        try:
            from app.modules.ai.agents.blackboard import BlackboardCoordinator

            BlackboardCoordinator.publish_field_event(
                db=db,
                incident_id=incident_id,
                event_type="FIELD_UPDATE",
                content=snap_payload,
            )
            if outcome.newly_reported_blocked_roads:
                BlackboardCoordinator.publish_field_event(
                    db=db,
                    incident_id=incident_id,
                    event_type="ROAD_BLOCKED",
                    content={"blocked_roads": outcome.newly_reported_blocked_roads},
                )
            if outcome.newly_reported_hazards:
                BlackboardCoordinator.publish_field_event(
                    db=db,
                    incident_id=incident_id,
                    event_type="HAZARD_REPORTED",
                    content={"hazards": outcome.newly_reported_hazards},
                )
            if outcome.new_proposal is not None:
                BlackboardCoordinator.publish_field_event(
                    db=db,
                    incident_id=incident_id,
                    event_type="ESCALATION_PROPOSED",
                    content={
                        "proposal_id": outcome.new_proposal.id,
                        "proposed_severity": outcome.new_proposal.proposed_severity,
                        "trigger_reason": outcome.new_proposal.trigger_reason,
                    },
                )
        except Exception as bb_err:
            logger.debug("blackboard_field_event_skipped", error=str(bb_err))

        # Broadcast WebSocket events
        try:
            from app.core.websocket.manager import ws_manager

            await ws_manager.broadcast_to_channel(
                channel="incidents",
                event_type="FIELD_INTELLIGENCE_UPDATED",
                data=snap_payload,
            )
            if outcome.new_proposal is not None:
                await ws_manager.broadcast_to_channel(
                    channel="incidents",
                    event_type="ESCALATION_PROPOSED",
                    data={
                        "id": outcome.new_proposal.id,
                        "incident_id": incident_id,
                        "status": outcome.new_proposal.status,
                        "proposed_severity": outcome.new_proposal.proposed_severity,
                        "proposed_estimated_affected_people": outcome.new_proposal.proposed_estimated_affected_people,
                        "trigger_reason": outcome.new_proposal.trigger_reason,
                    },
                )
            if outcome.materially_changed:
                await ws_manager.broadcast_to_channel(
                    channel="predictions",
                    event_type="AI_RECALCULATED",
                    data={"incident_id": incident_id, "reason": "field_intelligence_updated"},
                )
        except Exception as ws_err:
            logger.debug("ws_field_intel_broadcast_skipped", error=str(ws_err))

        # Debounced IAP/SITREP regeneration when a VERIFIED update arrives
        if trigger_verified_regen:
            try:
                from app.modules.ai.agents.incident_agent import (
                    schedule_debounced_agent_regeneration,
                )

                await schedule_debounced_agent_regeneration(
                    incident_id,
                    session_factory=factory,
                    close_session=close_session,
                )
            except Exception as regen_err:
                logger.debug("agent_regen_skipped", error=str(regen_err))
    except Exception as exc:
        logger.warning("field_intelligence_background_failed", incident_id=incident_id, error=str(exc))
    finally:
        if close_session:
            db.close()
