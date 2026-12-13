"""Record completed chat outcomes separately from legacy routing logs."""
from alembic import op
import sqlalchemy as sa

revision = "18ba009bf256"
down_revision = "63d22f76a4c1"
branch_labels = None
depends_on = None


def upgrade():
    if sa.inspect(op.get_bind()).has_table("routing_outcomes"):
        return
    op.create_table(
        "routing_outcomes",
        sa.Column("log_id", sa.String(), sa.ForeignKey("routing_logs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("success", sa.Boolean(), nullable=False),
    )


def downgrade():
    op.drop_table("routing_outcomes")
