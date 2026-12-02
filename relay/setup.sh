#!/bin/bash
# One-shot deploy of the sync relay. Nothing secret is printed or written to disk.
# Accepts either the documented names or the box names Colby used:
#   CLOUDFLARE_API_TOKEN
#   AIRTABLE_TOKEN or AIRTABLE_PAT
#   SYNC_PASSCODE or SPANISH_SYNC_PASSCODE
#   optional CLOUDFLARE_ACCOUNT_ID (required only if the token can see more than one account)
set -euo pipefail
cd "$(dirname "$0")"
: "${CLOUDFLARE_API_TOKEN:?set CLOUDFLARE_API_TOKEN (Cloudflare › My Profile › API Tokens › Edit Cloudflare Workers)}"
AIRTABLE_TOKEN="${AIRTABLE_TOKEN:-${AIRTABLE_PAT:-}}"
SYNC_PASSCODE="${SYNC_PASSCODE:-${SPANISH_SYNC_PASSCODE:-}}"
: "${AIRTABLE_TOKEN:?set AIRTABLE_TOKEN or AIRTABLE_PAT (Airtable personal access token, records read+write on Spanish App Progress)}"
: "${SYNC_PASSCODE:?set SYNC_PASSCODE or SPANISH_SYNC_PASSCODE (the passcode typed once on each device)}"
[ ${#SYNC_PASSCODE} -ge 10 ] || { echo "Use a passcode of at least 10 characters"; exit 1; }

# Resolve the Cloudflare account without printing the token
acct_json=$(curl -sS -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" "https://api.cloudflare.com/client/v4/accounts?per_page=50")
eval "$(python3 -c '
import json,os,sys,shlex
d=json.loads(sys.argv[1] if False else sys.stdin.read())
if not d.get("success"):
    errs=d.get("errors") or []
    print("echo api_error: " + shlex.quote(str([(e.get("code"), e.get("message")) for e in errs])) + "; exit 1")
    raise SystemExit
accs=d.get("result") or []
print("echo account_count:" + str(len(accs)))
wanted=(os.environ.get("CLOUDFLARE_ACCOUNT_ID") or "").strip()
if wanted:
    if not any(a.get("id")==wanted for a in accs):
        print("echo The given CLOUDFLARE_ACCOUNT_ID is not visible to this token; exit 1")
        raise SystemExit
    print("export CLOUDFLARE_ACCOUNT_ID=" + shlex.quote(wanted))
    raise SystemExit
if len(accs)==1:
    a=accs[0]
    print("echo using_account id=" + shlex.quote(a.get("id") or "") + " name=" + shlex.quote(a.get("name") or ""))
    print("export CLOUDFLARE_ACCOUNT_ID=" + shlex.quote(a.get("id") or ""))
    raise SystemExit
if not accs:
    print("echo No Cloudflare accounts are visible to this token. Open Workers once in the dashboard, then retry; exit 1")
    raise SystemExit
print("echo This token can see more than one Cloudflare account. Set CLOUDFLARE_ACCOUNT_ID to one of:")
for a in accs:
    print("echo \"  id=" + (a.get("id") or "") + "  name=" + (a.get("name") or "").replace("\"","") + "\"")
print("exit 1")
' <<<"$acct_json")"

# First-time accounts have no workers.dev subdomain; wrangler cannot deploy until one exists.
if ! curl -sS -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" "https://api.cloudflare.com/client/v4/accounts/${CLOUDFLARE_ACCOUNT_ID}/workers/subdomain" \
  | python3 -c 'import json,sys; raise SystemExit(0 if json.load(sys.stdin).get("success") else 1)'; then
  sub="${WORKERS_DEV_SUBDOMAIN:-vivoinferno}"
  echo "No workers.dev subdomain yet; registering ${sub}"
  curl -sS -X PUT -H "Authorization: Bearer ${CLOUDFLARE_API_TOKEN}" -H "Content-Type: application/json" \
    "https://api.cloudflare.com/client/v4/accounts/${CLOUDFLARE_ACCOUNT_ID}/workers/subdomain" \
    --data "{\"subdomain\":\"${sub}\"}" \
    | python3 -c 'import json,sys; d=json.load(sys.stdin); print("subdomain:", (d.get("result") or {}).get("subdomain")); raise SystemExit(0 if d.get("success") else 1)'
fi

[ -d node_modules ] || npm ci --silent
node test.mjs > /dev/null && echo "relay tests: ok"

# Non-interactive deploy; capture the workers.dev URL without dumping secrets
export CI=1
out=$(npx wrangler deploy 2>&1) || { echo "$out" | grep -Eiv 'token|secret|authorization|bearer|passcode|pat' ; exit 1; }
echo "$out" | grep -E "Uploaded|Deployed|workers.dev|Compiled" || true
url=$(echo "$out" | grep -Eo 'https://[a-zA-Z0-9._-]+\.workers\.dev' | head -1)
[ -n "$url" ] && echo "RELAY_URL=$url" || echo "WARN: no workers.dev URL found in deploy output"

printf '%s' "$AIRTABLE_TOKEN" | npx wrangler secret put AIRTABLE_TOKEN >/dev/null && echo "secret AIRTABLE_TOKEN: set"
printf '%s' "$(printf '%s' "$SYNC_PASSCODE" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')" | sha256sum | cut -d' ' -f1 | tr -d '\n' | npx wrangler secret put SYNC_KEY_HASH >/dev/null && echo "secret SYNC_KEY_HASH: set"
echo "Deployed. Put the workers.dev URL into RELAY_URL in sync.js and release."
