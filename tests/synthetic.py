"""Build a synthetic tourism corpus with planted patterns, so the lenses can be checked offline.
Planted: a burst ("maha kumbh" in Jan–Feb), a government-only topic (PRASHAD sanctions),
a conflicting statistic (FTAs 2025: 9.15 million vs 9.95 million), a source that goes silent
after June, and two off-topic outliers."""
import random
from datetime import date, timedelta

from octopus.db import Jsonb, connect

random.seed(7)
FILLER = ("tourism hotels travellers destination visitors season occupancy booking flights heritage "
          "culture festival beach hill station wildlife safari homestay guide transport airport road "
          "infrastructure promotion campaign international domestic states visitors demand growth").split()
GOV = ("PRASHAD scheme sanctioned projects pilgrimage infrastructure central financial assistance "
       "Swadesh Darshan sanctioned amount released utilisation certificate").split()
NEWS = "tourists complain prices safety crowds viral video traffic overtourism airline fares".split()
RES = "study survey respondents model regression sustainability carrying capacity tourists".split()


def body(words, n=220, extra=""):
    out = []
    for _ in range(n // 12):
        out.append(" ".join(random.choice(words + FILLER) for _ in range(12)).capitalize() + ".")
    return extra + " " + " ".join(out)


def main():
    with connect() as conn:
        conn.execute("truncate findings, claims, doc_themes, documents, runs, jobs restart identity cascade")
        src = {r["slug"]: r["id"] for r in conn.execute("select id, slug from sources").fetchall()}
        rows = []
        d0 = date(2026, 1, 1)
        for i in range(420):
            day = d0 + timedelta(days=random.randint(0, 333))
            kind = random.choices(["pib-rss", "gdelt-news", "openalex", "mot-loksabha"], [3, 5, 2, 2])[0]
            words = GOV if kind in ("pib-rss", "mot-loksabha") else NEWS if kind == "gdelt-news" else RES
            extra = ""
            if day.month in (1, 2) and random.random() < 0.6:
                extra += " Maha Kumbh pilgrims crowded Prayagraj as Maha Kumbh arrangements drew record footfall. "
            if kind == "pib-rss" and random.random() < 0.3:
                extra += " Foreign Tourist Arrivals (FTAs) in India during 2025 were 9.15 million. "
            if kind == "gdelt-news" and random.random() < 0.2:
                extra += " Foreign Tourist Arrivals (FTAs) in India during 2025 were 9.95 million. "
            if kind == "mot-loksabha" and day.month > 6:
                kind = "pib-rss"  # Lok Sabha source goes silent after June
            rows.append((src[kind], f"https://example.org/{kind}/{i}", f"Tourism update {i}", day, body(words, extra=extra)))
        for j, txt in enumerate([
            "Quantum chromodynamics lattice gauge theory gluon confinement hadron spectrum computation " * 20,
            "Cricket batting averages bowling economy rates wicket keeping tourism " * 20,
        ]):
            rows.append((src["openalex"], f"https://example.org/odd/{j}", f"Odd {j} tourism", date(2026, 5, 5), txt))
        for s, url, title, pub, text in rows:
            conn.execute(
                "insert into documents(source_id,url,title,published,status,text,meta,fetched_at) values (%s,%s,%s,%s,'fetched',%s,%s,now())",
                (s, url, title, pub, text, Jsonb({})))
        conn.commit()
        print(f"inserted {len(rows)} synthetic documents")


if __name__ == "__main__":
    main()
