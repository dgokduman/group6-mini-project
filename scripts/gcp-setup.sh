#!/usr/bin/env bash
# Sets up everything on Google Cloud. Only needs to be run once.
#
# Creates whatever is missing: APIs, artifact registry, service accounts,
# Cloud SQL + database, secrets, IAM permissions, workload identity federation
# for github actions, the database roles, and the github repo variables.
# Running it again is fine, existing stuff is skipped (passwords are NOT regenerated).
#
# Needs: gcloud (logged in), cloud-sql-proxy, psql, python3, gh (optional)
#
#   gcloud auth login
#   PROJECT_ID=my-project GITHUB_REPO=owner/repo OPENALEX_API_KEY=<key> ./scripts/gcp-setup.sh
set -euo pipefail

: "${PROJECT_ID:?set PROJECT_ID}"
: "${GITHUB_REPO:?set GITHUB_REPO (owner/repo)}"
REGION="${REGION:-europe-west2}" # london
SQL_INSTANCE="${SQL_INSTANCE:-g6-db}"
DB_NAME="app"
AR_REPO="app"

DEPLOYER_SA="github-deployer@${PROJECT_ID}.iam.gserviceaccount.com"
RUNTIME_SA="api-runtime@${PROJECT_ID}.iam.gserviceaccount.com"
MIGRATOR_SA="db-migrator@${PROJECT_ID}.iam.gserviceaccount.com"
CONNECTION_NAME="${PROJECT_ID}:${REGION}:${SQL_INSTANCE}"

step() { printf '\n==> %s\n' "$*"; }
exists() { "$@" >/dev/null 2>&1; }
random_hex() { openssl rand -hex "${1:-24}"; }
# some IAM changes fail for a little while right after a resource is created
retry() {
    for _ in 1 2 3 4 5 6; do
        "$@" && return 0
        echo "  (not ready yet, trying again in 10s)"
        sleep 10
    done
    return 1
}

for tool in gcloud cloud-sql-proxy psql pg_isready python3 openssl; do
    command -v "$tool" >/dev/null || { echo "missing: $tool (see README)"; exit 1; }
done

gcloud config set project "$PROJECT_ID" >/dev/null
PROJECT_NUMBER="$(gcloud projects describe "$PROJECT_ID" --format='value(projectNumber)')"

step "Enabling APIs"
gcloud services enable \
    run.googleapis.com sqladmin.googleapis.com secretmanager.googleapis.com \
    artifactregistry.googleapis.com iam.googleapis.com iamcredentials.googleapis.com \
    sts.googleapis.com cloudresourcemanager.googleapis.com

step "Artifact Registry repo '${AR_REPO}'"
exists gcloud artifacts repositories describe "$AR_REPO" --location="$REGION" ||
    gcloud artifacts repositories create "$AR_REPO" --repository-format=docker --location="$REGION"

step "Service accounts"
created_sa=false
for sa in github-deployer api-runtime db-migrator; do
    if ! exists gcloud iam service-accounts describe "${sa}@${PROJECT_ID}.iam.gserviceaccount.com"; then
        gcloud iam service-accounts create "$sa" --display-name="$sa"
        created_sa=true
    fi
done
# new service accounts take a few seconds before IAM knows about them
if $created_sa; then sleep 15; fi

step "Cloud SQL instance '${SQL_INSTANCE}' (first time takes ~10 min)"
if ! exists gcloud sql instances describe "$SQL_INSTANCE"; then
    ADMIN_PASSWORD="$(random_hex 24)"
    # it gets a public IP but no authorized networks, so you can only connect
    # through the cloud sql connector (cloud run, cloud-sql-proxy) which checks IAM
    gcloud sql instances create "$SQL_INSTANCE" \
        --database-version=POSTGRES_17 --edition=ENTERPRISE --tier=db-f1-micro \
        --region="$REGION" --storage-size=10 --storage-type=SSD \
        --backup-start-time=03:00 --deletion-protection \
        --root-password="$ADMIN_PASSWORD"
    printf '%s' "$ADMIN_PASSWORD" | gcloud secrets create postgres-admin-password \
        --replication-policy=automatic --data-file=-
fi
exists gcloud sql databases describe "$DB_NAME" --instance="$SQL_INSTANCE" ||
    gcloud sql databases create "$DB_NAME" --instance="$SQL_INSTANCE"

step "Secrets"
create_secret() { # name value
    exists gcloud secrets describe "$1" ||
        printf '%s' "$2" | gcloud secrets create "$1" --replication-policy=automatic --data-file=-
}
socket="host=/cloudsql/${CONNECTION_NAME}"
create_secret jwt-secret-key "$(random_hex 32)"
# the openalex key can't be generated, it comes from https://openalex.org/settings/api.
# pass it as OPENALEX_API_KEY=... the first time, the deploy needs this secret
if [ -n "${OPENALEX_API_KEY:-}" ]; then
    create_secret openalex-api-key "$OPENALEX_API_KEY"
elif ! exists gcloud secrets describe openalex-api-key; then
    echo "WARNING: no openalex-api-key secret yet. Run again with OPENALEX_API_KEY=<key>, otherwise the deploy fails."
fi
create_secret database-url "postgresql+psycopg://app_rw:$(random_hex)@/${DB_NAME}?${socket}"
create_secret migrator-database-url "postgresql+psycopg://app_owner:$(random_hex)@/${DB_NAME}?${socket}"

step "Permissions for the api and the migrate job"
# each one can only read the secrets it actually needs
grant_secret() { # secret service-account
    gcloud secrets add-iam-policy-binding "$1" --member="serviceAccount:$2" \
        --role=roles/secretmanager.secretAccessor >/dev/null
}
grant_secret database-url "$RUNTIME_SA"
grant_secret jwt-secret-key "$RUNTIME_SA"
if exists gcloud secrets describe openalex-api-key; then
    grant_secret openalex-api-key "$RUNTIME_SA"
fi
grant_secret migrator-database-url "$MIGRATOR_SA"
for sa in "$RUNTIME_SA" "$MIGRATOR_SA"; do
    gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$sa" \
        --role=roles/cloudsql.client --condition=None >/dev/null
done

step "Permissions for github actions"
gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$DEPLOYER_SA" \
    --role=roles/run.admin --condition=None >/dev/null
gcloud artifacts repositories add-iam-policy-binding "$AR_REPO" --location="$REGION" \
    --member="serviceAccount:$DEPLOYER_SA" --role=roles/artifactregistry.writer >/dev/null
for sa in "$RUNTIME_SA" "$MIGRATOR_SA"; do
    gcloud iam service-accounts add-iam-policy-binding "$sa" \
        --member="serviceAccount:$DEPLOYER_SA" --role=roles/iam.serviceAccountUser >/dev/null
done

step "Workload identity federation for ${GITHUB_REPO} (main branch only)"
exists gcloud iam workload-identity-pools describe github --location=global ||
    gcloud iam workload-identity-pools create github --location=global --display-name="GitHub Actions"
exists gcloud iam workload-identity-pools providers describe github --location=global \
    --workload-identity-pool=github ||
    gcloud iam workload-identity-pools providers create-oidc github --location=global \
        --workload-identity-pool=github --display-name="GitHub" \
        --issuer-uri="https://token.actions.githubusercontent.com" \
        --attribute-mapping="google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref" \
        --attribute-condition="assertion.repository == '${GITHUB_REPO}' && assertion.ref == 'refs/heads/main'"
POOL="projects/${PROJECT_NUMBER}/locations/global/workloadIdentityPools/github"
retry gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER_SA" \
    --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/${POOL}/attribute.repository/${GITHUB_REPO}" >/dev/null

step "Database roles (app_owner / app_rw)"
PROJECT_ID="$PROJECT_ID" REGION="$REGION" SQL_INSTANCE="$SQL_INSTANCE" \
    "$(dirname "$0")/gcp-db-roles.sh"

step "GitHub repo variables"
# plain list instead of an associative array, macOS still ships bash 3.2
GH_VARS="GCP_PROJECT_ID=${PROJECT_ID}
GCP_REGION=${REGION}
CLOUDSQL_INSTANCE=${CONNECTION_NAME}
GCP_DEPLOYER_SA=${DEPLOYER_SA}
GCP_WIF_PROVIDER=${POOL}/providers/github"

if command -v gh >/dev/null && gh auth status >/dev/null 2>&1; then
    while IFS='=' read -r name value; do
        gh variable set "$name" --repo "$GITHUB_REPO" --body "$value"
    done <<< "$GH_VARS"
    echo "variables set on ${GITHUB_REPO}"
else
    echo "gh is not logged in, add these by hand (Settings > Secrets and variables > Actions > Variables):"
    echo "$GH_VARS" | sed 's/^/  /'
fi

echo
echo "All done. Push to main (or Actions > Deploy > Run workflow) to deploy."
