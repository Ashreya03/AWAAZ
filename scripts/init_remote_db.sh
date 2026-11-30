#!/bin/sh
# Initialise a remote (Supabase) database once from a local machine.
# This is deliberately NOT run at Vercel cold start.
set -eu

if [ -z "${DATABASE_URL:-}" ]; then
  echo "Usage: DATABASE_URL='postgresql+psycopg://user:password@host:6543/postgres?sslmode=require' $0" >&2
  echo "DATABASE_URL is required. Use the Supabase transaction-pooler connection string." >&2
  exit 2
fi

echo "WARNING: about to apply migrations and seed FICTIONAL demo data." >&2
echo "Run this once against a disposable or development database only." >&2

cd "$(dirname "$0")/../awaaz/backend"

alembic upgrade head
python -m app.seed
if python -c 'import importlib.util, sys; sys.exit(0 if importlib.util.find_spec("app.seed_offices") else 1)'; then
  python -m app.seed_offices
fi

echo "Remote database initialised."
