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
console.log(`\n${n} relay tests passed`);
