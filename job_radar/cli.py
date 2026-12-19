from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable

from . import digest
from .scoring import load_profile, rank
from .sources import SOURCES, SourceError, fetch, http_get_json, parse_remoteok, parse_remotive
from .store import Store, utcnow

PARSERS = {"remoteok": parse_remoteok, "remotive": parse_remotive}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="job_radar", description="Daily digest of remote jobs that match your profile.")
    ap.add_argument("--profile", default="profile.json")
    ap.add_argument("--db", default="data/jobs.db")
    ap.add_argument("--out", default="digests")
    ap.add_argument("--sources", nargs="+", default=list(SOURCES), choices=list(SOURCES))
    ap.add_argument("--top", type=int, default=15, help="maximum jobs in the digest")
    ap.add_argument("--min-score", type=int, default=None, help="override the profile's min_score")
    ap.add_argument("--min-interval-hours", type=float, default=6,
                    help="skip a source fetched more recently than this (APIs ask for few requests)")
    ap.add_argument("--force", action="store_true", help="ignore the minimum interval")
    ap.add_argument("--include-restricted", action="store_true", help="also show location-restricted jobs")
    ap.add_argument("--fixture", action="append", default=[], metavar="SOURCE=FILE",
                    help="read a saved feed instead of calling the API (offline demo/testing)")
    return ap


def run(argv: list[str] | None = None, http_get: Callable[[str], Any] = http_get_json,
        now: datetime | None = None) -> int:
    args = build_parser().parse_args(argv)
    now = now or utcnow()
    profile = load_profile(args.profile)
    min_score = args.min_score if args.min_score is not None else profile["min_score"]
    fixtures = dict(f.split("=", 1) for f in args.fixture)
    store = Store(args.db)
    try:
        jobs, used, failures = [], [], 0
        for source in args.sources:
            try:
                if source in fixtures:
                    jobs += PARSERS[source](json.loads(Path(fixtures[source]).read_text(encoding="utf-8")))
                else:
                    last = store.last_fetch(source)
                    if last and not args.force and now - last < timedelta(hours=args.min_interval_hours):
                        print(f"[{source}] fetched {now - last} ago; skipping (use --force to override)")
                        continue
                    jobs += fetch(source, http_get)
                    store.mark_fetched(source, now)
                used.append(source)
                print(f"[{source}] ok")
            except (SourceError, OSError, json.JSONDecodeError) as exc:
                failures += 1
                print(f"[{source}] failed: {exc}")
        if failures and failures == len(args.sources):
            return 2

        ranked = rank(jobs, profile)
        matches = [s for s in ranked
                   if s.score >= min_score and (s.location_ok or args.include_restricted)]
        fresh = store.only_new(matches)[: args.top]
        print(f"{len(jobs)} jobs fetched, {len(matches)} match, {len(fresh)} new")
        if not fresh:
            print("No new matching jobs.")
            return 0
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"{now:%Y-%m-%d-%H%M}.md"
        path.write_text(digest.render(fresh, now, used or list(args.sources)), encoding="utf-8")
        store.remember(fresh, now)
        print(f"Digest written to {path}")
        return 0
    finally:
        store.close()


def main() -> None:
    raise SystemExit(run())
