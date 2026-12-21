"""Scrape historical IPL player auction & stats tables from Wikipedia into import_season_data.py JSON.

Usage:
    python scripts/scrape_ipl_wiki.py --year 2024 --out season_2024.json
    python scripts/import_season_data.py --file season_2024.json

Requires open outbound HTTPS access to en.wikipedia.org.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup

WIKI_API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "IPLHistoricalAuctionSimulator/1.0 (educational-research)"}


def _slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return s


def _parse_money_inr_lakhs(text: str) -> Optional[float]:
    t = text.lower().replace(",", "").strip()
    m_cr = re.search(r"([\d.]+)\s*(?:cr|crore)", t)
    if m_cr:
        return round(float(m_cr.group(1)) * 100.0, 2)
    m_l = re.search(r"([\d.]+)\s*(?:l|lakh)", t)
    if m_l:
        return round(float(m_l.group(1)), 2)
    return None


def _normalize_role(text: str) -> str:
    t = text.lower()
    if "wick" in t or "wk" in t:
        return "WK"
    if "all" in t:
        return "AR"
    if "bowl" in t:
        return "BOWL"
    return "BAT"


def scrape_personnel_page(year: int) -> dict:
    page_title = f"List_of_{year}_Indian_Premier_League_personnel_changes"
    resp = requests.get(
        WIKI_API,
        params={"action": "parse", "page": page_title, "prop": "text", "format": "json"},
        headers=HEADERS,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise RuntimeError(f"Wikipedia API error for {page_title}: {data['error']}")

    html = data["parse"]["text"]["*"]
    soup = BeautifulSoup(html, "lxml")

    players: list[dict] = []
    seen_slugs: set[str] = set()
    lot_order = 1

    for table in soup.select("table.wikitable"):
        headers = [th.get_text(" ", strip=True).lower() for th in table.select("tr th")]
        if not any("player" in h for h in headers):
            continue

        for row in table.select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in row.select("td, th")]
            if len(cells) < 3:
                continue

            # Heuristic column extraction across Wikipedia IPL auction table formats
            name = ""
            nationality = "India"
            role = "BAT"
            base_price = 50.0
            team_code = None

            for idx, val in enumerate(cells):
                col = headers[idx] if idx < len(headers) else ""
                if "player" in col and not name:
                    name = re.sub(r"\[.*?\]", "", val).strip()
                elif "country" in col or "nation" in col:
                    nationality = re.sub(r"\[.*?\]", "", val).strip() or "India"
                elif "role" in col:
                    role = _normalize_role(val)
                elif "base" in col or "reserve" in col:
                    parsed = _parse_money_inr_lakhs(val)
                    if parsed:
                        base_price = parsed
                elif "team" in col:
                    team_code = val.strip()[:10]

            if not name or len(name) < 3:
                continue
            slug = _slugify(name)
            if slug in seen_slugs:
                continue
            seen_slugs.add(slug)

            players.append(
                {
                    "slug": slug,
                    "full_name": name,
                    "nationality": nationality,
                    "is_overseas": nationality.lower() != "india",
                    "primary_role": role,
                    "base_price": base_price,
                    "lot_set": "Auction Pool",
                    "lot_order": lot_order,
                    "historical_team_code": team_code,
                    "stats": None,
                }
            )
            lot_order += 1

    return {
        "year": year,
        "source_name": f"Wikipedia ({page_title})",
        "source_url": f"https://en.wikipedia.org/wiki/{page_title}",
        "data_status": "verified_playable" if players else "metadata_only",
        "players": players,
        "retentions": [],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Scrape Wikipedia IPL auction tables into JSON.")
    parser.add_argument("--year", type=int, required=True, help="IPL season year (2008-2026)")
    parser.add_argument("--out", type=Path, required=True, help="Output JSON file path")
    args = parser.parse_args()

    payload = scrape_personnel_page(args.year)
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Scraped {len(payload['players'])} players for IPL {args.year} -> {args.out}")
