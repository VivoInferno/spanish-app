"""v9.19: after every listen the mic is released, then ALL sound (clips, chimes, the silent unlock) is held for ~500 ms;
after the hold the audio session is switched 'auto' -> 'playback', the <audio> element and effects AudioContext are marked for rebuild,
and held sound plays. Settings has an "Audio status" readout (session type/state + sample rate at start-up, before/after a speaking drill, now).
Also: v9.18 data loads losslessly."""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
mock = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v98_e2e.py')).read()
MIC_MOCK = mock.split('MIC_MOCK = """')[1].split('"""')[0]
MIC_MOCK += """
window.__playLog = [];
(() => { const P = HTMLMediaElement.prototype.play; HTMLMediaElement.prototype.play = function () { __playLog.push({ t: performance.now(), hold: !!(window.Rec && Rec.held && Rec.held()), sess: navigator.audioSession.type }); return P.apply(this, arguments); }; })();
window.__oscLog = [];
(() => { const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return; const C = AC.prototype.createOscillator; AC.prototype.createOscillator = function () { __oscLog.push({ t: performance.now(), hold: !!(window.Rec && Rec.held && Rec.held()) }); return C.apply(this, arguments); }; })();
"""

async def main():  # MAIN_START
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True, sound=True)); V['schema'] = 5
        ctx = await new_ctx(b, p, V, sr=False, device=False); await ctx.add_init_script(MIC_MOCK)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(300)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.19' and s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'], 'v9.18-era data → v9.19 losslessly, version v9.19')

        word = await pg.evaluate("__app.content.units.find(u => u.id === 'u3').sentences.find(s => s.es.split(' ').length <= 9)")
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        while await pg.evaluate("!!(__app.entry && (__app.entry.rule || __app.entry.theme))"): await pg.click('#go'); await pg.wait_for_timeout(150)
        async def fresh(ex, key):
            await pg.evaluate(f"(() => {{ const r = __app.run; r.answered = false; r.queue[r.i] = Object.assign({{}}, r.queue[r.i], {{ id: 'w:{word['k']}', key: {key} }}); __app.forceEx('{ex}', {json.dumps(word)}); }})()")
            await pg.wait_for_timeout(150)
        say = json.dumps(re.sub(r'[¿?¡!.,;:“”"]', '', word['es']).lower())

        # ---- repeat-after-me, correct answer: chime must wait for the hold ----
        await fresh('speak', 992001); await pg.wait_for_selector('#mic')
        await pg.evaluate(f"__m.say = {say}; __sessLog.length = 0; __playLog.length = 0")
        osc0 = await pg.evaluate("__oscLog.length")
        await pg.click('#mic')
        await pg.wait_for_timeout(250)
        mid = await pg.evaluate("({ log: __sessLog.slice(), held: Rec.held(), osc: __oscLog.slice(), type: navigator.audioSession.type })")
        mid['oscDuringHold'] = [o for o in mid['osc'][osc0:] if o['hold']]
        check(mid['held'] and mid['log'] == ['play-and-record'] and not mid['oscDuringHold'], f"right after the mic ends: sound is held, session not yet switched back ({mid})")
        await pg.wait_for_timeout(700)
        end = await pg.evaluate("({ log: __sessLog.slice(), held: Rec.held(), osc: __oscLog.slice(), type: navigator.audioSession.type, open: __app.micOpen })")
        check(end['log'] == ['play-and-record', 'auto', 'playback'] and end['type'] == 'playback' and not end['held'] and not end['open'],
              f"after the ~500 ms hold: session goes auto -> playback ({end['log']})")
        new = end['osc'][osc0:]
        if ENGINE == 'webkit' and not new: print('NOTE webkit headless: AudioContext stays suspended, so chime notes cannot be counted here (checked on Chromium)')
        check((len(new) >= 1 or ENGINE == 'webkit') and all(not o['hold'] for o in new), f"the result chime plays only after the hold ({len(new)} notes)")
        # next clip: fresh element, playback session
        await pg.evaluate("__playLog.length = 0")
        await pg.evaluate("__app.speak(__app.ex && (__app.ex.listen || __app.ex.reveal && __app.ex.reveal.es) || 'hola')")
        await pg.wait_for_timeout(400)
        pl = await pg.evaluate("__playLog.slice()")
        check(all(x['sess'] == 'playback' for x in pl), f"clips after the drill play with the session on playback ({pl})")

        # ---- clip requested during the hold waits, then plays ----
        await pg.click('#next'); await pg.wait_for_timeout(200)
        await fresh('speak', 992002); await pg.wait_for_selector('#mic')
        await pg.evaluate(f"__m.say = {say}; __sessLog.length = 0")
        await pg.click('#mic'); await pg.wait_for_timeout(200)
        await pg.evaluate("__playLog.length = 0; __app.speak('hola')")
        await pg.wait_for_timeout(120)
        during = await pg.evaluate("({ plays: __playLog.length, held: Rec.held() })")
        await pg.wait_for_timeout(800)
        after = await pg.evaluate("({ plays: __playLog.slice(), held: Rec.held(), log: __sessLog.slice() })")
        check(during['held'] and during['plays'] == 0 and len(after['plays']) >= 1 and not after['held'], f"a clip asked for during the hold waits and plays after it ({during} -> {len(after['plays'])} plays)")

        # ---- re-assert: session drifts to play-and-record later -> next clip puts it back ----
        await pg.evaluate("navigator.audioSession.type = 'play-and-record'; __sessLog.length = 0; __app.speak('hola')")
        await pg.wait_for_timeout(300)
        lg = await pg.evaluate("({ log: __sessLog.slice(), type: navigator.audioSession.type })")
        check(lg['type'] == 'playback' and lg['log'] == ['auto', 'playback'], f"before a later clip, a drifted session is put back to playback ({lg})")

        # ---- Settings readout ----
        if await pg.evaluate("!!document.getElementById('quit')"):
            await pg.click('#quit'); await pg.wait_for_timeout(300)
        await pg.evaluate("__app.state") 
        # open Progress/Settings via home gear
        if await pg.evaluate("!!document.getElementById('prog')"): await pg.click('#prog')
        await pg.wait_for_timeout(300)
        opened = 'prog'
        has = await pg.evaluate("!!document.getElementById('audioDbg')")
        check(has, f'Settings has the Audio status readout (opened via {opened})')
        if has:
            await pg.click('#audioDbg summary'); await pg.wait_for_timeout(300)
            txt = await pg.evaluate("document.getElementById('audioDbgBody').innerText")
            check('At start-up' in txt and 'After last speaking drill' in txt and 'playback' in txt and 'Hz' in txt, f"readout shows session + sample rate rows: {txt[:200]!r}")
            if ENGINE == 'webkit': await pg.screenshot(path=f'{OUT}/v919-audio-status.png')
        check(not errs, f'no page errors {errs[:3]}')

        # ---- no navigator.audioSession at all: nothing breaks ----
        ctx2 = await new_ctx(b, p, V, sr=False, device=False)
        await ctx2.add_init_script(MIC_MOCK.replace("navigator.audioSession.type", "'none'") + "try { delete Navigator.prototype.audioSession; } catch (e) {} try { Object.defineProperty(navigator, 'audioSession', { configurable: true, get() { return undefined; } }); } catch (e) {}")
        pg = await ctx2.new_page(); pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(300)
        await pg.evaluate("__app.openStone('u3', 2)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        while await pg.evaluate("!!(__app.entry && (__app.entry.rule || __app.entry.theme))"): await pg.click('#go'); await pg.wait_for_timeout(150)
        await fresh('speak', 992003); await pg.wait_for_selector('#mic')
        await pg.evaluate(f"__m.say = {say}")
        await pg.click('#mic'); await pg.wait_for_timeout(1100)
        st = await pg.evaluate("({ held: Rec.held(), open: __app.micOpen, live: __m.live, sess: typeof navigator.audioSession })")
        check(not st['held'] and not st['open'] and st['live'] == 0, f"without navigator.audioSession the hold still ends and the mic is released ({st})")
        check(not errs, f'no page errors {errs[:3]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
