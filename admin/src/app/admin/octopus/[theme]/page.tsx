import Link from "next/link";
import { notFound } from "next/navigation";
import { requireAdmin } from "../../../../lib/admin";
import { LENSES, claims, corpusStats, docsByIds, findings, themeBySlug } from "../../../../lib/octopus";
import { queueJob } from "../actions";

export const dynamic = "force-dynamic";

const cell: React.CSSProperties = { padding: "6px 8px", borderBottom: "1px solid #eee", verticalAlign: "top", fontSize: 14 };
const LENS_NOTE: Record<string, string> = {
  bursts: "what suddenly spiked", topics: "themes nobody predefined", divergence: "what each kind of source says that others don't",
  outliers: "documents unlike the rest", silences: "sources that went quiet", conflicts: "the same figure quoted differently",
  entities: "who turns up together, who rose",
};

export default async function ThemePage({ params, searchParams }: {
  params: Promise<{ theme: string }>;
  searchParams: Promise<{ lens?: string; tab?: string; q?: string; unit?: string; msg?: string }>;
}) {
  await requireAdmin();
  const { theme: slug } = await params;
  const sp = await searchParams;
  const theme = await themeBySlug(slug);
  if (!theme) notFound();
  const tab = sp.tab === "claims" ? "claims" : "findings";
  const lens = (LENSES as readonly string[]).includes(sp.lens ?? "") ? sp.lens : undefined;
  const [fs, stats] = await Promise.all([findings(theme.id, lens), corpusStats(theme.id)]);
  const evidence = await docsByIds([...new Set(fs.slice(0, 60).flatMap((f) => (f.evidence ?? []).slice(0, 3)))]);
  const doc = new Map(evidence.map((d) => [Number(d.id), d]));
  const cl = tab === "claims" ? await claims(theme.id, sp.q ?? "", sp.unit) : [];

  return (
    <main style={{ maxWidth: 1100, margin: "0 auto", padding: 24, fontFamily: "system-ui, sans-serif" }}>
      <p><Link href="/admin/octopus">← Octopus</Link></p>
      <h1>{theme.name}</h1>
      {sp.msg && <p style={{ background: "#eef6ee", padding: 8, borderRadius: 4 }}>{sp.msg}</p>}
      <p style={{ color: "#555" }}>
        Corpus: {stats.reduce((a, s) => a + s.docs, 0)} documents · {stats.map((s) => `${s.category} ${s.docs}`).join(" · ") || "nothing yet"}
      </p>
      <form action={queueJob} style={{ display: "inline" }}>
        <input type="hidden" name="kind" value="analyse" /><input type="hidden" name="theme_id" value={theme.id} />
        <input type="hidden" name="back" value={`/admin/octopus/${theme.slug}`} />
        <button type="submit">Re-run analysis</button>
      </form>{" "}
      <form action={queueJob} style={{ display: "inline" }}>
        <input type="hidden" name="kind" value="full" /><input type="hidden" name="theme_id" value={theme.id} />
        <input type="hidden" name="back" value={`/admin/octopus/${theme.slug}`} />
        <button type="submit">Collect + analyse</button>
      </form>

      <nav style={{ margin: "16px 0", display: "flex", gap: 12 }}>
        <Link href="?tab=findings" style={{ fontWeight: tab === "findings" ? 700 : 400 }}>Surprises</Link>
        <Link href="?tab=claims" style={{ fontWeight: tab === "claims" ? 700 : 400 }}>Claims database</Link>
      </nav>

      {tab === "findings" ? (
        <>
          <p>
            <Link href="?tab=findings" style={{ fontWeight: !lens ? 700 : 400 }}>All</Link>
            {LENSES.map((l) => <span key={l}> · <Link href={`?tab=findings&lens=${l}`} style={{ fontWeight: lens === l ? 700 : 400 }} title={LENS_NOTE[l]}>{l}</Link></span>)}
          </p>
          {fs.length === 0 && <p>No findings yet. Run the analysis once documents are collected.</p>}
          <ol style={{ paddingLeft: 20 }}>
            {fs.map((f) => (
              <li key={f.id} style={{ margin: "12px 0" }}>
                <span style={{ display: "inline-block", minWidth: 44, fontVariantNumeric: "tabular-nums", color: "#888" }}>{f.score.toFixed(2)}</span>
                <small style={{ background: "#f1f1f1", padding: "1px 6px", borderRadius: 3 }}>{f.lens}</small>{" "}
                <b>{f.title}</b>
                <details style={{ marginLeft: 48 }}>
                  <summary><small>evidence and detail</small></summary>
                  <ul>
                    {(f.evidence ?? []).slice(0, 3).map((id) => {
                      const d = doc.get(Number(id));
                      return d ? <li key={id}><a href={d.url} target="_blank" rel="noreferrer">{d.title || d.url}</a> <small>{d.source} · {d.published ? String(d.published).slice(0, 10) : "undated"}</small></li> : null;
                    })}
                  </ul>
                  <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, background: "#fafafa", padding: 8 }}>{JSON.stringify(f.detail, null, 1)}</pre>
                </details>
              </li>
            ))}
          </ol>
        </>
      ) : (
        <>
          <form style={{ display: "flex", gap: 8, margin: "8px 0" }}>
            <input type="hidden" name="tab" value="claims" />
            <input name="q" placeholder="search, e.g. arrivals" defaultValue={sp.q} />
            <select name="unit" defaultValue={sp.unit ?? ""}>
              <option value="">any unit</option><option value="count">count</option><option value="inr">₹</option>
              <option value="usd">$</option><option value="pct">%</option>
            </select>
            <button type="submit">Search</button>
          </form>
          <table style={{ borderCollapse: "collapse", width: "100%" }}>
            <thead><tr><th style={cell}>Figure</th><th style={cell}>Year</th><th style={cell}>Sentence</th><th style={cell}>Source</th></tr></thead>
            <tbody>
              {cl.map((c) => (
                <tr key={c.id}>
                  <td style={cell}><b>{c.raw}</b></td>
                  <td style={cell}>{c.period ?? "–"}</td>
                  <td style={cell}>{c.sentence}</td>
                  <td style={cell}><a href={c.url} target="_blank" rel="noreferrer">{c.source}</a><br /><small>{c.category}</small></td>
                </tr>
              ))}
            </tbody>
          </table>
          {cl.length === 300 && <p><small>Showing the first 300; narrow the search.</small></p>}
        </>
      )}
    </main>
  );
}
