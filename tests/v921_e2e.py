"""v9.22: 4 new words per unit + Duolingo-gentle New words.
- fresh progress: every unit introduces 4 new words in New words; the 5th word is taught gently at the start of Word practice.
- lesson 1 (New words): each new word gets its teaching card before any drill on it, then recognition (3-choice pickers,
  listen-and-pick); no typing / flip / cloze / dictation / speaking of a new word; word-bank builds only in the second half; no grammar.
- units already started / completed before v9.22 keep their 5 words; progress (items, path, daily, streak) is preserved.
Screenshot (WebKit iPhone 15): screens/v921-intro.png (first teaching card of a gentle New words lesson)."""
import asyncio, json, sys, os, re
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v8_e2e.py')).read().split('async def main')[0]
exec(src)

RECALL = ('flip', 'en2es', 'es2en', 'cloze', 'listen', 'listenS', 'speak')

async def answer(pg, right=True):
    e = await pg.evaluate("__app.run && __app.entry")
    if not e: return None
    if e.get('theme') or e.get('intro') or e.get('rule'):
        await pg.click('#go'); await pg.wait_for_timeout(120); return 'step'
    ex = await pg.evaluate("({kind: __app.ex.kind, answer: __app.ex.answer, answers: __app.ex.answers, tiles: __app.ex.tiles})")
    if ex['kind'] == 'mc':
        opts = await pg.query_selector_all('.opt'); texts = [await o.inner_text() for o in opts]
        await opts[texts.index(ex['answer']) if right else next(i for i, t in enumerate(texts) if t != ex['answer'])].click()
    elif ex['kind'] == 'build':
        if right:
            used = set()
            for wtok in re.sub(r'[¿?¡!.,;:“”"]', '', ex['answers'][0]).split():
                for k, t in enumerate(ex['tiles']):
                    if k not in used and t == wtok and await pg.query_selector(f'#tiles .tile[data-k="{k}"]:not(.used)'):
                        used.add(k); await pg.click(f'#tiles .tile[data-k="{k}"]:not(.used)'); break
            await pg.click('#check')
        else: await pg.click('#skip')
    elif ex['kind'] == 'speak': await pg.click('#cantSpeak'); await pg.wait_for_timeout(300); return 'step'
    else:
        if right: await pg.fill('#ans', ex['answers'][0]); await pg.click('#check')
        else: await pg.click('#skip')
    await pg.wait_for_selector('#next'); await pg.click('#next'); await pg.wait_for_timeout(60)
    return dict(ex, id=e['id'])

async def main():
    async with async_playwright() as p:
        b = await (p.webkit if ENGINE == 'webkit' else p.chromium).launch()
        # ---------- 1. fresh progress: 4 new words per unit ----------
        ctx = await new_ctx(b, p, None, sr=False, device=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone, main.intro', timeout=15000); await pg.wait_for_timeout(500)
        check(await pg.evaluate("__app.version") == 'v9.22', 'version v9.22')
        plan = await pg.evaluate("__app.state.newPlan")
        units = await pg.evaluate("__app.content.sections.find(s => s.units).units")
        check(plan and all(plan.get(u) == 4 for u in units) and len(plan) == len(units), f'fresh progress: every unit is planned as a 4-word unit ({plan and set(plan.values())})')
        res = await pg.evaluate("""(() => { const C = __app.content, out = { counts: {}, bad: [], seq: {} };
          C.units.forEach(u => { const theme = null; for (let r = 0; r < 5; r++) {
            const q = __app.introQueue(u.id), four = u.words.slice(0, 4).map(w => 'w:' + w.id), fifth = 'w:' + u.words[4].id;
            const intros = q.filter(e => e.intro).map(e => e.id); out.counts[u.id] = intros.length;
            if (q.some(e => e.id === fifth)) out.bad.push(u.id + ' 5th word in New words');
            if (q.some(e => e.id && e.id.startsWith('p:'))) out.bad.push(u.id + ' grammar');
            four.forEach(id => { const k = q.findIndex(e => e.id === id && e.intro); if (k < 0) out.bad.push(u.id + ' no intro ' + id);
              else if (q.slice(0, k).some(e => e.id === id)) out.bad.push(u.id + ' tested before intro ' + id);
              else if (!(q[k + 1] && q[k + 1].id === id && /^pick/.test(q[k + 1].ex || ''))) out.bad.push(u.id + ' no recognition right after intro ' + id); });
            const half = Math.floor(q.length / 2);
            q.forEach((e, k) => { if (!e.words || !four.includes(e.id)) return;
              if (['flip', 'en2es', 'es2en', 'cloze', 'listen', 'listenS', 'speak'].includes(e.ex)) out.bad.push(u.id + ' recall ' + e.ex);
              if (/^build/.test(e.ex) && k < half) out.bad.push(u.id + ' build in first half'); });
            out.seq[u.id] = q.map(e => (e.theme ? 'theme' : e.intro ? 'INTRO ' : '') + (e.id || '').slice(2) + (e.ex ? ':' + e.ex : '') + (e.old ? '(old)' : '')).join(' | ');
          } }); return out; })()""")
        check(all(v == 4 for v in res['counts'].values()), f'New words introduces exactly 4 new words (teaching cards) in every unit ({sorted(set(res["counts"].values()))})')
        check(not [x for x in res['bad'] if '5th' in x], 'the 5th word is not drilled in New words')
        check(not [x for x in res['bad'] if 'before intro' in x or 'no intro' in x], f'every new word gets its teaching card before it is tested {res["bad"][:3]}')
        check(not [x for x in res['bad'] if 'recognition right after' in x], 'a recognition check follows each teaching card right away')
        check(not [x for x in res['bad'] if 'recall' in x], f'lesson 1 has no typing / recall / dictation / speaking drills of new words {[x for x in res["bad"] if "recall" in x][:3]}')
        check(not [x for x in res['bad'] if 'first half' in x], 'word-bank building only in the second half of lesson 1')
        check(not [x for x in res['bad'] if 'grammar' in x], 'no grammar in lesson 1')
        print('   u3 lesson 1:', res['seq'].get('u3'))

        # theme screen lists 4
        await pg.evaluate("localStorage.setItem('spanish-app-state-v1', JSON.stringify(Object.assign(__app.state, {placementDone: true})))")
        await pg.reload(); await pg.wait_for_timeout(600)
        if await pg.query_selector('main.intro'):
            pass
        await pg.evaluate("__app.openStone('u1', 0)"); await pg.wait_for_selector('#go'); await pg.wait_for_timeout(200)
        n = await pg.evaluate("[...document.querySelectorAll('.list .badge.new')].length")
        check(n == 4, f'unit screen lists 4 new words ({n})')
        await pg.click('#go'); await pg.wait_for_selector('.badge.new'); await pg.wait_for_timeout(300)
        if ENGINE == 'webkit': await pg.screenshot(path=f'{OUT}/v921-intro.png')
        # play lesson 1 in the UI and record what appears
        seen = []; intros = []; kinds = []
        for _ in range(150):
            e = await pg.evaluate("__app.run && __app.entry")
            if not e: break
            if e.get('intro'): intros.append(e['id'])
            elif e.get('words'):
                ex = await pg.evaluate("({kind: __app.ex.kind, flip: !!__app.ex.flip, audio: !!__app.ex.audio, pick: !!__app.ex.pick})")
                seen.append((e['id'], e.get('ex'), ex['kind'], e['id'] in intros))
                kinds.append(ex['kind'] + ('-flip' if ex['flip'] else ''))
            await answer(pg, True)
        newseen = [x for x in seen if x[0] in intros]
        check(len(intros) == 4, f'played lesson 1: 4 teaching cards ({len(intros)})')
        check(all(x[3] for x in newseen), 'played lesson 1: no new word drilled before its teaching card')
        check(not any(k.startswith('type') or k == 'speak' for k in kinds), f'played lesson 1: no typing / dictation / speaking ({sorted(set(kinds))})')
        cur = await pg.evaluate("__app.currentPos()")
        check(cur == {'uid': 'u1', 'stone': 'w'}, f'after New words, Word practice is next ({cur})')

        # ---------- 2. Word practice teaches the 5th word gently ----------
        wp = await pg.evaluate("__app.wordPracticeQueue('u1').map(e => ({id: e.id, ex: e.ex || null, intro: !!e.intro}))")
        fifth = await pg.evaluate("'w:' + __app.content.units.find(u => u.id === 'u1').words[4].id")
        head = wp[:3]
        check(head[0]['id'] == fifth and head[0]['intro'] and all(h['id'] == fifth and not h['intro'] and (h['ex'] or '').startswith('pick') for h in head[1:]),
              f'Word practice opens with the 5th word: teaching card + 2 recognition checks ({head})')
        fi = [k for k, e in enumerate(wp) if e['id'] == fifth and not e['intro']]
        check(not any(wp[k]['ex'] in RECALL for k in fi[:3]), f'the 5th word is not recalled from memory right after being taught ({[wp[k]["ex"] for k in fi]})')
        check(len([e for e in wp if not e['intro']]) == 14, 'Word practice still has 14 drills')
        await pg.evaluate("__app.openStone('u1', 'w')"); await pg.wait_for_timeout(300)
        e = await pg.evaluate("__app.entry")
        check(e and e.get('intro') and e['id'] == fifth, 'UI: Word practice starts on the 5th word teaching card')
        await pg.click('#quit'); await pg.wait_for_timeout(200)
        check(not errs, f'no page errors {errs[:3]}')
        await ctx.close()

        # ---------- 3. progress from before v9.22: completed / started units keep 5 words ----------
        V7 = strip_meta(json.load(open(FIX + 'v7-export.json')))
        V = dict(V7, settings=dict(V7['settings'], voice='', voice2='', voiceMode='recorded', anim=True)); V['schema'] = 5; V['speakPauseUntil'] = 0
        V['wordPractice'] = {'u1': 1, 'u2': 1, 'u3': 1}; V['wpMigrated'] = 1
        ctx = await new_ctx(b, p, V, sr=False, device=False)
        pg = await ctx.new_page(); errs = []; pg.on('pageerror', lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(500)
        s = await pg.evaluate("__app.state")
        check(s['items'] == V['items'] and s['path'] == V['path'] and s['daily'] == V['daily'] and s['streak'] == V['streak'],
              'pre-v9.22 data → v9.22 losslessly (items, path, daily, streak)')
        plan = s.get('newPlan') or {}
        started = [u for u in units if (V['path']['done'].get(u) and any(V['path']['done'][u])) or any(('w:' + w['id']) in V['items'] for w in await pg.evaluate(f"__app.content.units.find(x => x.id === '{u}').words"))]
        check(started and all(plan.get(u) == 5 for u in started), f'units already started/completed keep 5 words ({started} → {[plan.get(u) for u in started]})')
        later = [u for u in units if u not in started]
        check(later and all(plan.get(u) == 4 for u in later), f'units not started yet use 4 ({len(later)} units)')
        if started:
            q = await pg.evaluate(f"__app.introQueue('{started[0]}').filter(e => e.intro).length")
            check(q == 5, f'a started unit still introduces its 5 words in New words ({started[0]}: {q})')
        # plan is frozen: finishing a 4-word unit later does not flip it, and reload keeps it
        await pg.reload(); await pg.wait_for_selector('.stone'); await pg.wait_for_timeout(400)
        check((await pg.evaluate("__app.state.newPlan")) == plan, 'plan stays the same after reload')
        check(not errs, f'no page errors {errs[:3]}')
        await b.close()
    print('ALL PASS' if ok_all else 'SOME FAILED'); sys.exit(0 if ok_all else 1)

asyncio.run(main())
