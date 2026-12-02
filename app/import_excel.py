"""
Usage: python -m app.import_excel <path-to-xlsx>
"""
import shutil
import sys
from datetime import date, datetime, timezone
from typing import Optional

from openpyxl import load_workbook
from sqlmodel import Session, select

from app.db import DATA_DIR, engine, init_db
from app.models import Assignment, StatusEnum
from app.rules import derive_effort, extract_product


def _parse_date(val) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, (date, datetime)):
        return val.date() if isinstance(val, datetime) else val
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "n/a", "-", "present", "ongoing", "current", "tbd", "now"):
        return None
    for fmt in (
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d/%m/%y",
        "%m/%d/%Y",
        "%d-%m-%Y",
        "%Y/%m/%d",
        "%d-%b-%Y",
        "%d-%b-%y",
        "%b %Y",
        "%B %Y",
    ):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(s).date()
    except Exception:
        pass
    return None


def _normalise_status(val) -> StatusEnum:
    if val is None:
        return StatusEnum.Possible
    s = str(val).strip().lower()
    if not s:
        return StatusEnum.Possible

    # Direct / prefix / synonym matches for Confirmed
    if any(
        k in s
        for k in (
            "confirm",
            "definite",
            "closed",
            "won",
            "active",
            "committed",
            "delivered",
            "signed",
            "in progress",
            "in-progress",
            "complete",
            "completed",
            "done",
            "finished",
        )
    ):
        return StatusEnum.Confirmed

    # Default to Possible for everything else (possible, probable, delayed, tentative, tbd, open, on hold, etc.)
    return StatusEnum.Possible


def _parse_effort(val) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        if 1.0 < f <= 100.0:
            return round(f / 100.0, 2)
        return round(f, 2)
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "n/a", "-"):
        return None
    if s.endswith("%"):
        try:
            return round(float(s[:-1].strip()) / 100.0, 2)
        except ValueError:
            pass
    try:
        f = float(s)
        if 1.0 < f <= 100.0:
            return round(f / 100.0, 2)
        return round(f, 2)
    except ValueError:
        pass
    return None


def _backup_existing_db():
    """Copy the current tracker.db aside before import modifies it, so import is recoverable."""
    db_path = DATA_DIR / "tracker.db"
    if not db_path.exists():
        return
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_path = DATA_DIR / f"tracker.db.bak-{ts}"
    shutil.copy2(db_path, backup_path)
    print(f"Backed up existing database to {backup_path.name}")


def _find_header_and_col_map(rows):
    """
    Finds the header row index and builds a dictionary of column names to indices.
    Returns (header_row_idx, col_map).
    """
    for i, row in enumerate(rows[:15]):  # inspect first 15 rows for headers
        if not row:
            continue
        cleaned = [str(c).strip().lower() if c is not None else "" for c in row]

        has_person = any(
            any(k in c for k in ("person", "assignee", "resource", "consultant", "member", "staff"))
            or c == "name"
            for c in cleaned
            if c
        )
        has_account = any(
            any(k in c for k in ("account", "client", "customer", "project", "engagement", "company"))
            for c in cleaned
            if c
        )
        has_product = any(
            any(k in c for k in ("product", "sku", "offering", "service", "solution"))
            for c in cleaned
            if c
        )
        has_status = any("status" in c or "state" in c or "stage" in c for c in cleaned if c)

        if (has_person and has_account) or (has_person and (has_product or has_status)) or (has_account and has_status):
            col_map = {}
            for col_idx, cell_str in enumerate(cleaned):
                if not cell_str:
                    continue
                if any(k in cell_str for k in ("person", "assignee", "resource", "consultant", "member", "staff")) or cell_str == "name":
                    col_map.setdefault("person", col_idx)
                elif any(k in cell_str for k in ("account", "client", "customer", "project", "engagement", "company")):
                    col_map.setdefault("account", col_idx)
                elif any(k in cell_str for k in ("product", "sku", "offering", "service", "solution")):
                    col_map.setdefault("product", col_idx)
                elif any(k in cell_str for k in ("status", "state", "stage")):
                    col_map.setdefault("status", col_idx)
                elif any(k in cell_str for k in ("start date", "start_date", "startdate", "start", "begin", "from")):
                    col_map.setdefault("start_date", col_idx)
                elif any(k in cell_str for k in ("end date", "end_date", "enddate", "end", "finish", "to", "until")):
                    col_map.setdefault("end_date", col_idx)
                elif any(k in cell_str for k in ("notes", "note", "comments", "comment", "description", "details")):
                    col_map.setdefault("notes", col_idx)
                elif any(k in cell_str for k in ("effort", "fte", "allocation", "alloc", "load", "%", "utilization", "capacity")):
                    col_map.setdefault("effort", col_idx)

            # Ensure all required keys have a fallback index
            defaults = {
                "person": 0,
                "account": 1,
                "product": 2,
                "status": 3,
                "start_date": 4,
                "end_date": 5,
                "notes": 6,
                "effort": 7,
            }
            for k, default_idx in defaults.items():
                col_map.setdefault(k, default_idx)

            return i, col_map

    # Fallback: assume row 3 (0-indexed) = row 4 (1-indexed) if enough rows, else row 0
    fallback_row = 3 if len(rows) > 4 else 0
    return fallback_row, {
        "person": 0,
        "account": 1,
        "product": 2,
        "status": 3,
        "start_date": 4,
        "end_date": 5,
        "notes": 6,
        "effort": 7,
    }


def _select_sheet(wb):
    if "Tracker" in wb.sheetnames:
        ws = wb["Tracker"]
        if ws.max_row and ws.max_row > 1:
            return ws
    for name in wb.sheetnames:
        if any(k in name.lower() for k in ("tracker", "assignment", "resource", "data", "export", "rts")):
            ws = wb[name]
            if ws.max_row and ws.max_row > 1:
                return ws
    return wb.active


def _assignment_key(person: str, account: str, product: str, start_date: Optional[date], end_date: Optional[date]) -> tuple:
    return (
        person.strip().lower(),
        account.strip().lower(),
        product.strip().lower(),
        start_date,
        end_date,
    )


def import_xlsx(path: str):
    _backup_existing_db()
    init_db()
    wb = load_workbook(path, data_only=True)
    ws = _select_sheet(wb)

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        print("Imported 0 assignments (sheet is empty).")
        return

    header_row_idx, col_map = _find_header_and_col_map(rows)
    data_rows = rows[header_row_idx + 1 :]

    parsed_assignments = []
    last_person = None

    for row in data_rows:
        if not row or not any(row):
            continue

        def _get_val(key):
            idx = col_map.get(key)
            if idx is not None and 0 <= idx < len(row):
                v = row[idx]
                return v if v is not None else None
            return None

        raw_person = _get_val("person")
        raw_account = _get_val("account")
        raw_product = _get_val("product")
        raw_status = _get_val("status")
        raw_start = _get_val("start_date")
        raw_end = _get_val("end_date")
        raw_notes = _get_val("notes")
        raw_effort = _get_val("effort")

        # Carry-down person
        person_str = str(raw_person).strip() if raw_person is not None and str(raw_person).strip() != "None" else ""
        if person_str:
            last_person = person_str
        person = last_person

        # Skip rows where person cannot be determined
        if not person:
            continue

        # Skip rows with blank Account
        account_str = str(raw_account).strip() if raw_account is not None and str(raw_account).strip() != "None" else ""
        if not account_str:
            continue

        product_raw_str = str(raw_product).strip() if raw_product is not None and str(raw_product).strip() != "None" else ""
        product = extract_product(product_raw_str) if product_raw_str else "General"

        status = _normalise_status(raw_status)
        start_date = _parse_date(raw_start)
        end_date = _parse_date(raw_end)
        notes = str(raw_notes).strip() if raw_notes is not None and str(raw_notes).strip() != "None" else ""

        # Use explicit effort from sheet if provided, otherwise derive it from product/notes
        effort = _parse_effort(raw_effort)
        if effort is None:
            effort = derive_effort(product_raw_str, notes)

        parsed_assignments.append({
            "person": person,
            "account": account_str,
            "product": product,
            "status": status,
            "start_date": start_date,
            "end_date": end_date,
            "notes": notes or None,
            "effort": effort,
        })

    added_count = 0
    updated_count = 0

    with Session(engine) as session:
        # Load existing assignments into memory map by unique key
        existing_assignments = session.exec(select(Assignment)).all()
        existing_map = {
            _assignment_key(e.person, e.account, e.product, e.start_date, e.end_date): e
            for e in existing_assignments
        }

        for item in parsed_assignments:
            key = _assignment_key(
                item["person"],
                item["account"],
                item["product"],
                item["start_date"],
                item["end_date"],
            )

            if key in existing_map:
                existing = existing_map[key]
                existing.status = item["status"]
                existing.notes = item["notes"]
                existing.effort = item["effort"]
                existing.updated_at = datetime.now(timezone.utc)
                session.add(existing)
                updated_count += 1
            else:
                new_a = Assignment(**item)
                session.add(new_a)
                existing_map[key] = new_a
                added_count += 1

        session.commit()
        total_count = len(session.exec(select(Assignment)).all())
        all_people = len({a.person for a in session.exec(select(Assignment)).all()})

    print(f"Import complete: {added_count} added, {updated_count} updated.")
    print(f"Total assignments in database: {total_count}")
    print(f"Distinct people: {all_people}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.import_excel <path-to-xlsx>")
        sys.exit(1)
    import_xlsx(sys.argv[1])
