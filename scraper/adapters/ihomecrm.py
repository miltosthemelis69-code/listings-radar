"""Adapter for agency sites built on iHome CRM (diamondgroup5.com, realestate.hellaspm.gr).

Sales are listed at /el/properties-results?purpose[0]=1&type=<residential|commercial>&page=N,
10 per page. Each card's badge gives type and size ("Loft 65.0 μ²").
"""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from scraper.common import clean, fetch, parse_int, parse_price, parse_sqm

MAX_PAGES = 200
CATEGORIES = ["residential", "commercial"]


def place_of(title):
    """'Θεσσαλονίκη - Κέντρο - Τούμπα - Άνω Τούμπα Τούμπα - Άνω Τούμπα € 90.000' -> ('Θεσσαλονίκη', 'Τούμπα, Άνω Τούμπα').
    The text is "city - part - area", followed by the area once more."""
    text = clean(title.find(string=True)) if title else ""
    for i in (m.start() for m in re.finditer(" ", text)):
        area = text[i + 1:]
        if text[:i].endswith(area):
            before = [clean(p) for p in text[:i][:-len(area)].split(" - ") if clean(p)]
            suburb = before[1:2] if "δήμοι" in "".join(before[1:2]) else []
            return (before or [area])[0], ", ".join(suburb + [clean(p) for p in area.split(" - ")])
    parts = [clean(p) for p in text.split(" - ") if clean(p)]
    return (parts[0] if parts else ""), ", ".join(parts[1:])


def parse_card(card, base_url):
    link = card.select_one("a[href*='/property-details/']")
    source_id = re.search(r"/property-details/(\d+)", link["href"]).group(1)
    badges = [clean(b.get_text(" ")) for b in card.select(".listing-badges span")]
    kind = next((b for b in badges if re.search(r"\d", b)), "")
    price = card.select_one(".listing-compact-title i, .listing-price")
    specs = {clean(li.find(string=True)): clean(li.select_one("span").get_text(" "))
             for li in card.select("li") if li.select_one("span") and li.find(string=True)}
    img = card.select_one("img[src]")
    city, area = place_of(card.select_one(".listing-compact-title"))
    sqm = re.search(r"([\d.,]+)\s*(?:μ|τ\.μ)", kind)
    return {
        "source_id": source_id,
        "code": source_id,
        "url": urljoin(base_url + "/", link["href"]),
        "title": re.sub(r"\s*μ\s*2$", " τ.μ.", kind),
        "type": clean(re.split(r"\d", kind)[0]) or None,
        "deal": "sale",
        "price": parse_price(price.get_text()) if price and re.search(r"\d", price.get_text()) else None,
        "sqm": parse_sqm(sqm.group(1)) if sqm else parse_sqm(specs.get("Εμβαδόν")),
        "bedrooms": parse_int(specs.get("Δωμάτια")),
        "city": clean(city),
        "area": area,
        "location": ", ".join(x for x in (area, clean(city)) if x),
        "available_from": None,
        "image": urljoin(base_url + "/", img["src"]) if img and img.get("src") else None,
        "description": "",
    }


def scrape(site, known_ids=None):
    base_url = site["base_url"].rstrip("/")
    listings = {}
    for category in site.get("categories", CATEGORIES):
        for page in range(1, MAX_PAGES + 1):
            html = fetch(f"{base_url}/el/properties-results", params={"purpose[0]": 1, "type": category, "page": page})
            cards = [c for c in BeautifulSoup(html, "html.parser").select(".listing-item")
                     if c.select_one("a[href*='/property-details/']")]
            new = 0
            for card in cards:
                item = parse_card(card, base_url)
                if item["source_id"] not in listings:
                    listings[item["source_id"]] = {**item, "site_rank": len(listings) + 1}
                    new += 1
            if not new:
                break
        else:
            return list(listings.values()), False
    return list(listings.values()), True
