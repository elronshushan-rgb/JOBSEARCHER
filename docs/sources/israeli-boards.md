# Israeli job boards — source review (AllJobs, Drushim, JobMaster)

Reviewed 2026-11-26. Goal: find an **official API or feed**. If scraping were the only
option, nothing is implemented and the findings are reported for a decision.

## Summary

| Board | Official API / feed | robots.txt | Terms of use | Verdict |
|---|---|---|---|---|
| AllJobs (alljobs.co.il) | None found | Disallows a few paths (`/home3.aspx`, `/LandingPages/`, `/auth/login` …); allows the rest | Not readable: every automated request (homepage and terms page) received a **Radware bot-protection page** instead of content | Not implemented |
| Drushim (drushim.co.il) | None public | Allows `/`, but **disallows** `/api/jobs/search*?*area=`, `/api/jobs/job*?*jobcode=`, `/api/company/profile/*` | "תקנון האתר" (`/article/2/`): use is for **personal, non-commercial purposes only**, and it is explicitly forbidden "ללקט ממנו מידע באמצעות תוכנות אוטומטיות או כל יישום דומה" (to collect information from it with automated software or similar) | Not implemented — prohibited |
| JobMaster (jobmaster.co.il) | None public | Allows `/` but **disallows `/api/`** for all agents | "תנאי שימוש" (`/code/all/takanon.asp`) §10: all rights in the site's content and its presentation belong to JobMaster; it is forbidden to copy, distribute, modify or publicly display any of it without prior written consent | Not implemented — prohibited without written consent |

No RSS/Atom feeds were advertised on the Drushim or JobMaster homepages.

## What this means
- The only way to pull listings from these boards would be scraping. Drushim's terms forbid
  automated collection outright, JobMaster's forbid copying without written consent, and
  AllJobs actively blocks automated clients. **No adapter was written.**
- Some of their postings can still reach the app legitimately through **JSearch** (Google
  for Jobs aggregation via an official API): the job card then shows e.g.
  "מקור: JSearch, דרך AllJobs".

## Options for the owner to decide
1. Leave them out (current state).
2. Add **search links** (like LinkedIn): the app builds a ready search URL that the user
   opens in their own browser. No fetching or storing of their content. This needs each
   site's public search-URL format, which would be checked manually first.
3. Contact the boards for a partner/API agreement (JobMaster's terms allow use with written
   consent).
