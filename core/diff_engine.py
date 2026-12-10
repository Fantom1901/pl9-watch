"""Diff engine.

Compares the previous and the freshly fetched snapshot for a single date and
produces a list of :class:`~core.models.LessonChange` objects, honouring the
user's subgroup filter.
"""
from __future__ import annotations

from core.models import LessonChange, LessonSnapshot

# Fields whose change is meaningful enough to trigger a notification. A change
# of ``highlighted`` alone must NOT generate a push notification (spam guard).
_DIFFABLE_FIELDS: tuple[str, ...] = ("subject", "teacher", "room")


def allowed_subgroups(user_subgroup: int) -> tuple[int, ...]:
    """Return the subgroup values visible to a user.

    * ``0`` (All) -> ``(0, 1, 2)``
    * ``1`` or ``2`` -> ``(0, <subgroup>)`` (the whole-group entry plus own one)
    """
    if user_subgroup == 0:
        return (0, 1, 2)
    return (0, user_subgroup)


def filter_for_subgroup(
    lessons: list[LessonSnapshot],
    user_subgroup: int,
) -> list[LessonSnapshot]:
    """Return only the lessons a user with ``user_subgroup`` should see."""
    allowed = allowed_subgroups(user_subgroup)
    return [lesson for lesson in lessons if lesson.subgroup in allowed]


class DiffEngine:
    """Stateless comparator of two lesson snapshots."""

    @classmethod
    def diff(
        cls,
        old_lessons: list[LessonSnapshot],
        new_lessons: list[LessonSnapshot],
        user_subgroup: int,
    ) -> list[LessonChange]:
        """Compare snapshots for a single date.

        Args:
            old_lessons: previous snapshot (already scoped to a date and group).
            new_lessons: freshly fetched snapshot (same scope).
            user_subgroup: subgroup chosen by the user (0 = all).

        Returns:
            A sorted list of changes keyed by ``(lesson, subgroup)``.
        """
        old_map = {
            (lesson.lesson, lesson.subgroup): lesson
            for lesson in filter_for_subgroup(old_lessons, user_subgroup)
        }
        new_map = {
            (lesson.lesson, lesson.subgroup): lesson
            for lesson in filter_for_subgroup(new_lessons, user_subgroup)
        }

        changes: list[LessonChange] = []

        for key, old in old_map.items():
            new = new_map.get(key)
            if new is None:
                changes.append(
                    LessonChange(kind="removed", lesson=key[0], subgroup=key[1], old=old)
                )
                continue
            changed = tuple(
                name
                for name in _DIFFABLE_FIELDS
                if getattr(old, name) != getattr(new, name)
            )
            if changed:
                changes.append(
                    LessonChange(
                        kind="modified",
                        lesson=key[0],
                        subgroup=key[1],
                        old=old,
                        new=new,
                        changed_fields=changed,
                    )
                )

        for key, new in new_map.items():
            if key not in old_map:
                changes.append(
                    LessonChange(kind="added", lesson=key[0], subgroup=key[1], new=new)
                )

        changes.sort(key=lambda change: (change.lesson, change.subgroup))
        return changes
