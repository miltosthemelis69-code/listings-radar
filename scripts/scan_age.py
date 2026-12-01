"""Minutes since GitHub's own agencies were last scanned, from data/listings.json.

The workflow skips a run when that was under 40 minutes ago (two timers can start it in the
same hour). The age of the data branch can't tell: the owner's computer saves there every
hour too, for the agencies marked "local" in sites.json.

Usage: python -m scripts.scan_age   (prints a whole number; a large one if never scanned)
"""
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def minutes(db, sites, now):
    local = {s["id"] for s in sites if s.get("local")}
    times = [v["last_success"] for k, v in db["sites"].items() if k not in local and v.get("last_success")]
    return int((now - datetime.fromisoformat(max(times))).total_seconds() // 60) if times else 10**6


if __name__ == "__main__":
    print(minutes(json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8")),
                  json.loads((ROOT / "sites.json").read_text(encoding="utf-8")), datetime.now(timezone.utc)))
