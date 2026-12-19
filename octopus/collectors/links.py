"""Harvest links from listing pages, e.g. a ministry's paginated list of PDFs.
config:
  url            listing URL; may contain {page}
  pages          [first, last] page numbers when url has {page} (default [0, 0])
  link_pattern   regex a link's absolute URL must match (e.g. "\\.pdf$")
  stop_when_empty  stop paging at the first page with no matching links (default true)
The link text, and the text of its table row if it sits in one, become title/meta;
a date found in the row or the URL becomes `published`.
"""
import re
from urllib.parse import urljoin

from lxml import html as lh

from .. import http
from ..dates import find_date


def collect(cfg, theme):
    pat = re.compile(cfg.get("link_pattern", "."), re.I)
    first, last = cfg.get("pages", [0, 0])
    seen = set()
    for page in range(int(first), int(last) + 1):
        url = cfg["url"].replace("{page}", str(page))
        doc = lh.fromstring(http.get(url).content)
        found = 0
        for a in doc.xpath("//a[@href]"):
            href = urljoin(url, a.get("href"))
            if not pat.search(href) or href in seen:
                continue
            seen.add(href); found += 1
            row = a.xpath("ancestor::tr[1]")
            row_text = " ".join(row[0].text_content().split()) if row else ""
            title = " ".join(a.text_content().split()) or row_text[:200]
            yield {
                "url": href,
                "title": title,
                "published": find_date(row_text) or find_date(href),
                "meta": {"listing": url, "row": row_text[:1000]},
            }
        if found == 0 and cfg.get("stop_when_empty", True) and "{page}" in cfg["url"]:
            break
