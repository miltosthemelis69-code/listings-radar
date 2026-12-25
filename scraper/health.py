"""Tell the owner on Telegram when an agency stops being read properly.

A run "succeeds" even when single agencies fail, and a site that changes its layout can keep
"working" while its listings lose their place, floor or elevator, so they silently stop
matching. After each run the agencies scanned on this side (GitHub, or the owner's computer)
are checked for:
  - no successful scan for FAILING_HOURS
  - a field most listings had (price, size, place) now missing from many of them
  - floor and elevator not found on the pages of newly read listings, or of any listing
and once for the other side having stopped altogether. Each problem is reported once, all
in one message, and once more when it is over. State is kept in the data file's "health"
table, one entry per side.
"""
import html
from collections import defaultdict
from datetime import datetime, timedelta

from scraper.details import UNIT_TYPES

FAILING_HOURS = 48
OTHER_SIDE_HOURS = {"github": 24, "local": 72}  # how long that side may be quiet (the computer can be off for a weekend)
MIN_LISTINGS = 10
DROP = 0.35       # a field's share of listings may fall this much
RECENT_DAYS = 21
FIELDS = {"price": lambda l: l.get("price"), "size": lambda l: l.get("sqm"),
          "location": lambda l: l.get("area") or l.get("city")}
SIDE_NAMES = {"github": "GitHub", "local": "Your Mac"}


def _share(listings, has):
    return sum(bool(has(l)) for l in listings) / len(listings)


def _known(l):
    return l.get("floor") is not None or l.get("elevator") is not None


def site_problem(site, info, listings, baseline, now):
    """What is wrong with one agency, or None. Updates `baseline` (its usual field shares)."""
    last_ok = info.get("last_success")
    if info.get("last_error") and (not last_ok or now - datetime.fromisoformat(last_ok) > timedelta(hours=FAILING_HOURS)):
        reason = info["last_error"].split(": ", 1)[-1]
        since = f"since {last_ok[:10]}" if last_ok else "never worked"
        what = "refuses the scanner" if "403" in reason or "429" in reason else \
            "its website has errors" if "Server Error" in reason or "timed out" in reason or "Connection" in reason else \
            "its website changed" if "0 listings" in reason or "404" in reason or "no " in reason else "can't be read"
        return f"{what}, {since}"
    if info.get("last_error") or len(listings) < MIN_LISTINGS:
        return None
    lost = []
    for name, has in FIELDS.items():
        share = _share(listings, has)
        if share < baseline.get(name, 0) - DROP:
            lost.append(name)
        else:
            baseline[name] = round(share, 2)
    if lost:
        return f"listings lost their {' and '.join(lost)} (its website probably changed)"
    units = [l for l in listings if l.get("type") in UNIT_TYPES and l.get("details_checked")]
    if site.get("reread") and any(not _known(l) and l["details_checked"][:10] < site["reread"] for l in units):
        return None  # its pages are being read again (run.py), a part per run
    recent_from = (now - timedelta(days=RECENT_DAYS)).isoformat()
    recent = [l for l in units if l.get("first_seen", "") >= recent_from]
    if len(units) >= MIN_LISTINGS and _share(units, _known) < 0.3:
        return "floor and elevator are found on few or none of its homes, so they rarely match an elevator filter"
    if len(recent) >= 6 and _share(units, _known) > 0.5 and _share(recent, _known) < 0.1:
        return "floor and elevator are missing on its new homes (its website probably changed)"
    return None


def check(db, sites, all_sites, side, now):
    """[message lines] to send now; keeps what was already reported in db["health"][side]."""
    now = datetime.fromisoformat(now)
    state = db.setdefault("health", {}).setdefault(side, {})
    reported, usual = state.setdefault("reported", {}), state.setdefault("usual", {})
    by_site = defaultdict(list)
    for l in db["listings"].values():
        if l.get("active"):
            by_site[l["site"]].append(l)
    problems = {}
    for s in sites:
        p = site_problem(s, db["sites"].get(s["id"], {}), by_site[s["id"]], usual.setdefault(s["id"], {}), now)
        if p:
            problems[s["id"]] = f'<a href="{html.escape(s["base_url"])}">{html.escape(s["name"])}</a> ({s.get("region", "Ιωάννινα")}): {html.escape(p)}'
    other = "local" if side == "github" else "github"
    times = [db["sites"].get(s["id"], {}).get("last_success") for s in all_sites if bool(s.get("local")) == (other == "local")]
    times = [t for t in times if t]
    if times and now - datetime.fromisoformat(max(times)) > timedelta(hours=OTHER_SIDE_HOURS[other]):
        problems[f"side:{other}"] = f"<b>{SIDE_NAMES[other]} has stopped scanning</b>, since {max(times)[:16].replace('T', ' ')} UTC"

    names = {s["id"]: s["name"] for s in all_sites} | {f"side:{k}": v for k, v in SIDE_NAMES.items()}
    fresh = [text for k, text in problems.items() if k not in reported]
    over = [names[k] for k in reported if k not in problems and k in names]
    state["reported"] = {k: reported.get(k, now.date().isoformat()) for k in problems}
    ids = {s["id"] for s in all_sites}
    state["usual"] = {k: v for k, v in usual.items() if k in ids and v}
    return fresh, over


def message(fresh, over):
    parts = []
    if fresh:
        parts += ["🛠 <b>Scanner check: needs attention</b>"] + [f"• {t}" for t in fresh[:20]]
        if len(fresh) > 20:
            parts.append(f"… and {len(fresh) - 20} more")
        parts.append("New homes there may be missed until it's fixed.")
    if over:
        parts += ["✅ Working again: " + html.escape(", ".join(over[:20]))]
    return "\n".join(parts)
