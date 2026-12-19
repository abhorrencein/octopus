"""Polite HTTP: identifies itself, respects robots.txt, rate-limits per host, retries."""
import time
import urllib.robotparser
from urllib.parse import urlparse

import requests

# Honest, self-identifying agent. Several gov.in firewalls refuse any agent containing "bot",
# so the name avoids that word (owner's decision, 2026-12-19); robots.txt is still fetched and obeyed.
UA = "thestateofindia-research/0.1 (+https://thestateofindia.com)"
MIN_GAP = 1.5  # seconds between requests to the same host
HOST_GAP = {"api.gdeltproject.org": 6.0}  # GDELT asks for one request every 5 seconds

_session = requests.Session()
_session.headers["User-Agent"] = UA
_last_hit: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}


def _allowed(url: str) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = _session.get(base + "/robots.txt", timeout=15)
            if r.status_code >= 400:
                _robots[base] = None  # no robots file: allowed
            else:
                rp.parse(r.text.splitlines())
                _robots[base] = rp
        except requests.RequestException:
            _robots[base] = None
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(UA, url)


def get(url: str, *, params=None, timeout=40, tries=None, check_robots=True) -> requests.Response:
    if check_robots and not _allowed(url):
        raise PermissionError(f"robots.txt disallows {url}")
    host = urlparse(url).netloc
    if tries is None:
        tries = 6 if host in HOST_GAP else 3  # slow, shared APIs: be patient
    for attempt in range(tries):
        need = HOST_GAP.get(host, MIN_GAP)
        gap = time.time() - _last_hit.get(host, 0)
        if gap < need:
            time.sleep(need - gap)
        _last_hit[host] = time.time()
        try:
            r = _session.get(url, params=params, timeout=timeout)
            if r.status_code == 429 and attempt < tries - 1:
                wait = r.headers.get("Retry-After", "")
                time.sleep(min(int(wait), 120) if wait.isdigit() else 30 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                raise requests.HTTPError(f"HTTP {r.status_code}")
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt == tries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")
