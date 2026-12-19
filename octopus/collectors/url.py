"""Fixed list of documents (reports, PDFs). config: {urls: [str] | [{url, title, published}]}"""
from ..dates import parse_date


def collect(cfg, theme):
    for u in cfg.get("urls", []):
        if isinstance(u, str):
            yield {"url": u}
        else:
            yield {"url": u["url"], "title": u.get("title"), "published": parse_date(u.get("published"))}
