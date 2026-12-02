# Dedup Fix, German-Barrier Dashboard & UI Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stop handled jobs from reappearing, add a German-language-barrier dashboard (with a map of Germany) as the app's first page, and strip follow-ups, the Interested status, and wordy UI text.

**Architecture:** Backend (FastAPI + SQLAlchemy + SQLite) gets a stricter-but-safer fingerprint that includes the city, a `dismissed_job` table written on single-job delete, one-off Python data migrations run at startup, and a read-only `/api/stats/language-barrier` endpoint. The frontend (React + MUI, no chart/map libs) gets a `/dashboard` page drawn in plain SVG, and a cleanup pass over existing pages.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, pytest · React 18, TypeScript, MUI 6, Vite.

**Spec:** `docs/superpowers/specs/2026-12-02-dedup-barrier-dashboard-cleanup-design.md`

## Global Constraints

- SQLite, no Alembic. Schema additions go through `create_all` (new tables) or `_ADDED_COLUMNS`; one-off data changes run once each and are recorded in `schema_migration` (`backend/app/db.py`).
- Never delete or change a row whose status is `applied`, `rejected` or `ignored` in any migration.
- Only single-job delete (`DELETE /api/jobs/{id}`) writes a dismissed flag. `DELETE /api/jobs?confirm=true` and run deletes do not.
- Dashboard colours: German required `#E0662F` (orange), English OK `#2F6FD6` (blue), Unknown `#A3A3A3` (grey).
- A language verdict with `language_confidence < 0.5` counts as Unknown, and its evidence is never shown as a quote.
- No map service, tiles, geocoding API, or new chart/map npm dependency.
- Keep the DB columns `application.follow_up_date` and `application.contact` (marked legacy). Stop reading and writing them.
- Stay on MUI. Remove no feature the spec doesn't list for removal.
- Backend tests: `cd backend && python -m pytest`. Frontend check: `cd frontend && npm run typecheck && npm run build`.

## Review Focus

1. **Messy real location strings.** `"Köln     •  über LinkedIn"`, `"Munich (DEU)"`, `"Augsburg, Bayern, BAYERN"`, `"Ludwigshafen am Rhein, RHEINLAND_PFALZ"`, `"Berlin, Barcelona"`, `"Frankfurt am Main"` must resolve to the right city. `"Deutschland"`, `"Remote"`, `"BAYERN"` resolve to none. Test in Task 1.
2. **Jobs with no analysis row, or `working_language` NULL,** must count as Unknown, not crash the endpoint or count as English. Test in Task 5.
3. **Empty database.** The barrier endpoint returns zeros and null dates. The dashboard shows "—" instead of `NaN%`. Test in Task 5, manual check in Task 6.
4. **Migrations run twice / on a fresh DB.** The second startup changes nothing and a fresh DB doesn't error. Test in Task 3.
5. **A deleted job reissued under a new source id with a variant title** (e.g. trailing ".") must not come back. Test in Task 2.

---

## File Structure

Backend
- `backend/app/pipeline/cities.py` (new): German city table with coordinates and `city_of()`. Shared by fingerprinting and the dashboard.
- `backend/app/pipeline/normalize.py`: fingerprint v2.
- `backend/app/models.py`: `DismissedJob` model; remove `INTERESTED`; legacy comments.
- `backend/app/pipeline/dedup.py`: consult `dismissed_job`.
- `backend/app/pipeline/cleanup.py` (new): one-off Python migrations (re-fingerprint, collapse duplicates, drop `interested`).
- `backend/app/db.py`: run Python migrations once.
- `backend/app/routers/jobs.py`, `routers/runs.py`, `schemas.py`: delete flag, follow-up/contact/interested removal.
- `backend/app/routers/insights.py` (new) + `schemas.py`: barrier endpoint.
- Tests: `backend/tests/test_fingerprint.py` (new), `test_dismissed.py` (new), `test_cleanup.py` (new), `test_barrier.py` (new). Update `test_api.py` and `test_normalize_dedup.py`.

Frontend
- `frontend/src/dashboard/germanyOutline.ts` (new): outline as `[lon, lat][]`.
- `frontend/src/dashboard/geo.ts` (new): projection and dot layout.
- `frontend/src/dashboard/GermanyMap.tsx`, `CityBars.tsx` (new), `frontend/src/pages/DashboardPage.tsx` (new).
- `frontend/src/App.tsx`, `types.ts`, `api.ts`, `theme.ts`, `dates.ts`, `pages/*`, `components/*`: cleanup.

---

### Task 1: City table and fingerprint v2

**Files:**
- Create: `backend/app/pipeline/cities.py`
- Modify: `backend/app/pipeline/normalize.py`
- Test: `backend/tests/test_fingerprint.py`

**Interfaces:**
- Produces:
  - `cities.CITIES: dict[str, tuple[float, float]]`: display name → `(lat, lon)`. At least every city in `geo.GERMAN_PLACES`, plus Frankfurt am Main, Offenbach am Main, Ludwigshafen am Rhein, Lübeck, Walldorf, Eschborn. One entry per city, German spelling ("München", "Köln", "Nürnberg", "Düsseldorf").
  - `cities.city_of(text: str) -> str | None`: the display name of the first known city mentioned in `text` (matching case-insensitively, aliases such as munich/muenchen/cologne/koeln/nuremberg/frankfurt am main, whole-word), or `None`. States, "Deutschland", "Germany", "Remote", "bundesweit" are not cities.
  - `normalize.fingerprint(title: str, company: str, location: str = "") -> str`: 24-hex sha256 of `clean_title | canonical(company minus legal suffixes) | city-or-empty`.
  - `normalize.content_fingerprint(raw: RawJob) -> str` keeps its name, now passing `raw.location`.

- [ ] **Step 1: Write the failing tests** in `test_fingerprint.py`:

```python
from app.pipeline.cities import city_of
from app.pipeline.normalize import fingerprint

import pytest

@pytest.mark.parametrize("text,city", [
    ("Köln     •  über LinkedIn", "Köln"), ("Munich (DEU)", "München"),
    ("Augsburg, Bayern, BAYERN", "Augsburg"), ("Ludwigshafen am Rhein, RHEINLAND_PFALZ", "Ludwigshafen am Rhein"),
    ("Berlin, Barcelona", "Berlin"), ("Frankfurt am Main", "Frankfurt am Main"),
    ("München, BAYERN", "München"), ("Deutschland", None), ("Remote", None), ("BAYERN", None), ("", None),
])
def test_city_of(text, city):
    assert city_of(text) == city

SAME = [  # (title, company, location) pairs that are one job
    (("AI-Engineer (m/w/d) - Generative AI, LLM & KI-Konzepte", "Green IT Das Systemhaus GmbH", "Dortmund, NORDRHEIN_WESTFALEN"),
     ("AI-Engineer (m/w/d) - Generative AI, LLM & KI-Konzepte", "GREEN IT Das Systemhaus", "Dortmund, NORDRHEIN_WESTFALEN")),
    (("NTT DATA Deutschland SE: Forward Deployed Engineer (w/m/x) - AI & Enterprise Solutions 1 1", "NTT DATA Deutschland SE", "Berlin, BERLIN"),
     ("Forward Deployed Engineer (w/m/x) - AI & Enterprise Solutions", "NTT DATA Deutschland SE", "Berlin")),
    (("Software & DevOps Engineer - AI Automation (m/w/d).", "Bertrandt AG", "München, BAYERN"),
     ("Software & DevOps Engineer - AI Automation (m/w/d)", "Bertrandt AG", "Munich (DEU)")),
    (("Software / AI Engineer", "Interzero", "Köln     •  über LinkedIn"),
     ("Software / AI Engineer (m/w/d)", "Interzero", "Köln, NORDRHEIN_WESTFALEN")),
    (("Data Engineer – Berlin", "Acme GmbH", "Berlin"), ("Data Engineer (all genders)", "Acme", "Berlin, Germany")),
    (("Backend Developer (m/w/div.)", "N.O.C Engineering GmbH", "Offenbach am Main, HESSEN"),
     ("Backend Developer", "N.O.C Engineering GmbH", "Offenbach am Main")),
]
DIFFERENT = [
    (("Security Engineer (ITSec) (m,f,x)", "HelloFresh", "Berlin, Berlin, Germany"),
     ("Security Engineer (SOC) (m,f,x)", "HelloFresh", "Berlin, Berlin, Germany")),
    (("Backend Engineer - Payments", "N26", "Berlin, Barcelona"), ("Backend Engineer - Engagement", "N26", "Berlin, Barcelona")),
    (("AI Engineer / KI-Entwickler – LLM & RAG (m/w/d)", "PTA", "München, BAYERN"),
     ("AI Engineer / KI-Entwickler – LLM & RAG (m/w/d)", "PTA GmbH", "Berlin, BERLIN")),
]

@pytest.mark.parametrize("a,b", SAME)
def test_variants_share_fingerprint(a, b):
    assert fingerprint(*a) == fingerprint(*b)

@pytest.mark.parametrize("a,b", DIFFERENT)
def test_distinct_jobs_keep_distinct_fingerprints(a, b):
    assert fingerprint(*a) != fingerprint(*b)
```

- [ ] **Step 2: Run** `cd backend && python -m pytest tests/test_fingerprint.py -q`. Expected: FAIL (ImportError for `app.pipeline.cities`).

- [ ] **Step 3: Implement `cities.py`** (`CITIES`, an alias map, `city_of`). Normalise the input with `casefold()`, turn `_` into a space, and match longest names first, so "frankfurt am main" beats "frankfurt" and "offenbach am main" beats "offenbach". "Frankfurt" alone maps to "Frankfurt am Main".

- [ ] **Step 4: Implement fingerprint v2** in `normalize.py`. Extend `_TITLE_NOISE` to cover `m/w/div.`, `w/m/x`, `m,f,x`, `m/f/x`, `all genders` (already present), and `d/f/m`. Clean the title in this order: drop gender tags → `canonical` → strip a leading canonical-company prefix (the canonical company with legal suffixes removed, compared as a word prefix) → strip trailing digit-only tokens → if the last ` - `/` – `/` | `/` in ` segment is a known city or `remote`, drop it. Company: `canonical`, then drop whole-word legal suffixes (`gmbh mbh ag se kg kgaa co ug ev e v inc ltd llc bv b v`). City: `city_of(location) or city_of(stripped tail) or ""`. Keep `fingerprint` callable with two args (location defaults to `""`).

- [ ] **Step 5: Run** `python -m pytest -q` (the whole suite). Expected: PASS, including the old `test_normalize_dedup.py`. If an old test asserted the 2-field hash, update its expectation, not the new rule.

- [ ] **Step 6: Commit** `feat(dedup): city-aware fingerprint v2 with real-data fixtures`.

---

### Task 2: Deleting a job leaves a flag

**Files:**
- Modify: `backend/app/models.py`, `backend/app/pipeline/dedup.py`, `backend/app/routers/jobs.py:226-231`
- Test: `backend/tests/test_dismissed.py`

**Interfaces:**
- Consumes: `normalize.fingerprint(title, company, location)` (Task 1).
- Produces: model `DismissedJob` (`__tablename__ = "dismissed_job"`; `id` PK; `external_id: str` (indexed, not unique); `fingerprint: str | None` (indexed); `title: str`; `company: str`; `dismissed_at: datetime`). `store_new_jobs` counts matches against `dismissed_job` (by `external_id` or `fingerprint`) as duplicates.

- [ ] **Step 1: Write the failing tests** (reuse the `raw()` helper pattern from `test_normalize_dedup.py`):

```python
def test_deleted_job_is_not_reimported(client, db):
    store_new_jobs(db, [raw()])
    job = db.query(Job).one()
    assert client.delete(f"/api/jobs/{job.id}").status_code == 204
    assert db.query(DismissedJob).count() == 1
    result = store_new_jobs(db, [raw()])
    assert result.new_jobs == [] and result.duplicates == 1

def test_deleted_job_reissued_with_new_id_and_variant_title_is_not_reimported(client, db):
    store_new_jobs(db, [raw(source_id="a1", title="Software & DevOps Engineer - AI Automation (m/w/d)")])
    job = db.query(Job).one()
    client.delete(f"/api/jobs/{job.id}")
    result = store_new_jobs(db, [raw(source_id="b2", title="Software & DevOps Engineer - AI Automation (m/w/d).")])
    assert result.new_jobs == []

def test_delete_all_leaves_no_flags(client, db):
    store_new_jobs(db, [raw()])
    client.delete("/api/jobs", params={"confirm": True})
    assert db.query(DismissedJob).count() == 0
    assert len(store_new_jobs(db, [raw()]).new_jobs) == 1
```

- [ ] **Step 2: Run** `python -m pytest tests/test_dismissed.py -q`. Expected: FAIL (ImportError `DismissedJob`).

- [ ] **Step 3: Implement.** Add the model. In `delete_job`, add a `DismissedJob` built from the job's `external_id`, `fingerprint` (compute with `fingerprint(job.title, job.company, job.location)` if the column is NULL), `title` and `company` before deleting the job, in the same commit. In `store_new_jobs`, query `DismissedJob` with the same `external_id IN … OR fingerprint IN …` and merge the results into `known_ids` / `known_fingerprints`.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(dedup): deleting a job remembers it so it never comes back`.

---

### Task 3: One-off startup migrations

**Files:**
- Create: `backend/app/pipeline/cleanup.py`
- Modify: `backend/app/db.py` (`_backfill_fingerprints`, `init_db`)
- Test: `backend/tests/test_cleanup.py`

**Interfaces:**
- Consumes: `fingerprint(...)` (Task 1).
- Produces:
  - `cleanup.refingerprint_all(connection) -> int`: recompute `job.fingerprint` for every row.
  - `cleanup.collapse_duplicates(connection) -> int`: number of job rows deleted.
  - `cleanup.drop_interested(connection) -> int`: number of job rows deleted.
  - `db._PY_MIGRATIONS: list[tuple[str, Callable[[Connection], int]]]` with names `"2026-12-fingerprint-v2"`, `"2026-12-collapse-duplicates"`, `"2026-12-drop-interested"`, in that order. Each runs once, is recorded in `schema_migration`, and logs its count. On a fresh DB they are recorded without running (same as `_apply_data_migrations`).
  - `_backfill_fingerprints` calls `fingerprint(title, company, location)`.

Keep-rule for `collapse_duplicates`, per fingerprint group with >1 row:

```
decided = rows with status in (applied, rejected, ignored)  -> always kept
auto    = the rest (new, system_rejected, no application)
if decided: delete every auto row
else: keep one auto row: prefer one that has a job_analysis row, then the oldest first_seen; delete the others
```

- [ ] **Step 1: Write the failing tests.** Seed jobs directly with `db.add(Job(...))` / `Application(...)` / `JobAnalysis(...)`, then call the functions on `engine.begin()` connections:

```python
def test_collapse_keeps_all_decided_and_drops_auto_copies(db): ...
    # group: applied + ignored + new + system_rejected (same fingerprint) -> applied & ignored remain, 2 deleted
def test_collapse_without_decided_keeps_the_analysed_copy(db): ...
    # group: new (no analysis, oldest) + system_rejected (with analysis) -> only the analysed one remains
def test_distinct_jobs_are_not_collapsed(db): ...
    # HelloFresh ITSec vs SOC rows from Task 1 survive
def test_drop_interested_removes_only_interested(db): ...
def test_init_db_twice_is_a_no_op(db):
    from app.db import init_db
    # seed a duplicate pair, delete the three migration names from schema_migration, init_db() -> pair collapsed;
    # seed another pair, init_db() again -> second pair untouched (migrations already recorded)
```

- [ ] **Step 2: Run** `python -m pytest tests/test_cleanup.py -q`. Expected: FAIL (ImportError).

- [ ] **Step 3: Implement** `cleanup.py`, using plain SQL over the connection (FK cascades are on, so deleting `job` removes its analysis, application and events). Then wire `_PY_MIGRATIONS` into `init_db` after `_backfill_fingerprints`.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(db): one-off migrations to re-fingerprint, collapse duplicates and drop interested`.

---

### Task 4: Backend removal of Interested and follow-ups

**Files:**
- Modify: `backend/app/models.py` (`JobStatus`, comments on `follow_up_date`/`contact` → "Legacy: unused since 2026-12"), `backend/app/routers/jobs.py`, `backend/app/routers/runs.py:130-152`, `backend/app/schemas.py` (`ApplicationOut`, `TrackingUpdate`, `StatsOut`), `backend/app/pipeline/run.py:452` docstring
- Test: `backend/tests/test_api.py`

**Interfaces:**
- Produces: `JobStatus.ALL == (NEW, APPLIED, SYSTEM_REJECTED, REJECTED, IGNORED)`. `PATCH /api/jobs/{id}/status` rejects `"interested"` with 422 and ignores `follow_up_date`/`contact` (remove them from `TrackingUpdate`). `/api/jobs` has no `follow_up_due` param and no `follow_up_date` sort. `ApplicationOut` and `StatsOut` drop `follow_up_date`, `contact` and `follow_ups_due`. `end_of_today` is deleted.

- [ ] **Step 1: Update tests.** Delete `test_follow_up_date_is_set_cleared_and_filtered`. In the status-transition tests (`test_api.py:135-185`), replace `interested` with `ignored`. Add:

```python
def test_interested_status_is_rejected(client, db):
    job = seed_job(db, title="X", score=80)
    assert client.patch(f"/api/jobs/{job.id}/status", json={"status": "interested"}).status_code == 422

def test_stats_has_no_follow_ups(client):
    assert "follow_ups_due" not in client.get("/api/stats").json()
```

- [ ] **Step 2: Run** `python -m pytest tests/test_api.py -q`. Expected: the two new tests FAIL.

- [ ] **Step 3: Implement** the removals listed under Interfaces. Search with `grep -rn "INTERESTED\|follow_up\|contact\|end_of_today" backend/app` until only the legacy model columns and the migration remain.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit** `refactor(api): remove interested status, follow-ups and contact`.

---

### Task 5: Language-barrier endpoint

**Files:**
- Create: `backend/app/routers/insights.py`
- Modify: `backend/app/schemas.py`, `backend/app/main.py` (include router)
- Test: `backend/tests/test_barrier.py`

**Interfaces:**
- Consumes: `cities.city_of`, `cities.CITIES` (Task 1).
- Produces: `GET /api/stats/language-barrier` → `BarrierOut`:

```python
class BarrierCity(BaseModel):
    city: str; lat: float; lon: float; german: int; english: int; unknown: int
class BarrierQuote(BaseModel):
    text: str; title: str; company: str
class BarrierSource(BaseModel):
    name: str; count: int          # source label; JSearch rows use raw_json["publisher"] (fallback "JSearch")
class BarrierOut(BaseModel):
    total: int; german: int; english: int; unknown: int
    german_share: float | None    # german / (german + english), None when that is 0
    no_city: int                  # jobs whose location has no known city
    cities: list[BarrierCity]     # sorted by total desc
    quotes: list[BarrierQuote]    # up to 4, distinct text, newest first
    sources: list[BarrierSource]  # sorted by count desc
    first_seen_min: datetime | None; first_seen_max: datetime | None
```

- Also produces `insights.language_class(analysis: JobAnalysis | None) -> Literal["german", "english", "unknown"]`:
  - `german`: `german_required is True` and `language_confidence >= 0.5`. A NULL confidence counts as ≥ 0.5, because heuristic verdicts always set it.
  - `english`: `german_required is False`, `working_language` not in (None, "", "unknown"), and confidence ≥ 0.5.
  - else `unknown`.
- Population: every row in `job`. City: `city_of(job.location)`. Quotes come only from `german` jobs with non-empty `language_evidence`, trimmed to 160 chars.

- [ ] **Step 1: Write the failing tests**:

```python
def test_empty_database(client):
    body = client.get("/api/stats/language-barrier").json()
    assert body["total"] == 0 and body["german_share"] is None and body["cities"] == [] and body["first_seen_min"] is None

def test_classification_and_counts(client, db):
    # seed: Berlin german(conf .95, evidence "Fluent German (C1) is a must"),
    #       Berlin english(working_language "english", conf .9),
    #       München german fallback (conf .3, evidence "judged from detected description language only"),
    #       Köln job with no analysis row,
    #       "Deutschland" german(conf .95, evidence "Verhandlungssichere Deutschkenntnisse")
    body = client.get("/api/stats/language-barrier").json()
    assert (body["total"], body["german"], body["english"], body["unknown"]) == (5, 2, 1, 2)
    assert body["german_share"] == pytest.approx(2 / 3)
    assert body["no_city"] == 1
    berlin = next(c for c in body["cities"] if c["city"] == "Berlin")
    assert (berlin["german"], berlin["english"], berlin["unknown"]) == (1, 1, 0)
    assert {q["text"] for q in body["quotes"]} == {"Fluent German (C1) is a must", "Verhandlungssichere Deutschkenntnisse"}
```

- [ ] **Step 2: Run** `python -m pytest tests/test_barrier.py -q`. Expected: FAIL (404).

- [ ] **Step 3: Implement** the router (`APIRouter(prefix="/api/stats", tags=["insights"])`). Load jobs with `selectinload(Job.analysis)` and aggregate in Python; a few thousand rows is fine. Include the router in `main.py` **before** any catch-all route.

- [ ] **Step 4: Run** `python -m pytest -q`. Expected: PASS.

- [ ] **Step 5: Commit** `feat(api): language-barrier stats endpoint`.

---

### Task 6: Dashboard page and navigation

**Files:**
- Create: `frontend/src/dashboard/germanyOutline.ts`, `frontend/src/dashboard/geo.ts`, `frontend/src/dashboard/GermanyMap.tsx`, `frontend/src/dashboard/CityBars.tsx`, `frontend/src/pages/DashboardPage.tsx`
- Modify: `frontend/src/types.ts` (add `Barrier*` types mirroring Task 5), `frontend/src/api.ts` (`barrier: () => request<Barrier>("/api/stats/language-barrier")`), `frontend/src/App.tsx`

**Interfaces:**
- Consumes: `BarrierOut` JSON (Task 5).
- Produces:
  - `GERMANY_OUTLINE: [number, number][]`, as `[lon, lat]`. Build it once from Natural Earth `ne_50m_admin_0_countries` (public domain, Germany feature), simplified to ≤ 250 points. Note the source in a header comment. If no download is possible, use a hand-traced outline of ≥ 60 points and say so in the comment.
  - `project(lon: number, lat: number): [number, number]`: equirectangular with x scaled by `cos(51°)`, fit to a 300×400 viewBox.
  - `dotPositions(cx: number, cy: number, n: number): [number, number][]`: golden-angle spiral, step `r = 2.2·√(i+1)`, angle `i·2.4`. The dot radius is 2.1.
  - `DashboardPage` at route `/dashboard`.

- [ ] **Step 1: Build the page** to the spec's layout A (spec §2 "Layout"), using these exact strings:
  - caption: `German language barrier · {min date} – {max date}`
  - headline: `{pct}% of jobs in my search require fluent German`. When `german_share` is null, show `—`.
  - tiles: `Jobs analysed`, `German required`, `English OK`, `Unknown`
  - beside the map: `{no_city} jobs without a city (remote or nationwide)`
  - right column: `By city` (top 8 by total, stacked orange/blue/grey bar plus `{pct}%` German of the decided jobs), then `What the postings say`
  - footer: `Source: {total} postings from {sources joined by ", "}, {date range}. Only roles matching my title filter. German requirement detected from the posting text (phrase rules + AI review).`

  The dots are shuffled per city with a seeded order, so the layout is stable between reloads.
- [ ] **Step 2: Navigation.** Tabs become `Dashboard, Jobs, Tracker, Runs, CV, Settings`. Both `/` and `*` redirect to `/dashboard`.
- [ ] **Step 3: Verify** `cd frontend && npm run typecheck && npm run build`. Expected: both succeed with no errors.
- [ ] **Step 4: Manual check.** Run backend + `npm run dev`. Check that the dashboard renders with data, that an empty DB shows `—` and no `NaN`, and that the map outline reads as Germany.
- [ ] **Step 5: Commit** `feat(ui): German-barrier dashboard as the first page`.

---

### Task 7: Frontend removal of Interested, follow-ups and contact; two-column tracker

**Files:**
- Modify: `frontend/src/types.ts`, `theme.ts`, `api.ts`, `dates.ts`, `pages/JobsPage.tsx`, `pages/TrackerPage.tsx`, `components/JobDrawer.tsx`

**Interfaces:**
- Consumes: Task 4's API shape.
- Produces: `Status` = `"new" | "applied" | "system_rejected" | "rejected" | "ignored"`. `ApplicationInfo` without `follow_up_date` and `contact`. `Stats` without `follow_ups_due`. `JobQuery` / `TrackingUpdate` without the follow-up and contact fields.

- [ ] **Step 1: Apply the type changes and fix every compile error they cause.** The Jobs page defaults to `["new"]` and loses the follow-ups banner, checkbox and bell icon. The drawer loses the follow-up picker, quick buttons, due alert and Contact field. Tracker `COLUMNS` becomes `applied` and `rejected`, and loses the follow-up chip, due sorting and border. Delete the `dates.ts` helpers that no longer have callers (`isDue`, `addDays`, `fromDay`, `today` if unused).
- [ ] **Step 2: Verify** `npm run typecheck && npm run build` succeeds, and `grep -rn "interested\|follow\|contact" frontend/src` returns nothing.
- [ ] **Step 3: Commit** `refactor(ui): drop interested, follow-ups and contact; tracker is applied/rejected`.

---

### Task 8: Trim the wordy copy and tidy the look

**Files:**
- Modify: `frontend/src/pages/SettingsPage.tsx`, `JobsPage.tsx`, `TrackerPage.tsx`, `RunsPage.tsx`, `CVPage.tsx`, `components/JobDrawer.tsx`, `components/ConfirmDialog.tsx` callers, `theme.ts`

- [ ] **Step 1: Copy pass.**
  - Remove intro paragraphs and column hints, e.g. the Tracker intro and column hints, and the long delete-all dialog text, which becomes one sentence.
  - Cut every `helperText`/hint to ≤ 8 words, or remove it when the label says enough. These three keep a short hint:
    - similarity floor
    - "Matches wanted per run"
    - "Max requests per run" (JSearch)
  - Keep every setting and section.
- [ ] **Step 2: Look pass.**
  - Give each page a title (`Typography variant="h5"`) with its main action on the right.
  - Use one card style (`Paper variant="outlined"`) and one page-level spacing (`Stack spacing={3}`).
  - Empty states read `No applications yet`, `No runs yet`, `No jobs match these filters`.
  - Don't change behaviour.
- [ ] **Step 3: Verify** `npm run typecheck && npm run build` succeeds. Also open every page in the dev server and confirm nothing is missing that the spec doesn't remove.
- [ ] **Step 4: Commit** `style(ui): shorter copy, consistent page layout`.

---

### Task 9: README and deploy

**Files:**
- Modify: `README.md`

- [ ] **Step 1:** Add a short "Updating" section: `git pull && docker compose up -d --build`. Note that the first start after this change re-fingerprints jobs and removes duplicate copies, which shows in the logs as `Applied data migration ...`.
- [ ] **Step 2:** Run the full backend suite and the frontend build one more time. Expected: all pass.
- [ ] **Step 3: Commit** `docs: how to rebuild the container`.
- [ ] **Step 4: Ask the owner before rebuilding their running containers.** This changes their live data through the migrations. Only with their OK, run `docker compose up -d --build`, check the backend logs for the migration counts, and open the dashboard.
