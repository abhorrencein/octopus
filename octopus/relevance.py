"""Theme relevance without AI: weighted keyword hits, title counts triple, excludes veto."""
import re


def _pat(words):
    words = [w.strip() for w in words if w and w.strip()]
    if not words:
        return None
    return re.compile(r"(?<![\w])(" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + r")(?![\w])", re.I)


def scorer(theme):
    inc, exc = _pat(theme["keywords"]), _pat(theme["exclude"] or [])

    def score(title: str, text: str) -> float:
        title, text = title or "", text or ""
        if exc and (exc.search(title) or len(exc.findall(text[:5000])) >= 2):
            return 0.0
        if not inc:
            return 0.0
        t_hits = len(inc.findall(title))
        b_hits = len(inc.findall(text))
        words = max(len(text.split()), 1)
        density = b_hits / words * 1000  # hits per 1,000 words
        return round(3 * t_hits + min(b_hits, 20) * 0.25 + min(density, 10) * 0.3, 3)

    return score
