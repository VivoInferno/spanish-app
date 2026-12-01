#!/bin/bash
# One-shot deploy of the sync relay. Nothing secret is printed or written to disk.
# Usage (from the box):
#   CLOUDFLARE_API_TOKEN=… [CLOUDFLARE_ACCOUNT_ID=…] AIRTABLE_TOKEN=… SYNC_PASSCODE='…' relay/setup.sh
set -euo pipefail
cd "$(dirname "$0")"
: "${CLOUDFLARE_API_TOKEN:?set CLOUDFLARE_API_TOKEN (Cloudflare › My Profile › API Tokens › Edit Cloudflare Workers)}"
: "${AIRTABLE_TOKEN:?set AIRTABLE_TOKEN (Airtable personal access token, records read+write on Spanish App Progress)}"
: "${SYNC_PASSCODE:?set SYNC_PASSCODE (the passcode typed once on each device)}"
[ ${#SYNC_PASSCODE} -ge 10 ] || { echo "Use a passcode of at least 10 characters"; exit 1; }
[ -d node_modules ] || npm ci --silent
node test.mjs > /dev/null && echo "relay tests: ok"
npx wrangler deploy 2>&1 | grep -E "https://|Uploaded|Deployed|error|Error" || true
printf '%s' "$AIRTABLE_TOKEN" | npx wrangler secret put AIRTABLE_TOKEN > /dev/null && echo "secret AIRTABLE_TOKEN: set"
printf '%s' "$(printf '%s' "$SYNC_PASSCODE" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" | sha256sum | cut -d' ' -f1 | tr -d '\n' | npx wrangler secret put SYNC_KEY_HASH > /dev/null && echo "secret SYNC_KEY_HASH: set"
echo "Next: put the workers.dev URL above into RELAY_URL in sync.js, release, then test with:"
echo "  curl -s -H 'Authorization: Bearer <passcode>' <url>/v1/ping"
