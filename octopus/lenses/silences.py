"""Sources that went quiet: a gap far longer than the source's own usual rhythm."""
from datetime import date

import numpy as np


def run(corpus, claims, ratio=3.0, min_gap_days=45):
    out = []
    c = corpus[corpus.published.notna()]
    if c.empty:
        return []
    window_end = min(date.today(), max(c.theme_to.iloc[0], c.published.max()))
    for (sid, name), g in c.groupby(["source_id", "source_name"]):
        ds = sorted(set(g.published))
        if len(ds) < 6:
            continue
        gaps = np.diff([d.toordinal() for d in ds])
        med = float(np.median(gaps)) or 1.0
        # longest gap inside the series, and the gap since the last item
        candidates = [(int(gaps.max()), ds[int(gaps.argmax())], ds[int(gaps.argmax()) + 1])]
        tail = (window_end - ds[-1]).days
        candidates.append((tail, ds[-1], None))
        for gap, start, end in candidates:
            r = gap / med
            if gap >= min_gap_days and r >= ratio:
                what = f"until {end}" if end else "and still silent"
                out.append({
                    "title": f"{name} went quiet for {gap} days from {start} {what} (usually every ~{med:.0f} days)",
                    "strength": float(min(np.log2(r) * 2, 20)),
                    "detail": {"source_id": int(sid), "gap_days": gap, "usual_gap_days": med,
                               "from": str(start), "to": str(end) if end else None, "items": len(ds)},
                    "evidence": list(g.sort_values("published").id.astype(int)[-3:]),
                })
    return out
