#!/usr/bin/env bash
# Logt één keer in bij Garmin (met MFA als dat aan staat) en zet het
# inlogtoken in Google Secret Manager. Het token blijft niet op deze computer.
# Uitvoeren in Google Cloud Shell of op een computer met gcloud.
set -euo pipefail

TOKEN_SECRET="${TOKEN_SECRET:-garmin-tokens}"
UPSTREAM="git+https://github.com/Taxuspt/garmin_mcp@a2ca5fcac34524b83814fe2fcf3d479f8a75983f"

if ! command -v uvx >/dev/null 2>&1; then
  echo "uv installeren..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

gcloud services enable secretmanager.googleapis.com --quiet

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
chmod 700 "$TMP"

echo
echo "Log nu in met je Garmin Connect-account (e-mail, wachtwoord, eventueel MFA-code)."
uvx --python 3.12 --from "$UPSTREAM" garmin-mcp-auth --token-path "$TMP/tokens" --force-reauth

FILE="$TMP/tokens/garmin_tokens.json"
[ -s "$FILE" ] || { echo "Geen tokenbestand gevonden; inloggen mislukt?"; exit 1; }

if gcloud secrets describe "$TOKEN_SECRET" >/dev/null 2>&1; then
  gcloud secrets versions add "$TOKEN_SECRET" --data-file="$FILE" --quiet
else
  gcloud secrets create "$TOKEN_SECRET" --replication-policy=automatic --data-file="$FILE" --quiet
fi

# Oude versies vernietigen: alleen de nieuwste blijft bestaan.
LATEST="$(gcloud secrets versions list "$TOKEN_SECRET" --filter='state=enabled' --sort-by='~createTime' --format='value(name)' --limit=1)"
for v in $(gcloud secrets versions list "$TOKEN_SECRET" --filter='state=enabled' --format='value(name)'); do
  [ "$v" = "$LATEST" ] || gcloud secrets versions destroy "$v" --secret="$TOKEN_SECRET" --quiet >/dev/null
done

echo
echo "Klaar: Garmin-token staat in Secret Manager als '$TOKEN_SECRET'."
