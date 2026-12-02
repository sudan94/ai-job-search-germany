from __future__ import annotations

from app.models import DismissedJob, Job
from app.pipeline.dedup import store_new_jobs
from app.sources.base import RawJob


def raw(**overrides) -> RawJob:
    defaults = dict(
        source="arbeitnow",
        source_id="python-dev-berlin-123",
        title="Backend Developer (m/w/d)",
        company="Acme GmbH",
        location="Berlin",
        description="We build things with Python.",
    )
    defaults.update(overrides)
    return RawJob(**defaults)


def test_deleted_job_is_not_reimported(client, db):
    store_new_jobs(db, [raw()])
    job = db.query(Job).one()
    assert client.delete(f"/api/jobs/{job.id}").status_code == 204
    assert db.query(DismissedJob).count() == 1
    assert db.query(DismissedJob).one().location == "Berlin"
    result = store_new_jobs(db, [raw()])
    assert result.new_jobs == [] and result.duplicates == 1


def test_deleted_job_reissued_with_new_id_and_variant_title_is_not_reimported(client, db):
    store_new_jobs(db, [raw(source_id="a1", title="Software & DevOps Engineer - AI Automation (m/w/d)")])
    job = db.query(Job).one()
    client.delete(f"/api/jobs/{job.id}")
    result = store_new_jobs(db, [raw(source_id="b2", title="Software & DevOps Engineer - AI Automation (m/w/d).")])
    assert result.new_jobs == []


def test_delete_all_leaves_no_flags(client, db):
    store_new_jobs(db, [raw()])
    client.delete("/api/jobs", params={"confirm": True})
    assert db.query(DismissedJob).count() == 0
    assert len(store_new_jobs(db, [raw()]).new_jobs) == 1
