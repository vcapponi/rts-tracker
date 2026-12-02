# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this repo is

A built and running local web app that replaces an Excel workbook used to track resourcing
assignments for a professional-services team (~16–25 people). Every view is computed live from a
single SQLite database. `BUILD_SPEC_RTS_Tracker_App.md` and `AGENT_PROMPT.md` are the original
build brief used to kick off development — the app has since evolved past several of their
details (see "Divergences from the original spec" below); treat this file, not those two, as the
source of truth for current behaviour.

## Tech stack

- **Backend:** Python 3.11+, FastAPI + Uvicorn
- **Database:** SQLite at `./data/tracker.db`, via SQLModel
- **Excel I/O:** openpyxl
- **Frontend:** Vanilla JS (ES modules), HTML/CSS. Chart.js via CDN for capacity bar charts only. No other frontend frameworks.
- **Deployment:** Podman container + `Makefile` (`make start/stop/import/logs`), or a plain local venv — see `README.md`.

## Project structure

```
app/
  main.py          # FastAPI app, lifespan (init_db + migrate_db), static mount
  models.py        # SQLModel tables (Assignment, StatusEnum)
  db.py            # engine/session, init_db, migrate_db (in-place schema migrations)
  rules.py         # pure business-rule functions (extract_product, is_active_in_month,
                    # derive_effort, utilisation_matrix)
  views.py         # API router: assignment CRUD, person delete, view endpoints, export
  import_excel.py  # CLI importer: python -m app.import_excel <file>
  export_excel.py  # builds the xlsx for GET /api/export.xlsx
static/
  index.html       # two tabs: Timeline, Capacity
  app.js
  styles.css
tests/
  test_rules.py    # pure business-rule tests
  test_api.py      # HTTP-layer tests (TestClient + temp SQLite DB)
data/              # gitignored — tracker.db lives here
requirements.txt
requirements-test.txt
README.md
NEXT_STEPS.md      # prioritised backlog
LICENSE            # MIT
```

## Running the app

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m app.import_excel "RTS_Assignment_Tracker_v2.xlsx"
uvicorn app.main:app --port 8000
# open http://localhost:8000
```

Or via Podman: `make start`, then `make import XLSX=/path/to/file.xlsx`. See `README.md` for the
full command reference.

## Running tests

```bash
source .venv/bin/activate
pip install -r requirements-test.txt
pytest tests/ -v
```

`tests/test_rules.py` covers the pure functions in `app/rules.py`. `tests/test_api.py` covers the
HTTP layer (assignment CRUD, person delete, view endpoints, export) against a temp SQLite DB via
FastAPI's `TestClient`, isolated from `data/tracker.db`.

## Key business rules (pure functions in `app/rules.py`)

### `extract_product(sku)`
Strips known non-product prefix tokens (`RSA`/`RSE`/`RSx`, `RDA`, duration tokens like `6M`,
`FT`/`PT`, hour tokens, `???`) from a SKU/product string, iteratively, to isolate the product
name. `A&A ...` strings are kept whole. Falls back to `"Unknown"` if nothing is left.

### `is_active_in_month(start_date, end_date, m)`
`m` is the first day of a month. Returns `True` when `start_date <= end_of_month(m)` AND
`end_date >= m`. Missing either date → `False`.

### `derive_effort(sku, notes)` — applied at import, then user-editable
Apply the first matching rule:
1. Notes match `~N%` or `N-M%` → `N/100` (or midpoint of range).
2. Notes match `N day(s)/week` → `N/5`; `N day(s)/month` → `N/21`; `N hr(s)/week` or `Nhrs/wk` → `N/40`; `N hr(s)/month` → `N/160`.
3. SKU contains `FT` → `1.0`.
4. SKU contains `PT` → `0.5`.
5. Default → `0.5`.

Round to 2 decimals.

### `utilisation_matrix(assignments, months)` — Capacity view
Per person, per month: sum of `effort` across that person's assignments active in the month,
expressed as a percentage (100 = one FTE; can exceed 100 when overloaded). No role split — every
person is included, and there is no separate team-capacity ceiling.

## Data model

`assignment`: `id`, `person`, `account`, `product`, `status` (enum: `Confirmed`/`Possible`),
`start_date`, `end_date`, `notes`, `effort` (0–1+ float), `created_at`, `updated_at`.

There is no `role`, no `sku`, no `sfdc_link`, and no separate `capacity` table — all removed since
the original spec (see below). `app/db.py:migrate_db()` applies these changes in place to existing
databases (add `product`, backfill it from legacy `sku`, drop `sku`, collapse the old 4-value
status onto `Confirmed`/`Possible`, drop the `capacity` table) so it's safe to run against an
older `data/tracker.db`.

## Excel import rules

- Sheet: `Tracker` if present, else the active sheet. Header row auto-detected (looks for
  "Assignee"/"Person"/"Account"); falls back to row 4 (1-indexed) if not found.
- Columns: A=person, B=account, C=sku (→ `product` via `extract_product`), D=status, E=start_date,
  F=end_date, G=notes. Column H (`sfdc_link`) is no longer read.
- Carry-down: blank Assignee (A) inherits the most recent non-blank one above.
- Skip rows where Account (B) is blank.
- Rows with an unrecognised status are skipped.
- Legacy 4-value statuses map onto the new 2: `Definite`→`Confirmed`; `Probable`/`Delayed`→`Possible`.
- Import is additive & upserting: adds new assignments and updates matching existing assignments without deleting existing records.

## API endpoints

All JSON under `/api`:
- `GET/POST /api/assignments`, `PATCH/DELETE /api/assignments/{id}`
- `DELETE /api/people/{person}` — deletes a person and all their assignments
- `GET /api/views/capacity?start=YYYY-MM&months=N` — per-resource utilisation matrix
- `GET /api/views/timeline` — assignments with dates set, plus a status colour
- `GET /api/export.xlsx`

## Frontend views

Two tabs (no separate Tracker tab — CRUD lives inline in Timeline):
- **Timeline** — Gantt view and CRUD. One bar per assignment, coloured by status
  (Confirmed=green, Possible=amber-ish per `views.py` colour map), allocation % shown on the bar.
  Click to edit via modal; **+ Add Assignment** or a person's **+** button to create; delete a
  person (and all their assignments) from here too.
- **Capacity** — heatmap of per-resource utilisation. Each cell = sum of that person's `effort`
  across assignments active that month, as a percentage. Over 100% is highlighted as overloaded.
  Click a cell to see the underlying assignments.

Default horizon for Capacity: adjustable start month and length in the UI.

## Divergences from the original spec

`BUILD_SPEC_RTS_Tracker_App.md` and `AGENT_PROMPT.md` describe the v1.0 plan. Since then
(`v1.1.0`, `v1.2.0`):
- `sku` + derived `role` (RSA/RSE/Other) → replaced by a stored `product` field, no role concept.
- 4 statuses (Definite/Probable/Possible/Delayed) → collapsed to 2 (Confirmed/Possible).
- `sfdc_link` field → dropped.
- Separate `capacity` table (role × month × max team capacity) → dropped entirely.
- 4 views (Tracker, Timeline, Monthly Load, Capacity) → 2 views (Timeline absorbed Tracker's CRUD;
  Capacity absorbed Monthly Load and is now per-person, not per-role).
- Added: `DELETE /api/people/{person}` to remove a person and all their assignments.

Don't use the two spec files as a source of current API/data-model truth — they're kept as
historical design docs.
