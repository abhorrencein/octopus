"""Themes nobody predefined (TF-IDF + NMF). Flags topics that are rising fast or owned by one kind of source."""
import numpy as np
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import TfidfVectorizer

from .common import STOP, TOKEN, month_index


def run(corpus, claims):
    n = len(corpus)
    if n < 30:
        return []
    k = int(min(15, max(4, n // 25)))
    texts = (corpus.title.fillna("") + " " + corpus.text.fillna("").str[:20000]).tolist()
    tf = TfidfVectorizer(stop_words=list(STOP), token_pattern=TOKEN, ngram_range=(1, 2),
                         min_df=3, max_df=0.5, sublinear_tf=True, max_features=40000)
    X = tf.fit_transform(texts)
    model = NMF(n_components=k, init="nndsvda", random_state=0, max_iter=400)
    W = model.fit_transform(X)
    terms = tf.get_feature_names_out()
    lead = W.argmax(1)
    strong = W.max(1) > 0
    cats = corpus.category.fillna("other").values
    corpus_share = {c: (cats == c).mean() for c in set(cats)}
    has_date = corpus.published.notna().values
    mi, _ = month_index(list(corpus.published.where(corpus.published.notna(), None)))
    out = []
    for t in range(k):
        members = np.where((lead == t) & strong)[0]
        if len(members) < 5:
            continue
        top_terms = [terms[i] for i in model.components_[t].argsort()[::-1][:8]]
        # who owns it
        mc = cats[members]
        owner, own_share = max(((c, (mc == c).mean()) for c in set(mc)), key=lambda x: x[1])
        lift = own_share / max(corpus_share[owner], 1e-3)
        conc = np.log2(lift) * np.sqrt(len(members)) / 2 if own_share > 0.5 else 0.0
        # rising or fading: slope of monthly share
        trend_z, slope = 0.0, 0.0
        dated = members[has_date[members]]
        if len(dated) >= 8 and mi.max() >= 5:
            months = mi.max() + 1
            tot = np.bincount(mi[mi >= 0], minlength=months).astype(float)
            cnt = np.bincount(mi[dated], minlength=months).astype(float)
            ok = tot > 0
            x, y = np.arange(months)[ok], (cnt[ok] / tot[ok])
            if len(x) >= 4 and y.std() > 0:
                b = np.polyfit(x, y, 1)
                resid = y - np.polyval(b, x)
                se = np.sqrt((resid ** 2).sum() / max(len(x) - 2, 1)) / np.sqrt(((x - x.mean()) ** 2).sum())
                slope, trend_z = float(b[0]), float(abs(b[0]) / max(se, 1e-6))
        strength = max(conc, trend_z, 1.0)
        direction = "rising" if slope > 0 and trend_z >= 2 else "fading" if slope < 0 and trend_z >= 2 else None
        label = ", ".join(top_terms[:4])
        bits = [f"{len(members)} docs"]
        if direction:
            bits.append(direction)
        if own_share > 0.5 and lift > 1.5:
            bits.append(f"{own_share:.0%} from {owner} sources")
        out.append({
            "title": f"Topic [{label}]: " + ", ".join(bits),
            "strength": float(min(strength, 20)),
            "detail": {"terms": top_terms, "docs": int(len(members)), "owner": owner,
                       "owner_share": round(float(own_share), 3), "lift": round(float(lift), 2),
                       "trend": direction, "slope_per_month": round(slope, 4)},
            "evidence": [int(corpus.id.iloc[i]) for i in members[np.argsort(-W[members, t])][:10]],
        })
    return out
