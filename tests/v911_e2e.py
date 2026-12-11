"""v9.11 correction + Duolingo-style retry.
1) After a wrong sentence answer (tiles, typing, dictation, grammar choice) the correction panel highlights the word HE got wrong
   (different / missing / misplaced), not the new word being learned (no purple there); "You wrote:" shows his words with the wrong
   or extra ones marked; tap-a-word hints still work.
2) A missed tile or typing drill comes back (same place in the queue as before: the back) as the SAME sentence with the words he had
   right already in place (tiles locked in the line + blanks, or fixed text with an inline input blank (v9.13)) so only the wrong word(s) are redone.
   Counts only when the full answer ends up right; drill count and cycle-to-back unchanged; single-word / choice drills redo as before.
Screenshots: screens/v911-correction.png, screens/v911-retry-tiles.png, screens/v911-retry-typing.png (WebKit iPhone 15)."""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)

TOK = lambda t: [x for x in re.sub(r'[¿?¡!.,;:“”"]', '', t).split() if x]
N = lambda t: re.sub(r'[\u0300-\u036f]', '', __import__('unicodedata').normalize('NFD', t.lower()))

async def counts(pg): return await pg.evaluate("__app.counts()")
async def qlen(pg): return await pg.evaluate("__app.run.queue.length")

async def force(pg, sent, ex):
    k = sent['k']
    await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; delete r.firstDone['w:{k}']; r.queue[r.i] = {{ id: 'w:{k}' }}; __app.forceEx('{ex}', {json.dumps(sent)}); }})()")
    await pg.wait_for_timeout(100)

async def click_tile(pg, word):
    """tap an unused bank tile with this word"""
    k = await pg.evaluate("(w) => { const t = [...document.querySelectorAll('#tiles .tile:not(.used)')].find(x => x.textContent === w); return t ? +t.dataset.k : -1; }", word)
    assert k >= 0, f'no free tile {word}'
    await pg.click(f'#tiles .tile[data-k="{k}"]'); await pg.wait_for_timeout(60)

async def decoy(pg, toks):
    ts = await pg.evaluate("__app.ex.tiles"); return next(x for x in ts if N(x) not in [N(y) for y in toks])

async def line_state(pg):
    return await pg.evaluate("[...document.getElementById('line').children].map(c => c.classList.contains('slot') ? '_' : c.textContent)")

async def go_retry(pg):
    """leave the answered card and jump to the cycled-back copy at the back of the queue"""
    await pg.click('#next'); await pg.wait_for_timeout(80)
    await pg.evaluate("(() => { const r = __app.run; r.i = r.queue.length - 1; __app.nextCard(); })()"); await pg.wait_for_timeout(250)

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []; V['wordPractice'] = {'u1': 1, 'u2': 1, 'ta1': 1}; V['wpMigrated'] = 1
        V['path'] = json.loads(json.dumps(V7['path'])); V['path']['done']['ta1'] = [True, True, True, True]
        ctx = await new_ctx(b, p, V, sr=False, device=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.17' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'v9.10 data → v9.11 losslessly (items, path, daily, streak)')

        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        await pg.evaluate("__app.content.units.flatMap(u => u.words).forEach(w => __app.run.newIds.add(w.id))")  # every known word would be purple "new"
        cands = await pg.evaluate("__app.content.units.flatMap(u => u.sentences).filter(s => { const n = s.es.replace(/[¿?¡!.,;:“”\"]/g, '').split(/\\s+/).length; return n >= 5 && n <= 8; })")
        picked = None
        for sent in cands:  # a sentence with no alternative word order, so a swapped pair is really wrong
            await force(pg, sent, 'build')
            if not await pg.evaluate("(__app.ex.orders || []).length"): picked = sent; break
        sent = picked; assert sent, 'no sentence'
        toks = TOK(sent['es']); n = len(toks); j = 2
        info = await pg.evaluate("({tiles: __app.ex.tiles, answers: __app.ex.answers})")
        decoys = [t for t in info['tiles'] if N(t) not in [N(x) for x in toks]]
        check(len(decoys) >= 1, f'sentence has a decoy tile ({decoys}); {n} words: {toks}')

        # ---------- 1. tiles: one wrong word -> highlighted in the correction, no purple ----------
        c0 = await counts(pg); q0 = await qlen(pg)
        for t in toks[:j] + [decoys[0]] + toks[j + 1:]: await click_tile(pg, t)
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        wrong = await pg.evaluate("[...document.querySelectorAll('#fb .feedback.miss .tok.wrongw')].map(e => e.textContent)")
        check(len(wrong) == 1 and N(wrong[0]) == N(toks[j]), f'only the word he got wrong is highlighted: {wrong} (expected {toks[j]})')
        check(await pg.evaluate("document.querySelectorAll('#fb .tok.new').length") == 0 and await pg.evaluate("document.querySelectorAll('#fb .tok.w').length") > 0,
              'no purple "new word" highlight in the correction panel; words are still tappable')
        yw = await pg.evaluate("({wrong: [...document.querySelectorAll('#fb .yours .gw.wrong')].map(e => e.textContent), txt: (document.querySelector('#fb .yours') || {}).textContent || ''})")
        check(yw['wrong'] == [decoys[0]] and yw['txt'].startswith('You wrote:'), f'"You wrote:" marks his wrong word {yw}')
        await pg.wait_for_timeout(900)  # the panel scrolls into view smoothly; a scroll closes hints
        await pg.click('#fb .tok.w >> nth=0'); await pg.wait_for_timeout(150)
        check(await pg.query_selector('.hint-pop') is not None, 'tap-a-word translation still works in the correction')
        await pg.click('.label'); await pg.wait_for_timeout(100)
        await pg.evaluate("document.querySelector('#fb').scrollIntoView({block: 'center'})"); await pg.wait_for_timeout(200)
        await pg.screenshot(path=shot('v911-correction'))
        c1 = await counts(pg)
        check(c1['n'] == c0['n'] and c1['done'] == c0['done'] and await qlen(pg) == q0 + 1, f'drill count unchanged ({c0} -> {c1}); the miss goes to the back (+1 entry, not a new drill)')

        # ---------- 2. the retry: same sentence, right words already in the line ----------
        await go_retry(pg)
        same = await pg.evaluate("({a: __app.ex.answers[0], retry: __app.entry.retry, kind: __app.ex.kind})")
        check(same['a'] == sent['es'] and same['retry'] == 1 and same['kind'] == 'build', f'same sentence comes back as a retry ({same})')
        st = await line_state(pg)
        check(len(st) == n and st.count('_') == 1 and st[j] == '_' and [x for x in st if x != '_'] == [t for k, t in enumerate(toks) if k != j],
              f'the {n - 1} right words are in place, one blank where the wrong word was: {st}')
        check(await pg.evaluate("document.querySelectorAll('#line .tile.locked').length") == n - 1 and await pg.query_selector('#retryNote') is not None, 'right words are marked locked; a note explains the blank')
        before = await line_state(pg); await pg.click('#line .tile.locked >> nth=0'); await pg.wait_for_timeout(120)
        check(await line_state(pg) == before, 'tapping a locked word does nothing (it is already right)')
        await pg.evaluate("document.querySelector('#line').scrollIntoView({block: 'center'})"); await pg.wait_for_timeout(200)
        await pg.screenshot(path=shot('v911-retry-tiles'))
        await click_tile(pg, toks[j])
        check(await line_state(pg) == toks, f'the right tile fills the blank: {await line_state(pg)}')
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        c2 = await counts(pg)
        check(c2['done'] == c1['done'] + 1 and c2['n'] == c1['n'], f'counts only when the full answer is right ({c1} -> {c2})')

        # ---------- 3. retry missed again (wrong tile in the blank): the blank stays, the right words stay ----------
        await force(pg, sent, 'build'); d3 = await decoy(pg, toks)
        for t in toks[:j] + [d3] + toks[j + 1:]: await click_tile(pg, t)
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
        await click_tile(pg, d3); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        w2 = await pg.evaluate("[...document.querySelectorAll('#fb .tok.wrongw')].map(e => e.textContent)")
        check(len(w2) == 1 and N(w2[0]) == N(toks[j]), f'a second miss highlights the same word only ({w2})')
        await go_retry(pg); st = await line_state(pg)
        check(st.count('_') == 1 and st[j] == '_' and await pg.evaluate("__app.entry.retry") == 2, f'and it comes back again with the same blank ({st})')
        await click_tile(pg, toks[j]); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')

        # ---------- 4. two words swapped: only the words still in place are locked; tap a blank to choose it ----------
        sw = toks[:1] + [toks[2], toks[1]] + toks[3:]
        if N(toks[1]) != N(toks[2]):
            await force(pg, sent, 'build')
            for t in sw: await click_tile(pg, t)
            await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
            moved = await pg.evaluate("[...document.querySelectorAll('#fb .tok.movedw, #fb .tok.wrongw')].map(e => e.textContent)")
            check(sorted(map(N, moved)) == sorted(map(N, [toks[1], toks[2]])), f'misordered words are highlighted ({moved})')
            await go_retry(pg); st = await line_state(pg)
            check(st.count('_') == 2 and st[1] == '_' and st[2] == '_' and st[0] == toks[0], f'only the words in place are locked, the two swapped ones are blanks: {st}')
            await pg.click('#line .slot >> nth=1'); await pg.wait_for_timeout(80)
            check(await pg.evaluate("document.querySelectorAll('#line .slot.active').length") == 1, 'tapping a blank selects it')
            await click_tile(pg, toks[2]); st = await line_state(pg)
            check(st[2] == toks[2] and st[1] == '_', f'the tile went into the chosen blank: {st}')
            await click_tile(pg, toks[1]); check(await line_state(pg) == toks, 'the next tile takes the remaining blank')
            await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')

        # ---------- 5. nothing right (all tiles wrong) / skipped: no prefill, no highlight ----------
        await force(pg, sent, 'build'); await pg.click('#skip'); await pg.wait_for_selector('#fb .feedback.miss')
        check(await pg.evaluate("document.querySelectorAll('#fb .wrongw, #fb .tok.new').length") == 0, 'I don\'t know: nothing highlighted (and no purple)')
        await go_retry(pg)
        check(await pg.evaluate("document.querySelectorAll('#line .slot, #line .tile.locked').length") == 0 and not await pg.evaluate("!!__app.entry.keep"), 'skipped drill: redone from scratch as before')
        await pg.click('#skip'); await pg.wait_for_selector('#fb .feedback.miss')

        # ---------- 6. typing: dictation of a sentence ----------
        dsent = next(s for s in cands if len(TOK(s['es'])) >= 4)
        await force(pg, dsent, 'listenS')
        info = await pg.evaluate("({a: __app.ex.answers[0], audio: !!__app.ex.audio})"); dt = TOK(info['a']); dj = 1
        bad = dt[:]; bad[dj] = 'zzzz'
        await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        wr = await pg.evaluate("[...document.querySelectorAll('#fb .tok.wrongw')].map(e => e.textContent)")
        check(len(wr) == 1 and N(wr[0]) == N(dt[dj]), f'dictation: the word he mis-typed is highlighted ({wr} vs {dt[dj]})')
        check(await pg.evaluate("document.querySelectorAll('#fb .yours .gw.wrong').length") == 1, 'dictation: "You wrote" marks zzzz')
        await go_retry(pg)
        v = await pg.evaluate("({fixed: [...document.querySelectorAll('#fill .fx')].map(e => e.textContent), blanks: document.querySelectorAll('#fill .blank-in').length, a: __app.ex.answers[0], note: !!document.getElementById('retryNote'), ta: !!document.getElementById('ans')})")
        want = [w for k, w in enumerate(info['a'].split()) if k != dj]
        check(v['a'] == info['a'] and [N(x) for x in v['fixed']] == [N(x) for x in want] and v['blanks'] == 1 and v['note'] and not v['ta'], f'dictation retry (v9.13): same sentence, right words fixed, one inline blank ({v})')
        await pg.screenshot(path=shot('v911-retry-typing'))
        # he fixes only the blank
        await pg.fill('#fill .blank-in', dt[dj])
        c3 = await counts(pg); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        check((await counts(pg))['done'] == c3['done'] + 1, 'dictation retry counts when the full sentence is right')
        # leaving the blank (or a wrong word) in it is still wrong
        await force(pg, dsent, 'listenS'); await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
        check(await pg.evaluate("document.getElementById('check').disabled"), 'v9.14: Check stays grey while every blank is empty')
        await pg.fill('#fill .blank-in >> nth=0', 'zzzz'); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        check(await pg.evaluate("document.querySelectorAll('#fb .tok.wrongw').length") >= 1, 'checking with a wrong word / a blank still open still in place is wrong, and shows what is missing')

        # ---------- 7. single word / choice drills redo as before ----------
        wsingle = await pg.evaluate("(() => { const w = __app.content.units.flatMap(u => u.words).find(w => w.es.split(' ').length === 1 && !(w.alt || []).length); return {id: w.id, es: w.es}; })()")
        await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; delete r.firstDone['w:{wsingle['id']}']; r.queue[r.i] = {{ id: 'w:{wsingle['id']}' }}; __app.forceEx('en2es'); }})()"); await pg.wait_for_timeout(100)
        await pg.fill('#ans', 'zzzz'); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        check(await pg.evaluate("document.querySelectorAll('#fb .tok.new').length") == 0, 'single word miss: no purple new-word highlight in the correction')
        await go_retry(pg)
        check(await pg.evaluate("document.getElementById('ans').value") == '' and await pg.query_selector('#retryNote') is None, 'single-word drill is redone from scratch (empty box)')
        await pg.click('#skip'); await pg.wait_for_selector('#fb .feedback.miss')
        gp = await pg.evaluate("(() => { for (const [pk, pat] of Object.entries(__app.content.patterns)) { const i = pat.items.findIndex(it => it.o[0].split(' ').length >= 2 && it.o[1].split(' ').length >= 2 && it.o[0].split(' ').some((w, k) => w !== (it.o[1].split(' ')[k] || ''))); if (i >= 0) return { pk, i }; } })()")
        await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; r.queue[r.i] = {{ id: 'p:{gp['pk']}', itemIdx: {gp['i']} }}; __app.forceEx('mc'); }})()"); await pg.wait_for_selector('.opt')
        ex = await pg.evaluate("({answer: __app.ex.answer, options: __app.ex.options})")
        wrong_opt = next(o for o in ex['options'] if o != ex['answer'])
        await pg.click(f'.opt >> text="{wrong_opt}"'); await pg.wait_for_selector('#fb .feedback.miss')
        hl = await pg.evaluate("[...document.querySelectorAll('#fb .tok.wrongw, #fb .tok.movedw')].map(e => e.textContent)")
        a_w, g_w = ex['answer'].split(), wrong_opt.split()
        check(hl and all(N(h) in [N(x) for x in a_w] for h in hl) and len(hl) <= len(a_w), f'grammar choice: the differing word is highlighted in the right form ({hl}; answer {ex["answer"]!r}, he chose {wrong_opt!r})')

        check(not errs, f'no page errors {errs}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED')
    sys.exit(0 if ok_all else 1)
asyncio.run(main())
