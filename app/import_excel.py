"""
Usage: python -m app.import_excel <path-to-xlsx>
"""
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Optional

from openpyxl import load_workbook
from sqlmodel import Session, select

from app import db
from app.history import ChangeSet
from app.models import Assignment, Person, StatusEnum
from app.rules import derive_effort, extract_product


_EMPTY_VALUES = ("none", "null", "n/a", "-", "tbd")
_ONGOING_VALUES = ("present", "ongoing", "current", "now")


def _parse_date(val) -> Optional[date]:
    if val is None:
        return None
    if isinstance(val, (date, datetime)):
        return val.date() if isinstance(val, datetime) else val
    s = str(val).strip()
    if not s or s.lower() in _EMPTY_VALUES or s.lower() in _ONGOING_VALUES:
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


# Negated or unfinished wording, checked first so that e.g. "Unconfirmed" or
# "Inactive" isn't mistaken for "Confirmed" or "Active".
_NOT_CONFIRMED = re.compile(
    r"\b(?:un|in|non)[\s-]?(?:confirm|active|complete|committed|delivered|signed|finished)"
    r"|\b(?:not|to be|pending|awaiting|lost)\b"
)
_CONFIRMED = re.compile(
    r"\b(?:confirm\w*|definite(?:ly)?|closed|won|active|committed|delivered|signed"
    r"|in[\s-]progress|completed?|done|finished)\b"
)


def _normalise_status(val) -> StatusEnum:
    s = str(val or "").strip().lower()
    if _CONFIRMED.search(s) and not _NOT_CONFIRMED.search(s):
        return StatusEnum.Confirmed
    return StatusEnum.Possible


MAX_EFFORT = 2.0


def _parse_effort(val) -> Optional[float]:
    """Read an allocation as a fraction (1.0 = 100%), or None if it makes no sense.

    Plain numbers up to 2 are fractions, as in the app's own export (1.5 = 150%);
    larger ones are percentages (50 = 50%).
    """
    if val is None or isinstance(val, bool):
        return None
    s = str(val).strip()
    is_percentage = s.endswith("%")
    try:
        f = float(s.rstrip("%").strip())
    except ValueError:
        return None
    if is_percentage or f > MAX_EFFORT:
        f /= 100.0
    return round(f, 2) if 0 <= f <= MAX_EFFORT else None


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
                # Never reuse a column already identified as a different field.
                if k not in col_map and default_idx not in col_map.values():
                    col_map[k] = default_idx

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


def _overlaps(a: Assignment, item: dict) -> bool:
    if not a.start_date or not item["start_date"]:
        return False
    return a.start_date <= (item["end_date"] or date.max) and item["start_date"] <= (a.end_date or date.max)


def _match_existing(items: list[dict], existing: list[Assignment]) -> dict[int, Assignment]:
    """Pair imported rows with stored assignments, returned as {item index: assignment}.

    Rows only ever pair up for the same person, account and product, strictest
    rule first: same dates, then same start date, then overlapping dates. The
    looser rules apply only when unambiguous, so a separate engagement (such as
    a later renewal) is added rather than overwriting an earlier one.
    """
    def identity(person, account, product, *_):
        return (person.strip().lower(), account.strip().lower(), product.strip().lower())

    rules = (
        lambda a, i: (a.start_date, a.end_date) == (i["start_date"], i["end_date"]),
        lambda a, i: a.start_date == i["start_date"],
        _overlaps,
    )
    free_items = set(range(len(items)))
    free_existing = list(existing)
    matches: dict[int, Assignment] = {}

    for level, rule in enumerate(rules):
        candidates = {
            n: [
                a for a in free_existing
                if identity(a.person, a.account, a.product)
                == identity(items[n]["person"], items[n]["account"], items[n]["product"])
                and rule(a, items[n])
            ]
            for n in free_items
        }
        for n in sorted(candidates):
            found = candidates[n]
            if level == 0:
                # Exact duplicates are interchangeable: take the first still free.
                found = [a for a in found if a in free_existing][:1]
            elif len(found) != 1 or sum(
                any(a is found[0] for a in other) for other in candidates.values()
            ) != 1:
                continue
            if found:
                matches[n] = found[0]
                free_items.discard(n)
                free_existing = [a for a in free_existing if a is not found[0]]
    return matches


@dataclass
class ImportPlan:
    """What an import would do, worked out before anything is saved."""
    added: list[dict] = field(default_factory=list)
    updated: list[tuple[Assignment, dict]] = field(default_factory=list)
    unchanged: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        result = {
            "added": self.added,
            "updated": [
                {
                    "id": a.id, "person": a.person, "account": a.account, "product": a.product,
                    "changes": {f: {"from": getattr(a, f), "to": v} for f, v in changes.items()},
                }
                for a, changes in self.updated
            ],
            "unchanged": self.unchanged,
            "warnings": self.warnings,
        }
        # Lets the caller confirm that what gets saved is what was previewed.
        payload = json.dumps(result, sort_keys=True, default=str)
        return {**result, "fingerprint": hashlib.sha256(payload.encode()).hexdigest()}


def plan_import(session: Session, source) -> ImportPlan:
    """Read a workbook (a path or an open file) and compare it with the database."""
    ws = _select_sheet(load_workbook(source, data_only=True))

    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return ImportPlan()

    header_row_idx, col_map = _find_header_and_col_map(rows)
    data_rows = rows[header_row_idx + 1 :]

    parsed_assignments = []
    provided = []  # which fields each row actually supplies
    warnings = []
    spellings = {p.name.casefold(): p.name for p in session.exec(select(Person)).all()}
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
        person = " ".join(last_person.split()) if last_person else None

        # Skip rows where person cannot be determined
        if not person:
            continue
        # Use one spelling per person, whatever the capitals
        person = spellings.setdefault(person.casefold(), person)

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
            effort = min(derive_effort(product_raw_str, notes), MAX_EFFORT)
            if raw_effort is not None and str(raw_effort).strip().lower() not in ("", *_EMPTY_VALUES):
                warnings.append(f"{person} / {account_str}: allocation '{raw_effort}' not understood, ignored")
        for label, raw, parsed in (("start", raw_start, start_date), ("end", raw_end, end_date)):
            text = str(raw or "").strip().lower()
            if text and parsed is None and text not in _EMPTY_VALUES + _ONGOING_VALUES:
                warnings.append(f"{person} / {account_str}: {label} date '{raw}' not understood, ignored")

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
        # Blank cells never erase stored values; an explicit "Present" does clear the end date.
        end_text = str(raw_end or "").strip().lower()
        provided.append({
            "status": raw_status is not None and bool(str(raw_status).strip()),
            "start_date": start_date is not None,
            "end_date": end_date is not None or end_text in _ONGOING_VALUES,
            "notes": bool(notes),
            "effort": _parse_effort(raw_effort) is not None,
        })
        if start_date and end_date and end_date < start_date:
            warnings.append(f"{person} / {account_str}: end date {end_date} is before start date {start_date}")

    # Identical rows repeated within the file count once; the last one wins.
    unique_rows = {
        _assignment_key(i["person"], i["account"], i["product"], i["start_date"], i["end_date"]): (i, p)
        for i, p in zip(parsed_assignments, provided)
    }
    parsed_assignments = [i for i, _ in unique_rows.values()]
    provided = [p for _, p in unique_rows.values()]

    plan = ImportPlan(warnings=warnings)
    matches = _match_existing(parsed_assignments, session.exec(select(Assignment)).all())
    for n, item in enumerate(parsed_assignments):
        existing = matches.get(n)
        if existing is None:
            plan.added.append(item)
            continue
        changes = {
            name: item[name]
            for name, supplied in provided[n].items()
            if supplied and getattr(existing, name) != item[name]
        }
        if changes:
            plan.updated.append((existing, changes))
        else:
            plan.unchanged += 1
    return plan


def apply_import(session: Session, plan: ImportPlan) -> Optional[int]:
    """Save a plan as one undoable change; returns the change id."""
    change = ChangeSet(session, f"Imported Excel: {len(plan.added)} added, {len(plan.updated)} updated")
    for item in plan.added:
        person = change.ensure_person(item["person"])
        change.add(Assignment(**{**item, "person": person}))
    for existing, changes in plan.updated:
        change.update(existing, **changes, updated_at=datetime.now(timezone.utc))
    return change.commit()


def import_xlsx(path: str):
    backup = db.backup_before_import()
    if backup:
        print(f"Backed up existing database to {backup.name}")
    db.init_db()
    db.migrate_db()
    with Session(db.engine) as session:
        plan = plan_import(session, path)
        for warning in plan.warnings:
            print(f"Warning: {warning}")
        apply_import(session, plan)
        assignments = session.exec(select(Assignment)).all()
        print(
            f"Import complete: {len(plan.added)} added, {len(plan.updated)} updated,"
            f" {plan.unchanged} unchanged."
        )
        print(f"Total assignments in database: {len(assignments)}")
        print(f"Distinct people: {len({a.person for a in assignments})}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m app.import_excel <path-to-xlsx>")
        sys.exit(1)
    import_xlsx(sys.argv[1])
