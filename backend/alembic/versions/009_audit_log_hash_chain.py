"""Add prev_hash and entry_hash to audit_logs for cryptographic hash chain integrity.

Revision ID: 009_audit_log_hash_chain
Revises: 008_phase3_idempotent_indexes
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import context, op

revision = "009_audit_log_hash_chain"
down_revision = "008_phase3_idempotent_indexes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute("ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS prev_hash VARCHAR(64);")
        op.execute("ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS entry_hash VARCHAR(64);")
        op.execute("CREATE INDEX IF NOT EXISTS ix_audit_logs_entry_hash ON audit_logs (entry_hash);")
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "audit_logs" in tables:
        columns = [c["name"] for c in inspector.get_columns("audit_logs")]
        if "prev_hash" not in columns:
            op.add_column("audit_logs", sa.Column("prev_hash", sa.String(length=64), nullable=True))
        if "entry_hash" not in columns:
            op.add_column("audit_logs", sa.Column("entry_hash", sa.String(length=64), nullable=True))

        existing_indexes = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
        if "ix_audit_logs_entry_hash" not in existing_indexes:
            op.create_index("ix_audit_logs_entry_hash", "audit_logs", ["entry_hash"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "audit_logs" in tables:
        existing_indexes = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
        if "ix_audit_logs_entry_hash" in existing_indexes:
            op.drop_index("ix_audit_logs_entry_hash", table_name="audit_logs")

        columns = [c["name"] for c in inspector.get_columns("audit_logs")]
        if "entry_hash" in columns:
            op.drop_column("audit_logs", "entry_hash")
        if "prev_hash" in columns:
            op.drop_column("audit_logs", "prev_hash")
