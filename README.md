# Remote Job Radar

A small automation tool that checks public remote-job feeds, scores each listing against *your* skills, remembers what it has already shown you, and writes a Markdown digest of only the **new, relevant, location-eligible** jobs.

**Stack:** Python 3.12 standard library only (urllib, sqlite3, argparse), pytest, GitHub Actions. No scraping, no API keys.

## What it does
1. **Fetch:** one request each to the [Remote OK](https://remoteok.com) and [Remotive](https://remotive.com) public APIs.
2. **Score:** rule-based and explainable. Points come from title keywords, skills in tags/title/description, and penalties for seniority or irrelevant roles. Every digest entry shows *why* it scored what it did.
3. **Filter:** drops jobs below `min_score` and jobs restricted to regions outside `allowed_locations` (for example "US Only").
4. **Remember:** a SQLite database ensures each job is reported once.
5. **Digest:** writes `digests/YYYY-MM-DD-HHMM.md` with a link back to each original listing.

## Run it
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m job_radar
```
Edit `profile.json` to match your skills, target titles, penalties and allowed locations. Useful flags: `--top`, `--min-score`, `--include-restricted`, `--sources remoteok`, `--force`, and `--fixture SOURCE=FILE` for offline demos.

## Being a good API citizen
- Each run makes **one request per source**. A built-in guard skips a source fetched in the last 6 hours (`--min-interval-hours`, `--force` to override), because Remotive asks for at most about 4 requests a day.
- Both APIs require crediting the source and linking to the original listing. The digest does both.
- Remotive's terms forbid sending its jobs to third-party sites. For that reason **this repo does not publish digests and does not run the fetch in CI**. `data/` and `digests/` are git-ignored; the tool is meant to run on your own machine for personal use.

## Run it daily on Windows
Untested sketch using Task Scheduler (adjust the path):
```powershell
schtasks /Create /SC DAILY /ST 09:00 /TN JobRadar /TR "cmd /c cd /d C:\path\to\job-radar && .venv\Scripts\python.exe -m job_radar"
```

## Tests
`python -m pytest` runs 15 tests. All HTTP is mocked with saved fixtures, so tests are fast and never hit the real APIs. They cover parsing, scoring order, location rules, de-duplication, the rate guard, partial and total source failure, and an end-to-end offline run.

## Limitations (honest notes)
- **Few matches is normal.** The first live run fetched 112 listings and only 1 passed the default thresholds, because most listings are non-engineering or region-restricted. Tune `profile.json` and `min_score` to taste.
- **Scoring is keyword-based**, not semantic. It will miss good jobs with unusual wording and can rate a poor one highly if it mentions many of your keywords.
- **Public feeds only** show a subset of each site's jobs, sometimes delayed. This is a discovery aid, not a complete search.
- Location filtering relies on each listing's free-text location field.
