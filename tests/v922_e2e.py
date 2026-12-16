"""v9.22: Enter (PC, incl. numeric keypad) / Return is a hotkey.
- Enter presses Continue wherever a Continue-type button shows: Start / teaching cards, rule cards, after-answer feedback
  (right or wrong), story steps, end screens.
- On a drill with Check, Enter presses Check when it is enabled; the next Enter presses Continue.
- One press never does both: auto-repeat is ignored and Enter stays ignored until the key is released.
- IME composition is ignored; retry blanks keep their own Enter (next blank, last blank checks); the keyboard still drops on Check.
"""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)

STATE = """(() => { const r = __app.run, e = r && __app.entry; return { run: !!r, i: r ? r.i : null, story: !!__app.story, shown: __app.story ? __app.story.shown : null,
  theme: !!(e && e.theme), intro: !!(e && e.intro), rule: !!(e && e.rule), kind: __app.ex && r && !r.answered ? __app.ex.kind : null,
  answered: !!(r && r.answered), go: !!document.getElementById('go'), next: !!document.getElementById('next'), check: !!document.getElementById('check'),
  fb: !!document.querySelector('.feedback'), stones: document.querySelectorAll('.stone').length, h1: (document.querySelector('main h1') || {}).textContent || '',
  fill: document.querySelectorAll('#fill .blank-in').length, act: document.activeElement ? document.activeElement.tagName + '#' + document.activeElement.id : null }; })()"""

async def st(pg): return await pg.evaluate(STATE)

async def key(pg, k='Enter', delay=60):
    await pg.keyboard.press(k, delay=delay); await pg.wait_for_timeout(120)

async def to_drill(pg, want):
    """walk the current lesson (Enter on cards / Continue) until a drill of kind in `want` is showing, unanswered"""
    for _ in range(60):
        s = await st(pg)
        if not s['run']: return None
        if s['kind'] in want and not (s['fill'] and 'nofill' in want): return s
        if s['go'] or s['next']:
            await key(pg); continue
        # answer it with a tap / click
        if s['kind'] == 'mc':
            await pg.evaluate("(() => { const a = __app.ex.answer; [...document.querySelectorAll('.opt')].find(o => o.textContent === a).click(); })()")
        elif s['kind'] == 'build': await pg.click('#skip')
        elif s['kind'] == 'speak': await pg.click('#skip')
        else:
            await pg.evaluate("(() => { const f = document.querySelector('#fill .blank-in') || document.getElementById('ans'); f.value = __app.ex.answers[0]; f.dispatchEvent(new Event('input', {bubbles: true})); })()")
            await pg.click('#check')
        await pg.wait_for_timeout(150)
    return None

TILES_OK = r"""(() => { const ex = __app.story && __app.story.tile && __app.story.tile.ex; if (!ex) return; const used = new Set();
  ex.answers[0].replace(/[¿?¡!.,;:“”"]/g, '').split(/\s+/).filter(Boolean).forEach(w => { const k = ex.tiles.findIndex((t, k) => t === w && !used.has(k) && document.querySelector('#tiles .tile[data-k="' + k + '"]:not(.used)'));
    if (k >= 0) { used.add(k); document.querySelector('#tiles .tile[data-k="' + k + '"]').click(); } }); })()"""

MC_OK = """(() => { const a = __app.ex.answer; const os = [...document.querySelectorAll('.opt')]; (os.find(o => o.textContent.trim() === String(a).trim()) || os.find(o => +o.dataset.k === __app.ex.options.indexOf(a))).click(); })()"""
BUILD_OK = TILES_OK.replace("__app.story && __app.story.tile && __app.story.tile.ex", "__app.ex")

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        ctx = await new_ctx(b, p, None, sr=False, device=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone, main.intro', timeout=15000); await pg.wait_for_timeout(500)
        check(await pg.evaluate("__app.version") == 'v9.22', 'version v9.22')
        await pg.evaluate("localStorage.setItem('spanish-app-state-v1', JSON.stringify(Object.assign(__app.state, {placementDone: true})))")
        await pg.reload(); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(500)

        # ---------- teaching / intro cards ----------
        await pg.evaluate("__app.openStone('u1', 0)"); await pg.wait_for_selector('#go'); await pg.wait_for_timeout(200)
        s = await st(pg); check(s['theme'], 'New words opens on the theme card (Start)')
        await key(pg); s = await st(pg)
        check(not s['theme'] and s['i'] == 1, f"Enter on the Start card moves on (i={s['i']})")
        # find a teaching card
        for _ in range(10):
            s = await st(pg)
            if s['intro']: break
            await key(pg)
        check(s['intro'] and s['go'], 'a teaching card (new word) with Continue is showing')
        i0 = s['i']; await pg.evaluate("document.activeElement && document.activeElement.blur()")
        await key(pg); s = await st(pg)
        check(s['i'] == i0 + 1, f"Enter on a teaching card presses Continue (i {i0} → {s['i']})")
        await key(pg, 'NumpadEnter') if ENGINE == 'chromium' else None

        # held key: keydown + repeats must act once
        for _ in range(10):
            s = await st(pg)
            if s['go']: break
            if s['next']: await key(pg); continue
            if s['kind'] == 'mc':
                await pg.evaluate("(() => { const a = __app.ex.answer; [...document.querySelectorAll('.opt')].find(o => o.textContent === a).click(); })()"); await pg.wait_for_timeout(100)
        s = await st(pg); i0 = s['i']
        await pg.keyboard.down('Enter'); await pg.wait_for_timeout(900); s1 = await st(pg); await pg.keyboard.up('Enter'); await pg.wait_for_timeout(100)
        check(s1['i'] == i0 + 1, f"holding Enter on a card moves on exactly once (i {i0} → {s1['i']})")

        # ---------- word-bank drill: Enter checks, next Enter continues ----------
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        s = await to_drill(pg, ('build',))
        check(s is not None, f'found a word-bank drill {s}')
        if s:
            i0 = s['i']
            await pg.evaluate("(() => { const ex = __app.ex; })()")
            # place the right tiles by tapping
            ans = await pg.evaluate("__app.ex.answers[0]"); tiles = await pg.evaluate("__app.ex.tiles")
            used = set()
            for w in re.sub(r'[¿?¡!.,;:“”"]', '', ans).split():
                for k, t in enumerate(tiles):
                    if k not in used and t == w and await pg.query_selector(f'#tiles .tile[data-k="{k}"]:not(.used)'):
                        used.add(k); await pg.click(f'#tiles .tile[data-k="{k}"]:not(.used)'); break
            await pg.evaluate("document.activeElement && document.activeElement.blur()")
            await key(pg); s = await st(pg)
            check(s['fb'] and s['next'] and s['i'] == i0, f"word bank: Enter presses Check, feedback shows, same drill (i={s['i']})")
            await key(pg); s = await st(pg)
            check(s['i'] != i0 or not s['run'], f"word bank: the next Enter presses Continue (i {i0} → {s['i']})")

        # ---------- typing drill: Enter checks; held Enter does not also continue ----------
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        s = await to_drill(pg, ('type', 'nofill'))
        check(s is not None and s['fill'] == 0, f'found a typing drill {s}')
        if s:
            i0 = s['i']
            # empty answer: Check disabled → Enter does nothing
            await pg.evaluate("(() => { const a = document.getElementById('ans'); a.value = ''; a.dispatchEvent(new Event('input', {bubbles: true})); a.focus(); })()")
            dis = await pg.evaluate("document.getElementById('check').disabled")
            await key(pg); s = await st(pg)
            check(dis and not s['fb'] and s['i'] == i0, f'empty typing drill (Check disabled): Enter does nothing (disabled={dis})')
            a = await pg.evaluate("__app.ex.answers[0]")
            await pg.evaluate("document.getElementById('ans').focus()"); await pg.keyboard.type(a)
            await pg.keyboard.down('Enter'); await pg.wait_for_timeout(900)
            s = await st(pg)
            check(s['fb'] and s['next'] and s['i'] == i0, f"typing: Enter checks; holding it does not also Continue (fb={s['fb']}, i {i0} → {s['i']})")
            await pg.keyboard.up('Enter'); await pg.wait_for_timeout(80)
            check(await pg.evaluate("document.activeElement.tagName") not in ('TEXTAREA', 'INPUT') or await pg.evaluate("document.activeElement.readOnly"), 'typing checked with Enter: keyboard behaviour unchanged (input blurred / read-only as before)')
            await key(pg); s = await st(pg)
            check(s['i'] != i0 or not s['run'], f"typing feedback: the next Enter presses Continue (i {i0} → {s['i']})")

            # wrong answer feedback also continues on Enter
            s = await to_drill(pg, ('type', 'nofill'))
            if s:
                i0 = s['i']
                await pg.evaluate("document.getElementById('ans').focus()"); await pg.keyboard.type('zzzz qqqq')
                await key(pg); s = await st(pg)
                miss = await pg.evaluate("!!document.querySelector('.feedback.miss')")
                check(miss and s['next'], f'wrong typing answer: Enter checks and shows the miss feedback (miss={miss})')
                await key(pg); s = await st(pg)
                check((s['i'] != i0 or not s['run']) and not s['fb'], f"wrong-answer feedback: Enter presses Continue (i {i0} → {s['i']})")

        # IME composition: Enter while composing is ignored
        s = await to_drill(pg, ('type', 'nofill'))
        if s:
            i0 = s['i']; a = await pg.evaluate("__app.ex.answers[0]")
            await pg.evaluate("(() => { const x = document.getElementById('ans'); x.value = __app.ex.answers[0]; x.dispatchEvent(new Event('input', {bubbles: true})); x.blur(); })()")
            await pg.evaluate("document.body.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', isComposing: true, bubbles: true}))"); await pg.wait_for_timeout(120)
            s = await st(pg); check(not s['fb'], 'Enter during IME composition does not check')
            await pg.evaluate("document.body.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}))"); await pg.wait_for_timeout(120)
            await pg.evaluate("document.body.dispatchEvent(new KeyboardEvent('keyup', {key: 'Enter', bubbles: true}))")
            s = await st(pg); check(s['fb'] and s['i'] == i0, 'a plain Enter keydown (focus outside the box) checks the typing drill')
            await key(pg)

        # ---------- picker feedback: Enter continues ----------
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        s = await to_drill(pg, ('mc',))
        if s:
            i0 = s['i']
            await pg.evaluate("(() => { const a = __app.ex.answer; [...document.querySelectorAll('.opt')].find(o => o.textContent !== a).click(); })()"); await pg.wait_for_timeout(120)
            s = await st(pg); check(s['next'] and s['i'] == i0, 'picker answered wrong: Continue showing')
            await pg.evaluate("document.activeElement && document.activeElement.blur()")
            await key(pg); s = await st(pg)
            check(s['i'] != i0 or not s['run'], f"picker feedback: Enter presses Continue (i {i0} → {s['i']})")

        # ---------- rule card ----------
        found = False
        units = await pg.evaluate("__app.content.sections.find(s => s.units).units")
        for u in units[:12]:
            await pg.evaluate(f"__app.openStone('{u}', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
            for _ in range(40):
                s = await st(pg)
                if not s['run']: break
                if s['rule']: found = True; break
                if s['go'] or s['next']: await key(pg); continue
                if s['kind'] == 'mc':
                    await pg.evaluate("(() => { const a = __app.ex.answer; [...document.querySelectorAll('.opt')].find(o => o.textContent === a).click(); })()")
                elif s['kind'] in ('build', 'speak'): await pg.click('#skip')
                else:
                    await pg.evaluate("(() => { const f = document.getElementById('ans') || document.querySelector('#fill .blank-in'); if (!document.getElementById('fill')) { f.value = __app.ex.answers[0]; f.dispatchEvent(new Event('input', {bubbles: true})); } })()")
                    if await pg.query_selector('#fill'): await pg.click('#skip')
                    else: await pg.click('#check')
                await pg.wait_for_timeout(100)
            if found: break
        check(found, 'found a grammar rule card')
        if found:
            i0 = (await st(pg))['i']
            await pg.evaluate("document.activeElement && document.activeElement.blur()")
            await key(pg); s = await st(pg)
            check(not s['rule'], f"rule card: Enter presses Continue (rule={s['rule']}, i {i0} → {s['i']})")

        # ---------- story ----------
        await pg.evaluate("__app.openStone('u2', 1)"); await pg.wait_for_selector('.story'); await pg.wait_for_timeout(300)
        steps = 0; sawfb = False
        for _ in range(40):
            s = await st(pg)
            if not s['story']: break
            if await pg.query_selector('#next'):
                if await pg.query_selector('.squestion .feedback'): sawfb = True
                before = s['shown']; await pg.evaluate("document.activeElement && document.activeElement.blur()")
                await key(pg); steps += 1
            elif await pg.query_selector('.squestion .opt'):
                await pg.evaluate("(() => { const os = [...document.querySelectorAll('.squestion .opt')], sq = __app.story, st = sq.u.story; const qs = st.qs.filter((q, k) => sq.answered[k] == null || (sq.missQ || []).includes(k)); const right = qs.map(q => q.o[0]); (os.find(o => right.includes(o.dataset.o)) || os[0]).click(); })()"); await pg.wait_for_timeout(150)
            elif await pg.query_selector('#check'):
                await pg.evaluate(TILES_OK); await pg.click('#check'); await pg.wait_for_timeout(150)
            elif await pg.query_selector('#skip'):
                await pg.click('#skip'); await pg.wait_for_timeout(300)
            else: break
        s = await st(pg)
        check(not s['story'] and s['stones'] > 0 and steps >= 3, f'story: Enter on every Continue / Finish story step walks through it to the path ({steps} Enter presses, question feedback seen={sawfb})')

        # ---------- lesson end: finish Word practice with right answers; Continue on the feedback is pressed with Enter ----------
        await pg.evaluate("__app.openStone('u1', 'w')"); await pg.wait_for_timeout(300)
        ended = False; enters = 0
        for _ in range(150):
            s = await st(pg)
            if not s['run']:
                ended = True; break
            if s['go'] or s['next']:
                await pg.evaluate("document.activeElement && document.activeElement.blur()"); await key(pg); enters += 1; continue
            if s['kind'] == 'mc':
                await pg.evaluate(MC_OK)
            elif s['kind'] == 'build':
                await pg.evaluate(BUILD_OK); await pg.click('#check')
            elif s['kind'] == 'speak': await pg.click('#skip')
            elif await pg.query_selector('#fill'):
                await pg.evaluate("""(() => { const pf = __app.ex.prefill; [...document.querySelectorAll('#fill .blank-in')].forEach(el => { el.value = pf.target[+el.dataset.i]; el.dispatchEvent(new Event('input', {bubbles: true})); }); })()""")
                await pg.keyboard.press('Enter'); await pg.wait_for_timeout(120)
            else:
                await pg.evaluate("(() => { const f = document.getElementById('ans'); f.value = __app.ex.answers[0]; f.dispatchEvent(new Event('input', {bubbles: true})); })()")
                await pg.evaluate("document.getElementById('ans').focus()"); await key(pg); continue
            await pg.wait_for_timeout(100)
        s = await st(pg)
        check(ended and s['stones'] > 0, f'Word practice finishes (right answers; Continue pressed with Enter {enters} times) and ends on the path')

        # ---------- end screen: unit test result (Back to path) ----------
        await pg.evaluate("__app.openStone('u1', 3)"); await pg.wait_for_timeout(300)
        for _ in range(150):
            s = await st(pg)
            if not s['run']: break
            if s['go'] or s['next']: await key(pg); continue
            if s['kind'] == 'mc': await pg.evaluate(MC_OK)
            elif s['kind'] == 'build':
                await pg.evaluate(BUILD_OK); await pg.click('#check')
            elif s['kind'] == 'speak': await pg.click('#skip')
            elif await pg.query_selector('#fill'):
                await pg.evaluate("""(() => { const pf = __app.ex.prefill; [...document.querySelectorAll('#fill .blank-in')].forEach(el => { el.value = pf.target[+el.dataset.i]; el.dispatchEvent(new Event('input', {bubbles: true})); }); })()""")
                await pg.keyboard.press('Enter'); await pg.wait_for_timeout(120)
            else:
                await pg.evaluate("(() => { const f = document.getElementById('ans'); f.value = __app.ex.answers[0]; f.dispatchEvent(new Event('input', {bubbles: true})); })()")
                await pg.evaluate("document.getElementById('ans').focus()"); await key(pg); continue
            await pg.wait_for_timeout(80)
        prim = await pg.evaluate("(() => { const b = document.querySelector('footer #home'); return b ? b.textContent : null; })()")
        check(prim is not None, f'unit test finished: end screen primary button {prim!r}')
        if prim:
            await pg.evaluate("document.activeElement && document.activeElement.blur()")
            await key(pg); s = await st(pg)
            check(s['stones'] > 0, f'test-end screen: Enter presses "{prim}" and goes back to the path')

        check(not errs, f'no page errors {errs[:3]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
