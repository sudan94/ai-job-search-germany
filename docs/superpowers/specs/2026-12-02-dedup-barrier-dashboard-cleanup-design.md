# Duplicates fix, German-barrier dashboard, and UI cleanup

Date: 2026-12-02
Status: draft for approval

Three related changes to the personal job portal (FastAPI + SQLite backend,
React + MUI frontend). They can ship in the order below; each stands alone.

Items marked **(my call)** were decided by Claude while writing this up. The
owner did not choose them and can overturn them.

---

## 1. Duplicate jobs keep coming back

### Why

Jobs the owner ignored or deleted show up again on the next fetch, mostly from
JSearch (LinkedIn, StepStone, Indeed …). Sometimes it is a real repost. Either
way the owner has already decided about that job and doesn't want to see it again.

### What is wrong today

Checked against the live database on 2026-12-02 (read-only). It holds 995
jobs: 543 Bundesagentur, 366 Arbeitnow, 49 JSearch, 37 Greenhouse/Ashby.
The statuses are 847 system_rejected, 107 ignored, 35 applied, 6 rejected,
0 interested.

- **The Docker container runs old code (main cause).** The backend image was
  built on 2026-09-29, before the fingerprint commit (`7b33a42`). Its
  database has no `job.fingerprint` column, so cross-run dedup has never run
  in production. 134 groups of jobs share an identical title and company,
  and the committed fingerprint would already catch them. Most come from the
  Bundesagentur, which reissues ids for the same posting (e.g. "Fullstack
  Software Developer · FERCHAU · Lübeck" exists three times with three ids).
  An ignored job coming back as a new row is this case: "Testing Engineer ·
  Neuverge Tron" was ignored on 09-29 and stored again on 11-19.
- **Delete (confirmed):** `DELETE /api/jobs/{id}` removes the `job` row. That row
  holds the only record of the posting's `external_id` and `fingerprint`, so
  `store_new_jobs` (`backend/app/pipeline/dedup.py`) treats the next fetch of the
  same posting as new.
- **Small variations (confirmed, about 18 groups):** even with the
  fingerprint running, some copies differ slightly:
  - company case or suffix: "Green IT Das Systemhaus GmbH" / "GREEN IT Das
    Systemhaus GmbH" / "GREEN IT Das Systemhaus"
  - title junk: a trailing "." or " 1 1", or the company name prefixed to the
    title ("NTT DATA Deutschland SE: Forward Deployed Engineer …")
- **Look-alikes that are *different* jobs (must stay separate):**
  - "Security Engineer (ITSec)" and "(SOC)" at HelloFresh
  - "Backend Engineer - Payments" and "- Engagement" at N26
  - "PTA GmbH" in München and in Berlin

  So brackets and " - …" tails can't be stripped wholesale.

### What to build

0. **Rebuild and redeploy the backend container** so the fingerprint dedup and
   everything below actually run. Add a short note to the README on
   rebuilding (`docker compose up -d --build`). On first start, the existing
   startup steps add the column and backfill it.
1. **Deleting a job leaves a flag.** Deleting a single job records its
   `external_id` and `fingerprint` in a new small table (for example
   `dismissed_job`: `external_id`, `fingerprint`, `title`, `company`,
   `dismissed_at`). `store_new_jobs` treats a match on either key as already
   seen and doesn't import it. The flag doesn't expire.
   - **(my call)** Only the single-job delete leaves a flag. "Delete all jobs"
     and "delete run (with its jobs)" are reset tools and don't leave flags, so
     the owner can still start over.
2. **Looser fingerprint.** Normalise harder before hashing:
   - Company: drop legal-form suffixes (GmbH, mbH, AG, SE, KG, KGaA, Co., UG,
     e.V., Inc, Ltd, LLC, B.V., …) and "& Co".
   - Company: case-insensitive. This already holds through `canonical`. Keep
     it.
   - Title: drop gender tags (existing `_TITLE_NOISE`, plus variants seen in
     the data such as "m/w/div.", "w/m/x", "m,f,x", "all genders"), a leading
     "<company name>:" prefix, trailing punctuation and stray trailing
     number tokens ("… 1 1"), and a trailing tail **only when it is a known
     city or remote marker** (" - Berlin", " in München", "| Remote",
     "(remote)").
   - **Don't** strip other bracketed text or other " - …" tails. They often
     name the team or specialisation and tell different jobs apart (see the
     look-alikes above).
   - Exact rules are up to the builder. Add unit tests that use real JSearch
     variants as fixtures.
   - **(my call) City guard:** stripping location tails mustn't merge
     different jobs. Add the normalised city to the key: the first known city
     found in `location` or the stripped title tail, using the same city table
     as the dashboard, or empty if none is found. "Software Engineer at SAP,
     Berlin" and "…, München" stay separate jobs. "Berlin" and "Berlin,
     Berlin, Germany" match.
3. **Re-fingerprint existing rows** once at startup, with the new rules (a new
   `_DATA_MIGRATIONS`-style step that re-runs the backfill for all rows, not
   only NULL ones).
4. **Existing duplicates (my call):** in the same one-off step, group existing
   jobs by the new fingerprint. In each group, keep one row, preferring a
   decided status (applied > rejected > ignored > anything else, then
   oldest). Delete the other copies that have an automatic status (`new`,
   `system_rejected`). Never delete a row the owner set to applied, rejected
   or ignored. If a group has several decided rows, all of them stay. If the
   kept row has no analysis and a deleted copy does, keep the copy with the
   analysis instead. Log how many rows were removed.
5. **Reposts stay hidden.** A posting that matches an ignored, applied,
   rejected or deleted job by id or fingerprint is not imported again, even
   if the company really reposted it. This is the owner's decision.

### Done when

- Deleting a job and then running a fetch that returns it imports nothing.
- Use the real pairs listed above as test fixtures. The variant pairs
  (GREEN IT, NTT DATA, Bertrandt trailing ".", FERCHAU) produce the same
  fingerprint. The look-alikes (HelloFresh ITSec/SOC, N26 teams, PTA
  München/Berlin) don't.
- Existing duplicate groups collapse to one row after startup, and no
  user-decided row is lost.

---

## 2. German-barrier dashboard (new first page)

### Why

The owner wants to show, from their own pipeline data, how unfriendly the
German tech job market is to people who don't speak German. It's for the
owner first, and they may screenshot it for LinkedIn later. So it has to look
clean, and the numbers have to be easy to check: a skeptical reader should
see how many jobs there were, where they came from, over what period, and how
German was detected.

### Layout (owner chose option A from the mockups)

Top to bottom, on one screen at desktop width:

1. **Small caption:** "German language barrier · <first fetch date> – <last
   fetch date>".
2. **Headline:** "**NN%** of jobs in my search require fluent German", with
   the percentage in the German-required colour.
3. **Count tiles:** jobs analysed · German required · English OK · Unknown.
4. **Two columns:**
   - Left: **map of Germany** with **one dot per job**, clustered around its
     city (a small spiral or jitter so dots don't sit on top of each other).
     Legend below it.
   - Right: **"By city"** stacked bars for the top ~8 cities (German / English
     / unknown share, with the % German required), then **"What the postings
     say"**: 2–4 real evidence quotes from `job_analysis.language_evidence`
     of German-required jobs.
5. **Footer source line:** "Source: N postings from <sources/publishers>,
   <date range>. Only roles matching my title filter. German requirement
   detected from the posting text (phrase rules + AI review)."

Colours: orange = German required, blue = English OK, grey = unknown.
**(my call)** These are colour-blind safe. Red and green are not.

### Which jobs count, and how they are coloured

- **Population:** every stored job, whatever its status, deleted ones
  excluded. Jobs the title filter or Germany filter dropped are never stored,
  so the claim is about jobs in the owner's search, not the whole market.
  The footer says so.
- **German required:** `job_analysis.german_required` is true.
- **English OK:** the language was decided (`working_language` is set and not
  `unknown`) and `german_required` is false.
- **Low-confidence guesses count as Unknown.** When no model is available,
  `language.judge` falls back to guessing from the description's language,
  with confidence around 0.3 and evidence like "judged from detected
  description language only". Those are not real verdicts. Treat any
  verdict with `language_confidence < 0.5` as Unknown, and never use its
  evidence as a quote. (This follows from the owner's requirement that the
  numbers be honest.)
- **Unknown (grey):** anything else, including no analysis row. This is mostly
  jobs dropped by the CV-similarity floor, because only the phrase rules ever
  saw them. The owner explicitly wants these shown as grey.
- **Headline % (my call):** German required ÷ (German required + English OK),
  that is, the share among jobs where the language was decided. The Unknown
  tile sits right next to it so nothing is hidden.

### Where the dots go

- **(my call)** No outside map or geocoding service. Ship a static, simplified
  Germany outline (for example Natural Earth, which is public domain) as an
  SVG or GeoJSON asset, and a built-in table of German city coordinates. The
  `GERMAN_PLACES` list in `backend/app/pipeline/geo.py` is a good starting
  set, with spelling variants mapped to one city.
- Match `job.location` against that table, picking the first city found.
- Jobs with no matchable city (just "Germany", "Deutschland", "Remote",
  "bundesweit", or a state name) aren't put on the map. They appear as a
  count next to the map ("N jobs without a city: remote or nationwide").
  **(my call)** Federal-state-only locations also go into this count instead
  of being placed at the state's centre.

### Backend

A new read-only endpoint (e.g. `GET /api/stats/language-barrier`) returns the
counts, the per-city breakdown with coordinates, the no-city count, a few
evidence quotes, the date range (min/max `first_seen`), and the sources and
publishers involved. Individual dots can be generated client-side from the
per-city counts. The API doesn't need to return every job.

### Frontend

- New `/dashboard` route. `/` and unknown routes redirect there. The Dashboard
  becomes the first tab.
- Plain SVG for the map and bars. No chart or map library is needed.
- **(my call)** The time range covers all data ever fetched. No date filter in
  this version.

---

## 3. Cleanup: user-friendly, no clutter

### Why

The owner finds the app cluttered. They never use follow-ups, the tracker
only matters for jobs they applied to or that were rejected, and many screens
have long explanatory text ("AI slop") that gets in the way. Their only style
direction: **make it user friendly**. No particular look to copy.

### Navigation

Dashboard · Jobs · Tracker · Runs · CV · Settings. The app opens on Dashboard.

### Remove follow-ups and contact

- Remove the follow-up date picker and quick buttons, the "follow-up due" note,
  and the Contact field from `JobDrawer`.
- Remove the "follow-ups due" banner and filter checkbox, and the follow-up
  bell icon, from `JobsPage`.
- Remove the follow-up chip and due-highlighting from `TrackerPage` cards.
- Backend: drop `follow_up_due` from the jobs list query and `follow_ups_due`
  from stats. Stop accepting `follow_up_date` and `contact` in the update
  payload.
- **(my call)** Keep the DB columns (`follow_up_date`, `contact`). SQLite
  can't drop them cheaply, as with the existing legacy cover-letter columns.
  Mark them legacy in `models.py`.

### Tracker: Applied and Rejected only

- Two columns: Applied, Rejected. Drag and drop between them stays.
- Remove the `interested` status from the whole app: the `JobStatus`
  constants, frontend `Status` type, labels, theme colours, the Jobs page
  default filter (`["new", "interested"]` → `["new"]`), status menus and
  buttons, and the backend queries that include it (`routers/jobs.py`,
  `routers/runs.py`).
- The live database has no `interested` jobs (checked). The owner said to
  just remove the status. As a safety net only, a one-off migration deletes
  any `interested` rows still present when it runs.

### Remove the wordy text

- Cut intro paragraphs and per-column hints (e.g. the Tracker intro and
  "Worth applying to / Sent, waiting to hear back").
- In Settings, shorten `helperText` to a few words, or remove it where the
  label already says enough. Keep a short hint only where a setting would
  be confusing without it, such as the similarity floor, the matches-per-run
  target or the JSearch request budget. Keep all settings and sections, just
  shorter.
- Same pass over the Jobs page, the job drawer, Runs, CV and confirm dialogs.
  Replace multi-sentence explanations with short, plain labels.

### Making it user friendly (left to the builder, within these bounds)

- Stay on MUI. No new design system.
- Aim for a consistent, calm look: one spacing scale, one card style, clear
  page titles, useful empty states ("No applications yet"), main actions
  easy to find.
- Must not lose any feature not listed for removal above.

---

## Non-goals

- No new data sources, no change to scoring or language detection logic.
- No map service or tiles, no geocoding API calls.
- No public or shareable version of the dashboard. Screenshots are enough.
- No dark mode, no mobile-specific redesign, beyond keeping layouts usable.

## Anti-goals (would count as failure even if it technically works)

- A deleted or ignored job appearing again.
- The dashboard hiding unknowns or presenting a number it can't back up.
- Losing any job the owner marked applied, rejected or ignored during the
  cleanup migrations.
- Settings becoming harder to understand because helpful hints were cut too
  far.

## Constraints

- SQLite, no Alembic. Use the existing `_ADDED_COLUMNS` and
  `_DATA_MIGRATIONS` pattern in `backend/app/db.py`.
- Runs in Docker (`docker-compose.yml`). The real database is in the
  `job-data` volume.
- Backend tests live in `backend/tests` (pytest). Add tests for the
  fingerprint rules, the dismissed-job check, the migrations and the
  barrier-stats endpoint.

## Left to the builder

- Exact normalisation rules and the suffix list.
- Table and endpoint names, response shape.
- Dot layout algorithm, SVG details, city coordinate table.
- Visual polish within the bounds above.
