"""Read-only market insights for the dashboard."""

from __future__ import annotations

from collections import Counter
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db
from app.models import Job, JobAnalysis
from app.pipeline.cities import CITIES, city_of
from app.schemas import BarrierCity, BarrierOut, BarrierQuote, BarrierSource

router = APIRouter(prefix="/api/stats", tags=["insights"])

MIN_CONFIDENCE = 0.5
MAX_QUOTES = 4
QUOTE_LEN = 160


def language_class(analysis: JobAnalysis | None) -> Literal["german", "english", "unknown"]:
    """Classify a job; low-confidence guesses count as unknown.

    A NULL confidence counts as confident: heuristic verdicts always set it.
    """
    if analysis is None or analysis.german_required is None:
        return "unknown"
    conf = analysis.language_confidence
    if conf is not None and conf < MIN_CONFIDENCE:
        return "unknown"
    if analysis.german_required is True:
        return "german"
    if analysis.working_language not in (None, "", "unknown"):
        return "english"
    return "unknown"


def _source_label(job: Job) -> str:
    if job.source == "jsearch":
        return str(job.raw.get("publisher") or "") or "JSearch"
    return job.source


@router.get("/language-barrier", response_model=BarrierOut)
def language_barrier(db: Session = Depends(get_db)) -> BarrierOut:
    jobs = db.scalars(
        select(Job).options(selectinload(Job.analysis)).order_by(Job.first_seen.desc(), Job.id.desc())
    ).all()

    totals = Counter()
    per_city: dict[str, Counter] = {}
    sources: Counter = Counter()
    quotes: list[BarrierQuote] = []
    seen_quotes: set[str] = set()
    no_city = 0

    for job in jobs:  # newest first
        cls = language_class(job.analysis)
        totals[cls] += 1
        sources[_source_label(job)] += 1
        city = city_of(job.location or "")
        if city is None or city not in CITIES:
            no_city += 1
        else:
            per_city.setdefault(city, Counter())[cls] += 1
        if cls == "german" and len(quotes) < MAX_QUOTES:
            text = (job.analysis.language_evidence or "").strip()[:QUOTE_LEN].strip()
            if text and text not in seen_quotes:
                seen_quotes.add(text)
                quotes.append(BarrierQuote(text=text, title=job.title, company=job.company))

    cities = [
        BarrierCity(
            city=name,
            lat=CITIES[name][0],
            lon=CITIES[name][1],
            german=c["german"],
            english=c["english"],
            unknown=c["unknown"],
        )
        for name, c in per_city.items()
    ]
    cities.sort(key=lambda c: (-(c.german + c.english + c.unknown), c.city))

    known = totals["german"] + totals["english"]
    stamps = [j.first_seen for j in jobs]
    return BarrierOut(
        total=len(jobs),
        german=totals["german"],
        english=totals["english"],
        unknown=totals["unknown"],
        german_share=totals["german"] / known if known else None,
        no_city=no_city,
        cities=cities,
        quotes=quotes,
        sources=[BarrierSource(name=n, count=c) for n, c in sorted(sources.items(), key=lambda x: (-x[1], x[0]))],
        first_seen_min=min(stamps) if stamps else None,
        first_seen_max=max(stamps) if stamps else None,
    )
