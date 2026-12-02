import calendar
import re
from datetime import date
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


def utilisation_matrix(assignments: list, months: list[date]) -> dict:
    """
    Per-resource, per-month utilisation percentage: the sum of `effort`
    across a person's assignments active in that month, expressed as a
    percentage (100 = one FTE). Can exceed 100 when a person is overloaded.

    Returns {people: [...], months: [...ISO strings], matrix: {person: [pct, ...]}}
    """
    people = sorted({a["person"] for a in assignments})
    matrix: dict[str, list] = {p: [0.0] * len(months) for p in people}

    for i, m in enumerate(months):
        for a in assignments:
            if is_active_in_month(a.get("start_date"), a.get("end_date"), m):
                matrix[a["person"]][i] += a.get("effort", 0.5)

    for p in people:
        matrix[p] = [round(v * 100) for v in matrix[p]]

    return {
        "people": people,
        "months": [m.isoformat() for m in months],
        "matrix": matrix,
    }
