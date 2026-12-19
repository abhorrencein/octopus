"""octopus <command>

  migrate                       create/upgrade tables
  seed FILE.yaml                load themes and sources from a YAML file (upsert by slug)
  collect THEME [--source S]    discover documents for a theme
  fetch [--max N]               download and extract pending documents
  score THEME                   relevance + claims for new documents
  analyse THEME [--lens L ...]  run the lenses, store ranked findings
  full THEME                    collect → fetch → score → analyse
  check SOURCE [--theme T]      try a source without saving
  work [--jobs-only]            run jobs queued from the admin page, then the daily routine
  analyse-all                   score + analyse every active theme
  report THEME [--top N]        print the latest findings
  quick NAME --keywords a,b,c   no-database probe: theme in, report.md out
  probe FILE.yaml [--source S]  try a seed file's sources on the live web, no database
"""
import argparse
import sys
from datetime import date

import yaml

from . import db, pipeline
from .db import Jsonb, connect


def seed(path):
    data = yaml.safe_load(open(path))
    with connect() as conn:
        for s in data.get("sources", []):
            conn.execute(
                """insert into sources(slug,name,kind,config,tier,category,full_text,active,notes)
                   values (%(slug)s,%(name)s,%(kind)s,%(config)s,%(tier)s,%(category)s,%(full_text)s,%(active)s,%(notes)s)
                   on conflict (slug) do update set name=excluded.name, kind=excluded.kind, config=excluded.config,
                   tier=excluded.tier, category=excluded.category, full_text=excluded.full_text, notes=excluded.notes""",
                {"slug": s["slug"], "name": s["name"], "kind": s["kind"], "config": Jsonb(s.get("config", {})),
                 "tier": s.get("tier", "complete"), "category": s.get("category", "other"),
                 "full_text": s.get("full_text", True), "active": s.get("active", True), "notes": s.get("notes")})
        for t in data.get("themes", []):
            row = conn.execute(
                """insert into themes(slug,name,keywords,exclude,date_from,date_to,min_score)
                   values (%s,%s,%s,%s,%s,%s,%s)
                   on conflict (slug) do update set name=excluded.name, keywords=excluded.keywords,
                   exclude=excluded.exclude, date_from=excluded.date_from, date_to=excluded.date_to,
                   min_score=excluded.min_score returning id""",
                (t["slug"], t["name"], t["keywords"], t.get("exclude", []), t["date_from"], t["date_to"],
                 t.get("min_score", 1.0))).fetchone()
            for slug in t.get("sources", []):
                conn.execute(
                    "insert into theme_sources(theme_id,source_id) select %s,id from sources where slug=%s on conflict do nothing",
                    (row["id"], slug))
        conn.commit()
    print("seeded")


def probe(path, only=None):
    """Try every source in a seed file against the live web. Touches no database."""
    from datetime import date as _d
    from . import collectors, extract, http
    data = yaml.safe_load(open(path))
    themes = data.get("themes", [])
    theme = None
    if themes:
        t = themes[0]
        theme = {"keywords": t["keywords"], "exclude": t.get("exclude", []),
                 "date_from": _d.fromisoformat(str(t["date_from"])), "date_to": _d.fromisoformat(str(t["date_to"]))}
    ok = 0
    for s in data.get("sources", []):
        if only and s["slug"] != only:
            continue
        src = {"kind": s["kind"], "config": s.get("config", {})}
        print(f"\n== {s['slug']} ({s['kind']})")
        try:
            items = list(collectors.run(src, theme, limit=50))
            print(f"   items in window (first 50 max): {len(items)}")
            for it in items[:3]:
                print(f"   - {it.get('published')} | {(it.get('title') or '')[:80]} | {it['url'][:120]}")
            if items and s.get("full_text", True) and not items[0].get("text"):
                r = http.get(items[0]["url"], timeout=60)
                x = extract.from_bytes(r.content, r.headers.get("content-type", ""), items[0]["url"])
                print(f"   first document: {x['kind']}, {len(x['text'])} chars, published {x['published']}")
                print(f"   text starts: {x['text'][:200]!r}")
            ok += bool(items)
        except Exception as e:
            print(f"   FAILED: {e!r}")
    print(f"\n{ok} of {len(data.get('sources', []))} sources returned items")


def full(theme, fetch_max=1500):
    pipeline.collect(theme)
    pipeline.fetch(fetch_max)
    pipeline.score(theme)
    pipeline.analyse(theme)


def work(fetch_max=1500, jobs_only=False):
    """Queued jobs first (from the admin page), then the routine: collect+fetch+score active themes."""
    with connect() as conn:
        jobs = conn.execute(
            """update jobs set status='running' where id in
               (select id from jobs where status='queued' order by requested_at limit 20)
               returning id, kind, theme_id, source_id""").fetchall()
        conn.commit()
        themes = {t["id"]: t["slug"] for t in conn.execute("select id, slug from themes").fetchall()}
        sources = {s["id"]: s["slug"] for s in conn.execute("select id, slug from sources").fetchall()}
    for j in jobs:
        status = "done"
        try:
            t = themes.get(j["theme_id"])
            if j["kind"] == "collect":
                pipeline.collect(t, sources.get(j["source_id"]))
                pipeline.fetch(fetch_max)
                pipeline.score(t)
            elif j["kind"] == "analyse":
                pipeline.score(t)
                pipeline.analyse(t)
            elif j["kind"] == "full":
                full(t, fetch_max)
            elif j["kind"] == "check":
                pipeline.check_source(sources[j["source_id"]], t)
        except Exception as e:
            print(f"job {j['id']} failed: {e!r}")
            status = "failed"
        with connect() as conn:
            conn.execute("update jobs set status=%s where id=%s", (status, j["id"]))
            conn.commit()
    if not jobs and not jobs_only:  # routine pass
        with connect() as conn:
            active = [r["slug"] for r in conn.execute(
                "select slug from themes where active and date_to >= %s", (date.today().replace(month=1, day=1),)).fetchall()]
        for t in active:
            pipeline.collect(t)
        pipeline.fetch(fetch_max)
        for t in active:
            pipeline.score(t)


def report(theme, top=25):
    with connect() as conn:
        th = pipeline._theme(conn, theme)
        run = conn.execute("select max(run_id) r from findings where theme_id=%s", (th["id"],)).fetchone()["r"]
        rows = conn.execute("select lens, title, score from findings where run_id=%s order by score desc limit %s",
                            (run, top)).fetchall()
    for r in rows:
        print(f"{r['score']:.2f}  [{r['lens']}]  {r['title']}")


def main(argv=None):
    p = argparse.ArgumentParser(prog="octopus", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate")
    s = sub.add_parser("seed"); s.add_argument("file")
    s = sub.add_parser("collect"); s.add_argument("theme"); s.add_argument("--source"); s.add_argument("--limit", type=int)
    s = sub.add_parser("fetch"); s.add_argument("--max", type=int, default=500)
    s = sub.add_parser("score"); s.add_argument("theme")
    s = sub.add_parser("analyse"); s.add_argument("theme"); s.add_argument("--lens", action="append")
    s = sub.add_parser("full"); s.add_argument("theme"); s.add_argument("--fetch-max", type=int, default=1500)
    s = sub.add_parser("check"); s.add_argument("source"); s.add_argument("--theme")
    s = sub.add_parser("work"); s.add_argument("--fetch-max", type=int, default=1500); s.add_argument("--jobs-only", action="store_true")
    s = sub.add_parser("analyse-all")
    s = sub.add_parser("quick"); s.add_argument("name"); s.add_argument("--keywords", required=True)
    s.add_argument("--from", dest="date_from", default=f"{date.today().year}-01-01"); s.add_argument("--to", dest="date_to", default=f"{date.today().year}-12-31")
    s.add_argument("--fetch-text", type=int, default=300); s.add_argument("--out", default="report.md")
    s = sub.add_parser("probe"); s.add_argument("file"); s.add_argument("--source")
    s = sub.add_parser("report"); s.add_argument("theme"); s.add_argument("--top", type=int, default=25)
    a = p.parse_args(argv)
    if a.cmd == "migrate":
        db.migrate()
    elif a.cmd == "seed":
        seed(a.file)
    elif a.cmd == "collect":
        pipeline.collect(a.theme, a.source, a.limit)
    elif a.cmd == "fetch":
        pipeline.fetch(a.max)
    elif a.cmd == "score":
        pipeline.score(a.theme)
    elif a.cmd == "analyse":
        pipeline.analyse(a.theme, a.lens)
    elif a.cmd == "full":
        full(a.theme, a.fetch_max)
    elif a.cmd == "check":
        pipeline.check_source(a.source, a.theme)
    elif a.cmd == "work":
        work(a.fetch_max, a.jobs_only)
    elif a.cmd == "analyse-all":
        with connect() as conn:
            slugs = [r["slug"] for r in conn.execute("select slug from themes where active").fetchall()]
        for t in slugs:
            pipeline.score(t)
            pipeline.analyse(t)
    elif a.cmd == "quick":
        from . import quick
        quick.run(a.name, [k.strip() for k in a.keywords.split(",") if k.strip()],
                  date.fromisoformat(a.date_from), date.fromisoformat(a.date_to), a.fetch_text, a.out)
    elif a.cmd == "probe":
        probe(a.file, a.source)
    elif a.cmd == "report":
        report(a.theme, a.top)


if __name__ == "__main__":
    sys.exit(main())
