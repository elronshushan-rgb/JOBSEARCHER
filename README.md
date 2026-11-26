# Job Matcher

Upload a resume (PDF or DOCX, Hebrew or English) and get a ranked list of matching jobs,
each with a Hebrew explanation of why it fits and which skills are missing.

- **Hebrew, right-to-left UI** throughout; all generated text (profile summary, match
  reasons, gaps) is in Hebrew. Job titles, companies and descriptions stay in their
  original language.
- **Structured profile** extracted from the resume by Claude, editable before searching.
- **Multiple sources** searched concurrently, with caching, deduplication and per-source
  failure notices.
- **Two-stage ranking**: a free local filter, then Claude scores the top jobs.
- **Local and private**: single user, data stored only on this machine, one-click deletion.

---

## Quick start

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+ (or only Docker).

```bash
make install
```

`make install` creates `.env` from `.env.example` on first run. Edit `.env` and set at least
`ANTHROPIC_API_KEY` and one JSearch key (see below), then:

```bash
make dev
```

The UI runs on http://127.0.0.1:5173 and the API on http://127.0.0.1:8000
(API docs at http://127.0.0.1:8000/api/docs).

With Docker only:

```bash
make up
```

The UI is then on http://localhost:8080 (bound to localhost only). Data is kept in `./data`.

Other commands:

| Command | What it does |
|---|---|
| `make test` | Backend (pytest) and frontend (Vitest) tests — no network calls |
| `make lint` | ruff + mypy (strict) + TypeScript type check |
| `make clean-data` | Delete the local database and uploaded resumes |
| `make down` | Stop the Docker containers |

## How it works

1. **Upload** — the file type is checked by content (magic bytes), not by extension; max
   5 MB; saved under a random name with owner-only permissions. Text is extracted with
   pdfplumber / python-docx. Hebrew that PDFs store in visual (reversed) order is detected
   and restored to reading order.
2. **Profile** — Claude turns the text into a validated profile (3–5 roles in Hebrew and
   English, seniority, years, skills, domains, education, languages, location). You can edit
   roles, skills, locations, work mode (remote / hybrid / on-site) and job scope.
3. **Search** — every enabled source is queried concurrently with the profile's role titles
   and your locations. Results are cached, duplicates across sites are merged, and postings
   older than 30 days or contradicting your preferences are removed.
4. **Ranking**
   - *Stage A* (local, free): `0.45·skill overlap + 0.35·title match + 0.20·seniority fit`;
     the top 30 are kept. Weights and their rationale are in
     `backend/app/pipeline/prefilter.py`.
   - *Stage B* (Claude): the shortlist is sent in batches of 10 with the profile. Each job
     gets a 0–100 score, 2–3 reasons, missing skills, and an "unsuitable" flag. The rubric is
     in `backend/app/llm/prompts/ranking_system.md`.
   - If Claude is unavailable, results are still shown, ordered by Stage A, with a notice.
5. **Results** — sorted by score, with filters (source, location, minimum score, posting
   date), "saved" / "not relevant" marks that persist across searches, and CSV export.
6. **Search links** — for sites that must not be fetched automatically (LinkedIn, JobMaster,
   Drushim) the app builds ready-made search links that open in your browser.

## Environment variables

All variables live in `.env` (git-ignored). `.env.example` lists them with comments.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `ANTHROPIC_API_KEY` | for profile and ranking | — | Claude API key. Without it, upload and search still work, but no profile can be generated and results are unranked |
| `ANTHROPIC_MODEL` | for profile and ranking | — | Claude model id, read only from here (e.g. `claude-opus-5-5`) |
| `ANTHROPIC_EFFORT` | no | model default | Reasoning effort: `low`, `medium`, `high`, `xhigh`, `max` |
| `ANTHROPIC_FALLBACKS` | no | empty | `default` lets the API retry a refused request on a fallback model. Leave empty for Haiku or for Bedrock / Vertex / Foundry |
| `JSEARCH_API_KEY` | one of these two | — | JSearch key from OpenWeb Ninja (direct route; preferred) |
| `RAPIDAPI_KEY` | one of these two | — | JSearch key via RapidAPI |
| `DATABASE_URL` | no | `sqlite:///./data/app.db` | SQLAlchemy URL; relative SQLite paths are resolved from the repo root |
| `UPLOAD_DIR` | no | `./data/uploads` | Where resume files are stored |
| `MAX_UPLOAD_MB` | no | `5` | Upload size limit |
| `CACHE_TTL_HOURS` | no | `6` | How long source results are cached |
| `MAX_JOB_AGE_DAYS` | no | `30` | Postings older than this are dropped |
| `TOP_N_DEEP_RANK` | no | `30` | How many jobs Stage A passes to Claude |
| `RANK_BATCH_SIZE` | no | `10` | Jobs per Claude ranking request |
| `HTTP_USER_AGENT_CONTACT` | no | empty | Contact URL or email added to the User-Agent sent to job sources |
| `FRONTEND_ORIGIN` | no | `http://localhost:5173` | Allowed CORS origin |
| `LOG_LEVEL` | no | `INFO` | Backend log level |

## Job sources

Sources are configured in `backend/config/sources.yaml`:

```yaml
sources:
  jsearch:
    enabled: true
    requests_per_minute: 15      # HTTP keys: timeout_seconds, max_retries, requests_per_minute
    max_calls_per_search: 4      # any other key is passed to the adapter as an option
    country: il
    language: ""

search_links:                    # sites we never fetch from; links only
  linkedin: true
  jobmaster: true
  drushim: true
```

Each source was reviewed before implementation; the notes (endpoints, quotas, terms) are in
[`docs/sources/`](docs/sources/):

| Source | Status | Notes |
|---|---|---|
| JSearch (Google for Jobs) | **Adapter** | Official API. Free tier: 200 requests/month; each uncached search uses up to 4 |
| LinkedIn | Search links | Scraping is prohibited by its terms |
| JobMaster, Drushim | Search links | No official API or feed; terms prohibit automated collection or copying |
| AllJobs | Not included | No API found; bot protection blocked verifying even its search-link format |
| Adzuna | Skipped | Official API, but does not cover Israel |

### Adding a new job source

Only add sources that offer an official API or feed and whose terms allow this use. Review
them first and record your findings in `docs/sources/<name>.md`.

1. Create `backend/app/sources/<name>.py`:

   ```python
   from typing import Any, ClassVar

   from app.settings import Settings
   from app.sources.base import Job, JobSource, QueryLanguage, SearchFilters, SourceError, SourceNotConfigured
   from app.sources.http import SourceHttpClient, SourceHttpConfig
   from app.sources.registry import register_source


   class ExampleSource(JobSource):
       name: ClassVar[str] = "example"
       display_name: ClassVar[str] = "Example"            # brand name shown in the UI
       query_languages: ClassVar[frozenset[QueryLanguage]] = frozenset({"en"})

       def __init__(self, settings: Settings, http_config: SourceHttpConfig, options: dict[str, Any]) -> None:
           self.api_key = settings.example_api_key            # add the field to app/settings.py
           self.http = SourceHttpClient(self.name, settings.user_agent, http_config)

       async def search(self, query: str, location: str | None, filters: SearchFilters) -> list[Job]:
           if not self.api_key:
               raise SourceNotConfigured("EXAMPLE_API_KEY is not set")
           data = await self.http.get_json("https://api.example.com/jobs",
                                           params={"q": query, "where": location or "Israel"},
                                           headers={"Authorization": f"Bearer {self.api_key}"})
           if not isinstance(data, dict):
               raise SourceError("example: unexpected response")
           return [Job(title=i["title"], company=i["company"], location=i.get("city", ""),
                       description=i.get("text", ""), url=i["url"], source=self.name)
                   for i in data.get("results", []) if i.get("title") and i.get("url")]

       async def aclose(self) -> None:
           await self.http.aclose()


   @register_source("example")
   def _factory(settings: Settings, http_config: SourceHttpConfig, options: dict[str, Any]) -> JobSource:
       return ExampleSource(settings, http_config, options)
   ```

2. Always use `SourceHttpClient`. It applies the timeout, rate limit, retries with
   exponential backoff (honouring `Retry-After`) and the identifying User-Agent. Raise
   `SourceError` for failures and `SourceNotConfigured` for missing keys: the search
   continues with the other sources and the UI shows a Hebrew notice.
3. Add `example: {enabled: true}` under `sources:` in `config/sources.yaml`, and the key to
   `.env.example`.
4. Add `backend/tests/test_source_example.py` that uses `respx` to mock HTTP (see
   `tests/test_source_jsearch.py`). Tests must never make real network calls.

## Privacy and security

- Resume files and text stay on this machine (SQLite plus the upload folder). The resume
  text is sent only to the Claude API. Job sources receive only role titles and locations.
- Resume content is never logged. Library loggers that emit document content (pdfminer
  etc.) are pinned to WARNING, and overly long log messages are truncated.
- **"מחיקת כל הנתונים"** (delete all data) removes the uploaded files, then drops and
  recreates every table and runs `VACUUM`, so nothing remains in the database file.
- Uploads: content-based type check, size limit enforced while streaming, zip-bomb guard
  for DOCX, random filenames, owner-only file permissions.
- Postings are treated as untrusted. In prompts they are wrapped as data and escaped. In CSV
  export, cells that start with `= + - @` are prefixed to prevent spreadsheet formula
  injection.
- Errors shown to the user are Hebrew messages with a code. Stack traces go to the server
  log only. Docker binds the UI to localhost.

## Development

```
backend/   FastAPI app (app/), tests (tests/), source config (config/sources.yaml)
  app/api/        HTTP endpoints          app/llm/       Claude client, prompts, ranking
  app/resume/     validation, extraction  app/pipeline/  search, cache, dedup, filters, Stage A
  app/sources/    adapters, HTTP layer, search links   app/i18n/he.json  server messages
frontend/  React + Vite + TypeScript (strict); all UI strings in src/i18n/he.json
docs/sources/  source reviews (API docs, quotas, terms, robots.txt)
```

- UI text: add strings to `frontend/src/i18n/he.json` and use `t('key')`. Tests check that
  every string contains Hebrew, starts with a Hebrew letter, and that CSS uses only logical
  properties (no left/right). Wrap mixed-direction values in `<bdi>` or `dir="auto"`.
- Test fixtures: `backend/tests/fixtures/` holds fictional resumes, regenerated with
  `.venv/bin/python -m tests.fixtures.generate_resumes` from `backend/`.

## Known limitations

- **Scanned PDFs** (images without a text layer) are rejected with a Hebrew message; there
  is no OCR.
- **Hebrew PDF repair**: on a line where two English or number runs sit next to each other
  (e.g. `050-… | name@example.com`), their order may come back swapped. All text is kept.
- **JSearch and Israel**: `country=il` is accepted by the API, but Israel is not explicitly
  listed in its docs, and it has not yet been tested with a real key. If results are thin,
  try `language: en` in `sources.yaml`.
- **JSearch quota**: the free tier allows 200 requests per month (about 50 uncached searches).
- **Israeli job boards** are only available as search links (see `docs/sources/`).
  Drushim links are keyword-only, and AllJobs has none.
- **No database migrations**: if an update changes the schema, the app says so in Hebrew,
  and "delete all data" (or `make clean-data`) resets it.
- **Single user, no login**: intended to run locally on your own machine.
- Seniority in Stage A is inferred from title keywords only. Claude's ranking corrects this
  for the top 30.
