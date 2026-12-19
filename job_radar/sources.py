"""Job feed clients. Each source needs exactly one HTTP request per run.

Both feeds are public APIs whose terms require linking back to the original listing and
crediting the source, so every Job keeps its original URL and ATTRIBUTION names the site.
"""
from __future__ import annotations

import html
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import Any, Callable

from .models import Job

USER_AGENT = "job-radar/1.0 (personal learning project)"

ATTRIBUTION = {
    "remoteok": ("Remote OK", "https://remoteok.com"),
    "remotive": ("Remotive", "https://remotive.com"),
}


class SourceError(Exception):
    """A feed could not be fetched or understood."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"br", "p", "li", "div", "h1", "h2", "h3", "h4"}:
            self.parts.append(" ")


def strip_html(raw: str) -> str:
    parser = _TextExtractor()
    parser.feed(raw or "")
    text = html.unescape("".join(parser.parts))
    return re.sub(r"\s+", " ", text).strip()


def http_get_json(url: str, timeout: int = 30) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise SourceError(f"{url}: {type(exc).__name__}: {exc}") from exc


def _money(low: Any, high: Any) -> str:
    try:
        low, high = int(low or 0), int(high or 0)
    except (TypeError, ValueError):
        return ""
    if low and high:
        return f"${low:,} - ${high:,}"
    return f"${low or high:,}" if (low or high) else ""


def parse_remoteok(data: Any) -> list[Job]:
    if not isinstance(data, list):
        raise SourceError("remoteok: expected a JSON list")
    jobs: list[Job] = []
    for item in data:
        # The first element is a legal notice without id/position.
        if not isinstance(item, dict) or not item.get("id") or not item.get("position"):
            continue
        slug = item.get("slug", "")
        jobs.append(Job(
            source="remoteok",
            id=str(item["id"]),
            title=str(item["position"]).strip(),
            company=str(item.get("company", "")).strip(),
            url=item.get("url") or (f"https://remoteok.com/remote-jobs/{slug}" if slug else "https://remoteok.com"),
            tags=tuple(str(t).lower() for t in item.get("tags", []) or []),
            location=str(item.get("location", "") or "").strip(),
            published=str(item.get("date", "") or ""),
            salary=_money(item.get("salary_min"), item.get("salary_max")),
            description=strip_html(item.get("description", "")),
        ))
    return jobs


def parse_remotive(data: Any) -> list[Job]:
    if not isinstance(data, dict) or "jobs" not in data:
        raise SourceError("remotive: expected an object with a 'jobs' list")
    jobs: list[Job] = []
    for item in data["jobs"]:
        if not item.get("id") or not item.get("title"):
            continue
        jobs.append(Job(
            source="remotive",
            id=str(item["id"]),
            title=str(item["title"]).strip(),
            company=str(item.get("company_name", "")).strip(),
            url=item.get("url", "https://remotive.com"),
            tags=tuple(str(t).lower() for t in item.get("tags", []) or []),
            location=str(item.get("candidate_required_location", "") or "").strip(),
            published=str(item.get("publication_date", "") or ""),
            salary=str(item.get("salary", "") or "").strip(),
            description=strip_html(item.get("description", "")),
        ))
    return jobs


SOURCES: dict[str, tuple[str, Callable[[Any], list[Job]]]] = {
    "remoteok": ("https://remoteok.com/api", parse_remoteok),
    "remotive": ("https://remotive.com/api/remote-jobs", parse_remotive),
}


def fetch(source: str, http_get: Callable[[str], Any] = http_get_json) -> list[Job]:
    if source not in SOURCES:
        raise SourceError(f"unknown source {source!r}; choose from {', '.join(SOURCES)}")
    url, parser = SOURCES[source]
    return parser(http_get(url))
