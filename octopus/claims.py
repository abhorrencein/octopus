"""Pull every quantitative claim out of text, without AI.
Handles Indian notation: 2,05,68,622 · 64.37 lakh · ₹2.7 lakh crore · Rs 500 cr · 9.15 million · 10.5%.
Each claim keeps the sentence it came from, a metric key built from nearby words, and the year it refers to.
"""
import re

SCALE = {
    "thousand": 1e3, "k": 1e3,
    "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "l": 1e5,
    "crore": 1e7, "crores": 1e7, "cr": 1e7,
    "million": 1e6, "mn": 1e6, "m": 1e6,
    "billion": 1e9, "bn": 1e9, "b": 1e9,
    "trillion": 1e12, "tn": 1e12,
}
STOP = set("""a an the of in on at to for from by with and or but as is are was were be been being this that these those
it its into over under than then there their which who whom whose what when where while during per about above below
up down out off more most less least very also has have had having not no nor only own same so such too can will just
said says according during year years month months total number numbers figure figures data during compared rs inr usd
crore lakh million billion thousand percent per cent india indian government ministry""".split())

NUM = r"(?<![\w.])(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
CUR = r"(₹|(?<![a-z])rs\.?|(?<![a-z])inr|\$|us\$|(?<![a-z])usd)"
SCL = r"(lakh\s*crore|l\s*cr|lakh|lakhs|lacs?|crores?|cr|thousand|million|mn|billion|bn|trillion|tn)\b\.?"
PAT = re.compile(
    rf"(?:{CUR}\s*)?{NUM}\s*(?:{SCL})?\s*(%|per\s*cent|percent)?",
    re.I,
)
YEAR = re.compile(r"(?<!\d)(?:fy\s*)?(20\d\d)(?:\s*[-–/]\s*(\d{2,4}))?(?!\d)", re.I)
SENT = re.compile(r"(?<=[.!?;])\s+(?=[A-Z(₹])|\n+")
WORD = re.compile(r"[a-zA-Z][a-zA-Z-]{2,}")


def _to_float(s):
    return float(s.replace(",", ""))


def _metric_key(sentence, start, end):
    left = WORD.findall(sentence[max(0, start - 90):start].lower())
    right = WORD.findall(sentence[end:end + 50].lower())
    words = [w for w in left[-6:] + right[:3] if w not in STOP]
    return " ".join(sorted(set(words))[:6]) or None


def _period(sentence, start, end):
    best, dist = None, 10**9
    for m in YEAR.finditer(sentence):
        if m.start() <= start < m.end():
            continue
        d = min(abs(m.start() - start), abs(m.end() - end))
        if d < dist:
            y2 = m.group(2)
            best = m.group(1) + (f"-{y2[-2:]}" if y2 else "")
            dist = d
    return best


def extract(text, max_claims=400):
    out = []
    pieces = []
    for sentence in SENT.split(text or ""):
        s = " ".join(sentence.split())
        if len(s) <= 1200:
            pieces.append(s)
        else:  # tables and run-on text: cut into overlapping windows
            pieces.extend(s[i:i + 600] for i in range(0, len(s), 500))
    for s in pieces:
        if len(s) < 20:
            continue
        for m in PAT.finditer(s):
            cur, num, scl, pct = m.group(1), m.group(2), m.group(3), m.group(4)
            raw = m.group(0).strip().rstrip(".")
            try:
                v = _to_float(num)
            except ValueError:
                continue
            has_sep = "," in num
            if not (cur or scl or pct or (has_sep and v >= 1000)):
                continue  # bare small numbers, years, ids: not claims
            if not (cur or scl or pct) and 1900 <= v <= 2100:
                continue
            before = s[max(0, m.start() - 12):m.start()].lower()
            if re.search(r"(no\.|number|question|sl\.|s\.\s?no|page|para|section|rule)\s*$", before):
                continue
            if s[max(0, m.start() - 1):m.start()] in ("-", "−") and (m.start() < 2 or not s[m.start() - 2].isalnum()):
                v = -v
            mult = 1.0
            if scl:
                k = re.sub(r"\s+", "", scl.lower()).rstrip(".")
                mult = 1e12 if k in ("lakhcrore", "lcr") else SCALE.get(k, 1.0)
            if pct:
                unit = "pct"
            elif cur:
                unit = "usd" if "$" in cur or "usd" in cur.lower() else "inr"
            else:
                unit = "count"
            out.append({
                "value": v * (1.0 if unit == "pct" else mult),
                "raw": raw,
                "unit": unit,
                "metric": _metric_key(s, m.start(), m.end()),
                "period": _period(s, m.start(), m.end()),
                "sentence": s[:600],
            })
            if len(out) >= max_claims:
                return out
    return out
