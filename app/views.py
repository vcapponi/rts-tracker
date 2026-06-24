from datetime import date, datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.db import get_session
from app.models import Assignment, Capacity, RoleEnum, StatusEnum
from app.rules import capacity_view_data, monthly_load_matrix, role

router = APIRouter(prefix="/api")


def _assignment_dict(a: Assignment) -> dict:
    return {
        "id": a.id,
        "person": a.person,
        "account": a.account,
        "sku": a.sku,
        "role": role(a.sku),
        "status": a.status,
        "start_date": a.start_date.isoformat() if a.start_date else None,
        "end_date": a.end_date.isoformat() if a.end_date else None,
        "notes": a.notes,
        "sfdc_link": a.sfdc_link,
        "effort": a.effort,
        "product": a.product,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }


def _as_rules_dict(a: Assignment) -> dict:
    return {
        "person": a.person,
        "account": a.account,
        "sku": a.sku,
        "status": a.status,
        "start_date": a.start_date,
        "end_date": a.end_date,
        "notes": a.notes,
        "effort": a.effort,
    }


# --- Assignments ---

@router.get("/assignments")
def list_assignments(session: Session = Depends(get_session)):
    assignments = session.exec(select(Assignment).order_by(Assignment.person, Assignment.id)).all()
    return [_assignment_dict(a) for a in assignments]


@router.post("/assignments", status_code=201)
def create_assignment(body: dict, session: Session = Depends(get_session)):
    _validate_assignment(body)
    a = Assignment(
        person=body["person"],
        account=body["account"],
        sku=body["sku"],
        status=StatusEnum(body["status"]),
        start_date=_parse_date(body.get("start_date")),
        end_date=_parse_date(body.get("end_date")),
        notes=body.get("notes"),
        sfdc_link=body.get("sfdc_link"),
        effort=float(body.get("effort", 0.5)),
        product=body.get("product"),
    )
    session.add(a)
    session.commit()
    session.refresh(a)
    return _assignment_dict(a)


@router.patch("/assignments/{id}")
def update_assignment(id: int, body: dict, session: Session = Depends(get_session)):
    a = session.get(Assignment, id)
    if not a:
        raise HTTPException(404, "Not found")
    for field in ("person", "account", "sku", "notes", "sfdc_link", "product"):
        if field in body:
            setattr(a, field, body[field])
    if "status" in body:
        a.status = StatusEnum(body["status"])
    if "start_date" in body:
        a.start_date = _parse_date(body["start_date"])
    if "end_date" in body:
        a.end_date = _parse_date(body["end_date"])
    if "effort" in body:
        a.effort = float(body["effort"])
    a.updated_at = datetime.utcnow()
    session.add(a)
    session.commit()
    session.refresh(a)
    return _assignment_dict(a)


@router.delete("/assignments/{id}", status_code=204)
def delete_assignment(id: int, session: Session = Depends(get_session)):
    a = session.get(Assignment, id)
    if not a:
        raise HTTPException(404, "Not found")
    session.delete(a)
    session.commit()


# --- Capacity ---

@router.get("/capacity")
def list_capacity(session: Session = Depends(get_session)):
    rows = session.exec(select(Capacity).order_by(Capacity.role, Capacity.month)).all()
    return [{"id": c.id, "role": c.role, "month": c.month.isoformat(), "max_capacity": c.max_capacity} for c in rows]


@router.put("/capacity")
def upsert_capacity(body: dict, session: Session = Depends(get_session)):
    r = RoleEnum(body["role"])
    m = date.fromisoformat(body["month"])
    cap = float(body["max_capacity"])
    existing = session.exec(
        select(Capacity).where(Capacity.role == r).where(Capacity.month == m)
    ).first()
    if existing:
        existing.max_capacity = cap
        session.add(existing)
    else:
        session.add(Capacity(role=r, month=m, max_capacity=cap))
    session.commit()
    return {"ok": True}


# --- Views ---

def _month_range(start: str, months: int) -> list[date]:
    y, mo = int(start[:4]), int(start[5:7])
    result = []
    for _ in range(months):
        result.append(date(y, mo, 1))
        mo += 1
        if mo > 12:
            mo = 1
            y += 1
    return result


@router.get("/views/monthly-load")
def view_monthly_load(
    start: str = Query("2026-02"),
    months: int = Query(16),
    mode: str = Query("count"),
    session: Session = Depends(get_session),
):
    assignments = session.exec(select(Assignment)).all()
    month_list = _month_range(start, months)
    return monthly_load_matrix([_as_rules_dict(a) for a in assignments], month_list, mode)


@router.get("/views/capacity")
def view_capacity(
    start: str = Query("2026-06"),
    months: int = Query(7),
    mode: str = Query("count"),
    session: Session = Depends(get_session),
):
    assignments = session.exec(select(Assignment)).all()
    capacity_rows = session.exec(select(Capacity)).all()
    month_list = _month_range(start, months)
    cap_dicts = [{"role": c.role, "month": c.month, "max_capacity": c.max_capacity} for c in capacity_rows]
    return capacity_view_data([_as_rules_dict(a) for a in assignments], cap_dicts, month_list, mode)


@router.get("/views/timeline")
def view_timeline(session: Session = Depends(get_session)):
    status_colours = {
        "Definite": {"bg": "#00ca8e", "text": "#000000"},
        "Probable": {"bg": "#60dea9", "text": "#11734b"},
        "Possible": {"bg": "#f1fdcd", "text": "#11734b"},
        "Delayed":  {"bg": "#ffe9f1", "text": "#b10202"},
    }
    assignments = session.exec(
        select(Assignment).where(Assignment.start_date != None).where(Assignment.end_date != None)
        .order_by(Assignment.person, Assignment.start_date)
    ).all()
    return [
        {
            **_assignment_dict(a),
            "colour": status_colours.get(a.status, {}),
        }
        for a in assignments
    ]


# --- Export ---

@router.get("/export.xlsx")
def export_xlsx(session: Session = Depends(get_session)):
    from app.export_excel import build_export
    buf = build_export(session)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=rts_tracker_export.xlsx"},
    )


# --- Helpers ---

def _parse_date(val) -> Optional[date]:
    if not val:
        return None
    if isinstance(val, date):
        return val
    return date.fromisoformat(str(val)[:10])


def _validate_assignment(body: dict):
    for f in ("person", "account", "sku", "status"):
        if not body.get(f):
            raise HTTPException(422, f"Missing required field: {f}")
    if body["status"] not in [s.value for s in StatusEnum]:
        raise HTTPException(422, f"Invalid status: {body['status']}")
    s = _parse_date(body.get("start_date"))
    e = _parse_date(body.get("end_date"))
    if s and e and e < s:
        raise HTTPException(422, "end_date must be >= start_date")
