"""Phase 3 idempotent verification of performance indexes.

Revision ID: 008_phase3_idempotent_indexes
Revises: 007_phase2_indexes_and_constraints
Create Date: 2026-11-25
"""

import sqlalchemy as sa
from alembic import context, op

revision = "008_phase3_idempotent_indexes"
down_revision = "007_phase2_indexes_and_constraints"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute("CREATE INDEX IF NOT EXISTS ix_ai_decisions_incident_id ON ai_decisions (incident_id);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_ai_decisions_resource_id ON ai_decisions (resource_id);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_ai_decisions_hospital_id ON ai_decisions (hospital_id);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_ai_decisions_status_incident ON ai_decisions (status, incident_id);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_ai_decisions_incident_resource_hospital ON ai_decisions (incident_id, resource_id, hospital_id);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_scenarios_created_by ON scenarios (created_by);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_entity ON audit_logs (entity_type, entity_id);")
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    # 1. ai_decisions indexes
    if "ai_decisions" in tables:
        existing = [idx["name"] for idx in inspector.get_indexes("ai_decisions")]
        if "ix_ai_decisions_incident_id" not in existing and "ix_ai_decisions_incident" not in existing:
            op.create_index("ix_ai_decisions_incident_id", "ai_decisions", ["incident_id"], unique=False)
        if "ix_ai_decisions_resource_id" not in existing:
            op.create_index("ix_ai_decisions_resource_id", "ai_decisions", ["resource_id"], unique=False)
        if "ix_ai_decisions_hospital_id" not in existing:
            op.create_index("ix_ai_decisions_hospital_id", "ai_decisions", ["hospital_id"], unique=False)
        if "ix_ai_decisions_status_incident" not in existing:
            op.create_index("ix_ai_decisions_status_incident", "ai_decisions", ["status", "incident_id"], unique=False)
        if "ix_ai_decisions_incident_resource_hospital" not in existing:
            op.create_index("ix_ai_decisions_incident_resource_hospital", "ai_decisions", ["incident_id", "resource_id", "hospital_id"], unique=False)

    # 2. scenarios indexes
    if "scenarios" in tables:
        existing = [idx["name"] for idx in inspector.get_indexes("scenarios")]
        if "ix_scenarios_created_by" not in existing:
            op.create_index("ix_scenarios_created_by", "scenarios", ["created_by"], unique=False)

    # 3. audit_logs indexes
    if "audit_logs" in tables:
        existing = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
        if "ix_audit_logs_entity" not in existing and "ix_audit_logs_entity_type_id" not in existing:
            op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"], unique=False)


def downgrade() -> None:
    # Retain indexes in downgrade unless explicitly rolling back
    pass
