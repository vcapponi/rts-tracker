from datetime import date, datetime, timezone
from io import BytesIO
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from app import db
from app.db import get_session
from app.history import ChangeSet, undo
from app.import_excel import ImportPlan, apply_import, plan_import
from app.models import Assignment, Change, Leave, Person, StatusEnum
from app.rules import availability, utilisation_matrix
from app.schemas import (
    AssignmentIn, AssignmentPatch, LeaveIn, PersonIn, PersonPatch, check_date_order,
)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024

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


def _deleted(change_id: Optional[int]) -> Response:
    """An empty reply carrying the change id, so the page can offer Undo."""
    return Response(status_code=204, headers={"X-Change-Id": str(change_id)})


@router.post("/assignments", status_code=201)
def create_assignment(body: AssignmentIn, session: Session = Depends(get_session)):
    change = ChangeSet(session, f"Added {body.person} / {body.account}")
    a = Assignment(**{**body.model_dump(), "person": change.ensure_person(body.person)})
    change.add(a)
    change.commit()
    return _assignment_dict(a)


@router.patch("/assignments/{id}")
def update_assignment(id: int, body: AssignmentPatch, session: Session = Depends(get_session)):
    a = session.get(Assignment, id)
    if not a:
        raise HTTPException(404, "Not found")
    values = body.model_dump(exclude_unset=True)
    if "start_date" in values or "end_date" in values:
        try:
            check_date_order(values.get("start_date", a.start_date), values.get("end_date", a.end_date))
        except ValueError as e:
            raise HTTPException(422, str(e))
    change = ChangeSet(session, f"Edited {a.person} / {a.account}")
    if "person" in values:
        values["person"] = change.ensure_person(values["person"])
    change.update(a, **values, updated_at=datetime.now(timezone.utc))
    change.commit()
    return _assignment_dict(a)


@router.delete("/assignments/{id}", status_code=204)
def delete_assignment(id: int, session: Session = Depends(get_session)):
    a = session.get(Assignment, id)
    if not a:
        raise HTTPException(404, "Not found")
    change = ChangeSet(session, f"Deleted {a.person} / {a.account}")
    change.delete(a)
    return _deleted(change.commit())


# --- People and leave ---

@router.get("/people")
def list_people(session: Session = Depends(get_session)):
    leave = session.exec(select(Leave).order_by(Leave.start_date)).all()
    return [
        {
            "name": p.name,
            "weekly_hours": p.weekly_hours,
            "leave": [item.model_dump() for item in leave if item.person == p.name],
        }
        for p in session.exec(select(Person).order_by(Person.name)).all()
    ]


@router.post("/people", status_code=201)
def create_person(body: PersonIn, session: Session = Depends(get_session)):
    names = {p.name.casefold() for p in session.exec(select(Person)).all()}
    if body.name.casefold() in names:
        raise HTTPException(409, f"{body.name} is already in the list")
    change = ChangeSet(session, f"Added person {body.name}")
    change.add(Person(**body.model_dump()))
    change.commit()
    return body


# Names may contain "/", hence the :path converters.
@router.patch("/people/{person:path}")
def update_person(person: str, body: PersonPatch, session: Session = Depends(get_session)):
    p = session.get(Person, person)
    if not p:
        raise HTTPException(404, "Not found")
    change = ChangeSet(session, f"Changed working hours of {p.name}")
    change.update(p, weekly_hours=body.weekly_hours)
    change.commit()
    return {"name": p.name, "weekly_hours": p.weekly_hours}


@router.delete("/people/{person:path}", status_code=204)
def delete_person(person: str, session: Session = Depends(get_session)):
    p = session.get(Person, person)
    rows = [
        row for model in (Assignment, Leave)
        for row in session.exec(select(model).where(model.person == person)).all()
    ]
    if not rows and not p:
        raise HTTPException(404, "Not found")
    change = ChangeSet(session, f"Removed {person} and everything assigned to them")
    for row in rows + ([p] if p else []):
        change.delete(row)
    return _deleted(change.commit())


@router.post("/leave", status_code=201)
def create_leave(body: LeaveIn, session: Session = Depends(get_session)):
    change = ChangeSet(session, f"Added leave for {body.person}")
    item = Leave(**{**body.model_dump(), "person": change.ensure_person(body.person)})
    change.add(item)
    change.commit()
    session.refresh(item)
    return item


@router.delete("/leave/{id}", status_code=204)
def delete_leave(id: int, session: Session = Depends(get_session)):
    item = session.get(Leave, id)
    if not item:
        raise HTTPException(404, "Not found")
    change = ChangeSet(session, f"Deleted leave for {item.person}")
    change.delete(item)
    return _deleted(change.commit())


# --- History ---

@router.get("/history")
def list_history(session: Session = Depends(get_session)):
    changes = session.exec(select(Change).order_by(Change.id.desc()).limit(50)).all()
    return [
        {
            "id": c.id, "summary": c.summary, "undone": c.undone,
            "created_at": c.created_at.replace(tzinfo=timezone.utc).isoformat(),
        }
        for c in changes
    ]


@router.post("/history/{id}/undo", status_code=204)
def undo_change(id: int, session: Session = Depends(get_session)):
    undo(session, id)


# --- Excel import ---

def _read_upload(file: UploadFile, session: Session) -> ImportPlan:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "The file is larger than 10 MB")
    try:
        return plan_import(session, BytesIO(content))
    except Exception:  # openpyxl raises many error types on bad files
        raise HTTPException(422, "Could not read this file. Please choose an .xlsx workbook.")


@router.post("/import/preview")
def preview_import(file: UploadFile = File(), session: Session = Depends(get_session)):
    return _read_upload(file, session).as_dict()


@router.post("/import/apply")
def run_import(
    file: UploadFile = File(),
    fingerprint: str = Form(),
    session: Session = Depends(get_session),
):
    plan = _read_upload(file, session)
    if plan.as_dict()["fingerprint"] != fingerprint:
        raise HTTPException(409, "The data has changed since the preview. Please preview again.")
    db.backup_before_import()
    added, updated = len(plan.added), len(plan.updated)
    return {"change_id": apply_import(session, plan), "added": added, "updated": updated}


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


def _planning_data(session: Session, confirmed_only: bool) -> tuple[list, dict, list]:
    query = select(Assignment)
    if confirmed_only:
        query = query.where(Assignment.status == StatusEnum.Confirmed)
    assignments = [_as_rules_dict(a) for a in session.exec(query).all()]
    people = {p.name: p.weekly_hours for p in session.exec(select(Person)).all()}
    leave = [item.model_dump() for item in session.exec(select(Leave)).all()]
    return assignments, people, leave


@router.get("/views/capacity")
def view_capacity(
    start: Optional[str] = Query(None, pattern=r"^(19|20)\d\d-(0[1-9]|1[0-2])$"),
    months: int = Query(12, ge=1, le=36),
    confirmed_only: bool = False,
    session: Session = Depends(get_session),
):
    assignments, people, leave = _planning_data(session, confirmed_only)
    month_list = _month_range(start or date.today().strftime("%Y-%m"), months)
    return utilisation_matrix(assignments, month_list, people, leave)


@router.get("/views/free")
def view_free(
    start: date,
    end: date,
    confirmed_only: bool = False,
    session: Session = Depends(get_session),
):
    if end < start:
        raise HTTPException(422, "The end date must not be before the start date")
    if (end - start).days > 366:
        raise HTTPException(422, "Please choose a period of one year or less")
    assignments, people, leave = _planning_data(session, confirmed_only)
    return availability(assignments, people, leave, start, end)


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
