# Building a personal app the way we built the Spanish app

A handoff for a **fresh Grok Bot** (or any agent) that needs to ship another free personal app for Colby the same way we shipped [his Spanish learning app](https://vivoinferno.github.io/spanish-app/).

This is not a product pitch. It is a working method, taken from the real repo (`VivoInferno/spanish-app`, public, currently **v9.11**) and from the releases that got it there. Copy the approach, not the Spanish content, unless the new app is also that app.

**How to use this file.** Read it once before you write any code. When you hit a decision (hosting, storage, tests, a release, a secret, an iOS quirk), jump to that section and follow it. Do not invent a parallel process.

---

## 1. The user and the goal

**Colby** is the only user. He is not a developer you are handing a repo to; he is the person who will *use* the app every day.

- He has an **iPhone** and a **Windows PC**. He has **no Mac**. There is no Xcode, TestFlight, or App Store in this pipeline.
- He wants a **free personal app**: no accounts to buy, no subscription, no analytics, no social features, no gamification unless he asks for it.
- The Spanish app’s job is practical Mexican Spanish for work with clients (Tres Aguas and related businesses), on a Home Screen web app he can also open on the computer.
- He judges work by whether it works **on his real iPhone in Safari / the Home Screen app**, not by whether the box’s tests are green. Always send a link and ask him to try it.

If you are building a *new* app, keep the same constraints: iPhone-first PWA, works on his Windows browser, free to host, offline-first, his data stays his, small frequent releases he can try the same day.

---

## 2. Stack and file layout

The Spanish app is a static, client-only PWA. No build step, no framework, no bundler, no backend in the app itself.

```
index.html          # shell; script tags in dependency order; no bundler
styles.css
manifest.json       # standalone PWA, start_url "./", scope "./"
sw.js               # service worker; CACHE name must match APP_VERSION
app.js              # UI, sessions, stones, boot, settings, SW registration
srs.js              # FSRS-4.5 scheduler (pure; unit-tested in Node)
check.js            # grading (pure; unit-tested in Node)
daily.js            # practice minutes + streak
listen.js / speech.js / voice.js / audio.js / fx.js
sync.js             # cloud sync client (pure merge helpers + page-side network)
content.json        # all course content (units, words, stories, patterns, glosses)
audio/              # content-hashed MP3s + audio/manifest.json
icons/
relay/              # Cloudflare Worker (not served by GitHub Pages as the app)
tests/              # Node unit tests + Playwright e2e + run_all.sh
tools/              # content/audio generators (Python)
docs/               # this guide, if copied into the repo
.nojekyll           # required on GitHub Pages so files like _foo are not stripped
```

`index.html` loads scripts as classic `<script src>` tags. Modules that are also unit-tested expose a Node `module.exports` and otherwise attach to `window` (UMD-style IIFE). The page surface for tests is `window.__app` (version, state, force an exercise, open a stone, etc.).

Keep new apps in the same shape unless there is a strong reason not to: one public static repo, one HTML file, versioned service worker, tests next to the code, generators in `tools/`.

---

## 3. Hosting and how the bot publishes

**Host:** GitHub Pages, from the `main` branch of a **public** repo, at `https://<user>.github.io/<repo>/`.

The Spanish app:

- Repo: `https://github.com/VivoInferno/spanish-app`
- Live: `https://vivoinferno.github.io/spanish-app/`
- Empty `.nojekyll` in the repo root (Pages otherwise runs Jekyll and can hide files).

**How the bot ships a change**

1. The box already has the `gh` CLI logged in as the GitHub user who owns the repo. That login lives in the box gh config. **Never read, print, copy, or commit those credentials** (including `/home/box/.config/gh/hosts.yml`). Never paste a token into a command you will log.
2. Commit as the GitHub user, not as the agent:

   ```bash
   git -c user.name=VivoInferno -c user.email=VivoInferno@users.noreply.github.com commit -m "…"
   ```

   For a new app, use that app’s GitHub user the same way (`user.name` and `users.noreply.github.com`).
3. Push `main`. GitHub Pages updates in tens of seconds. Poll the live `sw.js` (or the equivalent versioned file) until the new cache name appears, then run a live e2e against the Pages URL.
4. `screens/` is gitignored. Screenshots stay on the box (for example `/workspace/<app>/screens/`) so you can show Colby; they are not in the public repo.

`git stash` is not an acceptable way to park work. Commit to a local WIP branch instead (see §8).

The repo is public. Treat everything you commit as world-readable: no tokens, no passcodes, no private emails, no dumps of `.config`.

---

## 4. PWA and offline design

The Spanish app is installed as a Safari **Home Screen** web app (`apple-mobile-web-app-capable`, `theme-color`, apple-touch icons, `manifest.json` with `display: "standalone"`). iOS Home Screen apps are stricter than a Safari tab about updates and audio. Design for that from day one.

**Two caches**

- App shell (`html` / `js` / `css` / `json` / icons): a versioned cache, e.g. `espanol-v9-11`. The name **must** match `APP_VERSION` in `app.js` (`v9.11` → `espanol-v9-11`). A unit test enforces this. Bump both on every release.
- Large media (here, recorded audio): a **separate** cache (`espanol-audio`) that **survives** app-shell updates. File names are content hashes, so a changed clip is a new file.

**Install / activate**

- `skipWaiting()` on install, `clients.claim()` on activate, so a new version takes over immediately.
- On activate, delete every cache except the current shell cache and the durable media cache.
- When precaching the shell, `fetch(..., { cache: 'reload' })`. GitHub Pages sends `max-age=600`; without `reload`, a new `CACHE` can be filled with stale files.

**Runtime**

- App shell: **network-first** with a short timeout (~3.5s), then cache, then a 503 “Offline”. Navigations and fetches use `cache: 'no-cache'`.
- Icons and hashed audio: cache-first.
- Register with `updateViaCache: 'none'`. Call `reg.update()` on load, on `visibilitychange` (foreground), and on `pageshow` when `e.persisted` (bfcache). This is how a Home Screen app actually picks up a release — iOS will otherwise sit on the old worker for a long time.
- On `controllerchange`, reload once. If a lesson is in progress, wait until it ends. Guard with a 15-second `sessionStorage` timestamp so a bad worker cannot loop-reload. `tests/update_flow.py` simulates “vN running → server becomes v10 → return to foreground → auto reload, progress kept, then offline still loads.”

The version string is visible on the home screen and in Settings so Colby (and you) can tell whether the phone has the new build.

---

## 5. Data, state, and lossless migrations

All progress lives in **`localStorage`** under a key that has **never been renamed** (`spanish-app-state-v1` since v1). Renaming it would silently drop his history. Ask the browser to persist storage (`navigator.storage.persist`) but do not depend on it.

The stored object is versioned with a `schema` number. New fields are added in `normalize()` as **optional** defaults. SRS card fields (`s`, `d`, `reps`, `lapses`, `last`, `due`, …) are never rewritten just because the app version changed.

Rules that have held since v4:

- **Lossless** means: items, path/stones, daily minutes, streak, parked/hidden words, and settings come through a version bump unchanged, except for deliberate one-time migrations that only *add* (for example, v5 seeded streak only when no streak existed; v9.7 marked the new Word-practice stone done for units already past New words, so nobody was sent backward).
- Prefer “schema stays N, field is optional” over bumping schema. The Spanish app has been on schema 5 since v8, through v9.11.
- Export / import and “Reset everything” exist in Settings. Export is a JSON file that includes `appVersion`. Every major release has a fixture (`tests/fixtures/v3-export.json`, `v4`, `v5`, `v7`, …) and an e2e that loads it and asserts the important fields.
- When you add a field the cloud also syncs, treat it the same way: optional in `normalize()`, covered by a lossless test, included in the merge rules (or explicitly device-only).

`save()` writes the whole state object. Cloud sync (v9.9+) stamps `S.mod = Date.now()` on each local save so two edited copies can break ties. A merge that applies a remote copy writes localStorage **without** bumping `mod` (applying a merge is not a new local edit).

---

## 6. Content pipeline

Course data is **`content.json`** (the Spanish app is on content version 6). It holds units, words, example sentences, stories, grammar patterns, placement items, CEFR sections, start-parked words, glosses, synonyms, and story-speaker genders. The app never fetches a CMS at runtime.

Generators live in `tools/` and are rerun when content changes:

| Script | What it does |
|---|---|
| `tools/gen_word_orders.py` | Other valid word orders for “Also common:” credit (v9.6) |
| `tools/build_audio.py` | Records every speakable string |
| `tools/add_dict_v98.py`, `add_story_lines_v97.py`, `gender_audit.py` | One-off content repairs; keep them as history |

**Audio (`tools/build_audio.py`)**

- Uses **edge-tts** (no account) with `es-MX-DaliaNeural` as the main voice, plus a small Latin American cast for stories.
- The app itself lists what it can speak (`window.__app.speakables()`). The script boots the app in Chromium and asks, so the clip list cannot drift from the code.
- Each file is named by a hash of voice + rate + bitrate + trim filter + normalized text. A rebuild only records new or changed text and deletes clips nothing uses.
- Output is mono 24 kHz 32 kbps MP3, silence-trimmed with ffmpeg. A typical clip is 5–15 KB.
- `audio/manifest.json` maps (voice, normalized text) → hash. Playback is recorded-first, with Web Speech as fallback (`settings.voiceMode`).
- iOS Safari cannot play an MP3 straight out of a service-worker cache (it wants range responses). The player fetches the file, makes a `blob:` URL, and plays that. It keeps **one** `<audio>` element, unlocked on the first user gesture (a silent clip), because iOS only allows `play()` inside a gesture and an unlocked element stays playable.

`tests/exercises.py` builds every exercise from content and reports errors (the suite expects “393 exercises built; errors: none” at the current content size).

---

## 7. iOS quirks we actually hit

These are from real bugs Colby hit on his iPhone, not from documentation folklore. Budget time for them in any new app that uses sound, a mic, or a keyboard.

**Audio session after the microphone (v9.8).** After SpeechRecognition, iOS left the app on the low-quality “phone call” route until the lesson ended. The fix: set `navigator.audioSession.type` to `play-and-record` **only while listening**, then back to `playback`. Stop and **abort** the recogniser. Do not keep a `getUserMedia` stream around (this app never uses one). Drop and rebuild the `<audio>` element and the FX `AudioContext` so they are not stuck on the call route. Ask Colby to try the mic on the real phone; the box cannot reproduce this.

**Speaking drill can hang the Home Screen app (v9.1).** `webkitSpeechRecognition` can start and never fire `onresult` / `onend` / `onerror`. `start()` can throw. Starting it while `<audio>` or `speechSynthesis` still holds the session can stall. Release playback first, `try/catch` start, use an idle watchdog and a hard cap, always restore the card on `onerror` / `onend` / `onnomatch`, and after two failures turn speaking off for the session with a toast and a way to turn it back on.

**Keyboard covers Check (v9.2).** On iOS the software keyboard covers the bottom of the layout viewport. Use `visualViewport` to lift the footer by the overlap and scroll the answer box above it. Answers are a wrapping textarea, not a one-line input; Return still submits.

**TTS voices.** iOS names downloaded voices in ways that include “Enhanced”, “Premium”, or “Mejorada”, sometimes only in `voiceURI`. The picker prefers quality, then a named favourite (Mónica for the main voice, Paulina for the second story voice). Recorded neural audio is the default; “Device” voices are a setting. On a new device, voices he already picked stay **device-only** and do not sync (see §10).

**Home Screen updates.** Covered in §4. If Colby “doesn’t see the new version,” the usual fix is close and reopen the Home Screen app, not a code change. Tell him that in every release note.

**No double-tap zoom.** `touch-action: manipulation` on tappable controls, and a ~450 ms double-tap guard on Check / Continue (automation sets `navigator.webdriver` so the guard is skipped).

---

## 8. Testing

Every release runs on **two engines**: Playwright **Chromium** and Playwright **WebKit with the iPhone 15 device profile**. WebKit is the one that finds iOS layout and gesture bugs. The box’s WebKit is not a perfect iPhone, but it is the closest automated stand-in.

**Box environment for WebKit**

```bash
export PLAYWRIGHT_SKIP_VALIDATE_HOST_REQUIREMENTS=1
export LD_LIBRARY_PATH=/workspace/tools/wkdeps/root/usr/lib/x86_64-linux-gnu
```

`tests/run_all.sh` already exports the first and prefixes WebKit runs with the second.

**Local server.** Serve the repo root at `http://127.0.0.1:8787/` (`python3 -m http.server 8787 --bind 127.0.0.1`). Most e2e files take the URL and engine as argv: `python3 -u tests/v911_e2e.py http://127.0.0.1:8787/ webkit`.

**The suite (`tests/run_all.sh`, about 12 minutes)**

1. `node tests/unit.test.js` — pure logic (grading, SRS, merge, service-worker invariants).
2. `node relay/test.mjs` — the Worker against an in-memory fake Airtable.
3. Every `*_e2e.py` on Chromium, then the same list on WebKit.
4. `tests/e2e.py` — offline reload, console errors.
5. `tests/fx_check.py` on both engines.
6. `tests/update_flow.py` — the deploy-while-open story in §4.
7. `tests/exercises.py` — content can build every exercise.

**WebKit MP3 crash.** The box’s headless WebKit has no GStreamer MP3 decoder and will crash the page if an `<audio>` loads an MP3. Real iOS Safari plays them fine. `tests/wkshim.py` is imported by e2e files and stubs `HTMLMediaElement` **only in WebKit contexts**. Chromium tests keep real audio. Do not “fix” this by deleting audio in production.

**Flakes we treat as known, and rerun alone**

- WebKit: `/sw.js due to access control checks` during import/migration checks.
- WebKit: occasional long-press menu timeout (v9.2 tile menu).
- Chromium: a rare random mix check in a grammar-practice test (passed when rerun alone).

A single flake does not block a release if it passes on a solo rerun and the rest of the suite is clean. Log it.

**Version asserts.** Many older e2e files check `__app.version == 'vX.Y'`. When you bump the app version, bump those asserts too, or the entire suite “fails” on a one-line string. This has burned us.

**Live e2e.** After Pages updates, run the new test file against `https://vivoinferno.github.io/spanish-app/` in Chromium. Cloud-sync tests mock the relay (`window.__SYNC_URL`) so they do not write junk into Airtable.

Screenshots: write under `screens/` (gitignored). For WebKit iPhone 15 shots, omit a suffix; Chromium copies use `-chromium.png`.

---

## 9. Release process (do this every time)

1. **Branch first.** `git checkout -b wip-vN` and commit work-in-progress there. Do not work uncommitted on `main`. Do not `git stash`.
2. **Bump `APP_VERSION` and the service-worker `CACHE` name together** (and any unit test that mentions them). Add new files to the `ASSETS` precache list in `sw.js` if the shell needs them (order can matter; one test requires `audio.js` and `audio/manifest.json` to stay adjacent).
3. **Lossless migration.** If you added state, handle it in `normalize()` as an optional field. Add or extend a fixture test: old export → new version, important fields equal.
4. **Write tests for the new behaviour** (unit tests for pure logic, a new `vN_e2e.py` for the UI). Put the new file in `tests/run_all.sh`.
5. **Run long jobs in the background.** On the box, start `tests/run_all.sh` (and audio builds, wrangler, etc.) with `block_until_ms: 0` and wait with `AwaitShell`. Do not block a conversation turn on a 12-minute suite if you can avoid it. See §8 for WebKit env.
6. **Read the suite log.** Rerun known flakes alone. Do not ship a new real failure.
7. **Commit on the WIP branch**, then on `main`:

   ```bash
   git checkout main
   git merge --squash wip-vN
   git -c user.name=VivoInferno -c user.email=VivoInferno@users.noreply.github.com \
     commit -m "vN: one sentence of what Colby will notice"
   git push origin main
   ```

   Squash so `main` has one commit per release, with a message a human can read.
8. **Verify live.** Poll `https://<user>.github.io/<repo>/sw.js` until the new `CACHE` string appears (often 30–40 seconds). Run the new e2e against the live URL. Confirm the on-screen version label.
9. **Screenshots** of the thing you changed, on the iPhone 15 WebKit profile.
10. **Tell Colby:** what changed, the link, “close and reopen the Home Screen app,” and what you want him to try on the real phone.

If a release also changes spoken content, run `python3 tools/build_audio.py` from the repo root (needs `edge-tts`, ffmpeg, Playwright Chromium) and commit new/removed `audio/*.mp3` plus `audio/manifest.json`.

---

## 10. Cloud sync architecture

The Spanish app added this in **v9.9** (code + Airtable base, hidden in the UI) and turned it on in **v9.10** (relay deployed, URL baked into the client). **v9.11 did not touch it.**

### Why a relay exists

The repo is public. An Airtable (or any database) token **must not** appear in client code, or anyone can read and change his data. The client talks only to a small **Cloudflare Worker**. The Worker holds the Airtable token as a **Cloudflare secret** and checks a **hash of a passcode** Colby types once per device.

```
iPhone / computer (sync.js)
    HTTPS + Bearer passcode
        → Worker (relay/worker.js)
            Airtable token (secret)
                → Airtable base
```

The app stays **offline-first**. localStorage is the source of truth. Sync copies progress; it is not required to take a lesson.

### Airtable

One base, two tables (the Spanish app’s base is public-in-repo as ids in `relay/wrangler.toml`; do not treat those ids as secrets, but do not put tokens next to them):

- **State** — the full progress JSON, split into chunks of at most 90,000 characters. Primary key `r<rev>p<part>`. The newest complete revision is current; the previous revision is kept as a backup; older ones are deleted. Only the Worker writes here. Do not edit by hand.
- **Words** — one readable row per studied or parked word (status, FSRS numbers, due, last review). Upserted on Word ID after a sync. **For reading only**; editing a row does not change the app.

### Worker API (`relay/`)

All routes need `Authorization: Bearer <passcode>`.

| Route | Result |
|---|---|
| `GET /v1/ping` | `{ ok: true }` |
| `GET /v1/state` | `{ rev, state, updated, device }` (`rev: 0, state: null` before the first upload) |
| `PUT /v1/state` | body `{ baseRev, state, device, deviceName, appVersion, words }` → `200 { rev }`, or **`409`** plus the current copy when `baseRev` is stale |

Wrong passcodes get `401` after a short delay (constant-time compare against `SYNC_KEY_HASH`). CORS is limited to `ALLOWED_ORIGINS` (the GitHub Pages origin). If you later embed the app on one of Colby’s own sites, add that origin here and redeploy; until then a foreign page cannot call the relay.

`relay/test.mjs` covers CORS, passcode, chunking, 409, backups, and Words upsert against a fake Airtable. `npx wrangler deploy --dry-run` checks the bundle.

### Client (`sync.js`)

- `RELAY_URL` is the baked-in Worker URL. Empty means “Cloud sync: Not set up yet” and **no network calls**. Tests set `window.__SYNC_URL` to a mock, or to `''` to hide sync even when a production URL is baked in. Settings › Advanced can override the URL on one device without a release.
- Sync runs on open, after each finished lesson, and on `pagehide` / hide (keepalive PUT, push only). It **defers** if a lesson is open (`canApply`), so a merge cannot change the card under him or record a misleading “base.”
- **Three-way merge** (base = last agreed state stored locally):
  - Keyed maps (cards, parked, hidden, stones, …): a key one side deleted since the base stays deleted; a key only one side changed takes that side; both changed uses a per-field rule (cards: latest review).
  - Counters (daily minutes and sessions, pattern stats): add both sides’ growth since the base; with no base, take the max.
  - Streak: later last-day wins, then the higher count; a newer manual edit wins.
  - Stones are OR’ed; the best test score is kept.
  - **Device-only** and never synced: `settings.voice`, `settings.voice2`, `listenPauseUntil`, `speakPauseUntil`.
- On `409`, merge the copy the Worker returned and retry (capped). Canonical JSON compare (sorted keys) so two devices in agreement do not re-upload forever.
- Before the **first** sync, the client writes a local pre-sync backup (Settings has a download button). “Reset everything” while connected also clears the cloud copy, after a confirm.
- A brand-new computer lands on the Placement screen, which has no Settings. Offer “Already using the app on another device?” there, and `renderHome()` after a successful connect so he skips placement and lands on the same unit.

### How secrets were collected and deployed

1. Ask Colby for three things, each in a **hidden / secret field** (never in chat, never in a commit, never echoed):
   - A **Cloudflare API token** with Workers edit permission (the “Edit Cloudflare Workers” token template). `wrangler login` needs a browser OAuth callback to the box’s localhost; the box has no usable browser for that, so an API token is the path that works.
   - An **Airtable personal access token** with `data.records:read` and `data.records:write`, limited to this one base. A connected Airtable MCP login **cannot** be reused as this token.
   - A **sync passcode** of at least 10 characters (a short phrase). Only its SHA-256 is stored on the Worker (`SYNC_KEY_HASH`). The passcode itself is what he types on each device.
2. On the box, those values arrived as environment variables. **Verify only that they are set** (`test -n "$VAR"`). Never `echo` them, never print `env`, never write them to a repo file, never leave them in `relay/.dev.vars` (gitignored, but still don’t).
3. `relay/setup.sh` deploys the Worker and pipes the secrets into `wrangler secret put`. If the token can see **more than one** Cloudflare account, it lists them and stops until `CLOUDFLARE_ACCOUNT_ID` is set. If it can see one, it uses that one.
4. **First-time Cloudflare accounts have no `*.workers.dev` subdomain.** `wrangler deploy` will fail with a prompt that a non-interactive run answers “no.” `setup.sh` registers a subdomain (default `vivoinferno`, overridable) via the API before deploying. Do this once per account.
5. After deploy, set `RELAY_URL` in `sync.js` to the printed `https://<worker>.<subdomain>.workers.dev` and release the app (v9.10 in this project).
6. Verify the Worker: no auth / wrong passcode → 401; right passcode → ping ok; CORS allows only the app origin; PUT a test blob, GET it back, **delete the test rows** so Airtable is empty for his first real sync. Do not log the passcode in curl argv; use a header file or a short script, and delete it after.

The box’s DNS intercept can break TLS to a *brand-new* `workers.dev` hostname while `api.cloudflare.com` and GitHub Pages still work. If curl fails with a handshake error but public DNS (DoH) shows real Cloudflare IPs, `curl --connect-to host:443:<ip>:443` is a legitimate way to finish the check. Colby’s phone and computer will not have this problem.

**Passcode steps you can give him** (plain words, no secrets in the message): close and reopen the app so it updates; on the iPhone go to Progress › ☁️ Cloud sync, type the passcode, Connect; on a computer, use the same passcode on the welcome screen. After that it syncs on its own. “Turn off on this device” only disconnects that device.

---

## 11. How to work with Colby

- **Small releases, one job each.** v9.5 through v9.11 each shipped a thing he asked for (or the minimum set that belonged together), not a rewrite. He can try it the same day.
- **Talk in his words, not in ours.** “The word you got wrong is highlighted” beats “we added `diffWords`.” Put the version and the link in the note.
- **Always send the live link** and tell him to close and reopen the Home Screen app.
- **Ask him to test on the real iPhone** when the bug is something the box cannot prove: mic audio quality, keyboard covering Check, Home Screen update, voice quality, anything involving his actual speakers or Safari audio session.
- **Screenshots** of the new UI, from the iPhone 15 profile, go with the note when the change is visual.
- **Record standing rules when he states a preference.** Content rules, grading bias, “don’t add drills, cycle to the back,” “one grammar point per practice,” “the beach is Agua Dulce” — write them down and follow them in later work without being asked again. Section 12 is the Spanish app’s list, as an example of the *kind* of thing to capture for a new app.
- **Do not build past what he agreed to.** If a design has a catch (a public repo cannot hold an Airtable key; embedding on a website needs that origin on the relay), tell him and ask. The cloud-sync relay was his “yes.” Putting the app on one of his websites was left open; he has not named the site yet.
- **When something is blocked on him** (a token, a passcode, a real-device check), stop, say exactly what you need, and wait. Do not invent a second path that puts a secret in the repo.

---

## 12. Design and grading rules (example of captured preferences)

These are **this app’s** standing rules, not a template for every app. When you start a new app, build a list like this from what Colby actually says, and keep it next to the code.

**Content**

- Practical Mexican Spanish. Write our own sentences.
- The beach is **Agua Dulce**, never Palmarito.
- Never promise or imply guaranteed returns.
- No crocodile topics.
- Prices are illustrative only.

**Grading — pragmatic, bias toward accepting**

- Accents are never graded (quiet “Spelled:” note).
- Synonyms are accepted, with a note on what Mexicans say.
- A one-letter typo is tolerated, with guards so a typo that is itself a real word, or that changes person / mood / a short clitic, is not waved through.
- Gender and number agreement is accepted, with a quiet “Natural:” note. Person and meaning stay strict (`se` vs `me`, `usted` vs `tú`, a dropped `no`).
- Valid alternative word orders are accepted, with “Also common:”.
- Number words equal digits (`ciento cincuenta` = `150`).
- After a miss, highlight the word he got wrong, not the new word being learned.

**Lessons**

- No gamification.
- A lesson has a fixed number of drills. A miss cycles to the back; the lesson is done when every drill is right. Do not insert extra drills.
- Practice focuses on **one** grammar point (~8 drills), not a pile of concepts.
- Units have five stones: New words (lots of repetition, no grammar), Word practice, Story, Practice, Unit test.
- Dictation is 4–7 words. Long examples use a short `dict` chunk; cloze / tiles / say-it keep the full sentence. There is a 🐢 slow replay.
- When a missed sentence drill comes back, prefill the words he already got right (Duolingo-style).
- Tap-to-translate on Spanish words; long-press can park a word as “Not a priority,” with Undo.
- Voice input can fill typed answers and tiles, because it is faster than typing.

**Product**

- Free, personal, offline-first.
- Progress can sync across his iPhone and his Windows browser, without putting secrets in a public repo.

---

## 13. Known pitfalls and lessons

- **Public repo = no secrets.** Not in client code, not in `wrangler.toml`, not in commit messages, not in screenshots of Settings, not in test fixtures. The relay exists because of this.
- **iOS Home Screen apps do not update like a tab.** Network-first + `update()` on foreground + `controllerchange` reload is not optional. Always tell him to close and reopen once after a release.
- **`APP_VERSION` and `CACHE` must match**, and older tests that hard-code the version must be bumped, or a clean release looks like a red suite.
- **Lossless or don’t ship.** If a release can drop his streak, his hidden words, or his place on the path, it is not done. Keep old export fixtures and run them.
- **`git stash` loses work in this environment.** Commit on a local branch.
- **Never kill all Chrome** on a shared machine; close only the windows you opened. Leave logins alone.
- **Long jobs belong in the background** (`block_until_ms: 0`, `AwaitShell`). A 12-minute suite in the foreground just gets interrupted.
- **The box is not his iPhone.** WebKit + the MP3 shim + unit tests will not catch an audio-session bug. Say so, and ask him to try.
- **Wrangler on a headless box:** use an API token, not `wrangler login`. Register a `workers.dev` subdomain before the first deploy. Do not use a temporary preview account for his real data.
- **Do not leave probe rows in Airtable** after you test the relay.
- **Fresh devices cannot reach Settings** if they start on onboarding. If sync (or anything else) has to be connected before that, put the connect UI on the first screen.
- **Once two devices agree, a sync must upload nothing.** Compare canonical JSON (sorted keys), not `JSON.stringify` of insertion order, or they will ping-pong revisions.
- **Defer merges during a lesson.** Recording a “base” that is not what is on screen causes false deletions later.
- **One-letter typo tolerance is dangerous in Spanish.** A slip that lands on a real form (`lo` / `la`, person, mood) is a different word. The grading code has explicit guards; copy the caution, not a naive Levenshtein.
- **GitHub Pages HTTP cache** can poison a new service-worker cache. Precache with `cache: 'reload'`.
- When adding a shell file, put it in `sw.js` `ASSETS` or an installed app will run mixed old/new code offline.

---

## 14. Checklist: start a new app from scratch

Use this when Colby asks for a **different** personal app. Keep this guide next to you.

1. **Write down the job and the standing rules** in his words (what it is, what it must never do, what “done” looks like on the phone and on the PC). Confirm anything that will be public or will need a secret.
2. **Create a public GitHub repo** under the right account (or ask him to). Clone it on the box. Add `.nojekyll`, a README, and a `.gitignore` that includes `screens/`, `*.log`, `__pycache__/`, and any relay `node_modules/` / `.dev.vars`.
3. **Scaffold a static PWA:** `index.html`, `styles.css`, `manifest.json`, icons (192 / 512 / apple-touch), `sw.js` with a versioned cache, `skipWaiting`, `clients.claim`, network-first shell, `update()` on foreground, `controllerchange` reload with a loop guard. Show the version on screen.
4. **Pick a localStorage key and never rename it.** Write `normalize()` / `defaults()` from day one. Add Export / Import early.
5. **Put content and code in plain files** the app can load without a bundler. If you generate media, hash the files, keep a manifest, and cache them separately from the shell.
6. **Expose `window.__app`** (version, state, any hooks tests will need).
7. **Tests from the first feature:** Node unit tests for pure logic; Playwright e2e on Chromium and WebKit iPhone 15; a `run_all.sh`; a local `http.server` on `127.0.0.1`. If you play MP3s, include a WebKit shim like `wkshim.py`. Add an update-flow test before the first real release.
8. **Ship a thin v1** to GitHub Pages. Commit as the repo user (noreply email). Push, poll the live worker, send Colby the link, ask him to add it to his Home Screen and try it on the phone.
9. **Iterate in small versions** (the v9.x cadence): one request, WIP branch, bump cache, lossless check, tests on both engines, squash to `main`, live verify, screenshot, ask him to reopen the app.
10. **If two devices need the same data:** do not put a database token in the client. Use a Worker (or equivalent) that holds the token as a secret, a passcode whose hash lives on the server, CORS locked to the app origin, offline-first sync with a real merge, a first-sync local backup, and a connect path on any onboarding screen. Collect secrets in hidden fields or box env vars; never print them. On a headless box, deploy with an API token, and register a `workers.dev` subdomain if the account is new.
11. **Keep a short standing-rules list** (like §12) and update it when he corrects you.

When in doubt, open the Spanish app repo and copy the mechanism that already works, then change only what the new app needs.
