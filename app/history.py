"""Change history: records what each edit did so that it can be undone."""
import json
from typing import Optional

from fastapi import HTTPException
from pydantic_core import to_jsonable_python
from sqlmodel import Session, select

from app.models import Assignment, Change, Leave, Person

TABLES = {"assignment": Assignment, "person": Person, "leave": Leave}
_TIMESTAMPS = {"created_at", "updated_at"}


def _snapshot(obj) -> dict:
    return to_jsonable_python({f: getattr(obj, f) for f in type(obj).model_fields})


def _same(a: dict, b: dict) -> bool:
    return all(a.get(k) == b.get(k) for k in (a.keys() | b.keys()) - _TIMESTAMPS)


class ChangeSet:
    """A group of edits that is saved, and can be undone, as one step."""

    def __init__(self, session: Session, summary: str):
        self.session = session
        self.summary = summary
        self.entries: list[dict] = []

    def _record(self, obj, before: Optional[dict], after: Optional[dict]):
        self.entries.append({"table": obj.__tablename__, "before": before, "after": after})

    def add(self, obj):
        self.session.add(obj)
        self.session.flush()
        self._record(obj, None, _snapshot(obj))

    def update(self, obj, **values):
        before = _snapshot(obj)
        for field, value in values.items():
            setattr(obj, field, value)
        self.session.add(obj)
        self.session.flush()
        after = _snapshot(obj)
        if not _same(before, after):
            self._record(obj, before, after)

    def delete(self, obj):
        self._record(obj, _snapshot(obj), None)
        self.session.delete(obj)
        self.session.flush()

    def ensure_person(self, name: str) -> str:
        """Return the stored spelling of a name, adding the person if they are new."""
        name = " ".join(name.split())
        for person in self.session.exec(select(Person)).all():
            if person.name.casefold() == name.casefold():
                return person.name
        self.add(Person(name=name))
        return name

    def commit(self) -> Optional[int]:
        change = None
        if self.entries:
            change = Change(summary=self.summary, entries=json.dumps(self.entries))
            self.session.add(change)
        self.session.commit()
        return change.id if change else None


def undo(session: Session, change_id: int):
    change = session.get(Change, change_id)
    if not change:
        raise HTTPException(404, "Not found")
    if change.undone:
        raise HTTPException(409, "This change has already been undone")

    new_people = []
    for entry in reversed(json.loads(change.entries)):
        model = TABLES[entry["table"]]
        before, after = entry["before"], entry["after"]
        key = "name" if model is Person else "id"
        current = session.get(model, (after or before)[key])

        if after is None:
            _restore(session, model, before, current)
        elif model is Person and before is None:
            new_people.append((current, after))
        elif current is None or not _same(_snapshot(current), after):
            session.rollback()
            raise HTTPException(409, "Cannot undo: this has been changed again since")
        elif before is None:
            session.delete(current)
        else:
            for field, value in model.model_validate(before):
                setattr(current, field, value)
            session.add(current)
    session.flush()

    # Remove people this change introduced, unless something else now uses them.
    for person, after in new_people:
        if person is None or not _same(_snapshot(person), after):
            continue
        in_use = any(
            session.exec(select(m).where(m.person == person.name)).first()
            for m in (Assignment, Leave)
        )
        if not in_use:
            session.delete(person)
    session.flush()

    # Anyone named on restored work must be in the people list.
    for entry in json.loads(change.entries):
        name = (entry["before"] or {}).get("person")
        if name and session.get(Person, name) is None:
            session.add(Person(name=name))
            session.flush()

    change.undone = True
    session.add(change)
    session.commit()


def _restore(session: Session, model, before: dict, current):
    if current is not None:
        if model is Person:  # already re-added since: keep the newer record
            return
        before = {**before, "id": None}  # SQLite reused the old id
    session.add(model.model_validate(before))
