# TankWatch

TankWatch is a Django application for account-specific LPG tank simulation and
usage tracking. Members can record consumption, review their consumption
history, and edit or delete their own records. Changes update their remaining
tank balance. Administrators can view member levels and adjust a member's
simulated tank percentage.

Consumption records belong to the user who created them. Members can access
their own tracker; administrators have separate controls for managing member
tank levels.

## Requirements

- Python 3.10 or later
- Dependencies listed in `requirements.txt`

## Local setup on Windows

Run these commands in PowerShell from the project folder:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
```

Before starting the application, set `SECRET_KEY` in `.env` to a randomly
generated value. The generation command is documented in `.env.example`.
The `.env.example` file is for local development only. In production, set
`DEBUG=False` and configure `ALLOWED_HOSTS`; HTTPS redirects, one-year HSTS,
and secure session/CSRF cookies are enabled by default. If TLS terminates at a
trusted reverse proxy that overwrites `X-Forwarded-Proto`, set
`TRUST_X_FORWARDED_PROTO=True`. Do not enable that option unless the proxy is
trusted and prevents clients from supplying that header.

The default `.env.example` configuration uses SQLite. The local database file
is created as `db.sqlite3` and is ignored by Git. Keep `.env` private; it is
also ignored by Git.

Apply database migrations, optionally create an administrator, then start the
development server:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open <http://127.0.0.1:8000/> in a browser. Public registration is available
from the login page. Administrators can create and manage accounts in the
custom admin console.

## Database configuration

SQLite is the default for local development. To use Supabase, copy the
**Session Pooler** URI from the Supabase dashboard (use the session pooler on
port `5432`) into the private `.env` file:

```dotenv
USE_SQLITE=False
DATABASE_URL=postgresql://postgres.<project-ref>:<encoded-password>@aws-0-<region>.pooler.supabase.com:5432/postgres
DB_SSL_REQUIRE=True
```

Replace the placeholders with the URI Supabase provides; URL-encode reserved
characters in the database password. Do not commit or share the completed URI.
The `dj-database-url` settings parse the PostgreSQL URI and add `sslmode=require`
when `DB_SSL_REQUIRE=True`. `psycopg2-binary` supplies Django's PostgreSQL
driver. To return to local SQLite, set `USE_SQLITE=True`.

After configuring `.env`, verify and migrate the selected database:

```powershell
python manage.py check
python manage.py migrate
```

`python manage.py check` validates Django configuration but does not prove that
the Supabase database is reachable; successful migrations confirm connectivity
and apply the schema.

Never commit `.env` or database credentials.

## Deploying to Render

The repository includes a Render Blueprint (`render.yaml`) and build script
(`build.sh`). In Render, create a Blueprint from this repository and provide
`DATABASE_URL` as the Supabase **Session Pooler** connection URI (port `5432`).
The Blueprint generates `SECRET_KEY` and sets production security options.
Render supplies `RENDER_EXTERNAL_HOSTNAME`; Django uses it for allowed hosts
and CSRF trusted origins.
For a custom domain, add its hostname to `ALLOWED_HOSTS` and its HTTPS origin
to `CSRF_TRUSTED_ORIGINS` in the Render environment.

The build installs dependencies, collects static files, and applies database
migrations. After the first successful deploy, create an administrator from
the Render service Shell:

```sh
python manage.py createsuperuser
```

The SQLite setting remains available for local development. Render's
filesystem is not persistent, so do not use SQLite as the production database.

## Tests and checks

Run the test suite:

```powershell
python manage.py test
```

Run Django's configuration check:

```powershell
python manage.py check
```
