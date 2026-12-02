# RTS Assignment Tracker

A local web app that replaces the Excel workbook used to track resourcing assignments for the RTS professional-services team. Every view is computed live from a single SQLite database.

---

## Running with Podman (recommended)

This is the easiest way to run the app. No Python environment to manage — Podman handles everything.

### Prerequisites

Install [Podman Desktop](https://podman-desktop.io) for Mac, then start the Podman machine once:

```bash
podman machine init   # first time only — creates the VM
podman machine start  # start the VM (needed after each reboot)
```

Check it is running:

```bash
podman machine list
```

### Start the app

```bash
make start
```

This builds the image (first run takes ~30 s) and starts the container. Open **http://localhost:8000** in a browser.

### Import data

With the container running:

```bash
make import XLSX=/path/to/RTS_Assignment_Tracker_v2.xlsx
```

The output lists how many assignments were added, updated and left unchanged.

### Stop the app

```bash
make stop
```

Your data is stored in `./data/tracker.db` on your Mac and is never affected by stop/start/restart.

### Other useful commands

| Command | What it does |
|---------|-------------|
| `make restart` | Rebuild image and restart container (picks up code changes) |
| `make logs` | Tail live container logs |
| `make open` | Open http://localhost:8000 in your browser |
| `make shell` | Open a shell inside the running container |

---

## Running locally (without container)

### Setup (one-time)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Import data (one-time)

```bash
python -m app.import_excel "/path/to/RTS_Assignment_Tracker_v2.xlsx"
```

### Start the app

```bash
source .venv/bin/activate
uvicorn app.main:app --port 8000
```

Open **http://localhost:8000**.

---

## Usage

| Tab | Description |
|-----|-------------|
| **Timeline** | Gantt view and CRUD — one bar per assignment, coloured by status, with allocation % shown on the bar. Hover for details, click to edit; use **+ Add Assignment** or a person's **+** button to create one. |
| **Capacity** | Heatmap of each person's average utilisation over the working days of the month, not counting their leave. 100% means their own working hours are full; more is highlighted as overloaded. Can show confirmed work only. Click a cell to see the assignments. |
| **Who is free?** | People with time available between two dates, as a percentage of a full-time week. Leave counts as not free. |
| **People** | Working hours (40 a week = full time) and leave. Add people who have no work yet. |

The Timeline also lists assignments with no dates, or whose end is before their start. Finished work is hidden unless you untick **Hide finished**.

**History** (top right) undoes any of the last 50 changes, including imports and deletions, unless the same item has been changed again since.

Assignment status is either **Confirmed** (closed/committed work) or **Possible** (anything not yet confirmed).

---

## Data

Your database lives in `./data/tracker.db`. A daily backup is kept in `./data/backups/` (the last 14), and a `tracker.db.bak-*` copy is made before each import. To restore one, stop the app and copy it over `tracker.db`.

The app has no login, so `make start` makes it reachable from this computer only.

Imports add new assignments and update existing ones without deleting existing data. Click **⬆ Import** to preview the changes and then save them, or use a terminal:

```bash
make import XLSX=/path/to/file.xlsx   # container
# or
python -m app.import_excel /path/to/file.xlsx   # local
```

## Export

Click the **⬇ Export** button in the top-right to download the current assignment list as an `.xlsx` file.

## Running tests

```bash
source .venv/bin/activate
pip install -r requirements-test.txt
pytest tests/ -v
node --test tests/js/*.mjs   # browser code; needs Node 24 or later
```

## Private data

The repository is public. Spreadsheets, databases and backups are ignored by git, and a test fails if one is committed. Use made-up names in tests and examples.

## Updating dependencies

Edit `requirements.in` or `requirements-test.in`, then rebuild the fixed versions:

```bash
uv pip compile --universal --upgrade --python-version 3.11 requirements.in -o requirements.txt
uv pip compile --universal --upgrade --python-version 3.11 -c requirements.txt requirements-test.in -o requirements-test.txt
```

## License

MIT — see [LICENSE](LICENSE).
