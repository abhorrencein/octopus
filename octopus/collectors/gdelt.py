"""GDELT DOC 2.0 API: worldwide news metadata. The API searches only the last ~3 months,
so a daily schedule builds the archive going forward.
config: {query, extra?: e.g. "sourcecountry:IN", window_days?: 7}
"""
from datetime import date, datetime, timedelta

from .. import http

API = "https://api.gdeltproject.org/api/v2/doc/doc"


def collect(cfg, theme):
    q = cfg["query"]
    if " OR " in q and not q.startswith("("):
        q = f"({q})"
    if cfg.get("extra"):
        q = f"{q} {cfg['extra']}"
    end = date.today()
    start = max(end - timedelta(days=88), theme["date_from"] if theme else end - timedelta(days=88))
    step = timedelta(days=int(cfg.get("window_days", 7)))
    t = start
    while t < end:
        t2 = min(t + step, end)
        r = http.get(API, params={
            "query": q, "mode": "artlist", "format": "json", "maxrecords": 250, "sort": "datedesc",
            "startdatetime": t.strftime("%Y%m%d000000"), "enddatetime": t2.strftime("%Y%m%d235959"),
        }, check_robots=False)
        try:
            arts = r.json().get("articles", [])
        except ValueError:  # GDELT answers plain text on bad queries
            raise RuntimeError(f"GDELT: {r.text[:200]}")
        for a in arts:
            seen = a.get("seendate", "")
            yield {
                "url": a["url"],
                "title": a.get("title"),
                "published": datetime.strptime(seen[:8], "%Y%m%d").date() if seen else None,
                "meta": {k: a.get(k) for k in ("domain", "language", "sourcecountry", "socialimage")},
            }
        t = t2 + timedelta(days=1)
