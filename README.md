# RTS Assignment Tracker

A local web app that replaces the Excel workbook used to track resourcing assignments for the RTS professional-services team. All views (Tracker, Timeline, Monthly Load, Capacity) are computed live from a single SQLite database.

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

Expected output: `Imported 37 assignments.`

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
# Expected: Imported 37 assignments.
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
| **Tracker** | Inline-editable table. Click the Product or Allocation % cell to edit in place. Use the ✏ button for full editing (all fields). Add, duplicate, or delete rows. Sort and filter by person, account, product, status, or role. |
| **Timeline** | Gantt view — one bar per assignment, coloured by status, with allocation % shown on the bar. Hover for details, click to edit. |
| **Monthly Load** | Heatmap of active assignments per person per month. Click any cell to see the underlying assignments. Toggle **Count ⇄ FTE** to switch between assignment count and effort-weighted FTE. |
| **Capacity** | RSA and RSE demand vs. team capacity. Overloaded months are highlighted red. Click the **Team Max Capacity** cells to edit capacity. Toggle **Count ⇄ FTE** for FTE view. |

---

## Data

Your database lives in `./data/tracker.db`. Back it up by copying that file anywhere.

Re-running the import clears and reloads all assignments (idempotent):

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
pytest tests/ -v
```
