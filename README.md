# Job Matcher

Upload a resume (PDF/DOCX, Hebrew or English), get a structured profile, search several job
sources, and see jobs ranked by fit with Hebrew explanations. UI is Hebrew, RTL.

> Work in progress — built phase by phase per [PLAN.md](PLAN.md). Full documentation
> (environment variables, adding a job source, limitations) lands in Phase 7.

## Quick start

Requirements: Python 3.11+, [uv](https://docs.astral.sh/uv/), Node 20+.

```bash
make install   # creates .env from .env.example on first run
make dev       # API http://127.0.0.1:8000, UI http://127.0.0.1:5173
```

Or with Docker only:

```bash
make up        # UI on http://localhost:8080
```

## Tests

```bash
make test
make lint
```
