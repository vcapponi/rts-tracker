import calendar
import re
from datetime import date, timedelta
from typing import Optional


def extract_product(sku: str) -> str:
    """Extract the product name from a SKU string.

    Examples:
      "RSA 6M PT Vault" → "Vault"
      "RSE 3M FT TFE"   → "TFE"
      "A&A Vault"        → "A&A Vault"
      "RSA T&M"          → "T&M"
    """
    s = sku.strip()
    # A&A engagements keep their full identifier as the product
    if re.match(r'^A&A', s, re.IGNORECASE):
        return s
    # Iteratively strip known non-product prefix tokens
    token_patterns = [
        r'^RS[AEXx]\s+',                  # RSA, RSE, RSx
        r'^RDA?\s+',                       # RDA
        r'^\d[\d.]*M(?:/[\d\w]+)?\s*',    # 6M, 1.5M, 2M/1Yr
        r'^[xX]\w*M\s*',                   # xM
        r'^(FT|PT)\s*',                    # FT, PT
        r'^\d+H\s*',                       # 2H (hours allocation)
        r'^\?\?\?\s*',                     # ??? placeholder
    ]
    changed = True
    while changed:
        changed = False
        for pat in token_patterns:
            new_s = re.sub(pat, '', s, flags=re.IGNORECASE).strip()
            if new_s != s:
                s = new_s
                changed = True
                break
    return s or 'Unknown'


def end_of_month(m: date) -> date:
    last_day = calendar.monthrange(m.year, m.month)[1]
    return date(m.year, m.month, last_day)


def is_active_in_month(start_date: Optional[date], end_date: Optional[date], m: date) -> bool:
    """A missing end date means the assignment is ongoing."""
    if start_date is None:
        return False
    if end_date is not None and end_date < start_date:
        return False
    return start_date <= end_of_month(m) and (end_date is None or end_date >= m)


def derive_effort(sku: str, notes: str) -> float:
    n = (notes or "").strip()

    # Rule 1: ~N% or N-M%
    m = re.search(r"~(\d+(?:\.\d+)?)\s*%", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 100, 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*[-–]\s*(\d+(?:\.\d+)?)\s*%", n, re.IGNORECASE)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return round((lo + hi) / 2 / 100, 2)

    # Rule 2: time expressions
    m = re.search(r"(\d+(?:\.\d+)?)\s*days?\s*/\s*week", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 5, 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*days?\s*/\s*month", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 21, 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*hrs?\s*/\s*(?:week|wk)", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 40, 2)
    m = re.search(r"(\d+(?:\.\d+)?)hrs?/wk", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 40, 2)
    m = re.search(r"(\d+(?:\.\d+)?)\s*hrs?\s*/\s*month", n, re.IGNORECASE)
    if m:
        return round(float(m.group(1)) / 160, 2)

    # Rule 3: SKU contains FT
    if "FT" in sku.upper():
        return 1.0

    # Rule 4: SKU contains PT
    if "PT" in sku.upper():
        return 0.5

    return 0.5


FULL_TIME_HOURS = 40


def working_days(start: date, end: date) -> list[date]:
    """Monday to Friday, both ends included."""
    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
    return [d for d in days if d.weekday() < 5]


def load_on(assignments: list, day: date) -> float:
    """Total effort on a day. Assignments with impossible dates count as nothing."""
    return sum(
        a.get("effort", 0.5)
        for a in assignments
        if a["start_date"] and a["start_date"] <= day
        and (a["end_date"] is None or day <= a["end_date"])
    )


def on_leave(leave: list, day: date) -> bool:
    return any(item["start_date"] <= day <= item["end_date"] for item in leave)


def _by_person(rows: list) -> dict[str, list]:
    grouped: dict[str, list] = {}
    for row in rows:
        grouped.setdefault(row["person"], []).append(row)
    return grouped


def utilisation_matrix(
    assignments: list,
    months: list[date],
    people: Optional[dict[str, float]] = None,
    leave: Optional[list] = None,
) -> dict:
    """
    Average utilisation per person per month, over the working days they are
    not on leave. 100 means their own working hours are exactly filled.

    `people` maps names to weekly hours (full time when not listed). A month
    spent entirely on leave is None.

    Returns {people: [...], months: [...ISO strings], matrix: {person: [pct, ...]}}
    """
    people = people or {}
    work, away = _by_person(assignments), _by_person(leave or [])
    names = sorted(set(people) | set(work))
    matrix: dict[str, list] = {}

    for name in names:
        capacity = people.get(name, FULL_TIME_HOURS) / FULL_TIME_HOURS
        row: list[Optional[int]] = []
        for m in months:
            active = [a for a in work.get(name, []) if is_active_in_month(a["start_date"], a["end_date"], m)]
            days = [d for d in working_days(m, end_of_month(m)) if not on_leave(away.get(name, []), d)]
            if not days:
                row.append(None)
                continue
            row.append(round(sum(load_on(active, d) for d in days) / len(days) / capacity * 100))
        matrix[name] = row

    return {
        "people": names,
        "months": [m.isoformat() for m in months],
        "matrix": matrix,
    }


def availability(
    assignments: list, people: dict[str, float], leave: list, start: date, end: date
) -> list[dict]:
    """
    How free each person is between two dates, as a percentage of a full-time
    week. Leave days count as not free. Most available people come first.
    """
    work, away = _by_person(assignments), _by_person(leave)
    days = working_days(start, end)
    result = []
    for name in sorted(set(people) | set(work)):
        capacity = people.get(name, FULL_TIME_HOURS) / FULL_TIME_HOURS
        free, leave_days = [], 0
        for day in days:
            if on_leave(away.get(name, []), day):
                leave_days += 1
                free.append(0.0)
            else:
                free.append(max(0.0, capacity - load_on(work.get(name, []), day)))
        result.append({
            "person": name,
            "average_free": round(sum(free) / len(free) * 100) if free else 0,
            "lowest_free": round(min(free) * 100) if free else 0,
            "leave_days": leave_days,
        })
    return sorted(result, key=lambda r: (-r["average_free"], r["person"]))
