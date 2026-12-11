"""v9.16 content helpers: compact builders for units 16-30 (u11-u20, ta6-ta10)."""
def W(id, es, en, accept, note=None, alt=None, esAlt=None):
    d = {"id": id, "es": es, "en": en, "accept": accept}
    if note: d["note"] = note
    if esAlt: d["esAlt"] = esAlt
    if alt: d["alt"] = [{"w": w, "note": n} for w, n in alt]
    return d
def S(es, en, k, f, h=None, d=None, swaps=None):
    x = {"es": es, "en": en, "k": k, "f": f}
    if h: x["h"] = h
    if swaps: x["swaps"] = [{"w": a, "for": b} for a, b in swaps]
    if d: x["dict"] = {"es": d[0], "en": d[1]}
    return x
def L(s, es, en):
    return {"s": s, "es": es, "en": en}
def Q(after, q, o, k=None, p=None, n=None, w=None):
    x = {"after": after, "q": q, "o": o}
    if k: x["k"] = k
    if p: x["p"] = p
    if n: x["n"] = n
    if w: x["w"] = w
    return x
def I(q, o, en, n, w, easy=False):
    x = {"q": q, "o": o, "en": en, "n": n, "w": w}
    if easy: x["easy"] = True
    return x
def unit(id, title, titleEn, focus, words, sentences, story_title, lines, qs, ta=False, note=None):
    u = {"id": id}
    if ta: u["ta"] = True
    u.update({"title": title, "titleEn": titleEn, "level": "B1"})
    if note: u["note"] = note
    u.update({"focus": focus, "words": words, "sentences": sentences, "story": {"title": story_title, "lines": lines, "qs": qs}})
    return u
TA_NOTE = "Tres Aguas work unit. Prices, lot counts and lot statuses here are practice examples, not current figures."
