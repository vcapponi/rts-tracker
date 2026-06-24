from datetime import date, datetime
from enum import Enum
from typing import Optional

from sqlmodel import Field, SQLModel


class StatusEnum(str, Enum):
    Definite = "Definite"
    Probable = "Probable"
    Possible = "Possible"
    Delayed = "Delayed"


class RoleEnum(str, Enum):
    RSA = "RSA"
    RSE = "RSE"


class Assignment(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    person: str
    account: str
    sku: str
    status: StatusEnum
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    notes: Optional[str] = None
    sfdc_link: Optional[str] = None
    effort: float = 0.5
    product: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


class Capacity(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    role: RoleEnum
    month: date
    max_capacity: float
