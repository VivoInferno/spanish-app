"""v9.21 drag-and-drop in word-bank (sentence builder) drills: drag a bank tile into any gap of the answer line (middle, start),
move a placed tile, drag a placed tile back to the bank / off the line, taps unchanged, a shaky tap is still a tap,
long-press "Not a priority" still works, prefilled retry words stay fixed, no page scroll while dragging, Check never moves,
grading uses the order in the line. Runs with touch pointers on Chromium (CDP touch) and mouse-style pointer drags on WebKit (iPhone 15).
Screenshot: screens/v920-drag.png (WebKit iPhone 15, mid-drag)."""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
TOK = lambda t: [x for x in re.sub(r'[¿?¡!.,;:“”"]', '', t).split() if x]

class Ptr:
    """pointer drags: real touch events on Chromium, mouse pointers elsewhere"""
    def __init__(self, pg, engine):
        self.pg, self.touch, self.cdp = pg, engine == 'chromium', None
    async def setup(self):
        if self.touch: self.cdp = await self.pg.context.new_cdp_session(self.pg)
    async def down(self, x, y):
        if self.touch: await self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchStart', 'touchPoints': [{'x': x, 'y': y}]})
        else: await self.pg.mouse.move(x, y); await self.pg.mouse.down()
    async def move(self, x, y, steps=8):
        if self.touch:
            x0, y0 = self.last
            for i in range(1, steps + 1):
                await self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchMove', 'touchPoints': [{'x': x0 + (x - x0) * i / steps, 'y': y0 + (y - y0) * i / steps}]})
                await self.pg.wait_for_timeout(16)
        else: await self.pg.mouse.move(x, y, steps=steps)
        self.last = (x, y)
    async def up(self):
        if self.touch: await self.cdp.send('Input.dispatchTouchEvent', {'type': 'touchEnd', 'touchPoints': []})
        else: await self.pg.mouse.up()
    async def press(self, x, y):
        self.last = (x, y); await self.down(x, y)

async def center(pg, sel):
    b = await pg.locator(sel).first.bounding_box(); return b['x'] + b['width'] / 2, b['y'] + b['height'] / 2, b

async def bank_tile(pg, word):
    return await pg.evaluate("(w) => { const t = [...document.querySelectorAll('#tiles .tile:not(.used)')].find(x => x.textContent === w); return t ? +t.dataset.k : -1; }", word)

async def line_state(pg):
    return await pg.evaluate("[...document.getElementById('line').children].map(c => c.classList.contains('slot') ? '_' : c.textContent)")

async def gap_point(pg, idx, lift):
    """a point whose floating-tile centre lands in gap idx of the answer line (0 = before the first tile, n = after the last)"""
    return await pg.evaluate("""([idx, lift]) => { const l = document.getElementById('line'), ks = [...l.children];
      const R = e => e.getBoundingClientRect(); let x, y;
      if (!ks.length) { const r = R(l); x = r.left + 20; y = r.top + 28; }
      else if (idx <= 0) { const r = R(ks[0]); x = r.left - 5; y = (r.top + r.bottom) / 2; }
      else if (idx >= ks.length) { const r = R(ks[ks.length - 1]); x = r.right + 5; y = (r.top + r.bottom) / 2; }
      else { const a = R(ks[idx - 1]), b = R(ks[idx]); if (Math.abs(a.top - b.top) < 5) x = (a.right + b.left) / 2; else x = b.left - 5; y = (b.top + b.bottom) / 2; }
      return [x, y + lift]; }""", [idx, lift])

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
        check(await pg.evaluate("__app.version") == 'v9.21' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'v9.19-era data → v9.21 losslessly (items, path, daily, streak)')
        ptr = Ptr(pg, ENGINE); await ptr.setup(); LIFT = 0  # aim is the pointer itself; the floating tile floats above it
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
        cands = await pg.evaluate("__app.content.units.flatMap(u => u.sentences).filter(s => { const n = s.es.replace(/[¿?¡!.,;:“”\"]/g, '').split(/\\s+/).length; return n >= 5 && n <= 7; })")

        async def force(sent, ex='build'):
            if not await pg.evaluate("__app.run"):  # lesson finished: open it again
                await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(250)
                while await pg.evaluate("!!(__app.entry && (__app.entry.rule || __app.entry.theme))"): await pg.click('#go'); await pg.wait_for_timeout(150)
            await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; delete r.firstDone['w:{sent['k']}']; r.queue[r.i] = {{ id: 'w:{sent['k']}' }}; __app.forceEx('{ex}', {json.dumps(sent)}); }})()")
            await pg.wait_for_timeout(150)
        picked = None
        for sent in cands:
            await force(sent)
            if not await pg.evaluate("(__app.ex.orders || []).length"): picked = sent; break
        sent = picked; toks = TOK(sent['es']); n = len(toks)
        check(n >= 5, f'test sentence ({n} words): {toks}')

        async def tap_word(word):
            k = await bank_tile(pg, word); assert k >= 0, word
            await pg.click(f'#tiles .tile[data-k="{k}"]'); await pg.wait_for_timeout(300)
        async def drag(sel, to, mid_cb=None, shaky=0):
            x0, y0, _ = await center(pg, sel)
            await ptr.press(x0, y0)
            if shaky: await ptr.move(x0 + shaky, y0 + 1, steps=2)
            await ptr.move(*to)
            await pg.wait_for_timeout(60)
            info = None
            if mid_cb: info = await mid_cb()
            await ptr.up(); await pg.wait_for_timeout(450)
            return info
        async def drag_bank_to_gap(word, idx, mid_cb=None):
            k = await bank_tile(pg, word); assert k >= 0, f'no bank tile {word}'
            return await drag(f'#tiles .tile[data-k="{k}"]', await gap_point(pg, idx, LIFT), mid_cb)
        boxes = lambda: pg.evaluate("(() => { const r = e => { const b = e.getBoundingClientRect(); return [Math.round(b.top), Math.round(b.left), Math.round(b.width)]; }; return { check: r(document.getElementById('check')), tiles: r(document.getElementById('tiles')), sy: scrollY, ms: document.querySelector('#app > main') ? document.querySelector('#app > main').scrollTop : 0 }; })()")

        # ---------- 1. tap still adds to the end ----------
        for t in [toks[0], toks[2], toks[3]]: await tap_word(t)
        check(await line_state(pg) == [toks[0], toks[2], toks[3]], f'taps add to the end: {await line_state(pg)}')

        # ---------- 2. drag a bank tile into the middle ----------
        b0 = await boxes()
        async def mid():
            return await pg.evaluate("({ fl: !!document.querySelector('.tile-float'), caret: !!document.querySelector('.drop-caret'), lifted: document.querySelectorAll('#tiles .tile.lifted').length, body: document.body.classList.contains('tile-dragging'), ta: getComputedStyle(document.querySelector('#tiles .tile:not(.used)')).touchAction })") | {'box': await boxes()}
        m = await drag_bank_to_gap(toks[1], 1, mid)
        check(m['fl'] and m['caret'] and m['lifted'] == 1 and m['body'], f'mid-drag: floating tile, insertion caret, grey placeholder in the bank ({m})')
        check(m['ta'] == 'none', f"tiles have touch-action: none ({m['ta']})")
        check(m['box']['check'] == b0['check'] and m['box']['sy'] == 0 and m['box']['ms'] == b0['ms'], f'while dragging: Check button and bank stay put, nothing scrolls ({b0} -> {m["box"]})')
        check(await line_state(pg) == toks[:4], f'bank tile dropped into the middle lands there: {await line_state(pg)}')
        check(await pg.evaluate("document.querySelectorAll('.tile-float, .drop-caret').length") == 0 and not await pg.evaluate("document.body.classList.contains('tile-dragging')"), 'after the drop the floating tile and caret are gone')
        b1 = await boxes()
        check(b1['tiles'] == b0['tiles'] and b1['check'] == b0['check'], 'bank never moved (placeholder left behind)')

        # ---------- 3. drag a bank tile to the start ----------
        await drag_bank_to_gap(toks[4], 0)
        check(await line_state(pg) == [toks[4]] + toks[:4], f'bank tile dropped at the start: {await line_state(pg)}')

        # ---------- 4. reorder a placed tile: move the first word to the end ----------
        k4 = await pg.evaluate("(w) => +[...document.querySelectorAll('#line .tile')].find(x => x.textContent === w).dataset.k", toks[4])
        await drag(f'#line .tile[data-k="{k4}"]', await gap_point(pg, 5, LIFT))
        check(await line_state(pg) == toks[:5], f'placed tile dragged to the end reorders the line: {await line_state(pg)}')

        # ---------- 5. grading uses the new order ----------
        await tap_word(toks[5])
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback', timeout=5000)
        res = await pg.evaluate("__app.ex && __app.ex.res")
        check(res and res['result'] in ('exact', 'accent', 'agree'), f'Check grades the line in its current order: correct ({res})')
        await pg.click('#next'); await pg.wait_for_timeout(200)

        # wrong order built by dragging is graded wrong
        await force(sent)
        for t in toks[1:]: await tap_word(t)
        await drag_bank_to_gap(toks[0], len(toks) - 1)
        check(await line_state(pg) == toks[1:] + [toks[0]], f'first word dragged to the end: {await line_state(pg)}')
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback')
        check(await pg.query_selector('#fb .feedback.miss') is not None, 'a wrong order made by dragging is graded wrong')

        # ---------- 6. prefilled retry words stay fixed; new tiles can be dropped into the blank ----------
        async def go_retry():
            await pg.click('#next'); await pg.wait_for_timeout(80)
            await pg.evaluate("(() => { const r = __app.run; r.i = r.queue.length - 1; __app.nextCard(); })()"); await pg.wait_for_timeout(300)
        await force(sent)
        j = 2
        decoy = await pg.evaluate("(() => { const ts = __app.ex.tiles; return ts.find(x => !" + json.dumps(toks) + ".some(t => t.toLowerCase() === x.toLowerCase())); })()")
        for t in toks[:j] + [decoy] + toks[j + 1:]: await tap_word(t)
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss'); await go_retry()
        st = await line_state(pg)
        check(await pg.evaluate("__app.entry.retry") == 1 and st.count('_') == 1 and st[j] == '_', f'retry with prefilled words: {st}')
        locked_before = await line_state(pg)
        kl = await pg.evaluate("+document.querySelector('#line .tile.locked').dataset.k")
        await drag(f'#line .tile[data-k="{kl}"]', await gap_point(pg, n, LIFT))
        check(await line_state(pg) == locked_before, 'dragging a prefilled (locked) word does nothing')
        sb = await pg.locator('#line .slot').first.bounding_box()
        kk = await bank_tile(pg, toks[j])
        await drag(f'#tiles .tile[data-k="{kk}"]', (sb['x'] + sb['width'] / 2, sb['y'] + sb['height'] / 2 + LIFT))
        check(await line_state(pg) == toks, f'the missing word dragged into the blank between the fixed words: {await line_state(pg)}')
        await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        check(True, 'retry graded correct after the drag')
        await pg.click('#next'); await pg.wait_for_timeout(200)

        # ---------- 7. drag a placed tile back to the bank, and off the line ----------
        await force(sent)
        for t in toks[:3]: await tap_word(t)
        k1 = await pg.evaluate("(w) => +[...document.querySelectorAll('#line .tile')].find(x => x.textContent === w).dataset.k", toks[1])
        tb = await center(pg, '#tiles')
        await drag(f'#line .tile[data-k="{k1}"]', (tb[0], tb[1]))
        st = await line_state(pg)
        back = await pg.evaluate(f"!document.querySelector('#tiles .tile[data-k=\"{k1}\"]').classList.contains('used')")
        check(st == [toks[0], toks[2]] and back, f'placed tile dragged back to the bank returns to its placeholder: {st}')
        k0 = await pg.evaluate("(w) => +[...document.querySelectorAll('#line .tile')].find(x => x.textContent === w).dataset.k", toks[0])
        lb = await pg.locator('#line').bounding_box()
        await drag(f'#line .tile[data-k="{k0}"]', (lb['x'] + lb['width'] / 2, lb['y'] - 60))
        check(await line_state(pg) == [toks[2]], f'placed tile dragged off the answer line returns to the bank: {await line_state(pg)}')
        # tap a placed tile still sends it back
        await pg.click('#line .tile'); await pg.wait_for_timeout(300)
        check(await line_state(pg) == [], 'tapping a placed tile still sends it back')
        # bank tile dropped outside the line stays in the bank
        kk = await bank_tile(pg, toks[0]); lb = await pg.locator('#line').bounding_box()
        await drag(f'#tiles .tile[data-k="{kk}"]', (lb['x'] + lb['width'] / 2, lb['y'] - 60))
        check(await line_state(pg) == [], 'a bank tile dropped outside the line stays in the bank')

        # ---------- 8. a shaky tap is still a tap; long-press still opens the word menu ----------
        kk = await bank_tile(pg, toks[0]); x0, y0, _ = await center(pg, f'#tiles .tile[data-k="{kk}"]')
        await ptr.press(x0, y0); await ptr.move(x0 + 4, y0 + 2, steps=2); await ptr.up(); await pg.wait_for_timeout(350)
        check(await line_state(pg) == [toks[0]], f'a tap that wobbles ~4 px still adds to the end: {await line_state(pg)}')
        ks = await pg.evaluate("[...document.querySelectorAll('#tiles .tile[data-lp]:not(.used)')].filter(t => /^[a-záéíóúñü]+$/i.test(t.textContent)).map(t => +t.dataset.k)")
        x0, y0, _ = await center(pg, f'#tiles .tile[data-k="{ks[0]}"]')
        await ptr.press(x0, y0); await pg.wait_for_timeout(750)
        menu = await pg.query_selector('.wmenu-backdrop') is not None
        await ptr.move(x0, y0 - 120, steps=6); await ptr.up(); await pg.wait_for_timeout(350)
        check(menu and await line_state(pg) == [toks[0]], f'press and hold still (500 ms) opens the "Not a priority" menu; moving afterwards does not drag ({menu})')
        if menu: await pg.click('#wm-cancel'); await pg.wait_for_timeout(150)

        # ---------- 9. English-target builder (buildEn) ----------
        en_sent = None
        for c in cands:
            await force(c, 'buildEn')
            if await pg.evaluate("__app.ex.kind === 'build' && __app.ex.opts.lang === 'en'"): en_sent = c; break
        if en_sent:
            et = TOK(en_sent['en'])
            for t in [et[0], et[1]]: await tap_word(t)
            if len(et) > 2:
                await drag_bank_to_gap(et[2], 0)
                check(await line_state(pg) == [et[2], et[0], et[1]], f'buildEn: bank tile dragged to the start: {await line_state(pg)}')
        else: check(False, 'no buildEn drill found')

        # ---------- 10. screenshot mid-drag (WebKit iPhone) ----------
        await force(sent)
        for t in [toks[0], toks[2], toks[3]]: await tap_word(t)
        k = await bank_tile(pg, toks[1]); x0, y0, _ = await center(pg, f'#tiles .tile[data-k="{k}"]')
        await ptr.press(x0, y0); await ptr.move(*(await gap_point(pg, 1, LIFT))); await pg.wait_for_timeout(150)
        await pg.screenshot(path=shot('v920-drag'))
        await ptr.up(); await pg.wait_for_timeout(400)
        check(await line_state(pg) == toks[:4], f'screenshot drag dropped into the middle: {await line_state(pg)}')
        check(not errs, f'no page errors {errs}')
        await b.close()
    print('ALL OK' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)
asyncio.run(main())
