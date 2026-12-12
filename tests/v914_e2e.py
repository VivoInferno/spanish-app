"""v9.14 keyboard lift. The iOS keyboard (+ its ^ v ✓ bar) must never cover Check / I don't know / 🎤: the footer rides on top of it.
The visual viewport is faked before the app loads (a real EventTarget with height / offsetTop, as iOS reports it): the keyboard shrinks
visualViewport.height but not innerHeight. Checks: typing, dictation, flip card, translate, retry blanks; keyboard already up when the
next drill is drawn (proxy case, no resize event); panned viewport (offsetTop); landscape; small insets (browser chrome) ignored; close
resets; standalone-iPhone fallback when the viewport never reports the keyboard. Real-iPhone behaviour needs Colby's phone.
Screenshot (WebKit iPhone 15): screens/v914-keyboard-lift.png (a grey block marks where the keyboard is)."""
import asyncio, json, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
TOK = lambda t: [x for x in re.sub(r'[¿?¡!.,;:“”"]', '', t).split() if x]

FAKE_VV = """
(() => { class VV extends EventTarget { constructor() { super(); this.offsetTop = 0; this.offsetLeft = 0; this.scale = 1; this._d = 0; }
    get height() { return window.innerHeight - this._d; } get width() { return window.innerWidth; } }
  const vv = new VV(); Object.defineProperty(window, 'visualViewport', { configurable: true, get: () => vv });
  window.__kb = (h, top) => { vv._d = h + (top || 0); vv.offsetTop = top || 0; vv.dispatchEvent(new Event('resize')); vv.dispatchEvent(new Event('scroll')); };
  window.__kbQuiet = (h) => { vv._d = h; }; // the viewport changes but no event fires (keyboard was already up when the page was drawn)
})();
"""
STANDALONE = "Object.defineProperty(navigator, 'standalone', { get: () => true, configurable: true }); Object.defineProperty(navigator, 'userAgent', { get: () => 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1', configurable: true });"

GEOM = """(() => { const f = document.querySelector('footer').getBoundingClientRect(), a = document.getElementById('ans') || document.getElementById('fill') || {getBoundingClientRect: () => ({bottom: 0, top: 0})};
  const btn = [...document.querySelectorAll('footer .btn')].map(b => { const r = b.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom)]; });
  return { fb: Math.round(f.bottom), ft: Math.round(f.top), ab: Math.round(a.getBoundingClientRect().bottom), at: Math.round(a.getBoundingClientRect().top), ih: innerHeight, kb: getComputedStyle(document.documentElement).getPropertyValue('--kb').trim(), cls: document.documentElement.classList.contains('kb-up'), btn }; })()"""

async def new_page(b, p, V, standalone=False, fake=True):
    ctx = await new_ctx(b, p, V, sr=True)
    if fake: await ctx.add_init_script(FAKE_VV)
    if standalone: await ctx.add_init_script(STANDALONE)
    pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
    return ctx, pg, errs

async def start(pg, ents):
    await pg.evaluate("__app.state.settings.autoAdvance = false; __app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
    await pg.evaluate(f"(() => {{ const r = __app.run; r.queue = {json.dumps(ents)}; r.i = 0; r.done = new Set(); r.firstDone = {{}}; r.focus = null; __app.nextCard(); }})()"); await pg.wait_for_timeout(250)

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx, pg, errs = await new_page(b, p, V)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.19' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'v9.13 data → v9.14 losslessly (items, path, daily, streak)')
        ids = await pg.evaluate("__app.content.units[0].words.map(w => w.id)")
        mk = lambda ex, k: {'id': 'w:' + ids[k], 'ex': ex}
        KB = 336

        async def lift_check(label):
            await pg.evaluate(f"__kb({KB})"); await pg.wait_for_timeout(120)
            g = await pg.evaluate(GEOM)
            ok_ = g['fb'] <= g['ih'] - KB + 1 and g['fb'] >= g['ih'] - KB - 3 and g['kb'] == f'{KB}px' and g['cls'] and all(x[1] <= g['ih'] - KB + 1 for x in g['btn'])
            check(ok_, f"{label}: with the keyboard up ({KB}px) the footer buttons sit right above it ({g['fb']} vs {g['ih'] - KB}), --kb={g['kb']}")
            check(g['ab'] <= g['ft'] - 2 or g['ab'] == 0, f"{label}: the input is not hidden by the footer (input bottom {g['ab']}, footer top {g['ft']})")
            await pg.evaluate("__kb(0)"); await pg.wait_for_timeout(120)
            g = await pg.evaluate(GEOM)
            check(g['fb'] == g['ih'] and g['kb'] == '0px' and not g['cls'], f"{label}: keyboard closed, footer back at the bottom ({g['fb']}/{g['ih']}, --kb={g['kb']})")

        # ---- every keyboard drill type ----
        await start(pg, [mk('en2es', 0), mk('flip', 1), mk('listenS', 2), mk('cloze', 3), mk('pick', 4)])
        await lift_check('translate')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback'); await pg.click('#next'); await pg.wait_for_timeout(150)
        check(await pg.evaluate("!!__app.ex.flip"), 'flip card drill')
        await lift_check('flip card')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback'); await pg.click('#next'); await pg.wait_for_timeout(150)
        check(await pg.evaluate("!!__app.ex.dict"), 'dictation drill')
        await lift_check('dictation')
        # lifted footer buttons still work (tap Check from the lifted position)
        await pg.evaluate(f"__kb({KB})"); await pg.wait_for_timeout(100)
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        check(True, 'Check works while lifted')
        await pg.evaluate("__kb(0)")

        # ---- keyboard already up when the next drill is drawn (hidden proxy case): no resize event fires, the render itself re-measures ----
        await start(pg, [mk('pick', 0), mk('en2es', 1)])
        ans = await pg.evaluate("__app.ex.answer"); await pg.evaluate(f"__kb({KB})"); await pg.click(f".opt:text-is({json.dumps(ans, ensure_ascii=False)})"); await pg.wait_for_selector('#fb .feedback')
        await pg.evaluate("__kbQuiet(%d)" % KB)   # iOS already had the keyboard up (proxy) when the next drill appears: no event follows
        await pg.evaluate("document.getElementById('next').click()"); await pg.wait_for_timeout(300)
        g = await pg.evaluate(GEOM)
        check(await pg.evaluate("__app.ex.kind") == 'type' and g['fb'] <= g['ih'] - KB + 1 and g['kb'] == f'{KB}px', f'new typing drill drawn with the keyboard already up: lifted with no resize event ({g["fb"]} vs {g["ih"] - KB}, --kb={g["kb"]})')
        await pg.evaluate("__kb(0)"); await pg.wait_for_timeout(100)

        # ---- retry blanks ----
        cands = await pg.evaluate("__app.content.units.flatMap(u => u.sentences).filter(s => { const n = s.es.replace(/[¿?¡!.,;:“”\"]/g, '').split(/\\s+/).length; return n >= 5 && n <= 7; })")
        sent = cands[3]
        await start(pg, [{'id': 'w:' + sent['k'], 'ex': 'listenS', 'sent': sent}])
        at = TOK(await pg.evaluate("__app.ex.answers[0]")); bad = at[:]; bad[1] = 'zzzz'; bad[-1] = 'qqqq'
        await pg.fill('#ans', ' '.join(bad)); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        await pg.evaluate(f"__kb({KB})"); await pg.evaluate("document.getElementById('next').click()"); await pg.wait_for_timeout(300)
        check(await pg.evaluate("document.querySelectorAll('#fill .blank-in').length") == 2, 'retry with 2 inline blanks')
        g = await pg.evaluate(GEOM)
        check(g['fb'] <= g['ih'] - KB + 1 and g['ab'] <= g['ft'] - 2, f'retry blanks: lifted footer ({g["fb"]} vs {g["ih"] - KB}) and blanks stay visible (bottom {g["ab"]} < footer top {g["ft"]})')
        if ENGINE == 'webkit':
            await pg.evaluate(f"(() => {{ const d = document.createElement('div'); d.id = 'fakekb'; d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:{KB}px;background:#cfd3d9;z-index:1;display:flex;align-items:center;justify-content:center;color:#555;font:600 16px sans-serif'; d.textContent = 'iOS keyboard (simulated, {KB}px)'; document.body.appendChild(d); }})()")
            await pg.wait_for_timeout(300); await pg.screenshot(path=f'{OUT}/v914-keyboard-lift.png')
            await pg.evaluate("document.getElementById('fakekb').remove()")
        # a retry blank that is the LAST thing on a long page: Enter still submits (blue Return = Check)
        await pg.keyboard.type(at[1]); await pg.keyboard.press('Space'); await pg.keyboard.type(at[-1]); await pg.keyboard.press('Enter'); await pg.wait_for_selector('#fb .feedback.good', timeout=3000)
        check(True, 'Return on the last blank still checks while the keyboard is lifted')
        await pg.evaluate("__kb(0)")

        # ---- panned visual viewport (iOS scrolls it when the keyboard opens) ----
        await start(pg, [mk('en2es', 0)])
        await pg.evaluate(f"__kb({KB}, 60)"); await pg.wait_for_timeout(120)
        g = await pg.evaluate(GEOM)
        check(g['kb'] == f'{KB}px' and g['fb'] <= g['ih'] - KB + 1, f'panned viewport (offsetTop 60): inset counts the pan, footer above keyboard ({g["fb"]} vs {g["ih"] - KB})')
        # browser chrome (URL bar) change is not a keyboard
        await pg.evaluate("__kb(30)"); await pg.wait_for_timeout(100)
        g = await pg.evaluate(GEOM); check(g['kb'] == '0px' and g['fb'] == g['ih'], f'a 30px viewport change is browser chrome, not a keyboard ({g["kb"]})')
        # landscape
        await pg.evaluate("__kb(0)")
        vp = pg.viewport_size; await pg.set_viewport_size({'width': vp['height'], 'height': vp['width']}); await pg.wait_for_timeout(300)
        await pg.evaluate("__kb(190)"); await pg.wait_for_timeout(150)
        g = await pg.evaluate(GEOM); check(g['fb'] <= g['ih'] - 190 + 1 and g['kb'] == '190px', f'landscape keyboard (190px): footer above it ({g["fb"]} vs {g["ih"] - 190})')
        await pg.evaluate("__kb(0)"); await pg.set_viewport_size(vp); await pg.wait_for_timeout(300)
        g = await pg.evaluate(GEOM); check(g['fb'] == g['ih'] and not g['cls'], 'back to portrait, keyboard closed: footer at the bottom')
        # non-keyboard screens never get stuck lifted
        await pg.evaluate("__kb(0)"); await pg.click('#quit'); await pg.wait_for_selector('.stone')
        check(await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--kb').trim()") == '0px', 'home screen: no lift')
        check(not errs, f'no page errors {errs[:3]}')
        await ctx.close()

        # ---- Duolingo-style flow: Check grey until typed, keyboard drops on Check, sheet with Continue, keyboard rises on Continue ----
        ctx, pg, errs = await new_page(b, p, V)
        await start(pg, [mk('cloze', 2), mk('en2es', 0), mk('pick', 1), mk('en2es', 3)])
        await pg.evaluate("__kb(336)"); await pg.wait_for_timeout(100)
        check(await pg.evaluate("document.getElementById('check').disabled"), 'cloze: Check is grey until something is typed')
        check(await pg.evaluate("!!document.querySelector('#clozeCard input.cz-in') && !!document.getElementById('skip')"), 'cloze: inline blank in the card, skip link')
        await pg.fill('#ans', 'x'); check(not await pg.evaluate("document.getElementById('check').disabled"), 'Check turns on after the first letter')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good')
        act = await pg.evaluate("document.activeElement.tagName")
        check(act not in ('INPUT', 'TEXTAREA'), f'Check blurs the input so the keyboard drops ({act})')
        g = await pg.evaluate("(() => { const f = document.querySelector('footer'); return { sheet: f.classList.contains('sheet'), good: f.classList.contains('ok'), nice: /Nice job!/.test(f.textContent), mean: /Meaning:/.test(f.textContent), next: !!f.querySelector('#next'), card: !!document.querySelector('#clozeCard.res-good') }; })()")
        check(all(g.values()), f'feedback sheet in the footer: Nice job!, Meaning:, Continue, green card ({g})')
        await pg.evaluate("__kb(0)"); await pg.wait_for_timeout(150)
        await pg.click('#next'); await pg.wait_for_timeout(80)
        act = await pg.evaluate("document.activeElement.id")
        check(act == 'ans', f'Continue → next typing drill: keyboard rises with it (focus on #ans: {act})')
        check(await pg.evaluate("document.getElementById('check').disabled"), 'translate drill: Check grey again')
        await pg.fill('#ans', 'zzzz qqq'); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.miss')
        g = await pg.evaluate("(() => { const f = document.querySelector('footer'); return { sheet: f.classList.contains('sheet'), bad: f.classList.contains('bad'), miss: !!document.querySelector('#ans.res-miss'), next: !!f.querySelector('#next') }; })()")
        check(all(g.values()), f'wrong answer: red sheet with Continue, card marked ({g})')
        # auto-advance is not used when the next drill is a typing drill (a timer is not a tap, iOS would not raise the keyboard)
        await pg.click('#quit'); await pg.wait_for_selector('.stone')
        await start(pg, [mk('en2es', 0), mk('en2es', 1)]); await pg.evaluate("__app.state.settings.autoAdvance = true")
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good'); await pg.wait_for_timeout(1500)
        check(await pg.locator('#fb .feedback.good').count() == 1 and await pg.evaluate("document.activeElement.id") == 'next', 'correct answer, next is typing: no auto-advance, Continue waits')
        await ctx.close()

        # ---- fallback: standalone iPhone whose viewport never reports the keyboard (nothing resizes) ----
        ctx, pg, errs = await new_page(b, p, V, standalone=True)
        await start(pg, [mk('en2es', 0)])
        await pg.wait_for_timeout(1300)
        g = await pg.evaluate(GEOM)
        exp = round(min(g['ih'] * 0.4, 340))
        check(g['kb'] == f'{exp}px' and g['fb'] <= g['ih'] - exp + 1, f'standalone iPhone, viewport silent, text field focused: footer lifted by an estimated keyboard ({g["kb"]})')
        await pg.click('#quit'); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(300)
        check(await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--kb').trim()") == '0px', 'fallback releases when the keyboard goes away')
        await start(pg, [mk('pick', 0)]); await pg.wait_for_timeout(1300)
        check(await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--kb').trim()") == '0px', 'picker drill (no keyboard): no fallback lift')
        await ctx.close()
        # a normal (non-standalone) page whose viewport is silent is never lifted by a guess
        ctx, pg, errs = await new_page(b, p, V)
        await start(pg, [mk('en2es', 0)]); await pg.wait_for_timeout(1300)
        check(await pg.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--kb').trim()") == '0px', 'desktop / browser tab: no guessing')
        await ctx.close(); await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
