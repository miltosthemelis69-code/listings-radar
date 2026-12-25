"""Adapter for tzemis.gr (WordPress with its own `cre_property` listings since November 2026).

/wp-json/wp/v2/cre_property lists every property with its type, status and area; price, size,
bedrooms and floor are only on the listing's page, so each scan reads one page per listing.
With `full_scan_hours` only listings it hasn't seen are read in between.
"""
import html
import json
import re

from bs4 import BeautifulSoup

from scraper.common import clean, fetch, parse_int, parse_price, parse_sqm

PER_PAGE = 100


def terms(post, taxonomy):
    return [html.unescape(t["name"]) for group in post.get("_embedded", {}).get("wp:term", []) for t in group
            if t["taxonomy"] == taxonomy]


def parse_page(post):
    soup = BeautifulSoup(fetch(post["link"]), "html.parser")
    for el in soup.select("script, style, noscript, [class*='cre-search']"):
        el.decompose()
    price = soup.select_one(".cre-price")  # the first one is this listing's; the rest are similar homes
    lines = [clean(t) for t in soup.stripped_strings]
    # facts read "80 m²" "Εμβαδόν", "3" "Υπνοδωμάτια": the value comes before its label
    fact = lambda label: next((lines[i - 1] for i, t in enumerate(lines) if i and t == label and re.search(r"\d", lines[i - 1])), None)
    code = next((lines[i + 1] for i, t in enumerate(lines[:-1]) if t == "Κωδικός ακινήτου"), str(post["id"]))
    img = soup.select_one('meta[property="og:image"]')
    areas = terms(post, "cre_location")
    text = clean(BeautifulSoup(post["content"]["rendered"], "html.parser").get_text(" "))
    return {
        "source_id": str(post["id"]),
        "code": code,
        "url": post["link"],
        "title": html.unescape(post["title"]["rendered"]),
        "type": ", ".join(terms(post, "cre_type")) or None,
        "deal": "sale",
        "price": parse_price(price.get_text()) if price and re.search(r"\d", price.get_text()) else None,
        "sqm": parse_sqm(fact("Εμβαδόν")),
        "bedrooms": parse_int(fact("Υπνοδωμάτια")),
        "city": "Χαλκιδική" if "Χαλκιδική" in areas else "Πιερία" if "Πιερία" in areas else "Θεσσαλονίκη",
        "area": areas[-1] if areas else "",
        "available_from": None,
        "image": img["content"] if img else None,
        "description": text[:300],
    }


def scrape(site, known_ids=None):
    base_url = site["base_url"].rstrip("/")
    posts, page = [], 1
    while True:
        batch = json.loads(fetch(f"{base_url}/wp-json/wp/v2/cre_property", params={
            "per_page": PER_PAGE, "page": page, "_embed": "wp:term",
            "_fields": "id,link,title,content,_links,_embedded"}))
        posts += batch
        if len(batch) < PER_PAGE:
            break
        page += 1
    sale = [p for p in posts if "Ενοικίαση" not in terms(p, "cre_status")]
    todo = [p for p in sale if known_ids is None or str(p["id"]) not in known_ids]
    items = [{**parse_page(p), "site_rank": i + 1} for i, p in enumerate(todo)]
    return items, known_ids is None
