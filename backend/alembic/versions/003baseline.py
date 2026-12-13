"""Base schema for fresh databases and pre-Alembic deployments."""
from alembic import op
import sqlalchemy as sa

revision = "003baseline"
down_revision = None


def upgrade():
    tables = sa.inspect(op.get_bind()).get_table_names()
    if "models" not in tables:
        op.create_table("models",
            sa.Column("id", sa.String, primary_key=True),
            sa.Column("name", sa.String, nullable=False),
            sa.Column("provider", sa.String, nullable=False),
            sa.Column("description", sa.String),
            sa.Column("cost_per_1k_tokens", sa.Float),
            sa.Column("supports_streaming", sa.Boolean),
            sa.Column("supports_vision", sa.Boolean),
            sa.Column("supports_tools", sa.Boolean),
            sa.Column("is_active", sa.Boolean),
            sa.Column("created_at", sa.DateTime),
            sa.Column("updated_at", sa.DateTime),
            sa.Column("supports_function_calling", sa.Boolean),
            sa.Column("supports_json_mode", sa.Boolean),
            sa.Column("context_window", sa.Integer),
            sa.Column("max_output_tokens", sa.Integer),
            sa.CheckConstraint("cost_per_1k_tokens >= 0", name="ck_models_non_negative_cost"),
            sa.CheckConstraint("context_window > 0", name="ck_models_positive_context_window"),
            sa.CheckConstraint("max_output_tokens > 0", name="ck_models_positive_max_output_tokens"))
        op.create_index("ix_models_name", "models", ["name"], unique=True)
    if "conversations" not in tables:
        op.create_table("conversations",
            sa.Column("id", sa.String, primary_key=True),
            sa.Column("user_id", sa.String, nullable=False),
            sa.Column("title", sa.String), sa.Column("summary", sa.JSON),
            sa.Column("created_at", sa.DateTime), sa.Column("updated_at", sa.DateTime))
        op.create_index("ix_conversations_user_id", "conversations", ["user_id"])
    if "messages" not in tables:
        op.create_table("messages",
            sa.Column("id", sa.String, primary_key=True),
            sa.Column("conversation_id", sa.String, sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("role", sa.String, nullable=False), sa.Column("content", sa.Text, nullable=False),
            sa.Column("tool_calls", sa.JSON), sa.Column("token_count", sa.Integer),
            sa.Column("created_at", sa.DateTime))
    if "routing_logs" not in tables:
        op.create_table("routing_logs",
            sa.Column("id", sa.String, primary_key=True),
            sa.Column("conversation_id", sa.String, sa.ForeignKey("conversations.id", ondelete="CASCADE")),
            sa.Column("model_id", sa.String, sa.ForeignKey("models.id", ondelete="SET NULL")),
            sa.Column("intent_detected", sa.String), sa.Column("complexity_score", sa.String),
            sa.Column("latency_ms", sa.Float), sa.Column("total_tokens", sa.Integer),
            sa.Column("estimated_cost", sa.Float), sa.Column("cache_hit", sa.Boolean),
            sa.Column("is_fallback", sa.Boolean), sa.Column("evaluation_score", sa.Float),
            sa.Column("created_at", sa.DateTime))


def downgrade():
    for name in ("routing_logs", "messages", "conversations", "models"):
        op.drop_table(name)
