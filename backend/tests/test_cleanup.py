"""One-off startup migrations: they run on live data, so decided rows must survive."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.db import engine, init_db
from app.models import Application, Job, JobAnalysis, JobStatus
from app.pipeline import cleanup
from app.pipeline.normalize import fingerprint

_T0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
_counter = 0


def _job(db, title="Security Engineer", company="Acme", location="Berlin",
         status=None, analysed=False, age=0, fp=None):
    global _counter
    _counter += 1
    job = Job(
        external_id=f"ext-{_counter}", source="t", title=title, company=company,
        location=location, first_seen=_T0 + timedelta(days=age),
        fingerprint=fp or fingerprint(title, company, location),
    )
    db.add(job)
    db.flush()
    if status:
        db.add(Application(job_id=job.id, status=status))
    if analysed:
        db.add(JobAnalysis(job_id=job.id))
    db.commit()
    return job.id


def _ids(db):
    return {i for (i,) in db.query(Job.id).all()}


def _run(func):
    with engine.begin() as connection:
        return func(connection)


def test_collapse_keeps_all_decided_and_drops_auto_copies(db):
    applied = _job(db, status=JobStatus.APPLIED)
    ignored = _job(db, status=JobStatus.IGNORED)
    _job(db, status=JobStatus.NEW)
    _job(db, status=JobStatus.SYSTEM_REJECTED, analysed=True)
    assert _run(cleanup.collapse_duplicates) == 2
    db.expire_all()
    assert _ids(db) == {applied, ignored}


def test_collapse_without_decided_keeps_the_analysed_copy(db):
    _job(db, status=JobStatus.NEW, age=0)
    analysed = _job(db, status=JobStatus.SYSTEM_REJECTED, analysed=True, age=5)
    assert _run(cleanup.collapse_duplicates) == 1
    db.expire_all()
    assert _ids(db) == {analysed}
    assert db.query(JobAnalysis).count() == 1


def test_collapse_without_analysis_keeps_oldest(db):
    _job(db, age=3)
    oldest = _job(db, age=1)
    _job(db, age=2)
    assert _run(cleanup.collapse_duplicates) == 2
    db.expire_all()
    assert _ids(db) == {oldest}


def test_distinct_jobs_are_not_collapsed(db):
    a = _job(db, title="IT Security Engineer", company="HelloFresh", location="Berlin")
    b = _job(db, title="SOC Analyst", company="HelloFresh", location="Berlin")
    assert _run(cleanup.collapse_duplicates) == 0
    db.expire_all()
    assert _ids(db) == {a, b}


def test_drop_interested_removes_only_interested(db):
    gone = _job(db, title="A", status="interested")
    keep_new = _job(db, title="B", status=JobStatus.NEW)
    keep_applied = _job(db, title="C", status=JobStatus.APPLIED)
    bare = _job(db, title="D")
    assert _run(cleanup.drop_interested) == 1
    db.expire_all()
    assert _ids(db) == {keep_new, keep_applied, bare}
    assert gone not in _ids(db)
    assert db.query(Application).count() == 2


def test_init_db_twice_is_a_no_op(db):
    _job(db, title="Dup", status=JobStatus.NEW, age=0)
    _job(db, title="Dup", status=JobStatus.NEW, age=1)
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM schema_migration WHERE name LIKE '2026-12-%'"))
    init_db()
    db.expire_all()
    assert db.query(Job).filter(Job.title == "Dup").count() == 1

    _job(db, title="Other", status=JobStatus.NEW, age=0)
    _job(db, title="Other", status=JobStatus.NEW, age=1)
    init_db()
    db.expire_all()
    assert db.query(Job).filter(Job.title == "Other").count() == 2
