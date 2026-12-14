"""Add bounded per-document retrieval ranking weight.

Revision ID: 0005_document_retrieval_weight
Revises: 0004_embedding_revision
"""

import sqlalchemy as sa

from alembic import op

revision = "0005_document_retrieval_weight"
down_revision = "0004_embedding_revision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "papers",
        sa.Column(
            "retrieval_weight",
            sa.Float(),
            server_default=sa.text("1.0"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_papers_retrieval_weight_range",
        "papers",
        "retrieval_weight >= 0.75 AND retrieval_weight <= 1.25",
    )


def downgrade() -> None:
    raise RuntimeError("Destructive downgrade is intentionally disabled")
