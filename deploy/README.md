# Local database development

Requirements: Docker Desktop running, Python 3.13 and dependencies from
`requirements.lock`. Commands run from the repository root.

```sh
.venv/bin/python deploy/prepare_local_database.py
docker compose up -d --wait db
.venv/bin/alembic upgrade head
.venv/bin/alembic current
PYTHONPATH=services/api/src .venv/bin/python deploy/import_sample_course.py
PYTHONPATH=services/api/src .venv/bin/python deploy/prepare_test_database.py
LABGUIDE_DB_NAME=labguide_test .venv/bin/python -m pytest services/api/integration_tests/test_database.py -q
```

The preparation command creates local secrets once and preserves existing
ones. Do not regenerate them to change a database password: initialization runs
only on the first start with an empty volume. `compose.yaml` records the image
digest, loopback port, secret mounts, named volume and database health check.

The first migration creates `courses` and grants business DML access to the
ordinary application role. Tests use unique synthetic rows and delete only
those rows. Run live database checks explicitly; the default offline test suite
does not start Docker or require a running database.

For ordinary stopping/restarting, use `docker compose stop db` and
`docker compose up -d --wait db`. `docker compose down` retains the named volume.
`docker compose down -v` removes the database data and is not a routine restart
command. Backups are a separate future task.

The API will use `labguide_app`; migrations use `labguide_admin`. See
[ADR-0002](../docs/decisions/0002-local-postgresql-and-migrations.md) for reasoning
and exact dependency versions. This database container is not the future
student-code execution sandbox.

Migration 0002 adds exercise snapshots, sessions, immutable code versions and
atomic request intents. The app can insert/read saved code but cannot update or
delete it. Importing the sample course is explicit and repeatable; it refuses
to change an already published ID/version. Full local page/API startup is
documented in [Mac local development](../docs/development/local-mac.md).

With the API running on port 8000, reproduce the database fault/recreation probe:

```sh
PYTHONPATH=services/api/src .venv/bin/python deploy/check_database_recovery.py
```

This temporarily stops/recreates only this project's database, preserves its
volume, checks actual HTTP states and a committed synthetic row, then cleans
up that row. Use it when a short local database interruption is acceptable.
