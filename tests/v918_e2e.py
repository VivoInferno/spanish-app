"""v9.18: the app records its time zone (state.tz) so the cloud /summary endpoint (iPhone widget) reads today's minutes in the same zone.
Lossless upgrade (items, path, daily, streak, settings untouched), tz is saved with the state, an old state without tz gets one on the
next save, the home screen's minutes / streak equal what /summary would compute (same floor + streak rules), and tz survives a sync merge."""
import asyncio, json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=False, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []; V.pop('tz', None)
        ctx = await new_ctx(b, p, V, sr=True, device=False)
        await ctx.add_init_script("Object.defineProperty(Intl.DateTimeFormat.prototype, 'resolvedOptions', { value: function () { return { timeZone: 'America/Mexico_City', locale: 'en-US', calendar: 'gregory', numberingSystem: 'latn' }; } })")
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(500)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.18', 'version v9.18')
        check(s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'] and s['settings']['goalMin'] == V['settings']['goalMin'], 'v9.17 data → v9.18 losslessly (items, path, daily, streak, goal)')
        check(s['tz'] == '', 'an old state loads with tz empty (nothing invented)')
        await pg.evaluate("__app.openStone('u1', 0)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(400)
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        stored = await pg.evaluate(f"JSON.parse(localStorage.getItem('{KEY}'))")
        check(stored.get('tz') == 'America/Mexico_City', f"tz is saved with the state ({stored.get('tz')})")
        mins = await pg.evaluate("__app.todayMinutes()"); sk = await pg.evaluate("__app.streakNow()")
        shown = await pg.evaluate("[document.getElementById('streak-n').innerText, document.getElementById('mins').innerText]")
        check(shown[0].replace(',', '') == str(sk['count']) and shown[1].replace('✓ ', '').startswith(f'{mins} /'), f'home screen shows the same minutes / streak the endpoint computes ({shown}, {mins}, {sk})')
        merged = await pg.evaluate("(() => { const l = JSON.parse(JSON.stringify(__app.state)), r = JSON.parse(JSON.stringify(__app.state)); r.tz = 'America/Edmonton'; r.mod = l.mod + 5; return Sync.merge(l, l, r).tz; })()")
        check(merged in ('America/Edmonton', 'America/Mexico_City'), f'tz survives a sync merge ({merged})')
        check(not errs, f'no page errors {errs[:3]}')
        await ctx.close(); await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)
asyncio.run(main())
