"""Domain models.

Two kinds of structures live here:

* Pydantic models that mirror the JSON payload returned by the college API.
* Lightweight ``dataclass`` structures used by the diff engine and formatter
  so that the core logic never depends on the persistence layer.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict, Field


class Bell(BaseModel):
    """A single bell (lesson time slot)."""

    model_config = ConfigDict(extra="ignore")

    lesson: int
    start: str
    end: str


class Lesson(BaseModel):
    """A single lesson entry as returned by the API.

    ``highlighted`` is only present in the payload when it is ``True``; in every
    other object the key is absent, hence the ``False`` default.
    """

    model_config = ConfigDict(extra="ignore")

    day: int
    lesson: int
    group: str
    subject: str
    teacher: str
    room: str = ""
    subgroup: int = 0
    highlighted: bool = False


class ScheduleResponse(BaseModel):
    """Full schedule response."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    week_start: str = Field(alias="weekStart")
    filename: str = ""
    is_example: bool = Field(default=False, alias="isExample")
    weeks: list[str] = Field(default_factory=list)
    groups: list[str] = Field(default_factory=list)
    bells: list[Bell] = Field(default_factory=list)
    lessons: list[Lesson] = Field(default_factory=list)


@dataclass(frozen=True, slots=True)
class LessonSnapshot:
    """Flattened lesson representation used for storage and diffing."""

    lesson: int
    subgroup: int
    subject: str
    teacher: str
    room: str
    highlighted: bool = False


@dataclass(frozen=True, slots=True)
class LessonChange:
    """A single detected change for a ``(lesson, subgroup)`` slot."""

    kind: str  # "removed" | "added" | "modified"
    lesson: int
    subgroup: int
    old: LessonSnapshot | None = None
    new: LessonSnapshot | None = None
    changed_fields: tuple[str, ...] = field(default_factory=tuple)
