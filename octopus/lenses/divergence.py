"""What each kind of source says that the others don't.
Weighted log-odds with an informative Dirichlet prior (Monroe, Colaresi & Quinn 2008)."""
import numpy as np
from sklearn.feature_extraction.text import CountVectorizer

from .common import STOP, TOKEN


def run(corpus, claims, per_group=10, min_docs=10):
    groups = corpus.category.fillna("other")
    if groups.nunique() < 2:
        return []
    texts = (corpus.title.fillna("") + " " + corpus.text.fillna("").str[:20000]).tolist()
    cv = CountVectorizer(stop_words=list(STOP), token_pattern=TOKEN, ngram_range=(1, 2), min_df=4, max_features=30000)
    X = cv.fit_transform(texts)
    terms = cv.get_feature_names_out()
    total = np.asarray(X.sum(0)).ravel().astype(float)
    alpha = total / total.sum() * 500  # prior strength
    a0 = alpha.sum()
    out = []
    for g in groups.unique():
        mask = (groups == g).values
        if mask.sum() < min_docs or (~mask).sum() < min_docs:
            continue
        yi = np.asarray(X[mask].sum(0)).ravel().astype(float)
        yj = total - yi
        ni, nj = yi.sum(), yj.sum()
        d = (np.log((yi + alpha) / (ni + a0 - yi - alpha)) - np.log((yj + alpha) / (nj + a0 - yj - alpha)))
        var = 1 / (yi + alpha) + 1 / (yj + alpha)
        z = d / np.sqrt(var)
        idx = [i for i in np.argsort(-z) if yi[i] >= 5][:per_group]
        if not idx or z[idx[0]] < 3:
            continue
        words = [terms[i] for i in idx]
        under = [terms[i] for i in np.argsort(z) if yj[i] >= 10][:per_group]
        ev = list(corpus[mask].id.astype(int)[:10])
        out.append({
            "title": f"{g.capitalize()} sources talk about [{', '.join(words[:5])}] far more than everyone else",
            "strength": float(min(z[idx[0]] / 2, 20)),
            "detail": {"group": g, "docs": int(mask.sum()),
                       "over_used": [{"term": terms[i], "z": round(float(z[i]), 1)} for i in idx],
                       "under_used": under},
            "evidence": ev,
        })
    return out
