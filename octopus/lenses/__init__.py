"""Neutral lenses: each looks for structure without being told what to find.
Every lens returns findings {lens, title, strength, detail, evidence}; `strength` is a
z-like number (how far from ordinary), turned into a 0..1 surprise score here so lenses rank together.
"""
import math

from . import bursts, conflicts, divergence, entities, outliers, silences, topics

LENSES = {
    "bursts": bursts.run,
    "topics": topics.run,
    "divergence": divergence.run,
    "outliers": outliers.run,
    "silences": silences.run,
    "conflicts": conflicts.run,
    "entities": entities.run,
}


def surprise(strength: float) -> float:
    return round(1 - math.exp(-max(strength, 0) / 4), 4)


def run_all(corpus, claims, log=print, only=None):
    out = []
    for name, fn in LENSES.items():
        if only and name not in only:
            continue
        try:
            found = fn(corpus, claims)
        except Exception as e:  # one lens failing must not sink the run
            log(f"lens {name} failed: {e!r}")
            continue
        for f in found:
            f["lens"] = name
            f["score"] = surprise(f.pop("strength"))
        log(f"lens {name}: {len(found)} findings")
        out.extend(found)
    out.sort(key=lambda f: f["score"], reverse=True)
    return out
