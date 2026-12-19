"""Documents unlike everything else in the corpus: often the most interesting reads."""
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from .common import STOP, TOKEN


def run(corpus, claims, top=10):
    words = corpus.text.fillna("").str.split().str.len()
    c = corpus[words >= 150].reset_index(drop=True)
    if len(c) < 30:
        return []
    tf = TfidfVectorizer(stop_words=list(STOP), token_pattern=TOKEN, min_df=2, max_df=0.5, sublinear_tf=True)
    X = tf.fit_transform((c.title.fillna("") + " " + c.text.str[:20000]).tolist())
    S = cosine_similarity(X)
    np.fill_diagonal(S, 0)
    k = min(5, len(c) - 1)
    nearest = np.sort(S, 1)[:, -k:].mean(1)  # mean of 5 nearest: one look-alike shouldn't hide an outlier
    mu, sd = nearest.mean(), max(nearest.std(), 1e-6)
    z = (mu - nearest) / sd
    terms = tf.get_feature_names_out()
    out = []
    for i in np.argsort(-z)[:top]:
        if z[i] < 1.5:
            break
        row = X[i].toarray().ravel()
        key = [terms[j] for j in row.argsort()[::-1][:6]]
        out.append({
            "title": f"Odd one out: “{(c.title[i] or c.url[i])[:120]}” ({c.category[i]})",
            "strength": float(min(z[i], 20)),
            "detail": {"doc_id": int(c.id[i]), "url": c.url[i], "neighbour_similarity": round(float(nearest[i]), 3),
                       "distinctive_terms": key},
            "evidence": [int(c.id[i])],
        })
    return out
