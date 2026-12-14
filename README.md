# Savomart SiteScout

## Project Description

A web-based application for analyzing potential business locations and managing physical property surveys. SiteScout helps Savomart teams in Chennai go from area selection to property scouting, catchment surveys, and an expansion recommendation.

## Technologies Used

- Frontend: React, TypeScript, Vite, Tailwind
- Backend: Django / Python, Django REST Framework, GeoDjango, Celery
- Database: PostgreSQL with PostGIS
- Cache and task broker: Redis
- Containerization: Docker and Docker Compose

## Prerequisites

- Docker Desktop
- Git

## How to Run

1. Clone the repository:

   ```bash
   git clone https://github.com/Gokul05032001/savi-mart-project.git
   ```

2. Navigate to the project directory:

   ```bash
   cd savi-mart-project
   ```

3. Configure environment variables.

   Copy the example file:

   ```bash
   cp .env.example .env
   ```

   On PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

   The defaults in `.env.example` are enough to start the Docker stack. Change these before sharing a deployment:

   | Variable | Purpose |
   |----------|---------|
   | `DJANGO_SECRET_KEY` | Django signing key. Replace `change-me-to-a-long-random-string`. |
   | `DJANGO_DEBUG` | `True` for local development. |
   | `DJANGO_ALLOWED_HOSTS` | Hosts allowed to call the API. |
   | `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Database name and credentials. Leave `POSTGRES_HOST=db` when using Docker Compose. |
   | `VITE_API_BASE_URL` | Frontend API address. Default is `http://localhost:8000/api`. |
   | `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL` | Optional. Leave `LLM_PROVIDER=none` to run without an AI key. |

   Do not commit `.env`. It is listed in `.gitignore`.

4. Build and start the application:

   ```bash
   docker compose up --build -d
   ```

5. Run database migrations.

   The backend container runs migrations on startup. To run them again:

   ```bash
   docker compose exec backend python manage.py migrate
   ```

   Demo users are seeded on first backend start. To seed again:

   ```bash
   docker compose exec backend python manage.py seed_demo_data
   ```

6. Access the application:

   - Frontend: http://localhost:5173
   - Backend: http://localhost:8000
   - API docs: http://localhost:8000/api/docs/
   - Health: http://localhost:8000/health/

### Demo login

Password for every seeded account: `password`

| Role | Email |
|------|-------|
| Administrator | `admin@savomart.local` |
| BD Manager | `gayathri@savomart.local` |
| BD Executive | `gokul@savomart.local` |
| Survey Manager | `neetha@savomart.local` |
| Survey Executive | `abhijith@savomart.local` |

## Stop Application

```bash
docker compose down
```

To remove the database and uploaded files as well:

```bash
docker compose down -v
```

## Project Structure

- `frontend`: React application
- `backend`: Django REST API, Celery worker, and Celery beat
- `docs`: Architecture, API design, and database schema
- `docker`: Nginx configuration for the production-style profile
- Database: PostgreSQL with PostGIS, started by Docker Compose
