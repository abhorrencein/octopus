// Octopus admin: reads and writes the octo schema in the site's Neon database,
// and wakes the GitHub Actions worker. Server-only.
import { neon } from "@neondatabase/serverless";

const url = process.env.OCTOPUS_DATABASE_URL ?? process.env.DATABASE_URL ?? "";
const sql = neon(url);
export const q = <T = Record<string, unknown>>(text: string, params: unknown[] = []) =>
  sql.query(text, params) as Promise<T[]>;

export type Theme = {
  id: number; slug: string; name: string; keywords: string[]; exclude: string[];
  date_from: string; date_to: string; min_score: number; active: boolean;
};
export type Source = {
  id: number; slug: string; name: string; kind: string; config: Record<string, unknown>;
  tier: string; category: string; full_text: boolean; active: boolean; notes: string | null;
};

export const KINDS = ["links", "rss", "sitemap", "gdelt", "openalex", "url"] as const;
export const CATEGORIES = ["government", "parliament", "stats", "research", "industry", "corporate", "news", "other"] as const;
export const TIERS = ["complete", "sampled", "metadata"] as const;
export const LENSES = ["bursts", "topics", "divergence", "outliers", "silences", "conflicts", "entities"] as const;

export const themes = () => q<Theme & { docs: number; findings_at: string | null }>(
  `select t.*, (select count(*) from octo.doc_themes dt where dt.theme_id=t.id and dt.score>=t.min_score)::int docs,
          (select max(created_at) from octo.findings f where f.theme_id=t.id) findings_at
   from octo.themes t order by t.created_at desc`);

export const sources = () => q<Source & { docs: number; failed: number; last_seen: string | null }>(
  `select s.*, count(d.id)::int docs, count(d.id) filter (where d.status='failed')::int failed,
          max(d.created_at) last_seen
   from octo.sources s left join octo.documents d on d.source_id=s.id group by s.id order by s.category, s.name`);

export const themeBySlug = async (slug: string) =>
  (await q<Theme>(`select * from octo.themes where slug=$1`, [slug]))[0];

export const themeSourceIds = async (themeId: number) =>
  (await q<{ source_id: number }>(`select source_id from octo.theme_sources where theme_id=$1`, [themeId])).map((r) => r.source_id);

export const runs = (limit = 25) => q<{
  id: number; kind: string; status: string; started_at: string; finished_at: string | null;
  stats: Record<string, unknown>; log: string | null; theme: string | null; source: string | null;
}>(`select r.*, t.slug theme, s.slug source from octo.runs r left join octo.themes t on t.id=r.theme_id
    left join octo.sources s on s.id=r.source_id order by r.id desc limit $1`, [limit]);

export const jobs = () => q<{ id: number; kind: string; status: string; requested_at: string; theme: string | null; source: string | null }>(
  `select j.*, t.slug theme, s.slug source from octo.jobs j left join octo.themes t on t.id=j.theme_id
   left join octo.sources s on s.id=j.source_id order by j.id desc limit 15`);

export const findings = (themeId: number, lens?: string) => q<{
  id: number; lens: string; title: string; score: number; detail: Record<string, unknown>; evidence: number[];
}>(
  `select f.* from octo.findings f
   where f.theme_id=$1 and f.run_id=(select max(run_id) from octo.findings where theme_id=$1)
   ${lens ? "and f.lens=$2" : ""} order by f.score desc limit 200`,
  lens ? [themeId, lens] : [themeId]);

export const docsByIds = (ids: number[]) => ids.length
  ? q<{ id: number; title: string | null; url: string; published: string | null; source: string }>(
      `select d.id, d.title, d.url, d.published, s.name source from octo.documents d
       join octo.sources s on s.id=d.source_id where d.id = any($1::bigint[])`, [ids])
  : Promise.resolve([]);

export const claims = (themeId: number, search: string, unit?: string) => q<{
  id: number; raw: string; value: number; unit: string; metric: string | null; period: string | null;
  sentence: string; doc_id: number; url: string; title: string | null; source: string; category: string;
}>(
  `select c.id, c.raw, c.value, c.unit, c.metric, c.period, c.sentence, c.doc_id, d.url, d.title,
          s.name source, s.category
   from octo.claims c join octo.documents d on d.id=c.doc_id join octo.sources s on s.id=d.source_id
   where c.theme_id=$1 and ($2 = '' or c.sentence ilike '%' || $2 || '%' or c.metric ilike '%' || $2 || '%')
     and ($3 = '' or c.unit=$3)
   order by c.period desc nulls last, c.metric limit 300`, [themeId, search, unit ?? ""]);

export const corpusStats = (themeId: number) => q<{ category: string; docs: number; first: string | null; last: string | null }>(
  `select s.category, count(*)::int docs, min(d.published) first, max(d.published) last
   from octo.doc_themes dt join octo.themes t on t.id=dt.theme_id and dt.score>=t.min_score
   join octo.documents d on d.id=dt.doc_id join octo.sources s on s.id=d.source_id
   where dt.theme_id=$1 group by s.category order by docs desc`, [themeId]);

// Wake the worker now instead of waiting for the next scheduled run.
export async function wakeWorker(): Promise<string> {
  const repo = process.env.OCTOPUS_GITHUB_REPO; // "owner/octopus"
  const token = process.env.OCTOPUS_GITHUB_TOKEN; // fine-grained token: this repo, Contents read+write
  if (!repo || !token) return "queued (worker not wired: set OCTOPUS_GITHUB_REPO and OCTOPUS_GITHUB_TOKEN; the daily run will pick it up)";
  const r = await fetch(`https://api.github.com/repos/${repo}/dispatches`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28" },
    body: JSON.stringify({ event_type: "octopus-job" }),
    cache: "no-store",
  });
  return r.ok ? "queued, worker started" : `queued, but waking the worker failed (HTTP ${r.status})`;
}
