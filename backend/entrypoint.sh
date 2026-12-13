#!/bin/sh
set -eu
python -c "from app.config.settings import settings; settings.validate_deployment()"
alembic upgrade head
python -m app.seed
exec "$@"
