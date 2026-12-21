"""Verified IPL 2008 Inaugural Auction MVP dataset (USD currency).

Currency unit: USD Thousands (e.g., 5000 = $5.00M, 250 = $250K).
Base prices reflect reference auction brackets; statistics correspond strictly to the 2008 IPL season.
"""

from __future__ import annotations

SOURCE = "IPLT20 / Wikipedia / Verified 2008 Season Summaries"

RETENTIONS_2008: list[dict] = []

PLAYERS_2008: list[dict] = [
    {
        "slug": "shaun-marsh", "full_name": "Shaun Marsh", "nationality": "Australia", "is_overseas": True,
        "primary_role": "BAT", "sub_role": "opener", "batting_style": "Left-hand bat", "bowling_style": "Slow left-arm orthodox",
        "base_price": 100.0, "lot_set": "Batters", "lot_order": 1, "historical_team_code": "PBKS",
        "is_opener": True, "expected_value_hint": 650.0,
        "stats": {"matches": 11, "runs": 616, "batting_average": 68.44, "strike_rate": 139.68, "hundreds": 1, "fifties": 5},
    },
    {
        "slug": "gautam-gambhir", "full_name": "Gautam Gambhir", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "opener", "batting_style": "Left-hand bat", "bowling_style": "Right-arm legbreak",
        "base_price": 220.0, "lot_set": "Marquee Batters", "lot_order": 2, "historical_team_code": "DC",
        "is_opener": True, "expected_value_hint": 725.0,
        "stats": {"matches": 14, "runs": 534, "fifties": 5, "hundreds": 0},
    },
    {
        "slug": "sanath-jayasuriya", "full_name": "Sanath Jayasuriya", "nationality": "Sri Lanka", "is_overseas": True,
        "primary_role": "AR", "sub_role": "spin_ar", "batting_style": "Left-hand bat", "bowling_style": "Slow left-arm orthodox",
        "base_price": 250.0, "lot_set": "All-Rounders", "lot_order": 3, "historical_team_code": "MI",
        "is_opener": True, "expected_value_hint": 975.0,
        "stats": {"matches": 14, "runs": 514, "highest_score": "114*", "hundreds": 1},
    },
    {
        "slug": "shane-watson", "full_name": "Shane Watson", "nationality": "Australia", "is_overseas": True,
        "primary_role": "AR", "sub_role": "pace_ar", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast-medium",
        "base_price": 125.0, "lot_set": "All-Rounders", "lot_order": 4, "historical_team_code": "RR",
        "powerplay_bowler": True, "death_bowler": True, "is_finisher": True, "expected_value_hint": 900.0,
        "stats": {"matches": 15, "runs": 472, "batting_average": 47.20, "wickets": 17},
    },
    {
        "slug": "sohail-tanvir", "full_name": "Sohail Tanvir", "nationality": "Pakistan", "is_overseas": True,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Left-hand bat", "bowling_style": "Left-arm medium-fast",
        "base_price": 100.0, "lot_set": "Bowlers", "lot_order": 5, "historical_team_code": "RR",
        "powerplay_bowler": True, "death_bowler": True, "expected_value_hint": 750.0,
        "stats": {"matches": 11, "wickets": 22, "economy": 6.46, "bowling_average": 12.09, "best_bowling": "6/14"},
    },
    {
        "slug": "ms-dhoni", "full_name": "MS Dhoni", "nationality": "India", "is_overseas": False,
        "primary_role": "WK", "sub_role": "finisher", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium",
        "base_price": 400.0, "lot_set": "Marquee WKs", "lot_order": 6, "historical_team_code": "CSK",
        "is_finisher": True, "expected_value_hint": 1500.0,
        "stats": {"runs": 414, "batting_average": 29.57, "strike_rate": 133.55},
    },
    {
        "slug": "suresh-raina", "full_name": "Suresh Raina", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Left-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 125.0, "lot_set": "Batters", "lot_order": 7, "historical_team_code": "CSK",
        "expected_value_hint": 650.0,
        "stats": {"runs": 421, "batting_average": 30.07, "strike_rate": 142.71},
    },
    {
        "slug": "rohit-sharma", "full_name": "Rohit Sharma", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 150.0, "lot_set": "Batters", "lot_order": 8, "historical_team_code": "DCH",
        "is_finisher": True, "expected_value_hint": 750.0,
        "stats": {"runs": 404, "batting_average": 36.72, "strike_rate": 147.98},
    },
    {
        "slug": "brendon-mccullum", "full_name": "Brendon McCullum", "nationality": "New Zealand", "is_overseas": True,
        "primary_role": "WK", "sub_role": "opener", "batting_style": "Right-hand bat", "bowling_style": None,
        "base_price": 175.0, "lot_set": "Wicketkeepers", "lot_order": 9, "historical_team_code": "KKR",
        "is_opener": True, "expected_value_hint": 700.0,
        "stats": {"batting_innings": 4, "runs": 188, "batting_average": 62.66, "strike_rate": 204.35},
    },
    {
        "slug": "ravindra-jadeja", "full_name": "Ravindra Jadeja", "nationality": "India", "is_overseas": False,
        "primary_role": "AR", "sub_role": "spin_ar", "batting_style": "Left-hand bat", "bowling_style": "Slow left-arm orthodox",
        "base_price": 75.0, "lot_set": "All-Rounders", "lot_order": 10, "historical_team_code": "RR",
        "expected_value_hint": 300.0,
        "stats": {"runs": 135, "batting_average": 15.00, "strike_rate": 131.07},
    },
]
