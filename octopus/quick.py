"""Quick-and-dirty probe: theme in, report out. No database, no secrets.

python -m octopus quick "Tourism in India" --keywords "tourism,tourists,hospitality,pilgrims" --from 2026-01-01 --to 2026-12-31
"""
import re
from datetime import date

import pandas as pd

from . import claims as claims_mod
from . import collectors, extract, http, lenses
from .relevance import scorer


def run(name, keywords, date_from, date_to, fetch_text=300, out="report.md"):
    theme = {"keywords": keywords, "exclude": [], "date_from": date_from, "date_to": date_to}
    q = "(" + " OR ".join(f'"{k}"' if " " in k else k for k in keywords[:6]) + ")"
    sources = [
        ("news", "GDELT news (Indian outlets)", {"kind": "gdelt", "config": {"query": q, "extra": "sourcecountry:IN sourcelang:english", "window_days": 30}}),
        ("research", "OpenAlex papers", {"kind": "openalex", "config": {"search": " ".join(keywords[:3]) + " India", "max": 1000}}),
    ]
    rows, notes = [], []
    for cat, label, src in sources:
        try:
            items = list(collectors.run(src, theme, limit=6000))
            notes.append(f"{label}: {len(items)} items")
        except Exception as e:
            notes.append(f"{label}: FAILED ({e!r})"[:200])
            items = []
        for it in items:
            rows.append({"url": it["url"], "title": it.get("title") or "", "published": it.get("published"),
                         "text": it.get("text") or "", "category": cat, "source_name": label,
                         "domain": (it.get("meta") or {}).get("domain")})
    df = pd.DataFrame(rows).drop_duplicates("url")
    if df.empty:
        return _write(out, name, notes, [], pd.DataFrame(), pd.DataFrame())

    # full text for a sample of news articles (headlines alone are thin for claims)
    news = df[(df.category == "news") & (df.text == "")]
    got = 0
    for i, r in news.sample(min(fetch_text, len(news)), random_state=0).iterrows():
        try:
            resp = http.get(r.url, timeout=30, tries=1)
            df.at[i, "text"] = extract.from_bytes(resp.content, resp.headers.get("content-type", ""), r.url)["text"]
            got += 1
        except Exception:
            pass
    notes.append(f"full text fetched for {got} of {len(news)} news articles (sample)")

    sc = scorer(theme)
    df["score"] = [sc(t, x) for t, x in zip(df.title, df.text)]
    df = df[df.score >= 1].reset_index(drop=True)
    df["text"] = df.text.where(df.text != "", df.title)
    df["id"] = range(1, len(df) + 1)
    df["source_id"] = df.category.factorize()[0]
    df["published"] = df.published.where(df.published.notna(), None)
    df["theme_to"] = date_to
    cl = [dict(c, doc_id=i) for i, t in zip(df.id, df.text) for c in claims_mod.extract(t)]
    cl = pd.DataFrame(cl)
    notes.append(f"relevant documents: {len(df)} ({df.category.value_counts().to_dict()}); claims: {len(cl)}")
    found = lenses.run_all(df, cl, log=lambda *a: notes.append(" ".join(map(str, a))))
    return _write(out, name, notes, found, df, cl)


def _write(out, name, notes, found, df, cl):
    url = dict(zip(df.id, df.url)) if not df.empty else {}
    title = dict(zip(df.id, df.title)) if not df.empty else {}
    L = [f"# Octopus quick probe: {name}", f"_Generated {date.today()}_", "", "## Run", *[f"- {n}" for n in notes], ""]
    L += ["## Top surprises", ""]
    for n, f in enumerate(found[:40], 1):
        ev = " · ".join(f"[{(title.get(e) or 'doc')[:50]}]({url[e]})" for e in f.get("evidence", [])[:3] if e in url)
        L.append(f"{n}. **{f['title']}** `{f['lens']} {f['score']:.2f}`  \n   {ev}")
    if not cl.empty:
        L += ["", "## Claims sample (largest ₹ and count figures)", "", "| Figure | Year | Sentence |", "|---|---|---|"]
        top = cl[cl.unit.isin(["inr", "count"])].sort_values("value", ascending=False).drop_duplicates("sentence").head(25)
        for _, c in top.iterrows():
            s = re.sub(r"\|", "/", c.sentence)[:220]
            L.append(f"| {c.raw} | {c.period if isinstance(c.period, str) else '–'} | [{s}]({url.get(c.doc_id, '')}) |")
    text = "\n".join(L) + "\n"
    open(out, "w").write(text)
    print(text)
    return text
