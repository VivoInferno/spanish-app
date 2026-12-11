# Spanish app cloud-sync relay

A tiny Cloudflare Worker between the app (public GitHub Pages code) and Airtable. It holds the Airtable token as a
Cloudflare secret, so the token never appears in the app. The app keeps working offline; this only copies progress.

```
iPhone / computer (sync.js) ──HTTPS + passcode──▶ Worker (worker.js) ──Airtable token──▶ base "Spanish App Progress"
```

## Airtable
Base `appu2MMK9OQHl0CPZ` ("Spanish App Progress"):
- **State**: the app's full progress JSON in ≤90,000-character chunks (`Key` = `r<rev>p<part>`). The newest complete
  revision is current; the one before it is kept as a backup; older ones are deleted. Only the Worker writes here.
- **Words**: one readable row per studied or parked word (status New / Learning / Weak / Known / Hidden / Not a priority,
  FSRS stability, difficulty, due, last review, reps, lapses), upserted on `Word ID` after each sync. For reading only;
  editing rows here does not change the app.

## API (all routes need `Authorization: Bearer <passcode>`)
| | |
|---|---|
| `GET /v1/ping` | `{ ok: true }` (passcode check) |
| `GET /v1/state` | `{ rev, state, updated, device }` (`rev: 0, state: null` before the first upload) |
| `GET /summary` | read-only, for the iPhone widget: `{ minutesToday, goal, streak, streakDoneToday, day, updatedAt }`. Works for non-browser clients (no `Origin`); "today" is read in the time zone the app recorded in the state (`tz`, default `America/Mexico_City`) |
| `PUT /v1/state` | body `{ baseRev, state, device, deviceName, appVersion, words }` → `200 { rev }`, or `409` with the current copy when `baseRev` is stale (the app merges and retries) |

Only the SHA-256 of the passcode is stored (`SYNC_KEY_HASH`). Wrong passcodes get `401` after a short delay. CORS is limited
to `ALLOWED_ORIGINS` (`https://vivoinferno.github.io`).

## Deploy
Needs a Cloudflare account (free plan is fine; open Workers once in the dashboard so it has a `*.workers.dev` subdomain), plus:
1. **Cloudflare API token**: dash.cloudflare.com › My Profile › API Tokens › Create Token › template **Edit Cloudflare Workers**.
2. **Airtable personal access token**: airtable.com/create/tokens › scopes `data.records:read` + `data.records:write` ›
   access: only the **Spanish App Progress** base.
3. A **sync passcode** (10+ characters, e.g. a short phrase), typed once on each device.

```
CLOUDFLARE_API_TOKEN=… AIRTABLE_TOKEN=… (or AIRTABLE_PAT) SYNC_PASSCODE='…' (or SPANISH_SYNC_PASSCODE) relay/setup.sh
```
The live relay is `https://spanish-sync.vivoinferno.workers.dev` (already set as `RELAY_URL` in `sync.js` from v9.10). To redeploy, run the command below, then confirm `RELAY_URL` still matches the printed address.
(Until then the app shows "Cloud sync: not set up yet" and makes no network calls. A relay address can also be entered under
Settings › Cloud sync › Advanced on one device without a release.)

Change the passcode later: `printf '%s' 'new passcode' | sha256sum | cut -d' ' -f1 | tr -d '\n' | npx wrangler secret put SYNC_KEY_HASH`,
then on each device: Settings › Cloud sync › Turn off on this device › connect with the new passcode.

## Test
`node relay/test.mjs` runs the Worker against an in-memory fake Airtable (CORS, passcode, chunking, 409, backups, Words upsert).
