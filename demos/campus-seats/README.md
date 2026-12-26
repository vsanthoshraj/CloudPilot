# Campus Seats · Three-tier graduation demo

Reserve a seat at a workshop and watch the remaining capacity change. All data is fictional. This is an anonymous, machine-local classroom demonstration.

| Tier | Function |
| --- | --- |
| Nginx and browser UI | Serves the booking page and proxies requests under /api |
| Python 3.12 and FastAPI | Validates requests and serializes bookings for each session |
| PostgreSQL 16 | Persists events and reservations with Alembic-managed tables |

## Run with Docker Compose

On Windows with Docker Desktop running Linux containers, open PowerShell in this repository and run **.\start.ps1**. On Linux or macOS generate a random password with the following commands in a fresh checkout.

~~~sh
test -f .env || (umask 077 && printf 'CAMPUS_DB_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env)
docker compose up --build -d --wait
~~~

Open [Campus Seats](http://127.0.0.1:8188). Only the web port is published and it binds to loopback. Keep the generated .env with the volume and never commit it. For another local copy set a unique Compose project name and CAMPUS_PORT. Use a different password and data volume for each environment.

## Presentation sequence

1. Book a workshop. Open a separate browser profile and refresh availability. The seat count is shared but the booking indicator is specific to the browser.
2. Run **docker compose restart api db** and wait for both services to recover. Refresh the first page to verify persistence.
3. Cancel the booking. In an empty local demo on port 8188 run **python smoke.py**. Ten requests compete for three seats and the test cancels its reservations afterward.
4. Stop with **docker compose down**. This preserves the database. Never remove the volume if you need the records.

The API uses a random browser UUID for a demonstration, not a user authentication system. Clear browser storage only after cancelling reservations. Do not expose this service publicly or enter personal information. Use a local connection or SSH tunnel for a remote demonstration. Add proper accounts, abuse protection and least-privilege database roles before wider use.

## Development

Use main for stable code and develop for reviewed changes. The current CloudPilot local agent runs single-container apps. Start this multi-service demo using Compose until there is a reviewed multi-service integration. Never deploy a repository's arbitrary Compose file through a privileged automation service.

The API installs locked, hash-checked dependencies. After updating api/pyproject.toml use uv lock followed by uv export --locked --no-dev --no-emit-project -o requirements.txt from api/. The API applies Alembic migrations at startup.
