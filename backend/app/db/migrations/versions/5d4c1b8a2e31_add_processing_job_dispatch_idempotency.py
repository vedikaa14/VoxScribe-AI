"""Add processing job dispatch idempotency fields.

Revision ID: 5d4c1b8a2e31
Revises: 7731d9f5d7ee
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5d4c1b8a2e31"
down_revision: Union[str, Sequence[str], None] = "7731d9f5d7ee"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "processing_jobs",
        sa.Column(
            "dispatch_status",
            sa.String(length=30),
            server_default="not_dispatched",
            nullable=False,
        ),
    )
    op.add_column(
        "processing_jobs",
        sa.Column(
            "dispatch_started_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "processing_jobs",
        sa.Column(
            "dispatched_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "processing_jobs",
        sa.Column(
            "cloud_run_execution_name",
            sa.String(length=1024),
            nullable=True,
        ),
    )
    op.add_column(
        "processing_jobs",
        sa.Column(
            "dispatch_attempt_id",
            sa.UUID(as_uuid=True),
            nullable=True,
        ),
    )
    op.create_index(
        op.f("ix_processing_jobs_dispatch_attempt_id"),
        "processing_jobs",
        ["dispatch_attempt_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_processing_jobs_dispatch_attempt_id"),
        table_name="processing_jobs",
    )
    op.drop_column("processing_jobs", "dispatch_attempt_id")
    op.drop_column("processing_jobs", "cloud_run_execution_name")
    op.drop_column("processing_jobs", "dispatched_at")
    op.drop_column("processing_jobs", "dispatch_started_at")
    op.drop_column("processing_jobs", "dispatch_status")
