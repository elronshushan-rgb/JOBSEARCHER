# JSearch — source review

Reviewed 2026-11-26 from the official pages:
- Product page and pricing: https://www.openwebninja.com/api/jsearch
- OpenAPI spec (loaded by the docs page): https://openwebninja.s3.us-east-1.amazonaws.com/portal/openapi/jsearch.yaml
- RapidAPI listing: https://rapidapi.com/letscrape-6bRBa3QguO5/api/jsearch
- Terms: https://www.openwebninja.com/terms

## What it is
A paid API by OpenWeb Ninja that returns job postings from Google for Jobs and the open web
(LinkedIn, Indeed, Glassdoor and others). It is an official API, not scraping on our side.

## Access
| Route | Base URL | Auth headers |
|---|---|---|
| Direct (preferred) | `https://api.openwebninja.com/jsearch` | `x-api-key` |
| RapidAPI | `https://jsearch.p.rapidapi.com` | `X-RapidAPI-Key`, `X-RapidAPI-Host: jsearch.p.rapidapi.com` |

Both routes serve identical endpoints, parameters and response shapes (per the product
FAQ); the direct route avoids RapidAPI data-transfer limits.

## Endpoint used: `GET /search-v2`
`query` (required; should contain the location), `country` (ISO 3166-1 alpha-2, default `us`,
must be set for non-US jobs), `language` (ISO 639; empty = country's primary language),
`date_posted` (`all|today|3days|week|month`), `work_from_home` (bool),
`employment_types` (`FULLTIME,CONTRACTOR,PARTTIME,INTERN`), `num_pages` (1–20; **each page
of up to 10 results costs one request credit**), `cursor`, `job_requirements`, `radius`,
`exclude_job_publishers`, `fields`.

Response: `{status, request_id, parameters, data: {jobs: [...], cursor}}`. Job fields used:
`job_id, job_title, employer_name, job_publisher, job_apply_link, job_google_link,
job_description, job_is_remote, job_posted_at_datetime_utc, job_posted_at_timestamp,
job_location, job_city, job_state, job_country, job_salary_string, job_min_salary,
job_max_salary, job_salary_period, job_employment_type`.

## Quotas (pricing page)
Free: 200 requests/month (hard limit), 1000 requests/hour. Paid plans from $25/month.
Our config uses `max_calls_per_search: 4` and `num_pages: 1` → 4 credits per uncached
search (~50 searches/month on the free tier). Results are cached for `CACHE_TTL_HOURS`.

## Terms (relevant points)
- Section 2 grants a license to use, reproduce and commercially exploit "API Data" in your
  own products, including storage; not as a standalone data/API product replicating the service.
- The user is responsible for complying with laws and the original sources' terms when
  storing/redistributing API Data. This app only stores results locally for one user and
  links to the original postings.
- Automated access must go through the official API (which this adapter does).

## Open questions (need a real key to verify)
- `country=il` is accepted as an ISO code, but the docs do not explicitly list Israel.
- Whether English-language postings in Israel need `language=en` (configurable in
  `config/sources.yaml`).
