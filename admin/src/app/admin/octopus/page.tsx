import Link from "next/link";
import { requireAdmin } from "../../../lib/admin";
import { CATEGORIES, KINDS, TIERS, jobs, runs, sources, themeSourceIds, themes } from "../../../lib/octopus";

type ThemeRow = Awaited<ReturnType<typeof themes>>[number];
type SourceRow = Awaited<ReturnType<typeof sources>>[number];
import { queueJob, saveSource, saveTheme } from "./actions";

export const dynamic = "force-dynamic";

const box: React.CSSProperties = { border: "1px solid #ddd", borderRadius: 6, padding: 16, margin: "16px 0" };
const cell: React.CSSProperties = { padding: "4px 8px", borderBottom: "1px solid #eee", verticalAlign: "top", fontSize: 14 };
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-IN", { timeZone: "Asia/Kolkata" }) : "–");

const EXAMPLES: Record<string, string> = {
  links: '{"url": "https://example.gov.in/list?page={page}", "pages": [0, 20], "link_pattern": "\\\\.pdf$"}',
  rss: '{"url": "https://example.com/feed.xml"}',
  sitemap: '{"url": "https://example.com/sitemap.xml", "url_pattern": "/news/"}',
  gdelt: '{"query": "{query}", "extra": "sourcecountry:IN sourcelang:english"}',
  openalex: '{"search": "India tourism", "max": 2000}',
  url: '{"urls": ["https://example.org/report-2026.pdf"]}',
};

export default async function Octopus({ searchParams }: { searchParams: Promise<{ msg?: string; edit?: string; src?: string }> }) {
  await requireAdmin();
  const sp = await searchParams;
  const [ts, ss, rs, js] = await Promise.all([themes(), sources(), runs(), jobs()]);
  const editing = ts.find((t) => t.slug === sp.edit);
  const editSrc = ss.find((s) => s.slug === sp.src);
  return (
    <main style={{ maxWidth: 1100, margin: "0 auto", padding: 24, fontFamily: "system-ui, sans-serif" }}>
      <p><Link href="/admin">← Admin</Link></p>
      <h1>Octopus</h1>
      <p style={{ color: "#555" }}>Collects documents for each theme from its sources, then looks for patterns nobody asked about.
        The worker runs daily at 02:47 IST and analyses every Monday; queued jobs start at once if the worker is wired.</p>
      {sp.msg && <p style={{ background: "#eef6ee", padding: 8, borderRadius: 4 }}>{sp.msg}</p>}

      <section style={box}>
        <h2>Themes</h2>
        <table style={{ borderCollapse: "collapse", width: "100%" }}>
          <thead><tr><th style={cell}>Theme</th><th style={cell}>Window</th><th style={cell}>Docs</th><th style={cell}>Last analysis</th><th style={cell}></th></tr></thead>
          <tbody>
            {ts.map((t) => (
              <tr key={t.id}>
                <td style={cell}><Link href={`/admin/octopus/${t.slug}`}><b>{t.name}</b></Link>{!t.active && " (paused)"}<br /><small>{t.keywords.slice(0, 8).join(", ")}{t.keywords.length > 8 ? "…" : ""}</small></td>
                <td style={cell}>{String(t.date_from).slice(0, 10)} → {String(t.date_to).slice(0, 10)}</td>
                <td style={cell}>{t.docs}</td>
                <td style={cell}>{when(t.findings_at)}</td>
                <td style={cell}>
                  {(["full", "collect", "analyse"] as const).map((k) => (
                    <form key={k} action={queueJob} style={{ display: "inline" }}>
                      <input type="hidden" name="kind" value={k} /><input type="hidden" name="theme_id" value={t.id} />
                      <button type="submit">{k === "full" ? "Run all" : k[0].toUpperCase() + k.slice(1)}</button>{" "}
                    </form>
                  ))}
                  <Link href={`?edit=${t.slug}#theme-form`}>Edit</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <h3 id="theme-form">{editing ? `Edit “${editing.name}”` : "New theme"}</h3>
        <ThemeForm theme={editing} sources={ss} selected={editing ? await themeSourceIds(editing.id) : []} />
      </section>

      <section style={box}>
        <h2>Sources</h2>
        <table style={{ borderCollapse: "collapse", width: "100%" }}>
          <thead><tr><th style={cell}>Source</th><th style={cell}>Kind</th><th style={cell}>Tier</th><th style={cell}>Docs</th><th style={cell}>Failed</th><th style={cell}></th></tr></thead>
          <tbody>
            {ss.map((s) => (
              <tr key={s.id}>
                <td style={cell}><b>{s.name}</b> <small>({s.category})</small>{!s.active && " (off)"}{s.notes && <><br /><small style={{ color: "#a60" }}>{s.notes}</small></>}</td>
                <td style={cell}>{s.kind}</td><td style={cell}>{s.tier}</td><td style={cell}>{s.docs}</td><td style={cell}>{s.failed}</td>
                <td style={cell}>
                  <form action={queueJob} style={{ display: "inline" }}>
                    <input type="hidden" name="kind" value="check" /><input type="hidden" name="source_id" value={s.id} />
                    <button type="submit" title="Try it without saving; result appears under Runs">Check</button>
                  </form>{" "}
                  <Link href={`?src=${s.slug}#source-form`}>Edit</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <h3 id="source-form">{editSrc ? `Edit “${editSrc.name}”` : "New source"}</h3>
        <form action={saveSource} style={{ display: "grid", gap: 8, maxWidth: 700 }}>
          <label>Name <input name="name" required defaultValue={editSrc?.name} style={{ width: "100%" }} /></label>
          <label>Slug (optional) <input name="slug" defaultValue={editSrc?.slug} /></label>
          <label>Kind <select name="kind" defaultValue={editSrc?.kind ?? "links"}>{KINDS.map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Category <select name="category" defaultValue={editSrc?.category ?? "other"}>{CATEGORIES.map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Tier <select name="tier" defaultValue={editSrc?.tier ?? "complete"}>{TIERS.map((k) => <option key={k}>{k}</option>)}</select></label>
          <label>Config (JSON) <textarea name="config" rows={4} style={{ width: "100%", fontFamily: "monospace" }}
            defaultValue={editSrc ? JSON.stringify(editSrc.config, null, 1) : EXAMPLES.links} /></label>
          <small>Examples: {Object.entries(EXAMPLES).map(([k, v]) => <span key={k}><b>{k}</b> <code>{v}</code><br /></span>)}
            <code>{"{query}"}</code> becomes the theme's keywords; <code>{"{page}"}</code> the page number.</small>
          <label><input type="checkbox" name="full_text" defaultChecked={editSrc?.full_text ?? true} /> Download full text (off = headlines/metadata only)</label>
          <label><input type="checkbox" name="active" defaultChecked={editSrc?.active ?? true} /> Active</label>
          <label>Notes <input name="notes" defaultValue={editSrc?.notes ?? ""} style={{ width: "100%" }} /></label>
          <button type="submit">Save source</button>
        </form>
      </section>

      <section style={box}>
        <h2>Jobs and runs</h2>
        <p><small>Queued: {js.filter((j) => j.status === "queued").length}. Latest jobs: {js.slice(0, 6).map((j) => `${j.kind} ${j.theme ?? j.source ?? ""} (${j.status})`).join(" · ") || "none"}</small></p>
        <table style={{ borderCollapse: "collapse", width: "100%" }}>
          <thead><tr><th style={cell}>#</th><th style={cell}>Run</th><th style={cell}>Status</th><th style={cell}>Started</th><th style={cell}>Result</th></tr></thead>
          <tbody>
            {rs.map((r) => (
              <tr key={r.id}>
                <td style={cell}>{r.id}</td>
                <td style={cell}>{r.kind} {r.theme ?? r.source ?? ""}</td>
                <td style={cell} >{r.status}</td>
                <td style={cell}>{when(r.started_at)}</td>
                <td style={cell}><details><summary><code>{JSON.stringify(r.stats).slice(0, 90)}</code></summary><pre style={{ whiteSpace: "pre-wrap", fontSize: 12 }}>{r.log}</pre></details></td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </main>
  );
}

function ThemeForm({ theme, sources: srcs, selected }: { theme?: ThemeRow; sources: SourceRow[]; selected: number[] }) {
  const year = new Date().getFullYear();
  return (
    <form action={saveTheme} style={{ display: "grid", gap: 8, maxWidth: 700 }}>
      <label>Name <input name="name" required defaultValue={theme?.name} style={{ width: "100%" }} /></label>
      <label>Slug (optional) <input name="slug" defaultValue={theme?.slug} /></label>
      <label>Keywords (comma or new line; any match counts) <textarea name="keywords" rows={3} style={{ width: "100%" }} required defaultValue={theme?.keywords.join(", ")} /></label>
      <label>Exclude (vetoes a document) <input name="exclude" style={{ width: "100%" }} defaultValue={theme?.exclude.join(", ")} /></label>
      <label>From <input type="date" name="date_from" required defaultValue={String(theme?.date_from ?? `${year}-01-01`).slice(0, 10)} /></label>
      <label>To <input type="date" name="date_to" required defaultValue={String(theme?.date_to ?? `${year}-12-31`).slice(0, 10)} /></label>
      <label>Relevance threshold <input type="number" step="0.5" name="min_score" defaultValue={theme?.min_score ?? 1} /> <small>(a keyword in the title scores 3; raise to be stricter)</small></label>
      <fieldset><legend>Sources</legend>
        {srcs.map((s) => (
          <label key={s.id} style={{ display: "block" }}>
            <input type="checkbox" name="sources" value={s.id} defaultChecked={selected.includes(s.id)} /> {s.name} <small>({s.kind}, {s.category})</small>
          </label>
        ))}
      </fieldset>
      <label><input type="checkbox" name="active" defaultChecked={theme?.active ?? true} /> Active (collected daily)</label>
      <button type="submit">Save theme</button>
    </form>
  );
}
