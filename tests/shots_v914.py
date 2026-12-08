"""Screenshots for the v9.14 report (WebKit iPhone 15): python3 tests/shots_v914.py URL webkit <prefix>. A grey block marks the keyboard."""
import asyncio, json, sys, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
PREFIX = sys.argv[3] if len(sys.argv) > 3 else 'shot'
v914 = open(os.path.join(HERE, 'v914_e2e.py')).read()
exec(v914[v914.index('FAKE_VV = '):v914.index('GEOM = ')])
KB = 336
async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx = await new_ctx(b, p, V, sr=True); await ctx.add_init_script(FAKE_VV)
        await ctx.close()
        dev = dict(p.devices['iPhone 15']); dev['viewport'] = {'width': 393, 'height': 852}; dev['screen'] = {'width': 393, 'height': 852}
        ctx = await b.new_context(**dev, timezone_id='America/Mexico_City', service_workers='block')
        await ctx.add_init_script(f"if (!localStorage.getItem('{KEY}')) localStorage.setItem('{KEY}', {json.dumps(json.dumps(V))})"); await ctx.add_init_script(FAKE_VV); await ctx.add_init_script(MOCK_SR); await ctx.add_init_script(MOCK_TTS); await ctx.route('**/audio/manifest.json', lambda r: r.fulfill(status=200, content_type='application/json', body='{}'))
        pg = await ctx.new_page(); await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        ids = await pg.evaluate("__app.content.units[0].words.map(w => w.id)")
        mk = lambda ex, k: {'id': 'w:' + ids[k], 'ex': ex}
        await pg.evaluate("__app.state.settings.autoAdvance = false; __app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        Q = [mk('cloze', 0), mk('listenS', 1), mk('en2es', 2), mk('flip', 3)]
        await pg.evaluate(f"(() => {{ const r = __app.run; r.queue = {json.dumps(Q)}; r.i = 0; r.done = new Set(); r.firstDone = {{}}; r.focus = null; __app.nextCard(); }})()"); await pg.wait_for_timeout(300)
        async def kb(on):
            await pg.evaluate("document.getElementById('fakekb') && document.getElementById('fakekb').remove()")
            await pg.evaluate(f"__kb({KB if on else 0})"); await pg.wait_for_timeout(300)
            if on: await pg.evaluate(f"(() => {{ const d = document.createElement('div'); d.id = 'fakekb'; d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:{KB}px;background:#cfd3d9;z-index:1;display:flex;align-items:center;justify-content:center;color:#555;font:600 16px sans-serif'; d.textContent = 'iOS keyboard (simulated)'; document.body.appendChild(d); }})()")
        for k, name in enumerate(['cloze', 'dictation', 'translate', 'flip']):
            if k:
                await pg.click('#next'); await pg.wait_for_timeout(300)
            await kb(True)
            await pg.screenshot(path=f'{OUT}/{PREFIX}-{name}-keyboard.png')
            right = k == 0 or k == 2
            a = await pg.evaluate("__app.ex.answers[0]")
            await pg.fill('#ans', a if right else 'zzzz'); await pg.wait_for_timeout(100)
            await pg.screenshot(path=f'{OUT}/{PREFIX}-{name}-typed.png') if k == 0 else None
            await pg.click('#check'); await pg.wait_for_selector('#fb .feedback'); await kb(False)
            await pg.wait_for_timeout(400)
            await pg.screenshot(path=f'{OUT}/{PREFIX}-{name}-{"right" if right else "wrong"}.png')
        await b.close()
asyncio.run(main())
