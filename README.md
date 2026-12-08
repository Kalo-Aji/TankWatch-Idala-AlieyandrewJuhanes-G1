# TankWatch

TankWatch is a Django application for account-specific LPG tank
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
## Deploment Link
https://tankwatch.onrender.com

## Test Accounts Per Role
Role: Admin
Username: Admin
Password: iamadmin123

Role: Supplier
Username: Petron
Password: iampetron123

Role: Driver
Username: Driver
Password: iamdriver123

Role: Client
Username: Client
Password: iamclient123

## Deployment Steps

The production service is hosted on Render and uses Supabase PostgreSQL. The
Render Blueprint is configured to deploy the `main` branch.

1. Push the application code and `render.yaml` to the GitHub repository's
   `main` branch. Keep `.env` and database credentials out of Git.
2. In Render, create or sync the Blueprint using this repository and its
   `render.yaml`. Confirm the web service is set to deploy from `main`.
3. In the Render service's environment settings, provide `DATABASE_URL` using
   the Supabase **Session Pooler** connection URI on port `5432`. The Blueprint
   generates `SECRET_KEY` and configures the production settings. Do not put
   the database URI in `render.yaml` or commit it to the repository.
4. Deploy the service. The `build.sh` script installs the requirements,
   collects static files, and applies Django database migrations. Render then
   starts the application with Gunicorn.
5. In Render's deployment page, confirm the latest deployment succeeds and
   that the live service is associated with the `main` branch. Open the
   deployment link above and verify the site loads.
6. If no administrator account exists, create one from the Render service
   Shell with `python manage.py createsuperuser`.

Render's filesystem is not persistent, so production data must stay in
Supabase rather than the local SQLite database. With Auto-Deploy enabled, new
commits pushed to `main` trigger a deployment.