"""Collectors discover documents. Each yields dicts:
   {url, title?, published? (date), text? (when the listing already holds the text), meta?}
Every source row picks a collector by `kind`; its behaviour comes from `config`.
In any config string, {query} is replaced by the theme's keywords joined with OR,
and {date_from}/{date_to} by the theme window (YYYY-MM-DD).
"""
from datetime import date

from . import gdelt, links, openalex, rss, sitemap, url

KINDS = {
    "rss": rss.collect,
    "sitemap": sitemap.collect,
    "links": links.collect,
    "gdelt": gdelt.collect,
    "openalex": openalex.collect,
    "url": url.collect,
}


def fill(template, theme):
    if not isinstance(template, str) or theme is None:
        return template
    q = " OR ".join(f'"{k}"' if " " in k else k for k in theme["keywords"])
    return (template.replace("{query}", q)
            .replace("{date_from}", str(theme["date_from"]))
            .replace("{date_to}", str(theme["date_to"])))


def run(source, theme=None, limit=None):
    kind = source["kind"]
    if kind not in KINDS:
        raise ValueError(f"unknown collector kind: {kind}")
    cfg = {k: fill(v, theme) for k, v in (source["config"] or {}).items()}
    n = 0
    for item in KINDS[kind](cfg, theme):
        pub = item.get("published")
        if theme and isinstance(pub, date):
            if pub < theme["date_from"] or pub > theme["date_to"]:
                continue
        yield item
        n += 1
        if limit and n >= limit:
            return
