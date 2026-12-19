import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from job_radar import digest
from job_radar.cli import run
from job_radar.scoring import load_profile, location_status, rank, score_job
from job_radar.sources import SourceError, fetch, parse_remoteok, parse_remotive, strip_html
from job_radar.store import Store

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
PROFILE = load_profile(ROOT / "profile.json")
NOW = datetime(2026, 12, 20, 9, 0, tzinfo=timezone.utc)


def load(name):
    return json.loads((FIX / name).read_text(encoding="utf-8"))


@pytest.fixture
def remoteok_jobs():
    return parse_remoteok(load("remoteok_sample.json"))


def test_strip_html():
    assert strip_html("<p>Hello&nbsp;<b>world</b></p><ul><li>a</li><li>b</li></ul>") == "Hello world a b"


def test_parse_remoteok_skips_legal_notice(remoteok_jobs):
    assert len(remoteok_jobs) == 5
    first = remoteok_jobs[0]
    assert first.key == "remoteok:1" and first.salary == "$40,000 - $60,000"
    assert "<" not in first.description and "automation" in first.description


def test_parse_remotive():
    jobs = parse_remotive(load("remotive_sample.json"))
    assert [j.id for j in jobs] == ["10", "11", "12"]
    assert jobs[0].company == "Initech" and jobs[0].source == "remotive"


def test_parse_rejects_wrong_shape():
    with pytest.raises(SourceError):
        parse_remoteok({"not": "a list"})
    with pytest.raises(SourceError):
        parse_remotive([])


def test_scoring_ranks_relevant_roles_first(remoteok_jobs):
    ranked = rank(remoteok_jobs, PROFILE)
    by = {s.job.id: s for s in ranked}
    # The US-only AI internship matches the profile best on skills, but is flagged as restricted.
    assert ranked[0].job.title == "AI Engineer Intern" and not ranked[0].location_ok
    eligible = [s for s in ranked if s.location_ok]
    assert eligible[0].job.title == "Junior Python Automation Engineer"
    assert {s.job.title for s in eligible[-2:]} == {"Enterprise Account Executive", "Senior Staff Java Architect"}
    assert by["1"].score > by["5"].score > by["2"].score
    assert by["3"].score < 0 and by["2"].score < PROFILE["min_score"]


def test_every_score_is_explained(remoteok_jobs):
    scored = score_job(remoteok_jobs[0], PROFILE)
    assert any("python" in r for r in scored.reasons) and len(scored.reasons) >= 3


def test_location_rules():
    allowed = PROFILE["allowed_locations"]
    assert location_status("Worldwide", allowed)[0]
    assert location_status("Asia", allowed)[0]
    assert location_status("", allowed) == (True, "location not stated")
    assert not location_status("US Only", allowed)[0]
    assert not location_status("Europe, EMEA", allowed)[0]


def test_store_dedupes_and_tracks_fetches(remoteok_jobs):
    store = Store()
    scored = rank(remoteok_jobs, PROFILE)
    assert len(store.only_new(scored)) == 5
    store.remember(scored[:2], NOW)
    assert len(store.only_new(scored)) == 3
    assert store.last_fetch("remoteok") is None
    store.mark_fetched("remoteok", NOW)
    assert store.last_fetch("remoteok") == NOW


def test_digest_credits_sources_and_links_back(remoteok_jobs):
    scored = rank(remoteok_jobs, PROFILE)[:2]
    text = digest.render(scored, NOW, ["remoteok", "remotive"])
    assert "https://remoteok.com/remote-jobs/junior-python-automation-engineer-acme-1" in text
    assert "[Remote OK](https://remoteok.com)" in text and "[Remotive](https://remotive.com)" in text
    assert "do not republish" in text and "Why:" in text


def offline_args(tmp_path, *extra):
    return ["--profile", str(ROOT / "profile.json"), "--db", str(tmp_path / "jobs.db"),
            "--out", str(tmp_path / "out"),
            "--fixture", f"remoteok={FIX / 'remoteok_sample.json'}",
            "--fixture", f"remotive={FIX / 'remotive_sample.json'}", *extra]


def test_cli_end_to_end_offline_and_dedupe(tmp_path, capsys):
    assert run(offline_args(tmp_path), now=NOW) == 0
    files = list((tmp_path / "out").glob("*.md"))
    assert len(files) == 1
    text = files[0].read_text(encoding="utf-8")
    assert "Junior Python Automation Engineer" in text and "Backend Software Engineer (Python)" in text
    assert "Account Executive" not in text          # low score
    assert "AI Engineer Intern" not in text         # US only
    assert "Junior Developer" not in text           # Europe only
    # Second run reports nothing new and writes no new file.
    assert run(offline_args(tmp_path), now=NOW + timedelta(minutes=5)) == 0
    assert "No new matching jobs" in capsys.readouterr().out
    assert len(list((tmp_path / "out").glob("*.md"))) == 1


def test_cli_include_restricted_shows_us_only(tmp_path):
    assert run(offline_args(tmp_path, "--include-restricted", "--min-score", "4"), now=NOW) == 0
    text = next((tmp_path / "out").glob("*.md")).read_text(encoding="utf-8")
    assert "AI Engineer Intern" in text


def make_get(calls):
    def get(url):
        calls.append(url)
        return load("remoteok_sample.json") if "remoteok" in url else load("remotive_sample.json")
    return get


def live_args(tmp_path, *extra):
    return ["--profile", str(ROOT / "profile.json"), "--db", str(tmp_path / "jobs.db"),
            "--out", str(tmp_path / "out"), *extra]


def test_rate_guard_skips_recent_fetch_and_force_overrides(tmp_path):
    calls = []
    assert run(live_args(tmp_path), http_get=make_get(calls), now=NOW) == 0
    assert len(calls) == 2                      # one request per source
    run(live_args(tmp_path), http_get=make_get(calls), now=NOW + timedelta(hours=1))
    assert len(calls) == 2                      # skipped: fetched within 6 hours
    run(live_args(tmp_path, "--force"), http_get=make_get(calls), now=NOW + timedelta(hours=1))
    assert len(calls) == 4
    run(live_args(tmp_path), http_get=make_get(calls), now=NOW + timedelta(hours=7))
    assert len(calls) == 6                      # interval elapsed


def test_one_failing_source_does_not_stop_the_other(tmp_path, capsys):
    def get(url):
        if "remoteok" in url:
            raise SourceError("boom")
        return load("remotive_sample.json")
    assert run(live_args(tmp_path), http_get=get, now=NOW) == 0
    out = capsys.readouterr().out
    assert "[remoteok] failed" in out and "[remotive] ok" in out
    assert "Backend Software Engineer" in next((tmp_path / "out").glob("*.md")).read_text(encoding="utf-8")


def test_all_sources_failing_returns_exit_code_2(tmp_path):
    def get(url):
        raise SourceError("down")
    assert run(live_args(tmp_path), http_get=get, now=NOW) == 2


def test_fetch_unknown_source():
    with pytest.raises(SourceError):
        fetch("nope")
