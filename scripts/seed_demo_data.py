#!/usr/bin/env python
"""Documentation stub: how to seed Savomart SiteScout demo data.

The seeding logic lives in the Django management command
``backend/apps/accounts/management/commands/seed_demo_data.py``. Run it from
the ``backend`` directory (or inside the backend container):

    python manage.py seed_demo_data

Docker Compose:

    docker compose exec backend python manage.py seed_demo_data

Options:
    --skip-stores-sync   use built-in demo stores, never call the Savomart API
    --force-stores-sync  re-sync stores even if some already exist
    --users-only         only seed users and the Chennai location directory

What it creates (idempotent - safe to run repeatedly):
    * 4 demo users (password: demo1234)
        bdmanager@savomart.demo, bdexecutive@savomart.demo,
        surveymanager@savomart.demo, surveyexecutive@savomart.demo
    * Chennai LocationDirectory entries with seeded square boundaries
      (NOT official Survey of India polygons)
    * Savomart stores (live sync, falling back to labelled demo stores)
    * A sample COMPLETED Velachery analysis with hotspots (is_demo_data=True),
      plus a scouting assignment, 2 properties and a survey request with lanes

The container entrypoint runs this automatically when SEED_DEMO_DATA=True.
"""
import subprocess
import sys
from pathlib import Path

if __name__ == "__main__":
    backend = Path(__file__).resolve().parent.parent / "backend"
    sys.exit(
        subprocess.call([sys.executable, "manage.py", "seed_demo_data", *sys.argv[1:]], cwd=backend)
    )
