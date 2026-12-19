"""XML sitemap (follows sitemap indexes). config: {url, url_pattern?, max_sitemaps?}"""
import re

from lxml import etree

from .. import http
from ..dates import parse_date

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}


def collect(cfg, theme):
    pat = re.compile(cfg["url_pattern"]) if cfg.get("url_pattern") else None
    todo, seen, budget = [cfg["url"]], set(), int(cfg.get("max_sitemaps", 50))
    while todo and budget > 0:
        sm = todo.pop(0)
        if sm in seen:
            continue
        seen.add(sm); budget -= 1
        root = etree.fromstring(http.get(sm).content)
        for loc in root.xpath("//s:sitemap/s:loc/text()", namespaces=NS):
            todo.append(loc.strip())
        for u in root.xpath("//s:url", namespaces=NS):
            loc = (u.xpath("s:loc/text()", namespaces=NS) or [""])[0].strip()
            if not loc or (pat and not pat.search(loc)):
                continue
            mod = (u.xpath("s:lastmod/text()", namespaces=NS) or [None])[0]
            yield {"url": loc, "published": parse_date(mod) if mod else None}
