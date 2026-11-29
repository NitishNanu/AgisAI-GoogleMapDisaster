"""
AegisAI Audit Module — Domain Service.

Provides cryptographic hash-chained audit logging and verification utilities:
- Computes SHA-256 hash chains over sequential audit events.
- Guarantees detection of modified or deleted audit records.
- Verifies full chain integrity from genesis to chain head.
"""

from datetime import datetime, timezone
import hashlib
import json
from typing import Any
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog


def format_canonical_timestamp(ts: Any) -> str:
    """Formats datetime deterministically into standard UTC representation (%Y-%m-%dT%H:%M:%S.%fZ)."""
    if isinstance(ts, datetime):
        if ts.tzinfo is not None:
            ts_utc = ts.astimezone(timezone.utc)
        else:
            ts_utc = ts.replace(tzinfo=timezone.utc)
        return ts_utc.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    if isinstance(ts, str):
        try:
            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
            return format_canonical_timestamp(dt)
        except Exception:
            return ts
    return str(ts)


def compute_audit_hash(
    user_id: int | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    details: dict[str, Any] | None,
    created_at: str | datetime,
    prev_hash: str | None,
) -> str:
    """Computes a deterministic SHA-256 hash over canonical audit event data."""
    ts_str = format_canonical_timestamp(created_at)

    payload = {
        "user_id": user_id,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "details": details or {},
        "created_at": ts_str,
        "prev_hash": prev_hash or "GENESIS",
    }
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


class AuditService:
    @staticmethod
    def log(
        db: Session,
        action: str,
        entity_type: str,
        entity_id: str | int | None = None,
        user_id: int | None = None,
        ip_address: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        """
        Record a cryptographically hash-chained audit log entry in the database.
        Locks the tail record to prevent race conditions during sequential chain extension.
        On PostgreSQL, uses row-level SELECT ... FOR UPDATE on the tail entry.
        On SQLite, database-level locking handles concurrent writer serialization.
        """
        prev_hash: str | None = None
        try:
            import inspect

            query_obj = db.query(AuditLog)
            if hasattr(query_obj, "order_by") and not inspect.iscoroutine(query_obj):
                tail_query = query_obj.order_by(desc(AuditLog.id))
                # Row-level lock on PostgreSQL to serialize concurrent chain appends
                if hasattr(db, "bind") and db.bind and getattr(db.bind.dialect, "name", "") == "postgresql":
                    tail_query = tail_query.with_for_update()
                last_entry = tail_query.first()
                if last_entry and hasattr(last_entry, "entry_hash") and last_entry.entry_hash:
                    prev_hash = str(last_entry.entry_hash)
        except Exception:
            prev_hash = None

        now_utc = datetime.now(timezone.utc)
        clean_entity_id = str(entity_id) if entity_id is not None else None
        clean_details = details or {}

        entry_hash = compute_audit_hash(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=clean_entity_id,
            details=clean_details,
            created_at=now_utc,
            prev_hash=prev_hash,
        )

        entry = AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=clean_entity_id,
            ip_address=ip_address,
            details=clean_details,
            created_at=now_utc,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
        )
        db.add(entry)
        try:
            db.commit()
            db.refresh(entry)
        except IntegrityError:
            db.rollback()
            # Retry once on unique constraint race on uq_audit_logs_prev_hash
            last_entry = db.query(AuditLog).order_by(desc(AuditLog.id)).first()
            new_prev_hash = str(last_entry.entry_hash) if (last_entry and last_entry.entry_hash) else None
            new_entry_hash = compute_audit_hash(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=clean_entity_id,
                details=clean_details,
                created_at=now_utc,
                prev_hash=new_prev_hash,
            )
            entry = AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=clean_entity_id,
                ip_address=ip_address,
                details=clean_details,
                created_at=now_utc,
                prev_hash=new_prev_hash,
                entry_hash=new_entry_hash,
            )
            db.add(entry)
            db.commit()
            db.refresh(entry)
        except Exception:
            db.rollback()
            raise
        return entry

    @staticmethod
    def get_logs(
        db: Session,
        action: str | None = None,
        entity_type: str | None = None,
        user_id: int | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[AuditLog]:
        """Fetch audit log records ordered by creation date descending."""
        query = db.query(AuditLog)
        if action:
            query = query.filter(AuditLog.action == action)
        if entity_type:
            query = query.filter(AuditLog.entity_type == entity_type)
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)
        return query.order_by(desc(AuditLog.created_at)).offset(offset).limit(limit).all()

    @staticmethod
    def verify_chain(db: Session, batch_size: int = 500) -> dict[str, Any]:
        """
        Verifies the cryptographic SHA-256 hash chain of the entire audit log.
        Streams records using chunked ID paging to maintain O(1) memory footprint.
        Gracefully handles legacy records created prior to hash chaining.
        Detects tampering, unauthorized edits, or deleted rows.
        """
        last_id = 0
        total_records = 0
        legacy_records = 0
        verified_records = 0
        expected_prev_hash = "GENESIS"
        genesis_hash: str | None = None
        chain_head: str | None = None

        while True:
            batch = (
                db.query(AuditLog)
                .filter(AuditLog.id > last_id)
                .order_by(AuditLog.id.asc())
                .limit(batch_size)
                .all()
            )
            if not batch:
                break

            for rec in batch:
                total_records += 1
                last_id = rec.id

                # Handle legacy records without hash chain
                if rec.entry_hash is None:
                    legacy_records += 1
                    continue

                if genesis_hash is None:
                    genesis_hash = rec.entry_hash

                # Check 1: prev_hash linkage
                if verified_records == 0:
                    if rec.prev_hash not in (None, "GENESIS"):
                        return {
                            "is_valid": False,
                            "broken_at_id": rec.id,
                            "record_index": total_records - 1,
                            "reason": f"Genesis record prev_hash mismatch: expected GENESIS, found {rec.prev_hash}",
                        }
                else:
                    if rec.prev_hash != expected_prev_hash:
                        return {
                            "is_valid": False,
                            "broken_at_id": rec.id,
                            "record_index": total_records - 1,
                            "reason": f"Broken chain link: record {rec.id} prev_hash does not match preceding entry_hash.",
                        }

                # Check 2: record hash integrity
                recomputed_hash = compute_audit_hash(
                    user_id=rec.user_id,
                    action=rec.action,
                    entity_type=rec.entity_type,
                    entity_id=rec.entity_id,
                    details=rec.details,
                    created_at=rec.created_at,
                    prev_hash=rec.prev_hash,
                )

                if rec.entry_hash != recomputed_hash:
                    return {
                        "is_valid": False,
                        "broken_at_id": rec.id,
                        "record_index": total_records - 1,
                        "reason": f"Tampered record content: entry_hash mismatch for record {rec.id}.",
                    }

                expected_prev_hash = rec.entry_hash
                chain_head = rec.entry_hash
                verified_records += 1

        if total_records == 0 or verified_records == 0:
            return {
                "is_valid": True,
                "total_records": total_records,
                "verified_records": verified_records,
                "legacy_records": legacy_records,
                "chain_head": None,
                "message": "Audit log is empty or contains only unchained legacy records.",
            }

        return {
            "is_valid": True,
            "total_records": total_records,
            "verified_records": verified_records,
            "legacy_records": legacy_records,
            "chain_head": chain_head,
            "genesis_hash": genesis_hash,
            "message": "Cryptographic audit chain verified successfully with zero tampering detected.",
        }
