"""v9.15 screenshots (WebKit iPhone 15, Home Screen size 393x852): typing drill with simulated keyboard, and home screen."""
import asyncio, json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
exec(open(os.path.join(HERE, 'v915_e2e.py')).read().split('\nasync def main():')[0])
async def main():
    async with async_playwright() as p:
        b = await p.webkit.launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        ctx = await new_ctx(b, p, V, sr=True); await ctx.add_init_script(FAKE_VV)
        pg = await ctx.new_page(); await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(600)
        await pg.screenshot(path=f'{OUT}/v915-home.png')
        ids = await pg.evaluate("__app.content.units[0].words.map(w => w.id)")
        await start(pg, [{'id': 'w:' + ids[0], 'ex': 'en2es'}])
        await pg.evaluate("__kb(336)"); await pg.wait_for_timeout(1700)
        await pg.keyboard.type('to get used to'); await pg.wait_for_timeout(300)
        await pg.evaluate("(() => { const d = document.createElement('div'); d.id = 'fakekb'; d.style.cssText = 'position:fixed;left:0;right:0;bottom:0;height:336px;background:#cfd3d9;z-index:1;display:flex;align-items:center;justify-content:center;color:#555;font:600 16px sans-serif'; d.textContent = 'iOS keyboard (simulated)'; document.body.appendChild(d); })()")
        await pg.wait_for_timeout(200); await pg.screenshot(path=f'{OUT}/v915-typing-keyboard.png')
        await b.close()
asyncio.run(main())
