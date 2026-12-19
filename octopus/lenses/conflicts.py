"""The same statistic quoted differently: claims with near-identical context, same unit and
period, from different documents, whose values disagree."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


def run(corpus, claims, top=20, sim_min=0.55):
    if claims is None or len(claims) < 10:
        return []
    cl = claims[claims.metric.notna() & claims.period.notna()].reset_index(drop=True)
    cat = dict(zip(corpus.id, corpus.category))
    out, seen = [], set()
    for (unit, period), g in cl.groupby(["unit", "period"]):
        if len(g) < 2 or len(g) > 4000:
            continue
        g = g.reset_index(drop=True)
        tf = TfidfVectorizer(token_pattern=r"(?u)\b[a-z][a-z-]{2,}\b").fit(g.metric)
        S = cosine_similarity(tf.transform(g.metric))
        ii, jj = np.where(np.triu(S, 1) >= sim_min)
        for i, j in zip(ii, jj):
            a, b = g.iloc[i], g.iloc[j]
            if a.doc_id == b.doc_id or a.value == 0 or b.value == 0:
                continue
            if unit == "pct":
                gap = abs(a.value - b.value)
                if gap < 0.5:
                    continue
                rel = gap / max(abs(a.value), abs(b.value))
            else:
                rel = abs(a.value - b.value) / max(abs(a.value), abs(b.value))
                if rel < 0.03 or rel > 0.9:  # same figure rounded, or clearly a different quantity
                    continue
            key = (a.metric, period, round(min(a.value, b.value), 3), round(max(a.value, b.value), 3))
            if key in seen:
                continue
            seen.add(key)
            cross = cat.get(a.doc_id) != cat.get(b.doc_id)
            strength = S[i, j] * 6 * (1 + rel) * (1.3 if cross else 1)
            out.append({
                "title": f"Same figure, different numbers: {a.metric} ({period}) – {a.raw} vs {b.raw}",
                "strength": float(min(strength, 20)),
                "detail": {"metric": a.metric, "period": period, "unit": unit,
                           "a": {"raw": a.raw, "value": a.value, "doc_id": int(a.doc_id), "sentence": a.sentence,
                                 "category": cat.get(a.doc_id)},
                           "b": {"raw": b.raw, "value": b.value, "doc_id": int(b.doc_id), "sentence": b.sentence,
                                 "category": cat.get(b.doc_id)},
                           "relative_gap": round(float(rel), 3), "similarity": round(float(S[i, j]), 2)},
                "evidence": [int(a.doc_id), int(b.doc_id)],
            })
    out.sort(key=lambda f: f["strength"], reverse=True)
    return out[:top]
