"""Partition analytics by signed browser identity."""
from alembic import op
import sqlalchemy as sa

revision = "b11a8314bc11"
down_revision = "412acbd701ad"


def upgrade():
    op.add_column("routing_logs", sa.Column("owner", sa.String(64)))
    op.create_index("ix_routing_logs_owner", "routing_logs", ["owner"])


def downgrade():
    op.drop_index("ix_routing_logs_owner", table_name="routing_logs")
    op.drop_column("routing_logs", "owner")
