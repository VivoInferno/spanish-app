/* v9.12 practice mix: about 75% of a Practice session strengthens words from earlier units (weak / lapsed / due first, plus a
   few strong ones for retention) and about 25% is grammar. Pure helpers (unit-tested in Node); app.js builds the drills. */
(function (root) {
  const GRAMMAR_SHARE = 0.25, STRONG_SHARE = 0.2;
  // how many of n drills are grammar: n * 25%, the fraction rounded randomly so the long-run share is exactly 25%
  function grammarCount(n, rnd) { const x = n * GRAMMAR_SHARE, f = Math.floor(x); return f + ((rnd || Math.random)() < x - f ? 1 : 0); }
  // lower = needs practice sooner: due today, lapsed or low stability, then low recall probability (+ a little noise)
  function score(c, now, eod, recall, rnd) {
    const due = c.due <= eod ? 0 : 1, weak = (c.lapses || 0) > 0 || c.s < 7 ? 0 : 1;
    // more lapses = higher up (a word that keeps slipping beats one lapsed once); a little noise so sessions differ
    return due * 2 + weak + recall(c, now) * 0.5 - Math.min(c.lapses || 0, 4) * 0.15 + (rnd || Math.random)() * 0.4;
  }
  const isStrong = (c, eod) => c.due > eod && !((c.lapses || 0) > 0 || c.s < 7);
  /**
   * pick(cands, n, o) -> up to n unique ids. cands: [{ id, c (card), early (word from an earlier unit) }].
   * Earlier-unit words come first; current-unit words only fill what earlier units cannot. ~20% of the picks are strong,
   * not-due words (retention); the rest are the weakest / most due. o: { now, eod, recall(c, now), rnd }.
   */
  function pick(cands, n, o) {
    const rnd = o.rnd || Math.random, sc = x => score(x.c, o.now, o.eod, o.recall, rnd);
    const rank = list => list.map(x => ({ x, k: sc(x) })).sort((a, b) => a.k - b.k).map(y => y.x);
    const early = rank(cands.filter(x => x.early)), cur = rank(cands.filter(x => !x.early));
    const order = early.concat(cur), out = [], seen = new Set();
    const take = x => { if (x && !seen.has(x.id)) { seen.add(x.id); out.push(x); } };
    const want = Math.min(n, order.length), nStrong = Math.min(Math.round(want * STRONG_SHARE), order.filter(x => isStrong(x.c, o.eod)).length);
    order.filter(x => !isStrong(x.c, o.eod)).slice(0, want - nStrong).forEach(take); // weakest / most due first, earlier units first
    const strongs = (arr => arr.map(x => ({ x, r: rnd() })).sort((a, b) => a.r - b.r).map(y => y.x))(order.filter(x => isStrong(x.c, o.eod) && !seen.has(x.id)));
    strongs.filter(x => x.early).concat(strongs.filter(x => !x.early)).slice(0, nStrong).forEach(take);
    order.forEach(x => { if (out.length < want) take(x); }); // not enough weak ones: the next best fill the rest
    return out.map(x => x.id);
  }
  const Review = { GRAMMAR_SHARE, STRONG_SHARE, grammarCount, score, isStrong, pick };
  if (typeof module !== 'undefined' && module.exports) module.exports = Review; else root.Review = Review;
})(this);
