"""OpenAlex works: scholarly papers with abstracts. config: {search, filter?, max?}
Since Feb 2026 OpenAlex needs a free API key (env OPENALEX_API_KEY) to page past the first page;
without one we take the first page only (up to 200 works)."""
import os
from datetime import date

from .. import http

API = "https://api.openalex.org/works"


def _abstract(inv):
    if not inv:
        return ""
    pos = sorted((p, w) for w, ps in inv.items() for p in ps)
    return " ".join(w for _, w in pos)


def collect(cfg, theme):
    flt = cfg.get("filter") or ""
    if theme:
        win = f"from_publication_date:{theme['date_from']},to_publication_date:{theme['date_to']}"
        flt = f"{flt},{win}" if flt else win
    key = os.environ.get("OPENALEX_API_KEY")
    params = {"search": cfg["search"], "filter": flt, "per-page": 100 if key else 200}
    if key:
        params["api_key"] = key
        params["cursor"] = "*"
    n, cap = 0, int(cfg.get("max", 2000))
    while n < cap:
        data = http.get(API, params=params, check_robots=False).json()
        for w in data.get("results", []):
            n += 1
            loc = (w.get("primary_location") or {})
            src = (loc.get("source") or {}).get("display_name")
            pd = w.get("publication_date")
            yield {
                "url": w.get("doi") or w["id"],
                "title": w.get("title"),
                "published": date.fromisoformat(pd) if pd else None,
                "text": (w.get("title") or "") + "\n\n" + _abstract(w.get("abstract_inverted_index")),
                "meta": {"venue": src, "cited_by": w.get("cited_by_count"),
                         "authors": [a["author"]["display_name"] for a in w.get("authorships", [])][:10]},
            }
        nxt = data.get("meta", {}).get("next_cursor")
        if not key or not nxt:
            break
        params["cursor"] = nxt
