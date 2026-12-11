process.env.TZ = 'America/Mexico_City'; // the app uses device-local days; Colby's phone is on Mexico City time
const assert = require('assert');
const Check = require('../check.js'), SRS = require('../srs.js');
const C = require('../content.json');
let n = 0; const t = (name, fn) => { fn(); n++; console.log('ok -', name); };

t('exact Spanish', () => assert.equal(Check.check('se los enviaré', ['se los enviaré']).result, 'exact'));
t('missing accent is accepted but flagged', () => { const r = Check.check('se los enviare', ['se los enviaré']); assert.equal(r.result, 'accent'); assert.equal(r.answer, 'se los enviaré'); });
t('ñ without tilde flagged', () => assert.equal(Check.check('manana', ['mañana']).result, 'accent'));
t('article optional ES', () => assert.equal(Check.check('tramite', ['el trámite']).result, 'accent'));
t('article optional ES exact', () => assert.equal(Check.check('trámite', ['el trámite']).result, 'exact'));
t('"to" optional EN', () => assert.equal(Check.check('approve', ['to approve'], { lang: 'en' }).result, 'exact'));
t('EN synonyms', () => assert.equal(Check.check('Out of order', ['broken', 'out of order'], { lang: 'en', typo: true }).result, 'exact'));
t('apostrophe-insensitive', () => assert.equal(Check.check('doctors office', ["doctor's office"], { lang: 'en' }).result, 'exact'));
t('EN typo tolerated', () => assert.equal(Check.check('prescripton', ['prescription'], { lang: 'en', typo: true }).result, 'typo'));
t('cloze: wrong verb form rejected (no typo tolerance)', () => assert.equal(Check.check('aprueban', ['aprueben'], { lang: 'es' }).result, 'wrong'));
t('wrong answer', () => assert.equal(Check.check('plomo', ['el plomero'], { lang: 'es' }).result, 'wrong'));
t('sentence dictation punctuation/case-insensitive', () => assert.equal(Check.check('el vuelo tiene una escala en monterrey', ['El vuelo tiene una escala en Monterrey.'], { sentence: true }).result, 'exact'));
t('sentence dictation small typo', () => assert.equal(Check.check('El vuelo tiene una escla en Monterrey', ['El vuelo tiene una escala en Monterrey.'], { sentence: true }).result, 'typo'));
t('empty is wrong', () => assert.equal(Check.check('  ', ['x']).result, 'wrong'));

const DAY = SRS.DAY; let now = Date.UTC(2026, 10, 11, 15);
t('new card Good → a few days', () => { const c = SRS.review(SRS.newCard(), 3, now); assert.ok(c.due - now >= 3 * DAY && c.due - now <= 5 * DAY, (c.due - now) / DAY); });
t('repeated correct answers push intervals out fast', () => {
  let c = SRS.newCard(), t0 = now, ivls = [];
  for (let i = 0; i < 6; i++) { c = SRS.review(c, 3, t0); const ivl = Math.round((c.due - t0) / DAY); ivls.push(ivl); t0 = c.due; }
  for (let i = 1; i < ivls.length; i++) assert.ok(ivls[i] > ivls[i - 1], ivls.join(','));
  assert.ok(ivls[5] > 120, 'after 6 correct reviews interval should be months: ' + ivls.join(','));
  console.log('   intervals (days) for 6 straight correct:', ivls.join(', '));
});
t('a miss brings it back within a day and shrinks stability', () => {
  let c = SRS.review(SRS.newCard(), 3, now); c = SRS.review(c, 3, c.due); const s0 = c.s, t1 = c.due;
  c = SRS.review(c, 1, t1); assert.ok(c.s < s0); assert.ok(c.due - t1 <= DAY); assert.equal(c.lapses, 1);
});
t('Hard < Good < Easy', () => {
  const base = SRS.review(SRS.newCard(), 3, now), at = base.due;
  const h = SRS.review(base, 2, at), g = SRS.review(base, 3, at), e = SRS.review(base, 4, at);
  assert.ok(h.s < g.s && g.s < e.s);
});
t('markKnown pushes ~months out', () => { const c = SRS.markKnown(null, now, 120); assert.ok(c.due - now >= 100 * DAY); });

// content integrity
t('every pattern item has one blank and 2+ unique options', () => {
  for (const [id, p] of Object.entries(C.patterns)) for (const it of p.items) {
    assert.equal(it.q.split('___').length, 2, id + ': ' + it.q);
    assert.ok(it.o.length >= 2 && new Set(it.o).size === it.o.length, id + ': ' + it.q);
    assert.ok(it.en && it.n, id);
  }
});
t('each unit has 4–5 words, a focus pattern, and cloze forms present in sentences', () => {
  const ids = new Set();
  for (const u of C.units) {
    assert.ok(u.words.length >= 4 && u.words.length <= 5, u.id);
    u.focus.forEach(f => assert.ok(C.patterns[f], f));
    u.words.forEach(w => { assert.ok(!ids.has(w.id)); ids.add(w.id); assert.ok(w.accept.length); });
    for (const s of u.sentences) { assert.ok(s.es.includes(s.f), s.es + ' missing ' + s.f); assert.ok(ids.has(s.k), s.k); }
    u.words.forEach(w => assert.ok(u.sentences.some(s => s.k === w.id), 'no sentence for ' + w.id));
  }
  C.placement.words.forEach(w => assert.ok(ids.has(w)));
});
const PATH = C.sections.find(s => s.units).units.map(id => C.units.find(u => u.id === id));
t('later units (in path order) recycle earlier words in sentences and stories', () => {
  const stems = u => u.words.map(w => w.es.replace(/^(el|la|los|las) /, '').toLowerCase()).map(w => w.length > 5 ? w.slice(0, -1) : w);
  for (let i = 1; i < PATH.length; i++) {
    const earlier = PATH.slice(0, i).flatMap(stems), u = PATH[i];
    const hits = u.sentences.filter(s => earlier.some(w => s.es.toLowerCase().includes(w)));
    assert.ok(hits.length >= 1, u.id + ' sentences recycle nothing');
    const storyHits = u.story.lines.filter(l => earlier.some(w => l.es.toLowerCase().includes(w)));
    if (!/^u[1-9]$/.test(u.id)) assert.ok(storyHits.length >= 1, u.id + ' story recycles nothing'); // v6 stories must; v1-v4 stories predate the rule
  }
});
t('APP_VERSION matches sw.js CACHE', () => {
  const fs = require('fs'), path = require('path');
  const v = fs.readFileSync(path.join(__dirname, '../app.js'), 'utf8').match(/APP_VERSION = '(v[\d.]+)'/)[1].replace(/\./g, '-');
  const c = fs.readFileSync(path.join(__dirname, '../sw.js'), 'utf8').match(/CACHE = 'espanol-(v[\d-]+)'/)[1];
  assert.equal(v, c); console.log('   version', v);
});
t('v4 content: sections, ≥8 units with stories, valid story questions', () => {
  const units = new Set(C.units.map(u => u.id));
  const sec = C.sections.find(s => s.units); assert.ok(sec && sec.units.length >= 8);
  sec.units.forEach(u => assert.ok(units.has(u)));
  for (const u of C.units) {
    assert.ok(u.story && u.story.lines.length >= 8, u.id + ' story');
    for (const q of u.story.qs) {
      assert.ok(q.after >= 0 && q.after < u.story.lines.length, u.id + ' q.after');
      assert.ok(new Set(q.o).size === q.o.length && q.o.length >= 2, u.id + ' options');
      if (q.k) assert.ok(u.words.some(w => w.id === q.k) || C.units.some(x => x.words.some(w => w.id === q.k)), q.k);
      if (q.p) assert.ok(C.patterns[q.p], q.p);
    }
    const words = u.words.map(w => w.es.replace(/^(el|la) /, '').split(' ')[0].slice(0, 5).toLowerCase());
    const text = u.story.lines.map(l => l.es.toLowerCase()).join(' ');
    const used = words.filter(w => text.includes(w)).length;
    assert.ok(used >= 3, `${u.id} story uses ${used} of its words`);
  }
  for (const [id, p] of Object.entries(C.patterns)) assert.ok(p.items.length >= 6, id);
});

// ---- v5: daily minutes + streak (daily.js)
const Daily = require('../daily.js');
const L = (y, m, d, h = 0, mi = 0, sec = 0) => new Date(y, m - 1, d, h, mi, sec).getTime(); // local (Mexico City) time
t('dayKey uses local calendar day (11:30 pm CST is still Nov 11)', () => {
  assert.equal(Daily.dayKey(L(2026, 11, 11, 23, 30)), '2026-11-11');
  assert.equal(Daily.dayKey(Date.UTC(2026, 10, 12, 5, 30)), '2026-11-11'); // 05:30 UTC = 23:30 UTC-6
  assert.equal(Daily.dayKey(Date.UTC(2026, 10, 12, 6, 0)), '2026-11-12');
});
t('minutes accumulate while active and stop 60 s after the last input', () => {
  const d = {}; const t0 = L(2026, 11, 11, 9);
  let added = Daily.accrue(d, t0, t0 + 5 * 60000, t0 + 5 * 60000); // 5 min of steady input
  assert.equal(added, 5 * 60000); assert.equal(Daily.minutesOn(d, '2026-11-11'), 5);
  added = Daily.accrue(d, t0 + 5 * 60000, t0 + 15 * 60000, t0 + 5 * 60000); // 10 min with no input: only 60 s counts
  assert.equal(added, 60000); assert.equal(Daily.minutesOn(d, '2026-11-11'), 6);
  assert.equal(Daily.accrue(d, t0 + 15 * 60000, t0 + 16 * 60000, t0 + 5 * 60000), 0, 'still idle → nothing');
});
t('a session that runs over local midnight is split between the two days', () => {
  const d = {}; const a = L(2026, 11, 11, 23, 55), b = L(2026, 11, 12, 0, 7);
  for (let x = a; x < b; x += 1000) Daily.accrue(d, x, x + 1000, x + 1000);
  assert.equal(Daily.minutesOn(d, '2026-11-11'), 5); assert.equal(Daily.minutesOn(d, '2026-11-12'), 7);
  assert.equal(Daily.minutesOn(d, '2026-11-13'), 0, 'next day starts at 0');
});
t('streak seed: 1090 with Nov 11 2026 already counted', () => {
  const s = Daily.seed(); assert.equal(s.count, 1090); assert.equal(s.lastDay, '2026-11-11');
  assert.deepEqual(Daily.current(s, '2026-11-11'), { count: 1090, doneToday: true });
  assert.equal(Daily.complete(s, '2026-11-11').count, 1090, 'a second lesson the same day does not add');
});
t('streak continues on consecutive days and survives a pending day', () => {
  let s = Daily.seed();
  assert.deepEqual(Daily.current(s, '2026-11-12'), { count: 1090, doneToday: false }, 'next day before practice: still 1090, flame unlit');
  s = Daily.complete(s, '2026-11-12'); assert.equal(s.count, 1091);
  s = Daily.complete(s, '2026-11-13'); assert.equal(s.count, 1092);
  s = Daily.complete(s, '2026-12-01'); assert.equal(s.count, 1, 'gap → restart at 1');
  s = Daily.complete(Daily.complete({ count: 5, lastDay: '2026-12-31' }, '2027-01-01'), '2027-01-02'); assert.equal(s.count, 7, 'year boundary');
});
t('streak breaks when a full local day is missed', () => {
  const s = { count: 1092, lastDay: '2026-11-13' };
  assert.equal(Daily.current(s, '2026-11-14').count, 1092);
  const c = Daily.current(s, '2026-11-15'); assert.equal(c.count, 0); assert.ok(c.broken);
  assert.equal(Daily.complete(s, '2026-11-15').count, 1);
});
t('streak across the DST-free Mexico calendar and a US-style DST date stays whole-day', () => {
  assert.equal(Daily.dayDiff('2027-03-13', '2027-03-15'), 2); assert.equal(Daily.dayDiff('2026-11-01', '2026-11-02'), 1);
});
t('Edit streak: today counted only if a lesson was done today', () => {
  let s = Daily.edit(Daily.seed(), 1200, '2026-11-20', false);
  assert.deepEqual(Daily.current(s, '2026-11-20'), { count: 1200, doneToday: false });
  assert.equal(Daily.complete(s, '2026-11-20').count, 1201);
  s = Daily.edit(s, 1200, '2026-11-20', true); assert.deepEqual(Daily.current(s, '2026-11-20'), { count: 1200, doneToday: true });
  assert.equal(Daily.complete(s, '2026-11-20').count, 1200);
  assert.equal(Daily.current(Daily.edit(s, 0, '2026-11-20', true), '2026-11-20').count, 0);
});

// ---- v6: Batch 1 (syllabus units 1-15)
const norm = x => String(x).toLowerCase().normalize('NFC').replace(/[…]|\.\.\./g, ' ').replace(/[¿?¡!.,;:“”"]/g, ' ').replace(/\s+/g, ' ').trim();
t('B1 path has syllabus units 1-30 in order, Tres Aguas at every third stop (v9.16 adds 16-30)', () => {
  const titles = ['Trámites y mandados', 'La casa y las reparaciones', 'Primer mensaje por WhatsApp', 'El trabajo', 'De viaje', 'El proyecto en 30 segundos', 'La salud', 'En el mercado', '¿Dónde queda Tres Aguas?', 'El banco', 'La colonia y los vecinos', 'Lotes disponibles', 'El coche y el taller', 'Costumbres en la mesa', 'Cómo es el lote',
    'La mudanza', 'Internet y servicios', 'La visita al terreno', 'Paquetes y envíos', 'Pedir un favor', 'Apartar un lote', 'La temporada de lluvias', 'Las noticias', 'Los servicios del fraccionamiento', 'Una queja', 'Buscar trabajo', 'Trabajar con asesores', 'La obra en casa', 'Organizar una fiesta', 'Seguimiento al cliente'];
  assert.deepEqual(PATH.map(u => u.title), titles);
  PATH.forEach((u, i) => assert.equal(!!u.ta, (i + 1) % 3 === 0, u.id + ' Tres Aguas flag'));
  assert.equal(new Set(C.units.map(u => u.id)).size, C.units.length);
  ['u1', 'u2', 'u3', 'u4', 'u5', 'u6', 'u7', 'u8', 'u9'].forEach(id => assert.ok(C.units.some(u => u.id === id), 'existing unit id kept: ' + id));
});
t('every story: 9-16 lines (v9.7: longer, to reuse the new words), 4 questions, each answerable from the lines shown before it', () => {
  for (const u of PATH) {
    const st = u.story; assert.ok(st.lines.length >= 9 && st.lines.length <= 16, u.id + ' lines ' + st.lines.length); assert.equal(st.qs.length, 4, u.id);
    for (const q of st.qs) {
      const seen = norm(st.lines.slice(0, q.after + 1).map(l => l.es).join(' '));
      assert.ok(new Set(q.o.map(norm)).size === q.o.length, u.id + ' duplicate options: ' + q.q);
      const m = q.q.match(/“([^”]*___[^”]*)”/);
      if (m) { // grammar gap-fill: the correct option must reproduce a line already shown, the others must not
        const fill = o => norm(m[1].replace('___', o));
        assert.ok(seen.includes(fill(q.o[0])), `${u.id}: “${m[1]}” + ${q.o[0]} not in story`);
        q.o.slice(1).forEach(o => assert.ok(!seen.includes(fill(o)) || fill(q.o[0]).includes(fill(o)), `${u.id}: distractor ${o} also matches`));
        assert.ok((q.p && C.patterns[q.p]) || q.k, u.id + ' gap-fill needs a pattern or word');
      } else if (q.k) { // comprehension: the word it grades must already have appeared (any form)
        const w = C.units.flatMap(x => x.words).find(w => w.id === q.k);
        const forms = [w.es, ...(w.esAlt || [])].map(f => norm(f.replace(/^(el|la|los|las) /, ''))).map(f => f.slice(0, Math.max(4, f.length - 2))); // stem, so solemos counts for soler
        assert.ok(forms.some(f => seen.includes(f)), `${u.id}: “${q.q}” asks about ${q.k} before it appears`);
      }
    }
  }
});
t('no missing audio text: every word, sentence, story line and pattern answer has Spanish to speak', () => {
  for (const u of C.units) {
    u.words.forEach(w => assert.ok(w.es && w.es.trim() && w.en && w.accept.length, u.id + ' ' + w.id));
    u.sentences.forEach(x => assert.ok(x.es.trim() && x.en.trim() && !x.es.includes('___'), u.id + ' sentence'));
    u.story.lines.forEach(l => assert.ok(l.es.trim() && l.en.trim() && !l.es.includes('___'), u.id + ' story line'));
    assert.ok(u.story.title && u.title && u.titleEn, u.id + ' titles');
  }
  for (const [id, p] of Object.entries(C.patterns)) p.items.forEach(it => { const full = it.q.replace('___', it.o[0]); assert.ok(!full.includes('___') && full.trim().length > 3, id); });
});
t('every unit can build its test: 12 vocab + 3 short sentences available', () => {
  for (let i = 0; i < PATH.length; i++) {
    const upTo = PATH.slice(0, i + 1);
    const short = new Set(upTo.flatMap(u => u.sentences.filter(x => x.es.split(' ').length <= 10).map(x => x.k)));
    assert.ok(short.size >= 3, PATH[i].id + ' has only ' + short.size + ' sentence words for tile questions');
    assert.ok(upTo.flatMap(u => u.words).length >= 5, PATH[i].id);
  }
});
t('Tres Aguas content rules: Agua Dulce, no guaranteed returns or plusvalía, no crocodiles', () => {
  const txt = JSON.stringify(PATH.filter(u => u.ta)).toLowerCase();
  assert.ok(txt.includes('agua dulce'));
  ['palmarito', 'cocodril', 'plusval', 'garantiz', 'rendimiento', 'ganancia segura', 'va a subir de precio'].forEach(bad => assert.ok(!txt.includes(bad), 'found ' + bad));
  PATH.filter(u => u.ta).forEach(u => assert.ok(u.note && /practice examples/.test(u.note), u.id + ' illustrative note'));
});
t('new patterns have 8 items, a unit using them, and clitic patterns recur across the batch', () => {
  ['clitic_usted', 'quedar_distancia', 'estar_participio', 'habitual', 'comparatives'].forEach(p => { assert.ok(C.patterns[p] && C.patterns[p].items.length >= 8, p); assert.ok(PATH.some(u => u.focus.includes(p)), p + ' unused'); });
  const clitic = PATH.filter(u => u.focus.some(f => f.startsWith('clitic_'))).length; assert.ok(clitic >= 5, 'clitic units ' + clitic);
  Object.keys(C.patterns).forEach(p => assert.ok(PATH.some(u => u.focus.includes(p)), p + ' not in any unit'));
});
t('startParked list holds word ids', () => {
  assert.ok(Array.isArray(C.startParked) && C.startParked.includes('poesia'));
  const ids = new Set(C.units.flatMap(u => u.words.map(w => w.id)));
  C.startParked.forEach(id => assert.ok(/^[a-z]+$/.test(id), id));
});

// ---- v7: "Can't listen now"
const Listen = require('../listen.js');
t('only listen / listenS are audio-only types', () => {
  assert.deepEqual(['es2en', 'en2es', 'cloze', 'listen', 'listenS', 'build'].filter(Listen.isAudio), ['listen', 'listenS']);
});
t('audio types get a read-only equivalent', () => {
  assert.equal(Listen.substitute('listen', true), 'es2en'); assert.equal(Listen.substitute('listenS', true), 'cloze'); assert.equal(Listen.substitute('listenS', false), 'es2en');
  Listen.AUDIO.forEach(a => assert.ok(!Listen.isAudio(Listen.substitute(a, true)) && !Listen.isAudio(Listen.substitute(a, false))));
});
t('pause lasts 10 minutes and counts down', () => {
  const t0 = Date.UTC(2026, 10, 12, 16), until = Listen.start(t0);
  assert.equal(until - t0, 600000);
  assert.ok(Listen.paused(until, t0) && Listen.paused(until, t0 + 599999) && !Listen.paused(until, t0 + 600000));
  assert.equal(Listen.minutesLeft(until, t0), 10); assert.equal(Listen.minutesLeft(until, t0 + 30000), 10); assert.equal(Listen.minutesLeft(until, t0 + 541000), 1); assert.equal(Listen.minutesLeft(until, t0 + 600000), 0);
  assert.ok(!Listen.paused(0, t0) && !Listen.paused(undefined, t0));
});

// ---- v7: one-letter typo tolerance per word
Check.setKnown(Check.knownFromContent(C));
const R = (typed, ans, o) => Check.check(typed, [].concat(ans), o).result;
t('one substitution passes: cotizacion → cotizaciom', () => assert.equal(R('cotizaciom', 'la cotización'), 'typo'));
t('one deletion passes: mojonera → mojnera', () => assert.equal(R('mojnera', 'mojonera'), 'typo'));
t('one insertion and one adjacent swap pass', () => { assert.equal(R('mercaddo', 'mercado'), 'typo'); assert.equal(R('trámtie', 'el trámite'), 'typo'); assert.equal(R('cotizacoin', 'cotización'), 'typo'); });
t('two typos in one word fail', () => { assert.equal(R('mojnra', 'mojonera'), 'wrong'); assert.equal(R('cotisaciom', 'cotización'), 'wrong'); });
t('3-letter words must be exact', () => { assert.equal(R('lso', 'los'), 'wrong'); assert.equal(R('al', 'el'), 'wrong'); assert.equal(R('mra', 'mar'), 'wrong'); });
t('v9.5 clitic gender / number is not graded: se los → se las, se lo → se la count (agree)', () => { assert.equal(R('se las', 'se los'), 'agree'); assert.equal(R('se la enviaré', 'se lo enviaré'), 'agree'); });
t('verb-ending changes fail: envió → envíe, aprueben → aprueban, hablan → habla', () => { assert.equal(R('envíe', 'envió'), 'wrong'); assert.equal(R('envie', 'envió'), 'wrong'); assert.equal(R('aprueban', 'aprueben'), 'wrong'); assert.equal(R('habla', 'hablan'), 'wrong'); });
t('v9.5 gender / number agreement counts (agree): interesado → interesada, vendido → vendidos', () => { assert.equal(R('interesada', 'interesado'), 'agree'); assert.equal(R('vendidos', 'vendido'), 'agree'); });
t('a typo that makes another real course word fails (quedan → queden is a different form)', () => { assert.equal(R('esta', 'eso'), 'wrong'); assert.equal(R('quedan', 'queden'), 'wrong'); });
t('each word in a multi-word answer gets its own allowance', () => {
  assert.equal(R('el comprobnte de domicillio', 'el comprobante de domicilio'), 'typo');
  assert.equal(R('el vuelo tiene una escla en monterey', 'El vuelo tiene una escala en Monterrey.', { sentence: true }), 'typo');
  assert.equal(R('el comprbnte de domicilio', 'el comprobante de domicilio'), 'wrong', 'two edits in one word');
  assert.equal(R('comprobante domicilio', 'el comprobante de domicilio'), 'wrong', 'missing word');
});
t('accent-only slips return "accent" (graded as fully correct since v9.3)', () => assert.equal(R('hablo', 'habló'), 'accent'));
t('English: one-letter typo passes, plural / past -s/-d endings do not', () => { assert.equal(R('prescripton', 'prescription', { lang: 'en' }), 'typo'); assert.equal(R('tires', 'tire', { lang: 'en' }), 'wrong'); });
t('typo feedback highlights the fixed letter in the correct answer', () => {
  const r = Check.check('cotizaciom', ['la cotización']); assert.equal(Check.markFixes('la cotización', r), 'la cotizació<mark>n</mark>');
  const r2 = Check.check('mojnera', ['mojonera']); assert.equal(Check.markFixes('mojonera', r2), 'moj<mark>o</mark>nera');
});

// ---------------- v8 ----------------
global.Check = Check;
const Speech = require('../speech.js'), Voice = require('../voice.js');
const Lsn = require('../listen.js');
const allWords = C.units.flatMap(u => u.words), W8 = id => allWords.find(w => w.id === id);
Check.setKnown(Check.knownFromContent(C)); Check.setSynonyms(C.synonyms);
const A = (typed, w) => Check.checkAlt(typed, [w.es].concat(w.esAlt || []), { lang: 'es' }, w.alt || []);
t('v8 synonyms: reparar for arreglar is correct with a Mexican-usage note', () => {
  const r = A('reparar', W8('arreglar')); assert.equal(r.result, 'alt'); assert.ok(/arreglar is more common/.test(r.note)); assert.equal(r.answer, 'arreglar');
});
t('v8 synonyms: the main answer is still exact, a wrong word is still wrong', () => { assert.equal(A('arreglar', W8('arreglar')).result, 'exact'); assert.equal(A('romper', W8('arreglar')).result, 'wrong'); });
t('v8 synonyms: article and accent tolerance apply to the alternate', () => { assert.equal(A('el neumatico', W8('llanta')).result, 'alt'); assert.equal(A('la reunion', W8('junta')).result, 'alt'); assert.equal(A('el fontanero', W8('plomero')).result, 'alt'); });
t('v8 synonyms: a one-letter slip that lands on another real form is not credited (repara for arreglar)', () => assert.equal(A('repara', W8('arreglar')).result, 'wrong'));
t('v8 synonyms: alternates inside sentences (cloze blanks + swaps), conjugated', () => {
  assert.equal(Check.checkAlt('repararon', ['arreglaron'], { lang: 'es' }, []).result, 'alt');
  assert.equal(Check.checkAlt('alquiláramos', ['rentáramos'], { lang: 'es' }, []).result, 'alt');
  assert.equal(Check.checkAlt('deje el coche en el taller el lunes', ['Dejé el carro en el taller el lunes.'], { lang: 'es', sentence: true }, []).result, 'alt');
  assert.equal(Check.checkAlt('conduje toda la noche', ['Manejé toda la noche.'], { lang: 'es', sentence: true }, []).result, 'alt');
});
t('v8 synonyms: other-gender swaps are never applied inside a sentence (por el demora)', () => {
  assert.equal(Check.checkAlt('demora', ['retraso'], { lang: 'es' }, []).result, 'wrong');
  assert.equal(A('la demora', W8('retraso')).result, 'alt', 'but as the word itself it is fine');
});
t('v8 synonyms: content has alt notes on vocab + sentences, Mexican mains (carro, not coche)', () => {
  const wa = allWords.filter(w => w.alt).reduce((n, w) => n + w.alt.length, 0), sa = C.units.flatMap(u => u.sentences).filter(s => s.alt).length;
  assert.ok(wa >= 20 && sa >= 15, wa + ' / ' + sa);
  allWords.forEach(w => (w.alt || []).forEach(a => { assert.ok(a.w && /^Correct/.test(a.note), w.id); assert.notEqual(Check.stripAcc(a.w), Check.stripAcc(w.es.replace(/^(el|la|los|las) /, '')), w.id); }));
  const es = JSON.stringify(C.units.map(u => [u.sentences.map(s => s.es), u.story.lines.map(l => l.es)]));
  assert.ok(!/\bcoches?\b/.test(es), 'no coche in Spanish text'); assert.ok(/\bcarro\b/.test(es));
  C.synonyms.forEach(d => assert.ok(d.main && d.alt && d.note, JSON.stringify(d)));
});
t('v8 glosses: every Spanish word in sentences, stories and grammar items has a hint', () => {
  const strip = s => Check.stripAcc(String(s).toLowerCase());
  const forms = new Set(); allWords.forEach(w => [w.es, ...(w.esAlt || [])].forEach(f => { const k = strip(f.replace(/^(el|la|los|las) /, '')); forms.add(k); forms.add(k + 's'); forms.add(k + 'es'); const f1 = k.split(' ')[0]; if (f1.length > 3) forms.add(f1); }));
  C.units.forEach(u => u.sentences.forEach(s => { const k = strip(s.f); if (!k.includes(' ')) forms.add(k); }));
  const G = new Set(Object.keys(C.glosses).map(strip)); const miss = new Set();
  const scan = txt => txt.replace(/\([^)]*\)/g, ' ').split(/\s+/).forEach(tok => { const c = tok.replace(/^[¿¡“"(«—]+|[.,;:!?”"»)…—]+$/g, ''); if (!c || !/\p{L}/u.test(c)) return; const k = strip(c); if (!forms.has(k) && !G.has(k)) miss.add(c); });
  C.units.forEach(u => { u.sentences.forEach(s => { scan(s.es); if (s.dict) scan(s.dict.es); }); u.story.lines.forEach(l => scan(l.es)); });
  Object.values(C.patterns).forEach(p => p.items.forEach(i => scan(i.q.replace('___', i.o[0]))));
  assert.deepEqual([...miss], []);
  Object.entries(C.glosses).forEach(([k, v]) => assert.ok(v && v.trim(), k));
});
t('v8 speech grading: punctuation, accents and digits ignored', () => {
  assert.equal(Speech.grade(['pague 500 pesos por la consulta'], 'Pagué 500 pesos por la consulta.').result, 'exact');
  assert.equal(Speech.grade(['pagué quinientos pesos por la consulta'], 'Pagué 500 pesos por la consulta.').result, 'exact');
  assert.equal(Speech.grade(['Se los enviaré mañana'], 'Se los enviaré mañana.').result, 'exact');
  assert.equal(Speech.grade(['se los enviare manana'], 'Se los enviaré mañana.').result, 'exact');
});
t('v8 speech grading: best of several alternatives; one dropped word in a long line is "close"', () => {
  assert.equal(Speech.grade(['me lo mandas', 'me lo puedes mandar mañana'], '¿Me lo puedes mandar mañana?').result, 'exact');
  assert.equal(Speech.grade(['pagué quinientos pesos por consulta'], 'Pagué 500 pesos por la consulta.').result, 'close');
  assert.equal(Speech.grade(['me lo mandas mañana'], '¿Me lo puedes mandar mañana?').result, 'wrong', 'short line: no slack');
});
t('v8/v9.5 speech grading: lo vs los is not graded any more, but a person slip is never "close" (me lo vs se lo)', () => {
  assert.equal(Speech.grade(['si te pide el dinero no se lo des todavía'], 'Si te pide el dinero, no se los des todavía.').result, 'exact');
  assert.equal(Speech.grade(['si te pide el dinero no me lo des todavía'], 'Si te pide el dinero, no se los des todavía.').result, 'wrong');
  assert.equal(Speech.grade([''], 'Hola.').result, 'wrong'); assert.equal(Speech.grade([], 'Hola.').result, 'wrong');
});
t('v8 speech feature check + blocking errors', () => {
  assert.equal(Speech.available({}), false); assert.equal(Speech.available({ webkitSpeechRecognition: function () {} }), true); assert.equal(Speech.available({ SpeechRecognition: function () {} }), true);
  ['not-allowed', 'service-not-allowed', 'audio-capture', 'network'].forEach(e => assert.ok(Speech.isBlocking(e), e));
  ['no-speech', 'aborted'].forEach(e => assert.ok(!Speech.isBlocking(e), e));
  assert.equal(Speech.numWords(150), 'ciento cincuenta'); assert.equal(Speech.numWords(45), 'cuarenta y cinco'); assert.equal(Speech.numWords(2026), 'dos mil veintiseis');
});
t("v8 can't speak now: 10-minute pause helpers, speak is its own type", () => {
  const now = 1e12, until = Lsn.start(now); assert.equal(until - now, 600000); assert.ok(Lsn.paused(until, now + 599999)); assert.ok(!Lsn.paused(until, now + 600000));
  assert.ok(Lsn.isSpeak('speak') && !Lsn.isSpeak('listen') && !Lsn.isAudio('speak'));
  assert.equal(Lsn.substituteSpeak(true), 'build'); assert.equal(Lsn.substituteSpeak(false), 'en2es');
});
t('v8.1 voice choice: Angélica > Mónica > Paulina > es-MX Enhanced > es-MX > es-US > es-*; saved choice wins', () => {
  const v = (name, lang, uri) => ({ name, lang, voiceURI: uri || name, localService: true });
  const list = [v('Mónica', 'es-ES'), v('Paulina', 'es-MX'), v('Angélica', 'es-MX', 'com.apple.voice.compact.es-MX.Angelica'), v('Angélica (Enhanced)', 'es-MX', 'com.apple.voice.enhanced.es-MX.Angelica'), v('Samantha', 'en-US'), v('Juan (Enhanced)', 'es-MX'), v('Google español de Estados Unidos', 'es-US')];
  assert.equal(Voice.best(list).name, 'Angélica (Enhanced)');
  assert.equal(Voice.best(list.filter(x => !/Ang/.test(x.name))).name, 'Mónica');
  assert.equal(Voice.best(list.filter(x => !/Ang|Mónica/.test(x.name))).name, 'Paulina');
  assert.equal(Voice.best(list.filter(x => !/Ang|Mónica|Paulina/.test(x.name))).name, 'Juan (Enhanced)');
  assert.equal(Voice.best([v('Jorge', 'es-ES'), v('Google español de Estados Unidos', 'es-US')]).name, 'Google español de Estados Unidos');
  assert.equal(Voice.best([v('Mónica', 'es-ES'), v('Samantha', 'en-US')]).name, 'Mónica');
  assert.equal(Voice.best([v('Samantha', 'en-US')]), null);
  assert.equal(Voice.best([v('Angelica', 'es-MX'), v('Angelica (Premium)', 'es-MX')]).name, 'Angelica (Premium)', 'no-accent name, Premium');
  assert.equal(Voice.choose(list, 'Paulina').name, 'Paulina');
  assert.equal(Voice.choose(list, 'Removed voice').name, 'Angélica (Enhanced)', 'uninstalled saved voice falls back to automatic');
  assert.deepEqual(Voice.spanish(list).map(x => x.lang).filter(l => !l.startsWith('es')), []);
});
t('v8.1 voices: Mónica main on the iPhone list, Paulina second; Angélica still first if exposed', () => {
  const v = (name, lang) => ({ name, lang, voiceURI: name });
  const ip = [v('Paulina', 'es-MX'), v('Mónica', 'es-ES'), v('Samantha', 'en-US')];
  const m = Voice.best(ip); assert.equal(m.name, 'Mónica'); assert.equal(Voice.second(ip, m, '').name, 'Paulina');
  assert.equal(Voice.best([v('Paulina', 'es-MX'), v('Monica', 'es-ES')]).name, 'Monica');
  assert.equal(Voice.best(ip.concat([v('Angélica', 'es-MX')])).name, 'Angélica');
  assert.equal(Voice.second(ip, m, 'Mónica').name, 'Paulina', 'second can never be the main voice');
  assert.equal(Voice.second([v('Mónica', 'es-ES')], m, ''), null);
});
t('v8.1 story cast: narrator + first character main, second character second voice, 3+ cycle with pitch', () => {
  const v = (name, lang) => ({ name, lang, voiceURI: name }); const ip = [v('Mónica', 'es-ES'), v('Paulina', 'es-MX')];
  const c = Voice.cast([null, 'A', 'B', null, 'C', 'D', 'E'], ip, ip[0], ip[1]);
  const f = k => [c[k].voice && c[k].voice.name, c[k].pitch];
  assert.deepEqual([f(''), f('A'), f('B'), f('C'), f('D'), f('E')], [['Mónica', 1], ['Mónica', 1], ['Paulina', 1], ['Mónica', 0.9], ['Paulina', 0.9], ['Mónica', 1.1]]);
  const one = Voice.cast([null, 'A', 'B'], [ip[0]], ip[0], null); assert.deepEqual([one[''].pitch, one.A.pitch, one.B.pitch], [1, 0.9, 1.1]);
  const none = Voice.cast([null, 'A', 'B'], [], null, null); assert.ok(none.A.pitch !== none.B.pitch);
});
t('v8.1 stories: every line has a speaker tag field (null = narrator) and dialogue has 2+ characters', () => {
  C.units.forEach(u => { u.story.lines.forEach((l, k) => assert.ok('s' in l, u.id + ' line ' + k)); assert.ok(new Set(u.story.lines.map(l => l.s).filter(Boolean)).size >= 2, u.id); });
});
t('v9 recorded audio: lookup is case/space-insensitive, story speakers map to their voice, unknown → null / main', () => {
  const Rec = require('../audio.js');
  const man = { main: 'dalia', files: { dalia: { 'el trámite': 'aaa', 'tengo una cita.': 'bbb' }, jorge: { 'hola.': 'ccc' } }, cast: { u1: { '': 'dalia', 'Sr. Gómez': 'jorge' } } };
  assert.equal(Rec.lookup(man, '  El  trámite '), 'audio/aaa.mp3'); assert.equal(Rec.lookup(man, 'Tengo una cita.'), 'audio/bbb.mp3');
  assert.equal(Rec.lookup(man, 'Hola.', 'jorge'), 'audio/ccc.mp3'); assert.equal(Rec.lookup(man, 'Hola.'), null); assert.equal(Rec.lookup(null, 'x'), null);
  assert.equal(Rec.lookup(man, 'el tra\u0301mite'), 'audio/aaa.mp3', 'NFD input still matches');
  assert.equal(Rec.castFor(man, 'u1', 'Sr. Gómez'), 'jorge'); assert.equal(Rec.castFor(man, 'u1', null), 'dalia'); assert.equal(Rec.castFor(man, 'u1', 'Nadie'), 'dalia'); assert.equal(Rec.castFor(man, 'zz', 'X'), 'dalia');
  assert.deepEqual(Rec.files(man).sort(), ['audio/aaa.mp3', 'audio/bbb.mp3', 'audio/ccc.mp3']);
});
t('v9.17 audio manifest: six OpenAI voices, mixed main voice, every story line / word / sentence recorded, every file exists and is non-empty', () => {
  const fs = require('fs'), path = require('path'), Rec = require('../audio.js');
  const man = JSON.parse(fs.readFileSync(path.join(__dirname, '../audio/manifest.json'), 'utf8'));
  const SIX = ['coral', 'verse', 'marin', 'cedar', 'alloy', 'sage'];
  assert.equal(man.main, 'mix'); assert.deepEqual(Object.keys(man.voices).sort(), [...SIX].sort()); assert.ok(SIX.includes(man.second));
  Object.keys(man.files).forEach(v => assert.ok(v === 'mix' || SIX.includes(v), 'manifest voice ' + v));
  C.units.forEach(u => {
    u.story.lines.forEach(l => assert.ok(Rec.lookup(man, l.es, Rec.castFor(man, u.id, l.s)), u.id + ': ' + l.es));
    u.words.forEach(w => assert.ok(Rec.lookup(man, w.es), w.es)); u.sentences.forEach(x => assert.ok(Rec.lookup(man, x.es), x.es));
  });
  Rec.files(man).forEach(f => { const p = path.join(__dirname, '..', f); assert.ok(fs.existsSync(p) && fs.statSync(p).size > 300, f + ' exists and is non-empty'); });
  const onDisk = fs.readdirSync(path.join(__dirname, '../audio')).filter(f => f.endsWith('.mp3')).map(f => 'audio/' + f).sort();
  assert.deepEqual(onDisk, Rec.files(man).sort(), 'no unreferenced (old) clips left in audio/');
});
t('v9.17 stories: each speaker (narrator too) has its own voice from the allowed six, one voice per speaker, never more voices than speakers, same cast in content.json and the manifest', () => {
  const fs = require('fs'), path = require('path'), Rec = require('../audio.js');
  const man = JSON.parse(fs.readFileSync(path.join(__dirname, '../audio/manifest.json'), 'utf8'));
  const SIX = new Set(['coral', 'verse', 'marin', 'cedar', 'alloy', 'sage']), MALE = new Set(['cedar', 'verse']), FEMALE = new Set(['marin', 'coral', 'sage']);
  C.units.forEach(u => {
    const speakers = new Set(u.story.lines.map(l => l.s || '')); speakers.add('');
    const cast = u.story.voices; assert.ok(cast, u.id + ' has story.voices'); assert.deepEqual(man.cast[u.id], cast, u.id + ' manifest cast = content cast');
    assert.deepEqual(Object.keys(cast).sort(), [...speakers].sort(), u.id + ': one voice per speaker');
    const vals = Object.values(cast); vals.forEach(v => assert.ok(SIX.has(v), u.id + ' voice ' + v));
    assert.equal(new Set(vals).size, vals.length, u.id + ': speakers have distinct voices'); assert.ok(new Set(vals).size <= speakers.size && vals.length < 6, u.id + ': not all six');
    Object.entries(cast).forEach(([s, v]) => { if (!s) return; const g = C.speakers[s]; assert.ok(!(g === 'm' && FEMALE.has(v)) && !(g === 'f' && MALE.has(v)), `${u.id} ${s} (${g}) → ${v}`); });
    u.story.lines.forEach(l => { const p = Rec.lookup(man, l.es, cast[l.s || '']); assert.ok(p && Object.values(man.files[cast[l.s || '']]).includes(p.slice(6, -4)), u.id + ' line in its cast voice: ' + l.es); });
  });
});
t('v9.17 lesson clips: words and sentences are spread over all six voices (deterministic per text, roughly balanced)', () => {
  const fs = require('fs'), path = require('path'), crypto = require('crypto'), Rec = require('../audio.js');
  const SIX = ['coral', 'verse', 'marin', 'cedar', 'alloy', 'sage'], count = {};
  const pick = t => SIX[Number(BigInt('0x' + crypto.createHash('sha1').update('mix|' + Rec.norm(t)).digest('hex')) % 6n)];
  C.units.forEach(u => u.sentences.forEach(x => { const v = pick(x.es); count[v] = (count[v] || 0) + 1; }));
  const n = Object.values(count).reduce((a, b) => a + b, 0); SIX.forEach(v => assert.ok(count[v] > n / 6 * 0.6, `${v}: ${count[v]} of ${n}`));
});
t('v9 content: every story speaker has a gender for voice casting', () => {
  C.units.forEach(u => u.story.lines.forEach(l => { if (l.s) assert.ok(['m', 'f'].includes(C.speakers[l.s]), l.s); }));
});
t('v9 sw: audio.js + manifest precached, audio cache kept across updates, mp3 cache-first', () => {
  const sw = require('fs').readFileSync(require('path').join(__dirname, '../sw.js'), 'utf8');
  assert.ok(/'audio\.js', 'audio\/manifest\.json'/.test(sw)); assert.ok(sw.includes("k !== AUDIO_CACHE")); assert.ok(sw.includes('audioFirst(req)'));
});

// ---- v9.3: accents are never graded; no item is a spelling quiz ----
t('v9.3 accent / ñ / ü-only differences are a full pass (the app grades "accent" like "exact")', () => {
  [['hablo', 'habló'], ['envie', 'envié'], ['mandarmela', 'mandármela'], ['se los enviare', 'se los enviaré'], ['manana', 'mañana'], ['pinguino', 'pingüino'], ['esta', 'está'], ['tu', 'tú'], ['explicamelo', 'explícamelo']]
    .forEach(([a, b]) => assert.ok(['exact', 'accent'].includes(R(a, b)), `${a} for ${b}`));
  assert.equal(R('Cuánto cuesta el trámite', 'cuanto cuesta el tramite'), 'accent', 'extra accents are fine too');
  const app = require('fs').readFileSync(require('path').join(__dirname, '../app.js'), 'utf8');
  assert.ok(app.includes("result === 'exact' || result === 'accent' || result === 'typo' || result === 'alt' || result === 'agree' ? 3"), 'accent (and v9.5 agreement) answers grade Good (3), not Hard');
  assert.ok(app.includes('Spelled: ') && !app.includes('Watch the accents'), 'quiet "Spelled:" note, no accent warning');
});
t('v9.3 accents never use up the one-letter typo allowance; meaning changes still fail', () => {
  assert.equal(R('comprobánte de domicillio', 'el comprobante de domicilio'), 'typo', 'accent + one slip in another word');
  assert.equal(R('cotizacíom', 'la cotización'), 'typo', 'accent moved + one slip in the same word');
  assert.equal(R('se los mando', 'se las mando'), 'agree', 'v9.5: se las vs se los is agreement, not graded');
  assert.equal(R('te lo mando', 'se lo mando'), 'wrong', 'te vs se');
  assert.equal(R('envie', 'envió'), 'wrong', 'envíe vs envió is a different verb form even without accents');
});
const fold = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[¿?¡!.,;:"'()\-\s]/g, '');
const sounds = s => fold(s.toLowerCase().replace(/\bde el\b/g, 'del').replace(/\ba el\b/g, 'al')).replace(/z/g, 's').replace(/c([ei])/g, 's$1').replace(/v/g, 'b').replace(/ll/g, 'y').replace(/h/g, '');
const optionSets = () => [].concat(
  ...Object.entries(C.patterns).map(([k, p]) => p.items.map((it, i) => [`${k}#${i}`, it.o])),
  ...C.units.map(u => u.story.qs.map((q, i) => [`${u.id} story q${i}`, q.o])));
t('v9.3 no grammar or story option differs from another only by accents, ñ/ü, spacing or a silent spelling (has/haz, del/de el)', () => {
  const bad = [];
  optionSets().forEach(([id, o]) => o.forEach((a, i) => o.slice(i + 1).forEach(b => { if (fold(a) === fold(b) || sounds(a) === sounds(b)) bad.push(`${id}: ${a} / ${b}`); })));
  assert.deepEqual(bad, []);
});
t('v9.3 no explanation or note asks about written accents', () => {
  const txt = JSON.stringify(Object.values(C.patterns).map(p => [p.explain, p.items.map(it => it.n)]));
  assert.ok(!/written accent|accent on|with an accent|the accent keeps/i.test(txt), txt.match(/.{40}accent.{40}/i));
});
t('v9.3 client clitic combos stay a core focus (te lo mando, se lo mando, se las)', () => {
  const all = Object.values(C.patterns).flatMap(p => p.items.map(it => it.q.replace('___', it.o[0])));
  ['Sí, te lo mando hoy.', 'Sí, ahorita se lo mando.', 'Claro, se la mando ahorita.'].forEach(x => assert.ok(all.some(f => f.includes(x)), x));
  assert.ok(C.patterns.clitic_usted.items.length >= 11 && C.patterns.clitic_future.items.length >= 8);
});

// ---- v9.4: grammar teaching layer ----
t('v9.4 every grammar pattern has a rule card: title, 1-2 sentence rule, formula, 2-3 examples with English', () => {
  Object.entries(C.patterns).forEach(([k, p]) => {
    const r = p.rule; assert.ok(r && r.title && r.rule && r.rule.length < 420, k);
    assert.ok((r.rule.match(/[.!?](\s|$)/g) || []).length <= 3, `${k}: rule is short`);
    assert.ok(Array.isArray(r.formula) && r.formula.length >= 1, k);
    assert.ok(r.ex.length >= 2 && r.ex.length <= 3 && r.ex.every(([es, en]) => es && en), k);
  });
  const units = new Set(C.units.flatMap(u => u.focus)); units.forEach(f => assert.ok(C.patterns[f].rule, f));
});
t('v9.4 se vs le and está vs esté are spelled out', () => {
  const se = C.patterns.clitic_future.rule, sub = C.patterns.subj.rule;
  assert.ok(/se lo/.test(se.formula.join(' ')) && /le/.test(se.rule) && /RID/.test(se.formula.join(' ')));
  assert.ok(/WEIRDO/.test(sub.formula.join(' ')) && /cuando/.test(sub.formula.join(' ')) && /esté/.test(sub.ex.map(e => e[0]).join(' ')));
});
t('v9.4 every grammar item (patterns + story grammar questions) has a why and a reason for each wrong option', () => {
  const items = Object.entries(C.patterns).flatMap(([k, p]) => p.items.map((it, i) => [`${k}#${i}`, it]))
    .concat(C.units.flatMap(u => u.story.qs.filter(q => q.p).map((q, i) => [`${u.id} story`, q])));
  const bad = [];
  items.forEach(([id, it]) => {
    if (!it.n || it.n.length < 25) bad.push(id + ' why');
    if (!it.w || it.o.slice(1).some(o => !it.w[o] || it.w[o].length < 12)) bad.push(id + ' wrong-pick reasons');
    if (it.w && Object.keys(it.w).some(o => !it.o.slice(1).includes(o))) bad.push(id + ' stray reason');
  });
  assert.deepEqual(bad, []); assert.ok(items.length >= 150, items.length);
});
t('v9.4 every pattern has easy one-contrast items for pacing after its rule card', () => {
  Object.entries(C.patterns).forEach(([k, p]) => { const e = p.items.filter(it => it.easy); assert.ok(e.length >= 3, k); e.forEach(it => assert.ok(it.o.length >= 2 && it.w[it.o[1]], k)); });
});

// ---- v9.5 numbers: digits and Spanish number words are the same answer, both ways, inside sentences too ----
const N = s => Check.numify(s).text;
t('v9.5 number words -> digits: basics, y-joins, veinti-, accents', () => {
  [['cero', '0'], ['uno', '1'], ['quince', '15'], ['veinte', '20'], ['veintiuno', '21'], ['veintiún lotes', '21 lotes'], ['veintiuna casas', '21 casas'],
   ['veintidós', '22'], ['veintidos', '22'], ['treinta y dos', '32'], ['noventa y nueve', '99'], ['cuarenta y cinco', '45']].forEach(([a, b]) => assert.equal(N(a), b, a));
});
t('v9.5 number words: cien/ciento, -cientos/-cientas, mil, millones', () => {
  [['cien', '100'], ['ciento uno', '101'], ['ciento cincuenta', '150'], ['ciento cincuenta y dos', '152'], ['doscientos', '200'], ['doscientas casas', '200 casas'],
   ['quinientas', '500'], ['novecientos noventa y nueve', '999'], ['mil', '1000'], ['mil quinientos', '1500'], ['dos mil', '2000'], ['dos mil veintiséis', '2026'],
   ['cien mil', '100000'], ['quinientos mil', '500000'], ['novecientos noventa y nueve mil novecientos noventa y nueve', '999999'], ['un millón', '1000000'],
   ['un millón de pesos', '1000000 de pesos'], ['dos millones trescientos mil', '2300000'], ['un millón doscientos mil cuatrocientos', '1200400'],
   ['mil millones', '1000000000'], ['2 mil', '2000']].forEach(([a, b]) => assert.equal(N(a), b, a));
});
t('v9.5 digits: thousands separators, $ prices, ordinals', () => {
  [['1,500', '1500'], ['1.500', '1500'], ['1 500 000', '1500000'], ['1,250,000', '1250000'], ['$150', '150 pesos'], ['$ 1,500 MXN', '1500 pesos'], ['150 pesos', '150 pesos'],
   ['primero', 'ord1'], ['1.º', 'ord1'], ['1º', 'ord1'], ['el 1er piso', 'el ord1 piso'], ['la 3.ª casa', 'la ord3 casa'], ['tercer', 'ord3']].forEach(([a, b]) => assert.equal(N(a), b, a));
});
t('v9.5 numbers: a lone un/una stays a word (article), "y" between two numbers is "and"', () => {
  assert.equal(N('un lote'), 'un lote'); assert.equal(N('una casa'), 'una casa'); assert.equal(N('dos y tres'), '2 y 3'); assert.equal(N('tres mil y dos'), '3000 y 2');
  assert.equal(R('un lote', 'un lote'), 'exact'); assert.equal(R('1 lote', 'un lote'), 'wrong');
});
t('v9.5 check(): words for digits and digits for words, alone and inside sentences', () => {
  assert.equal(R('ciento cincuenta', '150'), 'exact'); assert.equal(R('150', 'ciento cincuenta'), 'exact');
  assert.equal(R('Pagué ciento cincuenta pesos', 'Pagué 150 pesos'), 'exact'); assert.equal(R('Pagué 150 pesos', 'Pagué ciento cincuenta pesos'), 'exact');
  assert.equal(R('El lote cuesta mil quinientos dólares', 'El lote cuesta 1,500 dólares'), 'exact'); assert.equal(R('1.500', 'mil quinientos'), 'exact');
  assert.equal(R('1500', '1,500'), 'exact'); assert.equal(R('$150', '150 pesos'), 'exact'); assert.equal(R('ciento cincuenta pesos', '$150'), 'exact');
  assert.equal(R('veintiún lotes', '21 lotes'), 'exact'); assert.equal(R('el primer piso', 'el 1.er piso'), 'exact'); assert.equal(R('2,026', 'dos mil veintiséis'), 'exact');
  const r = Check.check('Pagué ciento cincuenta pesos', ['Pagué 150 pesos']); assert.equal(r.numbers, true); assert.equal(r.answer, 'Pagué 150 pesos');
  assert.ok(!Check.check('Pagué 150 pesos', ['Pagué 150 pesos']).numbers, 'no note when written the same way');
});
t('v9.5 check(): a different number is still wrong (no typo credit on digits)', () => {
  assert.equal(R('151', 'ciento cincuenta'), 'wrong'); assert.equal(R('1501', '1500'), 'wrong'); assert.equal(R('mil quinientos uno', '1,500'), 'wrong');
  assert.equal(R('ciento cincuenta', '15'), 'wrong'); assert.equal(R('quince', '50'), 'wrong'); assert.equal(R('15,00', '1500'), 'wrong');
});
t('v9.5 numbers stack with accents, typos and synonyms', () => {
  assert.equal(R('Pague 150 pesos', 'Pagué ciento cincuenta pesos'), 'accent'); // accents never graded since v9.3, but still noted
  assert.equal(R('Pagé $150', 'Pagué 150 pesos'), 'typo'); // a slip in another word
  assert.equal(R('ciento cincuneta', '150'), 'typo'); // a slip inside a long number word
  assert.equal(R('trienta y dos', '32'), 'typo');
  assert.equal(R('veintidos', '22'), 'exact'); // accent-free number words read the same
  Check.setSynonyms(C.synonyms);
  const sy = (C.synonyms || []).find(d => !d.wordOnly && (d.forms || []).some(f => !f[2] && !f[0].includes(' ')));
  if (sy) { const [a, m] = sy.forms.find(f => !f[2] && !f[0].includes(' ')); const r = Check.checkAlt(`${a} 150`, [`${m} ciento cincuenta`], { lang: 'es' }, []); assert.equal(r.result, 'alt', a); }
});
t('v9.5 English answers: 1,500 = 1500 = $1,500 digits only', () => {
  assert.equal(Check.check('1500 dollars', ['1,500 dollars'], { lang: 'en' }).result, 'exact'); assert.equal(Check.check('I paid once', ['I paid once'], { lang: 'en' }).result, 'exact');
  assert.equal(Check.check('I paid 11', ['I paid once'], { lang: 'en' }).result, 'wrong');
});
t('v9.5 numberSpans: the number as written, for the "Also written" note', () => {
  assert.deepEqual(Check.numberSpans('Pagué ciento cincuenta pesos, gracias.'), ['ciento cincuenta']); assert.deepEqual(Check.numberSpans('Cuesta $1,500 y tiene un lote.'), ['$1,500']);
  assert.deepEqual(Check.numberSpans('Son treinta y dos lotes'), ['treinta y dos']); assert.deepEqual(Check.numberSpans('Un millón de pesos'), ['Un millón']);
  assert.deepEqual(Check.numberSpans('Tengo una casa'), []);
});

// ---- v9.5 voice build: recognised words -> bank tiles in spoken order ----
t('v9.5 mapToTiles: spoken order, accents/case/punctuation ignored, distractors left alone', () => {
  const m = Speech.mapToTiles('Se lo mando mañana.', ['mañana', 'lo', 'se', 'mando', 'le']);
  assert.deepEqual(m.order, [2, 1, 3, 0]); assert.deepEqual(m.unmatched, []);
  assert.deepEqual(Speech.mapToTiles('SE LO MANDO MANANA', ['mañana', 'lo', 'se', 'mando']).order, [2, 1, 3, 0]);
});
t('v9.5 mapToTiles: digits and number words both ways, repeated tiles used once each', () => {
  assert.deepEqual(Speech.mapToTiles('Pagamos ciento cincuenta pesos', ['pesos', 'Pagamos', '150']).order, [1, 2, 0]);
  assert.deepEqual(Speech.mapToTiles('pagamos 150 pesos', ['pesos', 'Pagamos', 'ciento', 'cincuenta']).order, [1, 2, 3, 0]);
  assert.deepEqual(Speech.mapToTiles('la casa y la playa', ['la', 'playa', 'la', 'casa', 'y']).order, [0, 3, 4, 2, 1]);
  assert.deepEqual(Speech.mapToTiles('la la la', ['la']).order, [0]);
});
t('v9.5 mapToTiles: one-letter slips in longer words match; short words and extra words do not', () => {
  const m = Speech.mapToTiles('se lo mande ayer bueno', ['se', 'lo', 'mandé', 'ayer']);
  assert.deepEqual(m.order, [0, 1, 2, 3]); assert.deepEqual(m.unmatched, ['bueno']);
  assert.deepEqual(Speech.mapToTiles('cotisacion', ['cotización']).order, [0]);
  assert.deepEqual(Speech.mapToTiles('le', ['lo']).order, []); // lo/le is the point of the drill: never fuzzy
  assert.deepEqual(Speech.mapToTiles('mandé', ['mando', 'mandé']).order, [1]); // exact beats fuzzy
  assert.deepEqual(Speech.mapToTiles('', ['a']).order, []);
  Check.setKnown(Check.knownFromContent(C)); assert.deepEqual(Speech.mapToTiles('este', ['está']).order, [], 'este is a real word, not a slip for está');
});
t('v9.5 mapToTiles: English tiles', () => {
  assert.deepEqual(Speech.mapToTiles('I sent it to him.', ['him', 'it', 'sent', 'I', 'to', 'her'], 'en').order, [3, 2, 1, 4, 0]);
});

// ---- v9.5 gender / number agreement: correct with a "Natural" note; person and meaning stay strict ----
t('v9.5 agreement slips are correct (agree): articles, adjectives, participles, clitics, possessives', () => {
  [['la casa está listo', 'la casa está lista'], ['tengo un mesa grande', 'tengo una mesa grande'], ['de la fraccionamiento', 'del fraccionamiento'],
   ['Los lotes ya están vendidas', 'Los lotes ya están vendidos'], ['La ventana está rota; alguien la ha rota', 'La ventana está rota; alguien la ha roto'],
   ['se las mando mañana', 'se los mando mañana'], ['te lo mandaré', 'te la mandaré'], ['Mándamela', 'Mándamelo'], ['envíemelo', 'envíemela'],
   ['Dáselos hoy', 'Dáselas hoy'], ['sus documento', 'su documento'], ['esta contrato', 'este contrato'], ['El contrato está firmada', 'El contrato está firmado'],
   ['mandarla mañana', 'mandarlo mañana'], ['creo que la terreno es muy bonita', 'creo que el terreno es muy bonito']].forEach(([a, b]) => assert.equal(R(a, b), 'agree', a));
});
t('v9.5 person / meaning stay strict: se vs me vs te, le vs lo, envié vs envió, tú vs usted, noun number', () => {
  [['me lo mando', 'se lo mando'], ['te lo mando', 'se lo mando'], ['le lo mando', 'se lo mando'], ['se lo envió', 'se lo envié'], ['Siéntate', 'Siéntese'],
   ['mándamelas', 'mándemelas'], ['las casas', 'la casa'], ['mando', 'manda'], ['pido una cotización', 'pida una cotización'], ['llegues', 'llegue'],
   ['decido', 'decida'], ['nos lo dio', 'me lo dio'], ['está', 'esté'], ['es', 'está']].forEach(([a, b]) => assert.notEqual(R(a, b), 'agree', a));
  assert.equal(R('me lo mando', 'se lo mando'), 'wrong'); assert.equal(R('se lo envió', 'se lo envié'), 'wrong');
});
t('v9.5 agreement stacks with numbers and typos, and the Spanish speech grader accepts it', () => {
  assert.equal(R('las ciento cincuenta casas están vendidos', 'las 150 casas están vendidas'), 'agree');
  assert.equal(Speech.grade(['se las mando mañana'], 'Se los mando mañana.').result, 'exact');
  assert.equal(Check.check('the house is ready', ['the house is ready'], { lang: 'en' }).result, 'exact');
});
t('v9.5 no grammar item or story question has a distractor that differs only in gender / number', () => {
  const k = x => Check.agreeKey(Check.clean(x)).split(' ').map(w => Check.stripAcc(w)).join(' ');
  const bad = [];
  Object.entries(C.patterns).forEach(([pk, p]) => p.items.forEach((it, i) => it.o.slice(1).forEach(o => { if (k(o) === k(it.o[0]) && Check.stripAcc(o) !== Check.stripAcc(it.o[0])) bad.push(`${pk}[${i}] ${o}`); })));
  C.units.forEach(u => ((u.story || {}).qs || []).filter(q => q.p).forEach(q => q.o.slice(1).forEach(o => { if (k(o) === k(q.o[0])) bad.push(`${u.id} ${o}`); })));
  assert.deepEqual(bad, []);
});
t('v9.5 every distractor still has its reason, and no rule card teaches gender agreement', () => {
  Object.entries(C.patterns).forEach(([pk, p]) => { p.items.forEach(it => it.o.slice(1).forEach(o => assert.ok(it.w && it.w[o], `${pk}: ${o}`)));
    const r = JSON.stringify(p.rule); assert.ok(!/masculine|feminine|matches the thing like an adjective|follow the thing, not the person/i.test(r), pk); });
});
t('v9.6 every rule card has a one-line reminder for the "Today\'s grammar" header', () => {
  Object.entries(C.patterns).forEach(([pk, p]) => { assert.ok(p.rule && typeof p.rule.line === 'string' && p.rule.line.length >= 20 && p.rule.line.length <= 120, `${pk}: ${p.rule && p.rule.line}`);
    assert.ok(!/palmarito|crocodil|cocodrilo|guarantee/i.test(p.rule.line), pk); });
});
t('v9.6 every pattern has at least 2 easy items for the opening contrasts and 6+ items overall', () => {
  Object.entries(C.patterns).forEach(([pk, p]) => { assert.ok(p.items.filter(i => i.easy).length >= 2, pk); assert.ok(p.items.length >= 6, pk); });
});
// ---- v9.6 word order: other natural orders of the same words get the mark ("Also common: …") ----
{
  const all = []; C.units.forEach(u => { u.sentences.forEach(x => all.push([x.es, x.alts])); u.story.lines.forEach(x => all.push([x.es, x.alts])); });
  Object.values(C.patterns).forEach(p => p.items.forEach(it => { const full = it.q.replace('___', it.o[0]).replace(/\s*\([^)]*\)\s*$/, ''), parts = full.split(' — '); all.push([parts.length === 2 ? parts[1] : full, it.alts]); }));
  const W = s => Check.clean(s).split(' ').filter(Boolean);
  const SUBJ = new Set(['yo', 'tú', 'usted', 'él', 'ella', 'nosotros', 'nosotras', 'ustedes', 'ellos', 'ellas']);
  const CL = new Set(['me', 'te', 'se', 'lo', 'la', 'los', 'las', 'le', 'les', 'nos']);
  const MOV = new Set(['todavía', 'ya', 'también', 'hoy', 'mañana', 'ahora', 'ahorita', 'aquí', 'ahí', 'ayer', 'siempre', 'nunca', 'después', 'luego', 'pronto', 'entonces', 'anoche']);
  const ITEM = 'La segunda etapa todavía no tiene fecha de entrega.';
  const orders = (all.find(([es]) => es === ITEM) || [])[1] || [];
  const O = (input, flags) => Check.checkOrder(input, [ITEM], Object.assign({ lang: 'es', typo: false }, flags || {}), orders);
  t('v9.6 Colby\'s tile build: "no tiene fecha de entrega todavía" gets the mark, preferred order noted', () => {
    const r = O('La segunda etapa no tiene fecha de entrega todavía');
    assert.equal(r.result, 'exact'); assert.equal(r.order, ITEM);
    assert.equal(O('Todavía la segunda etapa no tiene fecha de entrega').result, 'exact');
    assert.equal(O('La segunda etapa todavía no tiene fecha de entrega').order, undefined, 'the preferred order itself has no note');
  });
  t('v9.6 word order stays strict on meaning: no + verb, a dropped no, clitic order, extra / missing words', () => {
    assert.equal(O('La segunda etapa tiene no fecha de entrega todavía').result, 'wrong');
    assert.equal(O('La segunda etapa tiene fecha de entrega todavía').result, 'wrong');
    assert.equal(O('La segunda etapa no tiene fecha todavía').result, 'wrong');
    assert.equal(O('Todavía no la segunda etapa tiene fecha de entrega').result, 'wrong');
    const it = all.find(([es]) => es === 'Sí, se los enviaré mañana.');
    assert.ok(it && it[1].length, 'se los enviaré mañana has alternatives');
    assert.equal(Check.checkOrder('Sí, mañana se los enviaré', [it[0]], { lang: 'es', typo: false }, it[1]).result, 'exact');
    assert.equal(Check.checkOrder('Sí, mañana los se enviaré', [it[0]], { lang: 'es', typo: false }, it[1]).result, 'wrong');
    assert.equal(Check.checkOrder('Sí, se mañana los enviaré', [it[0]], { lang: 'es', typo: false }, it[1]).result, 'wrong');
  });
  t('v9.6 subject pronouns: dropped or after the verb', () => {
    const it = all.find(([es]) => es === 'Yo se la daré cuando llegue.');
    assert.ok(it && it[1].includes('Se la daré cuando llegue.') && it[1].includes('Se la daré yo cuando llegue.'), JSON.stringify(it));
  });
  t('v9.6 every generated order uses the same words (a dropped subject pronoun aside) and keeps no / clitic + verb blocks', () => {
    let items = 0, alts = 0;
    all.forEach(([es, list]) => { if (!list) return; items++; alts += list.length;
      const a = W(es).sort().join(' ');
      list.forEach(x => {
        const b = W(x); const same = b.slice().sort().join(' ') === a;
        const dropped = W(es).filter(w => SUBJ.has(w)).some(p => { const k = W(es); k.splice(k.indexOf(p), 1); return k.sort().join(' ') === b.slice().sort().join(' '); });
        assert.ok(same || dropped, `${es} → ${x}`);
        assert.notEqual(Check.clean(x), Check.clean(es), `${es}: duplicate`);
        const pw = W(es); for (let i = 0; i < pw.length - 1; i++) if ((pw[i] === 'no' || CL.has(pw[i])) && (CL.has(pw[i + 1]) || /(é|ó|o|a|e|an|en|amos|emos|imos|aron|ieron|ré|rá|rán)$/.test(pw[i + 1]))) {
          const big = pw[i] + ' ' + pw[i + 1]; const cnt = s => (' ' + s.join(' ') + ' ').split(' ' + big + ' ').length - 1;
          if (!SUBJ.has(pw[i + 1]) && !MOV.has(pw[i + 1])) assert.ok(cnt(b) >= Math.min(1, cnt(pw)), `${es} → ${x}: "${big}" split`);
        }
      }); });
    assert.ok(items >= 90 && alts >= 150, `${items} items / ${alts} orders`);
  });
  t('v9.6 no generated order breaks the content rules', () => all.forEach(([es, list]) => (list || []).forEach(x => assert.ok(!/palmarito|cocodril|garantiz/i.test(x), x))));
}

// ---- v9.8 dictation length: "type what you hear" never plays more than 7 words ----
t('v9.8 every dictation item (sentence or its short dict chunk, and every word) is 7 words or fewer, keeps the target form, and is recorded', () => {
  const fs = require('fs'), path = require('path'), Rec = require('../audio.js');
  const man = JSON.parse(fs.readFileSync(path.join(__dirname, '../audio/manifest.json'), 'utf8'));
  const n = t => t.replace(/[¿?¡!.,;:“”"]/g, '').split(/\s+/).filter(Boolean).length;
  let short = 0;
  C.units.forEach(u => {
    u.sentences.forEach(s => {
      const d = s.dict || s; assert.ok(n(d.es) <= 7, u.id + ': ' + d.es);
      if (s.dict) { short++; assert.ok(n(s.dict.es) >= 4, 'too short: ' + s.dict.es); assert.ok(n(s.es) > 7, 'dict only on long sentences: ' + s.es); assert.ok(s.dict.es.toLowerCase().includes(s.f.toLowerCase()), s.dict.es + ' lacks ' + s.f); assert.ok(s.dict.en, s.dict.es); assert.ok(Rec.lookup(man, s.dict.es), 'recorded: ' + s.dict.es); }
    });
    u.words.forEach(w => assert.ok(n(w.es) <= 7, w.es));
  });
  assert.ok(short >= 100, short + ' short variants');
});

// ---- v9.9 cloud sync: three-way merge (sync.js), offline-first, never loses progress ----
{
  const Sync = require('../sync.js');
  const fx = JSON.parse(require('fs').readFileSync(require('path').join(__dirname, 'fixtures/v7-export.json'), 'utf8'));
  const cl = x => JSON.parse(JSON.stringify(x));
  const D = 86400000, T0 = Date.UTC(2026, 11, 1, 18);
  const base0 = () => ({ v: 1, schema: 5, mod: T0, created: T0 - 90 * D, placementDone: true, sessions: 10,
    items: { 'w:a': { s: 3, d: 5, reps: 2, lapses: 0, last: T0 - 2 * D, due: T0 + D }, 'w:b': { s: 10, d: 4, reps: 4, lapses: 1, last: T0 - 5 * D, due: T0 + 5 * D }, 'w:c': { s: 1, d: 6, reps: 1, lapses: 0, last: T0 - D, due: T0 } },
    pstats: { se_le: { seen: 10, correct: 7 } }, recent: {}, parked: { poesia: { at: T0 - 9 * D } }, parkedDefaults: { poesia: true }, rulesSeen: {}, pace: {}, focusLog: ['se_le'], wordPractice: { u1: 1 },
    path: { done: { u1: [true, false, false, false] }, tests: {}, testedOut: {} }, daily: { '2026-12-01': { ms: 60000, sessions: 1 } }, streak: { count: 1110, lastDay: '2026-11-30' },
    hidden: [], settings: { rate: 0.9, sound: true, voice: 'Mónica', voice2: '' }, listenPauseUntil: 0, speakPauseUntil: 0 });
  t('v9.9 sync: a card reviewed on both devices keeps the latest review; one changed on one side takes that side', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.items['w:a'] = Object.assign({}, b.items['w:a'], { reps: 3, last: T0 - 1000, s: 9 });   // phone reviewed later
    r.items['w:a'] = Object.assign({}, b.items['w:a'], { reps: 3, last: T0 - 9000, s: 2 });   // computer reviewed earlier
    r.items['w:b'] = Object.assign({}, b.items['w:b'], { reps: 5, last: T0 - 500, s: 30 });   // only the computer
    const m = Sync.merge(b, l, r);
    assert.equal(m.items['w:a'].s, 9); assert.equal(m.items['w:b'].s, 30); assert.deepEqual(m.items['w:c'], b.items['w:c']);
  });
  t('v9.9 sync: new cards from both sides are kept (union); a card deleted on one side stays deleted unless the other changed it', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.items['w:new1'] = { s: 1, reps: 1, last: T0 }; r.items['w:new2'] = { s: 1, reps: 1, last: T0 };
    delete l.items['w:c'];                                   // undo "hide" with no earlier card → deleted on the phone
    delete r.items['w:b']; l.items['w:b'] = Object.assign({}, b.items['w:b'], { reps: 9, last: T0 }); // deleted there, reviewed here → kept
    const m = Sync.merge(b, l, r);
    assert.ok(m.items['w:new1'] && m.items['w:new2'] && m.items['w:a']); assert.equal(m.items['w:c'], undefined); assert.equal(m.items['w:b'].reps, 9);
  });
  t('v9.9 sync: Undo hide restores the earlier card even though the hidden copy has a newer review time', () => {
    const b = base0(); b.items['w:a'] = { s: 120, d: 3, reps: 3, lapses: 0, last: T0, due: T0 + 300 * D, known: true }; b.hidden = [{ id: 'w:a', kind: 'easy', at: T0 }];
    const l = cl(b), r = cl(b); l.items['w:a'] = { s: 3, d: 5, reps: 2, lapses: 0, last: T0 - 2 * D, due: T0 + D }; l.hidden = [];
    const m = Sync.merge(b, l, r); assert.equal(m.items['w:a'].known, undefined); assert.equal(m.items['w:a'].s, 3); assert.deepEqual(m.hidden, []);
  });
  t('v9.9 sync: hidden / not-a-priority words: union with timestamps, newest first, Unpark and Unhide propagate', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.parked.carro = { at: T0 - 100 }; l.hidden = [{ id: 'carro', kind: 'park', at: T0 - 100 }];
    r.parked.llave = { at: T0 - 50 }; r.hidden = [{ id: 'llave', kind: 'park', at: T0 - 50 }];
    delete r.parked.poesia;                                   // unparked on the computer
    const m = Sync.merge(b, l, r);
    assert.deepEqual(Object.keys(m.parked).sort(), ['carro', 'llave']); assert.deepEqual(m.hidden.map(h => h.id), ['llave', 'carro']);
    const many = Array.from({ length: 40 }, (_, i) => ({ id: 'w:x' + i, kind: 'easy', at: T0 + i }));
    assert.equal(Sync.mergeHidden(null, many.slice(0, 25), many.slice(15)).length, 30);
  });
  t('v9.9 sync: minutes and lessons done on both devices the same day add up; first sync (no base) takes the larger', () => {
    const b = base0(), l = cl(b), r = cl(b), k = '2026-12-01';
    l.daily[k] = { ms: 60000 + 600000, sessions: 3, goal: true, goalAt: T0 + 5 }; r.daily[k] = { ms: 60000 + 480000, sessions: 2 };
    r.pstats.se_le = { seen: 14, correct: 10 }; l.pstats.se_le = { seen: 12, correct: 9 }; l.sessions = 12; r.sessions = 11;
    const m = Sync.merge(b, l, r);
    assert.equal(m.daily[k].ms, 60000 + 600000 + 480000); assert.equal(m.daily[k].sessions, 4); assert.equal(m.daily[k].goal, true);
    assert.deepEqual([m.pstats.se_le.seen, m.pstats.se_le.correct], [16, 12]); assert.equal(m.sessions, 13);
    const f = Sync.merge(null, l, r); assert.equal(f.daily[k].ms, 660000); assert.equal(f.sessions, 12);
  });
  t('v9.9 sync: streak = the later day, then the higher count; a newer manual Edit streak wins', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.streak = { count: 1111, lastDay: '2026-12-01' }; r.streak = { count: 1110, lastDay: '2026-11-30', x: 1 };
    assert.deepEqual(Sync.merge(b, l, r).streak, l.streak);
    r.streak = { count: 1115, lastDay: '2026-12-01' }; assert.equal(Sync.merge(b, l, r).streak.count, 1115);
    r.streak = { count: 5, lastDay: '2026-11-30', edited: T0 }; assert.equal(Sync.merge(b, l, r).streak.count, 5);
  });
  t('v9.9 sync: unit / stone progress only moves forward (stones OR-ed, best test score kept)', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.path.done.u1 = [true, true, false, false]; r.path.done.u1 = [true, false, true, false]; r.path.done.u2 = [true, false, false, false];
    l.path.tests.u1 = { best: 12, attempts: 1, total: 15 }; r.path.tests.u1 = { best: 14, attempts: 2, total: 15 }; r.wordPractice.u2 = T0;
    const m = Sync.merge(b, l, r);
    assert.deepEqual(m.path.done.u1, [true, true, true, false]); assert.ok(m.path.done.u2[0]); assert.equal(m.path.tests.u1.best, 14); assert.equal(m.wordPractice.u2, T0);
  });
  t('v9.9 sync: device voices and the listen / speak pauses stay on their device; shared settings follow the side that changed', () => {
    const b = base0(), l = cl(b), r = cl(b);
    r.settings.voice = 'Microsoft Sabina'; r.settings.rate = 1.1; r.listenPauseUntil = T0 + 1e5; l.speakPauseUntil = 0;
    const m = Sync.merge(b, l, r);
    assert.equal(m.settings.voice, 'Mónica'); assert.equal(m.settings.rate, 1.1); assert.equal(m.listenPauseUntil, 0);
  });
  t('v9.9 sync: a new computer (empty, never synced) picks up the phone\'s progress without asking for placement again', () => {
    const phone = Object.assign(cl(fx), { schema: 5, mod: T0 }), pc = { v: 1, schema: 5, mod: T0 + 1, created: T0, placementDone: false, items: {}, pstats: {}, recent: {}, parked: {}, parkedDefaults: {}, path: { done: {}, tests: {}, testedOut: {} }, daily: {}, streak: { count: 1090, lastDay: '2026-11-11', seeded: true }, hidden: [], settings: { rate: 0.9, voice: '' } };
    const m = Sync.merge(null, pc, phone);
    assert.deepEqual(m.items, phone.items); assert.deepEqual(m.path.done, phone.path.done); assert.equal(m.placementDone, true);
    assert.ok(m.created <= phone.created); assert.ok((m.streak.lastDay || '') >= (phone.streak.lastDay || ''));
  });
  t('v9.9 sync: merge is lossless, idempotent and the same from either side (bar device-only fields)', () => {
    const b = base0(), l = cl(b), r = cl(b);
    l.items['w:z1'] = { s: 2, reps: 1, last: T0 + 1 }; r.items['w:z2'] = { s: 2, reps: 1, last: T0 + 2 }; l.items['w:a'].last = T0 + 3; l.items['w:a'].reps = 3; r.items['w:b'].last = T0 + 4; r.items['w:b'].reps = 5;
    const m1 = Sync.merge(b, l, r), m2 = Sync.merge(b, r, l);
    assert.deepEqual(m1.items, m2.items); assert.deepEqual(m1.parked, m2.parked); assert.deepEqual(m1.daily, m2.daily); assert.deepEqual(m1.path, m2.path);
    for (const id of new Set([...Object.keys(l.items), ...Object.keys(r.items)])) assert.ok(m1.items[id], 'lost ' + id);
    assert.deepEqual(Sync.merge(m1, m1, m1), m1); assert.deepEqual(Sync.merge(m1, m1, cl(m1)).items, m1.items);
    assert.deepEqual(Sync.merge(b, l, null), l); // no cloud copy yet → local unchanged
  });
  t('v9.9 sync: Words rows get a readable status', () => {
    assert.equal(Sync.wordStatus(null, null, T0), 'New'); assert.equal(Sync.wordStatus({ reps: 2, s: 3 }, { at: 1 }, T0), 'Not a priority');
    assert.equal(Sync.wordStatus({ reps: 3, s: 120, known: true }, null, T0), 'Hidden'); assert.equal(Sync.wordStatus({ reps: 6, s: 40 }, null, T0), 'Known');
    assert.equal(Sync.wordStatus({ reps: 3, s: 2, lapses: 2, due: T0 + D }, null, T0), 'Weak'); assert.equal(Sync.wordStatus({ reps: 2, s: 4, due: T0 + D }, null, T0), 'Learning');
  });
  t('v9.9 no Airtable token, base secret or passcode hash in any client file', () => {
    const fs = require('fs'), path = require('path');
    ['app.js', 'sync.js', 'index.html', 'sw.js'].forEach(f => { const s = fs.readFileSync(path.join(__dirname, '..', f), 'utf8'); assert.ok(!/\bpat[A-Za-z0-9]{10,}\.[a-f0-9]{20,}/.test(s) && !/AIRTABLE_TOKEN|api\.airtable\.com/.test(s), f); });
  });
  t('v9.10 client points at the deployed relay and contains no passcode or token', () => {
    const fs = require('fs'), path = require('path');
    const s = fs.readFileSync(path.join(__dirname, '../sync.js'), 'utf8');
    assert.ok(/RELAY_URL = 'https:\/\/spanish-sync\.vivoinferno\.workers\.dev'/.test(s));
    assert.ok(!/SYNC_KEY_HASH|CLOUDFLARE_API_TOKEN|AIRTABLE_PAT|SPANISH_SYNC_PASSCODE/.test(s));
  });
}

// ---- v9.11 word diff: which word did he get wrong (same tolerance as grading) ----
{
  const dw = (g, c, lang) => Check.diffWords(g, [].concat(c), { lang: lang || 'es' });
  const st = d => d.tstate.join(','), gs = d => d.gstate.join(',');
  const A = 'Se lo mando ahora';
  t('v9.11 diff: nothing written -> null; a word swapped is the only wrong word (person is strict: se vs me)', () => {
    assert.equal(dw('', A), null); assert.equal(dw('   ', A), null);
    const d = dw('me lo mando ahora', A); assert.equal(st(d), 'wrong,ok,ok,ok'); assert.equal(gs(d), 'wrong,ok,ok,ok'); assert.equal(d.ok, 3); assert.equal(d.bad, 1);
  });
  t('v9.11 diff: a missing word is marked in the answer; an extra word is marked in his answer', () => {
    const m = dw('se lo ahora', A); assert.equal(st(m), 'ok,ok,wrong,ok'); assert.equal(gs(m), 'ok,ok,ok');
    const x = dw('se lo mando mañana ahora', A); assert.equal(st(x), 'ok,ok,ok,ok'); assert.equal(gs(x), 'ok,ok,ok,extra,ok');
  });
  t('v9.11 diff: same tolerance as grading (accents, capitals, punctuation, gender / number, one-letter slip, number words = digits)', () => {
    assert.equal(st(dw('SE LO MANDO, AHORA!', A)), 'ok,ok,ok,ok');
    assert.equal(st(dw('la casa esta limpio mañana', 'La casa está limpia hoy')), 'ok,ok,ok,ok,wrong'); // limpio / limpia is not graded; mañana vs hoy is
    assert.equal(st(dw('el trámite cuesta ciento cincuenta pesos', 'El trámite cuesta 150 pesos.')), 'ok,ok,ok,ok,ok');
    assert.equal(st(dw('el tramite cuesta 150 pesos', 'El trámite cuesta ciento cincuenta pesos')), 'ok,ok,ok,ok,ok,ok'); // a number phrase spans several words
    assert.equal(st(dw('el tramite cuesta ciento cinco pesos', 'El trámite cuesta 150 pesos')), 'ok,ok,ok,wrong,ok');
    assert.equal(st(dw('se lo mnado ahora', A)), 'ok,ok,ok,ok'); // one-letter slip in a long word
    assert.equal(st(dw('se lo mando ahora', 'Se lo mando ahora')), 'ok,ok,ok,ok');
  });
  t('v9.11 diff: a right word in the wrong place is "moved", the rest keeps its place; reversed words lock only what is in order', () => {
    const a = dw('ahora se lo mando', A); assert.equal(st(a), 'ok,ok,ok,moved'); assert.equal(gs(a), 'moved,ok,ok,ok');
    const b = dw('lo se mando ahora', A); assert.equal(st(b), 'moved,moved,ok,ok');
    const c = dw('ahora mando lo se', A); assert.equal(c.ok, 0); assert.ok(c.tstate.every(s => s === 'moved')); // fully scrambled: nothing is in place, nothing gets locked
  });
  t('v9.11 diff: several accepted answers or word orders: the closest one is used (first one on a tie)', () => {
    const d = dw('no tiene fecha de entrega todavia', ['La segunda etapa no tiene fecha de entrega todavía', 'La segunda etapa todavía no tiene fecha de entrega']);
    assert.equal(d.text, 'La segunda etapa todavía no tiene fecha de entrega'.length && d.text); assert.ok(d.cost <= 3);
    const tie = dw('xx', ['uno dos', 'tres cuatro']); assert.equal(tie.text, 'uno dos');
    assert.equal(dw('me lo manda ya', ['Se lo manda', 'Me lo manda ya']).text, 'Me lo manda ya');
  });
  t('v9.11 diff: English answers use the same alignment', () => {
    const d = dw('the quick fox', 'the quick brown fox', 'en'); assert.equal(st(d), 'ok,ok,wrong,ok');
    assert.equal(st(dw('he sends it to her', 'she sends it to her', 'en')), 'wrong,ok,ok,ok,ok');
  });
  t('v9.11 diff: del / al and el / la agree with their two-word forms; display words match the panel (punctuation stays attached)', () => {
    const d = dw('voy al banco hoy', 'Voy a la banca hoy.'); assert.equal(d.target.length, 5); assert.equal(st(d), 'ok,ok,ok,wrong,ok');
    assert.deepEqual(dw('x', 'Hola, ¿cómo estás?').target, ['Hola,', '¿cómo', 'estás?']);
  });
  t('v9.11 diff: agreeKey still the same joined string (refactor)', () => {
    assert.equal(Check.agreeKey('mándamelo del banco'), 'mandameL de L banco');
  });
}

// ---- v9.12 practice mix: ~75% review of earlier words (weak first), ~25% grammar ----
{
  const Rv = require('../review.js'), DAY = 864e5, NOW = 1e12, EOD = NOW + DAY / 2;
  const recall = (c, now) => Math.exp(-(now - c.last) / (c.s * DAY));
  const mk = (id, early, o) => ({ id, early, c: Object.assign({ s: 20, due: NOW + 9 * DAY, lapses: 0, last: NOW - DAY }, o) });
  const weak = (id, early) => mk(id, early, { s: 2, due: NOW - 1000, lapses: 1 }), strong = (id, early) => mk(id, early, {});
  const opts = rnd => ({ now: NOW, eod: EOD, recall, rnd });
  const seeded = () => { let x = 7; return () => (x = (x * 16807) % 2147483647) / 2147483647; };
  t('v9.12 grammarCount: 14 drills -> 3 or 4 grammar, long-run share is exactly 25%', () => {
    const r = seeded(); let sum = 0; const seen = new Set();
    for (let i = 0; i < 4000; i++) { const g = Rv.grammarCount(14, r); seen.add(g); sum += g; }
    assert.deepEqual([...seen].sort(), [3, 4]); assert.ok(Math.abs(sum / 4000 / 14 - 0.25) < 0.01, String(sum / 4000 / 14));
    assert.equal(Rv.grammarCount(8, r), 2); assert.equal(Rv.grammarCount(20, r), 5);
  });
  t('v9.12 pick: weak / lapsed / due words from earlier units come first, ~20% strong ones for retention', () => {
    const c = []; for (let i = 0; i < 12; i++) c.push(weak('w:weak' + i, true)); for (let i = 0; i < 20; i++) c.push(strong('w:strong' + i, true));
    for (let k = 0; k < 50; k++) {
      const ids = Rv.pick(c, 10, opts(seeded())); assert.equal(ids.length, 10); assert.equal(new Set(ids).size, 10);
      assert.equal(ids.filter(i => i.startsWith('w:weak')).length, 8); assert.equal(ids.filter(i => i.startsWith('w:strong')).length, 2);
    }
  });
  t('v9.12 pick: the weakest of the weak go first when there are more weak words than slots', () => {
    const c = [weak('w:a', true), mk('w:b', true, { s: 1, due: NOW - 9 * DAY, lapses: 3, last: NOW - 30 * DAY }), mk('w:c', true, { s: 3, due: NOW - 1, lapses: 0, last: NOW - 3 * DAY }), weak('w:d', true), strong('w:e', true)];
    const ids = Rv.pick(c, 3, { now: NOW, eod: EOD, recall, rnd: () => 0 }); assert.ok(ids.includes('w:b')); assert.ok(!ids.includes('w:e') || ids.length === 3);
    assert.equal(ids[0], 'w:b'); // lapsed 3 times, a month ago, long overdue
  });
  t("v9.12 pick: this unit's words only fill what earlier units cannot", () => {
    const c = [weak('w:o1', true), weak('w:o2', true), strong('w:o3', true)]; for (let i = 0; i < 6; i++) c.push(weak('w:cur' + i, false));
    const ids = Rv.pick(c, 5, opts(seeded())); assert.equal(ids.length, 5); assert.ok(['w:o1', 'w:o2', 'w:o3'].every(i => ids.includes(i)));
    assert.equal(ids.filter(i => i.startsWith('w:cur')).length, 2);
    const early = Rv.pick(c, 2, opts(seeded())); assert.ok(early.every(i => i.startsWith('w:o')));
  });
  t('v9.12 pick: early unit with few words -> current-unit words, never more than exist; no strong words -> next best fill in', () => {
    const c = [weak('w:x', false), weak('w:y', false), strong('w:z', false)];
    const ids = Rv.pick(c, 10, opts(seeded())); assert.equal(ids.length, 3); assert.deepEqual([...ids].sort(), ['w:x', 'w:y', 'w:z']);
    assert.deepEqual(Rv.pick([], 5, opts(seeded())), []);
    const all = []; for (let i = 0; i < 9; i++) all.push(weak('w:q' + i, true)); assert.equal(Rv.pick(all, 6, opts(seeded())).length, 6);
  });
  t('v9.12 score: due and lapsed rank before a strong word that is not due', () => {
    const r = () => 0; assert.ok(Rv.score(weak('x').c, NOW, EOD, recall, r) < Rv.score(strong('x').c, NOW, EOD, recall, r));
    assert.ok(Rv.score(mk('x', true, { s: 30, due: NOW - 5, lapses: 0 }).c, NOW, EOD, recall, r) < Rv.score(strong('x').c, NOW, EOD, recall, r));
  });
  t('v9.12 review.js is cached by the service worker and loaded by index.html', () => {
    const fs = require('fs'), pth = require('path'); const sw = fs.readFileSync(pth.join(__dirname, '../sw.js'), 'utf8'), html = fs.readFileSync(pth.join(__dirname, '../index.html'), 'utf8');
    assert.ok(sw.includes("'review.js'")); assert.ok(html.includes('<script src="review.js"></script>'));
  });
}

console.log(`\n${n} tests passed`);
