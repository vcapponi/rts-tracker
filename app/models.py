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
