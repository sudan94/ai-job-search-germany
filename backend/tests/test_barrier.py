from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.models import Job, JobAnalysis


def test_empty_database(client):
    body = client.get("/api/stats/language-barrier").json()
    assert body["total"] == 0 and body["german_share"] is None and body["cities"] == [] and body["first_seen_min"] is None


def _add(db, n, location, analysis=None, source="arbeitnow", description=None):
    job = Job(
        external_id=f"barrier:{n}",
        source=source,
        title=f"Dev {n}",
        company="Acme",
        location=location,
        description=description if description is not None else ((analysis or {}).get("language_evidence") or ""),
        first_seen=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(days=n),
    )
    db.add(job)
    db.flush()
    if analysis is not None:
        db.add(JobAnalysis(job_id=job.id, **analysis))
    return job


def test_classification_and_counts(client, db):
    _add(db, 1, "Berlin", dict(german_required=True, language_confidence=0.95, language_evidence="Fluent German (C1) is a must"))
    _add(db, 2, "Berlin", dict(german_required=False, working_language="english", language_confidence=0.9))
    _add(db, 3, "München", dict(german_required=True, language_confidence=0.3, language_evidence="judged from detected description language only"))
    _add(db, 4, "Köln")
    _add(db, 5, "Deutschland", dict(german_required=True, language_confidence=0.95, language_evidence="Verhandlungssichere Deutschkenntnisse"))
    db.commit()
    body = client.get("/api/stats/language-barrier").json()
    assert (body["total"], body["german"], body["english"], body["unknown"]) == (5, 2, 1, 2)
    assert body["german_share"] == pytest.approx(2 / 3)
    assert body["no_city"] == 1
    berlin = next(c for c in body["cities"] if c["city"] == "Berlin")
    assert (berlin["german"], berlin["english"], berlin["unknown"]) == (1, 1, 0)
    assert {q["text"] for q in body["quotes"]} == {"Fluent German (C1) is a must", "Verhandlungssichere Deutschkenntnisse"}
    assert body["cities"][0]["city"] == "Berlin"
    assert body["first_seen_min"] is not None and body["first_seen_max"] is not None


def test_paraphrased_evidence_is_not_quoted(client, db):
    _add(db, 1, "Berlin", dict(german_required=True, language_confidence=0.95, language_evidence="Candidates must speak German"),
         description="Wir erwarten  fließend Deutsch.")
    _add(db, 2, "Berlin", dict(german_required=True, language_confidence=0.95, language_evidence="FLUENT german  required"),
         description="Requirements: fluent German required, plus Python.")
    db.commit()
    body = client.get("/api/stats/language-barrier").json()
    assert body["german"] == 2
    assert [q["text"] for q in body["quotes"]] == ["FLUENT german  required"]


def test_language_class_edges_and_sources(client, db):
    from app.routers.insights import language_class

    assert language_class(None) == "unknown"
    assert language_class(JobAnalysis(german_required=True, language_confidence=None)) == "german"
    assert language_class(JobAnalysis(german_required=False, working_language="unknown", language_confidence=0.9)) == "unknown"
    assert language_class(JobAnalysis(german_required=False, working_language="english", language_confidence=None)) == "english"

    job = _add(db, 1, "Berlin", source="jsearch")
    job.raw_json = '{"publisher": "StepStone"}'
    _add(db, 2, "Berlin", source="jsearch")
    db.commit()
    body = client.get("/api/stats/language-barrier").json()
    assert {(s["name"], s["count"]) for s in body["sources"]} == {("StepStone", 1), ("JSearch", 1)}
