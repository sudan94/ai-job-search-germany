"""One-off data clean-ups, run once each at startup (see `db._PY_MIGRATIONS`).

They run on the live database, so the one invariant is: a job whose
application is applied, rejected or ignored is never deleted or altered.
"""

from __future__ import annotations

import logging

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.pipeline.normalize import fingerprint

logger = logging.getLogger(__name__)

#: Application statuses that mean "I decided something" - these rows are untouchable.
_DECIDED = ("applied", "rejected", "ignored")


def refingerprint_all(connection: Connection) -> int:
    """Recompute `job.fingerprint` for every row with the current algorithm."""
    rows = connection.execute(text("SELECT id, title, company, location FROM job")).all()
    changed = 0
    for job_id, title, company, location in rows:
        new = fingerprint(title or "", company or "", location or "")
        result = connection.execute(
            text("UPDATE job SET fingerprint = :fp WHERE id = :id AND fingerprint IS NOT :fp"),
            {"fp": new, "id": job_id},
        )
        changed += result.rowcount or 0
    return changed


def collapse_duplicates(connection: Connection) -> int:
    """Delete duplicate job rows per fingerprint; return how many were deleted.

    Decided rows (applied/rejected/ignored) are always kept.  If a group has any,
    every other copy goes; otherwise the best single copy stays (one with an
    analysis, then the oldest first_seen).
    """
    rows = connection.execute(
        text(
            "SELECT j.id, j.fingerprint, a.status, "
            "EXISTS (SELECT 1 FROM job_analysis ja WHERE ja.job_id = j.id), j.first_seen "
            "FROM job j LEFT JOIN application a ON a.job_id = j.id "
            "WHERE j.fingerprint IS NOT NULL AND j.fingerprint != ''"
        )
    ).all()
    groups: dict[str, list[tuple]] = {}
    for row in rows:
        groups.setdefault(row[1], []).append(row)

    to_delete: list[int] = []
    for members in groups.values():
        if len(members) < 2:
            continue
        decided = [m for m in members if m[2] in _DECIDED]
        auto = [m for m in members if m[2] not in _DECIDED]
        if decided:
            to_delete.extend(m[0] for m in auto)
        elif auto:
            # analysed first, then oldest first_seen, then lowest id
            auto.sort(key=lambda m: (0 if m[3] else 1, str(m[4]), m[0]))
            to_delete.extend(m[0] for m in auto[1:])

    for job_id in to_delete:
        connection.execute(text("DELETE FROM job WHERE id = :id"), {"id": job_id})
    return len(to_delete)


def drop_interested(connection: Connection) -> int:
    """Delete jobs whose application status is 'interested' (the status is retired)."""
    ids = connection.execute(
        text("SELECT job_id FROM application WHERE status = 'interested'")
    ).scalars().all()
    for job_id in ids:
        connection.execute(text("DELETE FROM job WHERE id = :id"), {"id": job_id})
    return len(ids)
