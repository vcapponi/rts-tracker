# Build Spec — RTS Assignment Tracker (Local Web App)

This is a complete build brief for an AI coding agent (Claude Code, Cursor, etc.).
Build a small, single-user **local web app** that replaces a fragile Excel workbook used to
track resourcing assignments, their timeline, team load, and capacity forecast.

The agent should implement everything below, run it, and confirm the **Acceptance Tests** pass.

---

## 1. Goal & context

A professional-services team ("RTS") staffs ~16–25 people onto client assignments. Today this
lives in an Excel file with four tabs that constantly break because they are wired together by
hand. We are replacing it with a local app where the assignment list is the single source of
truth and every view is computed live from it.

The app must reproduce four things the spreadsheet did:

1. **Tracker** — the editable list of assignments (the source of truth).
2. **Timeline** — a Gantt view, one bar per assignment, coloured by status.
3. **Monthly Load** — a heatmap of how many active assignments each person has each month.
4. **Capacity Planning** — a per-month forecast of RSA and RSE demand vs. team capacity.

Primary user is non-technical. Running it must be 1–2 commands. No authentication, no cloud,
no multi-user concerns.

---

## 2. Tech stack (use exactly this unless you have a strong reason)

- **Backend:** Python 3.11+, **FastAPI** + **Uvicorn**.
- **Database:** **SQLite** (single file at `./data/tracker.db`). Use SQLModel or SQLAlchemy.
- **Excel import/export:** **openpyxl**.
- **Frontend:** Single-page app served by FastAPI from `/static`. Plain HTML + modern vanilla
  JS (ES modules) is preferred for low friction. You may use these via CDN only:
  - **Chart.js** for the capacity bar charts.
  - No other heavy frameworks. Render the Gantt and heatmap yourself with HTML/CSS grids
    (full control, and it matches the spreadsheet's weekly columns).
- Keep dependencies minimal so `pip install -r requirements.txt` is the only setup step.

If you genuinely prefer Node, an equivalent **Express + better-sqlite3 + Vite** stack is
acceptable, but keep the run flow just as simple and meet the same API and acceptance criteria.

---

## 3. How the user will run it

Document these exact steps in a `README.md`:

```bash
# one-time
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# one-time data load from the existing spreadsheet
python -m app.import_excel "RTS_Assignment_Tracker_v2.xlsx"

# start the app (run this each time)
uvicorn app.main:app --port 8000
# then open http://localhost:8000 in a browser
```

The app must open straight to the Tracker view. Data persists in `./data/tracker.db`.
Backing up = copying that one file.

---

## 4. Data model

### 4.1 `assignment` (the source of truth)

| Field         | Type        | Required | Notes |
|---------------|-------------|----------|-------|
| `id`          | int PK      | auto     | |
| `person`      | text        | yes      | The assignee, e.g. "Morgan Peat". |
| `account`     | text        | yes      | Client, e.g. "Handelsbanken". |
| `sku`         | text        | yes      | e.g. "RSA 6M PT Vault". Role is derived from this. |
| `status`      | enum        | yes      | One of: `Definite`, `Probable`, `Possible`, `Delayed`. |
| `start_date`  | date        | no*      | ISO `YYYY-MM-DD`. *Required for the item to appear in any time-based view. |
| `end_date`    | date        | no*      | Must be ≥ `start_date` when both present. |
| `notes`       | text        | no       | Free text. |
| `sfdc_link`   | text        | no       | URL or reference (the "SFDC / Mavenlink" column). |
| `effort`      | number      | no       | FTE fraction 0–1 (e.g. 1.0 = full-time, 0.5 = half). Used by the optional weighted views (§5.6). Defaulted at import, user-editable. |
| `created_at`  | datetime    | auto     | |
| `updated_at`  | datetime    | auto     | |

`role` and `resource` from the spreadsheet are **derived, not stored** (see §5). In this app
every assignment carries its own `person`, so the spreadsheet's "blank assignee carries down"
trick is not needed — it is resolved once during import.

### 4.2 `capacity`

Editable team capacity, one row per role per month.

| Field          | Type   | Notes |
|----------------|--------|-------|
| `id`           | int PK | |
| `role`         | enum   | `RSA` or `RSE`. |
| `month`        | date   | First day of the month, e.g. `2026-06-01`. |
| `max_capacity` | number | Editable. Max concurrent assignments the team can run. |

Seed defaults (Jun–Dec 2026): **RSA** = `5,5,5,6,6,6,6`; **RSE** = `5,5,6,6,6,6,6`.
If a month has no capacity row, treat capacity as blank (don't flag overload).

---

## 5. Derived fields & business rules (this is the important part)

Implement these as pure functions and unit-test them. They must match the spreadsheet exactly.

### 5.1 Role

```
role(sku):
    p = first 3 characters of sku, uppercased
    if p == "RSA": return "RSA"
    if p == "RSE": return "RSE"
    return "Other"
```

### 5.2 "Active in month"

A month is represented by its first day `m` (e.g. `2026-06-01`); `eom(m)` = last day of that month.

```
is_active_in_month(assignment, m):
    if start_date is missing or end_date is missing: return False
    return start_date <= eom(m) AND end_date >= m
```

(An assignment counts as active in a month if its date range overlaps that month at all.)

### 5.3 Monthly Load

For each person `p` and month `m`:
`load(p, m) = count of assignments where person == p AND is_active_in_month(assignment, m)`.

- A person on 2 overlapping assignments in a month counts as **2** (this is intentional —
  it's an assignment count, not a yes/no).
- "Total team" for month `m` = sum of `load(p, m)` over all people.
- The set of people is derived live from the assignments (distinct `person` values, sorted).

### 5.4 Capacity Planning

Only `RSA` and `RSE` work is counted. `Other` (A&A / RDA / RSx / presales) is **excluded**.

For each role `R` in {RSA, RSE}, each status `S`, each month `m`:
`count(R, S, m) = number of assignments where role == R AND status == S AND is_active_in_month(m)`.

Per role and month also compute:
- `total_active(R, m)` = sum over the four statuses.
- `utilisation_70(R, m)` = `max_capacity(R, m) * 0.7` (display to 1 decimal).
- **Overload flag**: `total_active(R, m) > max_capacity(R, m)` → highlight that month red.

### 5.5 Timeline

One bar per assignment with both dates present, drawn from `start_date` to `end_date`,
coloured by status:

- `Definite` → green, `Probable` → blue, `Possible` → amber, `Delayed` → grey.

### 5.6 Effort weighting (optional view mode)

Every load/capacity number can be shown two ways, switchable with a **Count ⇄ FTE** toggle in
the UI (default = Count, which is everything described above):

- **Count mode** — each active assignment = 1 (as in §5.3 / §5.4).
- **FTE mode** — each active assignment contributes its `effort` (FTE fraction) instead of 1.
  So weighted load `= sum of effort over active assignments`, and capacity totals are sums of
  `effort` per role; compare against `max_capacity` expressed in FTE.

**Default `effort` derivation at import** (set once, then user-editable per row). Apply the
first rule that matches; values are fractions of a full-time person:

1. Notes match `~N%` or `N-M%` (e.g. "10-20%") → `N/100`, or the midpoint of a range.
2. Notes match `N day(s)/week` → `N/5`; `N day(s)/month` → `N/21`;
   `N hr(s)/week` or `Nhrs/wk` → `N/40`; `N hr(s)/month` → `N/160`.
3. SKU contains `FT` (full-time) → `1.0`.
4. SKU contains `PT` (part-time) → `0.5`.
5. Otherwise → `0.5` as a neutral default.

Round derived effort to 2 decimals. Treat it as a planning estimate, not a contract — the point
is that a "2 hrs/week" placeholder and a full-time engagement no longer count the same.
Implement the derivation as a pure, unit-tested function `derive_effort(sku, notes)`.

---

## 6. Importing the existing Excel

Provide `app/import_excel.py` runnable as `python -m app.import_excel <path-to-xlsx>`.

- Read the **`Tracker`** sheet. Header is on **row 4**; data starts **row 5**.
- Column mapping: A=`person` (Assignee), B=`account`, C=`sku`, D=`status` (Allocation),
  E=`start_date`, F=`end_date`, G=`notes`, H=`sfdc_link`. (Ignore columns I/J — they are
  spreadsheet-derived.)
- **Resolve the carry-down:** if a row's Assignee (A) is blank but it has an Account (B), the
  person is the most recent non-blank Assignee above it. Apply this so every imported record
  has an explicit `person`.
- **Skip** rows where Account (B) is blank (these are empty buffer rows).
- Derive `effort` for each row via `derive_effort(sku, notes)` (§5.6).
- Idempotent: running import again should not create duplicates (e.g. clear the table first, or
  upsert on a natural key). Print a summary: `Imported N assignments.`
- The current workbook contains **37 assignments**. Importing it must yield exactly 37 records.

Also implement **export** (`GET /api/export.xlsx`) that writes the assignment list back to an
`.xlsx` so the user always has a spreadsheet copy.

---

## 7. REST API

JSON, all under `/api`:

- `GET  /api/assignments` — list all.
- `POST /api/assignments` — create. Validates required fields, status enum, date order.
- `PATCH /api/assignments/{id}` — partial update.
- `DELETE /api/assignments/{id}` — delete.
- `GET  /api/capacity` — list capacity rows.
- `PUT  /api/capacity` — upsert capacity for a {role, month}.
- `GET  /api/views/monthly-load?start=YYYY-MM&months=16&mode=count|fte` — returns people,
  months, the load matrix, and per-month totals (per §5.3, weighted per §5.6 when `mode=fte`).
- `GET  /api/views/capacity?start=YYYY-MM&months=7&mode=count|fte` — returns, per role, the
  per-status totals, capacity, 70% line, and overload flags (§5.4, weighted per §5.6 when
  `mode=fte`). `mode` defaults to `count`.
- `GET  /api/views/timeline` — returns assignments with derived role + status colour, ready to
  render.
- `GET  /api/export.xlsx` — download current data as Excel.

Do the date maths on the server so all views share one implementation of §5.

---

## 8. Frontend (four views + a top nav)

Single page, tabbed nav: **Tracker · Timeline · Monthly Load · Capacity**. Clean, dense,
spreadsheet-like. Default horizon: Monthly Load = 16 months from `2026-02`; Capacity = 7 months
from `2026-06`. Make the start month and length adjustable in the UI.

### 8.1 Tracker
- Editable table of all assignments. Inline edit or a row editor modal.
- `status` is a dropdown (the 4 values); show derived **Role** as a read-only chip.
- Show **Effort (FTE)** as an editable numeric field (0–1); pre-filled by the import default.
- Add row, duplicate row, delete row (with confirm). Date pickers for start/end.
- Sort and quick-filter by person, account, status, role.
- Validation surfaced inline (required fields, end ≥ start).

### 8.2 Timeline (Gantt)
- Rows = assignments (group by person; show person name once per group is a nice touch).
- Left columns: person, project (`account • sku`), start, end.
- Right: a weekly grid (CSS grid). Each assignment renders a coloured bar spanning its weeks,
  coloured by status (§5.5). Horizontal scroll for long horizons; sticky left columns and header.
- Tooltip on a bar shows account, sku, status, dates, notes.

### 8.3 Monthly Load (heatmap)
- Rows = people (live, sorted), columns = months, plus a "Total team" row.
- A **Count ⇄ FTE** toggle switches the whole grid between assignment count and effort-weighted
  FTE (§5.6); FTE cells show one decimal.
- Each cell shows the value and is shaded by intensity (0 = white → higher = warm/red).
- Clicking a cell lists the underlying assignments for that person/month.

### 8.4 Capacity Planning
- Two blocks: **RSA Team** and **RSE Team**. Columns = months.
- Rows per block: Definite, Probable, Possible, Delayed, **Total active**, **Team Max Capacity**
  (editable, persists via `PUT /api/capacity`), **70% Utilisation**.
- Highlight the Total active cell red when it exceeds Team Max Capacity (§5.4).
- The same **Count ⇄ FTE** toggle applies; in FTE mode totals and capacity are in FTE (§5.6).
- Above each block, a small **Chart.js** stacked bar (statuses) with a line for capacity.

---

## 9. Non-functional

- Single user, localhost only, no auth.
- All computation server-side and deterministic; no timezone surprises (treat dates as plain
  calendar dates, no time component).
- Graceful with missing dates (assignment simply doesn't appear in time-based views).
- Reasonable empty states and input validation.
- Include a `requirements.txt`, a `README.md`, and a `.gitignore` (ignore `data/` and `.venv/`).

---

## 10. Suggested project structure

```
rts-tracker/
  app/
    main.py            # FastAPI app, routes, static mount
    models.py          # SQLModel tables
    db.py              # engine/session, init, seed capacity
    rules.py           # role(), is_active_in_month(), load/capacity calculators (pure, tested)
    views.py           # endpoints that build the 4 view payloads
    import_excel.py    # one-time importer (python -m app.import_excel <file>)
    export_excel.py    # GET /api/export.xlsx
  static/
    index.html
    app.js
    styles.css
  tests/
    test_rules.py
  data/                # tracker.db lives here (gitignored)
  requirements.txt
  README.md
```

---

## 11. Acceptance tests (the build is "done" when these pass)

Write automated tests for the rule functions, and verify the end-to-end numbers below by
importing the provided `RTS_Assignment_Tracker_v2.xlsx` (37 assignments).

**Rule unit tests**
- `role("RSA 6M PT Vault") == "RSA"`, `role("RSE 2M PT TFE") == "RSE"`, `role("A&A Vault") == "Other"`.
- An assignment 2026-06-25 → 2026-07-30 is active in `2026-06` and `2026-07`, not in `2026-05` or `2026-08`.
- `derive_effort`: notes "Estimated 10-20%" → `0.15`; notes "1 day/week" → `0.2`;
  notes "2hrs/wk" → `0.05`; SKU "RSE 3M FT TFE" (no notes) → `1.0`; SKU "RSA 2M PT Vault" → `0.5`.

**End-to-end with the imported workbook (37 assignments)**
- Import yields exactly **37** records; distinct people = **16**.
- **Monthly Load — Total team**, months Feb 2026 → May 2027 (16 values), must equal:
  `3, 8, 11, 18, 27, 25, 15, 11, 10, 7, 5, 2, 1, 1, 1, 1`.
- **Capacity — RSA Total active**, Jun–Dec 2026 (7 values): `10, 11, 7, 6, 6, 6, 5`.
- **Capacity — RSE Total active**, Jun–Dec 2026 (7 values): `11, 12, 6, 3, 3, 0, 0`.
- With seeded capacity, RSA shows overload (Total active > Max) in **Jun and Jul 2026**
  (10>5, 11>5) and RSE likewise in **Jun and Jul 2026** (11>5, 12>5).

**Behavioural test (the bug that motivated this app)**
- Adding a new assignment for a brand-new person (any RSA/RSE SKU, valid dates) must
  immediately appear in the Tracker, Timeline, Monthly Load (as a new person row) and Capacity,
  with **no manual steps** — proving every view is computed live from the source list.

---

## 12. Out of scope (note as future ideas, don't build now)

- Multi-user / hosted deployment, authentication.
- Two-way sync with Salesforce or Mavenlink/Kantata (the real upstream sources).
- Drag-to-reschedule on the Gantt.

Keep the first version focused on faithfully reproducing the four views with live computation.
