#!/bin/sh
# Runs once when the local postgres container is created for the first time
# (docker-compose mounts it into /docker-entrypoint-initdb.d).
# Creates the same app_owner / app_rw roles we have on Cloud SQL.
set -eu

psql -v ON_ERROR_STOP=1 \
    --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    -v db_name="$POSTGRES_DB" \
    -v app_owner_password="$APP_OWNER_PASSWORD" \
    -v app_rw_password="$APP_RW_PASSWORD" \
    -f /db/roles.sql
