"""v9.15 regression: (1) "vibrates like crazy": the v9.14 keyboard lift measured AND scrolled the page from every visualViewport scroll/resize event,
and its own scrollBy fired another one, so the page jittered while the keyboard was up. Idle on a typing drill + one Check must cause only a handful
of measures / renders, no page scrolls and (almost) no haptic calls. (2) The whole app is locked: html/body fixed, the page never scrolls; only
<main> may scroll inside the fixed frame when it cannot fit. (3) Check stays frozen above the keyboard while typing (header visible, scroll 0),
and is re-measured only when the keyboard really opens/closes (> 100 px). Real-iPhone behaviour needs Colby's phone."""
import asyncio, json, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
v914 = open(os.path.join(HERE, 'v914_e2e.py')).read()
exec(v914[v914.index('FAKE_VV = '):v914.index('STANDALONE = ')])
exec(v914[v914.index('async def new_page'):v914.index('async def main():')])
TOK = None
# counters + a pessimistic iOS: every programmatic page scroll also fires a visualViewport scroll event
COUNT = """
(() => { window.__c = { vib: 0, sby: 0, sto: 0, renders: 0 };
  const v = navigator.vibrate; navigator.vibrate = function () { window.__c.vib++; return true; };
  const sb = window.scrollBy.bind(window); window.scrollBy = function () { window.__c.sby++; sb.apply(null, arguments); window.visualViewport.dispatchEvent(new Event('scroll')); };
  const st = window.scrollTo.bind(window); window.scrollTo = function () { window.__c.sto++; st.apply(null, arguments); };
  document.addEventListener('DOMContentLoaded', () => { new MutationObserver(m => { m.forEach(x => { if (x.target.id === 'app') window.__c.renders++; }); }).observe(document.getElementById('app'), { childList: true }); });
})();
"""
RECT = """(() => { const r = s => { const e = document.querySelector(s); if (!e) return null; const b = e.getBoundingClientRect(); return [Math.round(b.top), Math.round(b.bottom)]; };
  return { top: r('.topbar'), foot: r('footer'), check: r('#check'), card: r('main'), sy: scrollY, ih: innerHeight, kb: getComputedStyle(document.documentElement).getPropertyValue('--kb').trim() }; })()"""
async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx = await new_ctx(b, p, V, sr=True); await ctx.add_init_script(FAKE_VV); await ctx.add_init_script(COUNT)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(500)
        check(await pg.evaluate("__app.version") == 'v9.17', 'version v9.15')
        # ---- (2) app-wide lock ----
        L = await pg.evaluate("""(() => { const cs = e => getComputedStyle(e); const h = cs(document.documentElement), bd = cs(document.body), m = document.querySelector('#app > main');
          const hh = document.querySelector('.home-head').getBoundingClientRect();
          return { hp: h.position, bp: bd.position, ho: h.overflow, bo: bd.overflow, ob: h.overscrollBehaviorY, mo: cs(m).overflowY, moc: cs(m).overscrollBehaviorY, mscroll: m.scrollHeight > m.clientHeight, headTop: Math.round(hh.top),
            doc: document.scrollingElement.scrollHeight <= innerHeight + 1 }; })()""")
        check(L['hp'] == 'fixed' and L['bp'] == 'fixed' and L['ho'] == 'hidden' and L['bo'] == 'hidden' and L['ob'] == 'none', f'html/body fixed + overflow hidden + overscroll none ({L})')
        check(L['mo'] == 'auto' and L['moc'] == 'contain' and L['mscroll'], 'home path: <main> is the one inner scroll area (overscroll contain)')
        await pg.evaluate("window.scrollTo(0, 400); document.documentElement.scrollTop = 400; document.body.scrollTop = 400"); await pg.wait_for_timeout(150)
        check(await pg.evaluate("scrollY") == 0 and (await pg.evaluate("document.querySelector('.home-head').getBoundingClientRect().top")) == 0, 'the page cannot be scrolled; the home header stays at the top')
        await pg.evaluate("document.querySelector('#app > main').scrollTop = 600"); await pg.wait_for_timeout(100)
        check(await pg.evaluate("document.querySelector('#app > main').scrollTop") > 100 and await pg.evaluate("document.querySelector('.home-head').getBoundingClientRect().top") == 0, 'the unit path scrolls inside the frame; the header does not move')
        await pg.evaluate("__app.renderProgress && __app.renderProgress()") if False else None
        await pg.click('#prog'); await pg.wait_for_timeout(250)
        check(await pg.evaluate("(() => { const m = document.querySelector('#app > main'); return m.scrollHeight > m.clientHeight && getComputedStyle(m).overflowY === 'auto' && document.querySelector('.topbar').getBoundingClientRect().top >= 0; })()"), 'progress/settings: inner scroll area, topbar fixed')
        await pg.click('#back'); await pg.wait_for_selector('.stone')
        # ---- drills never scroll ----
        ids = await pg.evaluate("__app.content.units[0].words.map(w => w.id)")
        mk = lambda ex, k: {'id': 'w:' + ids[k], 'ex': ex}
        await start(pg, [mk('en2es', 0), mk('flip', 1), mk('listenS', 2), mk('cloze', 3), mk('pick', 4)])
        KB = 336
        names = ['translate', 'flip', 'dictation', 'cloze', 'pick']
        for i, n in enumerate(names):
            if i:
                await pg.evaluate("document.getElementById('next') && document.getElementById('next').click()"); await pg.wait_for_timeout(250)
            kind = await pg.evaluate("document.activeElement && (document.activeElement.tagName === 'TEXTAREA' || document.activeElement.tagName === 'INPUT')")
            if kind: await pg.evaluate(f"__kb({KB})"); await pg.wait_for_timeout(200)
            ns = await pg.evaluate("(() => { const m = document.querySelector('#app > main'); return m.scrollHeight - m.clientHeight; })()")
            check(ns <= 1, f'{n} drill{" with keyboard up" if kind else ""}: nothing to scroll (overflow {ns}px)')
            # answer it so the next one appears
            await pg.evaluate("window.__kb(0)") if False else None
            t = await pg.evaluate("document.getElementById('ans') ? 'ans' : document.querySelector('.cz-in') ? 'cz' : document.querySelector('.opt') ? 'opt' : 'x'")
            if t in ('ans', 'cz'):
                a = await pg.evaluate("__app.ex.answers[0]")
                await pg.fill('#ans' if t == 'ans' else '.cz-in', a); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback'); await pg.evaluate("__kb(0)")
            elif t == 'opt':
                ans = await pg.evaluate("__app.ex.answer"); await pg.click(f".opt:text-is({json.dumps(ans, ensure_ascii=False)})"); await pg.wait_for_selector('#fb .feedback')
            else: break
        # ---- (3) typing with the keyboard up: Check frozen ----
        await pg.click('#quit'); await pg.wait_for_selector('.stone')
        await start(pg, [mk('en2es', 0), mk('en2es', 1)])
        await pg.evaluate("window.__c.vib = 0; window.__c.sby = 0; window.__c.renders = 0; window.__kbStats.applies = 0; window.__kbStats.writes = 0; window.__kbStats.scrolls = 0")
        await pg.evaluate(f"__kb({KB})"); await pg.wait_for_timeout(1700)   # keyboard opens, measurement settles and freezes
        R0 = await pg.evaluate(RECT)
        check(R0['top'] and R0['top'][0] >= 0 and R0['check'][1] <= R0['ih'] - KB + 1 and R0['check'][1] >= R0['ih'] - KB - 40, f'Check sits right above the keyboard ({R0["check"]} vs keyboard top {R0["ih"] - KB}), header visible ({R0["top"]})')
        stage = 0
        for ch in 'to get used to':
            await pg.keyboard.type(ch); stage += 1
            if stage % 3 == 0:   # iOS pans / wobbles while typing: caret scroll, tiny viewport changes, a pan of the visual viewport
                await pg.evaluate("__kb(%d, %d)" % (KB - (stage * 4) % 31, (stage * 7) % 53)); await pg.evaluate("window.scrollTo(0, 150)")
            await pg.wait_for_timeout(60)
        await pg.wait_for_timeout(500)
        R1 = await pg.evaluate(RECT)
        check(R1['foot'] == R0['foot'] and R1['check'] == R0['check'] and R1['kb'] == R0['kb'], f'Check did not move at all while typing ({R0["check"]} -> {R1["check"]}, --kb {R0["kb"]} -> {R1["kb"]})')
        check(R1['top'] == R0['top'] and R1['top'][0] >= 0 and R1['sy'] == 0, f'header stays visible and the page stays at scroll 0 ({R1["top"]}, scrollY {R1["sy"]})')
        check(await pg.evaluate("document.getElementById('ans').value") == 'to get used to', 'typed text intact (no re-render on keystrokes)')
        if ENGINE == 'webkit':
            await pg.evaluate(f"(() => {{ const d = document.createElement('div'); d.id = 'fakekb'; d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:{KB}px;background:#cfd3d9;z-index:1;display:flex;align-items:center;justify-content:center;color:#555;font:600 16px sans-serif'; d.textContent = 'iOS keyboard (simulated)'; document.body.appendChild(d); }})()")
            await pg.wait_for_timeout(200); await pg.screenshot(path=f'{OUT}/v915-typing-frozen.png'); await pg.evaluate("document.getElementById('fakekb').remove()")
        # re-measure only on a real open/close change
        await pg.evaluate(f"__kb({KB + 60})"); await pg.wait_for_timeout(200)
        check((await pg.evaluate(RECT))['kb'] == f'{KB}px', 'a 60 px viewport change while typing is ignored (frozen)')
        await pg.evaluate("__kb(150)"); await pg.wait_for_timeout(200)
        check((await pg.evaluate(RECT))['kb'] == '150px', 'a > 100 px change (keyboard really changed) is re-measured')
        await pg.evaluate(f"__kb({KB})"); await pg.wait_for_timeout(200)
        check((await pg.evaluate(RECT))['kb'] == f'{KB}px', 'back to the full keyboard')
        # ---- idle + one Check: counters stay small ----
        await pg.evaluate("window.__c.vib = 0; window.__c.sby = 0; window.__c.renders = 0; window.__kbStats.applies = 0; window.__kbStats.writes = 0; window.__kbStats.scrolls = 0")
        await pg.wait_for_timeout(3000)
        c = await pg.evaluate("({ ...window.__c, ...window.__kbStats })")
        check(c['vib'] == 0 and c['sby'] == 0 and c['renders'] == 0 and c['applies'] <= 3 and c['writes'] == 0 and c['scrolls'] == 0, f'3 s idle on a typing drill with the keyboard up: no haptics, no page scrolls, no renders, ≤3 measures ({c})')
        await pg.fill('#ans', await pg.evaluate("__app.ex.answers[0]")); await pg.click('#check'); await pg.wait_for_selector('#fb .feedback.good'); await pg.wait_for_timeout(1500)
        c = await pg.evaluate("({ ...window.__c, ...window.__kbStats })")
        check(c['vib'] <= 2 and c['sby'] == 0 and c['renders'] <= 4 and c['applies'] <= 12 and c['writes'] <= 3 and c['scrolls'] <= 2, f'through one Check: ≤2 haptic calls, 0 page scrolls, ≤4 renders, few measures ({c})')
        await pg.evaluate("__kb(0)"); await pg.wait_for_timeout(1700)
        check((await pg.evaluate(RECT))['kb'] == '0px', 'keyboard closed: lift released')
        check(not errs, f'no page errors {errs[:3]}')
        await ctx.close(); await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
