"""v9.13 keyboard up + Duolingo-style typing retry.
1) A missed typing / dictation drill comes back with the right words as fixed text and one small inline input per missing / wrong
   word (no ___ to delete): first blank focused, space / Enter moves to the next blank, Enter on the last one checks, the whole
   sentence is graded with the usual tolerance, the mic fills the blanks from the heard words. Tile retry unchanged (v9.11 test).
2) Every drill that uses the keyboard (typing, dictation, cloze, flip-card typing, retries) has its input focused in the same
   call stack that draws it (inside the Continue / Check / stone tap) and the keyboard drops on Check (no proxy) and comes up with the next drill on Continue
   (auto-advance into a typing drill is suppressed, a timer is not a tap); non-keyboard drills take no focus and the keyboard goes down.
Real-iPhone keyboard behaviour can only be confirmed on the phone. Screenshots (WebKit iPhone 15): screens/v913-retry-blanks.png."""
import asyncio, json, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
TOK = lambda t: [x for x in re.sub(r'[¿?¡!.,;:“”"]', '', t).split() if x]
N = lambda t: re.sub(r'[\u0300-\u036f]', '', __import__('unicodedata').normalize('NFD', t.lower()))

ACTIVE = "(() => { const a = document.activeElement; return a ? { tag: a.tagName, id: a.id, cls: a.className, i: a.dataset ? a.dataset.i : null } : null; })()"

async def force(pg, sent, ex):
    k = sent['k']
    await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; delete r.firstDone['w:{k}']; r.queue[r.i] = {{ id: 'w:{k}' }}; __app.forceEx('{ex}', {json.dumps(sent)}); }})()")
    await pg.wait_for_timeout(100)

async def go_retry(pg):
    await pg.click('#next'); await pg.wait_for_timeout(80)
    await pg.evaluate("(() => { const r = __app.run; r.i = r.queue.length - 1; __app.nextCard(); })()"); await pg.wait_for_timeout(250)

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx = await new_ctx(b, p, V, sr=True)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.14' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'v9.13 data → v9.14 losslessly (items, path, daily, streak)')
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        cands = await pg.evaluate("__app.content.units.flatMap(u => u.sentences).filter(s => { const n = s.es.replace(/[¿?¡!.,;:“”\"]/g, '').split(/\\s+/).length; return n >= 5 && n <= 7; })")
        sent = cands[3]; toks = TOK(sent['es']); n = len(toks)

        # ---------- 1. the inline-blank retry ----------
        j1, j2 = 1, n - 1
        bad = toks[:]; bad[j1] = 'zzzz'; bad[j2] = 'qqqq'
        await force(pg, sent, 'listenS'); ans = await pg.evaluate("__app.ex.answers[0]"); at = TOK(ans); bad = at[:]; bad[j1] = 'zzzz'; bad[j2] = 'qqqq'
        await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        await go_retry(pg)
        r = await pg.evaluate("({fixed: [...document.querySelectorAll('#fill .fx')].map(e => e.textContent), blanks: [...document.querySelectorAll('#fill .blank-in')].map(e => ({v: e.value, w: e.getBoundingClientRect().width, ro: e.readOnly})), ta: !!document.getElementById('ans'), txt: document.getElementById('fill').textContent, note: (document.getElementById('retryNote') || {}).textContent, a: __app.ex.answers[0]})")
        check(r['a'] == ans and len(r['blanks']) == 2 and [N(' '.join(TOK(x))) for x in r['fixed']] == [N(w) for k, w in enumerate(at) if k not in (j1, j2)] and not r['ta'] and '___' not in r['txt'], f"retry: same sentence, {n - 2} fixed words + 2 inline blanks, no ___ text, no textarea ({r['fixed']})")
        check(all(x['v'] == '' and not x['ro'] for x in r['blanks']) and r['blanks'][0]['w'] > 30, 'blanks start empty and editable, sized for the word')
        check('2 missing words' in (r['note'] or ''), f"note explains: {r['note']}")
        act = await pg.evaluate(ACTIVE)
        check(act['cls'] == 'blank-in' and act['i'] == str(j1), f"the first blank is focused as soon as the retry appears ({act})")
        if ENGINE == 'webkit': await pg.wait_for_timeout(400); await pg.screenshot(path=f'{OUT}/v913-retry-blanks.png')
        # type the first word, then a space moves to the next blank (no space typed into the blank)
        await pg.keyboard.type(at[j1]); await pg.keyboard.press('Space'); await pg.wait_for_timeout(60)
        act = await pg.evaluate(ACTIVE); v1 = await pg.evaluate("document.querySelectorAll('#fill .blank-in')[0].value")
        check(act['i'] == str(j2) and v1 == at[j1], f"space ends the word and moves to the next blank ({act['i']}, {v1!r})")
        await pg.keyboard.press('Backspace'); await pg.wait_for_timeout(40)
        check((await pg.evaluate(ACTIVE))['i'] == str(j1), 'Backspace in an empty blank goes back to the previous one')
        await pg.keyboard.press('Enter'); await pg.wait_for_timeout(40)
        check((await pg.evaluate(ACTIVE))['i'] == str(j2) and await pg.query_selector('#fb .feedback') is None, 'Enter at the end of a blank moves on (does not submit while blanks remain)')
        # accents are never graded, capitals neither: type the last word without accents, Enter on the last blank checks
        c0 = await pg.evaluate("__app.counts()")
        await pg.keyboard.type(N(at[j2]).upper()); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback.good', timeout=3000)
        check((await pg.evaluate("__app.counts()"))['done'] == c0['done'] + 1, 'Enter on the last blank checks; the reassembled sentence is graded with the usual tolerance (no accents, capitals)')
        check(await pg.evaluate("[...document.querySelectorAll('#fill .blank-in')].every(e => e.readOnly)"), 'blanks lock after the answer')

        # wrong word in a blank: graded wrong, correction highlights it, comes back again with the same shape
        await force(pg, sent, 'listenS'); await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
        await pg.keyboard.type(at[j1]); await pg.keyboard.press('Space'); await pg.keyboard.type('mmmm'); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback.miss')
        wr = await pg.evaluate("[...document.querySelectorAll('#fb .tok.wrongw')].map(e => e.textContent)")
        check(len(wr) == 1 and N(wr[0]) == N(at[j2]), f'a wrong word in a blank is graded wrong and the correction highlights just it ({wr})')
        await go_retry(pg)
        check(await pg.evaluate("document.querySelectorAll('#fill .blank-in').length") == 1, 'and the next retry has just that one blank left')

        # one-letter typo inside a blank is tolerated like everywhere else
        typo = at[j1][:-1] + ('x' if at[j1][-1] != 'x' else 'z')
        await force(pg, sent, 'listenS'); await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
        await pg.keyboard.type(typo); await pg.keyboard.press('Space'); await pg.keyboard.type(at[j2]); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback', timeout=3000)
        check(await pg.query_selector('#fb .feedback.good') is not None or len(at[j1]) <= 3, 'a one-letter slip in a blank is tolerated')

        # mic: the whole sentence heard -> matching words stay, the heard words fill the blanks; a partial / different phrase still fills in order
        await force(pg, sent, 'listenS'); await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
        await pg.evaluate(f"__sr.say = {json.dumps(ans.lower())}"); await pg.click('#vmic'); await pg.wait_for_timeout(500)
        vals = await pg.evaluate("[...document.querySelectorAll('#fill .blank-in')].map(e => e.value)")
        check([N(x) for x in vals] == [N(at[j1]), N(at[j2])], f'mic: saying the whole sentence fills the blanks from the matching words ({vals})')
        await pg.evaluate(f"__sr.say = {json.dumps(at[j1] + ' ' + at[j2])}"); await pg.click('#vmic'); await pg.wait_for_timeout(500)
        vals = await pg.evaluate("[...document.querySelectorAll('#fill .blank-in')].map(e => e.value)")
        check([N(x) for x in vals] == [N(at[j1]), N(at[j2])], f'mic: saying just the missing words fills them in order ({vals})')
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        check(True, 'mic-filled blanks are graded with Check')
        # typing (not dictation) retry uses the same blanks
        await force(pg, sent, 'buildEn'); await pg.evaluate("__app.forceEx('en2es')") if False else None
        wsent = await pg.evaluate("(() => { const w = __app.content.units.flatMap(u => u.words).find(w => w.es.split(' ').length >= 3 && !(w.alt || []).length); return w ? {id: w.id, es: w.es} : null; })()")
        if wsent:
            await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; delete r.firstDone['w:{wsent['id']}']; r.queue[r.i] = {{ id: 'w:{wsent['id']}' }}; __app.forceEx('en2es'); }})()"); await pg.wait_for_timeout(100)
            wt = wsent['es'].split(); wb = wt[:]; wb[0] = 'zzzz'
            await pg.fill('#ans', ' '.join(wb)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry(pg)
            check(await pg.evaluate("document.querySelectorAll('#fill .blank-in').length") == 1, f"typing drill (translate): a missed phrase retries with the same inline blank ({wsent['es']})")
            await pg.keyboard.type(wt[0]); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback.good')

        # ---------- 2. keyboard is up by itself ----------
        ids = await pg.evaluate("__app.content.units[0].words.map(w => w.id)")
        mk = lambda ex, k: {'id': 'w:' + ids[k], 'ex': ex}
        Q = [mk('en2es', 0), mk('pick', 1), mk('cloze', 2), mk('build', 3), mk('flip', 4), mk('listenS', 0), mk('pickEn', 1), mk('en2es', 2)]
        await pg.evaluate("__app.state.settings.autoAdvance = false")
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        await pg.evaluate(f"(() => {{ const r = __app.run; r.queue = {json.dumps(Q)}; r.i = 0; r.done = new Set(); r.firstDone = {{}}; r.focus = null; __app.nextCard(); }})()"); await pg.wait_for_timeout(200)
        kinds = []
        async def state():
            d = await pg.evaluate("({ kind: __app.ex.kind, flip: !!__app.ex.flip, sy: window.scrollY })"); d['act'] = await pg.evaluate(ACTIVE); return d
        st = await state()
        check(st['kind'] == 'type' and st['act']['id'] == 'ans', f"typing drill (translate): the answer box is focused when it appears ({st['act']})")
        # answer it right -> next is a picker: keyboard goes down (no proxy / input focus)
        a0 = await pg.evaluate("__app.ex.answers[0]"); await pg.fill('#ans', a0); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        nxt = await pg.evaluate("document.activeElement && document.activeElement.id")
        check(nxt != 'kbProxy' and nxt != 'ans', f'next drill is a picker: the keyboard is not held ({nxt})')
        await pg.click('#next'); await pg.wait_for_timeout(100)
        st = await state()
        check(st['kind'] == 'mc' and st['act']['tag'] not in ('TEXTAREA', 'INPUT'), f"picker drill: nothing takes the focus ({st['act']})")
        # answering the picker (a tap) when the next drill is typing: the keyboard is raised in that tap via the proxy
        ans_txt = await pg.evaluate("__app.ex.answer"); await pg.click(f".opt:text-is({json.dumps(ans_txt)})"); await pg.wait_for_selector('#fb .feedback')
        act = await pg.evaluate(ACTIVE)
        check(act['tag'] not in ('TEXTAREA', 'INPUT'), f"picker answered, next is a typing drill: keyboard is down during feedback ({act['tag']})")
        # Continue: the real input is focused synchronously inside the click that draws it
        sync = await pg.evaluate("(() => { document.getElementById('next').click(); const a = document.activeElement; return { id: a.id, kind: __app.ex.kind, proxy: a.id === 'kbProxy' }; })()")
        check(sync['id'] == 'ans' and sync['kind'] == 'type', f"Continue → cloze drill: its box has the focus before the click handler returns ({sync})")
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        check((await pg.evaluate(ACTIVE))['id'] != 'kbProxy', 'cloze answered, next is the tile builder: keyboard not held')
        await pg.click('#next'); await pg.wait_for_timeout(100)
        st = await state(); check(st['kind'] == 'build' and st['act']['tag'] not in ('TEXTAREA', 'INPUT'), f"tile builder: no input focused ({st['act']})")
        await pg.click('#skip'); await pg.wait_for_selector('#fb .feedback.miss')
        check((await pg.evaluate(ACTIVE))['tag'] not in ('TEXTAREA', 'INPUT'), 'tile drill answered, next is the flip card (typing): keyboard down while the sheet shows')
        sync = await pg.evaluate("(() => { document.getElementById('next').click(); const a = document.activeElement; return { id: a.id, flip: !!__app.ex.flip }; })()")
        check(sync['id'] == 'ans' and sync['flip'], f'Continue → flip card: its box is focused synchronously ({sync})')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback.good')
        check((await pg.evaluate(ACTIVE))['tag'] not in ('TEXTAREA', 'INPUT'), 'typing answered with Enter, next is dictation: keyboard dropped on Check')
        sync = await pg.evaluate("(() => { document.getElementById('next').click(); const a = document.activeElement; return { id: a.id, dict: !!__app.ex.dict }; })()")
        check(sync['id'] == 'ans' and sync['dict'], f'Continue → dictation: box focused synchronously ({sync})')
        check(await pg.evaluate("window.scrollY") == 0, 'no layout jump: the page is not scrolled by the focus')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        # a picker follows: held? no
        check((await pg.evaluate(ACTIVE))['id'] != 'kbProxy', 'dictation answered, next is a picker: keyboard released')
        await pg.click('#next'); await pg.wait_for_timeout(100)
        ans_txt = await pg.evaluate("__app.ex.answer"); await pg.click(f".opt:text-is({json.dumps(ans_txt)})"); await pg.wait_for_selector('#fb .feedback')
        check((await pg.evaluate(ACTIVE))['tag'] not in ('TEXTAREA', 'INPUT'), 'picker answered, next is typing again: keyboard down until Continue')
        # auto-advance (no tap after a correct answer): the real input still takes the focus over from the proxy
        await pg.evaluate("__app.state.settings.autoAdvance = true"); await pg.click('#next'); await pg.wait_for_timeout(150)
        check((await pg.evaluate(ACTIVE))['id'] == 'ans', 'Continue → last typing drill focused')
        await pg.click('#quit'); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(100)
        check((await pg.evaluate(ACTIVE))['id'] != 'kbProxy', 'leaving the lesson releases the keyboard')

        # auto-advance: typed answer correct, next typing -> after the timer the real input has the focus
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        Q2 = [mk('en2es', 0), mk('en2es', 1), mk('pick', 2)]
        await pg.evaluate(f"(() => {{ const r = __app.run; r.queue = {json.dumps(Q2)}; r.i = 0; r.done = new Set(); r.firstDone = {{}}; r.focus = null; __app.nextCard(); }})()"); await pg.wait_for_timeout(200)
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        held = (await pg.evaluate(ACTIVE))['tag']; await pg.wait_for_timeout(1400)
        st = await state()
        check(held not in ('TEXTAREA', 'INPUT') and st['act']['id'] == 'next' and await pg.locator('#fb .feedback.good').count() == 1,
              f"no auto-advance into a typing drill (it is not a tap): keyboard down ({held}), Continue waits ({st['act']['id']})")
        sync = await pg.evaluate("(() => { document.getElementById('next').click(); const a = document.activeElement; return { id: a.id, kind: __app.ex.kind }; })()")
        check(sync['id'] == 'ans' and sync['kind'] == 'type', f'Continue taps → next box focused synchronously ({sync})')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good'); await pg.wait_for_timeout(1400)
        st = await state()
        check(st['kind'] == 'mc' and st['act']['tag'] not in ('TEXTAREA', 'INPUT'), f"auto-advance into a picker: no focus, keyboard down ({st['act']})")
        # the retry blanks also get the focus synchronously through Continue
        await pg.click('#quit'); await pg.wait_for_selector('.stone')
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        await pg.evaluate("__app.state.settings.autoAdvance = false")
        await pg.evaluate(f"(() => {{ const r = __app.run; r.queue = [{{id: 'w:{sent['k']}', ex: 'listenS', sent: {json.dumps(sent)}}}]; r.i = 0; r.done = new Set(); r.firstDone = {{}}; r.focus = null; __app.nextCard(); }})()"); await pg.wait_for_timeout(200)
        await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        act = await pg.evaluate(ACTIVE)
        check(act['tag'] not in ('TEXTAREA', 'INPUT'), f"missed dictation, its retry is next: keyboard down ({act['tag']})")
        sync = await pg.evaluate("(() => { document.getElementById('next').click(); const a = document.activeElement; return { cls: a.className, i: a.dataset.i, blanks: document.querySelectorAll('#fill .blank-in').length }; })()")
        check(sync['cls'] == 'blank-in' and sync['blanks'] == 2, f"Continue → retry: the first blank is focused synchronously ({sync})")
        await pg.click('#quit'); await pg.wait_for_selector('.stone')
        check(not errs, f'no page errors {errs[:3]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
