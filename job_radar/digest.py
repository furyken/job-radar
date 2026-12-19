from __future__ import annotations

from datetime import datetime

from .models import Scored
from .sources import ATTRIBUTION


def render(scored: list[Scored], now: datetime, sources: list[str]) -> str:
    lines = [f"# Remote job digest: {now:%Y-%m-%d %H:%M} UTC", ""]
    lines.append(f"{len(scored)} new matching job(s), best first.")
    lines.append("")
    for i, s in enumerate(scored, 1):
        j = s.job
        meta = [x for x in (j.company, j.location or "location not stated", j.salary) if x]
        lines.append(f"## {i}. {j.title} (score {s.score})")
        lines.append(" · ".join(meta))
        if j.tags:
            lines.append("Tags: " + ", ".join(j.tags[:8]))
        lines.append("Why: " + "; ".join(s.reasons))
        name = ATTRIBUTION.get(j.source, (j.source, ""))[0]
        lines.append(f"[View on {name}]({j.url})")
        lines.append("")
    credits = ", ".join(f"[{ATTRIBUTION[s][0]}]({ATTRIBUTION[s][1]})" for s in sources if s in ATTRIBUTION)
    lines.append("---")
    lines.append(f"Listings come from {credits}. Each link goes to the original listing. "
                 "For personal use only; do not republish these listings.")
    return "\n".join(lines) + "\n"
