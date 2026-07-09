# Satella — System Design

## 1. What Satella is (and isn't)

Given a Twitter/X handle, Satella assembles evidence relevant to the question
"is this artist tracing over AI?" into a dossier. **Satella never answers
that question itself.** Every screen, every API response, every exported
document should make it obvious that a human is the one deciding, and that
Satella's job stops at presenting sourced, falsifiable evidence.

This matters more than usual because the tool makes reputationally and
financially damaging implications about real, named people in a market
(art commissions) where being wrong has real consequences. The rest of this
doc treats "don't fabricate or mislead" as a hard constraint on the
architecture, not just a UX nicety.

## 2. Data integrity principles (hard constraints)

These should hold regardless of which storage/deployment choices get made
below:

1. **Every `Finding` is backed by raw, re-checkable evidence.** No `Finding`
   gets written without at least one `source_url` (a live URL, an archived
   Wayback URL, or a locally-stored media file) that a human can go check
   themselves.
2. **Detection is deterministic code, not generated text.** Hash comparisons,
   date math, CDX lookups — these produce Findings. If an LLM is ever used
   in the pipeline, it is only allowed to phrase evidence that already
   exists in structured form (e.g. "summarize this list of dates into a
   sentence"), never to decide whether something *is* a red flag. Detection
   logic must stay auditable and re-runnable outside of a model call.
3. **Raw scraped payloads are stored separately from derived Findings.**
   Keep the actual API responses / page captures, not just the fields you
   parsed out of them. Accounts get suspended and tweets get deleted —
   there is often no second chance to re-scrape, so the raw capture is the
   long-term source of truth, and it lets you reprocess with a fixed
   analyzer without needing the source to still be up.
4. **Every Finding records which analyzer + version produced it.** When an
   analyzer is found to be buggy or too aggressive, past Findings it
   produced need to be identifiable so they can be regenerated or retracted
   — not left sitting in a public dossier as stale, wrong evidence.
5. **Analyzers bias toward silence over false positives.** Every analyzer
   should have an explicit minimum-sample-size / confidence floor before it
   emits anything (see `analyzers/posting_frequency.py`'s 5-image floor as
   the existing example). An empty section is an acceptable outcome; a
   wrong accusation is not.
6. **Subjects get a first-class right of reply.** Mirrors the "Asami's
   response" section in the reference doc. A dossier should support
   evidence submitted by the artist themselves, attached to their own
   dossier, without requiring manual intervention every time.
7. **Requests are attributable, even if dossiers are public.** Whoever
   generates a dossier should be logged (authenticated user, not
   necessarily publicly shown) so the tool can't be anonymously weaponized
   as a harassment engine against artists who are not, in fact, tracing
   anything.

## 3. Data model

### 3.1 Current Python layer (`models.py`, `findings.py`, `dossier.py`)

```
Artist
 ├─ id: str (uuid)
 ├─ twitter_handle: str
 ├─ accounts: list[Account]      # one per platform (twitter, wayback, danbooru, pixiv, etsy)
 └─ images: list[Image]          # merged across all platforms

Account
 ├─ platform: str
 ├─ handle: str
 ├─ created_at: datetime | None
 └─ profile_url: str

Image
 ├─ url: str
 ├─ upload_date: datetime | None
 ├─ platform: str
 ├─ is_deleted: bool
 ├─ hash_str: str | None         # perceptual hash (imagehash.phash)
 └─ embedding: list[float] | None # not populated yet — needed for style_change analyzer

Finding
 ├─ category: Category           # account_red_flag, timelapse_inconsistency, ai_error, ...
 ├─ description: str
 ├─ confidence: Confidence       # weak / moderate / strong — NOT a verdict, just evidentiary weight
 ├─ source_urls: list[str]
 ├─ archived_urls: list[str]
 ├─ media_paths: list[str]
 └─ observed_at: datetime | None

Dossier
 ├─ artist: Artist
 └─ findings: list[Finding]
```

This layer is fine as the in-process shape the pipeline works with. The
question below is what it looks like once it needs to be queried, audited,
and served to a web app rather than printed to a terminal.

### 3.2 Proposed persistence schema (Postgres)

```sql
-- one row per artist Satella has ever looked up
create table artists (
    id              uuid primary key default gen_random_uuid(),
    twitter_handle  text not null unique,
    created_at      timestamptz not null default now()
);

-- one row per platform account resolved for an artist
create table accounts (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id) on delete cascade,
    platform        text not null,           -- 'twitter' | 'wayback' | 'danbooru' | 'pixiv' | 'etsy'
    handle          text,
    profile_url     text,
    platform_created_at timestamptz,
    fetched_at      timestamptz not null default now()
);

-- one row per image/media item, across all platforms
create table images (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id) on delete cascade,
    platform        text not null,
    url             text not null,
    storage_ref     text,                    -- path in object storage, if we kept a local copy
    upload_date     timestamptz,
    is_deleted      boolean not null default false,
    hash_str        text,                    -- perceptual hash — see index below
    embedding       vector(512)               -- pgvector; null until style_change analyzer is wired
);

-- THE key cross-artist query this schema exists to support:
-- "does this image (by hash) appear under any other artist?"
create index images_hash_idx on images (hash_str);

-- raw, unprocessed capture of whatever a scraper returned —
-- kept independently of the parsed `images`/`accounts` rows (principle #3)
create table raw_captures (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id) on delete cascade,
    scraper         text not null,           -- 'scrapers.twitter', 'scrapers.wayback', ...
    scraper_version text not null,
    captured_at     timestamptz not null default now(),
    raw_payload     jsonb not null           -- the actual API/page response, uninterpreted
);

-- one row per Finding, ever produced
create table findings (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id) on delete cascade,
    category        text not null,
    confidence      text not null,           -- weak | moderate | strong
    description     text not null,
    source_urls     text[] not null default '{}',
    archived_urls   text[] not null default '{}',
    media_paths     text[] not null default '{}',
    observed_at     timestamptz,
    analyzer        text not null,           -- 'analyzers.deletion', 'analyzers.posting_frequency', ...
    analyzer_version text not null,
    generated_at    timestamptz not null default now(),
    superseded_by   uuid references findings(id)  -- set when a re-run analyzer replaces this Finding
);

-- artist-submitted rebuttal evidence, kept separate from Satella-generated Findings
create table subject_responses (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id) on delete cascade,
    submitted_at    timestamptz not null default now(),
    body            text not null,
    evidence_urls   text[] not null default '{}',
    verified        boolean not null default false   -- did we confirm this actually came from the artist?
);

-- who generated which dossier lookups — accountability, not public-facing
create table dossier_requests (
    id              uuid primary key default gen_random_uuid(),
    artist_id       uuid not null references artists(id),
    requested_by    uuid not null references users(id),
    requested_at    timestamptz not null default now()
);
```

Notes on choices baked into this schema:

- `images.hash_str` is indexed because cross-artist hash matching (same
  image under two handles = ban-evasion / multi-account) is one of the
  highest-value signals and requires a *global*, not per-artist, lookup.
  This is the concrete example of why a document store doesn't fit well —
  you'd end up hand-building this index yourself as a second top-level
  collection.
- `embedding vector(512)` uses `pgvector` so the (currently unimplemented)
  style-change analyzer can do similarity search directly in Postgres
  instead of standing up a separate vector DB.
- `findings.superseded_by` implements principle #4 (analyzer versioning) —
  regenerating findings doesn't delete history, it chains it.
- `raw_captures.raw_payload` is `jsonb` specifically so schema-on-write
  flexibility (principle #3) doesn't require a migration every time a
  scraper's response shape changes.

## 4. Storage architecture

| Data | Where | Why |
|---|---|---|
| Structured rows above (artists, accounts, images metadata, findings, raw captures, responses, requests) | Postgres (Supabase) | Relational queries (cross-artist hash lookup, moderation queue filters, joins) are core to the product, not an edge case. JSONB columns give NoSQL-like flexibility where it's actually needed (raw payloads, evolving finding metadata) without giving up transactions/indexes elsewhere. |
| Images, gifs, timelapse video | Object storage — Supabase Storage or Cloudflare R2 | Binaries don't belong in the DB. R2 specifically avoids egress fees, which matters once dossiers are public and getting traffic. |
| Auth / user accounts | Supabase Auth | Bundled with the Postgres choice; avoids standing up a separate auth provider. |
| Job queue (dossier generation requests) | Upstash Redis/QStash (or Postgres-backed queue if you want one less moving part) | Decouples the web app from the scraping worker — see below. |

Why not Firebase/Firestore: it's a legitimate choice for MVP speed and if
you're more comfortable in it, but the two things Satella needs most —
global secondary indexes (image hash across all artists) and
multi-table transactional writes (a scrape run either fully commits an
artist's accounts+images+findings or none of it) — are exactly what
Firestore is weaker at. You'd be working against the tool rather than with
it as the product's core cross-referencing features grow.

## 5. Application architecture

```
                        ┌─────────────────────┐
                        │   Web app (Vercel)   │
                        │  Next.js: browse,    │
                        │  search, submit a    │
                        │  handle, view dossier│
                        └─────────┬────────────┘
                                  │ enqueue "generate dossier for @handle"
                                  ▼
                        ┌─────────────────────┐
                        │  Queue (Upstash)     │
                        └─────────┬────────────┘
                                  │
                                  ▼
                ┌────────────────────────────────────────┐
                │  Worker (Fly.io / Railway / Render)   │
                │  Runs the existing Python pipeline:   │
                │  pipeline.run(handle) →               │
                │  scrapers (incl. Playwright) →        │
                │  analyzers → Dossier                  │
                └──────────────┬─────────────────────────┘
                               │ writes rows + uploads media
                               ▼
                ┌──────────────────────────┐      ┌───────────────────┐
                │   Postgres (Supabase)     │      │  Object storage    │
                │   artists/accounts/images/│      │  (Supabase Storage │
                │   findings/raw_captures/  │      │   or R2)            │
                │   responses/requests      │      └───────────────────┘
                └──────────────────────────┘
```

The one hard constraint driving this split: **the scraper cannot run on
Vercel serverless functions.** `scrapers/twitter.py` launches headless
Chromium via Playwright — that needs a real, long-running process (no
strict execution-time cap, no fighting a ~300MB binary into a serverless
bundle). Vercel is genuinely good at the part it's good at (the web app);
it's the wrong tool for the pipeline.

Fly.io, Railway, and Render are the three reasonable options for the worker
— all support long-running containers, all have a gentler learning curve
than raw Kubernetes if Vercel has been the only deployment experience so
far. Any of the three works; Railway/Render are the more "click and deploy"
of the three if minimizing new-platform learning curve is the priority.

## 6. Open questions / next steps

- Style-change analyzer needs an embedding model wired into the pipeline
  before `pgvector` similarity search is useful — currently `Image.embedding`
  is always `None`.
- Timelapse analysis needs `scrapers/twitter.py` to actually download
  timelapse video/gifs (stubbed in the pipeline sketch, not implemented).
- Etsy/Pixiv need API credentials (`ETSY_API_KEY`, `PIXIV_USERNAME`/
  `PIXIV_PASSWORD`) before those scrapers do anything beyond returning a
  partial `Account`.
- Legal review of the public-facing dossier format, before this is SEO'd —
  worth doing before, not after, launch.
- Decide on the subject-response verification flow (`subject_responses.verified`)
  — e.g. requiring the rebuttal be posted from the artist's own verified
  account, to prevent impersonated "responses."
