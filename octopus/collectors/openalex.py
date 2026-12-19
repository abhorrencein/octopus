"""OpenAlex works: scholarly papers with abstracts. config: {search, filter?, mailto?, max?}"""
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
    params = {"search": cfg["search"], "filter": flt, "per-page": 200, "cursor": "*"}
    if cfg.get("mailto"):
        params["mailto"] = cfg["mailto"]
    n, cap = 0, int(cfg.get("max", 2000))
    while params["cursor"] and n < cap:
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
        params["cursor"] = data.get("meta", {}).get("next_cursor")
