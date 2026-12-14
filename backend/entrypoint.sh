#!/bin/bash
set -e

echo "Waiting for database..."
python <<'PY'
import os, time, sys
import psycopg2

host = os.environ.get("POSTGRES_HOST", "db")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
user = os.environ.get("POSTGRES_USER", "sitescout")
password = os.environ.get("POSTGRES_PASSWORD", "sitescout")
dbname = os.environ.get("POSTGRES_DB", "sitescout")

for i in range(60):
    try:
        conn = psycopg2.connect(host=host, port=port, user=user, password=password, dbname=dbname)
        conn.close()
        print("Database is ready.")
        sys.exit(0)
    except Exception as exc:
        print(f"DB not ready ({i+1}/60): {exc}")
        time.sleep(2)
print("Database connection failed.", file=sys.stderr)
sys.exit(1)
PY

echo "Generating migrations if missing..."
python manage.py makemigrations --noinput

echo "Running migrations..."
python manage.py migrate --noinput

echo "Collecting static files..."
python manage.py collectstatic --noinput || true

if [ "${SEED_DEMO_DATA:-True}" = "True" ]; then
  echo "Seeding demo data (idempotent)..."
  python manage.py seed_demo_data || true
fi

exec "$@"
