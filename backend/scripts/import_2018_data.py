"""Scrape & import complete, verified IPL 2018 auction pool, retentions, RTM eligibility,
replacement/unsold players, and actual IPL 2018 season stats from Wikipedia + Cricsheet.

Usage:
    python backend/scripts/import_2018_data.py
"""

from __future__ import annotations

import io
import json
import os
import re
import unicodedata
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Optional

from bs4 import BeautifulSoup

WIKI_PERSONNEL_URL = "https://en.wikipedia.org/wiki/List_of_2018_Indian_Premier_League_personnel_changes"
WIKI_SEASON_URL = "https://en.wikipedia.org/wiki/2018_Indian_Premier_League"
CRICSHEET_URL = "https://cricsheet.org/downloads/ipl_male_json.zip"

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = Path(__file__).resolve().parent / ".cache"
OUT_FILE = ROOT / "app" / "data" / "players_2018.py"

TEAM_NAME_TO_CODE = {
    "Chennai Super Kings": "CSK",
    "Delhi Daredevils": "DD",
    "Delhi Capitals": "DD",
    "Kings XI Punjab": "KXIP",
    "Punjab Kings": "KXIP",
    "Kolkata Knight Riders": "KKR",
    "Mumbai Indians": "MI",
    "Rajasthan Royals": "RR",
    "Royal Challengers Bangalore": "RCB",
    "Royal Challengers Bengaluru": "RCB",
    "Sunrisers Hyderabad": "SRH",
}

# Verified notable unsold players from the 2018 IPL Auction (Indian Express / India Today / MyKhel / CricTracker)
VERIFIED_UNSOLD_2018 = [
    {"full_name": "Hashim Amla", "country": "South Africa", "role": "BAT", "base_price": 150.0, "capped": True, "set": "U-BAT1", "is_opener": True, "source": "https://www.mykhel.com/cricket/ipl-2018-auction-list-of-sold-and-unsold-players-081808.html"},
    {"full_name": "Joe Root", "country": "England", "role": "BAT", "base_price": 150.0, "capped": True, "set": "U-BAT1", "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Jonny Bairstow", "country": "England", "role": "WK", "base_price": 150.0, "capped": True, "set": "U-WK1", "is_opener": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Lasith Malinga", "country": "Sri Lanka", "role": "BOWL", "base_price": 100.0, "capped": True, "set": "U-BOWL1", "death_bowler": True, "powerplay_bowler": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Dale Steyn", "country": "South Africa", "role": "BOWL", "base_price": 150.0, "capped": True, "set": "U-BOWL1", "powerplay_bowler": True, "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
    {"full_name": "James Faulkner", "country": "Australia", "role": "AR", "base_price": 200.0, "capped": True, "set": "U-AR1", "death_bowler": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Josh Hazlewood", "country": "Australia", "role": "BOWL", "base_price": 200.0, "capped": True, "set": "U-BOWL1", "powerplay_bowler": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Ishant Sharma", "country": "India", "role": "BOWL", "base_price": 75.0, "capped": True, "set": "U-BOWL1", "powerplay_bowler": True, "source": "https://www.mykhel.com/cricket/ipl-2018-auction-list-of-sold-and-unsold-players-081808.html"},
    {"full_name": "Martin Guptill", "country": "New Zealand", "role": "BAT", "base_price": 75.0, "capped": True, "set": "U-BAT1", "is_opener": True, "source": "https://indianexpress.com/article/sports/ipl-2018/"},
    {"full_name": "Eoin Morgan", "country": "England", "role": "BAT", "base_price": 200.0, "capped": True, "set": "U-BAT1", "is_finisher": True, "source": "https://www.mykhel.com/cricket/ipl-2018-auction-list-of-sold-and-unsold-players-081808.html"},
    {"full_name": "Angelo Mathews", "country": "Sri Lanka", "role": "AR", "base_price": 200.0, "capped": True, "set": "U-AR1", "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Adam Zampa", "country": "Australia", "role": "BOWL", "base_price": 100.0, "capped": True, "set": "U-SPIN1", "sub_role": "spinner", "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Samuel Badree", "country": "West Indies", "role": "BOWL", "base_price": 100.0, "capped": True, "set": "U-SPIN1", "sub_role": "spinner", "powerplay_bowler": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Lendl Simmons", "country": "Trinidad and Tobago", "role": "BAT", "base_price": 150.0, "capped": True, "set": "U-BAT1", "is_opener": True, "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
    {"full_name": "Pragyan Ojha", "country": "India", "role": "BOWL", "base_price": 50.0, "capped": True, "set": "U-SPIN1", "sub_role": "spinner", "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
    {"full_name": "Varun Aaron", "country": "India", "role": "BOWL", "base_price": 50.0, "capped": True, "set": "U-BOWL2", "source": "https://indianexpress.com/article/sports/ipl-2018/"},
    {"full_name": "Ashok Dinda", "country": "India", "role": "BOWL", "base_price": 50.0, "capped": True, "set": "U-BOWL2", "source": "https://indianexpress.com/article/sports/ipl-2018/"},
    {"full_name": "Unmukt Chand", "country": "India", "role": "BAT", "base_price": 20.0, "capped": False, "set": "Uncapped", "is_opener": True, "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
    {"full_name": "Shaun Marsh", "country": "Australia", "role": "BAT", "base_price": 150.0, "capped": True, "set": "U-BAT2", "is_opener": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Moises Henriques", "country": "Australia", "role": "AR", "base_price": 150.0, "capped": True, "set": "U-AR2", "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Thisara Perera", "country": "Sri Lanka", "role": "AR", "base_price": 50.0, "capped": True, "set": "U-AR2", "is_finisher": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Kusal Perera", "country": "Sri Lanka", "role": "WK", "base_price": 50.0, "capped": True, "set": "U-WK2", "is_opener": True, "source": "https://www.indiatoday.in/sports/cricket/story/ipl-2018-auction-unsold-players-list-1155689-2018-01-28"},
    {"full_name": "Rishi Dhawan", "country": "India", "role": "AR", "base_price": 50.0, "capped": True, "set": "U-AR2", "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
    {"full_name": "Irfaan Pathan", "country": "India", "role": "AR", "base_price": 50.0, "capped": True, "set": "U-AR2", "source": "https://www.crictracker.com/ipl-2018-auction-complete-list-of-sold-and-unsold-players/"},
]

# Metadata for the 18 retained players (role, nationality, etc.)
RETAINED_META = {
    "MS Dhoni": {"country": "India", "role": "WK", "sub_role": "finisher", "is_finisher": True},
    "Suresh Raina": {"country": "India", "role": "BAT", "sub_role": "middle_order"},
    "Ravindra Jadeja": {"country": "India", "role": "AR", "sub_role": "spin_ar"},
    "Rishabh Pant": {"country": "India", "role": "WK", "sub_role": "middle_order", "is_finisher": True},
    "Chris Morris": {"country": "South Africa", "role": "AR", "sub_role": "pace_ar", "death_bowler": True, "is_finisher": True},
    "Shreyas Iyer": {"country": "India", "role": "BAT", "sub_role": "middle_order"},
    "Axar Patel": {"country": "India", "role": "AR", "sub_role": "spin_ar"},
    "Sunil Narine": {"country": "Trinidad and Tobago", "role": "AR", "sub_role": "spin_ar", "is_opener": True, "powerplay_bowler": True},
    "Andre Russell": {"country": "Jamaica", "role": "AR", "sub_role": "pace_ar", "death_bowler": True, "is_finisher": True},
    "Rohit Sharma": {"country": "India", "role": "BAT", "sub_role": "middle_order"},
    "Hardik Pandya": {"country": "India", "role": "AR", "sub_role": "pace_ar", "is_finisher": True, "death_bowler": True},
    "Jasprit Bumrah": {"country": "India", "role": "BOWL", "sub_role": "pacer", "powerplay_bowler": True, "death_bowler": True},
    "Steve Smith": {"country": "Australia", "role": "BAT", "sub_role": "middle_order"},
    "Virat Kohli": {"country": "India", "role": "BAT", "sub_role": "top_order"},
    "AB de Villiers": {"country": "South Africa", "role": "BAT", "sub_role": "middle_order", "is_finisher": True},
    "Sarfaraz Khan": {"country": "India", "role": "BAT", "sub_role": "finisher", "is_finisher": True},
    "David Warner": {"country": "Australia", "role": "BAT", "sub_role": "opener", "is_opener": True},
    "Bhuvneshwar Kumar": {"country": "India", "role": "BOWL", "sub_role": "pacer", "powerplay_bowler": True, "death_bowler": True},
}

# Known Cricsheet short-name aliases -> Full name
CRICSHEET_NAME_OVERRIDES = {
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
    "SN Khan": "Sarfaraz Khan",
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
    "Rashid Khan": "Rashid Khan",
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
    "Yuvraj Singh": "Yuvraj Singh",
    "Harbhajan Singh": "Harbhajan Singh",
    "A Mishra": "Amit Mishra",
    "JJ Roy": "Jason Roy",
    "SW Billings": "Sam Billings",
    "DL Chahar": "Deepak Chahar",
    "SN Thakur": "Shardul Thakur",
    "Kuldeep Yadav": "Kuldeep Yadav",
    "MA Agarwal": "Mayank Agarwal",
    "KK Nair": "Karun Nair",
    "BB McCullum": "Brendon McCullum",
    "PA Patel": "Parthiv Patel",
    "WP Saha": "Wriddhiman Saha",
    "YK Pathan": "Yusuf Pathan",
    "V Shankar": "Vijay Shankar",
    "PP Shaw": "Prithvi Shaw",
    "S Gill": "Shubman Gill",
    "M Prasidh Krishna": "Prasidh Krishna",
    "AS Yadav": "Suryakumar Yadav",
    "Mujeeb Ur Rahman": "Mujeeb Zadran",
    "Mujeeb Zadran": "Mujeeb Zadran",
    "Sandeep Lamichhane": "Sandeep Lamichhane",
    "JPR Scantlebury-Searles": "Javon Searles",
    "TK Curran": "Tom Curran",
    "LE Plunkett": "Liam Plunkett",
    "MJ McClenaghan": "Mitchell McClenaghan",
    "CJ Anderson": "Corey Anderson",
    "AD Hales": "Alex Hales",
    "H Klaasen": "Heinrich Klaasen",
    "AF Milne": "Adam Milne",
    "IS Sodhi": "Ish Sodhi",
    "DJ Willey": "David Willey",
    "CJ Dala": "Junior Dala",
    "TG Southee": "Tim Southee",
    "C de Grandhomme": "Colin de Grandhomme",
    "MM Ali": "Moeen Ali",
    "CR Woakes": "Chris Woakes",
    "E Lewis": "Evin Lewis",
    "DJ Short": "D'Arcy Short",
    "K Gowtham": "Krishnappa Gowtham",
    "RD Chahar": "Rahul Chahar",
    "R Tewatia": "Rahul Tewatia",
    "S Gopal": "Shreyas Gopal",
    "M Markande": "Mayank Markande",
    "KK Ahmed": "Khaleel Ahmed",
    "S Kaul": "Siddarth Kaul",
    "Mohammed Shami": "Mohammed Shami",
    "Mohammed Siraj": "Mohammed Siraj",
    "KV Sharma": "Karn Sharma",
    "MM Sharma": "Mohit Sharma",
    "AS Rajpoot": "Ankit Rajpoot",
    "Washington Sundar": "Washington Sundar",
    "S Nadeem": "Shahbaz Nadeem",
    "M Vohra": "Manan Vohra",
    "MK Tiwary": "Manoj Tiwary",
    "RK Singh": "Rinku Singh",
    "R Parag": "Riyan Parag",
    "Abhishek Sharma": "Abhishek Sharma",
    "Avesh Khan": "Avesh Khan",
    "HV Patel": "Harshal Patel",
    "Shivam Mavi": "Shivam Mavi",
    "N Saini": "Navdeep Saini",
    "SS Cottrell": "Sheldon Cottrell",
    "SO Hetmyer": "Shimron Hetmyer",
    "J Yadav": "Jayant Yadav",
    "M Ashwin": "Murugan Ashwin",
    "P Negi": "Pawan Negi",
    "R Bhatia": "Rajat Bhatia",
    "PJ Sangwan": "Pradeep Sangwan",
    "B Stanlake": "Billy Stanlake",
    "S Lamichhane": "Sandeep Lamichhane",
    "Shakib Al Hasan": "Shakib Al Hasan",
    "Mustafizur Rahman": "Mustafizur Rahman",
    "Mohammad Nabi": "Mohammad Nabi",
    "L Ngidi": "Lungi Ngidi",
    "Imran Tahir": "Imran Tahir",
    "C Munro": "Colin Munro",
    "DT Christian": "Dan Christian",
    "AJ Finch": "Aaron Finch",
    "MG Johnson": "Mitchell Johnson",
    "MA Starc": "Mitchell Starc",
    "JP Duminy": "JP Duminy",
    "MJ Santner": "Mitchell Santner",
    "A Dananjaya": "Akila Dananjaya",
    "D Pretorius": "Dwaine Pretorius",
    "KMA Paul": "Keemo Paul",
    "SP Goswami": "Shreevats Goswami",
    "NV Ojha": "Naman Ojha",
    "AP Tare": "Aditya Tare",
    "Ishan Kishan": "Ishan Kishan",
    "RA Tripathi": "Rahul Tripathi",
    "T Natarajan": "T Natarajan",
    "Basil Thampi": "Basil Thampi",
    "R Vinay Kumar": "Vinay Kumar",
    "DS Kulkarni": "Dhawal Kulkarni",
    "Sandeep Sharma": "Sandeep Sharma",
    "B Laughlin": "Ben Laughlin",
    "BA Laughlin": "Ben Laughlin",
    "AJ Tye": "Andrew Tye",
    "K Khejroliya": "Kulwant Khejroliya",
    "Mandeep Singh": "Mandeep Singh",
    "Gurkeerat Singh": "Gurkeerat Singh Mann",
    "KS Bharat": "Srikar Bharat",
    "Yashpal Singh": "Yashpal Singh",
    "Rinku Singh": "Rinku Singh",
    "A Tomar": "Akshdeep Nath",
    "Akshdeep Nath": "Akshdeep Nath",
    "Surya Kumar Yadav": "Suryakumar Yadav",
    "KMA Paul": "Keemo Paul",
    "Suryakumar Yadav": "Suryakumar Yadav",
    "M Vijay": "Murali Vijay",
}


def slugify(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s.strip().lower()).strip("-")
    return s


def map_role(role_text: str) -> tuple[str, Optional[str]]:
    r = role_text.lower()
    if "wicket" in r or "wk" in r:
        return "WK", "wk_bat"
    if "all" in r:
        return "AR", "all_rounder"
    if "bowl" in r:
        return "BOWL", "bowler"
    return "BAT", "batter"


def parse_crore_value(text: str) -> float:
    m = re.search(r"([\d.]+)\s*crore", text, re.I)
    if m:
        return round(float(m.group(1)) * 100.0, 2)
    m = re.search(r"([\d.]+)\s*lakh", text, re.I)
    if m:
        return round(float(m.group(1)), 2)
    return 0.0


def fetch_html(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=20).read().decode("utf-8", errors="replace")


def parse_wikipedia_personnel() -> tuple[list[dict], list[dict], list[dict]]:
    html = fetch_html(WIKI_PERSONNEL_URL)
    soup = BeautifulSoup(html, "html.parser")
    tables = soup.find_all("table", class_="wikitable")

    # 1. Retained players (Table 0)
    retentions: list[dict] = []
    t0 = tables[0]
    current_team_code = None
    slot_counter = defaultdict(int)
    for tr in t0.find_all("tr")[1:]:
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])]
        if not cells:
            continue
        if len(cells) == 1 and cells[0] in TEAM_NAME_TO_CODE:
            current_team_code = TEAM_NAME_TO_CODE[cells[0]]
            continue
        if len(cells) >= 5 and current_team_code:
            name = re.sub(r"\[.*?\]", "", cells[2]).strip()
            salary_lakh = parse_crore_value(cells[3])
            deduction_lakh = parse_crore_value(cells[4])
            slot_counter[current_team_code] += 1
            retentions.append(
                {
                    "team_code": current_team_code,
                    "full_name": name,
                    "slug": slugify(name),
                    "salary": salary_lakh,
                    "cost": deduction_lakh or salary_lakh,
                    "slot": slot_counter[current_team_code],
                    "is_uncapped": name == "Sarfaraz Khan",
                    "notes": f"IPL 2018 retention (salary ₹{salary_lakh / 100:.2f} Cr, purse deduction ₹{(deduction_lakh or salary_lakh) / 100:.2f} Cr)",
                }
            )

    # 2. Sold players (Table 5)
    sold_players: list[dict] = []
    t5 = tables[5]
    for idx, tr in enumerate(t5.find_all("tr")[1:], start=1):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])]
        if len(cells) < 10:
            continue
        set_no_raw = cells[0]
        set_code = cells[1]
        name = re.sub(r"\[.*?\]", "", cells[2]).strip()
        country = re.sub(r"\[.*?\]", "", cells[3]).strip()
        role_raw = cells[4]
        capped_raw = cells[6]
        base_raw = re.sub(r"[^\d.]", "", cells[7])
        team_raw = cells[8]
        price_raw = re.sub(r"[^\d.]", "", cells[9])
        prev_team_raw = cells[10] if len(cells) > 10 else ""
        all_teams_raw = cells[11] if len(cells) > 11 else ""

        is_rtm = "[RTM]" in team_raw or "RTM" in team_raw
        team_clean = re.sub(r"\[.*?\]", "", team_raw).strip()
        team_code = TEAM_NAME_TO_CODE.get(team_clean)

        prev_clean = re.sub(r"[*\[\]]", "", prev_team_raw).strip()
        prev_code = TEAM_NAME_TO_CODE.get(prev_clean)
        if not prev_code and is_rtm:
            # In 2018, CSK/RR players returned from RPS/GL or 2015 franchise
            prev_code = team_code
        if is_rtm and not prev_code:
            prev_code = team_code

        role, sub_role = map_role(role_raw)
        base_price = float(base_raw) if base_raw else 20.0
        sold_price = float(price_raw) if price_raw else base_price
        is_overseas = country.lower() != "india"
        is_capped = "uncapped" not in capped_raw.lower()

        lot_set = f"Set {set_no_raw} ({set_code})"
        if set_code.startswith("M"):
            lot_set = f"Marquee ({set_code})"
        elif not is_capped:
            lot_set = f"Uncapped ({set_code})"

        sold_players.append(
            {
                "slug": slugify(name),
                "full_name": name,
                "nationality": country,
                "is_overseas": is_overseas,
                "primary_role": role,
                "sub_role": sub_role,
                "base_price": base_price,
                "is_capped": is_capped,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": lot_set,
                "lot_order": idx,
                "previous_team_code": prev_code if (is_rtm or prev_code) else None,
                "rtm_eligible": is_rtm,
                "historical_team_code": team_code,
                "historical_price_note": f"{'RTM' if is_rtm else 'Sold'} to {team_code} for ₹{sold_price / 100:.2f} Cr" if team_code else None,
                "expected_value_hint": max(base_price * 1.15, sold_price),
                "is_opener": False,
                "is_finisher": False,
                "powerplay_bowler": False,
                "death_bowler": False,
                "source_url": WIKI_PERSONNEL_URL,
            }
        )

    # 3. Replacement players (Table 6 - originally unsold in 2018 auction)
    replacements: list[dict] = []
    t6 = tables[6]
    seen_sold_slugs = {p["slug"] for p in sold_players}
    seen_ret_slugs = {r["slug"] for r in retentions}
    for tr in t6.find_all("tr")[1:]:
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["th", "td"])]
        if len(cells) < 8:
            continue
        rep_name = re.sub(r"\[.*?\]", "", cells[5]).strip()
        if not rep_name:
            continue
        rep_slug = slugify(rep_name)
        if rep_slug in seen_sold_slugs or rep_slug in seen_ret_slugs:
            continue
        rep_team = TEAM_NAME_TO_CODE.get(cells[1].strip())
        rep_base_raw = re.sub(r"[^\d.]", "", cells[7])
        rep_base = float(rep_base_raw) if rep_base_raw else 50.0
        replacements.append(
            {
                "slug": rep_slug,
                "full_name": rep_name,
                "rep_team": rep_team,
                "base_price": rep_base,
                "reason": cells[3].strip(),
                "replaced_player": re.sub(r"\[.*?\]", "", cells[0]).strip(),
            }
        )

    return retentions, sold_players, replacements


def compute_cricsheet_2018_stats() -> tuple[dict[str, dict], dict[str, dict]]:
    """Download/read Cricsheet IPL JSON and compute exact 2018 player stats & team match results."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CACHE_DIR / "ipl_male_json.zip"
    if not zip_path.exists():
        print("Downloading Cricsheet IPL JSON archive (~5.2 MB)...")
        data = urllib.request.urlopen(urllib.request.Request(CRICSHEET_URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=45).read()
        zip_path.write_bytes(data)

    z = zipfile.ZipFile(zip_path)
    bat_stats: dict[str, dict] = defaultdict(lambda: {
        "matches": set(),
        "innings_set": set(),
        "runs": 0,
        "balls": 0,
        "outs": 0,
        "innings_runs": defaultdict(int),
        "fours": 0,
        "sixes": 0,
    })
    bowl_stats: dict[str, dict] = defaultdict(lambda: {
        "matches": set(),
        "legal_balls": 0,
        "runs_conceded": 0,
        "wickets": 0,
        "dot_balls": 0,
        "match_figures": defaultdict(lambda: [0, 0]),  # match_id -> [wkts, runs]
    })
    field_stats: dict[str, dict] = defaultdict(lambda: {"catches": 0, "stumpings": 0})
    team_records: dict[str, dict] = defaultdict(lambda: {"played": 0, "won": 0, "lost": 0, "nr": 0, "playoff_matches": 0})

    bowler_wicket_kinds = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}

    for fname in z.namelist():
        if not fname.endswith(".json"):
            continue
        match = json.loads(z.read(fname).decode("utf-8"))
        info = match.get("info", {})
        dates = info.get("dates", [])
        if not dates or not dates[0].startswith("2018-"):
            continue

        match_id = fname
        teams = info.get("teams", [])
        stage = info.get("event", {}).get("stage")
        is_playoff = bool(stage)
        outcome = info.get("outcome", {})
        winner = outcome.get("winner")

        if not is_playoff:
            for t in teams:
                code = TEAM_NAME_TO_CODE.get(t)
                if not code:
                    continue
                team_records[code]["played"] += 1
                if not winner:
                    team_records[code]["nr"] += 1
                elif winner == t:
                    team_records[code]["won"] += 1
                else:
                    team_records[code]["lost"] += 1
        else:
            for t in teams:
                code = TEAM_NAME_TO_CODE.get(t)
                if code:
                    team_records[code]["playoff_matches"] += 1

        # Track appearances from players registry
        for team_name, plist in info.get("players", {}).items():
            for pname in plist:
                bat_stats[pname]["matches"].add(match_id)
                bowl_stats[pname]["matches"].add(match_id)

        for inn_idx, inn in enumerate(match.get("innings", [])):
            if inn.get("super_over"):
                continue
            for over in inn.get("overs", []):
                for deliv in over.get("deliveries", []):
                    batter = deliv["batter"]
                    bowler = deliv["bowler"]
                    runs = deliv.get("runs", {})
                    extras = deliv.get("extras", {})
                    is_wide = "wides" in extras
                    is_noball = "noballs" in extras

                    # Batting
                    bat_stats[batter]["innings_set"].add((match_id, inn_idx))
                    b_runs = runs.get("batter", 0)
                    bat_stats[batter]["runs"] += b_runs
                    bat_stats[batter]["innings_runs"][(match_id, inn_idx)] += b_runs
                    if not is_wide:
                        bat_stats[batter]["balls"] += 1
                    if b_runs == 4:
                        bat_stats[batter]["fours"] += 1
                    elif b_runs == 6:
                        bat_stats[batter]["sixes"] += 1

                    # Bowling
                    conceded = b_runs + extras.get("wides", 0) + extras.get("noballs", 0)
                    bowl_stats[bowler]["runs_conceded"] += conceded
                    bowl_stats[bowler]["match_figures"][match_id][1] += conceded
                    if not is_wide and not is_noball:
                        bowl_stats[bowler]["legal_balls"] += 1
                        if conceded == 0:
                            bowl_stats[bowler]["dot_balls"] += 1

                    for w in deliv.get("wickets", []):
                        out_player = w.get("player_out")
                        if out_player:
                            bat_stats[out_player]["outs"] += 1
                        kind = w.get("kind", "")
                        if kind in bowler_wicket_kinds:
                            bowl_stats[bowler]["wickets"] += 1
                            bowl_stats[bowler]["match_figures"][match_id][0] += 1
                        for fld in w.get("fielders", []):
                            fn = fld.get("name")
                            if not fn:
                                continue
                            if kind in ("caught", "caught and bowled"):
                                field_stats[fn]["catches"] += 1
                            elif kind == "stumped":
                                field_stats[fn]["stumpings"] += 1

    # Merge into canonical per-player dict keyed by normalized full name
    all_names = set(bat_stats.keys()) | set(bowl_stats.keys()) | set(field_stats.keys())
    merged_stats: dict[str, dict] = {}
    for raw_name in all_names:
        bs = bat_stats[raw_name]
        bw = bowl_stats[raw_name]
        fs = field_stats[raw_name]
        matches = len(bs["matches"] | bw["matches"])
        if matches == 0:
            continue

        inns = len(bs["innings_set"])
        runs = bs["runs"]
        balls = bs["balls"]
        outs = bs["outs"]
        bat_avg = round(runs / outs, 2) if outs > 0 else (float(runs) if inns > 0 and runs > 0 else None)
        sr = round((runs / balls) * 100.0, 2) if balls > 0 else None

        inn_scores = list(bs["innings_runs"].values())
        fifties = sum(1 for s in inn_scores if 50 <= s < 100)
        hundreds = sum(1 for s in inn_scores if s >= 100)
        hs_val = max(inn_scores) if inn_scores else None
        hs_str = str(hs_val) if hs_val is not None else None

        legal_balls = bw["legal_balls"]
        overs = round((legal_balls // 6) + (legal_balls % 6) / 10.0, 1) if legal_balls > 0 else None
        wickets = bw["wickets"] if legal_balls > 0 else None
        econ = round((bw["runs_conceded"] / (legal_balls / 6.0)), 2) if legal_balls > 0 else None
        bavg = round(bw["runs_conceded"] / wickets, 2) if (wickets and wickets > 0) else None
        bsr = round(legal_balls / wickets, 2) if (wickets and wickets > 0) else None
        best_bowl = None
        if bw["match_figures"] and legal_balls > 0:
            best_w, best_r = max(bw["match_figures"].values(), key=lambda x: (x[0], -x[1]))
            best_bowl = f"{best_w}/{best_r}"

        canon = CRICSHEET_NAME_OVERRIDES.get(raw_name, raw_name)
        merged_stats[slugify(canon)] = {
            "matches": matches,
            "batting_innings": inns if inns > 0 else None,
            "runs": runs if inns > 0 else None,
            "batting_average": bat_avg,
            "strike_rate": sr,
            "highest_score": hs_str,
            "fifties": fifties if inns > 0 else None,
            "hundreds": hundreds if inns > 0 else None,
            "fours": bs["fours"] if inns > 0 else None,
            "sixes": bs["sixes"] if inns > 0 else None,
            "overs": overs,
            "wickets": wickets,
            "economy": econ,
            "bowling_average": bavg,
            "bowling_strike_rate": bsr,
            "best_bowling": best_bowl,
            "dot_balls": bw["dot_balls"] if legal_balls > 0 else None,
            "catches": fs["catches"],
            "stumpings": fs["stumpings"],
        }

    return merged_stats, dict(team_records)


def main() -> None:
    print("Parsing Wikipedia 2018 IPL personnel changes...")
    retentions, sold_players, replacements = parse_wikipedia_personnel()
    print(f"Found {len(retentions)} retentions, {len(sold_players)} sold players, {len(replacements)} replacement players.")

    print("Computing IPL 2018 season stats from Cricsheet (60 matches)...")
    stats_by_slug, team_records = compute_cricsheet_2018_stats()
    print(f"Computed stats for {len(stats_by_slug)} players across {len(team_records)} teams.")

    # Build complete player list
    players_out: list[dict] = []
    seen_slugs: set[str] = set()

    # 1. Retained players (is_retained_historically=True, is_auction_eligible=True so if retentions disabled they enter pool)
    for idx, ret in enumerate(retentions, start=1):
        meta = RETAINED_META.get(ret["full_name"], {"country": "India", "role": "BAT"})
        slug = ret["slug"]
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        players_out.append(
            {
                "slug": slug,
                "full_name": ret["full_name"],
                "nationality": meta["country"],
                "is_overseas": meta["country"] != "India",
                "primary_role": meta["role"],
                "sub_role": meta.get("sub_role"),
                "base_price": 200.0,
                "is_capped": not ret["is_uncapped"],
                "is_auction_eligible": True,
                "is_retained_historically": True,
                "lot_set": "Retained (2018)",
                "lot_order": idx,
                "previous_team_code": ret["team_code"],
                "rtm_eligible": False,
                "historical_team_code": ret["team_code"],
                "historical_price_note": ret["notes"],
                "expected_value_hint": ret["cost"],
                "is_opener": meta.get("is_opener", False),
                "is_finisher": meta.get("is_finisher", False),
                "powerplay_bowler": meta.get("powerplay_bowler", False),
                "death_bowler": meta.get("death_bowler", False),
                "stats": stats_by_slug.get(slug),
                "stats_notes": None if slug in stats_by_slug else "Did not play a match in IPL 2018.",
            }
        )

    # 2. All 169 Sold players from Wikipedia
    order_cursor = len(players_out) + 1
    for sp in sold_players:
        slug = sp["slug"]
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        st = stats_by_slug.get(slug)
        players_out.append(
            {
                "slug": slug,
                "full_name": sp["full_name"],
                "nationality": sp["nationality"],
                "is_overseas": sp["is_overseas"],
                "primary_role": sp["primary_role"],
                "sub_role": sp["sub_role"],
                "base_price": sp["base_price"],
                "is_capped": sp["is_capped"],
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": sp["lot_set"],
                "lot_order": order_cursor,
                "previous_team_code": sp["previous_team_code"],
                "rtm_eligible": sp["rtm_eligible"],
                "historical_team_code": sp["historical_team_code"],
                "historical_price_note": sp["historical_price_note"],
                "expected_value_hint": sp["expected_value_hint"],
                "is_opener": sp["is_opener"],
                "is_finisher": sp["is_finisher"],
                "powerplay_bowler": sp["powerplay_bowler"],
                "death_bowler": sp["death_bowler"],
                "stats": st,
                "stats_notes": None if st else "Did not play a match in IPL 2018 (bench/withdrawn).",
            }
        )
        order_cursor += 1

    # 3. Replacement players (originally unsold in 2018 auction)
    rep_meta = {
        "Mitchell McClenaghan": ("New Zealand", "BOWL", "pacer", True, True),
        "Corey Anderson": ("New Zealand", "AR", "pace_ar", False, False),
        "Alex Hales": ("England", "BAT", "opener", False, False),
        "Heinrich Klaasen": ("South Africa", "WK", "wk_bat", False, False),
        "Tom Curran": ("England", "BOWL", "pacer", False, True),
        "Liam Plunkett": ("England", "BOWL", "pacer", False, False),
        "Adam Milne": ("New Zealand", "BOWL", "pacer", True, True),
        "Ish Sodhi": ("New Zealand", "BOWL", "spinner", False, False),
        "Prasidh Krishna": ("India", "BOWL", "pacer", True, True),
        "Junior Dala": ("South Africa", "BOWL", "pacer", False, False),
        "David Willey": ("England", "AR", "pace_ar", True, False),
    }
    for rep in replacements:
        slug = rep["slug"]
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        nat, role, sub_role, pp, death = rep_meta.get(rep["full_name"], ("Overseas", "BOWL", "pacer", False, False))
        st = stats_by_slug.get(slug)
        players_out.append(
            {
                "slug": slug,
                "full_name": rep["full_name"],
                "nationality": nat,
                "is_overseas": nat != "India",
                "primary_role": role,
                "sub_role": sub_role,
                "base_price": rep["base_price"],
                "is_capped": True,
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": "Unsold / Replacement Pool",
                "lot_order": order_cursor,
                "previous_team_code": None,
                "rtm_eligible": False,
                "historical_team_code": None,
                "historical_price_note": f"Initially unsold; later signed by {rep['rep_team']} replacing {rep['replaced_player']} ({rep['reason']})",
                "expected_value_hint": rep["base_price"] * 1.4,
                "is_opener": rep["full_name"] == "Alex Hales",
                "is_finisher": False,
                "powerplay_bowler": pp,
                "death_bowler": death,
                "stats": st,
                "stats_notes": None if st else "Did not play a match in IPL 2018.",
            }
        )
        order_cursor += 1

    # 4. Verified notable unsold players from 2018 auction
    for u in VERIFIED_UNSOLD_2018:
        slug = slugify(u["full_name"])
        if slug in seen_slugs:
            continue
        seen_slugs.add(slug)
        st = stats_by_slug.get(slug)
        players_out.append(
            {
                "slug": slug,
                "full_name": u["full_name"],
                "nationality": u["country"],
                "is_overseas": u["country"] != "India",
                "primary_role": u["role"],
                "sub_role": u.get("sub_role"),
                "base_price": u["base_price"],
                "is_capped": u["capped"],
                "is_auction_eligible": True,
                "is_retained_historically": False,
                "lot_set": f"Unsold Pool ({u['set']})",
                "lot_order": order_cursor,
                "previous_team_code": None,
                "rtm_eligible": False,
                "historical_team_code": None,
                "historical_price_note": f"Unsold at IPL 2018 auction (base ₹{u['base_price'] / 100:.2f} Cr)",
                "expected_value_hint": u["base_price"] * 1.1,
                "is_opener": u.get("is_opener", False),
                "is_finisher": u.get("is_finisher", False),
                "powerplay_bowler": u.get("powerplay_bowler", False),
                "death_bowler": u.get("death_bowler", False),
                "stats": st,
                "stats_notes": None if st else "Unsold at IPL 2018 auction — did not play in IPL 2018.",
            }
        )
        order_cursor += 1

    retentions_out = [
        {
            "team_code": r["team_code"],
            "slug": r["slug"],
            "cost": r["cost"],
            "slot": r["slot"],
            "is_uncapped": r["is_uncapped"],
            "notes": r["notes"],
        }
        for r in retentions
    ]

    actual_standings_2018 = {
        "season_year": 2018,
        "source_url": WIKI_SEASON_URL,
        "champion": "CSK",
        "runners_up": "SRH",
        "awards": {
            "orange_cap": {"player": "Kane Williamson", "team": "SRH", "runs": 735},
            "purple_cap": {"player": "Andrew Tye", "team": "KXIP", "wickets": 24},
            "mvp": {"player": "Sunil Narine", "team": "KKR"},
            "emerging_player": {"player": "Rishabh Pant", "team": "DD"},
        },
        "standings": [
            {"pos": 1, "code": "SRH", "played": 14, "won": 9, "lost": 5, "nr": 0, "points": 18, "nrr": "+0.284", "playoffs": True, "finish": "Runners-up"},
            {"pos": 2, "code": "CSK", "played": 14, "won": 9, "lost": 5, "nr": 0, "points": 18, "nrr": "+0.253", "playoffs": True, "finish": "Champions"},
            {"pos": 3, "code": "KKR", "played": 14, "won": 8, "lost": 6, "nr": 0, "points": 16, "nrr": "-0.070", "playoffs": True, "finish": "Qualifier 2"},
            {"pos": 4, "code": "RR", "played": 14, "won": 7, "lost": 7, "nr": 0, "points": 14, "nrr": "-0.250", "playoffs": True, "finish": "Eliminator"},
            {"pos": 5, "code": "MI", "played": 14, "won": 6, "lost": 8, "nr": 0, "points": 12, "nrr": "+0.317", "playoffs": False, "finish": "League stage"},
            {"pos": 6, "code": "RCB", "played": 14, "won": 6, "lost": 8, "nr": 0, "points": 12, "nrr": "+0.129", "playoffs": False, "finish": "League stage"},
            {"pos": 7, "code": "KXIP", "played": 14, "won": 6, "lost": 8, "nr": 0, "points": 12, "nrr": "-0.502", "playoffs": False, "finish": "League stage"},
            {"pos": 8, "code": "DD", "played": 14, "won": 5, "lost": 9, "nr": 0, "points": 10, "nrr": "-0.222", "playoffs": False, "finish": "League stage"},
        ],
    }

    content = f'''"""Complete verified IPL 2018 Mega Auction dataset (auto-imported from Wikipedia + Cricsheet).

Sources:
- Auction retentions, sold players, RTM tags, base prices & replacements: {WIKI_PERSONNEL_URL}
- Verified IPL 2018 match-by-match batting, bowling & fielding stats (60 matches): {CRICSHEET_URL}
- IPL 2018 official standings & awards: {WIKI_SEASON_URL}
"""

SOURCE = "Wikipedia (2018 IPL Personnel Changes) + Cricsheet (60 IPL 2018 Matches)"
SOURCE_URL = "{WIKI_PERSONNEL_URL}"

ACTUAL_SEASON_2018 = {repr(actual_standings_2018)}

RETENTIONS_2018 = {repr(retentions_out)}

PLAYERS_2018 = {repr(players_out)}
'''
    OUT_FILE.write_text(content, encoding="utf-8")
    rated_count = sum(1 for p in players_out if p["stats"] is not None)
    rtm_count = sum(1 for p in players_out if p["rtm_eligible"])
    print(f"Wrote {len(players_out)} players ({len(retentions_out)} retentions, {rtm_count} RTM-eligible, {rated_count} with verified 2018 stats) to {OUT_FILE}")


if __name__ == "__main__":
    main()
