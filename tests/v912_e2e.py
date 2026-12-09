"""v9.12 Practice = keep old vocabulary strong. About 75% of a Practice session (3rd stone) strengthens words from EARLIER units
(weak / lapsed / due first by FSRS state, ~20% strong ones for retention, mixed formats), about 25% is grammar on ONE pattern
(rule card / header first). Fixed drill count, cycle-to-back on a miss, 4-7 word dictation, parked / hidden / "too easy" words
never used. Early units fall back to current-unit words. Review sessions: ~25% grammar when few words are due. Lossless v9.11 -> v9.12.
Screenshots (WebKit iPhone 15): screens/v912-practice-start.png (rule card), screens/v912-practice-review.png (a review drill)."""
import asyncio, json, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
v96 = open(os.path.join(HERE, 'v96_e2e.py')).read()
exec(v96[v96.index('async def answer'):v96.index('async def main():')])

SETUP = """(() => { const S = __app.state, C = __app.content, now = Date.now(), DAY = 864e5, U = %s;
  const L = C.sections.find(s => s.units && s.units.includes(U)).units, k = L.indexOf(U), earlier = L.slice(0, k).map(id => C.units.find(u => u.id === id)), cur = C.units.find(u => u.id === U);
  S.items = {}; S.parked = {}; S.hidden = []; S.pstats = {}; S.focusLog = [];
  const out = { weak: [], strong: [], parked: [], known: [], early: [], cur: cur.words.map(w => 'w:' + w.id) };
  const eW = earlier.flatMap(u => u.words);
  eW.forEach((w, i) => { const id = 'w:' + w.id; out.early.push(id);
    if (i %% 2 === 0) { S.items[id] = { s: 1.5, d: 8, due: now - DAY * 2, reps: 6, lapses: 2, last: now - DAY * 9, state: 2 }; out.weak.push(id); }
    else { S.items[id] = { s: 40, d: 3, due: now + DAY * 20, reps: 8, lapses: 0, last: now - DAY * 3, state: 2 }; out.strong.push(id); } });
  cur.words.forEach(w => { S.items['w:' + w.id] = { s: 2, d: 6, due: now - 1000, reps: 2, lapses: 0, last: now - DAY, state: 2 }; });
  // 3 weak words parked (not a priority), 2 more marked "too easy" (known): none of them may ever show up
  out.weak.slice(0, 3).forEach(id => { S.parked[id.slice(2)] = { at: 1, word: id.slice(2) }; out.parked.push(id); });
  out.weak.slice(3, 5).forEach(id => { S.items[id].known = true; out.known.push(id); });
  L.slice(0, k + 1).forEach(id => C.units.find(u => u.id === id).focus.forEach(p => { S.items['p:' + p] = S.items['p:' + p] || { s: 6, d: 5, due: now + DAY * 3, reps: 4, lapses: 0, last: now - DAY, state: 2 }; }));
  return out; })()"""

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx = await new_ctx(b, p, V, sr=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.15' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'v9.12 data → v9.13 losslessly (items, path, daily, streak)')

        # ---------- 1. ratio + weak-first over many sessions (unit u7: 6 earlier units, 30 earlier words) ----------
        info = await pg.evaluate(SETUP % "'u7'")
        R = await pg.evaluate("""(() => { const R = { runs: 0, sizes: new Set(), g: {}, gTotal: 0, vTotal: 0, bad: [], weak: 0, strong: 0, curW: 0, other: 0, exclBad: 0, noStrong: 0, adj: 0, fmts: {}, patBad: 0, gFirst: 0 };
          const INFO = %s, weak = new Set(INFO.weak), strong = new Set(INFO.strong), cur = new Set(INFO.cur), excl = new Set(INFO.parked.concat(INFO.known));
          for (let r = 0; r < 300; r++) { const q = __app.practiceQueue('u7'); R.runs++; R.sizes.add(q.length);
            const gq = q.filter(e => e.id.startsWith('p:')), vq = q.filter(e => e.id.startsWith('w:'));
            R.g[gq.length] = (R.g[gq.length] || 0) + 1; R.gTotal += gq.length; R.vTotal += vq.length;
            if (new Set(gq.map(e => e.id)).size !== 1 || gq.some(e => !e.focus)) R.patBad++;
            if (q.slice(0, gq.length).every(e => e.id.startsWith('p:'))) R.gFirst++;
            let st = 0; vq.forEach((e, i) => { if (weak.has(e.id)) R.weak++; else if (strong.has(e.id)) { R.strong++; st++; } else if (cur.has(e.id)) R.curW++; else R.other++;
              if (excl.has(e.id)) R.exclBad++; if (i && vq[i - 1].id === e.id) R.adj++; R.fmts[e.ex] = (R.fmts[e.ex] || 0) + 1; });
            if (!st) R.noStrong++; }
          R.sizes = [...R.sizes]; return R; })()""" % json.dumps(info))
        tot = R['gTotal'] + R['vTotal']; gshare = R['gTotal'] / tot; vshare = R['vTotal'] / tot
        print(f"INFO measured over {R['runs']} sessions: grammar {gshare:.1%} / review vocab {vshare:.1%}; grammar drills per session {R['g']}; formats {R['fmts']}")
        check(R['sizes'] == [14], f"every session has exactly 14 drills ({R['sizes']})")
        check(0.23 <= gshare <= 0.27 and 0.73 <= vshare <= 0.77, f'about 75% review vocabulary / 25% grammar over {R["runs"]} sessions ({vshare:.1%} / {gshare:.1%})')
        check(set(R['g']) == {'3', '4'}, f'grammar is 3 or 4 of the 14 drills ({R["g"]})')
        check(R['patBad'] == 0 and R['gFirst'] == R['runs'], 'the grammar part is ONE pattern, all focus drills, opening the session (rule card / header first)')
        check(R['curW'] == 0 and R['other'] == 0, f"all review vocabulary comes from EARLIER units, none from the current one ({R['curW']} / {R['other']})")
        v = R['weak'] + R['strong']
        check(R['weak'] / v >= 0.75 and 0.1 <= R['strong'] / v <= 0.25, f"weak / lapsed / due first ({R['weak'] / v:.0%}), a few strong ones for retention ({R['strong'] / v:.0%})")
        check(R['noStrong'] == 0, 'every session keeps at least one strong word for retention')
        check(R['exclBad'] == 0, 'parked (not a priority) and "too easy" words never appear')
        check(R['adj'] == 0, 'the same word never twice in a row')
        need = ['build', 'buildEn', 'pickEn', 'pick', 'cloze', 'listenS', 'listen', 'en2es', 'es2en', 'speak', 'flip']
        check(all(R['fmts'].get(f, 0) > 0 for f in need), f'mixed drill types: tiles, pickers, typing, dictation, speaking, flip cards ({sorted(R["fmts"])})')

        # weak words: the most overdue lapsed words are picked more often than the strong ones (selection is rank-driven)
        freq = await pg.evaluate("""(() => { const INFO = %s, c = {}; for (let r = 0; r < 200; r++) __app.practiceQueue('u7').forEach(e => { if (e.id.startsWith('w:')) c[e.id] = (c[e.id] || 0) + 1; });
          const avg = ids => ids.reduce((a, id) => a + (c[id] || 0), 0) / ids.length; const live = INFO.weak.filter(i => !INFO.parked.includes(i) && !INFO.known.includes(i));
          return { weak: avg(live), strong: avg(INFO.strong), live: live.length }; })()""" % json.dumps(info))
        check(freq['weak'] > freq['strong'] * 3, f"a weak word is picked ~{freq['weak']:.0f}x per 200 sessions vs ~{freq['strong']:.0f}x for a strong one")

        # a word that just lapsed jumps the queue; a word that got strong drops out of the weak group
        jump = await pg.evaluate("""(() => { const S = __app.state, INFO = %s, id = INFO.strong[0]; const old = S.items[id];
          S.items[id] = { s: 0.5, d: 9, due: Date.now() - 864e5 * 5, reps: 9, lapses: 4, last: Date.now() - 864e5 * 30, state: 2 };
          let hit = 0; for (let r = 0; r < 50; r++) if (__app.practiceQueue('u7').some(e => e.id === id)) hit++; S.items[id] = old; return hit; })()""" % json.dumps(info))
        check(jump >= 46, f'a word that just lapsed (4 lapses, 5 days overdue) is in almost every session ({jump}/50)')

        # dictation: 4-7 words
        dic = await pg.evaluate("""(() => { const out = { n: 0, min: 99, max: 0, bad: [] }; for (let r = 0; r < 120; r++) __app.practiceQueue('u7').filter(e => e.ex === 'listenS' || e.ex === 'listen').forEach(e => {
            const ex = __app.makeExercise(e); if (!ex.dict) return; const n = ex.listen.replace(/[¿?¡!.,;:]/g, '').split(/\\s+/).length; out.n++; if (ex.opts.sentence) { out.min = Math.min(out.min, n); out.max = Math.max(out.max, n); if (n > 7) out.bad.push(ex.listen); } }); return out; })()""")
        check(dic['n'] > 20 and dic['max'] <= 7 and dic['min'] >= 3 and not dic['bad'], f"dictation stays short in practice ({dic['n']} drills, sentences {dic['min']}-{dic['max']} words)")

        # ---------- 2. early units: little past vocabulary ----------
        ear = await pg.evaluate("""(() => { const out = {}; const INFO = %s;
          const S = __app.state, C = __app.content, now = Date.now();
          // u1: nothing earlier -> its own words, reused in other formats; fixed 14
          out.u1 = []; for (let r = 0; r < 40; r++) { const q = __app.practiceQueue('u1'), vq = q.filter(e => e.id.startsWith('w:')), own = new Set(C.units.find(u => u.id === 'u1').words.map(w => 'w:' + w.id));
            const per = {}; vq.forEach(e => { (per[e.id] = per[e.id] || []).push(e.ex); });
            out.u1.push({ n: q.length, g: q.filter(e => e.id.startsWith('p:')).length, own: vq.every(e => own.has(e.id)), distinct: Object.keys(per).length, dupFmt: Object.values(per).some(a => new Set(a).size < a.length), adj: vq.some((e, i) => i && vq[i - 1].id === e.id),
              made: vq.every(e => { try { return !!__app.makeExercise(e).kind; } catch (x) { return false; } }) }); }
          // u2: 5 earlier words (u1) all appear, the rest filled by u2's own
          const early = new Set(C.units.find(u => u.id === 'u1').words.map(w => 'w:' + w.id)); out.u2 = [];
          for (let r = 0; r < 40; r++) { const q = __app.practiceQueue('u2'), ids = new Set(q.map(e => e.id)); out.u2.push({ n: q.length, allEarly: [...early].filter(id => !S.parked[id.slice(2)] && !(S.items[id] && S.items[id].known)).every(id => ids.has(id)) }); }
          // brand-new learner: no card at all yet -> unit words, no crash
          const saved = S.items; S.items = {}; const q = __app.practiceQueue('u1'); out.fresh = { n: q.length, ok: q.filter(e => e.id.startsWith('w:')).every(e => !!__app.makeExercise(e).kind) }; S.items = saved;
          return out; })()""" % json.dumps(info))
        # in the setup above u1 words were weak/strong/known/parked: fixed count either way
        check(all(x['n'] == 14 for x in ear['u1']) and all(x['g'] in (3, 4) for x in ear['u1']), 'u1 (no earlier units): still 14 drills, 3-4 grammar')
        check(all(x['own'] and x['distinct'] >= 2 and not x['adj'] and x['made'] for x in ear['u1']), f"u1 falls back to its own words, reused in other formats, never twice in a row ({min(x['distinct'] for x in ear['u1'])}+ words)")
        check(all(x['n'] == 14 for x in ear['u2']) and all(x['allEarly'] for x in ear['u2']), "u2: every unparked earlier word shows up, the rest are this unit's words, 14 drills")
        check(ear['fresh']['n'] == 14 and ear['fresh']['ok'], 'a brand-new learner (no cards yet) still gets 14 playable drills')

        # ---------- 3. review sessions: ~25% grammar when few words are due ----------
        rv = await pg.evaluate("""(() => { const S = __app.state, now = Date.now(), out = {}; const INFO = %s;
          Object.keys(S.items).forEach(id => { if (id.startsWith('p:')) S.items[id].due = now + 864e5 * 4; });
          ['subj', 'por_para', 'ser_estar'].forEach(pk => { if (S.items['p:' + pk]) S.items['p:' + pk].due = now - 5000; });
          const live = INFO.early.filter(id => !INFO.parked.includes(id) && !INFO.known.includes(id)); live.forEach(id => { S.items[id].due = now + 864e5 * 9; });
          const go = k => { live.forEach((id, i) => { S.items[id].due = i < k ? now - 5000 : now + 864e5 * 9; }); const q = __app.reviewQueue(); return { n: q.length, g: q.filter(e => e.id.startsWith('p:')).length, pats: new Set(q.filter(e => e.id.startsWith('p:')).map(e => e.id)).size }; };
          out.few = go(0); out.mid = go(12); out.many = go(25); return out; })()""" % json.dumps(info))
        cl = lambda x: max(2, min(8, round((x['n'] - x['g']) / 3 + 1e-9)))
        check(all(rv[k]['pats'] == 1 and rv[k]['g'] == cl(rv[k]) for k in rv), f"review: one grammar pattern, about a quarter of the session, 2-8 drills ({rv})")
        check(rv['few']['g'] <= 4 and rv['many']['g'] == 8, 'review: few due words -> a short grammar part, many -> capped at 8')

        # ---------- 4. UI: rule card first, then review drills; misses cycle to the back ----------
        await pg.evaluate(SETUP % "'u7'"); await pg.evaluate("__app.state.rulesSeen = {}; __app.state.pace = {}")
        await pg.evaluate("__app.openStone('u7', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(300)
        st = await pg.evaluate("({ rule: !!(__app.entry && __app.entry.rule), head: (document.querySelector('.focus-head .focus-title') || {}).textContent, n: __app.counts().n, mode: __app.run.mode, g: __app.run.queue.filter(e => e.focus).length })")
        check(st['rule'] and 'grammar' in (st['head'] or '') and st['n'] == 14 and st['mode'] == 'practice' and st['g'] in (3, 4), f"session opens with the rule card before the grammar part ({st})")
        if ENGINE == 'webkit': await pg.wait_for_timeout(500); await pg.screenshot(path=f'{OUT}/v912-practice-start.png')
        else: await pg.screenshot(path=f'{OUT}/v912-practice-start-{ENGINE}.png')
        seen = []; missed = 0; ns = set(); shot = False
        for _ in range(90):
            e = await pg.evaluate("__app.run && __app.entry")
            if not e: break
            ns.add(await pg.evaluate("__app.counts().n"))
            right = True
            if e.get('id', '').startswith('w:') and not e.get('retry') and missed < 2 and (await pg.evaluate("__app.ex && __app.ex.kind")) == 'type': right = False; missed += 1
            if e.get('id', '').startswith('w:') and not shot and ENGINE == 'webkit' and not e.get('theme') and not e.get('rule') and (await pg.evaluate("__app.ex && __app.ex.kind")) in ('mc', 'type', 'build'):
                shot = True; await pg.wait_for_timeout(500); await pg.screenshot(path=f'{OUT}/v912-practice-review.png')
            r = await answer(pg, right)
            if isinstance(r, dict): seen.append(r)
        w1 = [x for x in seen if x['id'].startswith('w:') and not x['retry']]; g1 = [x for x in seen if x['id'].startswith('p:') and not x['retry']]
        check(not await pg.evaluate("!!__app.run") and await pg.query_selector('.stone') is not None, 'the session finishes once every drill is right')
        check(len(w1) + len(g1) >= 14 and len(g1) in (3, 4), f'first pass: {len(w1)} review + {len(g1)} grammar drills')
        check(ns == {14} and len([x for x in seen if x['retry']]) == missed >= 1, f'N stays 14; the {missed} missed review drills came back at the end ({ns})')

        # ---------- 5. unit test, word practice unchanged; sync + v9.11 untouched ----------
        wp = await pg.evaluate("(() => { const q = __app.wordPracticeQueue('u7'); return { n: q.length, g: q.filter(e => e.id.startsWith('p:')).length, tq: __app.testQueue('u7').length }; })()")
        check(wp['n'] == 14 and wp['g'] == 0 and wp['tq'] == 15, f'Word practice and Unit test unchanged ({wp})')
        iq = await pg.evaluate("(() => { const q = __app.introQueue('u7'); return q.filter(e => e.id.startsWith('p:')).length; })()")
        check(iq == 0, 'New words stone has no grammar (unchanged)')
        check(not errs, f'no page errors {errs[:3]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
