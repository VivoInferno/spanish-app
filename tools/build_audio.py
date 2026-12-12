#!/usr/bin/env python3
"""v9.17: record every Spanish string the app speaks with OpenAI gpt-4o-mini-tts into audio/ (six voices, native Mexican pace).

  pip install playwright && playwright install chromium        (ffmpeg/ffprobe on PATH)
  OPENAI_API_KEY=... python3 tools/build_audio.py              # from the repo root; re-run after adding units (31+) or editing text
  The key is read from the environment only. Never write it into the repo, a log or a commit.

Rules (Colby, Dec 10 2026):
  * Voices: coral, verse, marin, cedar, alloy, sage (VOICES below, with a per-voice API `speed` tuned so each voice talks at
    native Mexican conversational pace, about as fast as the old Microsoft Dalia clips). One instruction text (INSTR) for all.
  * Words, drill sentences, dictation chunks, grammar items, tap-hint words, rule-card examples, Settings samples: each clip is
    read by ONE of the six voices "at random", but deterministically: sha1(normalized text) picks the voice, so re-runs are stable
    and the mix stays roughly balanced. The manifest files these under the pseudo-voice 'mix' (manifest.main), so the app's
    lookup(text) is unchanged.
  * Stories: each speaker (narrator included) gets a distinct voice, the same for every line by that speaker in the story; a
    story uses exactly as many voices as it has speakers (never all six), picked at random seeded by the unit id, matching gender
    where clear (cedar/verse male, marin/coral/sage female, alloy neutral; content.json "speakers" gives m/f). The cast is
    stored in content.json (unit.story.voices) the first time a story is cast and reused afterwards, so it never shifts.
  * Speed check: speech rate (letters per second of trimmed audio) is measured for every clip of 20+ letters; clips slower than
    SLOW x their voice's median, or suspiciously long (possible garbled take), are retaken up to RETAKES times, keeping the fastest.
  * Clip names are a hash of voice + speed + instruction + encoding + text, so a rebuild only records new/changed text; clips
    nothing uses are deleted. Audio: trimmed lead/tail silence, loudness-normalised (the six voices differ by ~15 dB raw),
    mono 24 kHz 32 kbps MP3."""
import functools, hashlib, http.server, json, os, random, re, shutil, socketserver, statistics, subprocess, sys, tempfile, threading, time, unicodedata
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'audio')
MODEL = 'gpt-4o-mini-tts'
VOICES = {'coral': 1.3, 'verse': 1.45, 'marin': 1.3, 'cedar': 1.15, 'alloy': 1.3, 'sage': 1.45}  # voice → API speed
ORDER = ['coral', 'verse', 'marin', 'cedar', 'alloy', 'sage']
GENDER = {'cedar': 'm', 'verse': 'm', 'marin': 'f', 'coral': 'f', 'sage': 'f', 'alloy': 'n'}
MAIN, SECOND = 'mix', 'cedar'   # 'mix' = the per-text random voice; SECOND reads the Settings "second voice" sample
INSTR = ('Habla en español mexicano natural, acento del centro/sur de México, tono cálido y relajado. '
         'Ritmo rápido y natural, como un mexicano nativo platicando con un amigo, sin pausas exageradas ni pronunciación de maestro.')
KBPS = 64  # v9.19: 64 kbps mono 24 kHz, like the approved samples (units 1-30 stay as recorded at 32 kbps)
TRIM = 'silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.05,areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.15,areverse'
NORM = 'loudnorm=I=-16:TP=-1.5:LRA=11'  # v9.19: matches the approved samples
# v9.17 clips (units 1-30) were named with the old settings; their names must not change, or a rebuild would re-record them.
LEGACY_KBPS, LEGACY_NORM = 32, 'loudnorm=I=-18:TP=-1.5:LRA=11'
RAW_DIR = os.environ.get('AUDIO_RAW_DIR', '/workspace/audio-raw')  # raw OpenAI WAVs, outside the repo, so re-encoding never costs credits again
SLOW, RETAKES, MIN_LETTERS, WORKERS = 0.82, 2, 20, 8
STATS = os.environ.get('AUDIO_STATS', os.path.join(tempfile.gettempdir(), 'audio_build_stats.json'))  # outside the repo

norm = lambda t: re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(t))).strip().lower()  # = Rec.norm in audio.js
letters = lambda t: len(re.findall(r'[^\W\d_]', t))
def mix_voice(text): return ORDER[int(hashlib.sha1(('mix|' + norm(text)).encode()).hexdigest(), 16) % len(ORDER)]
def clip_hash(vid, text): return hashlib.sha1(f'{MODEL}|{vid}|{VOICES[vid]}|{INSTR}|{KBPS}|{TRIM}|{NORM}|{norm(text)}'.encode()).hexdigest()[:14]
def legacy_hash(vid, text): return hashlib.sha1(f'{MODEL}|{vid}|{VOICES[vid]}|{INSTR}|{LEGACY_KBPS}|{TRIM}|{LEGACY_NORM}|{norm(text)}'.encode()).hexdigest()[:14]

def cast_story(uid, lines, genders):
    """speaker ('' = narrator) → voice: distinct voices, one per speaker, gender-matched where possible, seeded by the unit id."""
    rng = random.Random('cast|' + uid)
    speakers = []
    for l in lines:
        s = l.get('s') or ''
        if s and s not in speakers: speakers.append(s)
    if len(speakers) + 1 > len(ORDER): raise SystemExit(f'{uid}: {len(speakers) + 1} speakers but only {len(ORDER)} voices')
    cast, used = {}, set()
    for s in sorted(speakers, key=lambda s: rng.random()):  # random order so no character always gets first pick
        g = genders.get(s)
        same = [v for v in ORDER if GENDER[v] == g and v not in used]
        neutral = [v for v in ORDER if GENDER[v] == 'n' and v not in used]
        pool = same + neutral if same else neutral or [v for v in ORDER if v not in used]
        if same and neutral and rng.random() < 0.75: pool = same  # mostly a gendered voice; alloy sometimes
        v = rng.choice(pool); cast[s] = v; used.add(v)
    cast[''] = rng.choice([v for v in ORDER if v not in used]); used.add(cast[''])
    return {'': cast[''], **{s: cast[s] for s in speakers}}

def valid_cast(cast, lines):
    need = {l.get('s') or '' for l in lines} | {''}
    vals = list(cast.values()) if isinstance(cast, dict) else []
    return isinstance(cast, dict) and set(cast) == need and all(v in VOICES for v in vals) and len(set(vals)) == len(vals)

def speakables():
    from playwright.sync_api import sync_playwright
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a): pass
    with socketserver.TCPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=ROOT)) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            b = p.chromium.launch(); pg = b.new_page()
            pg.goto(f'http://127.0.0.1:{srv.server_address[1]}/'); pg.wait_for_function('window.__app && __app.content')
            data = pg.evaluate('__app.speakables()'); b.close()
        srv.shutdown()
    return data

def probe(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True)
    try: return float(r.stdout.strip())
    except ValueError: return 0.0

def tts_once(vid, text, dest):
    body = json.dumps({'model': MODEL, 'voice': vid, 'input': text, 'instructions': INSTR, 'speed': VOICES[vid], 'response_format': 'wav'}).encode()
    key = os.environ['OPENAI_API_KEY']
    for attempt in range(6):
        req = urllib.request.Request('https://api.openai.com/v1/audio/speech', data=body, headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=120) as r: raw = r.read()
            if len(raw) < 500: raise ValueError('tiny response')
            os.makedirs(RAW_DIR, exist_ok=True)
            src = os.path.join(RAW_DIR, os.path.basename(dest).split('.')[0] + '.wav')  # keep the raw WAV (dest name = clip hash)
            with open(src + '.tmp', 'wb') as f: f.write(raw)
            os.replace(src + '.tmp', src)
            subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', src, '-af', f'{TRIM},{NORM}', '-ac', '1', '-ar', '24000', '-b:a', f'{KBPS}k',
                            '-map_metadata', '-1', dest], check=True)
            return probe(dest)
        except urllib.error.HTTPError as e:
            msg = f'HTTP {e.code}'
            if e.code not in (429, 500, 502, 503, 504): print('FAILED', vid, text[:60], msg, file=sys.stderr); return 0.0
        except Exception as e: msg = type(e).__name__
        time.sleep(min(30, 2 * 2 ** attempt))
    print('FAILED', vid, text[:60], msg, file=sys.stderr); return 0.0

def main():
    if not os.environ.get('OPENAI_API_KEY'): raise SystemExit('set OPENAI_API_KEY in the environment')
    cpath = os.path.join(ROOT, 'content.json')
    content = json.load(open(cpath)); genders = content.get('speakers', {})
    casts, changed = {}, False
    for u in content['units']:
        st = u['story']
        if not valid_cast(st.get('voices'), st['lines']): st['voices'] = cast_story(u['id'], st['lines'], genders); changed = True
        casts[u['id']] = st['voices']
    if changed:
        with open(cpath, 'w') as f: f.write(json.dumps(content, ensure_ascii=False, indent=1) + '\n')
        print('cast new stories → content.json')
    data = speakables()
    jobs = {}      # (manifest voice, norm text) → (recorded voice, text)
    for t in data['main']: jobs.setdefault((MAIN, norm(t)), (mix_voice(t), t))
    for uid, spk, t in data['story']: v = casts[uid].get(spk, casts[uid]['']); jobs.setdefault((v, norm(t)), (v, t))
    for t in data['second']: jobs.setdefault((SECOND, norm(t)), (SECOND, t))
    os.makedirs(OUT, exist_ok=True)
    files, clips = {}, {}   # clips: hash → (voice, text)
    for (mv, key), (vid, text) in jobs.items():
        h = clip_hash(vid, text)
        old = legacy_hash(vid, text)  # v9.19: a clip already recorded at the old 32 kbps settings keeps its file and is never re-recorded
        if old != h and not os.path.exists(os.path.join(OUT, h + '.mp3')) and os.path.exists(os.path.join(OUT, old + '.mp3')): h = old
        files.setdefault(mv, {})[key] = h; clips[h] = (vid, text)
    stats = json.load(open(STATS)) if os.path.exists(STATS) else {}
    todo = [h for h in clips if not os.path.exists(os.path.join(OUT, h + '.mp3'))]
    print(f'{len(jobs)} entries, {len(clips)} clips ({len(todo)} to record)', flush=True)
    done = [0]
    def rec(h):
        vid, text = clips[h]; d = tts_once(vid, text, os.path.join(OUT, h + '.mp3'))
        stats[h] = {'v': vid, 't': text, 'd': d, 'takes': stats.get(h, {}).get('takes', 0) + 1}
        done[0] += 1
        if done[0] % 100 == 0: print(f'  {done[0]}/{len(todo)}', flush=True)
        return d
    with ThreadPoolExecutor(WORKERS) as ex: list(ex.map(rec, todo))
    for h in clips:  # clips from an earlier run without stats
        if h not in stats or not stats[h].get('d'): vid, text = clips[h]; stats[h] = {'v': vid, 't': text, 'd': probe(os.path.join(OUT, h + '.mp3')), 'takes': stats.get(h, {}).get('takes', 1)}
    # speed check: retake slow / overlong outliers, keep the fastest take
    for rnd in range(RETAKES):
        rate = {h: letters(s['t']) / s['d'] for h, s in stats.items() if h in clips and s['d'] > 0 and letters(s['t']) >= MIN_LETTERS}
        med = {v: statistics.median([r for h, r in rate.items() if stats[h]['v'] == v] or [1]) for v in VOICES}
        bad = [h for h, r in rate.items() if r < SLOW * med[stats[h]['v']] and stats[h]['takes'] <= rnd + 1]
        bad += [h for h in clips if stats[h]['d'] <= 0.15]
        print(f'speed check round {rnd + 1}: {len(bad)} to retake (medians {", ".join(f"{v} {m:.1f}" for v, m in med.items())} letters/s)', flush=True)
        if not bad: break
        def retake(h):
            vid, text = clips[h]; dest = os.path.join(OUT, h + '.mp3'); tmp = dest + '.retake.mp3'
            d = tts_once(vid, text, tmp); stats[h]['takes'] += 1
            if d > 0 and (stats[h]['d'] <= 0.15 or d < stats[h]['d']): os.replace(tmp, dest); stats[h]['d'] = d; stats[h]['retaken'] = True
            elif os.path.exists(tmp): os.remove(tmp)
        with ThreadPoolExecutor(WORKERS) as ex: list(ex.map(retake, bad))
    json.dump(stats, open(STATS, 'w'), ensure_ascii=False)
    failed = [h for h in clips if not os.path.exists(os.path.join(OUT, h + '.mp3')) or os.path.getsize(os.path.join(OUT, h + '.mp3')) < 300]
    for mv in files: files[mv] = {k: h for k, h in files[mv].items() if h not in failed}
    keep = {h + '.mp3' for m in files.values() for h in m.values()}
    removed = 0
    for f in os.listdir(OUT):
        if f.endswith('.mp3') and f not in keep: os.remove(os.path.join(OUT, f)); removed += 1
    man = {'v': 2, 'engine': MODEL, 'main': MAIN, 'second': SECOND, 'voices': {v: f'{MODEL} {v} @{VOICES[v]}' for v in ORDER},
           'kbps': KBPS, 'cast': casts, 'files': {v: dict(sorted(m.items())) for v, m in sorted(files.items())}}
    with open(os.path.join(OUT, 'manifest.json'), 'w') as f: json.dump(man, f, ensure_ascii=False, separators=(',', ':'))
    size = sum(os.path.getsize(os.path.join(OUT, f)) for f in keep)
    by = {}
    for f in keep: v = clips[f[:-4]][0]; by[v] = by.get(v, 0) + 1
    print(f'{len(keep)} clips, failed {len(failed)}, removed {removed}; {size / 1e6:.1f} MB + manifest {os.path.getsize(os.path.join(OUT, "manifest.json")) / 1e3:.0f} KB')
    print('by voice: ' + ', '.join(f'{v} {by.get(v, 0)}' for v in ORDER))
    sys.exit(1 if failed else 0)

if __name__ == '__main__':
    main()
