-- Octopus schema. Idempotent: safe to run on every start.
create schema if not exists octo;
set search_path to octo;

create table if not exists sources (
  id          serial primary key,
  slug        text unique not null,
  name        text not null,
  kind        text not null,             -- rss | sitemap | links | gdelt | openalex | url
  config      jsonb not null default '{}',
  tier        text not null default 'complete',  -- complete | sampled | metadata
  category    text not null default 'other',     -- government | parliament | stats | research | industry | corporate | news | other
  full_text   boolean not null default true,     -- fetch and store body text
  active      boolean not null default true,
  notes       text,
  created_at  timestamptz not null default now()
);

create table if not exists themes (
  id          serial primary key,
  slug        text unique not null,
  name        text not null,
  keywords    text[] not null,            -- any match makes a doc relevant
  exclude     text[] not null default '{}',
  date_from   date not null,
  date_to     date not null,
  min_score   real not null default 1.0,
  active      boolean not null default true,
  created_at  timestamptz not null default now()
);

create table if not exists theme_sources (
  theme_id  int references themes(id) on delete cascade,
  source_id int references sources(id) on delete cascade,
  primary key (theme_id, source_id)
);

create table if not exists documents (
  id            bigserial primary key,
  source_id     int references sources(id) on delete cascade,
  url           text unique not null,
  title         text,
  published     date,
  fetched_at    timestamptz,
  status        text not null default 'pending',  -- pending | fetched | metadata | failed | skipped
  error         text,
  content_type  text,
  content_hash  text,
  text          text,
  meta          jsonb not null default '{}',
  created_at    timestamptz not null default now()
);
create index if not exists documents_source_idx on documents(source_id);
create index if not exists documents_status_idx on documents(status);
create index if not exists documents_published_idx on documents(published);

create table if not exists doc_themes (
  doc_id   bigint references documents(id) on delete cascade,
  theme_id int references themes(id) on delete cascade,
  score    real not null,
  primary key (doc_id, theme_id)
);

create table if not exists claims (
  id         bigserial primary key,
  doc_id     bigint references documents(id) on delete cascade,
  theme_id   int references themes(id) on delete cascade,
  value      double precision not null,     -- normalised base value
  raw        text not null,                 -- as written, e.g. "9.15 million"
  unit       text not null,                 -- inr | usd | pct | count
  metric     text,                          -- normalised metric key from context
  period     text,                          -- year or fy mentioned near the number
  sentence   text not null,
  created_at timestamptz not null default now()
);
create index if not exists claims_theme_idx on claims(theme_id, metric);

create table if not exists runs (
  id         bigserial primary key,
  kind       text not null,                 -- collect | fetch | analyse | check
  theme_id   int references themes(id) on delete set null,
  source_id  int references sources(id) on delete set null,
  started_at timestamptz not null default now(),
  finished_at timestamptz,
  status     text not null default 'running', -- running | ok | failed
  stats      jsonb not null default '{}',
  log        text
);

create table if not exists findings (
  id         bigserial primary key,
  run_id     bigint references runs(id) on delete cascade,
  theme_id   int references themes(id) on delete cascade,
  lens       text not null,
  title      text not null,
  score      real not null,                 -- 0..1 surprise, comparable across lenses
  detail     jsonb not null default '{}',
  evidence   bigint[] not null default '{}', -- document ids
  created_at timestamptz not null default now()
);
create index if not exists findings_theme_idx on findings(theme_id, run_id);

-- Requests from the admin page; the scheduled job picks these up.
create table if not exists jobs (
  id         bigserial primary key,
  kind       text not null,                 -- collect | analyse | check | full
  theme_id   int references themes(id) on delete cascade,
  source_id  int references sources(id) on delete cascade,
  status     text not null default 'queued', -- queued | running | done | failed
  requested_at timestamptz not null default now(),
  run_id     bigint references runs(id) on delete set null
);
