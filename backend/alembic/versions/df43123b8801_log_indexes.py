from alembic import op

revision = "df43123b8801"
down_revision = "b11a8314bc11"


def upgrade():
    for field in ("created_at", "model_id"):
        op.create_index("ix_routing_logs_" + field, "routing_logs", [field])


def downgrade():
    for field in ("created_at", "model_id"):
        op.drop_index("ix_routing_logs_" + field, table_name="routing_logs")
