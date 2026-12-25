"""Can this machine open every agency's website? One request to the home page and one to a listing.

Run it from the owner's computer (.venv/bin/python -m scripts.reach) or on GitHub (Actions →
reach → Run workflow) to see which agencies must be marked "local" in sites.json, i.e. answer
a home connection but not GitHub's servers. Give site ids to check only those.
"""
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from scraper.common import USER_AGENT

ROOT = Path(__file__).resolve().parent.parent


def probe(url):
    for attempt in range(2):
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=30)
            return "challenge page" if "Pardon Our Interruption" in r.text or "<title>Just a moment" in r.text else str(r.status_code)
        except requests.RequestException as e:
            result = type(e).__name__
            time.sleep(2)
    return result


def main():
    sites = json.loads((ROOT / "sites.json").read_text(encoding="utf-8"))
    listings = json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8"))["listings"]
    page = {uid.split(":", 1)[0]: l["url"] for uid, l in listings.items() if l.get("active", True) and l.get("url")}
    sites = [s for s in sites if len(sys.argv) < 2 or s["id"] in sys.argv[1:]]

    def check(s):
        return s, [probe(u) for u in (s["base_url"], page.get(s["id"])) if u]

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(check, sites))
    for s, codes in results:
        if any(c != "200" for c in codes) or s.get("local"):
            print(f"{'LOCAL ' if s.get('local') else '      '}{s['id']:32} home, listing: {codes}")
    print(f"{sum(all(c == '200' for c in codes) for _, codes in results)} of {len(results)} agencies open fine")


if __name__ == "__main__":
    main()
