# ADR-0002: PostgreSQL development environment and explicit migrations

Status: accepted for local development. Date: 2026-10-22.

## Problem and choice

Sessions and execution evidence need durable storage. Use the planned PostgreSQL
stack in a project-scoped Docker Compose service, rather than installing a
separate database directly into the host. Compose also records the environment
needed to reproduce the setup.

The observed image is PostgreSQL 18.6 with pgvector 0.8.7 available. Pin
`pgvector/pgvector:0.8.7-pg18-trixie` to the downloaded manifest digest
`sha256:9d9c930220cb9bf2f956d10a8f909cf9973d9672ca0278aef2c1e6facccad2e0`.
The vector extension is not enabled or used by this increment. Retrieval remains
P2 work. Use the PostgreSQL 18 volume mount at `/var/lib/postgresql`.

## Tool roles

- Docker Compose: starts the database with a stable named data volume and a
  loopback-only port, `127.0.0.1:55432`.
- Psycopg 3.3.6: Python's PostgreSQL driver, using its binary distribution for
  local development.
- SQLAlchemy 2.1.6: typed connection URLs, pooled application connections and
  parameterized SQL execution. Do not construct URLs by concatenating secrets.
- Alembic 1.20.1: explicit versioned schema changes and an applied-revision
  record. The first migration creates `courses`, not the entire planned schema.
- python-dotenv 1.2.4: reads non-secret local host/port settings.

## Account and credential boundary

Database initialization creates `labguide_admin` for migrations and
`labguide_app` for application data access. Only explicit migration grants allow
application access to a table. The application cannot create databases, roles
or tables in the public schema. This does not implement learner authentication.

Generate separate random credentials under ignored `.local/`, preserving them on
repeat setup. The directory is owner-only (0700); files are readable by the
container's database user through Compose read-only secret mounts. This local
file mechanism is not an encrypted secret-management service. No password is
stored in Git or a database URL in configuration files. Container initialization
scripts run only for an empty volume; changing a local secret file does not
rotate an existing database password.

## Readiness and migration boundary

API startup must not silently perform migrations. Operators run `alembic upgrade
head` explicitly. `/health` describes API liveness. `/ready` will require a
working application-role connection and access to the current required
`courses` table. It will not claim the worker, model or entire product is ready.

## Alternatives and limits

SQLite is convenient for early persistence but differs from the planned
PostgreSQL concurrency, permissions and vector extension behavior. Ad-hoc manual
DDL is less reproducible than versioned migrations. A hosted database would add
an external account and deployment dependency before it is needed.

The local volume is persistence, not a backup. No production deployment,
cross-user authorization or untrusted-code isolation is established here.

## Verified official references

- [pgvector Docker image](https://github.com/pgvector/pgvector#docker)
- [PostgreSQL image and volume layout](https://hub.docker.com/_/postgres)
- [Compose volumes](https://docs.docker.com/reference/compose-file/volumes/)
- [Compose secrets](https://docs.docker.com/compose/how-tos/use-secrets/)
- [Psycopg installation](https://www.psycopg.org/psycopg3/docs/basic/install.html)
- [SQLAlchemy 2.1 connection URLs](https://docs.sqlalchemy.org/en/21/core/engines.html#creating-urls-programmatically)
- [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html)
