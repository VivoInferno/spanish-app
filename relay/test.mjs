// node relay/test.mjs : the Worker against an in-memory fake Airtable (no network, no secrets)
import assert from 'node:assert';
import worker, { _test } from './worker.js';
const PASS = 'test passcode 123';
const env = { AIRTABLE_TOKEN: 'fake', AIRTABLE_BASE: 'appX', STATE_TABLE: 'tblState', WORDS_TABLE: 'tblWords', ALLOWED_ORIGINS: 'https://vivoinferno.github.io', SYNC_KEY_HASH: await _test.sha256hex(PASS) };
const db = { tblState: [], tblWords: [] }; let id = 0, calls = [];
globalThis.fetch = async (url, init = {}) => {
  const u = new URL(url), [, , base, table] = u.pathname.split('/'); calls.push(init.method + ' ' + table);
  assert.equal(base, 'appX'); assert.equal(init.headers.Authorization, 'Bearer fake');
  const body = init.body ? JSON.parse(init.body) : null, ok = d => new Response(JSON.stringify(d), { status: 200 });
  if (init.method === 'GET') { const off = +(u.searchParams.get('offset') || 0), page = db[table].slice(off, off + 100); return ok({ records: page, ...(off + 100 < db[table].length ? { offset: String(off + 100) } : {}) }); }
  if (init.method === 'POST') { assert.ok(body.records.length <= 10); const made = body.records.map(r => ({ id: 'rec' + (++id), fields: r.fields })); db[table].push(...made); return ok({ records: made }); }
  if (init.method === 'DELETE') { const ids = u.searchParams.getAll('records[]'); assert.ok(ids.length <= 10); db[table] = db[table].filter(r => !ids.includes(r.id)); return ok({ records: ids.map(i => ({ id: i, deleted: true })) }); }
  if (init.method === 'PATCH') { assert.ok(body.records.length <= 10); assert.deepEqual(body.performUpsert.fieldsToMergeOn, ['Word ID']);
    body.records.forEach(r => { const ex = db[table].find(x => x.fields['Word ID'] === r.fields['Word ID']); if (ex) Object.assign(ex.fields, r.fields); else db[table].push({ id: 'rec' + (++id), fields: r.fields }); }); return ok({}); }
  throw new Error('unexpected ' + init.method);
};
const waits = []; const ctx = { waitUntil: p => waits.push(p) };
const req = (method, path, { key = PASS, origin = 'https://vivoinferno.github.io', body } = {}) => worker.fetch(new Request('https://relay.example' + path, { method, headers: { ...(key ? { Authorization: 'Bearer ' + key } : {}), ...(origin ? { Origin: origin } : {}), ...(body ? { 'Content-Type': 'application/json' } : {}) }, body: body ? JSON.stringify(body) : undefined }), env, ctx);
let n = 0; const t = async (name, fn) => { await fn(); n++; console.log('ok -', name); };

await t('CORS preflight only for the app origin', async () => {
  const a = await req('OPTIONS', '/v1/state', { key: '' }); assert.equal(a.status, 204); assert.equal(a.headers.get('Access-Control-Allow-Origin'), 'https://vivoinferno.github.io');
  const b = await req('OPTIONS', '/v1/state', { key: '', origin: 'https://evil.example' }); assert.equal(b.status, 403); assert.equal(b.headers.get('Access-Control-Allow-Origin'), null);
  const c = await req('GET', '/v1/state', { origin: 'https://evil.example' }); assert.equal(c.status, 403);
});
await t('wrong / missing passcode → 401, nothing read from Airtable', async () => {
  calls = []; assert.equal((await req('GET', '/v1/state', { key: 'nope' })).status, 401); assert.equal((await req('GET', '/v1/ping', { key: '' })).status, 401); assert.deepEqual(calls, []);
  assert.equal((await req('GET', '/v1/ping')).status, 200);
});
await t('empty cloud: rev 0, state null', async () => { const r = await (await req('GET', '/v1/state')).json(); assert.equal(r.rev, 0); assert.equal(r.state, null); assert.equal(r.records, undefined); });
const big = { v: 1, items: {}, note: 'x'.repeat(200000) }; for (let i = 0; i < 300; i++) big.items['w:w' + i] = { s: i, d: 5, reps: 2, last: 1e12 + i, due: 2e12 };
await t('PUT stores a >90k blob in chunks; GET returns it intact', async () => {
  const r = await req('PUT', '/v1/state', { body: { baseRev: 0, state: big, device: 'd1', deviceName: 'iPhone', appVersion: 'v9.9', words: [{ id: 'w:llave', word: 'la llave', meaning: 'faucet', unit: 'u2', status: 'Learning', s: 3.456, d: 5.123, due: 1.8e12, last: 1.7e12, reps: 2, lapses: 0 }] } });
  assert.equal(r.status, 200); const d = await r.json(); assert.equal(d.rev, 1);
  assert.ok(db.tblState.length >= 3 && db.tblState.every(x => x.fields.Chunk.length <= 90000 && x.fields.Rev === 1), db.tblState.length);
  const g = await (await req('GET', '/v1/state')).json(); assert.equal(g.rev, 1); assert.deepEqual(g.state, big); assert.equal(g.device, 'iPhone');
});
await t('Words table gets a readable upserted row', async () => {
  await Promise.all(waits); const w = db.tblWords.find(x => x.fields['Word ID'] === 'w:llave');
  assert.ok(w); assert.equal(w.fields.Status, 'Learning'); assert.equal(w.fields['Stability (days)'], 3.5); assert.equal(w.fields.Difficulty, 5.12); assert.ok(/^20\d\d-/.test(w.fields.Due));
});
await t('stale baseRev → 409 with the current copy (no write)', async () => {
  const before = db.tblState.length; const r = await req('PUT', '/v1/state', { body: { baseRev: 0, state: { v: 1, items: {} } } });
  assert.equal(r.status, 409); const d = await r.json(); assert.equal(d.rev, 1); assert.deepEqual(d.state, big); assert.equal(db.tblState.length, before);
});
await t('keeps the newest revision + one backup, deletes older', async () => {
  for (const rev of [1, 2, 3]) { const r = await req('PUT', '/v1/state', { body: { baseRev: rev, state: { v: 1, rev: rev + 1 } } }); assert.equal(r.status, 200); }
  const revs = [...new Set(db.tblState.map(x => x.fields.Rev))].sort(); assert.deepEqual(revs, [3, 4]);
  const g = await (await req('GET', '/v1/state')).json(); assert.equal(g.rev, 4); assert.equal(g.state.rev, 4);
});
await t('a half-written revision is skipped (reads the last complete one)', async () => {
  db.tblState.push({ id: 'recX', fields: { Key: 'r5p1', Chunk: '{"v":1,', Part: 1, Parts: 2, Rev: 5 } });
  const g = await (await req('GET', '/v1/state')).json(); assert.equal(g.state.rev, 4);
  db.tblState = db.tblState.filter(x => x.id !== 'recX');
});
await t('bad body → 400', async () => { assert.equal((await req('PUT', '/v1/state', { body: { baseRev: 4 } })).status, 400); });

// ---- /summary: read-only numbers for the iPhone widget ----
const DAY = '2026-12-10', at = (iso) => Date.parse(iso);
await t('summarize: minutes = floor(ms/60000) for today in the recorded zone, goal from settings, streak lit today', () => {
  const st = { tz: 'America/Mexico_City', daily: { [DAY]: { ms: 7 * 60000 + 59999 }, '2026-12-09': { ms: 99 * 60000 } }, settings: { goalMin: 20 }, streak: { count: 1095, lastDay: DAY } };
  assert.deepEqual(_test.summarize(st, '2026-12-10T20:00:00Z', at('2026-12-10T20:00:00Z')), { minutesToday: 7, goal: 20, streak: 1095, streakDoneToday: true, day: DAY, updatedAt: '2026-12-10T20:00:00Z' });
});
await t('summarize: day rolls at local midnight (UTC-6), not UTC midnight', () => {
  const st = { tz: 'America/Mexico_City', daily: { [DAY]: { ms: 600000 } }, streak: { count: 5, lastDay: DAY } };
  assert.equal(_test.summarize(st, null, at('2026-12-11T05:59:00Z')).day, DAY);       // 23:59 Mexico City
  const n = _test.summarize(st, null, at('2026-12-11T06:00:00Z'));                    // 00:00 next local day
  assert.equal(n.day, '2026-12-11'); assert.equal(n.minutesToday, 0); assert.equal(n.streak, 5); assert.equal(n.streakDoneToday, false);
});
await t('summarize: streak survives one missed-so-far day, breaks after a full missed day; seed 1090 with Nov 11', () => {
  const st = { daily: {}, streak: { count: 1090, lastDay: '2026-11-11', seeded: true } };
  assert.equal(_test.summarize(st, null, at('2026-11-12T18:00:00Z')).streak, 1090);
  assert.equal(_test.summarize(st, null, at('2026-11-11T18:00:00Z')).streakDoneToday, true);
  assert.equal(_test.summarize(st, null, at('2026-11-13T18:00:00Z')).streak, 0);
});
await t('summarize: defaults (no tz → Mexico City, no goal → 15, empty / null state → zeros), a bad zone falls back', () => {
  assert.deepEqual(_test.summarize(null, null, at('2026-12-10T12:00:00Z')), { minutesToday: 0, goal: 15, streak: 0, streakDoneToday: false, day: DAY, updatedAt: null });
  assert.equal(_test.summarize({ tz: 'Not/AZone' }, null, at('2026-12-10T12:00:00Z')).day, DAY);
  assert.equal(_test.summarize({ tz: 'Asia/Tokyo' }, null, at('2026-12-10T20:00:00Z')).day, '2026-12-11');
});
const sumState = { v: 1, tz: 'America/Mexico_City', daily: { [new Date(Date.now() - 6 * 3600e3).toISOString().slice(0, 10)]: { ms: 12 * 60000 + 5000, sessions: 2 } }, settings: { goalMin: 15, voice: 'secret-voice' }, streak: { count: 1100, lastDay: new Date(Date.now() - 6 * 3600e3).toISOString().slice(0, 10) }, items: { 'w:llave': { s: 1 } }, path: { done: {} } };
await t('GET /summary: non-browser client (no Origin) with the passcode gets only the five-plus-flag fields, no progress data', async () => {
  const put = await req('PUT', '/v1/state', { origin: '', body: { baseRev: 4, state: sumState } }); assert.equal(put.status, 200);
  const r = await req('GET', '/summary', { origin: '' }); assert.equal(r.status, 200);
  assert.equal(r.headers.get('Access-Control-Allow-Origin'), null); assert.equal(r.headers.get('Cache-Control'), 'no-store');
  const d = await r.json(); assert.deepEqual(Object.keys(d).sort(), ['day', 'goal', 'minutesToday', 'streak', 'streakDoneToday', 'updatedAt']);
  assert.equal(d.minutesToday, 12); assert.equal(d.goal, 15); assert.equal(d.streak, 1100); assert.ok(/^20\d\d-\d\d-\d\dT/.test(d.updatedAt));
  assert.ok(!JSON.stringify(d).includes('items') && !JSON.stringify(d).includes('secret-voice'));
});
await t('GET /summary: wrong / missing passcode → 401 with no Airtable reads; also served at /v1/summary', async () => {
  calls = []; assert.equal((await req('GET', '/summary', { key: 'nope', origin: '' })).status, 401); assert.equal((await req('GET', '/summary', { key: '', origin: '' })).status, 401); assert.deepEqual(calls, []);
  assert.equal((await req('GET', '/v1/summary', { origin: '' })).status, 200);
});
await t('GET /summary: CORS not loosened (disallowed browser origin → 403, app origin only), and it is read-only (PUT / POST → 404)', async () => {
  assert.equal((await req('GET', '/summary', { origin: 'https://evil.example' })).status, 403);
  const ok = await req('GET', '/summary'); assert.equal(ok.headers.get('Access-Control-Allow-Origin'), 'https://vivoinferno.github.io');
  assert.equal((await req('OPTIONS', '/summary', { key: '', origin: 'https://evil.example' })).status, 403);
  const before = db.tblState.length; assert.equal((await req('PUT', '/summary', { origin: '', body: { baseRev: 5, state: { v: 1 } } })).status, 404); assert.equal((await req('POST', '/summary', { origin: '' })).status, 404); assert.equal(db.tblState.length, before);
});
await t('GET /summary with an empty cloud → zeros, not an error', async () => {
  const keep = db.tblState; db.tblState = []; const d = await (await req('GET', '/summary', { origin: '' })).json(); db.tblState = keep;
  assert.equal(d.minutesToday, 0); assert.equal(d.streak, 0); assert.equal(d.updatedAt, null);
});
console.log(`\n${n} relay tests passed`);
