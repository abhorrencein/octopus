"use server";
import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { requireAdmin } from "../../../lib/admin";
import { CATEGORIES, KINDS, q, TIERS, wakeWorker } from "../../../lib/octopus";

const list = (s: FormDataEntryValue | null) =>
  String(s ?? "").split(/[\n,]/).map((x) => x.trim()).filter(Boolean);
const slugify = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
const back = (msg: string, to = "/admin/octopus") => redirect(`${to}?msg=${encodeURIComponent(msg)}`);

export async function saveTheme(fd: FormData) {
  await requireAdmin();
  const name = String(fd.get("name") ?? "").trim();
  const slug = slugify(String(fd.get("slug") || name));
  const keywords = list(fd.get("keywords"));
  if (!name || !slug || keywords.length === 0) back("Theme needs a name and at least one keyword");
  const row = (await q<{ id: number }>(
    `insert into octo.themes(slug,name,keywords,exclude,date_from,date_to,min_score,active)
     values ($1,$2,$3,$4,$5,$6,$7,$8)
     on conflict (slug) do update set name=excluded.name, keywords=excluded.keywords, exclude=excluded.exclude,
       date_from=excluded.date_from, date_to=excluded.date_to, min_score=excluded.min_score, active=excluded.active
     returning id`,
    [slug, name, keywords, list(fd.get("exclude")), fd.get("date_from"), fd.get("date_to"),
     Number(fd.get("min_score") || 1), fd.get("active") === "on"]))[0];
  const chosen = fd.getAll("sources").map(Number).filter(Boolean);
  await q(`delete from octo.theme_sources where theme_id=$1`, [row.id]);
  for (const s of chosen) await q(`insert into octo.theme_sources(theme_id,source_id) values ($1,$2) on conflict do nothing`, [row.id, s]);
  revalidatePath("/admin/octopus");
  back(`Theme “${name}” saved with ${chosen.length} sources`, `/admin/octopus/${slug}`);
}

export async function saveSource(fd: FormData) {
  await requireAdmin();
  const name = String(fd.get("name") ?? "").trim();
  const slug = slugify(String(fd.get("slug") || name));
  const kind = String(fd.get("kind"));
  let config: unknown;
  try { config = JSON.parse(String(fd.get("config") || "{}")); } catch { return back("Config is not valid JSON"); }
  if (!name || !(KINDS as readonly string[]).includes(kind)) back("Source needs a name and a known kind");
  const category = (CATEGORIES as readonly string[]).includes(String(fd.get("category"))) ? String(fd.get("category")) : "other";
  const tier = (TIERS as readonly string[]).includes(String(fd.get("tier"))) ? String(fd.get("tier")) : "complete";
  await q(
    `insert into octo.sources(slug,name,kind,config,tier,category,full_text,active,notes)
     values ($1,$2,$3,$4,$5,$6,$7,$8,$9)
     on conflict (slug) do update set name=excluded.name, kind=excluded.kind, config=excluded.config, tier=excluded.tier,
       category=excluded.category, full_text=excluded.full_text, active=excluded.active, notes=excluded.notes`,
    [slug, name, kind, JSON.stringify(config), tier, category, fd.get("full_text") === "on", fd.get("active") === "on",
     String(fd.get("notes") || "") || null]);
  revalidatePath("/admin/octopus");
  back(`Source “${name}” saved. Use Check to test it.`);
}

export async function queueJob(fd: FormData) {
  await requireAdmin();
  const kind = String(fd.get("kind"));
  if (!["collect", "analyse", "full", "check"].includes(kind)) back("Unknown job");
  const theme = fd.get("theme_id") ? Number(fd.get("theme_id")) : null;
  const source = fd.get("source_id") ? Number(fd.get("source_id")) : null;
  await q(`insert into octo.jobs(kind,theme_id,source_id) values ($1,$2,$3)`, [kind, theme, source]);
  const status = await wakeWorker();
  revalidatePath("/admin/octopus");
  back(`${kind}: ${status}`, String(fd.get("back") || "/admin/octopus"));
}
