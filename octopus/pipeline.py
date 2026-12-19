"""The octopus's stages. Each is safe to re-run: documents are keyed by URL, work is incremental."""
import io
import traceback
from contextlib import redirect_stdout
from datetime import date

import pandas as pd

from . import claims as claims_mod
from . import collectors, extract, http, lenses
from .db import Jsonb, connect, finish_run, start_run
from .relevance import scorer


class Log:
    def __init__(self):
        self.buf = io.StringIO()

    def __call__(self, *a):
        line = " ".join(str(x) for x in a)
        print(line, flush=True)
        self.buf.write(line + "\n")

    @property
    def text(self):
        return self.buf.getvalue()


def _theme(conn, slug_or_id):
    q = "select * from themes where " + ("id=%s" if str(slug_or_id).isdigit() else "slug=%s")
    t = conn.execute(q, (slug_or_id,)).fetchone()
    if not t:
        raise SystemExit(f"no theme {slug_or_id}")
    return t


def _sources_for(conn, theme_id):
    return conn.execute(
        "select s.* from sources s join theme_sources ts on ts.source_id=s.id "
        "where ts.theme_id=%s and s.active order by s.id", (theme_id,)).fetchall()


# ---------------------------------------------------------------- collect
def collect(theme_slug, source_slug=None, limit=None):
    log = Log()
    with connect() as conn:
        theme = _theme(conn, theme_slug)
        srcs = _sources_for(conn, theme["id"])
        if source_slug:
            srcs = [s for s in srcs if s["slug"] == source_slug]
        run_id = start_run(conn, "collect", theme["id"])
        stats = {}
        for s in srcs:
            new = seen = 0
            try:
                for item in collectors.run(s, theme, limit=limit):
                    if not item.get("url"):
                        continue
                    seen += 1
                    status = "pending" if s["full_text"] and not item.get("text") else (
                        "fetched" if item.get("text") else "metadata")
                    r = conn.execute(
                        """insert into documents(source_id,url,title,published,status,text,meta,fetched_at)
                           values (%s,%s,%s,%s,%s,%s,%s, case when %s is null then null else now() end)
                           on conflict (url) do nothing returning id""",
                        (s["id"], item["url"], item.get("title"), item.get("published"), status,
                         item.get("text"), Jsonb(item.get("meta") or {}), item.get("text")),
                    ).fetchone()
                    new += bool(r)
                    if seen % 200 == 0:
                        conn.commit()
                conn.commit()
                log(f"[{s['slug']}] seen {seen}, new {new}")
                stats[s["slug"]] = {"seen": seen, "new": new}
            except Exception as e:
                conn.rollback()
                log(f"[{s['slug']}] FAILED: {e!r}")
                stats[s["slug"]] = {"error": repr(e)[:300]}
        finish_run(conn, run_id, "ok", stats, log.text)
    return stats


# ---------------------------------------------------------------- fetch
def fetch(max_docs=500):
    log = Log()
    with connect() as conn:
        run_id = start_run(conn, "fetch")
        rows = conn.execute(
            "select d.id, d.url, d.title, d.published from documents d join sources s on s.id=d.source_id "
            "where d.status='pending' and s.full_text order by d.published desc nulls last limit %s", (max_docs,)
        ).fetchall()
        ok = failed = 0
        for d in rows:
            try:
                r = http.get(d["url"], timeout=60)
                x = extract.from_bytes(r.content, r.headers.get("content-type", ""), d["url"])
                conn.execute(
                    """update documents set status=%s, text=%s, content_hash=%s, content_type=%s,
                       title=coalesce(title,%s), published=coalesce(published,%s), fetched_at=now(), error=null
                       where id=%s""",
                    ("fetched" if x["text"] else "failed", x["text"], x["hash"], x["kind"],
                     x["title"], x["published"], d["id"]))
                ok += bool(x["text"])
            except Exception as e:
                conn.execute("update documents set status='failed', error=%s, fetched_at=now() where id=%s",
                             (repr(e)[:500], d["id"]))
                failed += 1
            conn.commit()
        log(f"fetched {ok}, failed {failed}, of {len(rows)}")
        finish_run(conn, run_id, "ok", {"fetched": ok, "failed": failed}, log.text)


# ---------------------------------------------------------------- score + claims
def score(theme_slug):
    with connect() as conn:
        theme = _theme(conn, theme_slug)
        sc = scorer(theme)
        rows = conn.execute(
            """select d.id, d.title, d.text, d.meta, d.published from documents d
               join theme_sources ts on ts.source_id=d.source_id and ts.theme_id=%s
               where d.status in ('fetched','metadata')
               and (d.published is null or d.published between %s and %s)
               and not exists (select 1 from doc_themes x where x.doc_id=d.id and x.theme_id=%s)""",
            (theme["id"], theme["date_from"], theme["date_to"], theme["id"])).fetchall()
        kept = 0
        for d in rows:
            body = d["text"] or (d["meta"] or {}).get("summary", "") or (d["meta"] or {}).get("row", "")
            s = sc(d["title"], body)
            conn.execute("insert into doc_themes(doc_id,theme_id,score) values (%s,%s,%s) on conflict do nothing",
                         (d["id"], theme["id"], s))
            if s >= theme["min_score"]:
                kept += 1
                for c in claims_mod.extract(d["text"] or ""):
                    conn.execute(
                        "insert into claims(doc_id,theme_id,value,raw,unit,metric,period,sentence) values (%s,%s,%s,%s,%s,%s,%s,%s)",
                        (d["id"], theme["id"], c["value"], c["raw"], c["unit"], c["metric"], c["period"], c["sentence"]))
        conn.commit()
        print(f"scored {len(rows)} new documents, {kept} relevant")
        return kept


# ---------------------------------------------------------------- analyse
def load_corpus(conn, theme):
    docs = pd.DataFrame(conn.execute(
        """select d.id, d.url, d.title, coalesce(nullif(d.text,''), d.title) as text, d.published, d.source_id, s.name as source_name, s.category
           from documents d join doc_themes dt on dt.doc_id=d.id and dt.theme_id=%s
           join sources s on s.id=d.source_id
           where dt.score >= %s and coalesce(d.text, d.title, '') <> ''""",
        (theme["id"], theme["min_score"])).fetchall())
    cl = pd.DataFrame(conn.execute(
        "select doc_id, value, raw, unit, metric, period, sentence from claims where theme_id=%s",
        (theme["id"],)).fetchall())
    if not docs.empty:
        docs["published"] = docs.published.where(docs.published.notna(), None)
        docs["theme_to"] = theme["date_to"]
    return docs, cl


def analyse(theme_slug, only=None):
    log = Log()
    with connect() as conn:
        theme = _theme(conn, theme_slug)
        run_id = start_run(conn, "analyse", theme["id"])
        try:
            docs, cl = load_corpus(conn, theme)
            log(f"corpus: {len(docs)} documents, {len(cl)} claims")
            if docs.empty:
                finish_run(conn, run_id, "ok", {"docs": 0}, log.text)
                return []
            found = lenses.run_all(docs, cl, log=log, only=only)
            for f in found:
                conn.execute(
                    "insert into findings(run_id,theme_id,lens,title,score,detail,evidence) values (%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, theme["id"], f["lens"], f["title"][:500], f["score"], Jsonb(f["detail"]),
                     f.get("evidence", [])))
            finish_run(conn, run_id, "ok", {"docs": len(docs), "claims": len(cl), "findings": len(found)}, log.text)
            return found
        except Exception:
            conn.rollback()
            finish_run(conn, run_id, "failed", {}, log.text + traceback.format_exc())
            raise


def check_source(source_slug, theme_slug=None, n=5):
    """Try a source without saving: how many items it finds, and the first few."""
    with connect() as conn:
        s = conn.execute("select * from sources where slug=%s", (source_slug,)).fetchone()
        theme = _theme(conn, theme_slug) if theme_slug else None
        run_id = start_run(conn, "check", theme["id"] if theme else None, s["id"])
        out = io.StringIO()
        try:
            items = list(collectors.run(s, theme, limit=200))
            with redirect_stdout(out):
                print(f"{s['slug']}: {len(items)} items (capped at 200)")
                for it in items[:n]:
                    print(" -", it.get("published"), (it.get("title") or "")[:90], it["url"])
            finish_run(conn, run_id, "ok", {"items": len(items)}, out.getvalue())
        except Exception as e:
            finish_run(conn, run_id, "failed", {}, out.getvalue() + repr(e))
            raise
        print(out.getvalue())
