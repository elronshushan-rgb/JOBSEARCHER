# PLAN — Resume-Based Job Matching Web App

Status: **Implemented (phases 1–7).** Deviations from the original plan are noted inline;
source decisions are recorded in `docs/sources/`.

Decisions confirmed: first source = **JSearch** (RapidAPI); keys available for Anthropic,
RapidAPI and Adzuna; **single local user, no auth**; startup via **both** `make dev` and
`docker compose up`. Items marked *(proposed)* are my default unless you object.

---

## 1. Architecture overview

```
┌──────────────────────── Browser (React, Hebrew RTL) ────────────────────────┐
│ Upload ─► Profile editor ─► Search progress ─► Results (filters, save, CSV) │
└───────────────────────────────┬─────────────────────────────────────────────┘
                                │ JSON over HTTP (/api/*), Vite proxy in dev
┌───────────────────────────────▼─────────────────────────────────────────────┐
│ FastAPI                                                                     │
│  routers: resume · profile · search · jobs · export · data(delete-all)      │
│                                                                             │
│  resume/   magic-byte validation → pdfplumber / python-docx → RTL fix       │
│  llm/      Anthropic SDK client, prompts, Pydantic schemas (structured out) │
│  sources/  JobSource ABC + adapters (one file each) + HTTP base w/ limits   │
│  pipeline/ fan-out (asyncio.gather) → normalize → dedup → filter            │
│            → Stage A score (top 30) → Stage B Claude ranking (batches)      │
│  cache/    SQLite-backed TTL cache of source responses (per query hash)     │
│  db/       SQLAlchemy 2.0 models + session; SQLite file under ./data        │
└─────────────────────────────────────────────────────────────────────────────┘
```

Search is a background task: `POST /api/search` returns a `search_id`; the UI polls
`GET /api/search/{id}` for status (per-source progress, failures) and then results.
Polling is simpler and more robust than SSE/WebSockets for this scale.

## 2. Folder structure

```
.
├── PLAN.md  README.md  Makefile  docker-compose.yml  .env.example  .gitignore
├── backend/
│   ├── pyproject.toml
│   ├── config/sources.yaml          # enable/disable sources, rate limits, timeouts
│   ├── app/
│   │   ├── main.py                  # FastAPI app, error handlers (Hebrew, no traces)
│   │   ├── settings.py              # pydantic-settings, reads .env
│   │   ├── errors.py                # AppError(code) → Hebrew message via backend i18n
│   │   ├── i18n/he.json             # Hebrew server messages (errors, CSV headers)
│   │   ├── logging_conf.py          # redaction filter: never log resume content
│   │   ├── db/ (base.py, models.py, session.py)
│   │   ├── resume/ (validation.py, extract_pdf.py, extract_docx.py, bidi_fix.py)
│   │   ├── llm/ (client.py, profile.py, ranking.py, prompts/*.md)
│   │   ├── schemas/ (profile.py, job.py, ranking.py, api.py)
│   │   ├── sources/
│   │   │   ├── base.py              # JobSource ABC, Job dataclass, SearchFilters
│   │   │   ├── http.py              # shared httpx client: rate limit, retry, UA, timeout
│   │   │   ├── registry.py          # loads sources.yaml, instantiates enabled adapters
│   │   │   ├── jsearch.py  adzuna.py  rss.py  linkedin_link.py  ...
│   │   ├── pipeline/ (search.py, dedup.py, filters.py, prefilter.py, cache.py)
│   │   └── api/ (resume.py, profile.py, search.py, jobs.py, export.py, data.py)
│   └── tests/
│       ├── fixtures/ (generate_resumes.py → resume_he.pdf, resume_en.docx, resume_en.pdf, scanned.pdf)
│       ├── test_upload_validation.py  test_extraction.py  test_profile_schema.py
│       ├── test_sources_*.py (respx mocks, no network)  test_dedup.py
│       └── test_prefilter.py  test_ranking.py (mocked Claude)  test_api_*.py
└── frontend/
    ├── package.json  vite.config.ts  tsconfig.json (strict)
    ├── index.html                   # <html lang="he" dir="rtl">, Heebo font
    └── src/
        ├── i18n/he.json  i18n/index.ts   # t('key', vars); single source of UI strings
        ├── api/client.ts                 # typed fetch wrapper, maps error codes → he
        ├── pages/ UploadPage · ProfilePage · ResultsPage
        ├── components/ Dropzone · TagEditor · JobCard · Filters · SourceNotice · ...
        ├── utils/ relativeDate.ts (Intl.RelativeTimeFormat 'he-IL') · bidi helpers
        ├── styles/ (CSS modules, logical properties only)
        └── __tests__/ App.rtl.test.tsx
```

## 3. Libraries and why

### Backend (Python 3.11+)
| Library | Why |
|---|---|
| FastAPI + Uvicorn | Required stack; async fits concurrent source fan-out |
| SQLAlchemy 2.0 (async not needed; sync engine in threadpool) + Alembic-free `create_all` | Simple; Postgres migration later = change URL (+ add Alembic then) |
| pydantic v2 / pydantic-settings | Schemas for profile/ranking JSON, `.env` loading |
| anthropic (official SDK) | Claude calls. Use **structured outputs** (`client.messages.parse` with Pydantic models) so JSON is schema-constrained, then validated again by Pydantic. Model from `ANTHROPIC_MODEL` env var only |
| pdfplumber | Required; PDF text extraction |
| python-docx | Required; DOCX extraction (paragraphs + tables) |
| python-bidi *(proposed)* | Fix visual-order Hebrew from PDFs (see §5.1) |
| filetype *(or hand-rolled magic bytes)* | Content-based type detection: `%PDF-` and ZIP + `word/document.xml` for DOCX |
| httpx | Async HTTP client for adapters |
| tenacity | Retries with exponential backoff + jitter |
| aiolimiter | Per-source async rate limiting |
| rapidfuzz | Fast fuzzy matching for dedup (title/company) and Stage A title match |
| feedparser | RSS adapters |
| PyYAML | `sources.yaml` |
| pytest, pytest-asyncio, respx | Tests; respx mocks httpx so no real network |
| reportlab (dev only) | Generate fictional Hebrew/English PDF fixtures in tests |

### Frontend
| Library | Why |
|---|---|
| React 18 + Vite + TypeScript (strict) | Required stack |
| react-router | 3 screens |
| @tanstack/react-query | Polling search status, caching, mutations (save/not-relevant) |
| react-dropzone | Accessible drag & drop |
| Tiny in-house `t()` over `he.json` *(proposed)* instead of i18next | Zero deps, typed keys; easy to swap to i18next when English is added. (Happy to use i18next from day one if you prefer.) |
| Plain CSS modules with logical properties | Full control of RTL; no framework fighting `dir` |
| @fontsource/heebo | Self-hosted Hebrew font (no Google Fonts request → better privacy) |
| Vitest + @testing-library/react + jsdom | RTL/Hebrew render test |

## 4. Data model (SQLite)

- `resumes(id, stored_filename(random uuid), original_ext, text, created_at)` — text kept
  only for re-generating the profile; deleted on "delete all".
- `profiles(id, resume_id, data JSON, user_edits JSON, updated_at)`
- `searches(id, profile_id, params JSON, status, source_status JSON, created_at)`
- `jobs(id, fingerprint, title, company, location, description, url, source, posted_date, salary, raw JSON)`
- `search_results(search_id, job_id, prefilter_score, score, reasons JSON, gaps JSON, unsuitable bool)`
- `job_marks(job_fingerprint, status: saved|not_relevant, updated_at)` — keyed by
  fingerprint so marks survive re-searches.
- `source_cache(key, payload JSON, expires_at)`

Single local user, no auth (confirmed).

## 5. Component design notes

### 5.1 Resume upload & extraction
- Size limit enforced while streaming the upload (reject >5 MB without reading it all).
- Type by magic bytes: PDF `%PDF-`; DOCX = ZIP signature **and** contains
  `[Content_Types].xml` + `word/document.xml`. Extension must agree.
- Stored as `data/uploads/<uuid4>.<ext>`, outside any static dir, 0600 perms.
- **Hebrew order fix:** pdfplumber often emits Hebrew lines in visual (reversed) order.
  Heuristic per line: if a line is RTL-dominant and reversing it yields more valid
  Hebrew word-final letters in final position (ם ן ץ ף ך at word end, not start), treat
  as visual order and convert with `python-bidi` (`get_display`) which also keeps
  embedded Latin/digits LTR. Covered by tests with a generated Hebrew PDF.
- Empty/near-empty text (< ~50 chars of letters) → error code `RESUME_NO_TEXT`
  → "לא הצלחנו לחלץ טקסט מהקובץ. ייתכן שזה PDF סרוק…". OCR is out of scope.

### 5.2 Candidate profile (Claude)
- Pydantic `CandidateProfile`: `roles[{title_he, title_en}] (3–5)`, `seniority`
  (junior|mid|senior|lead), `years_experience`, `technical_skills`, `soft_skills`,
  `domains`, `education[]`, `certifications[]`, `languages[]`, `preferred_location?`,
  `summary_he`. Plus user-only fields: `job_scope` (full/part), `work_mode`
  (remote/hybrid/onsite, multi-select), `locations[]`.
- System prompt: generated prose (summary) must be Hebrew; titles in both languages.
- One retry on validation failure, then Hebrew error.

### 5.3 Job sources
- `JobSource` ABC: `name`, `display_name_he`, `async search(query, location, filters) -> list[Job]`.
- `BaseHttpSource` helper: shared `httpx.AsyncClient` with timeout (default 15s),
  `aiolimiter` per source, tenacity retries on 429/5xx/timeouts (3 tries, exp backoff +
  jitter, honors `Retry-After`), `User-Agent: JobMatcher/0.1 (+contact from env)`.
- Failures are caught per source → recorded in `source_status` → UI shows
  "המקור X לא היה זמין כעת". Others continue.
- Queries: each role × (he/en title as appropriate for the source) × location; capped
  per source to control API quota.
- Cache: key = hash(source, query, location, filters); TTL `CACHE_TTL_HOURS` (default 6).
- **Policy:** before implementing each adapter I'll read its current docs + ToS and note
  the findings in the README. Israeli boards: check for official API/feed only; if
  scraping is the only route I stop and report (ToS + robots.txt) — no scraping code.
- LinkedIn: no adapter that fetches; `linkedin_link.py` builds
  `https://www.linkedin.com/jobs/search/?keywords=…&location=…` links shown in the UI.

### 5.4 Dedup & filtering
- Normalize: casefold, strip punctuation/company suffixes (Ltd, בע"מ, Inc), unify
  Hebrew/English city names via a small alias table (Tel Aviv ↔ תל אביב ↔ TLV).
- Duplicate if normalized company equal (or fuzzy ≥ 90) **and** title fuzzy ≥ 85 **and**
  location compatible, **or** company equal and description similarity (rapidfuzz
  token_set on first ~1000 chars) ≥ 0.8. Keep the richest record; merge source list
  (card shows "פורסם גם ב…").
- Filters: posted within `MAX_JOB_AGE_DAYS` (default 30; unknown date kept but flagged),
  work mode / location / scope when the posting states them.

### 5.5 Ranking
- **Stage A** (local, free; weights in `prefilter.py` as named constants):
  `score = 0.45·skill_overlap + 0.35·title_match + 0.20·seniority_fit`
  - skill_overlap: fraction of profile tech skills found in title+description
    (case-insensitive, word-boundary, with alias map e.g. JS↔JavaScript)
  - title_match: max rapidfuzz similarity between job title and any profile role (he/en)
  - seniority_fit: 1.0 match, 0.5 one level off, 0 two+ levels (seniority inferred
    from title keywords: junior/senior/lead/ראש צוות/בכיר…)
  - Keep top `TOP_N_DEEP_RANK` (default 30). *(Proposed: no embeddings — avoids sending
    data to another external service and an extra dependency.)*
- **Stage B** (Claude): batches of `RANK_BATCH_SIZE` (default 10) jobs + profile →
  structured output list of `{job_id, score 0–100, reasons_he[2–3], gaps_he[], unsuitable, unsuitable_reason_he?}`.
  Batches run concurrently (semaphore of 3). Prompt caching was dropped: concurrent
  batches start together so a cache entry would not exist yet for the others, and the
  profile is small. Final sort: unsuitable last, then Claude score, then Stage A score.
  If Claude is unavailable the Stage A shortlist is still shown, with a Hebrew notice.
- Job descriptions truncated per job to a fixed char budget *only* for the ranking
  prompt (documented), never the stored record.

### 5.6 UI (Hebrew RTL)
- `<html lang="he" dir="rtl">`; all strings from `src/i18n/he.json`; logical CSS
  properties only (lint check: grep for `left|right` in CSS in tests/CI).
- Mixed content: job title/company/description rendered with `dir="auto"`; tech tags
  and URLs in `<bdi>`; numbers formatted with `Intl.NumberFormat('he-IL')`.
- Dates: `Intl.RelativeTimeFormat('he-IL', {numeric:'auto'})` → "לפני 3 ימים".
- Directional icons (arrows/chevrons) flipped via `[dir=rtl] .icon-dir { transform: scaleX(-1) }`.
- Screens: Upload (dropzone + loading) → Profile editor (tag editors, seniority select,
  location, scope, work mode) → Results (cards sorted by score, source badge, original
  link, reasons, gaps, save / not relevant; filters: source, location, min score, date;
  source-unavailable notices; LinkedIn search links; CSV export).
- CSV: UTF-8 with BOM, Hebrew headers from backend `he.json`.

### 5.7 Privacy & security
- Resume file/text only on local disk + SQLite; only sent to the Claude API.
  Job sources receive only search terms (role titles + location), never resume text.
- Logging filter redacts known sensitive fields; code never logs resume text/profile.
- `DELETE /api/data` ("מחק את כל הנתונים שלי"): deletes upload files, resumes,
  profiles, searches, results, marks; with confirmation dialog in UI.
- Generic Hebrew error responses `{code, message}`; stack traces only in server logs.
- CORS limited to the frontend origin; server binds to 127.0.0.1 by default.

## 6. Environment variables (`.env.example`)
`ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` (example value `claude-opus-5-5`), `ANTHROPIC_EFFORT`,
`ANTHROPIC_FALLBACKS` (server-side refusal fallback; `default` or empty),
`DATABASE_URL` (default `sqlite:///./data/app.db`), `UPLOAD_DIR`, `MAX_UPLOAD_MB=5`,
`CACHE_TTL_HOURS=6`, `MAX_JOB_AGE_DAYS=30`, `TOP_N_DEEP_RANK=30`, `RANK_BATCH_SIZE=10`,
`HTTP_USER_AGENT_CONTACT`, per-source keys (e.g. `RAPIDAPI_KEY`, `ADZUNA_APP_ID`,
`ADZUNA_APP_KEY`), `FRONTEND_ORIGIN`.

## 7. Build phases (stop + test summary after each)

1. **Skeleton** — repo layout, Makefile, docker-compose, settings, `.env.example`,
   `.gitignore`, FastAPI health route, Vite app shell with RTL + Heebo + `he.json`,
   frontend RTL render test, pytest smoke test.
2. **Upload & extraction** — validation, storage, PDF/DOCX extraction, Hebrew order fix,
   fixture generator (Hebrew PDF, English DOCX, English PDF, "scanned" PDF), tests.
3. **Profile** — Claude client, schema, prompt, endpoint, profile editor screen; tests
   with mocked Claude.
4. **First source end-to-end** — `JobSource` ABC, HTTP base (rate limit/retry/UA),
   JSearch adapter, cache, search endpoint + polling, LinkedIn links;
   mocked adapter tests.
5. **Ranking & results** — Stage A + Stage B, results screen, filters, save /
   not-relevant persistence; tests.
6. **More sources, dedup, caching hardening** — Adzuna adapter (if its country coverage is useful), RSS where available, dedup, staleness
   filter, per-source failure notices; Israeli-boards ToS/robots report.
7. **Polish** — CSV export, delete-all, empty states, error states, README (install,
   env vars, adding a source, limitations).

## 8. Known limitations (expected)
- Scanned PDFs are rejected (no OCR).
- Coverage of Israeli job boards depends on what official APIs/feeds exist.
- Search quality is bounded by API quotas (free tiers are small).
