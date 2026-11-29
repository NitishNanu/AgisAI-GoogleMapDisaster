"""Add blackboard_messages table for multi-agent coordination.

Revision ID: 011_blackboard_messages
Revises: 010_audit_log_unique_prev_hash
Create Date: 2026-11-28
"""

from alembic import context, op
import sqlalchemy as sa

revision = "011_blackboard_messages"
down_revision = "010_audit_log_unique_prev_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        op.execute(
            "CREATE TABLE IF NOT EXISTS blackboard_messages ("
            "id SERIAL PRIMARY KEY, "
            "incident_id INTEGER NOT NULL REFERENCES incidents(id) ON DELETE CASCADE, "
            "agent_name VARCHAR(50) NOT NULL, "
            "round_number INTEGER NOT NULL DEFAULT 1, "
            "message_type VARCHAR(50) NOT NULL, "
            "content JSON NOT NULL, "
            "status VARCHAR(50) NOT NULL DEFAULT 'POSTED', "
            "created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), "
            "updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
            ");"
        )
        return

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "blackboard_messages" not in tables:
        op.create_table(
            "blackboard_messages",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column("incident_id", sa.Integer(), sa.ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False),
            sa.Column("agent_name", sa.String(length=50), nullable=False),
            sa.Column("round_number", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("message_type", sa.String(length=50), nullable=False),
            sa.Column("content", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(length=50), nullable=False, server_default="POSTED"),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        )
        op.create_index("ix_blackboard_messages_incident_id", "blackboard_messages", ["incident_id"])
        op.create_index("ix_blackboard_messages_round", "blackboard_messages", ["incident_id", "round_number"])
        op.create_index("ix_blackboard_messages_created_at", "blackboard_messages", ["created_at"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = inspector.get_table_names()

    if "blackboard_messages" in tables:
        op.drop_table("blackboard_messages")
