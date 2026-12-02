"""Validation of everything the API accepts."""
from datetime import date
from typing import Annotated, Optional

from pydantic import BaseModel, BeforeValidator, Field, StringConstraints, model_validator

from app.models import StatusEnum


def _blank_to_none(value):
    return None if isinstance(value, str) and not value.strip() else value


def _collapse_spaces(value):
    return " ".join(value.split()) if isinstance(value, str) else value


Text = Annotated[
    str, BeforeValidator(_collapse_spaces), StringConstraints(min_length=1, max_length=200)
]
OptionalDate = Annotated[Optional[date], BeforeValidator(_blank_to_none)]
Effort = Annotated[float, Field(ge=0, le=2, allow_inf_nan=False)]
WeeklyHours = Annotated[float, Field(ge=1, le=60, allow_inf_nan=False)]


def check_date_order(start: Optional[date], end: Optional[date]):
    if start and end and end < start:
        raise ValueError("The end date must not be before the start date")


class _DateOrder(BaseModel):
    @model_validator(mode="after")
    def _ordered(self):
        check_date_order(self.start_date, self.end_date)
        return self


class AssignmentIn(_DateOrder):
    person: Text
    account: Text
    product: Text
    status: StatusEnum
    start_date: OptionalDate = None
    end_date: OptionalDate = None
    notes: Optional[str] = Field(default=None, max_length=5000)
    effort: Effort = 0.5


class AssignmentPatch(BaseModel):
    # The defaults are never used: only fields present in the request are applied.
    person: Text = ""
    account: Text = ""
    product: Text = ""
    status: StatusEnum = StatusEnum.Possible
    start_date: OptionalDate = None
    end_date: OptionalDate = None
    notes: Optional[str] = Field(default=None, max_length=5000)
    effort: Effort = 0.5


class PersonIn(BaseModel):
    name: Text
    weekly_hours: WeeklyHours = 40


class PersonPatch(BaseModel):
    weekly_hours: WeeklyHours


class LeaveIn(_DateOrder):
    person: Text
    start_date: date
    end_date: date
    notes: Optional[str] = Field(default=None, max_length=1000)
