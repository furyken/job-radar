from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Job:
    source: str
    id: str
    title: str
    company: str
    url: str
    tags: tuple[str, ...] = ()
    location: str = ""
    published: str = ""
    salary: str = ""
    description: str = ""

    @property
    def key(self) -> str:
        return f"{self.source}:{self.id}"


@dataclass(frozen=True)
class Scored:
    job: Job
    score: int
    reasons: tuple[str, ...]
    location_ok: bool
