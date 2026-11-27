#!/usr/bin/env bash
# Zet de connector op Google Cloud Run en print het adres voor Claude.
# Uitvoeren in Google Cloud Shell, vanuit de map garmin-connector.
set -euo pipefail

PROJECT="${PROJECT:-$(gcloud config get-value project 2>/dev/null)}"
REGION="${REGION:-europe-west4}"          # Eemshaven, Nederland
SERVICE="${SERVICE:-garmin-connector}"
TOKEN_SECRET="${TOKEN_SECRET:-garmin-tokens}"
PATH_SECRET="${PATH_SECRET:-garmin-connector-path}"
PROFILE="${GARMIN_TOOL_PROFILE:-health,training,activities}"
SA_NAME="garmin-connector"
SA="$SA_NAME@$PROJECT.iam.gserviceaccount.com"

[ -n "$PROJECT" ] || { echo "Kies eerst een project: gcloud config set project <project-id>"; exit 1; }
cd "$(dirname "$0")/.."

echo "Project: $PROJECT  Regio: $REGION"
gcloud services enable run.googleapis.com secretmanager.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com --quiet

gcloud secrets describe "$TOKEN_SECRET" >/dev/null 2>&1 || {
  echo "Geheim '$TOKEN_SECRET' bestaat nog niet. Voer eerst scripts/upload-token.sh uit."; exit 1; }

# Geheim pad voor de URL: één keer aanmaken, daarna hergebruiken.
if ! gcloud secrets describe "$PATH_SECRET" >/dev/null 2>&1; then
  openssl rand -hex 24 | tr -d '\n' | gcloud secrets create "$PATH_SECRET" \
    --replication-policy=automatic --data-file=- --quiet
fi

# Eigen service-account met alleen toegang tot deze twee geheimen.
gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 || \
  gcloud iam service-accounts create "$SA_NAME" --display-name="Garmin connector" --quiet
for s in "$TOKEN_SECRET" "$PATH_SECRET"; do
  gcloud secrets add-iam-policy-binding "$s" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor --quiet >/dev/null
done
# Ververste Garmin-tokens terugschrijven (en de oude versie opruimen).
gcloud secrets add-iam-policy-binding "$TOKEN_SECRET" --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretVersionManager --quiet >/dev/null

gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --service-account "$SA" \
  --allow-unauthenticated \
  --min-instances 0 \
  --max-instances 1 \
  --cpu 1 --memory 512Mi \
  --concurrency 10 \
  --timeout 300 \
  --cpu-throttling \
  --set-env-vars "GARMIN_TOKEN_SECRET=$TOKEN_SECRET,GARMIN_TOOL_PROFILE=$PROFILE" \
  --set-secrets "CONNECTOR_SECRET_PATH=$PATH_SECRET:latest" \
  --quiet

URL="$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)')"
SECRET="$(gcloud secrets versions access latest --secret="$PATH_SECRET")"

echo
echo "================================================================"
echo " Klaar! Plak dit adres in Claude (Instellingen > Connectors):"
echo
echo "   $URL/$SECRET/mcp"
echo
echo " Deel dit adres met niemand: wie het heeft, kan je Garmin-data lezen."
echo "================================================================"
