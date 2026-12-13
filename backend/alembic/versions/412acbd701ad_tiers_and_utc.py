"""Add routing tiers and per-direction rates. Legacy timestamps represent UTC."""
from alembic import op
import sqlalchemy as sa

revision = "412acbd701ad"
down_revision = "292b85fb837e"
branch_labels = None
depends_on = None


def convert_dates(upgrade):
    if op.get_bind().dialect.name != "postgresql":
        return
    for table in ("models", "users", "conversations", "messages", "routing_logs", "model_metrics", "model_benchmarks"):
        inspector = sa.inspect(op.get_bind())
        if not inspector.has_table(table):
            continue
        for column in inspector.get_columns(table):
            dtype = column["type"]
            if isinstance(dtype, sa.DateTime) and dtype.timezone != upgrade:
                name = column["name"]
                op.alter_column(table, name, type_=sa.DateTime(timezone=upgrade),
                                postgresql_using=f"{name} AT TIME ZONE 'UTC'")


def upgrade():
    op.add_column("models", sa.Column("tier", sa.String(8), nullable=False, server_default="fast"))
    for direction in ("input", "output"):
        op.add_column("models", sa.Column(f"{direction}_cost_per_1k", sa.Float()))
    op.execute("UPDATE models SET tier='powerful' WHERE id IN ('seed-deepseek', 'seed-nemotron-3-openrouter', 'seed-laguna-s-2-1-openrouter')")
    op.execute("UPDATE models SET tier='tiny' WHERE id='seed-ling-3-0-flash-vl-openrouter'")
    convert_dates(True)


def downgrade():
    convert_dates(False)
    for column in ("tier", "input_cost_per_1k", "output_cost_per_1k"):
        op.drop_column("models", column)
