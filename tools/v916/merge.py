"""Merge v9.16 units / patterns / glosses / speakers into content.json (idempotent)."""
import json, importlib, sys, os
sys.path.insert(0, os.path.dirname(__file__))
ROOT = os.path.join(os.path.dirname(__file__), '..', '..')
ORDER = ['u11', 'u12', 'ta6', 'u13', 'u14', 'ta7', 'u15', 'u16', 'ta8', 'u17', 'u18', 'ta9', 'u19', 'u20', 'ta10']
p = os.path.join(ROOT, 'content.json'); C = json.load(open(p))
done = []
for uid in ORDER:
    try: m = importlib.import_module(uid)
    except ModuleNotFoundError: continue
    u = m.UNIT; C['units'] = [x for x in C['units'] if x['id'] != uid] + [u]; done.append(uid)
    for k, v in getattr(m, 'SPEAKERS', {}).items(): C['speakers'][k] = v
for mod in ['patterns', 'glosses']:
    try: m = importlib.import_module(mod)
    except ModuleNotFoundError: continue
    for k, v in getattr(m, 'PATTERNS', {}).items(): C['patterns'][k] = v
    for k, v in getattr(m, 'GLOSSES', {}).items(): C['glosses'].setdefault(k, v)
sec = next(s for s in C['sections'] if s.get('units'))
base = [x for x in sec['units'] if x not in ORDER]
sec['units'] = base + [x for x in ORDER if x in done]
json.dump(C, open(p, 'w'), ensure_ascii=False, indent=1)
print('merged', done)
