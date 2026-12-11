/* Spanish app cloud-sync relay (Cloudflare Worker). Holds the Airtable token as a secret so the public app never sees it.
   Routes (all need "Authorization: Bearer <passcode>"; the Worker stores only the passcode's SHA-256 as SYNC_KEY_HASH):
     GET  /v1/ping   → { ok: true }                       (passcode check for Settings › Cloud sync › Connect)
     GET  /v1/state  → { rev, state, updated, device }    (rev 0 + state null before the first upload)
     GET  /summary   → { minutesToday, goal, streak, streakDoneToday, day, updatedAt }   (read-only, for the iPhone widget; also /v1/summary)
     PUT  /v1/state  { baseRev, state, device, deviceName, appVersion, words: [...], replace? }
                     → 200 { rev, updated } | 409 { rev, state, … } when baseRev is not the cloud's current revision
   Airtable layout (base "Spanish App Progress"): State table = the raw JSON blob in ≤90k-character chunks, one record per
   chunk, Key "r<rev>p<part>"; the newest complete revision is current and the one before it is kept as a backup. Words table =
   one readable row per word (status, FSRS stability / difficulty / due), upserted on "Word ID" after each write.
   Secrets: AIRTABLE_TOKEN, SYNC_KEY_HASH. Vars: AIRTABLE_BASE, STATE_TABLE, WORDS_TABLE, ALLOWED_ORIGINS (comma list). */
const CHUNK = 90000, AT = 'https://api.airtable.com/v0/';

export default {
  async fetch(req, env, ctx) {
    const cors = corsHeaders(req, env);
    if (req.method === 'OPTIONS') return new Response(null, { status: cors ? 204 : 403, headers: cors || {} });
    const json = (status, body) => new Response(JSON.stringify(body), { status, headers: Object.assign({ 'Content-Type': 'application/json', 'Cache-Control': 'no-store' }, cors || {}) });
    const origin = req.headers.get('Origin');
    if (origin && !cors) return json(403, { error: 'origin not allowed' });
    const url = new URL(req.url);
    if (!(await authorized(req, env))) { await new Promise(r => setTimeout(r, 400)); return json(401, { error: 'bad passcode' }); }
    try {
      if (url.pathname === '/v1/ping' && req.method === 'GET') return json(200, { ok: true });
      if ((url.pathname === '/summary' || url.pathname === '/v1/summary') && req.method === 'GET') { const cur = await readState(env); return json(200, summarize(cur.state, cur.updated, Date.now())); }
      if (url.pathname === '/v1/state' && req.method === 'GET') return json(200, pub(await readState(env)));
      if (url.pathname === '/v1/state' && req.method === 'PUT') {
        let body; try { body = await req.json(); } catch (e) { return json(400, { error: 'bad json' }); }
        if (!body || !body.state || typeof body.state !== 'object' || !body.state.v) return json(400, { error: 'missing state' });
        const cur = await readState(env);
        if (+body.baseRev !== cur.rev) return json(409, pub(cur));
        const rev = cur.rev + 1, updated = new Date().toISOString();
        await writeState(env, rev, JSON.stringify(body.state), { device: String(body.deviceName || body.device || '').slice(0, 60), appVersion: String(body.appVersion || '').slice(0, 20), updated }, cur.records);
        const words = Array.isArray(body.words) ? body.words.slice(0, 2000) : [];
        if (words.length) ctx.waitUntil(upsertWords(env, words, updated).catch(e => console.log('words', e && e.message)));
        return json(200, { rev, updated });
      }
      return json(404, { error: 'not found' });
    } catch (e) { return json(502, { error: 'airtable: ' + (e && e.message || e) }); }
  }
};

// Read-only numbers for the iPhone widget, computed the way the app's home screen does (daily.js): minutes = floor(ms / 60000) for
// today's local day key, streak = Daily.current(). "Today" is read in the time zone the app recorded in the state (S.tz), falling
// back to America/Mexico_City; the app's day keys (S.daily) are the device's local days, so both sides use the same calendar.
const DEFAULT_TZ = 'America/Mexico_City';
function dayKeyIn(ms, tz) {
  let f; try { f = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }); } catch (e) { f = new Intl.DateTimeFormat('en-CA', { timeZone: DEFAULT_TZ, year: 'numeric', month: '2-digit', day: '2-digit' }); }
  const p = {}; f.formatToParts(new Date(ms)).forEach(x => { p[x.type] = x.value; });
  return p.year + '-' + p.month + '-' + p.day;
}
const dayDiff = (a, b) => { const t = k => { const [y, m, d] = k.split('-').map(Number); return Date.UTC(y, m - 1, d); }; return Math.round((t(b) - t(a)) / 864e5); };
function summarize(state, updated, nowMs) {
  const st = state && typeof state === 'object' ? state : {};
  const tz = typeof st.tz === 'string' && st.tz ? st.tz : DEFAULT_TZ, day = dayKeyIn(nowMs, tz);
  const ms = +((st.daily && st.daily[day]) || {}).ms || 0, goal = +(st.settings || {}).goalMin > 0 ? Math.floor(+st.settings.goalMin) : 15;
  const sk = st.streak || {}; let streak = 0, doneToday = false;
  if (sk.lastDay && +sk.count > 0) { const gap = dayDiff(sk.lastDay, day); if (gap <= 0) { streak = Math.floor(+sk.count); doneToday = true; } else if (gap === 1) streak = Math.floor(+sk.count); }
  return { minutesToday: Math.floor(ms / 60000), goal, streak, streakDoneToday: doneToday, day, updatedAt: updated || null };
}
const pub = s => ({ rev: s.rev, state: s.state, updated: s.updated, device: s.device, appVersion: s.appVersion || '' });
function corsHeaders(req, env) {
  const origin = req.headers.get('Origin'); if (!origin) return {};
  const allowed = String(env.ALLOWED_ORIGINS || '').split(',').map(s => s.trim()).filter(Boolean);
  if (!allowed.includes(origin)) return null;
  return { 'Access-Control-Allow-Origin': origin, 'Vary': 'Origin', 'Access-Control-Allow-Methods': 'GET, PUT, OPTIONS', 'Access-Control-Allow-Headers': 'Authorization, Content-Type', 'Access-Control-Max-Age': '86400' };
}
async function sha256hex(s) { const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s)); return [...new Uint8Array(d)].map(b => b.toString(16).padStart(2, '0')).join(''); }
async function authorized(req, env) {
  const m = /^Bearer\s+(.+)$/.exec(req.headers.get('Authorization') || ''); if (!m || !env.SYNC_KEY_HASH) return false;
  const got = await sha256hex(m[1].trim()), want = String(env.SYNC_KEY_HASH).trim().toLowerCase();
  if (got.length !== want.length) return false;
  let diff = 0; for (let i = 0; i < got.length; i++) diff |= got.charCodeAt(i) ^ want.charCodeAt(i); // constant time
  return diff === 0;
}
async function at(env, method, path, body) {
  for (let attempt = 0; ; attempt++) {
    const r = await fetch(AT + env.AIRTABLE_BASE + '/' + path, { method, headers: { Authorization: 'Bearer ' + env.AIRTABLE_TOKEN, 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
    if (r.status === 429 && attempt < 4) { await new Promise(res => setTimeout(res, 1000 * (attempt + 1))); continue; } // Airtable: 5 requests / s per base
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status + ' ' + JSON.stringify(data.error || data).slice(0, 200));
    return data;
  }
}
async function listAll(env, table, fields) {
  const out = []; let offset = '';
  do {
    const q = new URLSearchParams({ pageSize: '100' }); fields.forEach(f => q.append('fields[]', f)); if (offset) q.set('offset', offset);
    const d = await at(env, 'GET', table + '?' + q.toString()); out.push(...(d.records || [])); offset = d.offset || '';
  } while (offset);
  return out;
}
async function readState(env) {
  const records = await listAll(env, env.STATE_TABLE, ['Key', 'Chunk', 'Part', 'Parts', 'Rev', 'Device', 'App version', 'Updated']);
  const byRev = new Map();
  records.forEach(r => { const f = r.fields || {}; const rev = +f.Rev || 0; if (!rev) return; if (!byRev.has(rev)) byRev.set(rev, []); byRev.get(rev).push(f); });
  const revs = [...byRev.keys()].sort((a, b) => b - a);
  for (const rev of revs) { // newest revision whose chunks are all there (a half-written one is skipped)
    const parts = byRev.get(rev), n = +parts[0].Parts || 0;
    if (!n || parts.length < n) continue;
    const text = parts.slice().sort((a, b) => a.Part - b.Part).slice(0, n).map(p => p.Chunk || '').join('');
    try { return { rev, state: JSON.parse(text), updated: parts[0].Updated || null, device: parts[0].Device || '', appVersion: parts[0]['App version'] || '', records }; }
    catch (e) { continue; }
  }
  return { rev: revs[0] || 0, state: null, updated: null, device: '', records };
}
async function writeState(env, rev, text, meta, existing) {
  const chunks = []; for (let i = 0; i < text.length; i += CHUNK) chunks.push(text.slice(i, i + CHUNK));
  const recs = chunks.map((c, i) => ({ fields: { Key: `r${rev}p${i + 1}`, Chunk: c, Part: i + 1, Parts: chunks.length, Rev: rev, Device: meta.device, 'App version': meta.appVersion, Updated: meta.updated } }));
  for (let i = 0; i < recs.length; i += 10) await at(env, 'POST', env.STATE_TABLE, { records: recs.slice(i, i + 10), typecast: true });
  // keep the new revision and the one before it (backup); drop anything older
  const old = (existing || []).filter(r => (+(r.fields || {}).Rev || 0) < rev - 1).map(r => r.id);
  for (let i = 0; i < old.length; i += 10) await at(env, 'DELETE', env.STATE_TABLE + '?' + old.slice(i, i + 10).map(id => 'records[]=' + encodeURIComponent(id)).join('&'));
}
const iso = ms => (+ms > 0 ? new Date(+ms).toISOString() : null);
const round = (x, p) => (x == null || x === '' || isNaN(+x) ? null : Math.round(+x * 10 ** p) / 10 ** p);
async function upsertWords(env, words, updated) {
  const STATUS = ['New', 'Learning', 'Weak', 'Known', 'Hidden', 'Not a priority'];
  const recs = words.filter(w => w && w.id).map(w => ({ fields: {
    'Word ID': String(w.id).slice(0, 80), Word: String(w.word || '').slice(0, 200), Meaning: String(w.meaning || '').slice(0, 300), Unit: String(w.unit || '').slice(0, 40),
    Status: STATUS.includes(w.status) ? w.status : null, 'Stability (days)': round(w.s, 1), Difficulty: round(w.d, 2), Due: iso(w.due), 'Last review': iso(w.last),
    Reps: w.reps == null ? null : Math.round(+w.reps), Lapses: w.lapses == null ? null : Math.round(+w.lapses), Synced: updated } }));
  for (let i = 0; i < recs.length; i += 10) {
    await at(env, 'PATCH', env.WORDS_TABLE, { performUpsert: { fieldsToMergeOn: ['Word ID'] }, records: recs.slice(i, i + 10), typecast: true });
    if (i + 10 < recs.length) await new Promise(r => setTimeout(r, 220));
  }
}
export const _test = { summarize, sha256hex, authorized, readState, writeState, upsertWords, corsHeaders, CHUNK };
