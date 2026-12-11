// node tests/widget.test.js : runs widget/SpanishWidget.js against a mock of Scriptable's API (no network, no secrets)
const assert = require('assert'), fs = require('fs'), path = require('path'), vm = require('vm');
const SRC = fs.readFileSync(path.join(__dirname, '../widget/SpanishWidget.js'), 'utf8');
let n = 0; const t = async (name, fn) => { await fn(); n++; console.log('ok -', name); };

function harness({ keychain = {}, files = {}, fetchImpl, inApp = false, alerts = [], now = '2026-12-10T21:30:00Z' }) {
  const out = { widget: null, presented: false, requests: [], files, keychain, alertsShown: 0 };
  class Color { constructor(h) { this.hex = h; } }
  class Size { constructor(w, h) { this.w = w; this.h = h; } }  class Point { constructor(x, y) { this.x = x; this.y = y; } }  class Rect { constructor(x, y, w, h) { Object.assign(this, { x, y, w, h }); } }
  class Path { move() {} addLine() {} }
  class DrawContext { setLineWidth() {} setStrokeColor() {} strokeEllipse() {} addPath() {} strokePath() {} setFillColor() {} fillEllipse() {} setTextAlignedCenter() {} setTextColor() {} setFont() {} drawTextInRect(t) { (out.ringText = out.ringText || []).push(t); } getImage() { return { ring: true }; } }
  const Font = new Proxy({}, { get: (_, k) => (s => ({ k, s })) });
  const stack = () => ({ items: [], layoutHorizontally() {}, layoutVertically() {}, centerAlignContent() {}, addStack() { const s = stack(); this.items.push(s); return s; }, addSpacer() {}, addText(x) { const e = { text: x }; this.items.push(e); return e; }, addImage(i) { const e = { image: i }; this.items.push(e); return e; } });
  class ListWidget { constructor() { Object.assign(this, stack()); } setPadding() {} }
  class Alert { constructor() { this.n = alerts.shift(); } addSecureTextField() {} addAction() {} addCancelAction() {} async presentAlert() { out.alertsShown++; return this.n == null ? -1 : 0; } textFieldValue() { return this.n || ''; } }
  class DateFormatter { string(d) { return (this.dateFormat === 'h:mm a' ? 'T ' : 'D ') + d.toISOString().slice(11, 16); } }
  class Request { constructor(u) { this.url = u; out.requests.push(this); } async loadJSON() { const r = await fetchImpl(this); this.response = { statusCode: r.status }; return r.body; } }
  const fm = { joinPath: (a, b) => a + '/' + b, documentsDirectory: () => '/docs', fileExists: p => p in files, readString: p => files[p], writeString: (p, s) => { files[p] = s; } };
  const RealDate = Date, fixed = RealDate.parse(now);
  class FakeDate extends RealDate { constructor(...a) { a.length ? super(...a) : super(fixed); } static now() { return fixed; } }
  const ctx = { Color, Size, Point, Rect, Path, DrawContext, Font, ListWidget, Alert, DateFormatter, Request, Date: FakeDate, console, Number, JSON, Math, isNaN,
    Keychain: { contains: k => k in keychain, get: k => keychain[k], set: (k, v) => { keychain[k] = v; }, remove: k => { delete keychain[k]; } },
    FileManager: { local: () => fm }, config: { runsInApp: inApp, runsInWidget: !inApp },
    Script: { setWidget: w => { out.widget = w; }, complete() {} } };
  ListWidget.prototype.presentSmall = function () { out.presented = true; out.widget = this; };
  out.run = () => vm.runInNewContext('(async () => {' + SRC + '\n})()', ctx).then(() => out);
  return out;
}
const texts = w => { const all = []; (function walk(x) { (x.items || []).forEach(i => { if (i.text !== undefined) all.push(i.text); walk(i); }); })(w); return all; };
const SUM = { minutesToday: 7, goal: 15, streak: 1090, streakDoneToday: true, day: '2026-12-10', updatedAt: '2026-12-10T21:00:00Z' };

(async () => {
  await t('no passcode in a widget run → hint, no network call', async () => {
    const h = harness({ fetchImpl: async () => { throw new Error('should not fetch'); } }); await h.run();
    assert.equal(h.requests.length, 0); assert.ok(/run this script once/.test(texts(h.widget).join(' '))); assert.equal(h.widget.url, 'https://vivoinferno.github.io/spanish-app/');
  });
  await t('first run in the app asks with an Alert, stores the passcode in the Keychain only, then shows numbers', async () => {
    const h = harness({ inApp: true, alerts: ['my secret pass'], fetchImpl: async r => ({ status: 200, body: SUM }) }); await h.run();
    assert.equal(h.alertsShown, 1); assert.equal(h.keychain['spanish-sync-passcode'], 'my secret pass');
    assert.equal(h.requests[0].url, 'https://spanish-sync.vivoinferno.workers.dev/summary'); assert.equal(h.requests[0].headers.Authorization, 'Bearer my secret pass');
    assert.ok(!require('fs').readFileSync(path.join(__dirname, '../widget/SpanishWidget.js'), 'utf8').includes('my secret pass'));
    assert.ok(h.presented);
  });
  await t('good result: streak 1,090, ring text 7 of 15, synced label, refresh in ~15 min, tap opens the app, result cached (numbers only)', async () => {
    const h = harness({ keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => ({ status: 200, body: SUM }) }); await h.run();
    const tx = texts(h.widget); assert.ok(tx.includes('1,090') && tx.includes('day streak') && tx.some(x => /^Synced T 21:00$/.test(x)), tx.join('|'));
    assert.deepEqual(h.ringText.slice(0, 2), ['7', 'of 15 min']);
    const dt = h.widget.refreshAfterDate.getTime() - Date.parse('2026-12-10T21:30:00Z'); assert.equal(dt, 15 * 60 * 1000);
    const cached = JSON.parse(h.files['/docs/spanish-widget-cache.json']); assert.equal(cached.data.streak, 1090); assert.ok(!JSON.stringify(cached).includes('pw'));
  });
  await t('goal reached → ✓ and the minutes done', async () => {
    const h = harness({ keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => ({ status: 200, body: Object.assign({}, SUM, { minutesToday: 16 }) }) }); await h.run();
    assert.deepEqual(h.ringText.slice(0, 2), ['✓', '16 min']);
  });
  await t('offline → last cached numbers with an Offline label', async () => {
    const files = { '/docs/spanish-widget-cache.json': JSON.stringify({ data: SUM, fetchedAt: Date.parse('2026-12-10T21:00:00Z') }) };
    const h = harness({ files, keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => { throw new Error('offline'); } }); await h.run();
    const tx = texts(h.widget); assert.ok(tx.includes('1,090') && tx.some(x => /^Offline · T 21:00$/.test(x)), tx.join('|')); assert.equal(h.ringText[0], '7');
  });
  await t('offline on a later day → minutes reset to 0; streak alive only if it is still within the app\'s one-day grace', async () => {
    const mk = (extra, now) => harness({ now, files: { '/docs/spanish-widget-cache.json': JSON.stringify({ data: Object.assign({}, SUM, extra), fetchedAt: 1 }) }, keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => { throw new Error('offline'); } });
    let h = mk({}, '2026-12-11T18:00:00Z'); await h.run(); assert.equal(h.ringText[0], '0'); assert.ok(texts(h.widget).includes('1,090'));
    h = mk({}, '2026-12-12T18:00:00Z'); await h.run(); assert.ok(texts(h.widget).includes('0'));
    h = mk({ streakDoneToday: false }, '2026-12-11T18:00:00Z'); await h.run(); assert.ok(texts(h.widget).includes('0'));
  });
  await t('offline with no cache → friendly message, never throws', async () => {
    const h = harness({ keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => { throw new Error('offline'); } }); await h.run();
    assert.ok(/Can't reach/.test(texts(h.widget).join(' ')));
  });
  await t('401 → passcode removed from the Keychain; in the widget it says to run the script, in the app it asks again', async () => {
    let h = harness({ keychain: { 'spanish-sync-passcode': 'bad' }, fetchImpl: async () => ({ status: 401, body: { error: 'bad passcode' } }) }); await h.run();
    assert.ok(!('spanish-sync-passcode' in h.keychain)); assert.ok(/not accepted/.test(texts(h.widget).join(' ')));
    let calls = 0; h = harness({ inApp: true, alerts: ['good'], keychain: { 'spanish-sync-passcode': 'bad' }, fetchImpl: async r => (++calls === 1 ? { status: 401, body: {} } : { status: 200, body: SUM }) }); await h.run();
    assert.equal(h.keychain['spanish-sync-passcode'], 'good'); assert.ok(texts(h.widget).includes('1,090'));
  });
  await t('streak not yet done today → still shows the streak (dimmed flame / grey number)', async () => {
    const h = harness({ keychain: { 'spanish-sync-passcode': 'pw' }, fetchImpl: async () => ({ status: 200, body: Object.assign({}, SUM, { streakDoneToday: false, minutesToday: 0 }) }) }); await h.run();
    assert.ok(texts(h.widget).includes('1,090'));
  });
  console.log(`\n${n} widget tests passed`);
})().catch(e => { console.error(e); process.exit(1); });
