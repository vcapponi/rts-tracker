# RTS Assignment Tracker

A local web app that replaces the Excel workbook used to track resourcing assignments for the RTS professional-services team. All views (Tracker, Timeline, Monthly Load, Capacity) are computed live from a single SQLite database.

## Setup (one-time)

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Import existing data (one-time)

```bash
python -m app.import_excel "path/to/RTS_Assignment_Tracker_v2.xlsx"
# Expected: Imported 37 assignments.
```

## Run the app

```bash
source .venv/bin/activate   # if not already active
uvicorn app.main:app --port 8000
```

Then open **http://localhost:8000** in a browser.

## Usage

| Tab | Description |
|-----|-------------|
| **Tracker** | Edit assignments inline. Add, duplicate, or delete rows. Sort and filter by person, account, status, or role. |
| **Timeline** | Gantt view — one bar per assignment, coloured by status. Hover for details, click to edit. |
| **Monthly Load** | Heatmap of active assignments per person per month. Click any cell to see the underlying assignments. Toggle **Count ⇄ FTE** to switch between assignment count and effort-weighted FTE. |
| **Capacity** | RSA and RSE demand vs. team capacity. Overloaded months are highlighted red. Click the **Team Max Capacity** cells to edit capacity. Toggle **Count ⇄ FTE** for FTE view. |

## Backup

Your data lives in `data/tracker.db`. Copy that file anywhere to back it up.

## Re-import

Running the import again clears and reloads all assignments (idempotent).

## Export

Click the **⬇ Export** button in the top-right to download the current assignment list as an `.xlsx` file.

## Running tests

```bash
pytest tests/ -v
```
