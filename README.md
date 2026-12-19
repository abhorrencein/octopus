# Octopus

A self-running research engine for thestateofindia. Each **theme** (e.g. *Tourism in India, 2026*) has a set of **sources**.
The octopus collects every document those sources publish in the theme's window, keeps the relevant ones, pulls out every
number quoted in them, and runs neutral **lenses** that surface patterns nobody asked about. No AI model, no chat needed.

```
sources ──collect──▶ documents ──fetch──▶ text ──score──▶ relevant docs + claims ──analyse──▶ ranked findings
```

## What comes out

**Surprises** (`findings`), each scored 0–1 so all lenses rank together:

| Lens | Finds |
|---|---|
| bursts | terms that suddenly spiked in a month, far above their usual rate |
| topics | themes nobody predefined; flags ones rising, fading or owned by one kind of source |
| divergence | what government / parliament / news / research each talk about that the others don't |
| outliers | documents unlike anything else in the corpus |
| silences | sources that went quiet much longer than their usual rhythm |
| conflicts | the same statistic quoted with different numbers in different documents |
| entities | names that keep appearing together, and names that rose late in the period |

**Claims database** (`claims`): every figure (Indian notation understood: 64.37 lakh, ₹2.7 lakh crore, 2,05,68,622, 8.1%),
normalised, with its sentence, the year it refers to, and the source document.

## Sources

Add them in the admin page or a seed file. Kinds, all configured, none site-specific:

| kind | config | for |
|---|---|---|
| `links` | `url` (may contain `{page}`), `pages`, `link_pattern` | ministry pages listing PDFs, e.g. Parliament answers |
| `rss` | `url` | press release feeds (forward-only: the daily run builds the archive) |
| `sitemap` | `url`, `url_pattern` | news and ministry sites |
| `gdelt` | `query`, `extra` | worldwide news metadata (headlines, outlet, date); last ~3 months searchable |
| `openalex` | `search`, `max` | research papers with abstracts |
| `url` | `urls` | fixed reports |

`{query}` in any config becomes the theme's keywords. The crawler identifies itself, obeys robots.txt and waits 1.5s between
requests to a site. News pages are analysed, never republished.

## Running

Everything runs on GitHub Actions (`.github/workflows/octopus.yml`):

- **daily 02:47 IST**: queued jobs, then collect → fetch → score for every active theme
- **Monday 04:13 IST**: lenses on every active theme
- **on demand**: the admin page queues a job and wakes the worker; or *Actions → octopus → Run workflow* with any command

One-time setup:

1. Repo secret `DATABASE_URL` = the Neon connection string (same database as the site; tables live in schema `octo`).
2. *Actions → octopus → Run workflow* with `seed seeds/tourism.yaml`, then `full tourism-2026`.

Locally: `pip install -r requirements.txt`, set `DATABASE_URL`, then `python -m octopus --help`.

## Admin page

`admin/src/...` drops into the thestateofindia Next.js app at `/admin/octopus` (uses its existing admin login).
Site env vars: `OCTOPUS_GITHUB_REPO` (`owner/octopus`) and `OCTOPUS_GITHUB_TOKEN` (fine-grained token for this repo,
Contents: read & write) so jobs start at once; without them jobs wait for the daily run.
From the page: add themes and sources, Check a source (dry run, result under Runs), Run all / Collect / Analyse,
read ranked surprises with their evidence, and search the claims database.

## Limits worth knowing

- No AI: relevance is keyword-based, entities are capitalised phrases, metric names come from nearby words.
  Good at finding where to look; read the evidence before quoting a finding.
- GDELT's search window is ~3 months, so news coverage of a full year accumulates from the first run onward.
- PIB's feed holds recent releases only; same.
- Sources marked VERIFY in the seed have inferred URLs: Check them first.

Tests: `python -m pytest tests/` (offline; a local server stands in for the web).
