"""
Tests for Hash-Chained Audit Log Integrity (F-27.2):
- Continuous SHA-256 hash chaining across sequential operations
- Tamper detection on modified records
- Gap detection on deleted records
- Role guards on GET /api/v1/audit/verify (ADMIN only)
"""

import pytest
from sqlalchemy import text
from app.modules.audit.models import AuditLog
from app.modules.audit.service import AuditService


def test_audit_hash_chain_sequential_creation(db):
    """Verify that multiple logged actions create an unbroken cryptographic hash chain."""
    entry1 = AuditService.log(
        db=db,
        action="AI_DECISION_APPROVED",
        entity_type="ai_decision",
        entity_id=101,
        user_id=999,
        details={"decision_type": "DISPATCH", "units": 2},
    )
    assert entry1.entry_hash is not None
    assert len(entry1.entry_hash) == 64
    assert entry1.prev_hash in (None, "GENESIS")

    entry2 = AuditService.log(
        db=db,
        action="DISPATCH_EXECUTED",
        entity_type="incident",
        entity_id=55,
        user_id=999,
        details={"incident_severity": "CRITICAL"},
    )
    assert entry2.prev_hash == entry1.entry_hash
    assert entry2.entry_hash is not None
    assert len(entry2.entry_hash) == 64

    entry3 = AuditService.log(
        db=db,
        action="RESOURCE_ASSIGNED",
        entity_type="resource",
        entity_id=12,
        user_id=999,
        details={"team_lead": "Commander Dave"},
    )
    assert entry3.prev_hash == entry2.entry_hash

    # Verify entire chain
    verify = AuditService.verify_chain(db)
    assert verify["is_valid"] is True
    assert verify["total_records"] >= 3
    assert verify["chain_head"] == entry3.entry_hash


def test_audit_hash_chain_detects_modification(db):
    """Verify that modifying a committed record in SQL is immediately detected as tampering."""
    e1 = AuditService.log(db=db, action="ACT_1", entity_type="item", entity_id=1, user_id=999)
    e2 = AuditService.log(db=db, action="ACT_2", entity_type="item", entity_id=2, user_id=999)
    e3 = AuditService.log(db=db, action="ACT_3", entity_type="item", entity_id=3, user_id=999)

    # Sanity check: valid before tampering
    assert AuditService.verify_chain(db)["is_valid"] is True

    # Malicious direct DB edit: alter action of record 2 without recomputing hash
    db.execute(
        text("UPDATE audit_logs SET action = 'MALICIOUS_OVERRIDE' WHERE id = :id"),
        {"id": e2.id},
    )
    db.commit()

    tampered_verify = AuditService.verify_chain(db)
    assert tampered_verify["is_valid"] is False
    assert tampered_verify["broken_at_id"] == e2.id
    assert "Tampered record content" in tampered_verify["reason"]


def test_audit_hash_chain_detects_deletion(db):
    """Verify that deleting a record from the audit log breaks the chain link and is detected."""
    e1 = AuditService.log(db=db, action="STEP_A", entity_type="record", entity_id=1, user_id=999)
    e2 = AuditService.log(db=db, action="STEP_B", entity_type="record", entity_id=2, user_id=999)
    e3 = AuditService.log(db=db, action="STEP_C", entity_type="record", entity_id=3, user_id=999)

    # Sanity check
    assert AuditService.verify_chain(db)["is_valid"] is True

    # Malicious deletion of middle record
    db.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": e2.id})
    db.commit()

    gap_verify = AuditService.verify_chain(db)
    assert gap_verify["is_valid"] is False
    assert gap_verify["broken_at_id"] == e3.id
    assert "Broken chain link" in gap_verify["reason"]


def test_audit_verify_api_endpoint_rbac(client, admin_token: str, citizen_token: str, db):
    """Verify GET /api/v1/audit/verify is accessible by ADMIN and rejected for CITIZEN."""
    AuditService.log(db=db, action="SYSTEM_INIT", entity_type="system", user_id=999)

    # CITIZEN role -> 403 Forbidden
    citizen_headers = {"Authorization": f"Bearer {citizen_token}"}
    res_citizen = client.get("/api/v1/audit/verify", headers=citizen_headers)
    assert res_citizen.status_code == 403

    # ADMIN role -> 200 OK
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    res_admin = client.get("/api/v1/audit/verify", headers=admin_headers)
    assert res_admin.status_code == 200
    data = res_admin.json()["data"]
    assert data["is_valid"] is True
    assert data["total_records"] >= 1


def test_audit_hash_chain_expire_all_reloading(db):
    """
    Test inserting rows, committing, reloading from disk with expire_all(),
    and verifying chain to prove that datetime formatting is precision-stable.
    """
    e1 = AuditService.log(db=db, action="TASK_STARTED", entity_type="task", entity_id=1, user_id=10)
    e2 = AuditService.log(db=db, action="TASK_RUNNING", entity_type="task", entity_id=1, user_id=10)
    e3 = AuditService.log(db=db, action="TASK_COMPLETED", entity_type="task", entity_id=1, user_id=10)

    # Force SQLite/Postgres disk reload by invalidating identity map
    db.expire_all()

    # Verify reloaded records from fresh query
    verify = AuditService.verify_chain(db, batch_size=2)
    assert verify["is_valid"] is True
    assert verify["total_records"] >= 3
    assert verify["chain_head"] == e3.entry_hash


def test_audit_hash_chain_legacy_record_handling_and_streaming(db):
    """
    Verify that legacy rows with NULL hashes do not break verification,
    and chunked streaming successfully verifies chains larger than batch_size.
    """
    # 1. Insert unchained legacy record directly
    legacy = AuditLog(
        user_id=1,
        action="LEGACY_UNHASHED_EVENT",
        entity_type="system",
        entity_id="init",
        details={"info": "pre-migration-009 event"},
        prev_hash=None,
        entry_hash=None,
    )
    db.add(legacy)
    db.commit()

    # 2. Append 4 hash-chained entries via AuditService
    entries = []
    for i in range(4):
        ent = AuditService.log(
            db=db,
            action=f"POST_MIGRATION_EVENT_{i}",
            entity_type="system",
            entity_id=str(i),
            user_id=1,
        )
        entries.append(ent)

    # 3. Stream verification with small batch_size=2 to test pagination loop
    verify = AuditService.verify_chain(db, batch_size=2)
    assert verify["is_valid"] is True
    assert verify["legacy_records"] >= 1
    assert verify["verified_records"] >= 4
    assert verify["chain_head"] == entries[-1].entry_hash


def test_concurrent_audit_writers_serialized(tmp_path):
    """
    Verify that concurrent write attempts across separate sessions/threads
    cannot fork the hash chain. Uses threading.Barrier to force true simultaneous
    execution against a real SQLite database file enforcing uq_audit_logs_prev_hash.
    """
    import threading
    from sqlalchemy import create_engine, text
    from sqlalchemy.orm import sessionmaker
    from app.core.database.base import Base

    db_file = tmp_path / "concurrent_audit_test.db"
    file_engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False, "timeout": 30.0},
    )
    Base.metadata.create_all(bind=file_engine)
    with file_engine.connect() as conn:
        conn.execute(
            text("CREATE UNIQUE INDEX IF NOT EXISTS uq_audit_logs_prev_hash ON audit_logs (prev_hash) WHERE prev_hash IS NOT NULL;")
        )
        conn.commit()

    FileSession = sessionmaker(autocommit=False, autoflush=False, bind=file_engine)

    # 1. Seed genesis record so both concurrent writers compete to append to the existing tip
    init_session = FileSession()
    try:
        init_entry = AuditService.log(
            db=init_session,
            action="GENESIS_SYSTEM_INIT",
            entity_type="system",
            entity_id="init",
            user_id=1,
        )
        assert init_entry.prev_hash is None
    finally:
        init_session.close()

    barrier = threading.Barrier(2)
    results = []
    errors = []

    def writer_worker(idx: int):
        session = FileSession()
        try:
            barrier.wait(timeout=10.0)
            entry = AuditService.log(
                db=session,
                action=f"CONCURRENT_LOG_{idx}",
                entity_type="worker_thread",
                entity_id=str(idx),
                user_id=200 + idx,
                details={"thread_idx": idx},
            )
            results.append((idx, entry.id, entry.prev_hash, entry.entry_hash))
        except Exception as exc:
            errors.append(exc)
        finally:
            session.close()

    t1 = threading.Thread(target=writer_worker, args=(1,))
    t2 = threading.Thread(target=writer_worker, args=(2,))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    assert not errors, f"Concurrent audit write encountered errors: {errors}"
    assert len(results) == 2

    verify_session = FileSession()
    try:
        all_logs = verify_session.query(AuditLog).order_by(AuditLog.id.asc()).all()
        assert len(all_logs) == 3
        # Strict linear sequence without forks
        assert all_logs[0].prev_hash is None
        assert all_logs[1].prev_hash == all_logs[0].entry_hash
        assert all_logs[2].prev_hash == all_logs[1].entry_hash
        assert all_logs[0].entry_hash != all_logs[1].entry_hash != all_logs[2].entry_hash

        # Assert no two rows share a non-null prev_hash (no fork in hash chain)
        non_null_prev_hashes = [log.prev_hash for log in all_logs if log.prev_hash is not None]
        assert len(non_null_prev_hashes) == len(set(non_null_prev_hashes)), "Detected fork: multiple rows share the same prev_hash!"

        verify = AuditService.verify_chain(verify_session)
        assert verify["is_valid"] is True
        assert verify["total_records"] == 3
        assert verify["chain_head"] == all_logs[-1].entry_hash
    finally:
        verify_session.close()
        file_engine.dispose()


def test_audit_hash_canonical_timestamp_timezone_equivalence():
    """
    Test that timezone-aware and naive timestamps with the exact same UTC instant
    produce identical canonical strings and cryptographic hashes.
    """
    from datetime import datetime, timezone, timedelta
    from app.modules.audit.service import compute_audit_hash, format_canonical_timestamp

    dt_naive_utc = datetime(2026, 11, 27, 10, 30, 45, 123456)
    # Equivalent instant in IST (+05:30)
    ist_tz = timezone(timedelta(hours=5, minutes=30))
    dt_aware_ist = datetime(2026, 11, 27, 16, 0, 45, 123456, tzinfo=ist_tz)
    # Equivalent instant in EST (-05:00)
    est_tz = timezone(timedelta(hours=-5))
    dt_aware_est = datetime(2026, 11, 27, 5, 30, 45, 123456, tzinfo=est_tz)

    ts_naive = format_canonical_timestamp(dt_naive_utc)
    ts_ist = format_canonical_timestamp(dt_aware_ist)
    ts_est = format_canonical_timestamp(dt_aware_est)

    assert ts_naive == ts_ist == ts_est == "2026-11-27T10:30:45.123456Z"

    hash_naive = compute_audit_hash(1, "ACT", "entity", "1", {}, dt_naive_utc, "PREV")
    hash_ist = compute_audit_hash(1, "ACT", "entity", "1", {}, dt_aware_ist, "PREV")
    hash_est = compute_audit_hash(1, "ACT", "entity", "1", {}, dt_aware_est, "PREV")

    assert hash_naive == hash_ist == hash_est


