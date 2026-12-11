"""v9.9 cloud sync with a mocked relay (no network): Settings › Cloud sync is hidden behind "Not set up yet" until a relay
address exists; passcode connect (wrong → message, right → first upload + pre-sync backup); a second device opens on the same
unit with the same cards; both devices change things → 409 → merged, nothing lost; offline keeps local progress and catches up;
a lesson in progress is never changed under you. Screenshot: screens/v99-cloud-sync.png."""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
RELAY = 'https://relay.test'
PASS = 'agua dulce 2026'
cloud = {'rev': 0, 'state': None, 'log': [], 'down': False}
CORS = {'Access-Control-Allow-Origin': '*', 'Access-Control-Allow-Headers': 'Authorization, Content-Type', 'Access-Control-Allow-Methods': 'GET, PUT, OPTIONS'}

async def relay(route, req):
    if req.method == 'OPTIONS': return await route.fulfill(status=204, headers=CORS)
    if cloud['down']: return await route.abort('internetdisconnected')
    send = lambda st, body: route.fulfill(status=st, headers=dict(CORS, **{'Content-Type': 'application/json'}), body=json.dumps(body))
    if req.headers.get('authorization') != 'Bearer ' + PASS: cloud['log'].append(('401', req.method)); return await send(401, {'error': 'bad passcode'})
    path = req.url.split(RELAY)[1]
    if path == '/v1/ping': return await send(200, {'ok': True})
    if req.method == 'GET':
        cloud['log'].append(('GET', cloud['rev'])); r = await send(200, {'rev': cloud['rev'], 'state': cloud['state']})
        if cloud.get('sneak'):  # another device writes between this GET and the PUT that follows it
            st = json.loads(json.dumps(cloud['state'])); cloud['sneak'](st); cloud['sneak'] = None; cloud['state'] = st; cloud['rev'] += 1; cloud['log'].append(('SNEAK', cloud['rev']))
        return r
    body = json.loads(req.post_data)
    if body['baseRev'] != cloud['rev']: cloud['log'].append(('409', body['baseRev'])); return await send(409, {'rev': cloud['rev'], 'state': cloud['state']})
    cloud['rev'] += 1; cloud['state'] = body['state']; cloud['log'].append(('PUT', cloud['rev'], len(body.get('words') or []), body.get('deviceName'))); cloud['words'] = body.get('words')
    return await send(200, {'rev': cloud['rev'], 'updated': '2026-12-01T19:40:00Z'})

async def device(b, p, fixture, configured=True):
    ctx = await new_ctx(b, p, fixture, sr=False, device=False)
    if configured: await ctx.add_init_script(f"window.__SYNC_URL = '{RELAY}'")
    else: await ctx.add_init_script("window.__SYNC_URL = ''")  # hide the baked-in production relay
    await ctx.route(RELAY + '/**', relay)
    pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
    await pg.goto(URL); await pg.wait_for_selector('#daybar' if fixture else 'main.intro'); await pg.wait_for_timeout(300)
    return ctx, pg, errs

async def settings(pg):
    await pg.click('#prog'); await pg.wait_for_selector('#syncBox')
    await pg.evaluate("document.getElementById('syncBox').scrollIntoView({block: 'center'})")

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        PHONE = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True)); PHONE['schema'] = 5; PHONE['speakPauseUntil'] = 0
        PHONE['wordPractice'] = {'u1': 1, 'u2': 1}; PHONE['wpMigrated'] = 1; PHONE['hidden'] = []; PHONE['focusLog'] = []

        # ---------- 0. no relay configured: nothing changes, no requests ----------
        ctx, pg, errs = await device(b, p, PHONE, configured=False)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.17' and s['items'] == PHONE['items'] and s['path'] == PHONE['path'] and s['daily'] == PHONE['daily'] and s['streak'] == PHONE['streak'],
              'v9.8 data → v9.12 losslessly (items, path, daily, streak)')
        await settings(pg)
        txt = await pg.inner_text('#syncBox')
        check('Not set up yet' in txt and not await pg.query_selector('#syncKey') and not cloud['log'], f'no relay address: "Not set up yet", no passcode box, no network calls ({cloud["log"]})')
        await ctx.close()

        # ---------- 1. phone connects ----------
        ctx, pg, errs = await device(b, p, PHONE)
        await settings(pg)
        check(await pg.query_selector('#syncKey') is not None, 'relay set: Settings asks for the sync passcode')
        await pg.fill('#syncKey', 'wrong one'); await pg.click('#syncConnect'); await pg.wait_for_function("document.getElementById('syncMsg').textContent.includes('didn')", timeout=8000)
        check(not await pg.evaluate("__app.sync.connected") and cloud['state'] is None, 'wrong passcode: friendly message, not connected, nothing uploaded')
        await pg.fill('#syncKey', PASS); await pg.click('#syncConnect'); await pg.wait_for_selector('#syncStatus', timeout=8000)
        await pg.wait_for_timeout(300)
        st = await pg.evaluate("__app.sync")
        check(st['connected'] and st['lastSync'] > 0 and cloud['rev'] == 1 and cloud['state']['items'] == PHONE['items'], f'right passcode: first upload has every card (rev {cloud["rev"]})')
        check(st['hasBackup'] and await pg.evaluate("JSON.parse(localStorage.getItem('spanish-app-presync-backup')).state.items") == PHONE['items'], 'a local pre-sync backup was saved first')
        w = cloud.get('words') or []
        check(len(w) > 5 and all(x['status'] in ('Learning', 'Weak', 'Known', 'Hidden', 'Not a priority', 'New') and x['word'] and x['meaning'] for x in w), f'readable word rows sent for Airtable ({len(w)}, e.g. {w[0] if w else None})')
        check('Last synced' in await pg.inner_text('#syncStatus'), 'Settings shows the last-synced time')
        await pg.screenshot(path=shot('v99-cloud-sync'))
        token_seen = await pg.evaluate("document.documentElement.outerHTML.includes('" + PASS + "')")
        check(not token_seen, 'the passcode is not shown on the page')
        pos_phone = await pg.evaluate("__app.currentPos()")

        # ---------- 2. computer (fresh, nothing local) opens on the same unit ----------
        ctx2, pc, errs2 = await device(b, p, None)
        check(await pc.evaluate("__app.state.placementDone") is False, 'fresh computer before connecting: placement not done')
        check(await pc.query_selector('#placeSync #syncKey') is not None, 'fresh computer: the Placement screen offers "Already using the app on another device?"')
        await pc.fill('#syncKey', PASS); await pc.click('#syncConnect'); await pc.wait_for_selector('#daybar', timeout=8000); await pc.wait_for_timeout(300)
        await pc.screenshot(path=shot('v99-computer-home'))
        s2 = await pc.evaluate("__app.state")
        check(s2['items'] == PHONE['items'] and s2['path']['done'] == PHONE['path']['done'] and s2['placementDone'] and s2['streak'] == PHONE['streak'], 'computer pulled every card, stone, placement and the streak')
        check(await pc.evaluate("__app.currentPos()") == pos_phone, f'same current unit on both devices ({pos_phone})')
        check(s2['settings']['voice'] == '' , 'device voice stays per device')

        # ---------- 3. both change things → 409 → merged ----------
        await pc.evaluate("(() => { const S = __app.state; S.items['w:zz_pc'] = { s: 2, d: 5, reps: 1, lapses: 0, last: Date.now(), due: Date.now() + 864e5 }; S.parked['carro'] = { at: Date.now() }; })()")
        ok = await pc.evaluate("Sync.now('test')"); check(ok and cloud['rev'] >= 3, f'computer change uploaded (rev {cloud["rev"]})')
        await pg.evaluate("(() => { const S = __app.state; S.items['w:zz_phone'] = { s: 2, d: 5, reps: 1, lapses: 0, last: Date.now(), due: Date.now() + 864e5 }; })()")
        n409 = len([x for x in cloud['log'] if x[0] == '409'])
        cloud['sneak'] = lambda st: st['items'].__setitem__('w:zz_sneak', {'s': 2, 'd': 5, 'reps': 1, 'lapses': 0, 'last': 1800000000000, 'due': 1800086400000})
        ok = await pg.evaluate("Sync.now('test')")
        s = await pg.evaluate("__app.state")
        check(ok and len([x for x in cloud['log'] if x[0] == '409']) == n409 + 1 and 'w:zz_sneak' in s['items'] and 'w:zz_sneak' in cloud['state']['items'] and 'w:zz_phone' in cloud['state']['items'],
              f'another device wrote mid-sync: relay said 409, phone merged and re-sent, both changes kept ({cloud["log"][-5:]})')
        check('w:zz_pc' in s['items'] and 'w:zz_phone' in s['items'] and 'carro' in s['parked'] and all(k in s['items'] for k in PHONE['items']), 'phone now has both devices\' changes, nothing lost')
        await pc.evaluate("Sync.now('test')"); s2 = await pc.evaluate("__app.state")
        check('w:zz_phone' in s2['items'] and s2['items'] == s['items'], 'computer catches up to the same cards')
        n = len([x for x in cloud['log'] if x[0] == 'PUT']); await pg.evaluate("Sync.now('test')"); await pc.evaluate("Sync.now('test')"); await pg.evaluate("Sync.now('test')")
        check(len([x for x in cloud['log'] if x[0] == 'PUT']) == n, f'once in agreement, a sync round uploads nothing ({cloud["log"][-4:]})')
        # unpark on the computer propagates (not resurrected by the phone's copy)
        await pc.evaluate("(() => { delete __app.state.parked['carro']; })()"); await pc.evaluate("Sync.now('test')"); await pg.evaluate("Sync.now('test')")
        check('carro' not in (await pg.evaluate("__app.state.parked")), 'Unpark on one device sticks on the other')

        # ---------- 4. offline: local progress kept, catches up later ----------
        cloud['down'] = True
        await pg.evaluate("(() => { __app.state.items['w:zz_off'] = { s: 2, d: 5, reps: 1, lapses: 0, last: Date.now(), due: Date.now() + 864e5 }; })()")
        ok = await pg.evaluate("Sync.now('test')"); st = await pg.evaluate("__app.sync")
        check(not ok and st['lastError'] and 'w:zz_off' in await pg.evaluate("__app.state.items"), f'relay unreachable: sync fails quietly, local progress kept ({st["lastError"]})')
        cloud['down'] = False
        ok = await pg.evaluate("Sync.now('test')")
        check(ok and 'w:zz_off' in cloud['state']['items'], 'back online: the offline change reaches the cloud')

        # ---------- 5. a lesson in progress is never changed under you ----------
        await pc.evaluate("(() => { __app.state.items['w:zz_mid'] = { s: 2, d: 5, reps: 1, lapses: 0, last: Date.now(), due: Date.now() + 864e5 }; })()"); await pc.evaluate("Sync.now('test')")
        await pg.click('#back') if await pg.query_selector('#back') else None
        await pg.wait_for_selector('#daybar'); await pg.evaluate("__app.openStone('u1', 0)"); await pg.wait_for_timeout(300)
        ok = await pg.evaluate("Sync.now('test')")
        check(ok is False and 'w:zz_mid' not in await pg.evaluate("__app.state.items"), 'during a lesson: no merge (deferred)')
        await pg.click('#quit'); await pg.wait_for_selector('#daybar'); await pg.wait_for_timeout(300)
        ok = await pg.evaluate("Sync.now('test')")
        check(ok and 'w:zz_mid' in await pg.evaluate("__app.state.items"), 'after the lesson: the other device\'s change arrives')

        # ---------- 6. turn off ----------
        await settings(pg); pg.once('dialog', lambda d: asyncio.ensure_future(d.accept())); await pg.click('#syncOff'); await pg.wait_for_selector('#syncKey')
        n = len(cloud['log']); await pg.evaluate("Sync.now('test')")
        check(len(cloud['log']) == n and await pg.evaluate("Object.keys(__app.state.items).length") >= len(PHONE['items']), 'turned off: no more calls, progress stays on the device')
        check(not errs and not errs2, f'no page errors {errs[:2]} {errs2[:2]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
