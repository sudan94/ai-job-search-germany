"""RawJob -> Job, with a stable external id.

The id is what makes re-runs cheap: if we have seen it, we do no work at all.
Prefer the source's own id; otherwise hash normalized title+company+location so
the same posting from two boards or two days collapses to one row.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone

from app.models import Job
from app.pipeline.cities import city_of, is_city
from app.sources.base import RawJob

_WS = re.compile(r"\s+")
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)

#: Title noise that differs between boards for the same role.
_TITLE_NOISE = re.compile(
    r"\b(m\s*[/|]?\s*w\s*[/|]?\s*d|w\s*[/|]?\s*m\s*[/|]?\s*d|all genders|gn|f\s*[/|]?\s*m\s*[/|]?\s*d"
    r"|[mwfdx]\s*[/|,]\s*[mwfdx]\s*[/|,]\s*(?:div|[mwfdx]))\b",
    re.IGNORECASE,
)


def canonical(text: str) -> str:
    text = _TITLE_NOISE.sub(" ", text or "")
    text = _PUNCT.sub(" ", text.lower())
    return _WS.sub(" ", text).strip()


def make_external_id(raw: RawJob) -> str:
    if raw.source_id:
        return f"{raw.source}:{raw.source_id}"
    fingerprint = "|".join(canonical(p) for p in (raw.title, raw.company, raw.location))
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:24]
    return f"hash:{digest}"


_LEGAL_WORDS = {"gmbh", "mbh", "ag", "se", "kg", "kgaa", "co", "ug", "ev", "inc", "ltd", "llc", "bv"}
#: Single letters left over from "e.V." / "B.V.": only dropped at the end of a name.
_LEGAL_TRAILING = {"e", "v", "b"}
_TITLE_SEGMENT = re.compile(r"\s+[-–—|]\s+|\s+in\s+", re.IGNORECASE)


#: "(remote)", "[100% remote]", "Remote (Germany)": bracketed remote markers only.
_REMOTE_MARKER = re.compile(
    r"[(\[][^)\]]*\bremote\b[^)\]]*[)\]]|\bremote\s*[(\[][^)\]]*[)\]]", re.IGNORECASE
)


def _company_core(company: str) -> list[str]:
    words = [w for w in canonical(company).split() if w not in _LEGAL_WORDS]
    while words and words[-1] in _LEGAL_TRAILING:
        words.pop()
    return words


def _clean_title(title: str, company_words: list[str]) -> tuple[str, str]:
    """Return (canonical title without board noise, city named in its tail or "")."""
    raw = _TITLE_NOISE.sub(" ", title or "")
    raw = _REMOTE_MARKER.sub(" ", raw).strip()
    raw = re.sub(r"\s+[-–—|]\s*$", "", raw)
    tail_city = ""
    seps = list(_TITLE_SEGMENT.finditer(raw))
    if seps:
        tail = raw[seps[-1].end():]
        if is_city(tail) or canonical(tail) == "remote":
            tail_city = city_of(tail) or ""
            raw = raw[: seps[-1].start()]
    words = canonical(raw).split()
    n = len(company_words)
    if n and words[:n] == company_words and len(words) > n:
        words = words[n:]
        while len(words) > 1 and words[0] in _LEGAL_WORDS:
            words.pop(0)
    while len(words) > 1 and words[-1].isdigit():
        words.pop()
    return " ".join(words), tail_city


def fingerprint(title: str, company: str, location: str = "") -> str:
    """Hash of cleaned title | company without legal suffix | city.

    Gender tags, a repeated company prefix, trailing numbers and a trailing
    "- Berlin" are board noise; the city is part of the identity so the same
    role in two cities stays two jobs."""
    company_words = _company_core(company)
    clean, tail_city = _clean_title(title, company_words)
    city = city_of(location) or tail_city or ""
    key = "|".join((clean, " ".join(company_words), city))
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]


def content_fingerprint(raw: RawJob) -> str:
    """Source-independent key, used to catch the same job arriving from two
    boards, or from one board under a new id on another day."""
    return fingerprint(raw.title, raw.company, raw.location)


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def to_job(raw: RawJob) -> Job:
    now = datetime.now(timezone.utc)
    return Job(
        external_id=make_external_id(raw),
        fingerprint=content_fingerprint(raw),
        source=raw.source,
        title=raw.title.strip()[:500],
        company=(raw.company or "").strip()[:250],
        location=(raw.location or "").strip()[:250],
        remote=bool(raw.remote),
        url=(raw.url or "")[:1000],
        description=(raw.description or "").strip(),
        posted_date=_as_utc(raw.posted_date),
        first_seen=now,
        last_seen=now,
        raw_json=json.dumps(raw.raw, ensure_ascii=False, default=str)[:200_000],
    )
