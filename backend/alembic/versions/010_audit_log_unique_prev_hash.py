"""Add unique partial index on audit_logs.prev_hash ignoring nulls.

Revision ID: 010_audit_log_unique_prev_hash
Revises: 009_audit_log_hash_chain
Create Date: 2026-11-27
"""

from alembic import context, op
import sqlalchemy as sa

revision = "010_audit_log_unique_prev_hash"
down_revision = "009_audit_log_hash_chain"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_audit_logs_prev_hash "
            "ON audit_logs (prev_hash) WHERE prev_hash IS NOT NULL;"
        )
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "audit_logs" in tables:
        existing_indexes = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
        if "uq_audit_logs_prev_hash" not in existing_indexes:
            op.create_index(
                "uq_audit_logs_prev_hash",
                "audit_logs",
                ["prev_hash"],
                unique=True,
                postgresql_where=sa.text("prev_hash IS NOT NULL"),
                sqlite_where=sa.text("prev_hash IS NOT NULL"),
            )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "audit_logs" in tables:
        existing_indexes = [idx["name"] for idx in inspector.get_indexes("audit_logs")]
        if "uq_audit_logs_prev_hash" in existing_indexes:
            op.drop_index("uq_audit_logs_prev_hash", table_name="audit_logs")
