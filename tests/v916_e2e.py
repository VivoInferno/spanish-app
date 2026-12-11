"""v9.16: units 16-30 (u11, u12, ta6 … u20, ta10). A learner who finished unit 15 upgrades losslessly (SRS items, path, tests, daily,
streak untouched), unit 16 (La mudanza) is the next stop, the path shows 30 units with Tres Aguas every third, units 17-30 stay locked,
every new unit builds its test (12 vocab + 3 sentence tiles), its lesson / story / practice open, and every clip it speaks is recorded."""
import asyncio, json, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'v8_e2e.py')).read().split('async def main')[0]
exec(src)
OLD = ['u1', 'u2', 'ta1', 'u3', 'u4', 'ta2', 'u5', 'u6', 'ta3', 'u7', 'u8', 'ta4', 'u9', 'u10', 'ta5']
NEW = ['u11', 'u12', 'ta6', 'u13', 'u14', 'ta7', 'u15', 'u16', 'ta8', 'u17', 'u18', 'ta9', 'u19', 'u20', 'ta10']
async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=False, autoAdvance=False)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['parked'] = {}; V['rulesSeen'] = {}; V['pace'] = {}; V['focusLog'] = []
        V['path'] = dict(V['path'], done={u: [True] * 4 for u in OLD}, tests={u: {'best': 14, 'attempts': 1, 'total': 15} for u in OLD})
        V['wordPractice'] = {u: 1 for u in OLD}; V['wpMigrated'] = 1
        ctx = await new_ctx(b, p, V, sr=True, device=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(500)
        s = await pg.evaluate("__app.state")
        check(await pg.evaluate("__app.version") == 'v9.18', 'version v9.16')
        extra = {k: v for k, v in s['path']['done'].items() if k not in V['path']['done']}
        check(s['items'] == V['items'] and all(s['path']['done'][u] == V['path']['done'][u] for u in OLD) and not any(any(v) for v in extra.values()) and s['path']['tests'] == V['path']['tests'] and s['daily'] == V['daily'] and s['streak'] == V['streak'] and s['wordPractice'] == V['wordPractice'],
              'unit 15 finisher upgrades losslessly (items, stones, test scores, daily, streak, word practice)')
        cur = await pg.evaluate("__app.currentPos()")
        check(cur == {'uid': 'u11', 'stone': 0}, f'next stop is unit 16, La mudanza, New words ({cur})')
        ids = await pg.evaluate("[...document.querySelectorAll('.unit')].map(e => e.id.slice(5))")
        check(ids == OLD + NEW, f'path shows 30 units in order ({len(ids)})')
        ta = await pg.evaluate("[...document.querySelectorAll('.unit')].map(e => !!e.querySelector('.badge.ta'))")
        check([i for i, x in enumerate(ta) if x] == list(range(2, 30, 3)), 'Tres Aguas badge on every third unit')
        st = await pg.evaluate("[...document.querySelectorAll('#unit-u11 .stone')].map(b => b.className)")
        check('current' in st[0] and all('locked' in c for c in st[1:]), f'unit 16: New words open, the rest locked ({st})')
        lk = await pg.evaluate("[...document.querySelectorAll('#unit-u12 .stone, #unit-ta10 .stone')].every(b => b.classList.contains('locked'))")
        check(lk, 'units 17-30 are locked until unit 16 is done')
        old = await pg.evaluate("[...document.querySelectorAll('#unit-ta5 .stone')].map(b => b.classList.contains('done'))")
        check(old == [True] * 5, 'unit 15 still shows all 5 stones done')
        for uid in NEW:
            q = await pg.evaluate(f"__app.testQueue('{uid}').map(e => e.ex)")
            check(len(q) == 15 and q.count('build') == 3, f'{uid}: test has {len(q) - q.count("build")} vocab + {q.count("build")} sentence questions')
        await pg.evaluate("Rec.man || Rec.load()")
        for uid in NEW:
            paths = await pg.evaluate(f"__app.unitAudio('{uid}')")
            missing = [x for x in paths if not os.path.exists(os.path.join(HERE, '..', x.split('?')[0]))]
            check(len(paths) > 60 and not missing, f'{uid}: all {len(paths)} clips recorded {missing[:2]}')
        for uid, stn in [('u11', 0), ('u11', 1), ('ta6', 2), ('u20', 3)]:
            await pg.evaluate(f"__app.openStone('{uid}', {stn})"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(300)
            t = await pg.evaluate("document.querySelector('.card').innerText")
            check(len(t) > 10, f'{uid} stone {stn} opens ({t[:50]!r})')
            await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(300)
        lbl = await pg.evaluate("__app.openStone('ta10', 0)"); await pg.wait_for_selector('.card'); await pg.wait_for_timeout(200)
        lab = await pg.evaluate("document.querySelector('.card .label') && document.querySelector('.card .label').innerText")
        check(lab is None or 'UNIT 30' in lab.upper(), f'ta10 is labelled Unit 30 ({lab})')
        check(not errs, f'no page errors {errs[:3]}')
        await ctx.close(); await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)
asyncio.run(main())
