"""Add browser-owned model registrations."""
import sqlalchemy as sa
from alembic import op

revision = "292b85fb837e"
down_revision = "18ba009bf256"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("personal_models"):
        return
    op.create_table(
        "personal_models",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("owner", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("encrypted_key", sa.LargeBinary(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("owner", "provider", "name", name="uq_personal_owner_model"),
    )
    op.create_index("ix_personal_models_owner", "personal_models", ["owner"])


def downgrade():
    op.drop_table("personal_models")
