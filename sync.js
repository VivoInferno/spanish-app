/* v9.9 cloud sync (Airtable through a small Cloudflare Worker relay; the Airtable token never reaches this public code).
   Offline-first: localStorage stays the source of truth. Sync = pull the cloud copy, three-way merge it with this device's
   state against the last state both agreed on ("base"), push the result with the cloud revision it was based on (the relay
   answers 409 with its newer copy if another device got there first, and we merge again). Nothing is ever just overwritten:
   - SRS cards, parked words, hidden words, stones, rules seen, …: a key one side deleted since the base stays deleted, a key
     only one side changed takes that side, a key both changed takes the newer one (cards: latest review / edit).
   - counters (daily minutes + sessions, pattern stats, session count) add both sides' growth since the base, so minutes done
     on the phone and on the computer on the same day both count; with no base yet (first sync) they take the larger value.
   - streak: the later last day wins, then the higher count; a manual Edit streak newer than the other side wins.
   - device-only settings (device voices, Can't listen / Can't speak pauses) never leave the device.
   Pure merge helpers are unit-tested in node; the network part only runs in the page. */
(function (root) {
  const DEVICE_ONLY = ['listenPauseUntil', 'speakPauseUntil'];
  const DEVICE_SETTINGS = ['voice', 'voice2'];
  const KEYED = ['items', 'parked', 'parkedDefaults', 'rulesSeen', 'pace', 'wordPractice', 'recent', 'pstats', 'daily'];
  const PATH_KEYED = ['done', 'tests', 'testedOut'];
  const canon = x => Array.isArray(x) ? '[' + x.map(canon).join(',') + ']' : x && typeof x === 'object' ? '{' + Object.keys(x).filter(k => x[k] !== undefined).sort().map(k => JSON.stringify(k) + ':' + canon(x[k])).join(',') + '}' : JSON.stringify(x === undefined ? null : x);
  const same = (a, b) => a === b || canon(a) === canon(b); // key order never counts as a change
  const clone = x => x === undefined ? undefined : JSON.parse(JSON.stringify(x));
  const has = (o, k) => !!o && Object.prototype.hasOwnProperty.call(o, k);
  const num = x => +x || 0;

  // when two sides changed the same key: which value wins / how they combine
  const cardStamp = c => Math.max(num(c && c.m), num(c && c.last));
  const counter = (b, l, r, f) => { const bv = num(b && b[f]), lv = num(l && l[f]), rv = num(r && r[f]); return b ? Math.max(lv, rv, bv + (lv - bv) + (rv - bv)) : Math.max(lv, rv); };
  const RESOLVE = {
    items: (l, r) => { const a = cardStamp(l), b = cardStamp(r); return a !== b ? (a > b ? l : r) : (num(l.reps) >= num(r.reps) ? l : r); },
    parked: (l, r) => (num(l && l.at) >= num(r && r.at) ? l : r),
    parkedDefaults: (l, r) => l || r,
    rulesSeen: (l, r) => Math.max(num(l), num(r)) || l || r,
    pace: (l, r, b, newer) => newer === 'r' ? r : l,
    wordPractice: (l, r) => (num(l) && num(r) ? Math.min(num(l), num(r)) : (l || r)),
    recent: (l, r, b, newer) => newer === 'r' ? r : l,
    pstats: (l, r, b) => Object.assign({}, newerObj(l, r), { seen: counter(b, l, r, 'seen'), correct: counter(b, l, r, 'correct') }),
    daily: (l, r, b) => {
      const o = Object.assign({}, r, l, { ms: counter(b, l, r, 'ms'), sessions: counter(b, l, r, 'sessions') });
      if ((l && l.goal) || (r && r.goal)) { o.goal = true; const ga = [l && l.goalAt, r && r.goalAt].filter(Boolean); if (ga.length) o.goalAt = Math.min(...ga); }
      if ((l && l.celebrated) || (r && r.celebrated)) o.celebrated = true;
      return o;
    },
    done: (l, r) => Array.isArray(l) && Array.isArray(r) ? Array.from({ length: Math.max(l.length, r.length) }, (_, i) => !!(l[i] || r[i])) : (l || r),
    tests: (l, r) => Object.assign({}, r, l, { best: Math.max(num(l && l.best), num(r && r.best)), attempts: Math.max(num(l && l.attempts), num(r && r.attempts)) }),
    testedOut: (l, r) => l || r
  };
  const newerObj = (l, r) => l || r;

  // three-way merge of one {key: value} map
  function mergeMap(base, local, remote, resolve, newer) {
    base = base || null; local = local || {}; remote = remote || {};
    const out = {};
    const keys = new Set([...Object.keys(local), ...Object.keys(remote)]);
    keys.forEach(k => {
      const inL = has(local, k), inR = has(remote, k), inB = has(base, k), b = inB ? base[k] : undefined;
      if (inL && inR) {
        const l = local[k], r = remote[k];
        if (same(l, r)) out[k] = clone(l);
        else if (inB && same(l, b)) out[k] = clone(r);     // only the other device changed it
        else if (inB && same(r, b)) out[k] = clone(l);     // only this device changed it
        else out[k] = clone(resolve(l, r, inB ? b : null, newer));
      } else if (inL) {
        if (inB && same(local[k], b)) return;               // the other device deleted it (and this one didn't touch it)
        out[k] = clone(local[k]);
      } else {
        if (inB && same(remote[k], b)) return;              // this device deleted it
        out[k] = clone(remote[k]);
      }
    });
    return out;
  }
  // scalar / whole-value field: whoever changed it since the base; both changed → the newer side
  function pick3(b, l, r, inB, newer) {
    if (same(l, r)) return clone(l);
    if (inB && same(l, b)) return clone(r);
    if (inB && same(r, b)) return clone(l);
    return clone(newer === 'r' ? r : l);
  }
  function mergeStreak(b, l, r, inB, newer) {
    if (same(l, r)) return clone(l);
    if (inB && same(l, b)) return clone(r);
    if (inB && same(r, b)) return clone(l);
    l = l || {}; r = r || {};
    const le = num(l.edited), re = num(r.edited);
    if ((le || re) && le !== re && Math.max(le, re) > num(b && b.edited)) return clone(le > re ? l : r); // a manual Edit streak wins
    const ld = l.lastDay || '', rd = r.lastDay || '';
    if (ld !== rd) return clone(ld > rd ? l : r);
    return clone(num(l.count) >= num(r.count) ? l : r);
  }
  function mergeHidden(base, local, remote) { // [{id, kind, at, …}] newest first, max 30; keyed by kind|id, deletions (Unhide) honoured
    const toMap = a => { const m = {}; (Array.isArray(a) ? a : []).forEach(h => { if (h && h.id) m[h.kind + '|' + h.id] = h; }); return m; };
    const m = mergeMap(base ? toMap(base) : null, toMap(local), toMap(remote), (l, r) => (num(l.at) >= num(r.at) ? l : r));
    return Object.values(m).sort((a, b) => num(b.at) - num(a.at)).slice(0, 30);
  }

  // base: the last state both sides agreed on (null on a device's first sync). Returns a new merged state.
  function merge(base, local, remote) {
    if (!remote || typeof remote !== 'object' || !remote.v) return clone(local);
    if (!local || !local.v) return Object.assign(clone(remote), devicePart(local || {}));
    const b = base && base.v ? base : null;
    const newer = num(remote.mod) > num(local.mod) ? 'r' : 'l';
    const out = Object.assign({}, clone(newer === 'r' ? remote : local)); // fields nobody special-cases: the newer side, then 3-way below
    const fields = new Set([...Object.keys(local), ...Object.keys(remote)]);
    fields.forEach(f => {
      if (KEYED.includes(f) || ['path', 'streak', 'hidden', 'settings', 'mod', 'sessions', 'created', 'placementDone'].includes(f) || DEVICE_ONLY.includes(f)) return;
      out[f] = pick3(b && b[f], local[f], remote[f], !!b && has(b, f), newer);
      if (out[f] === undefined) delete out[f];
    });
    KEYED.forEach(f => { out[f] = mergeMap(b && b[f], local[f], remote[f], RESOLVE[f], newer); });
    const lp = local.path || {}, rp = remote.path || {}, bp = (b && b.path) || null;
    out.path = Object.assign({}, rp, lp);
    PATH_KEYED.forEach(f => { out.path[f] = mergeMap(bp && bp[f], lp[f], rp[f], RESOLVE[f], newer); });
    out.hidden = mergeHidden(b && b.hidden, local.hidden, remote.hidden);
    out.streak = mergeStreak(b && b.streak, local.streak, remote.streak, !!b, newer);
    out.sessions = counter(b, local, remote, 'sessions');
    out.created = Math.min(...[local.created, remote.created].map(num).filter(Boolean)) || local.created || remote.created;
    out.placementDone = !!(local.placementDone || remote.placementDone);
    if (!out.placementSummary) out.placementSummary = local.placementSummary || remote.placementSummary;
    if (out.placementSummary === undefined) delete out.placementSummary;
    // settings: shared ones key by key (3-way, newer side on a clash); device voices stay this device's
    const bs = (b && b.settings) || null, ls = local.settings || {}, rs = remote.settings || {};
    out.settings = {};
    new Set([...Object.keys(ls), ...Object.keys(rs)]).forEach(k => {
      if (DEVICE_SETTINGS.includes(k)) { if (has(ls, k)) out.settings[k] = ls[k]; return; }
      const v = pick3(bs && bs[k], ls[k], rs[k], !!bs && has(bs, k), newer); if (v !== undefined) out.settings[k] = v;
    });
    Object.assign(out, devicePart(local));
    out.mod = Math.max(num(local.mod), num(remote.mod));
    return out;
  }
  function devicePart(local) { const o = {}; DEVICE_ONLY.forEach(f => { if (has(local, f)) o[f] = local[f]; }); return o; }

  // readable per-word rows for the Airtable "Words" table (the app's real data stays in the raw state blob)
  function wordStatus(card, parked, now) {
    if (parked) return 'Not a priority';
    if (!card || !card.reps) return 'New';
    if (card.known) return 'Hidden';
    if (num(card.s) >= 21) return 'Known';
    if (num(card.lapses) > 0 && num(card.s) < 7) return 'Weak';
    if (num(card.due) && num(card.due) < (now || Date.now()) - 2 * 86400000 && num(card.s) < 7) return 'Weak';
    return 'Learning';
  }
  const rowSig = r => [r.status, r.s, r.d, r.due, r.last, r.reps, r.lapses, r.word, r.meaning].join('|');

  const Sync = { merge, mergeMap, mergeHidden, mergeStreak, wordStatus, rowSig, DEVICE_ONLY, DEVICE_SETTINGS };
  if (typeof module !== 'undefined' && module.exports) { module.exports = Sync; return; }

  // ---------------- page side ----------------
  // Production relay (Cloudflare Worker). Tests set window.__SYNC_URL to a mock, or to '' to hide Cloud sync.
  // A different address can also be set under Settings › Cloud sync › Advanced (kept on this device only).
  const RELAY_URL = 'https://spanish-sync.vivoinferno.workers.dev';
  const CFG = 'spanish-app-sync', BASE = 'spanish-app-sync-base', BACKUP = 'spanish-app-presync-backup';
  const readJ = k => { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } };
  const writeJ = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); return true; } catch (e) { return false; } };
  let cfg = Object.assign({ key: '', url: '', rev: 0, lastSync: 0, lastError: '', device: '', sig: {} }, readJ(CFG) || {});
  if (!cfg.device) { cfg.device = 'd' + Math.random().toString(36).slice(2, 10); writeJ(CFG, cfg); }
  const saveCfg = () => writeJ(CFG, cfg);
  let hooks = null, busy = null, again = false, timer = 0, listeners = [];
  const relay = () => { if (Object.prototype.hasOwnProperty.call(root, '__SYNC_URL')) return String(root.__SYNC_URL || '').replace(/\/+$/, ''); return String(cfg.url || RELAY_URL || '').replace(/\/+$/, ''); };
  const emit = () => listeners.forEach(f => { try { f(status()); } catch (e) { /* ignore */ } });
  function status() { return { configured: !!relay(), connected: !!(relay() && cfg.key), lastSync: cfg.lastSync, lastError: cfg.lastError, busy: !!busy, rev: cfg.rev, device: cfg.device, url: cfg.url, hasBackup: !!localStorage.getItem(BACKUP) }; }
  function deviceName() { const ua = navigator.userAgent || ''; return /iPhone/.test(ua) ? 'iPhone' : /iPad/.test(ua) ? 'iPad' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows PC' : /Mac/.test(ua) ? 'Mac' : 'Browser'; }
  async function call(method, path, body, opts) {
    const r = await fetch(relay() + path, Object.assign({ method, headers: Object.assign({ Authorization: 'Bearer ' + cfg.key }, body ? { 'Content-Type': 'application/json' } : {}), body: body ? JSON.stringify(body) : undefined, cache: 'no-store' }, opts || {}));
    let data = null; try { data = await r.json(); } catch (e) { /* empty */ }
    return { status: r.status, data };
  }
  function words(state) { // only rows whose content changed since the last successful push
    const all = hooks && hooks.words ? hooks.words(state) : [];
    const out = [], sig = {};
    all.forEach(r => { const s = rowSig(r); sig[r.id] = s; if (cfg.sig[r.id] !== s) out.push(r); });
    return { out, sig };
  }
  // one full round: pull, merge, push (retry on 409). Returns true when the cloud and this device agree.
  async function run(reason) {
    if (!relay() || !cfg.key || !hooks) return false;
    if (hooks.canApply && !hooks.canApply()) { soon(reason, 4000); return false; } // a lesson is open: try again after it
    if (typeof navigator !== 'undefined' && navigator.onLine === false) { cfg.lastError = 'offline'; saveCfg(); emit(); return false; }
    if (!localStorage.getItem(BACKUP)) writeJ(BACKUP, { at: Date.now(), state: hooks.get() }); // before the very first sync, keep a local copy
    try {
      let got = await call('GET', '/v1/state');
      if (got.status === 401) { cfg.lastError = 'wrong passcode'; saveCfg(); emit(); return false; }
      if (got.status !== 200 || !got.data) throw new Error('relay ' + got.status);
      for (let attempt = 0; attempt < 4; attempt++) {
        const remote = got.data.state, rev = num(got.data.rev);
        const local = hooks.get(), base = readJ(BASE);
        const merged = remote ? merge(base, local, remote) : clone(local);
        const changedLocal = !same(merged, local), changedRemote = !remote || !same(stripDev(merged), stripDev(remote));
        if (changedLocal && hooks.canApply && !hooks.canApply()) { soon(reason, 4000); return false; } // a lesson started meanwhile
        if (changedLocal) hooks.set(merged, reason);
        if (!changedRemote) { finish(merged, rev); return true; }
        const w = words(merged);
        const put = await call('PUT', '/v1/state', { baseRev: rev, state: merged, device: cfg.device, deviceName: deviceName(), appVersion: hooks.version || '', words: w.out });
        if (put.status === 200 && put.data) { cfg.sig = Object.assign(cfg.sig, w.sig); finish(merged, num(put.data.rev)); return true; }
        if (put.status === 409 && put.data) { got = put; continue; } // someone synced in between: merge with theirs
        if (put.status === 401) { cfg.lastError = 'wrong passcode'; saveCfg(); emit(); return false; }
        throw new Error('relay ' + put.status);
      }
      throw new Error('too many conflicts');
    } catch (e) { cfg.lastError = navigator.onLine === false ? 'offline' : String(e && e.message || e); saveCfg(); emit(); return false; }
  }
  const stripDev = s => { const o = Object.assign({}, s, { settings: Object.assign({}, s.settings) }); DEVICE_ONLY.forEach(f => delete o[f]); DEVICE_SETTINGS.forEach(f => delete o.settings[f]); delete o.mod; return o; };
  function finish(merged, rev) { writeJ(BASE, merged); cfg.rev = rev; cfg.lastSync = Date.now(); cfg.lastError = ''; saveCfg(); emit(); }
  function now(reason) { // coalesce: one round at a time, one more if asked while running
    if (!relay() || !cfg.key) return Promise.resolve(false);
    if (busy) { again = true; return busy; }
    emit();
    busy = run(reason).finally(() => { busy = null; emit(); if (again) { again = false; now('again'); } });
    emit(); return busy;
  }
  function soon(reason, ms) { clearTimeout(timer); timer = setTimeout(() => now(reason), ms == null ? 1500 : ms); }
  // page is closing: push only (no merge into a page that is going away), keepalive so it survives the unload
  function flush() {
    if (!relay() || !cfg.key || !hooks || busy) return;
    const local = hooks.get(), base = readJ(BASE);
    if (base && same(stripDev(local), stripDev(base))) return;
    try {
      const w = words(local);
      fetch(relay() + '/v1/state', { method: 'PUT', keepalive: true, headers: { Authorization: 'Bearer ' + cfg.key, 'Content-Type': 'application/json' },
        body: JSON.stringify({ baseRev: cfg.rev, state: local, device: cfg.device, deviceName: deviceName(), appVersion: hooks.version || '', words: w.out.slice(0, 20), soft: true }) })
        .then(r => r.ok ? r.json() : null).then(d => { if (d && d.rev) { writeJ(BASE, local); cfg.rev = d.rev; cfg.lastSync = Date.now(); saveCfg(); } }).catch(() => {});
    } catch (e) { /* ignore */ }
  }
  async function connect(key, url) {
    key = String(key || '').trim(); if (!key) return { ok: false, error: 'Enter your passcode' };
    if (url != null) cfg.url = String(url).trim();
    if (!relay()) return { ok: false, error: 'Cloud sync is not set up yet' };
    const prev = cfg.key; cfg.key = key;
    try {
      const r = await call('GET', '/v1/ping');
      if (r.status === 401) { cfg.key = prev; return { ok: false, error: 'That passcode didn’t work' }; }
      if (r.status !== 200) { cfg.key = prev; return { ok: false, error: 'The sync service didn’t answer (' + r.status + ')' }; }
    } catch (e) { cfg.key = prev; return { ok: false, error: 'Couldn’t reach the sync service. Check your connection.' }; }
    cfg.rev = 0; cfg.sig = {}; localStorage.removeItem(BASE); // first sync on this device: merge, never overwrite
    saveCfg(); emit();
    const ok = await now('connect');
    return ok ? { ok: true } : { ok: false, error: cfg.lastError || 'Sync failed' };
  }
  function disconnect() { cfg.key = ''; cfg.rev = 0; cfg.sig = {}; cfg.lastError = ''; localStorage.removeItem(BASE); saveCfg(); emit(); }
  function setUrl(url) { cfg.url = String(url || '').trim(); saveCfg(); emit(); }
  function backup() { return readJ(BACKUP); }
  // after "Reset everything": the next push replaces the cloud copy instead of merging the old progress back in
  function forget() { localStorage.removeItem(BASE); cfg.sig = {}; saveCfg(); }
  async function replaceCloud() {
    if (!relay() || !cfg.key || !hooks) return false;
    try {
      const got = await call('GET', '/v1/state'); if (got.status !== 200) return false;
      const st = hooks.get(), w = words(st);
      const put = await call('PUT', '/v1/state', { baseRev: num(got.data && got.data.rev), state: st, device: cfg.device, deviceName: deviceName(), appVersion: hooks.version || '', words: w.out, replace: true });
      if (put.status === 200) { cfg.sig = w.sig; finish(st, num(put.data.rev)); return true; }
    } catch (e) { /* ignore */ }
    return false;
  }
  function init(h) {
    hooks = h;
    if (typeof document === 'undefined') return;
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush(); else soon('visible', 300); });
    root.addEventListener('pagehide', flush);
    root.addEventListener('online', () => soon('online', 500));
  }
  Object.assign(Sync, { init, now, soon, flush, connect, disconnect, setUrl, status, backup, forget, replaceCloud, onChange: f => listeners.push(f), get configured() { return !!relay(); }, get connected() { return !!(relay() && cfg.key); } });
  root.Sync = Sync;
})(typeof window !== 'undefined' ? window : globalThis);
