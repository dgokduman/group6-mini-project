#!/usr/bin/env bash
# Creates the app_owner / app_rw roles on Cloud SQL (runs db/roles.sql).
# gcp-setup.sh already calls this, you only need it on its own if that step failed.
#
# Needs: gcloud (logged in), cloud-sql-proxy, psql, python3
# The proxy only listens on 127.0.0.1 and gets stopped at the end.
#
#   PROJECT_ID=my-project ./scripts/gcp-db-roles.sh
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-europe-west2}"
SQL_INSTANCE="${SQL_INSTANCE:-g6-db}"
PROXY_PORT="${PROXY_PORT:-5433}"
cd "$(dirname "$0")/.."

secret() { gcloud secrets versions access latest --secret="$1" --project="$PROJECT_ID"; }
# the app passwords are only stored inside the database URLs, so take them from there
url_password() {
    python3 -c 'import sys, urllib.parse as u; print(u.unquote(u.urlsplit(sys.argv[1]).password))' "$1"
}

ADMIN_PASSWORD="$(secret postgres-admin-password)"
OWNER_PASSWORD="$(url_password "$(secret migrator-database-url)")"
RW_PASSWORD="$(url_password "$(secret database-url)")"

cloud-sql-proxy --gcloud-auth --address 127.0.0.1 --port "$PROXY_PORT" \
    "${PROJECT_ID}:${REGION}:${SQL_INSTANCE}" &
PROXY_PID=$!
trap 'kill "$PROXY_PID" 2>/dev/null || true' EXIT

# wait for the proxy to be ready
for _ in $(seq 1 20); do
    pg_isready -q -h 127.0.0.1 -p "$PROXY_PORT" && break
    sleep 1
done

PGPASSWORD="$ADMIN_PASSWORD" psql \
    "host=127.0.0.1 port=${PROXY_PORT} user=postgres dbname=app sslmode=disable" \
    -v ON_ERROR_STOP=1 -v db_name=app \
    -v app_owner_password="$OWNER_PASSWORD" -v app_rw_password="$RW_PASSWORD" \
    -f db/roles.sql

echo "database roles are ready"
