# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

An unbuilt local web app that replaces an Excel workbook used to track resourcing assignments for a professional-services team (~16–25 people). The full build specification lives in `BUILD_SPEC_RTS_Tracker_App.md`. `AGENT_PROMPT.md` contains the agent briefing used to kick off the build.

## Tech stack

- **Backend:** Python 3.11+, FastAPI + Uvicorn
- **Database:** SQLite at `./data/tracker.db`, via SQLModel or SQLAlchemy
- **Excel I/O:** openpyxl
- **Frontend:** Vanilla JS (ES modules), HTML/CSS. Chart.js via CDN for capacity bar charts only. No other frontend frameworks.

## Project structure to build

```
app/
  main.py          # FastAPI app, routes, static mount
  models.py        # SQLModel/SQLAlchemy tables
  db.py            # engine/session, init, seed capacity defaults
  rules.py         # pure business-rule functions (role, is_active_in_month, derive_effort, load/capacity calculators)
  views.py         # API endpoints that compute the 4 view payloads
  import_excel.py  # CLI importer: python -m app.import_excel <file>
  export_excel.py  # serves GET /api/export.xlsx
static/
  index.html
  app.js
  styles.css
tests/
  test_rules.py
data/              # gitignored — tracker.db lives here
requirements.txt
README.md
```

## Running the app

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.import_excel "RTS_Assignment_Tracker_v2.xlsx"
uvicorn app.main:app --port 8000
# open http://localhost:8000
```

## Running tests

```bash
pytest tests/
```

## Build order

1. Scaffold project structure and `requirements.txt`.
2. Implement pure rule functions in `app/rules.py` and write `tests/test_rules.py`. Run and pass before moving on.
3. Implement DB models, FastAPI app, and all `/api` endpoints.
4. Implement `app/import_excel.py`; import the provided xlsx and confirm 37 assignments / 16 people.
5. Verify end-to-end acceptance test numbers (see below).
6. Build the frontend: Tracker, Timeline (Gantt), Monthly Load (heatmap), Capacity, plus the Count⇄FTE toggle.
7. Write `README.md` and `.gitignore` (ignore `data/` and `.venv/`).

## Key business rules (implement as pure functions in `rules.py`)

### `role(sku)`
First 3 characters of sku, uppercased: `RSA` → `"RSA"`, `RSE` → `"RSE"`, anything else → `"Other"`.

### `is_active_in_month(assignment, m)`
`m` is the first day of a month. Returns `True` when `start_date <= end_of_month(m)` AND `end_date >= m`. Missing either date → `False`.

### `derive_effort(sku, notes)` — applied at import, then user-editable
Apply first matching rule:
1. Notes match `~N%` or `N-M%` → `N/100` (or midpoint of range).
2. Notes match `N day(s)/week` → `N/5`; `N day(s)/month` → `N/21`; `N hr(s)/week` or `Nhrs/wk` → `N/40`; `N hr(s)/month` → `N/160`.
3. SKU contains `FT` → `1.0`.
4. SKU contains `PT` → `0.5`.
5. Default → `0.5`.

Round to 2 decimals.

### Monthly Load
`load(person, month)` = count of assignments for that person active in that month (count, not FTE). FTE mode = sum of `effort` instead.

### Capacity Planning
Only `RSA` and `RSE` roles counted (`Other` excluded). Per role/month: count by status, `total_active`, `utilisation_70 = max_capacity * 0.7`, overload flag when `total_active > max_capacity`.

## Data model highlights

`assignment`: `id`, `person`, `account`, `sku`, `status` (enum: `Definite`/`Probable`/`Possible`/`Delayed`), `start_date`, `end_date`, `notes`, `sfdc_link`, `effort` (0–1 float), `created_at`, `updated_at`. `role` is derived, not stored.

`capacity`: `id`, `role` (`RSA`/`RSE`), `month` (first day of month), `max_capacity`. Seed defaults Jun–Dec 2026: RSA = 5,5,5,6,6,6,6; RSE = 5,5,6,6,6,6,6.

## Excel import rules

- Sheet: `Tracker`. Header on row 4, data from row 5.
- Columns: A=person, B=account, C=sku, D=status, E=start_date, F=end_date, G=notes, H=sfdc_link.
- Carry-down: blank Assignee (A) inherits the most recent non-blank one above.
- Skip rows where Account (B) is blank.
- Import must be idempotent (clear + reload, or upsert).

## Acceptance test numbers

After importing `RTS_Assignment_Tracker_v2.xlsx`:
- **37** assignments, **16** distinct people.
- Monthly Load Total team, Feb 2026 → May 2027 (16 months): `3, 8, 11, 18, 27, 25, 15, 11, 10, 7, 5, 2, 1, 1, 1, 1`.
- RSA Total active Jun–Dec 2026: `10, 11, 7, 6, 6, 6, 5`.
- RSE Total active Jun–Dec 2026: `11, 12, 6, 3, 3, 0, 0`.
- RSA and RSE both show overload in Jun and Jul 2026 (10>5, 11>5 and 11>5, 12>5).

Rule unit tests must cover:
- `role("RSA 6M PT Vault") == "RSA"`, `role("RSE 2M PT TFE") == "RSE"`, `role("A&A Vault") == "Other"`.
- Assignment 2026-06-25 → 2026-07-30 is active in Jun and Jul, not May or Aug.
- `derive_effort`: "Estimated 10-20%" → `0.15`; "1 day/week" → `0.2`; "2hrs/wk" → `0.05`; SKU "RSE 3M FT TFE" (no notes) → `1.0`; SKU "RSA 2M PT Vault" → `0.5`.

## API endpoints

All JSON under `/api`:
- `GET/POST /api/assignments`, `PATCH/DELETE /api/assignments/{id}`
- `GET /api/capacity`, `PUT /api/capacity`
- `GET /api/views/monthly-load?start=YYYY-MM&months=16&mode=count|fte`
- `GET /api/views/capacity?start=YYYY-MM&months=7&mode=count|fte`
- `GET /api/views/timeline`
- `GET /api/export.xlsx`

## Frontend views

- **Tracker** — inline-editable table; status dropdown; derived Role chip; Effort field; add/duplicate/delete row; sort and filter.
- **Timeline** — Gantt with CSS grid, weekly columns, sticky left columns, colour by status (Definite=green, Probable=blue, Possible=amber, Delayed=grey).
- **Monthly Load** — heatmap, rows=people + Total team row, columns=months, intensity shading; click cell to list underlying assignments; Count⇄FTE toggle.
- **Capacity** — RSA and RSE blocks side by side, rows per block (Definite, Probable, Possible, Delayed, Total active, Team Max Capacity [editable], 70% Utilisation); red highlight on overload; Chart.js stacked bar + capacity line above each block; Count⇄FTE toggle.

Default horizons: Monthly Load = 16 months from 2026-02; Capacity = 7 months from 2026-06. Both adjustable in the UI.
