from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app.db import get_session
from app.models import Assignment, StatusEnum
from app.rules import utilisation_matrix

router = APIRouter(prefix="/api")


def _assignment_dict(a: Assignment) -> dict:
    return {
        "id": a.id,
        "person": a.person,
        "account": a.account,
        "product": a.product,
        "status": a.status,
        "start_date": a.start_date.isoformat() if a.start_date else None,
        "end_date": a.end_date.isoformat() if a.end_date else None,
        "notes": a.notes,
        "effort": a.effort,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }


def _as_rules_dict(a: Assignment) -> dict:
    return {
        "person": a.person,
        "account": a.account,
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
        product=body["product"],
        status=StatusEnum(body["status"]),
        start_date=_parse_date(body.get("start_date")),
        end_date=_parse_date(body.get("end_date")),
        notes=body.get("notes"),
        effort=float(body.get("effort", 0.5)),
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
    for field in ("person", "account", "product", "status"):
        if field in body and not body[field]:
            raise HTTPException(422, f"Missing required field: {field}")
    if "status" in body:
        _validate_status(body["status"])
    for field in ("person", "account", "product", "notes"):
        if field in body:
            setattr(a, field, body[field])
    start_date = _parse_date(body["start_date"]) if "start_date" in body else a.start_date
    end_date = _parse_date(body["end_date"]) if "end_date" in body else a.end_date
    if "start_date" in body or "end_date" in body:
        _validate_date_order(start_date, end_date)
    if "status" in body:
        a.status = StatusEnum(body["status"])
    a.start_date = start_date
    a.end_date = end_date
    if "effort" in body:
        a.effort = float(body["effort"])
    a.updated_at = datetime.now(timezone.utc)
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


@router.delete("/people/{person}", status_code=204)
def delete_person(person: str, session: Session = Depends(get_session)):
    assignments = session.exec(select(Assignment).where(Assignment.person == person)).all()
    if not assignments:
        raise HTTPException(404, "Not found")
    for a in assignments:
        session.delete(a)
    session.commit()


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


@router.get("/views/capacity")
def view_capacity(
    start: str = Query("2026-02"),
    months: int = Query(16),
    session: Session = Depends(get_session),
):
    assignments = session.exec(select(Assignment)).all()
    month_list = _month_range(start, months)
    return utilisation_matrix([_as_rules_dict(a) for a in assignments], month_list)


@router.get("/views/timeline")
def view_timeline(session: Session = Depends(get_session)):
    status_colours = {
        "Confirmed": {"bg": "#00ca8e", "text": "#000000"},
        "Possible":  {"bg": "#f1fdcd", "text": "#11734b"},
    }
    assignments = session.exec(
        select(Assignment).where(Assignment.start_date != None)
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
    for f in ("person", "account", "product", "status"):
        if not body.get(f):
            raise HTTPException(422, f"Missing required field: {f}")
    _validate_status(body["status"])
    _validate_date_order(_parse_date(body.get("start_date")), _parse_date(body.get("end_date")))


def _validate_status(status):
    if status not in [s.value for s in StatusEnum]:
        raise HTTPException(422, f"Invalid status: {status}")


def _validate_date_order(start_date: Optional[date], end_date: Optional[date]):
    if start_date and end_date and end_date < start_date:
        raise HTTPException(422, "end_date must be >= start_date")
