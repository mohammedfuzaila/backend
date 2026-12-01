# Fuzail Portfolio Backend (FastAPI + SQLAlchemy 2.0 + Alembic)

FastAPI port of the portfolio REST API preserving URL paths, response shapes, rate limits, Brevo SMTP notifications, PostgreSQL media streaming, and JWT authentication.

> Legacy Django code is preserved in [legacy_django/](legacy_django) until cutover approval.

## Stack

- **Framework**: FastAPI, Pydantic v2, `pydantic-settings`, `uvicorn`
- **Database**: PostgreSQL via `DATABASE_URL` (`psycopg` v3), SQLAlchemy 2.0, Alembic
- **Auth**: PyJWT (`HS256`, 24h access / 7d rotating refresh tokens with DB blacklist) + `pwdlib[argon2]`
- **Rate Limiting & Cache**: `slowapi` (contact `5/hour`, visits/track `30/hour`, failed login `5/15min` per IP & username), `cachetools` (`TTLCache` 60s on `/api/portfolio/`)
- **Media Storage**: PostgreSQL `media_files` (`LargeBinary`) behind `app/storage/base.py`

## Local Setup

1. Copy `.env.example` to `.env` and fill in `SECRET_KEY`, `DATABASE_URL`, `CORS_ORIGIN`, and Brevo SMTP variables:

   ```bash
   cp .env.example .env
   ```

2. Create/activate a Python 3.12+ virtual environment and install dependencies:

   ```bash
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   # Linux/macOS: source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. Run Alembic migrations:

   ```bash
   alembic upgrade head
   ```

4. Create the admin account (reads `ADMIN_USERNAME` and `ADMIN_PASSWORD` from env, minimum 12 characters, refuses overwrite if user exists):

   ```bash
   python -m app.scripts.create_admin
   ```

5. Optional: import an existing Django `dumpdata` export (`data_export.json`) into a fresh database:

   ```bash
   python -m app.scripts.import_django_dump ../legacy/data_export.json
   ```

6. Run the server:

   ```bash
   uvicorn app.main:app --reload --port 8000
   ```

## Docker (Local Use)

```bash
docker build -t portfolio-api .
docker run --rm -p 8000:8000 --env-file .env portfolio-api
```

## Verification & Linting

```bash
pytest -v
ruff check app tests
alembic check
```

## Render Deployment & Cutover

1. **Build Command**: `./build.sh` (installs `requirements.txt` and runs `alembic upgrade head`).
2. **Start Command**:

   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```

3. **Environment Variables** on Render Web Service:
   - `DATABASE_URL` — PostgreSQL connection string (from Render PostgreSQL DB)
   - `SECRET_KEY` — random signing key (`generateValue: true` in `render.yaml`)
   - `DEBUG` — `"False"`
   - `CORS_ORIGIN` — `"https://fuzailscript.netlify.app"` (never `"*"`)
   - `FRONTEND_URL` — `"https://fuzailscript.netlify.app"`
   - `EMAIL_HOST` — `"smtp-relay.brevo.com"`
   - `EMAIL_PORT` — `"587"`
   - `EMAIL_HOST_USER` — Brevo SMTP user
   - `EMAIL_HOST_PASSWORD` — Brevo SMTP password
   - `DEFAULT_FROM_EMAIL` — verified sender address
   - `RECIPIENT_EMAIL` — recipient address for contact form alerts
   - `PYTHON_VERSION` — `"3.12.0"`

4. **One-Time Database Import & Admin Creation on Fresh Render DB**:
   - Temporarily set `ADMIN_USERNAME` and `ADMIN_PASSWORD` in Render Shell (do not keep them permanently on the web service).
   - Run:
     ```bash
     alembic upgrade head
     python -m app.scripts.import_django_dump /path/to/data_export.json
     python -m app.scripts.create_admin
     ```
   - Unset `ADMIN_USERNAME` and `ADMIN_PASSWORD` once created.
