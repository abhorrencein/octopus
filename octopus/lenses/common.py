import re

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

STOP = set(ENGLISH_STOP_WORDS) | set("""said says also year years month months new government ministry
india indian shri smt dr minister state states union per cent percent crore lakh rs total number
abstract keywords introduction conclusion paper study research journal""".split())

TOKEN = r"(?u)\b[a-zA-Z][a-zA-Z-]{2,}\b"


def month_index(dates):
    """Map dates to consecutive month numbers starting at 0; None stays None."""
    ms = [d.year * 12 + d.month - 1 if d is not None else None for d in dates]
    valid = [m for m in ms if m is not None]
    base = min(valid) if valid else 0
    return np.array([m - base if m is not None else -1 for m in ms]), base


def month_label(base, i):
    y, m = divmod(base + int(i), 12)
    return f"{y}-{m + 1:02d}"


def snippet(text, term, width=160):
    m = re.search(re.escape(term), text or "", re.I)
    if not m:
        return (text or "")[:width]
    a = max(0, m.start() - width // 2)
    return ("…" if a else "") + " ".join(text[a:a + width].split()) + "…"
