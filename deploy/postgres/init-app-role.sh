#!/bin/sh
set -eu

# Official postgres images run this once for a new data volume.
psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=app_password="$(cat /run/secrets/db_app_password)" <<'SQL'
CREATE ROLE labguide_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD :'app_password';
REVOKE ALL ON DATABASE labguide FROM PUBLIC;
GRANT CONNECT ON DATABASE labguide TO labguide_app;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO labguide_app;
SQL
