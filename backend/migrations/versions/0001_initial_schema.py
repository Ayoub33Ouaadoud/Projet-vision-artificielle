"""Initial AutoInspect AI schema.

Revision ID: 0001_initial
Revises:
"""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("vehicle_uid", sa.String(length=80), nullable=False),
        sa.Column("make", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("registration", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_vehicles_vehicle_uid", "vehicles", ["vehicle_uid"], unique=True)
    op.create_index("ix_vehicles_registration", "vehicles", ["registration"])

    op.create_table(
        "inspections",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("reference", sa.String(length=40), nullable=False),
        sa.Column("vehicle_id", sa.Integer(), sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("inspection_type", sa.String(length=20), nullable=False),
        sa.Column("inspected_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
        sa.Column("status", sa.String(length=24), nullable=False, server_default=sa.text("'created'")),
        sa.Column("human_validation_status", sa.String(length=32), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("ix_inspections_reference", "inspections", ["reference"], unique=True)
    op.create_index("ix_inspections_vehicle_id", "inspections", ["vehicle_id"])

    op.create_table(
        "media",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inspection_id", sa.Integer(), sa.ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("stored_name", sa.String(length=255), nullable=False),
        sa.Column("media_type", sa.String(length=16), nullable=False),
        sa.Column("angle", sa.String(length=80), nullable=True),
        sa.Column("analysis_status", sa.String(length=24), nullable=False, server_default=sa.text("'pending'")),
        sa.Column("annotated_name", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_media_stored_name", "media", ["stored_name"], unique=True)
    op.create_index("ix_media_inspection_id", "media", ["inspection_id"])

    op.create_table(
        "damages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("media_id", sa.Integer(), sa.ForeignKey("media.id", ondelete="CASCADE"), nullable=False),
        sa.Column("predicted_class", sa.String(length=80), nullable=False),
        sa.Column("predicted_severity", sa.String(length=24), nullable=False, server_default=sa.text("'moderate'")),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("corrected_class", sa.String(length=80), nullable=True),
        sa.Column("corrected_severity", sa.String(length=24), nullable=True),
        sa.Column("area_ratio", sa.Float(), nullable=True),
        sa.Column("component", sa.String(length=100), nullable=True),
        sa.Column("zone", sa.String(length=100), nullable=True),
        sa.Column("bbox_json", sa.Text(), nullable=True),
        sa.Column("mask_json", sa.Text(), nullable=True),
        sa.Column("model_payload", sa.Text(), nullable=True),
        sa.Column("corrected_by", sa.String(length=100), nullable=True),
        sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_damages_media_id", "damages", ["media_id"])

    op.create_table(
        "damage_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("before_damage_id", sa.Integer(), sa.ForeignKey("damages.id", ondelete="CASCADE"), nullable=True),
        sa.Column("after_damage_id", sa.Integer(), sa.ForeignKey("damages.id", ondelete="SET NULL"), nullable=True),
        sa.Column("match_status", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("human_review_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("explanation", sa.Text(), nullable=False),
    )
    op.create_index("ix_damage_matches_before_damage_id", "damage_matches", ["before_damage_id"])
    op.create_index("ix_damage_matches_after_damage_id", "damage_matches", ["after_damage_id"])

    op.create_table(
        "repair_operations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("operation_key", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("default_part", sa.String(length=100), nullable=False, server_default=sa.text("'pièce non identifiée'")),
        sa.Column("source", sa.String(length=40), nullable=False, server_default=sa.text("'demo_catalog'")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.create_index("ix_repair_operations_operation_key", "repair_operations", ["operation_key"], unique=True)

    op.create_table(
        "repair_estimates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inspection_id", sa.Integer(), sa.ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("batch_ref", sa.String(length=40), nullable=False),
        sa.Column("operation_id", sa.Integer(), sa.ForeignKey("repair_operations.id", ondelete="SET NULL"), nullable=True),
        sa.Column("damage_ids_json", sa.Text(), nullable=False),
        sa.Column("part", sa.String(length=100), nullable=False),
        sa.Column("operation_name", sa.String(length=120), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False, server_default=sa.text("'MAD'")),
        sa.Column("cost_min", sa.Float(), nullable=False),
        sa.Column("cost_max", sa.Float(), nullable=False),
        sa.Column("assumptions_json", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False, server_default=sa.text("'demo_catalog'")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_repair_estimates_inspection_id", "repair_estimates", ["inspection_id"])
    op.create_index("ix_repair_estimates_batch_ref", "repair_estimates", ["batch_ref"])

    op.create_table(
        "reports",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("inspection_id", sa.Integer(), sa.ForeignKey("inspections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("report_type", sa.String(length=16), nullable=False, server_default=sa.text("'pdf'")),
        sa.Column("stored_name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("CURRENT_TIMESTAMP")),
    )
    op.create_index("ix_reports_inspection_id", "reports", ["inspection_id"])
    op.create_index("ix_reports_stored_name", "reports", ["stored_name"], unique=True)


def downgrade() -> None:
    op.drop_table("reports")
    op.drop_table("repair_estimates")
    op.drop_table("repair_operations")
    op.drop_table("damage_matches")
    op.drop_table("damages")
    op.drop_table("media")
    op.drop_table("inspections")
    op.drop_table("vehicles")
