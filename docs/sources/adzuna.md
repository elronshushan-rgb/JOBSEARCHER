# Adzuna — source review

Reviewed 2026-11-26 from https://developer.adzuna.com/overview, /docs/search,
/docs/terms_of_service and the OpenAPI spec loaded by the interactive docs
(https://developer.adzuna.com/swagger/spec/test2.json).

## Access
`GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` with `app_id` and `app_key`
as query parameters (free key on sign-up). Useful parameters: `what`, `where`, `distance`,
`max_days_old`, `full_time`, `part_time`, `results_per_page`, `sort_by`. Results include
`title, company.display_name, location.display_name, description` (a snippet only),
`redirect_url, created, salary_min, salary_max, contract_time`.

## Coverage — Israel is NOT supported
The spec's `country` enum is: `gb, us, at, au, be, br, ca, ch, de, es, fr, in, it, mx, nl,
nz, pl, sg, za`. So Adzuna is only relevant for jobs abroad or remote roles at foreign
employers.

## Terms (relevant points)
- Permitted: "Personal job search" and "Publishing Adzuna ad listings".
- Every displayed Adzuna listing must be labelled "Adzuna" (≥116×23 px), hyperlinked to the
  relevant Adzuna domain.
- Commercial organisations: 14-day trial, then a licence is required. Free tier is "for
  evaluating the API".

## Status
**Skipped** by the owner's decision (2026-11-26): no Israel coverage.
