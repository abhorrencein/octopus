"""What suddenly spiked: terms whose monthly document count jumps far above their own usual rate.
Baseline is the median share across the other months (robust to multi-month bursts);
strength is a Poisson z of the peak month's count against that baseline."""
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

from .common import STOP, TOKEN, month_index, month_label, snippet


def run(corpus, claims, top=15, z_min=5.0):
    docs = corpus[corpus.published.notna()]
    if len(docs) < 40:
        return []
    mi, base = month_index(list(docs.published))
    n_months = mi.max() + 1
    if n_months < 4:
        return []
    texts = (docs.title.fillna("") + " " + docs.text.fillna("").str[:20000]).tolist()
    cv = CountVectorizer(stop_words=list(STOP), token_pattern=TOKEN, ngram_range=(1, 2),
                         min_df=5, max_df=0.4, binary=True, max_features=30000)
    X = cv.fit_transform(texts).tocsc()
    terms = cv.get_feature_names_out()
    per_month = np.bincount(mi, minlength=n_months).astype(float)
    active = per_month > 0
    floor = 0.5 / per_month[active].mean()
    found = []
    for j in range(X.shape[1]):
        rows = X[:, j].indices
        counts = np.bincount(mi[rows], minlength=n_months).astype(float)
        share = np.where(active, counts / np.where(active, per_month, 1), np.nan)
        k = int(np.nanargmax(share))
        if counts[k] < 5:
            continue
        rest = np.delete(share, k)
        rest = rest[~np.isnan(rest)]
        if len(rest) < 3:
            continue
        baseline = max(float(np.median(rest)), floor)
        expected = baseline * per_month[k]
        z = (counts[k] - expected) / np.sqrt(expected + 1)
        if z >= z_min and share[k] >= 3 * baseline:
            found.append((z, j, k, counts[k], share[k], baseline))
    found.sort(reverse=True)
    # one finding per burst: terms that spiked in the same month in the same documents are one story
    groups = []
    for z, j, k, c, sh, baseline in found:
        docs_j = set(X[:, j].indices[mi[X[:, j].indices] == k])
        for g in groups:
            if g["k"] == k and len(docs_j & g["docs"]) / len(docs_j | g["docs"]) >= 0.6:
                g["terms"].append(terms[j])
                break
        else:
            groups.append({"k": k, "docs": docs_j, "terms": [terms[j]], "z": z, "c": c, "sh": sh, "b": baseline})
    out = []
    for g in groups[:top]:
        # lead with the longest (most specific) phrase among the group's top terms
        lead = max(g["terms"][:6], key=len)
        ev = [int(docs.id.iloc[r]) for r in sorted(g["docs"])][:10]
        first = docs[docs.id == ev[0]].iloc[0] if ev else None
        out.append({
            "title": f"“{lead}” spiked in {month_label(base, g['k'])}: {g['sh']:.0%} of documents vs {g['b']:.0%} usually",
            "strength": float(min(g["z"] / 2, 20)),
            "detail": {"term": lead, "related_terms": g["terms"][:12], "month": month_label(base, g["k"]),
                       "docs_that_month": int(g["c"]), "share": round(float(g["sh"]), 3),
                       "usual_share": round(float(g["b"]), 3), "z": round(float(g["z"]), 1),
                       "example": snippet(first.text, lead) if first is not None else None},
            "evidence": ev,
        })
    return out
