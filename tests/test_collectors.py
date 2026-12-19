"""Collector + extraction tests against a local web server serving tests/fixtures.
Run: python -m pytest tests/  (no internet needed)."""
import functools
import http.server
import os
import threading
from datetime import date
from pathlib import Path

import pytest

os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
from octopus import collectors, extract, http as ohttp  # noqa: E402
from octopus.claims import extract as claims  # noqa: E402

FIX = Path(__file__).parent / "fixtures"
BASE = "http://127.0.0.1:8765"
THEME = {"keywords": ["tourism", "tourist"], "exclude": [], "date_from": date(2026, 1, 1), "date_to": date(2026, 12, 31)}


@pytest.fixture(scope="module", autouse=True)
def server():
    ohttp.MIN_GAP = 0
    h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(FIX))
    h.log_message = lambda *a: None
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 8765), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield
    srv.shutdown()


def src(kind, **cfg):
    return {"kind": kind, "config": cfg}


def test_links_paginates_filters_and_dates():
    items = list(collectors.run(src("links", url=BASE + "/list{page}.html", pages=[0, 5], link_pattern=r"\.pdf$"), THEME))
    urls = [i["url"] for i in items]
    assert urls == [BASE + "/usq146.pdf"]  # 2022 item dropped by theme window, /about not a pdf, stops at empty page
    assert items[0]["published"] == date(2026, 1, 29)


def test_rss():
    items = list(collectors.run(src("rss", url=BASE + "/feed.xml"), THEME))
    assert len(items) == 2 and items[0]["published"] == date(2026, 12, 14)


def test_sitemap_pattern():
    items = list(collectors.run(src("sitemap", url=BASE + "/sitemap.xml", url_pattern=r"\.html$"), THEME))
    assert [i["url"] for i in items] == [BASE + "/pib1.html"]


def test_robots_respected():
    with pytest.raises(PermissionError):
        ohttp.get(BASE + "/private/x.html")


def test_extract_html_and_pdf():
    r = ohttp.get(BASE + "/pib1.html")
    x = extract.from_bytes(r.content, r.headers["content-type"], r.url)
    assert "cruise tourism circuit" in x["text"] and x["kind"] == "html"
    r = ohttp.get(BASE + "/usq146.pdf")
    x = extract.from_bytes(r.content, r.headers["content-type"], r.url)
    assert x["kind"] == "pdf" and "91.5 lakh" in x["text"] and x["published"] == date(2026, 1, 29)


def test_claims_indian_notation():
    c = {x["raw"]: x for x in claims(
        "Foreign Tourist Arrivals in 2025 were 91.5 lakh, a fall of -8.1% over 2024. "
        "An outlay of Rs 250 crore was approved. Earnings were ₹2.7 lakh crore in 2025. "
        "ITAs were 2,05,68,622 in 2024. Question No. 146 was answered.")}
    assert c["91.5 lakh"]["value"] == 9_150_000 and c["91.5 lakh"]["period"] == "2025"
    assert c["8.1%"]["value"] == -8.1
    assert c["Rs 250 crore"]["value"] == 2.5e9 and c["Rs 250 crore"]["unit"] == "inr"
    assert c["₹2.7 lakh crore"]["value"] == 2.7e12
    assert c["2,05,68,622"]["value"] == 20_568_622
    assert not any("146" in k for k in c)
