from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class StatusEnum(str, Enum):
    Confirmed = "Confirmed"
    Possible = "Possible"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Assignment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    person: str
    account: str
    product: str
    status: StatusEnum
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None
    effort: float = 0.5
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)


class Person(SQLModel, table=True):
    name: str = Field(primary_key=True)
    weekly_hours: float = 40  # 40 hours = full time


class Leave(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    person: str = Field(index=True)
    start_date: date
    end_date: date
    notes: Optional[str] = None


class Change(SQLModel, table=True):
    """One undoable step; `entries` is JSON written by app/history.py."""
    id: Optional[int] = Field(default=None, primary_key=True)
    created_at: datetime = Field(default_factory=_utcnow)
    summary: str
    entries: str
    undone: bool = False
