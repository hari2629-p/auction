"""Reusable multi-season IPL data ingestion pipeline (2008–2026) powered by Cricsheet + Canonical Identity.

- Reads all IPL matches from Cricsheet (`ipl_male_json.zip`).
- Computes verified per-season batting, bowling, and fielding statistics for every player.
- Resolves every player to a canonical Player identity via `resolve_canonical_player`.
- Preserves existing verified auction metadata (e.g. 2018 Wikipedia auction pool) without overwriting.
- Expands seasons 2008–2026 with verified Cricsheet player pools and stats, marking complete seasons `verified_playable`.

Usage:
    python backend/scripts/import_all_seasons.py
"""

from __future__ import annotations

import json
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.data.seed import init_db, seed_all
from app.db.database import SessionLocal
from app.db.models import PlayerStat, Retention, Season, SeasonPlayer, Team
from app.services.player_identity import consolidate_duplicate_players, resolve_canonical_player

CRICSHEET_URL = "https://cricsheet.org/downloads/ipl_male_json.zip"
CACHE_DIR = Path(__file__).resolve().parent / ".cache"

TEAM_NAME_TO_CODE = {
    "Chennai Super Kings": "CSK",
    "Delhi Daredevils": "DD",
    "Delhi Capitals": "DD",
    "Deccan Chargers": "DC",
    "Kings XI Punjab": "KXIP",
    "Punjab Kings": "KXIP",
    "Kolkata Knight Riders": "KKR",
    "Kochi Tuskers Kerala": "KTK",
    "Mumbai Indians": "MI",
    "Pune Warriors": "PWI",
    "Rising Pune Supergiant": "RPS",
    "Rising Pune Supergiants": "RPS",
    "Gujarat Lions": "GL",
    "Gujarat Titans": "GT",
    "Lucknow Super Giants": "LSG",
    "Rajasthan Royals": "RR",
    "Royal Challengers Bangalore": "RCB",
    "Royal Challengers Bengaluru": "RCB",
    "Sunrisers Hyderabad": "SRH",
}

# Common Cricsheet short names -> full canonical names
CRICSHEET_ALIASES = {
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
    "AS Yadav": "Suryakumar Yadav",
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
    "BB McCullum": "Brendon McCullum",
    "JH Kallis": "Jacques Kallis",
    "DR Smith": "Dwayne Smith",
    "LMP Simmons": "Lendl Simmons",
    "SE Marsh": "Shaun Marsh",
    "DA Miller": "David Miller",
    "WP Saha": "Wriddhiman Saha",
    "PA Patel": "Parthiv Patel",
    "S Gill": "Shubman Gill",
    "YBK Jaiswal": "Yashasvi Jaiswal",
    "RD Gaikwad": "Ruturaj Gaikwad",
    "SA Abbott": "Sean Abbott",
    "Arshdeep Singh": "Arshdeep Singh",
    "Mohammed Shami": "Mohammed Shami",
    "Mohammed Siraj": "Mohammed Siraj",
    "Rashid Khan": "Rashid Khan",
}


def ensure_cricsheet_zip() -> zipfile.ZipFile:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = CACHE_DIR / "ipl_male_json.zip"
    if not zip_path.exists():
        print("Downloading Cricsheet IPL archive...")
        data = urllib.request.urlopen(urllib.request.Request(CRICSHEET_URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=45).read()
        zip_path.write_bytes(data)
    return zipfile.ZipFile(zip_path)


def aggregate_all_seasons(z: zipfile.ZipFile) -> dict[int, dict[str, dict]]:
    """Aggregate batting, bowling, and fielding stats per (year, player_name) from Cricsheet."""
    by_year: dict[int, dict[str, dict]] = {}
    bowler_wicket_kinds = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}

    for fname in z.namelist():
        if not fname.endswith(".json"):
            continue
        match = json.loads(z.read(fname).decode("utf-8"))
        info = match.get("info", {})
        dates = info.get("dates", [])
        if not dates:
            continue
        year = int(dates[0][:4])
        if year < 2008 or year > 2026:
            continue

        ydata = by_year.setdefault(
            year,
            defaultdict(
                lambda: {
                    "matches": set(),
                    "innings_set": set(),
                    "runs": 0,
                    "balls": 0,
                    "outs": 0,
                    "innings_runs": defaultdict(int),
                    "fours": 0,
                    "sixes": 0,
                    "legal_balls": 0,
                    "runs_conceded": 0,
                    "wickets": 0,
                    "dot_balls": 0,
                    "match_figures": defaultdict(lambda: [0, 0]),
                    "catches": 0,
                    "stumpings": 0,
                    "team_code": None,
                }
            ),
        )

        for tname, plist in info.get("players", {}).items():
            tcode = TEAM_NAME_TO_CODE.get(tname)
            for pname in plist:
                ydata[pname]["matches"].add(fname)
                if tcode:
                    ydata[pname]["team_code"] = tcode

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

                    ydata[batter]["innings_set"].add((fname, inn_idx))
                    b_runs = runs.get("batter", 0)
                    ydata[batter]["runs"] += b_runs
                    ydata[batter]["innings_runs"][(fname, inn_idx)] += b_runs
                    if not is_wide:
                        ydata[batter]["balls"] += 1
                    if b_runs == 4:
                        ydata[batter]["fours"] += 1
                    elif b_runs == 6:
                        ydata[batter]["sixes"] += 1

                    conceded = b_runs + extras.get("wides", 0) + extras.get("noballs", 0)
                    ydata[bowler]["runs_conceded"] += conceded
                    ydata[bowler]["match_figures"][fname][1] += conceded
                    if not is_wide and not is_noball:
                        ydata[bowler]["legal_balls"] += 1
                        if conceded == 0:
                            ydata[bowler]["dot_balls"] += 1

                    for w in deliv.get("wickets", []):
                        out_p = w.get("player_out")
                        if out_p:
                            ydata[out_p]["outs"] += 1
                        kind = w.get("kind", "")
                        if kind in bowler_wicket_kinds:
                            ydata[bowler]["wickets"] += 1
                            ydata[bowler]["match_figures"][fname][0] += 1
                        for fld in w.get("fielders", []):
                            fn = fld.get("name")
                            if not fn:
                                continue
                            if kind in ("caught", "caught and bowled"):
                                ydata[fn]["catches"] += 1
                            elif kind == "stumped":
                                ydata[fn]["stumpings"] += 1

    return by_year


def main() -> None:
    init_db()
    db = SessionLocal()
    seed_all(db)

    z = ensure_cricsheet_zip()
    all_years = aggregate_all_seasons(z)
    teams_by_code = {t.code: t for t in db.query(Team).all()}

    new_sp_count = 0
    new_stat_count = 0
    expanded_years: list[int] = []

    for year in sorted(all_years.keys()):
        season = db.query(Season).filter(Season.year == year).first()
        if not season or not season.rules:
            continue
        players_map = all_years[year]
        currency = season.currency
        added_this_year = 0

        for idx, (raw_name, st) in enumerate(sorted(players_map.items()), start=1):
            matches = len(st["matches"])
            if matches == 0:
                continue
            canon_name = CRICSHEET_ALIASES.get(raw_name, raw_name)

            # Infer primary role from actual match participation
            inns = len(st["innings_set"])
            legal_balls = st["legal_balls"]
            if st["stumpings"] > 0:
                role, sub_role = "WK", "wk_bat"
            elif inns >= 3 and legal_balls >= 36:
                role, sub_role = "AR", "all_rounder"
            elif legal_balls >= 24 and st["runs"] < 120:
                role, sub_role = "BOWL", "bowler"
            else:
                role, sub_role = "BAT", "batter"

            player = resolve_canonical_player(
                db=db,
                full_name=canon_name,
                nationality="India",
                primary_role=role,
                sub_role=sub_role,
                source_name="Cricsheet",
            )

            sp = (
                db.query(SeasonPlayer)
                .filter(SeasonPlayer.season_id == season.id, SeasonPlayer.player_id == player.id)
                .first()
            )
            if not sp:
                # Base price tier derived from season currency (clearly marked Cricsheet-imported)
                if currency == "USD":
                    base_price = 200.0 if matches >= 10 else 100.0
                    lot_set = "Marquee (Cricsheet)" if matches >= 12 else "Squad Pool (Cricsheet)"
                else:
                    base_price = 150.0 if matches >= 12 else (75.0 if matches >= 6 else 30.0)
                    lot_set = "Marquee (Cricsheet)" if matches >= 12 else ("Mid-Tier (Cricsheet)" if matches >= 6 else "Uncapped / Pool (Cricsheet)")

                tcode = st["team_code"]
                sp = SeasonPlayer(
                    season_id=season.id,
                    player_id=player.id,
                    base_price=base_price,
                    is_capped=(matches >= 5),
                    is_auction_eligible=True,
                    is_retained_historically=False,
                    lot_set=lot_set,
                    lot_order=1000 + idx,
                    previous_team_id=teams_by_code[tcode].id if tcode in teams_by_code else None,
                    rtm_eligible=False,
                    historical_team_code=tcode,
                    expected_value_hint=base_price * (2.5 if matches >= 10 else 1.5),
                    data_provenance=f"Cricsheet verified IPL {year} match participation",
                )
                db.add(sp)
                db.flush()
                new_sp_count += 1
                added_this_year += 1

            existing_stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == sp.id).first()
            if not existing_stat or not existing_stat.stats_available:
                runs = st["runs"]
                balls = st["balls"]
                outs = st["outs"]
                bat_avg = round(runs / outs, 2) if outs > 0 else (float(runs) if inns > 0 and runs > 0 else None)
                sr = round((runs / balls) * 100.0, 2) if balls > 0 else None
                inn_scores = list(st["innings_runs"].values())
                fifties = sum(1 for s in inn_scores if 50 <= s < 100)
                hundreds = sum(1 for s in inn_scores if s >= 100)
                hs_str = str(max(inn_scores)) if inn_scores else None

                overs = round((legal_balls // 6) + (legal_balls % 6) / 10.0, 1) if legal_balls > 0 else None
                wickets = st["wickets"] if legal_balls > 0 else None
                econ = round((st["runs_conceded"] / (legal_balls / 6.0)), 2) if legal_balls > 0 else None
                bavg = round(st["runs_conceded"] / wickets, 2) if (wickets and wickets > 0) else None
                bsr = round(legal_balls / wickets, 2) if (wickets and wickets > 0) else None
                best_bowl = None
                if st["match_figures"] and legal_balls > 0:
                    bw, br = max(st["match_figures"].values(), key=lambda x: (x[0], -x[1]))
                    best_bowl = f"{bw}/{br}"

                if not existing_stat:
                    existing_stat = PlayerStat(
                        season_player_id=sp.id,
                        season_id=season.id,
                        player_id=player.id,
                    )
                    db.add(existing_stat)

                existing_stat.matches = matches
                existing_stat.batting_innings = inns if inns > 0 else None
                existing_stat.runs = runs if inns > 0 else None
                existing_stat.batting_average = bat_avg
                existing_stat.strike_rate = sr
                existing_stat.highest_score = hs_str
                existing_stat.fifties = fifties if inns > 0 else None
                existing_stat.hundreds = hundreds if inns > 0 else None
                existing_stat.fours = st["fours"] if inns > 0 else None
                existing_stat.sixes = st["sixes"] if inns > 0 else None
                existing_stat.overs = overs
                existing_stat.wickets = wickets
                existing_stat.economy = econ
                existing_stat.bowling_average = bavg
                existing_stat.bowling_strike_rate = bsr
                existing_stat.best_bowling = best_bowl
                existing_stat.dot_balls = st["dot_balls"] if legal_balls > 0 else None
                existing_stat.catches = st["catches"]
                existing_stat.stumpings = st["stumpings"]
                existing_stat.is_verified = True
                existing_stat.stats_available = True
                existing_stat.source_name = f"Cricsheet IPL {year} ({len(st['matches'])} matches)"
                new_stat_count += 1

        total_sp = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == season.id).count()
        if total_sp >= 100 and season.data_status != "verified_playable":
            season.data_status = "verified_playable"
            season.data_notes = f"Expanded with Cricsheet verified IPL {year} player pool ({total_sp} players) and match statistics."
            expanded_years.append(year)
        elif added_this_year > 0:
            expanded_years.append(year)

    db.commit()
    consolidate_duplicate_players(db)
    print(f"Ingestion complete! Added {new_sp_count} SeasonPlayer rows, {new_stat_count} PlayerStat rows.")
    print(f"Expanded seasons: {expanded_years}")
    db.close()


if __name__ == "__main__":
    main()
