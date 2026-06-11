#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_NAME="${CLOUD_RUN_SERVICE:-northwind-agent-api}"
REGION="${GCP_REGION:-us-central1}"
PROJECT_ID="${GCP_PROJECT_ID:-${1:-}}"
ENV_FILE="${CLOUD_RUN_ENV_FILE:-${ROOT}/deploy/cloud-run.env.yaml}"

if ! command -v gcloud >/dev/null 2>&1; then
  echo "gcloud CLI is required: https://cloud.google.com/sdk/docs/install" >&2
  exit 1
fi

if [[ -z "${PROJECT_ID}" ]]; then
  echo "Set GCP_PROJECT_ID or pass the project ID as the first argument." >&2
  exit 1
fi

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "Missing ${ENV_FILE}" >&2
  echo "Create it from deploy/cloud-run.env.yaml.example and add real values." >&2
  exit 1
fi

if grep -Eq 'change-me|PROJECT_REF|INSTANCE_ID' "${ENV_FILE}"; then
  echo "${ENV_FILE} still contains placeholder values." >&2
  exit 1
fi

gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  --project "${PROJECT_ID}"

gcloud run deploy "${SERVICE_NAME}" \
  --project "${PROJECT_ID}" \
  --region "${REGION}" \
  --source "${ROOT}" \
  --allow-unauthenticated \
  --env-vars-file "${ENV_FILE}" \
  --cpu 1 \
  --memory 1Gi \
  --concurrency 20 \
  --timeout 300 \
  --min-instances 0 \
  --max-instances 1 \
  --port 8080 \
  --execution-environment gen2 \
  --quiet

SERVICE_URL="$(
  gcloud run services describe "${SERVICE_NAME}" \
    --project "${PROJECT_ID}" \
    --region "${REGION}" \
    --format 'value(status.url)'
)"

echo "Cloud Run service: ${SERVICE_URL}"
echo "Liveness endpoint: ${SERVICE_URL}/api/v1/health/live"
echo "Readiness endpoint: ${SERVICE_URL}/api/v1/health/ready"
