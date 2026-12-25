"""Adapter for agency sites built on EstatePrime (go4deal.gr, refinedproperties.gr; photos on files.estateprime.gr).

Sales are listed at /el/sale?page=N, 12 per page. The designs differ, but every card holds one
listing's /el/property/<id> links and, in this order, the title "Διαμέρισμα 59 τ.μ." and the
place "Αγία Τριάδα, Φάληρο - Ιπποκράτειο, Θεσσαλονίκη - Δήμος" (most specific first).
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.common import clean, fetch, parse_int, parse_price, parse_sqm

MAX_PAGES = 200
LINK = re.compile(r"/el/property/(\d+)$")
TITLE = re.compile(r"^[^\d]+ [\d.,]+ τ\.μ\.$")
PRICE = re.compile(r"^(?:€\s*)?\d{1,3}(?:\.\d{3})+\s*€?$")


def ids_in(node):
    return {m.group(1) for a in node.select("a[href]") if (m := LINK.search(a["href"]))}


def cards(soup):
    """{id: the largest block that holds only this listing's links}"""
    found = {}
    for a in soup.select("a[href]"):
        m = LINK.search(a["href"])
        if not m or m.group(1) in found:
            continue
        node = a
        while node.parent is not None and node.parent.name not in ("body", "[document]") and len(ids_in(node.parent)) == 1:
            node = node.parent
        found[m.group(1)] = node
    return found


def parse_card(source_id, card, base_url):
    texts = [clean(t) for t in card.stripped_strings]
    i = next((k for k, t in enumerate(texts) if TITLE.match(t)), None)
    if i is None:
        return None
    title = texts[i]
    parts = [clean(p) for p in (texts[i + 1] if i + 1 < len(texts) else "").split(",") if clean(p)]
    city = re.sub(r"\s*-\s*Δήμος$", "", parts[-1]) if parts else ""
    area = ", ".join(parts[:-1])
    price = next((t for t in texts if PRICE.match(t) and "€" in t), None)
    code = next((t for t in texts if re.match(r"^#\s*\d+$|^\d+-\d+$", t)), source_id)
    after = texts[i + 2:]
    beds = next((t for t in after if re.match(r"^\d+\s*Υ/Δ$", t)), next((t for t in after if re.match(r"^\d{1,2}$", t)), ""))
    img = card.select_one("img[src]")
    return {
        "source_id": source_id,
        "code": code.lstrip("# "),
        "url": f"{base_url}/el/property/{source_id}",
        "title": title,
        "type": clean(re.split(r"\d", title)[0]) or None,
        "deal": "sale",
        "price": parse_price(price) if price else None,
        "sqm": parse_sqm(re.search(r"[\d.,]+ τ", title).group(0)),
        "bedrooms": parse_int(beds) if beds else None,
        "city": city,
        "area": area,
        "location": ", ".join(x for x in (area, city) if x),
        "available_from": None,
        "image": urljoin(base_url + "/", img["src"]) if img else None,
        "description": "",
    }


def scrape(site, known_ids=None):
    base_url = site["base_url"].rstrip("/")
    listings = {}
    for page in range(1, MAX_PAGES + 1):
        soup = BeautifulSoup(fetch(f"{base_url}/el/sale", params={"page": page}), "html.parser")
        new = 0
        for source_id, card in cards(soup).items():
            item = parse_card(source_id, card, base_url)
            if item and source_id not in listings:
                listings[source_id] = {**item, "site_rank": len(listings) + 1}
                new += 1
        if not new:
            return list(listings.values()), True
    return list(listings.values()), False
