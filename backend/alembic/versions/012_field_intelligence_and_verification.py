"""add field_intelligence, escalation_proposals, and incident_updates verification/NLP columns

Revision ID: 012_field_intelligence
Revises: 1c42000d1896
Create Date: 2026-12-04 12:42:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "012_field_intelligence"
down_revision: str | Sequence[str] | None = "1c42000d1896"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create/extend incident_updates and add field_intelligence & escalation_proposals."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "incident_updates" not in existing_tables:
        op.create_table(
            "incident_updates",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("incident_id", sa.Integer(), nullable=False),
            sa.Column("user_id", sa.Integer(), nullable=False),
            sa.Column("author_name", sa.String(length=120), nullable=False),
            sa.Column("author_role", sa.String(length=30), nullable=False),
            sa.Column("update_type", sa.String(length=40), server_default="SITUATION_UPDATE", nullable=False),
            sa.Column("severity_report", sa.String(length=20), nullable=True),
            sa.Column("message", sa.Text(), nullable=False),
            sa.Column("people_affected_estimate", sa.Integer(), nullable=True),
            sa.Column("verification_status", sa.String(length=20), server_default="UNVERIFIED", nullable=False),
            sa.Column("verified_by", sa.Integer(), nullable=True),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("verification_notes", sa.String(length=500), nullable=True),
            sa.Column("nlp_extraction", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            sa.Column("extraction_confidence", sa.Float(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.CheckConstraint(
                "verification_status IN ('UNVERIFIED','VERIFIED','REJECTED')",
                name="ck_incident_updates_verification_status",
            ),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
            sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_incident_updates_id", "incident_updates", ["id"], unique=False)
        op.create_index("ix_incident_updates_incident_id", "incident_updates", ["incident_id"], unique=False)
        op.create_index("ix_incident_updates_user_id", "incident_updates", ["user_id"], unique=False)
        op.create_index("ix_incident_updates_verification_status", "incident_updates", ["verification_status"], unique=False)
    else:
        existing_cols = {c["name"] for c in inspector.get_columns("incident_updates")}
        existing_indexes = {i["name"] for i in inspector.get_indexes("incident_updates")}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys("incident_updates") if fk.get("name")}
        existing_checks = {ck["name"] for ck in inspector.get_check_constraints("incident_updates") if ck.get("name")}

        if "verification_status" not in existing_cols:
            op.add_column(
                "incident_updates",
                sa.Column("verification_status", sa.String(length=20), server_default="UNVERIFIED", nullable=False),
            )
        if "verified_by" not in existing_cols:
            op.add_column("incident_updates", sa.Column("verified_by", sa.Integer(), nullable=True))
        if "verified_at" not in existing_cols:
            op.add_column("incident_updates", sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        if "verification_notes" not in existing_cols:
            op.add_column("incident_updates", sa.Column("verification_notes", sa.String(length=500), nullable=True))
        if "nlp_extraction" not in existing_cols:
            op.add_column(
                "incident_updates",
                sa.Column("nlp_extraction", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
            )
        if "extraction_confidence" not in existing_cols:
            op.add_column("incident_updates", sa.Column("extraction_confidence", sa.Float(), nullable=True))

        if "fk_incident_updates_verified_by" not in existing_fks:
            op.create_foreign_key(
                "fk_incident_updates_verified_by",
                "incident_updates",
                "users",
                ["verified_by"],
                ["id"],
                ondelete="SET NULL",
            )
        if "ck_incident_updates_verification_status" not in existing_checks:
            op.create_check_constraint(
                "ck_incident_updates_verification_status",
                "incident_updates",
                "verification_status IN ('UNVERIFIED','VERIFIED','REJECTED')",
            )
        if "ix_incident_updates_verification_status" not in existing_indexes:
            op.create_index(
                "ix_incident_updates_verification_status",
                "incident_updates",
                ["verification_status"],
                unique=False,
            )

    if "field_intelligence" not in existing_tables:
        op.create_table(
            "field_intelligence",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("incident_id", sa.Integer(), nullable=False),
            sa.Column("total_updates_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("verified_updates_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("unverified_updates_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("weighted_signal_score", sa.Float(), server_default="0", nullable=False),
            sa.Column("confidence", sa.Float(), server_default="0", nullable=False),
            sa.Column("escalation_recommended", sa.Boolean(), server_default="false", nullable=False),
            sa.Column("advisory_severity", sa.String(length=20), nullable=True),
            sa.Column("advisory_people_affected", sa.Integer(), nullable=True),
            sa.Column("advisory_casualties", sa.Integer(), nullable=True),
            sa.Column("advisory_trapped_count", sa.Integer(), server_default="0", nullable=False),
            sa.Column("hazards", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("blocked_roads", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("requested_vehicles", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("source_update_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("last_update_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("incident_id"),
        )
        op.create_index("ix_field_intelligence_id", "field_intelligence", ["id"], unique=False)
        op.create_index("ix_field_intelligence_incident_id", "field_intelligence", ["incident_id"], unique=True)

    if "escalation_proposals" not in existing_tables:
        op.create_table(
            "escalation_proposals",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("incident_id", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(length=20), server_default="PENDING", nullable=False),
            sa.Column("proposed_severity", sa.String(length=20), nullable=True),
            sa.Column("proposed_estimated_affected_people", sa.Integer(), nullable=True),
            sa.Column("proposed_estimated_casualties", sa.Integer(), nullable=True),
            sa.Column("trigger_reason", sa.String(length=500), nullable=False),
            sa.Column("supporting_update_ids", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
            sa.Column("reviewed_by", sa.Integer(), nullable=True),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("review_notes", sa.String(length=500), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
            sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED')", name="ck_escalation_proposals_status"),
            sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["reviewed_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_escalation_proposals_id", "escalation_proposals", ["id"], unique=False)
        op.create_index("ix_escalation_proposals_incident_id", "escalation_proposals", ["incident_id"], unique=False)
        op.create_index("ix_escalation_proposals_status", "escalation_proposals", ["status"], unique=False)


def downgrade() -> None:
    """Revert field_intelligence, escalation_proposals, and incident_updates additions."""
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())

    if "escalation_proposals" in existing_tables:
        op.drop_index("ix_escalation_proposals_status", table_name="escalation_proposals")
        op.drop_index("ix_escalation_proposals_incident_id", table_name="escalation_proposals")
        op.drop_index("ix_escalation_proposals_id", table_name="escalation_proposals")
        op.drop_table("escalation_proposals")

    if "field_intelligence" in existing_tables:
        op.drop_index("ix_field_intelligence_incident_id", table_name="field_intelligence")
        op.drop_index("ix_field_intelligence_id", table_name="field_intelligence")
        op.drop_table("field_intelligence")

    if "incident_updates" in existing_tables:
        existing_cols = {c["name"] for c in inspector.get_columns("incident_updates")}
        existing_indexes = {i["name"] for i in inspector.get_indexes("incident_updates")}
        existing_fks = {fk["name"] for fk in inspector.get_foreign_keys("incident_updates") if fk.get("name")}
        existing_checks = {ck["name"] for ck in inspector.get_check_constraints("incident_updates") if ck.get("name")}

        if "ix_incident_updates_verification_status" in existing_indexes:
            op.drop_index("ix_incident_updates_verification_status", table_name="incident_updates")
        if "ck_incident_updates_verification_status" in existing_checks:
            op.drop_constraint("ck_incident_updates_verification_status", "incident_updates", type_="check")
        if "fk_incident_updates_verified_by" in existing_fks:
            op.drop_constraint("fk_incident_updates_verified_by", "incident_updates", type_="foreignkey")
        for col in (
            "extraction_confidence",
            "nlp_extraction",
            "verification_notes",
            "verified_at",
            "verified_by",
            "verification_status",
        ):
            if col in existing_cols:
                op.drop_column("incident_updates", col)
