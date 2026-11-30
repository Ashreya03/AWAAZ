#!/bin/sh
set -eu

alembic upgrade head
if [ "${AWAAZ_DEMO_SEED:-true}" = "true" ]; then
  python -m app.seed
  if python -c 'import importlib.util, sys; sys.exit(0 if importlib.util.find_spec("app.seed_offices") else 1)'; then
    python -m app.seed_offices
  fi
fi
exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips="*"
