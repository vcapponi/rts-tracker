"""
Usage: python -m app.import_excel <path-to-xlsx>
"""
import shutil
import sys
from datetime import date, datetime
from typing import Optional

from openpyxl import load_workbook
from sqlmodel import Session, delete

from app.db import DATA_DIR, engine, init_db
from app.models import Assignment, StatusEnum
from app.rules import derive_effort, extract_product


def _parse_date(val) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, (date, datetime)):
        return val.date() if isinstance(val, datetime) else val
    s = str(val).strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%m/%d/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def _normalise_status(val) -> Optional[StatusEnum]:
    if val is None:
        return None
    mapping = {
        "confirmed": StatusEnum.Confirmed,
        "definite": StatusEnum.Confirmed,
        "possible": StatusEnum.Possible,
        "probable": StatusEnum.Possible,
        "delayed": StatusEnum.Possible,
    }
    return mapping.get(str(val).strip().lower())


def _backup_existing_db():
    """Copy the current tracker.db aside before import clears it, so a bad import is recoverable."""
    db_path = DATA_DIR / "tracker.db"
    if not db_path.exists():
        return
    ts = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    backup_path = DATA_DIR / f"tracker.db.bak-{ts}"
    shutil.copy2(db_path, backup_path)
    print(f"Backed up existing database to {backup_path.name}")


def import_xlsx(path: str):
    _backup_existing_db()
    init_db()
    wb = load_workbook(path, data_only=True)

    if "Tracker" in wb.sheetnames:
        ws = wb["Tracker"]
    else:
        ws = wb.active

    rows = list(ws.iter_rows(values_only=True))

    # Detect header row: look for a row containing "Assignee" or "Person"
    header_row_idx = None
    for i, row in enumerate(rows):
        row_strs = [str(c).strip().lower() if c else "" for c in row]
        if any(h in row_strs for h in ("assignee", "person", "account")):
            header_row_idx = i
            break

    if header_row_idx is None:
        # Fallback: assume row 3 (0-indexed) = row 4 (1-indexed)
        header_row_idx = 3

    data_rows = rows[header_row_idx + 1:]

    assignments = []
    last_person = None

    for row in data_rows:
        # Columns A–H = indices 0–7
        raw_person = row[0] if len(row) > 0 else None
        raw_account = row[1] if len(row) > 1 else None
        raw_sku = row[2] if len(row) > 2 else None
        raw_status = row[3] if len(row) > 3 else None
        raw_start = row[4] if len(row) > 4 else None
        raw_end = row[5] if len(row) > 5 else None
        raw_notes = row[6] if len(row) > 6 else None

        # Carry-down person
        person_str = str(raw_person).strip() if raw_person else ""
        if person_str:
            last_person = person_str
        person = last_person

        # Skip rows with blank Account
        account_str = str(raw_account).strip() if raw_account else ""
        if not account_str:
            continue

        sku = str(raw_sku).strip() if raw_sku else ""
        status = _normalise_status(raw_status)
        if status is None:
            continue  # skip rows with unrecognised status

        start_date = _parse_date(raw_start)
        end_date = _parse_date(raw_end)
        notes = str(raw_notes).strip() if raw_notes else ""

        effort = derive_effort(sku, notes)
        product = extract_product(sku)

        assignments.append(Assignment(
            person=person,
            account=account_str,
            product=product,
            status=status,
            start_date=start_date,
            end_date=end_date,
            notes=notes or None,
            effort=effort,
        ))

    distinct_people = len({a.person for a in assignments})

    with Session(engine) as session:
        session.exec(delete(Assignment))
        session.commit()
        for a in assignments:
            session.add(a)
        session.commit()

    print(f"Imported {len(assignments)} assignments.")
    print(f"Distinct people: {distinct_people}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.import_excel <path-to-xlsx>")
        sys.exit(1)
    import_xlsx(sys.argv[1])
