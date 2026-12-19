"""Who and what keeps turning up together, and who rose late in the year.
Entities are capitalised phrases and acronyms (no AI), counted once per document."""
import re
from collections import Counter
from itertools import combinations

import numpy as np

CAP = re.compile(r"\b(?:[A-Z][a-z]+(?:\s+(?:of|and|the|de|ka|ki)\s+|\s+)){1,3}[A-Z][a-z]+\b|\b[A-Z]{2,6}\b")
JUNK = set("""The This That These Those It In On At For From By With And Or But As Is Are Was Were Government Ministry
India Indian Minister Shri Smt Dr Mr Ms Mrs Delhi New Year January February March April May June July August September
October November December Monday Tuesday Wednesday Thursday Friday Saturday Sunday PDF PIB THE AND FOR NO ANSWER
GOVERNMENT MINISTRY TOURISM INDIA LOK SABHA RAJYA QUESTION UNSTARRED STARRED""".split())


def _ents(text):
    found = set()
    for m in CAP.finditer(text[:30000]):
        e = " ".join(m.group(0).split())
        first = e.split()[0]
        if e in JUNK or first in JUNK and len(e.split()) == 1:
            continue
        if len(e) < 3:
            continue
        found.add(e)
    return found


def run(corpus, claims, top_pairs=10, top_risers=8, min_support=4):
    docs = [(_ents((t or "") + " " + (x or "")), p) for t, x, p in zip(corpus.title, corpus.text, corpus.published)]
    n = len(docs)
    if n < 30:
        return []
    df = Counter(e for es, _ in docs for e in es)
    keep = {e for e, c in df.items() if c >= min_support and c <= 0.5 * n}
    pair = Counter()
    for es, _ in docs:
        for a, b in combinations(sorted(es & keep), 2):
            pair[(a, b)] += 1
    out = []
    scored = []
    for (a, b), c in pair.items():
        if c < min_support:
            continue
        pmi = np.log2(c * n / (df[a] * df[b]))
        if pmi > 2 and a not in b and b not in a:
            scored.append((pmi * np.log2(c), a, b, c, pmi))
    for s, a, b, c, pmi in sorted(scored, reverse=True)[:top_pairs]:
        ev = [int(i) for i, (es, _) in zip(corpus.id, docs) if a in es and b in es][:10]
        out.append({
            "title": f"{a} + {b}: together in {c} documents, {2 ** pmi:.0f}× more than chance",
            "strength": float(min(s / 2, 20)),
            "detail": {"a": a, "b": b, "together": int(c), "a_docs": df[a], "b_docs": df[b], "pmi": round(float(pmi), 2)},
            "evidence": ev,
        })
    # risers: share in second half of the window vs first half
    dated = [(es, p) for es, p in docs if p is not None]
    if len(dated) >= 40:
        mid = sorted(p for _, p in dated)[len(dated) // 2]
        h1 = [es for es, p in dated if p < mid]
        h2 = [es for es, p in dated if p >= mid]
        c1 = Counter(e for es in h1 for e in es if e in keep)
        c2 = Counter(e for es in h2 for e in es if e in keep)
        rise = []
        for e in keep:
            a, b = c1[e] + 0.5, c2[e] + 0.5
            if c2[e] < min_support:
                continue
            lr = np.log2((b / len(h2)) / (a / len(h1)))
            z = lr / np.sqrt(1 / a + 1 / b) * 0.7
            if lr > 1.5:
                rise.append((z, e, c1[e], c2[e], lr))
        for z, e, x1, x2, lr in sorted(rise, reverse=True)[:top_risers]:
            out.append({
                "title": f"{e} rose late in the period: {x1} → {x2} documents (first half vs second)",
                "strength": float(min(z, 20)),
                "detail": {"entity": e, "first_half": int(x1), "second_half": int(x2), "split_date": str(mid),
                           "log2_rise": round(float(lr), 2)},
                "evidence": [int(i) for i, (es, p) in zip(corpus.id, docs) if e in es and p is not None and p >= mid][:10],
            })
    return out
