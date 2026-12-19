import re
from datetime import date

from dateutil import parser as dp

MONTHS = "jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
_PATTERNS = [
    re.compile(r"(?<!\d)(20\d\d)-(\d{1,2})-(\d{1,2})(?!\d)"),                       # 2026-03-15
    re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](20\d\d)(?!\d)"),                # 15.03.2026, 15/03/2026
    re.compile(rf"(?<![a-z])(\d{{1,2}})\s*({MONTHS})[a-z]*[,\s]+(20\d\d)", re.I),     # 29 JAN 2026
    re.compile(rf"(?<![a-z])({MONTHS})[a-z]*\s+(\d{{1,2}}),?\s+(20\d\d)", re.I),      # Jan 29, 2026
    re.compile(r"(?<!\d)(\d{2})(\d{2})(20\d\d)(?!\d)"),                               # 14032022 (file names)
]
_MON = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _mk(y, m, d):
    try:
        return date(int(y), int(m), int(d))
    except ValueError:
        return None


def find_date(text: str):
    """First plausible date in free text or a URL (day-first, as Indian sites write it)."""
    if not text:
        return None
    for i, p in enumerate(_PATTERNS):
        m = p.search(text)
        if not m:
            continue
        g = m.groups()
        if i == 0:
            d = _mk(g[0], g[1], g[2])
        elif i in (1, 4):
            d = _mk(g[2], g[1], g[0])
        elif i == 2:
            d = _mk(g[2], _MON[g[1][:3].lower()], g[0])
        else:
            d = _mk(g[2], _MON[g[0][:3].lower()], g[1])
        if d and date(2000, 1, 1) <= d <= date(2100, 1, 1):
            return d
    return None


def parse_date(s):
    if not s:
        return None
    if isinstance(s, date):
        return s
    try:
        return dp.parse(str(s), dayfirst=True, fuzzy=True).date()
    except (ValueError, OverflowError):
        return find_date(str(s))
