# Starter prompt for the coding agent

## How to use this
1. Create a new empty folder for the app (e.g. `rts-tracker-app`).
2. Copy two files into it: `BUILD_SPEC_RTS_Tracker_App.md` and your `RTS_Assignment_Tracker_v2.xlsx`.
3. Open your coding agent (Claude Code, Cursor, etc.) in that folder.
4. Paste the prompt below.

---

## Paste this to the agent

> Build the application described in `BUILD_SPEC_RTS_Tracker_App.md`, which is in this folder.
> Follow that spec exactly — the tech stack, data model, the business rules in §5 (including the
> effort weighting), the REST API, the four frontend views, and the project structure.
>
> Work in this order and don't skip the tests:
> 1. Scaffold the project structure and `requirements.txt`.
> 2. Implement the pure rule functions in `app/rules.py` (`role`, `is_active_in_month`,
>    `derive_effort`, and the load/capacity calculators) and write `tests/test_rules.py` for them.
>    Run the tests and make them pass before moving on.
> 3. Implement the database models, the FastAPI app, and all `/api` endpoints.
> 4. Implement `app/import_excel.py`, then import the `RTS_Assignment_Tracker_v2.xlsx` in this
>    folder. Confirm it loads exactly 37 assignments across 16 distinct people.
> 5. Verify the end-to-end Acceptance Tests in §11 — the Monthly Load "Total team" vector, the
>    RSA/RSE capacity totals, and the Jun/Jul overload flags must match the numbers given.
> 6. Build the frontend: Tracker, Timeline (Gantt), Monthly Load (heatmap), Capacity, plus the
>    Count⇄FTE toggle.
> 7. Write `README.md` with the exact run commands and a `.gitignore` (ignore `data/` and `.venv/`).
>
> When done, start the server and tell me the URL to open. Then show me the results of the
> acceptance tests so I can confirm the numbers are correct. If anything in the spec is ambiguous,
> make a sensible choice, note it, and keep going rather than stopping to ask.

---

## After it's built — quick checks for you (non-technical)
- It should start with one command (something like `uvicorn app.main:app --port 8000`) and open
  at `http://localhost:8000`.
- The Tracker should show your 37 assignments. Add a test row for a made-up new person and
  confirm it appears on the Timeline, Monthly Load, and Capacity tabs with no extra steps.
- Flip the **Count ⇄ FTE** toggle on Monthly Load and Capacity and check the numbers change
  (FTE will be lower — it weights part-time work down).
- Your data lives in `data/tracker.db`; copy that file anywhere to back it up.

## If you get stuck
Paste the agent's error back to it and ask it to fix and re-run the tests. If setup fails,
the two usual culprits are Python not installed (install Python 3.11+) or the virtual
environment not activated (re-run the `source .venv/bin/activate` step from the README).
