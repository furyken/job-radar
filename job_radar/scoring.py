"""Rule-based relevance scoring. Every point is explained in `reasons`, so scores are auditable."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .models import Job, Scored

DESC_BONUS_CAP = 5


def _has(term: str, text: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(term.lower())}(?![a-z0-9])", text) is not None


def load_profile(path: str | Path) -> dict:
    profile = json.loads(Path(path).read_text(encoding="utf-8"))
    for key in ("skills", "title_keywords", "avoid_in_title", "avoid_in_description", "allowed_locations"):
        profile.setdefault(key, {} if key != "allowed_locations" else [])
    profile.setdefault("min_score", 5)
    return profile


def location_status(location: str, allowed: list[str]) -> tuple[bool, str]:
    loc = location.strip().lower()
    if not loc:
        return True, "location not stated"
    if any(a.lower() in loc for a in allowed):
        return True, f"location ok ({location})"
    return False, f"location restricted ({location})"


def score_job(job: Job, profile: dict) -> Scored:
    title = job.title.lower()
    tags = {t.lower() for t in job.tags}
    desc = job.description.lower()
    score = 0
    reasons: list[str] = []

    for term, weight in profile["title_keywords"].items():
        if _has(term, title):
            score += weight
            reasons.append(f"title has '{term}' ({weight:+d})")

    for skill, weight in profile["skills"].items():
        if skill.lower() in tags or _has(skill, title):
            score += weight
            reasons.append(f"skill '{skill}' ({weight:+d})")

    bonus = 0
    for skill in profile["skills"]:
        if bonus >= DESC_BONUS_CAP:
            break
        if skill.lower() not in tags and not _has(skill, title) and _has(skill, desc):
            bonus += 1
    if bonus:
        score += bonus
        reasons.append(f"{bonus} more skills mentioned in description ({bonus:+d})")

    for term, weight in profile["avoid_in_title"].items():
        if _has(term, title):
            score += weight
            reasons.append(f"title has '{term}' ({weight:+d})")

    for term, weight in profile["avoid_in_description"].items():
        if term.lower() in desc:
            score += weight
            reasons.append(f"description says '{term}' ({weight:+d})")

    ok, loc_reason = location_status(job.location, profile["allowed_locations"])
    reasons.append(loc_reason)
    return Scored(job=job, score=score, reasons=tuple(reasons), location_ok=ok)


def rank(jobs: list[Job], profile: dict) -> list[Scored]:
    return sorted((score_job(j, profile) for j in jobs), key=lambda s: (-s.score, s.job.title))
