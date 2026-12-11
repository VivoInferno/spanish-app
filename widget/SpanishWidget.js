// Spanish app · Home Screen widget (small, 2x2) for the free iOS app "Scriptable".
// Shows: minutes practised today vs your daily goal, your day streak, and when your progress last synced.
// Reads only { minutesToday, goal, streak, day, updatedAt } from your sync relay. Tap the widget to open the app.
// Your sync passcode is asked once and kept in Scriptable's Keychain (never in this file). No secrets live in this script.
// If the relay ever says the passcode is wrong, run this script inside Scriptable and it asks again by itself.
// (To force a re-ask, set RESET_PASSCODE to true, run it once in Scriptable, then set it back to false.)
const RESET_PASSCODE = false;

const RELAY = "https://spanish-sync.vivoinferno.workers.dev";
const APP_URL = "https://vivoinferno.github.io/spanish-app/";
const KEY = "spanish-sync-passcode";          // Keychain entry name
const CACHE_FILE = "spanish-widget-cache.json"; // last good result (numbers only), so the widget works offline
const REFRESH_MIN = 15;

// app colours (dark theme, teal accent)
const C = { bg: "#111113", card: "#1c1c1f", track: "#2e2e33", fg: "#f2f2f2", muted: "#9a9aa0", accent: "#2dd4bf", done: "#22c55e", flame: "#fb923c" };
const col = h => new Color(h);

async function askPasscode(msg) {
  const a = new Alert();
  a.title = "Spanish app widget";
  a.message = msg || "Enter the cloud-sync passcode you use in the app (Settings › Cloud sync). It stays in this iPhone's Keychain.";
  a.addSecureTextField("Passcode");
  a.addAction("Save"); a.addCancelAction("Cancel");
  const i = await a.presentAlert();
  if (i === -1) return null;
  const v = (a.textFieldValue(0) || "").trim();
  if (!v) return null;
  Keychain.set(KEY, v);
  return v;
}

function cachePath() { return FileManager.local().joinPath(FileManager.local().documentsDirectory(), CACHE_FILE); }
function readCache() { try { const fm = FileManager.local(), p = cachePath(); return fm.fileExists(p) ? JSON.parse(fm.readString(p)) : null; } catch (e) { return null; } }
function writeCache(d) { try { FileManager.local().writeString(cachePath(), JSON.stringify(d)); } catch (e) {} }

// returns { ok, data } or { ok:false, status, offline }
async function fetchSummary(pass) {
  try {
    const r = new Request(RELAY + "/summary");
    r.headers = { Authorization: "Bearer " + pass, Accept: "application/json" };
    r.timeoutInterval = 15;
    const data = await r.loadJSON();
    const st = r.response && r.response.statusCode;
    if (st === 401) return { ok: false, status: 401 };
    if (st !== 200 || typeof data.minutesToday !== "number") return { ok: false, status: st };
    return { ok: true, data };
  } catch (e) { return { ok: false, offline: true }; }
}

const pad = n => (n < 10 ? "0" : "") + n;
const localDay = d => d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
const dayNum = k => { const [y, m, d] = k.split("-").map(Number); return Math.round(Date.UTC(y, m - 1, d) / 864e5); };

// an old cached result seen on a later day: minutes reset, streak follows the app's rule (still alive until a full day is missed)
function ageForToday(c, today) {
  if (!c || !c.day || c.day === today) return c;
  const gap = dayNum(today) - dayNum(c.day);
  if (gap <= 0) return c;
  const alive = c.streakDoneToday ? gap === 1 : false;
  return Object.assign({}, c, { minutesToday: 0, streak: alive ? c.streak : 0, streakDoneToday: false, day: today, aged: true });
}

function syncedLabel(updatedAt, fetchedAt, offline) {
  const t = updatedAt ? new Date(updatedAt) : (fetchedAt ? new Date(fetchedAt) : null);
  if (!t || isNaN(t)) return offline ? "Offline" : "Not synced yet";
  const sameDay = localDay(t) === localDay(new Date());
  const f = new DateFormatter(); f.locale = "en_US";
  f.dateFormat = sameDay ? "h:mm a" : "MMM d, h:mm a";
  return (offline ? "Offline · " : "Synced ") + f.string(t);
}

function ringImage(minutes, goal) {
  const S = 124, lw = 12, cx = S / 2, cy = S / 2, R = S / 2 - lw / 2 - 2;
  const ctx = new DrawContext(); ctx.size = new Size(S, S); ctx.opaque = false; ctx.respectScreenScale = true;
  const frac = Math.max(0, Math.min(1, goal > 0 ? minutes / goal : 0)), done = minutes >= goal && goal > 0;
  ctx.setLineWidth(lw);
  ctx.setStrokeColor(col(C.track)); ctx.strokeEllipse(new Rect(cx - R, cy - R, 2 * R, 2 * R));
  if (frac > 0) {
    const path = new Path(), steps = Math.max(2, Math.round(frac * 90)), a0 = -Math.PI / 2;
    for (let i = 0; i <= steps; i++) {
      const a = a0 + (2 * Math.PI * frac * i) / steps, p = new Point(cx + R * Math.cos(a), cy + R * Math.sin(a));
      if (i === 0) path.move(p); else path.addLine(p);
    }
    ctx.setStrokeColor(col(done ? C.done : C.accent)); ctx.addPath(path); ctx.strokePath();
    const cap = (a, c) => { ctx.setFillColor(c); ctx.fillEllipse(new Rect(cx + R * Math.cos(a) - lw / 2, cy + R * Math.sin(a) - lw / 2, lw, lw)); };
    cap(a0, col(done ? C.done : C.accent)); cap(a0 + 2 * Math.PI * frac, col(done ? C.done : C.accent));
  }
  ctx.setTextAlignedCenter();
  ctx.setTextColor(col(done ? C.done : C.fg)); ctx.setFont(Font.boldRoundedSystemFont(done ? 40 : 44));
  ctx.drawTextInRect(done ? "✓" : String(minutes), new Rect(0, cy - (done ? 28 : 31), S, 52));
  ctx.setTextColor(col(C.muted)); ctx.setFont(Font.mediumSystemFont(17));
  ctx.drawTextInRect(done ? minutes + " min" : "of " + goal + " min", new Rect(0, cy + 17, S, 24));
  return ctx.getImage();
}

function buildWidget(d, label, note) {
  const w = new ListWidget();
  w.backgroundColor = col(C.bg);
  w.setPadding(12, 13, 10, 13);
  w.url = APP_URL;
  w.refreshAfterDate = new Date(Date.now() + REFRESH_MIN * 60 * 1000);

  if (!d) { // nothing to show yet
    const t = w.addText("Spanish"); t.font = Font.boldSystemFont(16); t.textColor = col(C.accent);
    w.addSpacer(6);
    const m = w.addText(note || "Open Scriptable and run this script once."); m.font = Font.systemFont(12); m.textColor = col(C.muted);
    return w;
  }
  const body = w.addStack(); body.layoutHorizontally(); body.centerAlignContent();
  const left = body.addStack(); left.layoutVertically();
  const flame = left.addText("🔥"); flame.font = Font.systemFont(24);
  if (!d.streakDoneToday) flame.textOpacity = 0.5;
  left.addSpacer(1);
  const n = left.addText(Number(d.streak).toLocaleString("en-US")); n.font = Font.boldRoundedSystemFont(d.streak >= 1000 ? 24 : 28);
  n.textColor = col(d.streakDoneToday ? C.flame : C.muted); n.minimumScaleFactor = 0.6; n.lineLimit = 1;
  const s = left.addText("day streak"); s.font = Font.mediumSystemFont(11); s.textColor = col(C.muted); s.lineLimit = 1;
  body.addSpacer();
  const img = body.addImage(ringImage(d.minutesToday, d.goal)); img.imageSize = new Size(64, 64);

  w.addSpacer();
  const f = w.addText(label); f.font = Font.systemFont(10); f.textColor = col(note ? C.flame : "#6f6f76"); f.lineLimit = 1; f.minimumScaleFactor = 0.8;
  return w;
}

async function run() {
  const inApp = config.runsInApp;
  if (RESET_PASSCODE && inApp && Keychain.contains(KEY)) Keychain.remove(KEY);
  let pass = Keychain.contains(KEY) ? Keychain.get(KEY) : null;
  if (!pass && inApp) pass = await askPasscode();
  if (!pass) { const w = buildWidget(null, "", "Open Scriptable and run this script once to enter your passcode."); return finish(w); }

  let res = await fetchSummary(pass);
  if (res.status === 401) {
    Keychain.remove(KEY);
    if (inApp) { pass = await askPasscode("That passcode was not accepted. Enter the cloud-sync passcode again."); res = pass ? await fetchSummary(pass) : res; }
    if (res.status === 401) { const w = buildWidget(null, "", "Passcode not accepted. Run this script in Scriptable to enter it again."); return finish(w); }
  }
  const today = localDay(new Date());
  let d, label, note = "";
  if (res.ok) {
    d = res.data; writeCache({ data: d, fetchedAt: Date.now() });
    label = syncedLabel(d.updatedAt, Date.now(), false);
  } else {
    const c = readCache();
    if (c && c.data) { d = ageForToday(c.data, today); label = syncedLabel(c.data.updatedAt, c.fetchedAt, true); note = "offline"; }
    else { const w = buildWidget(null, "", "Can't reach the sync service. It will retry soon."); return finish(w); }
  }
  finish(buildWidget(d, label, note));
}

function finish(w) {
  if (config.runsInWidget) Script.setWidget(w);
  else w.presentSmall();
  Script.complete();
}
await run();
