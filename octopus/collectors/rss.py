"""RSS/Atom feed. config: {url}. Forward-only: feeds hold recent items, so run it on a schedule."""
from datetime import date

import feedparser

from .. import http


def collect(cfg, theme):
    r = http.get(cfg["url"])
    feed = feedparser.parse(r.content)
    for e in feed.entries:
        t = e.get("published_parsed") or e.get("updated_parsed")
        yield {
            "url": e.get("link"),
            "title": e.get("title"),
            "published": date(t.tm_year, t.tm_mon, t.tm_mday) if t else None,
            "meta": {"summary": e.get("summary", "")[:2000]},
        }
