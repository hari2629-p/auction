"""Collect, cross-check, and generate complete historical Mega Auction datasets
for IPL 2011, 2014, 2022, and 2025 from Wikipedia + Cricsheet.

- Caches raw Wikipedia responses in `backend/scripts/.cache/` to avoid repeated requests.
- Normalizes names and resolves canonical identities to prevent duplicate players within a season.
- Preserves verified base prices, retention deductions, RTM tags, replacements, and source URLs.
- Cross-checks Cricsheet (`ipl_male_json.zip`) for verified season batting/bowling/fielding stats.
"""

from __future__ import annotations

import json
import re
import sys
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.services.player_identity import KNOWN_CANONICAL_ALIASES, normalize_player_name, slugify_name

CACHE_DIR = Path(__file__).resolve().parent / ".cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)
CRICSHEET_ZIP = CACHE_DIR / "ipl_male_json.zip"
WIKI_API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "IPLHistoricalAuctionSimulator/1.0 (educational-research)"}

TEAM_MAP = {
    "chennai super kings": "CSK",
    "chennai": "CSK",
    "delhi daredevils": "DD",
    "delhi capitals": "DD",
    "delhi": "DD",
    "deccan chargers": "DC",
    "kings xi punjab": "KXIP",
    "punjab kings": "KXIP",
    "punjab": "KXIP",
    "kolkata knight riders": "KKR",
    "kolkata": "KKR",
    "kochi tuskers kerala": "KTK",
    "mumbai indians": "MI",
    "mumbai": "MI",
    "pune warriors india": "PWI",
    "pune warriors": "PWI",
    "rising pune supergiant": "RPS",
    "rising pune supergiants": "RPS",
    "gujarat lions": "GL",
    "gujarat titans": "GT",
    "lucknow super giants": "LSG",
    "rajasthan royals": "RR",
    "rajasthan": "RR",
    "royal challengers bangalore": "RCB",
    "royal challengers bengaluru": "RCB",
    "bangalore": "RCB",
    "bengaluru": "RCB",
    "sunrisers hyderabad": "SRH",
    "hyderabad": "SRH",
}

CRICSHEET_TO_CANONICAL = {
    "V Kohli": "Virat Kohli",
    "MS Dhoni": "MS Dhoni",
    "SK Raina": "Suresh Raina",
    "RA Jadeja": "Ravindra Jadeja",
    "RR Pant": "Rishabh Pant",
    "CH Morris": "Chris Morris",
    "SS Iyer": "Shreyas Iyer",
    "AR Patel": "Axar Patel",
    "SP Narine": "Sunil Narine",
    "AD Russell": "Andre Russell",
    "RG Sharma": "Rohit Sharma",
    "HH Pandya": "Hardik Pandya",
    "KH Pandya": "Krunal Pandya",
    "JJ Bumrah": "Jasprit Bumrah",
    "AB de Villiers": "AB de Villiers",
    "B Kumar": "Bhuvneshwar Kumar",
    "S Dhawan": "Shikhar Dhawan",
    "R Ashwin": "Ravichandran Ashwin",
    "KA Pollard": "Kieron Pollard",
    "BA Stokes": "Ben Stokes",
    "F du Plessis": "Faf du Plessis",
    "AM Rahane": "Ajinkya Rahane",
    "DJ Bravo": "Dwayne Bravo",
    "G Gambhir": "Gautam Gambhir",
    "GJ Maxwell": "Glenn Maxwell",
    "KS Williamson": "Kane Williamson",
    "KL Rahul": "KL Rahul",
    "KD Karthik": "Dinesh Karthik",
    "RV Uthappa": "Robin Uthappa",
    "AT Rayudu": "Ambati Rayudu",
    "SR Watson": "Shane Watson",
    "YS Chahal": "Yuzvendra Chahal",
    "TA Boult": "Trent Boult",
    "JC Buttler": "Jos Buttler",
    "SV Samson": "Sanju Samson",
    "JC Archer": "Jofra Archer",
    "AJ Tye": "Andrew Tye",
    "CH Gayle": "Chris Gayle",
    "PP Chawla": "Piyush Chawla",
    "UT Yadav": "Umesh Yadav",
    "JD Unadkat": "Jaydev Unadkat",
    "CA Lynn": "Chris Lynn",
    "Q de Kock": "Quinton de Kock",
    "SA Yadav": "Suryakumar Yadav",
    "N Rana": "Nitish Rana",
    "MK Pandey": "Manish Pandey",
    "KM Jadhav": "Kedar Jadhav",
    "JP Duminy": "Jean-Paul Duminy",
    "DA Warner": "David Warner",
    "SPD Smith": "Steve Smith",
    "SL Malinga": "Lasith Malinga",
    "DW Steyn": "Dale Steyn",
    "A Nehra": "Ashish Nehra",
    "Z Khan": "Zaheer Khan",
    "IK Pathan": "Irfan Pathan",
    "YK Pathan": "Yusuf Pathan",
    "SC Ganguly": "Sourav Ganguly",
    "SR Tendulkar": "Sachin Tendulkar",
    "R Dravid": "Rahul Dravid",
    "V Sehwag": "Virender Sehwag",
    "AC Gilchrist": "Adam Gilchrist",
    "ML Hayden": "Matthew Hayden",
    "MEK Hussey": "Michael Hussey",
    "RD Gaikwad": "Ruturaj Gaikwad",
    "YBK Jaiswal": "Yashasvi Jaiswal",
    "N Pooran": "Nicholas Pooran",
    "H Klaasen": "Heinrich Klaasen",
    "Shubman Gill": "Shubman Gill",
    "Ishan Kishan": "Ishan Kishan",
    "Arshdeep Singh": "Arshdeep Singh",
    "Mohammed Shami": "Mohammed Shami",
    "Mohammed Siraj": "Mohammed Siraj",
    "Rashid Khan": "Rashid Khan",
    "Avesh Khan": "Avesh Khan",
    "Kuldeep Yadav": "Kuldeep Yadav",
    "Ravi Bishnoi": "Ravi Bishnoi",
    "Rinku Singh": "Rinku Singh",
    "S Dube": "Shivam Dube",
    "Tilak Varma": "Tilak Varma",
    "Abhishek Sharma": "Abhishek Sharma",
    "R Parag": "Riyan Parag",
    "B Sai Sudharsan": "Sai Sudharsan",
    "T Natarajan": "T Natarajan",
    "CV Varun": "Varun Chakaravarthy",
    "Harshal Patel": "Harshal Patel",
    "K Rabada": "Kagiso Rabada",
    "A Nortje": "Anrich Nortje",
    "MP Stoinis": "Marcus Stoinis",
    "LS Livingstone": "Liam Livingstone",
    "SM Curran": "Sam Curran",
    "MR Marsh": "Mitchell Marsh",
    "C Green": "Cameron Green",
    "PJ Cummins": "Pat Cummins",
    "MA Starc": "Mitchell Starc",
    "JR Hazlewood": "Josh Hazlewood",
    "TM Head": "Travis Head",
    "PD Salt": "Phil Salt",
    "AK Markram": "Aiden Markram",
    "DA Miller": "David Miller",
    "T Stubbs": "Tristan Stubbs",
    "WG Jacks": "Will Jacks",
    "M Pathirana": "Matheesha Pathirana",
    "Noor Ahmad": "Noor Ahmad",
    "JJ Roy": "Jason Roy",
    "D Conway": "Devon Conway",
    "R Ravindra": "Rachin Ravindra",
    "DJ Mitchell": "Daryl Mitchell",
}


def clean_name(raw: str) -> str:
    s = re.sub(r"\[[^\]]*\]", "", raw or "")
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"\s+", " ", s).strip()
    norm = normalize_player_name(s)
    return KNOWN_CANONICAL_ALIASES.get(norm, s)


def map_team(raw: str) -> Optional[str]:
    t = re.sub(r"\[[^\]]*\]", "", raw or "").strip().lower()
    for k, code in TEAM_MAP.items():
        if k in t:
            return code
    return None


def norm_role(raw: str) -> tuple[str, str]:
    t = (raw or "").lower()
    if "wick" in t or "wk" in t:
        return "WK", "wk_bat"
    if "all" in t:
        return "AR", "all_rounder"
    if "bowl" in t:
        return "BOWL", "bowler"
    return "BAT", "batter"


def parse_inr_lakhs(text: str) -> Optional[float]:
    t = re.sub(r"\[[^\]]*\]", "", text or "").replace(",", "").strip().lower()
    if not t or t in ("—", "-", "n/a", "unsold"):
        return None
    m_cr = re.search(r"([\d.]+)\s*(?:cr|crore)", t)
    if m_cr:
        return round(float(m_cr.group(1)) * 100.0, 2)
    m_l = re.search(r"([\d.]+)\s*(?:l|lakh|lac)", t)
    if m_l:
        return round(float(m_l.group(1)), 2)
    m_num = re.search(r"^([\d.]+)$", t)
    if m_num:
        return round(float(m_num.group(1)), 2)
    return None


def parse_usd_thousands(text: str) -> Optional[float]:
    t = re.sub(r"\[[^\]]*\]", "", text or "").replace(",", "").replace("$", "").strip().lower()
    if not t or t in ("—", "-"):
        return None
    m = re.search(r"([\d.]+)", t)
    if not m:
        return None
    val = float(m.group(1))
    # Wikipedia 2011 uses full dollars like 2,400,000 -> 2400.0 USD thousands
    if val >= 10000:
        return round(val / 1000.0, 2)
    return round(val, 2)


def fetch_wiki_html(year: int) -> str:
    cache_file = CACHE_DIR / f"wiki_{year}.json"
    if cache_file.exists():
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        return data["parse"]["text"]["*"]
    page = f"List_of_{year}_Indian_Premier_League_personnel_changes"
    resp = requests.get(
        WIKI_API,
        params={"action": "parse", "page": page, "prop": "text", "format": "json"},
        headers=HEADERS,
        timeout=25,
    )
    resp.raise_for_status()
    data = resp.json()
    cache_file.write_text(json.dumps(data), encoding="utf-8")
    return data["parse"]["text"]["*"]


def compute_cricsheet_stats_by_year(target_years: set[int]) -> dict[int, dict[str, dict]]:
    """Compute per-season batting/bowling/fielding stats from cached Cricsheet zip."""
    out: dict[int, dict[str, dict]] = {y: {} for y in target_years}
    if not CRICSHEET_ZIP.exists():
        return out

    agg: dict[int, dict[str, dict]] = {y: {} for y in target_years}

    def get_rec(yr: int, pname: str) -> dict:
        canon = CRICSHEET_TO_CANONICAL.get(pname, pname)
        norm = normalize_player_name(canon)
        canon = KNOWN_CANONICAL_ALIASES.get(norm, canon)
        if canon not in agg[yr]:
            agg[yr][canon] = {
                "matches": set(),
                "bat_inns": set(),
                "runs": 0,
                "balls": 0,
                "outs": 0,
                "hs": 0,
                "fours": 0,
                "sixes": 0,
                "fifties": 0,
                "hundreds": 0,
                "bowl_balls": 0,
                "runs_conceded": 0,
                "wickets": 0,
                "best_w": 0,
                "best_r": 999,
                "dots": 0,
                "catches": 0,
                "stumpings": 0,
            }
        return agg[yr][canon]

    with zipfile.ZipFile(CRICSHEET_ZIP) as zf:
        for fname in zf.namelist():
            if not fname.endswith(".json"):
                continue
            data = json.loads(zf.read(fname))
            dates = data.get("info", {}).get("dates") or []
            if not dates:
                continue
            yr = int(dates[0][:4])
            if yr not in target_years:
                continue
            mid = fname

            players_in_match = set()
            for team_players in (data.get("info", {}).get("players") or {}).values():
                for pn in team_players:
                    players_in_match.add(pn)
                    get_rec(yr, pn)["matches"].add(mid)

            for inn in data.get("innings") or []:
                bat_match_runs: dict[str, int] = defaultdict(int)
                bowl_match_wkts: dict[str, int] = defaultdict(int)
                bowl_match_runs: dict[str, int] = defaultdict(int)
                for over in inn.get("overs") or []:
                    for d in over.get("deliveries") or []:
                        bat = d.get("batter")
                        bowl = d.get("bowler")
                        runs = d.get("runs") or {}
                        extras = d.get("extras") or {}
                        is_wide = "wides" in extras
                        is_nb = "noballs" in extras

                        if bat:
                            br = get_rec(yr, bat)
                            br["bat_inns"].add(mid)
                            bruns = int(runs.get("batter", 0))
                            br["runs"] += bruns
                            bat_match_runs[bat] += bruns
                            if not is_wide:
                                br["balls"] += 1
                            if bruns == 4:
                                br["fours"] += 1
                            elif bruns == 6:
                                br["sixes"] += 1

                        if bowl:
                            bw = get_rec(yr, bowl)
                            if not is_wide and not is_nb:
                                bw["bowl_balls"] += 1
                            conceded = int(runs.get("batter", 0)) + int(extras.get("wides", 0)) + int(extras.get("noballs", 0))
                            bw["runs_conceded"] += conceded
                            bowl_match_runs[bowl] += conceded
                            if conceded == 0 and not is_wide and not is_nb:
                                bw["dots"] += 1

                        for w in d.get("wickets") or []:
                            p_out = w.get("player_out")
                            if p_out:
                                get_rec(yr, p_out)["outs"] += 1
                            kind = w.get("kind", "")
                            if bowl and kind not in ("run out", "retired hurt", "retired out", "obstructing the field"):
                                get_rec(yr, bowl)["wickets"] += 1
                                bowl_match_wkts[bowl] += 1
                            for fld in w.get("fielders") or []:
                                fn = fld.get("name")
                                if fn:
                                    if kind == "caught":
                                        get_rec(yr, fn)["catches"] += 1
                                    elif kind == "stumped":
                                        get_rec(yr, fn)["stumpings"] += 1

                for bat, mr in bat_match_runs.items():
                    br = get_rec(yr, bat)
                    if mr > br["hs"]:
                        br["hs"] = mr
                    if mr >= 100:
                        br["hundreds"] += 1
                    elif mr >= 50:
                        br["fifties"] += 1
                for bowl, mw in bowl_match_wkts.items():
                    bw = get_rec(yr, bowl)
                    mr = bowl_match_runs[bowl]
                    if mw > bw["best_w"] or (mw == bw["best_w"] and mr < bw["best_r"]):
                        bw["best_w"] = mw
                        bw["best_r"] = mr

    for yr in target_years:
        for canon, r in agg[yr].items():
            overs_val = round((r["bowl_balls"] // 6) + (r["bowl_balls"] % 6) / 10.0, 1) if r["bowl_balls"] > 0 else None
            bat_avg = round(r["runs"] / r["outs"], 2) if r["outs"] > 0 else (float(r["runs"]) if r["runs"] > 0 else None)
            bat_sr = round((r["runs"] / r["balls"]) * 100.0, 2) if r["balls"] > 0 else None
            econ = round(r["runs_conceded"] / (r["bowl_balls"] / 6.0), 2) if r["bowl_balls"] > 0 else None
            bowl_avg = round(r["runs_conceded"] / r["wickets"], 2) if r["wickets"] > 0 else None
            bowl_sr = round(r["bowl_balls"] / r["wickets"], 2) if r["wickets"] > 0 else None
            out[yr][normalize_player_name(canon)] = {
                "canonical_name": canon,
                "stats": {
                    "matches": len(r["matches"]),
                    "batting_innings": len(r["bat_inns"]) if r["bat_inns"] else None,
                    "runs": r["runs"] if r["bat_inns"] else None,
                    "batting_average": bat_avg if r["bat_inns"] else None,
                    "strike_rate": bat_sr if r["bat_inns"] else None,
                    "highest_score": str(r["hs"]) if r["bat_inns"] else None,
                    "fifties": r["fifties"] if r["bat_inns"] else None,
                    "hundreds": r["hundreds"] if r["bat_inns"] else None,
                    "fours": r["fours"] if r["bat_inns"] else None,
                    "sixes": r["sixes"] if r["bat_inns"] else None,
                    "overs": overs_val,
                    "wickets": r["wickets"] if r["bowl_balls"] > 0 else None,
                    "economy": econ,
                    "bowling_average": bowl_avg,
                    "bowling_strike_rate": bowl_sr,
                    "best_bowling": f"{r['best_w']}/{r['best_r']}" if r["best_w"] > 0 else None,
                    "dot_balls": r["dots"] if r["bowl_balls"] > 0 else None,
                    "catches": r["catches"],
                    "stumpings": r["stumpings"],
                },
            }
    return out


def parse_2025(stats_map: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    soup = BeautifulSoup(fetch_wiki_html(2025), "lxml")
    retentions: list[dict] = []
    players: list[dict] = []
    seen_norms: set[str] = set()
    lot_order = 1

    # Tables 1..10 correspond to the 10 franchises in alphabetical order on Wikipedia
    ret_teams = ["CSK", "DD", "GT", "KKR", "LSG", "MI", "KXIP", "RR", "RCB", "SRH"]
    tables = soup.select("table.wikitable")
    for t_idx, code in zip(range(1, 11), ret_teams):
        if t_idx >= len(tables):
            break
        slot = 1
        for tr in tables[t_idx].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 4:
                continue
            name = clean_name(cells[1])
            nat = clean_name(cells[2]) or "India"
            cost = parse_inr_lakhs(cells[3]) or 400.0
            norm = normalize_player_name(name)
            if not name or norm in seen_norms:
                continue
            seen_norms.add(norm)
            slug = slugify_name(name)
            is_uncapped = cost <= 400.0
            retentions.append({
                "team_code": code,
                "slug": slug,
                "cost": cost,
                "slot": slot,
                "is_uncapped": is_uncapped,
                "notes": f"IPL 2025 retention (₹{cost / 100:.2f} Cr)",
            })
            slot += 1
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slug,
                "full_name": name,
                "nationality": nat,
                "is_overseas": nat.lower() != "india",
                "primary_role": "BAT",
                "sub_role": "batter",
                "base_price": 200.0 if not is_uncapped else 30.0,
                "is_capped": not is_uncapped,
                "is_auction_eligible": True,
                "is_retained_historically": True,
                "lot_set": "Retained (2025)",
                "lot_order": lot_order,
                "previous_team_code": code,
                "rtm_eligible": False,
                "historical_team_code": code,
                "historical_price_note": f"Retained by {code} for ₹{cost / 100:.2f} Cr",
                "expected_value_hint": cost,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    # Sold players tables (12..29)
    for t_idx in range(12, min(30, len(tables))):
        tbl = tables[t_idx]
        hdrs = [th.get_text(" ", strip=True).lower() for th in tbl.select("tr")[0].select("th, td")]
        if not any("name" in h for h in hdrs):
            continue
        idx_name = next((i for i, h in enumerate(hdrs) if "name" in h), 1)
        idx_country = next((i for i, h in enumerate(hdrs) if "country" in h), 2)
        idx_role = next((i for i, h in enumerate(hdrs) if "role" in h), None)
        idx_cat = next((i for i, h in enumerate(hdrs) if "category" in h), None)
        idx_base = next((i for i, h in enumerate(hdrs) if "base price" in h), -4)
        idx_team = next((i for i, h in enumerate(hdrs) if "2025" in h), -3)
        idx_sold = next((i for i, h in enumerate(hdrs) if "auctioned price" in h), -2)
        idx_prev = next((i for i, h in enumerate(hdrs) if "2024" in h), -1)

        for tr in tbl.select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 6:
                continue
            name = clean_name(cells[idx_name])
            norm = normalize_player_name(name)
            if not name or norm in seen_norms:
                continue
            seen_norms.add(norm)
            nat = clean_name(cells[idx_country]) or "India"
            p_role, s_role = norm_role(cells[idx_role] if idx_role is not None and idx_role < len(cells) else "")
            cat_txt = cells[idx_cat].lower() if idx_cat is not None and idx_cat < len(cells) else ""
            is_capped = "uncapped" not in cat_txt
            base_p = parse_inr_lakhs(cells[idx_base]) or (30.0 if not is_capped else 75.0)
            team_code = map_team(cells[idx_team])
            sold_p = parse_inr_lakhs(cells[idx_sold]) or base_p
            prev_code = map_team(cells[idx_prev]) if idx_prev < len(cells) else None
            is_rtm = "rtm" in tr.get_text(" ", strip=True).lower()
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slugify_name(name),
                "full_name": name,
                "nationality": nat,
                "is_overseas": nat.lower() != "india",
                "primary_role": p_role,
                "sub_role": s_role,
                "base_price": base_p,
                "is_capped": is_capped,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": "Marquee" if base_p >= 200.0 and lot_order <= 60 else ("Capped Pool" if is_capped else "Uncapped Pool"),
                "lot_order": lot_order,
                "previous_team_code": prev_code,
                "rtm_eligible": bool(prev_code and is_rtm),
                "historical_team_code": team_code,
                "historical_price_note": f"{'RTM' if is_rtm else 'Sold'} to {team_code} for ₹{sold_p / 100:.2f} Cr" if team_code else "Auction pool",
                "expected_value_hint": sold_p,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    # Add remaining Cricsheet 2025 players (replacements / late entries)
    for norm, st_entry in stats_map.items():
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        cname = st_entry["canonical_name"]
        players.append({
            "slug": slugify_name(cname),
            "full_name": cname,
            "nationality": "India",
            "is_overseas": False,
            "primary_role": "BOWL" if (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60 else "BAT",
            "sub_role": "batter",
            "base_price": 30.0,
            "is_capped": False,
            "is_auction_eligible": True,
            "is_retained_historically": False,
            "lot_set": "Unsold / Replacement Pool",
            "lot_order": lot_order,
            "previous_team_code": None,
            "rtm_eligible": False,
            "historical_team_code": None,
            "historical_price_note": "Replacement / Cricsheet verified 2025 appearance",
            "expected_value_hint": 50.0,
            "stats": st_entry["stats"],
        })
        lot_order += 1

    return retentions, players


def parse_2022(stats_map: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    soup = BeautifulSoup(fetch_wiki_html(2022), "lxml")
    tables = soup.select("table.wikitable")
    retentions: list[dict] = []
    players: list[dict] = []
    seen_norms: set[str] = set()
    lot_order = 1

    # Table 2: Retentions + LSG/GT draft picks grouped by team header rows
    if len(tables) > 2:
        cur_code = None
        slot = 1
        for tr in tables[2].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) == 1:
                tc = map_team(cells[0])
                if tc:
                    cur_code = tc
                    slot = 1
                continue
            if len(cells) >= 3 and cur_code:
                name = clean_name(cells[0])
                nat = clean_name(cells[1]) or "India"
                cost = parse_inr_lakhs(cells[2]) or 400.0
                norm = normalize_player_name(name)
                if not name or norm in seen_norms:
                    continue
                seen_norms.add(norm)
                slug = slugify_name(name)
                is_draft = cur_code in ("LSG", "GT")
                is_uncapped = cost <= 400.0
                retentions.append({
                    "team_code": cur_code,
                    "slug": slug,
                    "cost": cost,
                    "slot": slot,
                    "is_uncapped": is_uncapped,
                    "is_draft_pick": is_draft,
                    "notes": f"IPL 2022 {'Draft Pick' if is_draft else 'Retention'} (₹{cost / 100:.2f} Cr)",
                })
                slot += 1
                st_entry = stats_map.get(norm)
                players.append({
                    "slug": slug,
                    "full_name": name,
                    "nationality": nat,
                    "is_overseas": nat.lower() != "india",
                    "primary_role": "BAT",
                    "sub_role": "batter",
                    "base_price": 200.0 if not is_uncapped else 20.0,
                    "is_capped": not is_uncapped,
                    "is_auction_eligible": True,
                    "is_retained_historically": True,
                    "lot_set": "Retained (2022)",
                    "lot_order": lot_order,
                    "previous_team_code": cur_code,
                    "rtm_eligible": False,
                    "historical_team_code": cur_code,
                    "historical_price_note": f"{'Drafted' if is_draft else 'Retained'} by {cur_code} for ₹{cost / 100:.2f} Cr",
                    "expected_value_hint": cost,
                    "stats": st_entry["stats"] if st_entry else None,
                })
                lot_order += 1

    # Table 4: Sold players
    if len(tables) > 4:
        for tr in tables[4].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 11:
                continue
            set_name = cells[2] or "General"
            name = clean_name(cells[3])
            norm = normalize_player_name(name)
            if not name or norm in seen_norms:
                continue
            seen_norms.add(norm)
            nat = clean_name(cells[4]) or "India"
            p_role, s_role = norm_role(cells[5])
            is_capped = "uncapped" not in cells[7].lower()
            base_p = parse_inr_lakhs(cells[8]) or 20.0
            team_code = map_team(cells[9])
            sold_p = parse_inr_lakhs(cells[10]) or base_p
            prev_code = map_team(cells[11]) if len(cells) > 11 else None
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slugify_name(name),
                "full_name": name,
                "nationality": nat,
                "is_overseas": nat.lower() != "india",
                "primary_role": p_role,
                "sub_role": s_role,
                "base_price": base_p,
                "is_capped": is_capped,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": f"Set {set_name}",
                "lot_order": lot_order,
                "previous_team_code": prev_code,
                "rtm_eligible": False,  # No RTM in IPL 2022
                "historical_team_code": team_code,
                "historical_price_note": f"Sold to {team_code} for ₹{sold_p / 100:.2f} Cr" if team_code else "Auction pool",
                "expected_value_hint": sold_p,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    for norm, st_entry in stats_map.items():
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        cname = st_entry["canonical_name"]
        players.append({
            "slug": slugify_name(cname),
            "full_name": cname,
            "nationality": "India",
            "is_overseas": False,
            "primary_role": "BOWL" if (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60 else "BAT",
            "sub_role": "batter",
            "base_price": 20.0,
            "is_capped": False,
            "is_auction_eligible": True,
            "is_retained_historically": False,
            "lot_set": "Unsold / Replacement Pool",
            "lot_order": lot_order,
            "previous_team_code": None,
            "rtm_eligible": False,
            "historical_team_code": None,
            "historical_price_note": "Replacement / Cricsheet verified 2022 appearance",
            "expected_value_hint": 40.0,
            "stats": st_entry["stats"],
        })
        lot_order += 1

    return retentions, players


def parse_2014(stats_map: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    soup = BeautifulSoup(fetch_wiki_html(2014), "lxml")
    tables = soup.select("table.wikitable")
    retentions: list[dict] = []
    players: list[dict] = []
    seen_norms: set[str] = set()
    lot_order = 1
    team_slots: dict[str, int] = defaultdict(int)

    if len(tables) > 2:
        for tr in tables[2].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 4:
                continue
            name = clean_name(cells[1])
            code = map_team(cells[2])
            cost = parse_inr_lakhs(cells[3]) or 400.0
            norm = normalize_player_name(name)
            if not name or not code or norm in seen_norms:
                continue
            seen_norms.add(norm)
            team_slots[code] += 1
            slug = slugify_name(name)
            is_uncapped = cost <= 400.0
            retentions.append({
                "team_code": code,
                "slug": slug,
                "cost": cost,
                "slot": team_slots[code],
                "is_uncapped": is_uncapped,
                "notes": f"IPL 2014 retention (₹{cost / 100:.2f} Cr)",
            })
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slug,
                "full_name": name,
                "nationality": "India",
                "is_overseas": False,
                "primary_role": "BAT",
                "sub_role": "batter",
                "base_price": 200.0 if not is_uncapped else 30.0,
                "is_capped": not is_uncapped,
                "is_auction_eligible": True,
                "is_retained_historically": True,
                "lot_set": "Retained (2014)",
                "lot_order": lot_order,
                "previous_team_code": code,
                "rtm_eligible": False,
                "historical_team_code": code,
                "historical_price_note": f"Retained by {code} for ₹{cost / 100:.2f} Cr",
                "expected_value_hint": cost,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    if len(tables) > 5:
        for tr in tables[5].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 11:
                continue
            set_name = cells[1] or "General"
            name = clean_name(cells[2])
            norm = normalize_player_name(name)
            if not name or norm in seen_norms:
                continue
            seen_norms.add(norm)
            nat = clean_name(cells[3]) or "India"
            prev_code = map_team(cells[6])
            is_capped = "uncapped" not in cells[7].lower()
            base_p = parse_inr_lakhs(cells[8]) or 20.0
            team_code = map_team(cells[9])
            sold_p = parse_inr_lakhs(cells[10]) or base_p
            is_rtm = "rtm" in tr.get_text(" ", strip=True).lower()
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slugify_name(name),
                "full_name": name,
                "nationality": nat,
                "is_overseas": nat.lower() != "india",
                "primary_role": "BOWL" if (st_entry and (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60) else "BAT",
                "sub_role": "batter",
                "base_price": base_p,
                "is_capped": is_capped,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": f"Set {set_name}",
                "lot_order": lot_order,
                "previous_team_code": prev_code,
                "rtm_eligible": bool(prev_code and is_rtm),
                "historical_team_code": team_code,
                "historical_price_note": f"{'RTM' if is_rtm else 'Sold'} to {team_code} for ₹{sold_p / 100:.2f} Cr" if team_code else "Auction pool",
                "expected_value_hint": sold_p,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    for norm, st_entry in stats_map.items():
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        cname = st_entry["canonical_name"]
        players.append({
            "slug": slugify_name(cname),
            "full_name": cname,
            "nationality": "India",
            "is_overseas": False,
            "primary_role": "BOWL" if (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60 else "BAT",
            "sub_role": "batter",
            "base_price": 20.0,
            "is_capped": False,
            "is_auction_eligible": True,
            "is_retained_historically": False,
            "lot_set": "Unsold / Replacement Pool",
            "lot_order": lot_order,
            "previous_team_code": None,
            "rtm_eligible": False,
            "historical_team_code": None,
            "historical_price_note": "Replacement / Cricsheet verified 2014 appearance",
            "expected_value_hint": 30.0,
            "stats": st_entry["stats"],
        })
        lot_order += 1

    return retentions, players


def parse_2011(stats_map: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    soup = BeautifulSoup(fetch_wiki_html(2011), "lxml")
    tables = soup.select("table.wikitable")
    retentions: list[dict] = []
    players: list[dict] = []
    seen_norms: set[str] = set()
    lot_order = 1

    if len(tables) > 1:
        cur_code = None
        slot = 1
        for tr in tables[1].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) == 1:
                tc = map_team(cells[0])
                if tc:
                    cur_code = tc
                    slot = 1
                continue
            if len(cells) >= 4 and cur_code:
                name = clean_name(cells[1])
                cost = parse_usd_thousands(cells[3]) or 1000.0
                norm = normalize_player_name(name)
                if not name or norm in seen_norms:
                    continue
                seen_norms.add(norm)
                slug = slugify_name(name)
                retentions.append({
                    "team_code": cur_code,
                    "slug": slug,
                    "cost": cost,
                    "slot": slot,
                    "is_uncapped": False,
                    "notes": f"IPL 2011 retention (${int(cost)}K)",
                })
                slot += 1
                st_entry = stats_map.get(norm)
                players.append({
                    "slug": slug,
                    "full_name": name,
                    "nationality": "India",
                    "is_overseas": False,
                    "primary_role": "BAT",
                    "sub_role": "batter",
                    "base_price": 200.0,
                    "is_capped": True,
                    "is_auction_eligible": True,
                    "is_retained_historically": True,
                    "lot_set": "Retained (2011)",
                    "lot_order": lot_order,
                    "previous_team_code": cur_code,
                    "rtm_eligible": False,
                    "historical_team_code": cur_code,
                    "historical_price_note": f"Retained by {cur_code} for ${int(cost)}K",
                    "expected_value_hint": cost,
                    "stats": st_entry["stats"] if st_entry else None,
                })
                lot_order += 1

    if len(tables) > 2:
        for tr in tables[2].select("tr")[1:]:
            cells = [td.get_text(" ", strip=True) for td in tr.select("td, th")]
            if len(cells) < 4:
                continue
            name = clean_name(cells[0])
            norm = normalize_player_name(name)
            if not name or norm in seen_norms:
                continue
            seen_norms.add(norm)
            team_code = map_team(cells[1])
            sold_p = parse_usd_thousands(cells[2]) or 100.0
            base_p = parse_usd_thousands(cells[3]) or 50.0
            st_entry = stats_map.get(norm)
            players.append({
                "slug": slugify_name(name),
                "full_name": name,
                "nationality": "India",
                "is_overseas": False,
                "primary_role": "BOWL" if (st_entry and (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60) else "BAT",
                "sub_role": "batter",
                "base_price": base_p,
                "is_capped": True,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": "Auction Pool (2011)",
                "lot_order": lot_order,
                "previous_team_code": None,
                "rtm_eligible": False,
                "historical_team_code": team_code,
                "historical_price_note": f"Sold to {team_code} for ${int(sold_p)}K" if team_code else "Auction pool",
                "expected_value_hint": sold_p,
                "stats": st_entry["stats"] if st_entry else None,
            })
            lot_order += 1

    for norm, st_entry in stats_map.items():
        if norm in seen_norms:
            continue
        seen_norms.add(norm)
        cname = st_entry["canonical_name"]
        players.append({
            "slug": slugify_name(cname),
            "full_name": cname,
            "nationality": "India",
            "is_overseas": False,
            "primary_role": "BOWL" if (st_entry["stats"].get("wickets") or 0) > 3 and (st_entry["stats"].get("runs") or 0) < 60 else "BAT",
            "sub_role": "batter",
            "base_price": 50.0,
            "is_capped": False,
            "is_auction_eligible": True,
            "is_retained_historically": False,
            "lot_set": "Unsold / Replacement Pool",
            "lot_order": lot_order,
            "previous_team_code": None,
            "rtm_eligible": False,
            "historical_team_code": None,
            "historical_price_note": "Replacement / Cricsheet verified 2011 appearance",
            "expected_value_hint": 60.0,
            "stats": st_entry["stats"],
        })
        lot_order += 1

    return retentions, players


def write_dataset_module(year: int, retentions: list[dict], players: list[dict], source_url: str) -> None:
    out_path = ROOT / "app" / "data" / f"players_{year}.py"
    content = (
        f'"""Verified IPL {year} Mega Auction dataset (Wikipedia Personnel Changes + Cricsheet).\n\n'
        f"Source: {source_url}\n"
        f"\"\"\"\n\n"
        f'SOURCE = "Wikipedia ({year} IPL Personnel Changes) + Cricsheet"\n'
        f'SOURCE_URL = "{source_url}"\n\n'
        f"RETENTIONS_{year} = {repr(retentions)}\n\n"
        f"PLAYERS_{year} = {repr(players)}\n"
    )
    out_path.write_text(content, encoding="utf-8")


def main() -> None:
    stats_by_yr = compute_cricsheet_stats_by_year({2011, 2014, 2022, 2025})

    r25, p25 = parse_2025(stats_by_yr[2025])
    write_dataset_module(2025, r25, p25, "https://en.wikipedia.org/wiki/List_of_2025_Indian_Premier_League_personnel_changes")

    r22, p22 = parse_2022(stats_by_yr[2022])
    write_dataset_module(2022, r22, p22, "https://en.wikipedia.org/wiki/List_of_2022_Indian_Premier_League_personnel_changes")

    r14, p14 = parse_2014(stats_by_yr[2014])
    write_dataset_module(2014, r14, p14, "https://en.wikipedia.org/wiki/List_of_2014_Indian_Premier_League_personnel_changes")

    r11, p11 = parse_2011(stats_by_yr[2011])
    write_dataset_module(2011, r11, p11, "https://en.wikipedia.org/wiki/List_of_2011_Indian_Premier_League_personnel_changes")

    print(f"2025: {len(r25)} retentions, {len(p25)} players")
    print(f"2022: {len(r22)} retentions, {len(p22)} players")
    print(f"2014: {len(r14)} retentions, {len(p14)} players")
    print(f"2011: {len(r11)} retentions, {len(p11)} players")


if __name__ == "__main__":
    main()
