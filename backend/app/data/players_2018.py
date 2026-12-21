"""Verified IPL 2018 Mega Auction MVP dataset.

Includes official January 4, 2018 pre-auction retentions and RTM-eligible released stars.
All statistics correspond strictly to the 2018 IPL season.
Currency unit: INR Lakhs (e.g., 1500 = ₹15.00 Cr, 200 = ₹2.00 Cr).
"""

from __future__ import annotations

SOURCE = "IPLT20 / Wikipedia / Verified 2018 Season Tables"

RETENTIONS_2018: list[dict] = [
    {"team_code": "CSK", "slug": "ms-dhoni", "cost": 1500.0, "slot": 1, "notes": "Official Jan 2018 retention"},
    {"team_code": "CSK", "slug": "ravindra-jadeja", "cost": 700.0, "slot": 3, "notes": "Official Jan 2018 retention"},
    {"team_code": "MI", "slug": "rohit-sharma", "cost": 1500.0, "slot": 1, "notes": "Official Jan 2018 retention"},
    {"team_code": "MI", "slug": "hardik-pandya", "cost": 1100.0, "slot": 2, "notes": "Official Jan 2018 retention"},
    {"team_code": "MI", "slug": "jasprit-bumrah", "cost": 700.0, "slot": 3, "notes": "Official Jan 2018 retention"},
    {"team_code": "RCB", "slug": "virat-kohli", "cost": 1700.0, "slot": 1, "notes": "Official Jan 2018 retention (₹17 Cr)"},
    {"team_code": "RCB", "slug": "ab-de-villiers", "cost": 1100.0, "slot": 2, "notes": "Official Jan 2018 retention"},
    {"team_code": "KKR", "slug": "sunil-narine", "cost": 850.0, "slot": 1, "notes": "Official Jan 2018 retention"},
    {"team_code": "KKR", "slug": "andre-russell", "cost": 700.0, "slot": 2, "notes": "Official Jan 2018 retention"},
    {"team_code": "SRH", "slug": "bhuvneshwar-kumar", "cost": 850.0, "slot": 2, "notes": "Official Jan 2018 retention"},
    {"team_code": "DC", "slug": "rishabh-pant", "cost": 800.0, "slot": 1, "notes": "Official Jan 2018 retention"},
    {"team_code": "DC", "slug": "shreyas-iyer", "cost": 700.0, "slot": 3, "notes": "Official Jan 2018 retention"},
]

PLAYERS_2018: list[dict] = [
    # --- RETAINED ICONS ---
    {
        "slug": "virat-kohli", "full_name": "Virat Kohli", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 1, "historical_team_code": "RCB",
        "is_retained_historically": True, "is_opener": True, "expected_value_hint": 1400.0,
        "stats": {"matches": 14, "runs": 530, "batting_average": 48.18, "strike_rate": 139.11, "highest_score": "92", "fifties": 4, "hundreds": 0},
    },
    {
        "slug": "ab-de-villiers", "full_name": "AB de Villiers", "nationality": "South Africa", "is_overseas": True,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 2, "historical_team_code": "RCB",
        "is_retained_historically": True, "is_finisher": True, "expected_value_hint": 1250.0,
        "stats": {"matches": 12, "runs": 480, "batting_average": 53.33, "strike_rate": 174.55, "highest_score": "90*", "fifties": 5, "hundreds": 0},
    },
    {
        "slug": "ms-dhoni", "full_name": "MS Dhoni", "nationality": "India", "is_overseas": False,
        "primary_role": "WK", "sub_role": "finisher", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 3, "historical_team_code": "CSK",
        "is_retained_historically": True, "is_finisher": True, "expected_value_hint": 1200.0,
        "stats": {"matches": 16, "runs": 455, "batting_average": 75.83, "strike_rate": 150.66, "highest_score": "79*", "fifties": 3, "hundreds": 0, "sixes": 30},
    },
    {
        "slug": "rishabh-pant", "full_name": "Rishabh Pant", "nationality": "India", "is_overseas": False,
        "primary_role": "WK", "sub_role": "middle_order", "batting_style": "Left-hand bat", "bowling_style": None,
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 4, "historical_team_code": "DC",
        "is_retained_historically": True, "is_finisher": True, "expected_value_hint": 1250.0,
        "stats": {"matches": 14, "batting_innings": 14, "runs": 684, "batting_average": 52.61, "strike_rate": 173.60, "highest_score": "128*", "hundreds": 1, "fifties": 5, "fours": 68, "sixes": 37},
    },
    {
        "slug": "rohit-sharma", "full_name": "Rohit Sharma", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 5, "historical_team_code": "MI",
        "is_retained_historically": True, "is_opener": True, "expected_value_hint": 900.0,
        "stats": {"matches": 14, "batting_innings": 14, "runs": 286, "batting_average": 23.83, "strike_rate": 133.17, "highest_score": "94", "fifties": 2, "hundreds": 0},
    },
    {
        "slug": "shreyas-iyer", "full_name": "Shreyas Iyer", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm legbreak",
        "base_price": 150.0, "lot_set": "Retained Core", "lot_order": 6, "historical_team_code": "DC",
        "is_retained_historically": True, "expected_value_hint": 750.0,
        "stats": {"matches": 14, "batting_innings": 14, "runs": 411, "batting_average": 37.36, "strike_rate": 131.30, "highest_score": "93*", "fifties": 3, "hundreds": 0},
    },
    {
        "slug": "hardik-pandya", "full_name": "Hardik Pandya", "nationality": "India", "is_overseas": False,
        "primary_role": "AR", "sub_role": "pace_ar", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast-medium",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 7, "historical_team_code": "MI",
        "is_retained_historically": True, "is_finisher": True, "expected_value_hint": 1000.0,
        "stats": {"matches": 13, "overs": 42.4, "wickets": 18, "economy": 8.93, "best_bowling": "3/24"},
    },
    {
        "slug": "jasprit-bumrah", "full_name": "Jasprit Bumrah", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 8, "historical_team_code": "MI",
        "is_retained_historically": True, "powerplay_bowler": True, "death_bowler": True, "expected_value_hint": 1100.0,
        "stats": {"matches": 14, "overs": 54.0, "wickets": 17, "economy": 6.89, "best_bowling": "3/15"},
    },
    {
        "slug": "sunil-narine", "full_name": "Sunil Narine", "nationality": "West Indies", "is_overseas": True,
        "primary_role": "AR", "sub_role": "spin_ar", "batting_style": "Left-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 9, "historical_team_code": "KKR",
        "is_retained_historically": True, "is_opener": True, "death_bowler": True, "expected_value_hint": 1150.0,
        "stats": {"matches": 16, "runs": 357, "overs": 61.0, "wickets": 17, "economy": 7.66, "best_bowling": "3/18"},
    },
    {
        "slug": "andre-russell", "full_name": "Andre Russell", "nationality": "West Indies", "is_overseas": True,
        "primary_role": "AR", "sub_role": "pace_ar", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 10, "historical_team_code": "KKR",
        "is_retained_historically": True, "is_finisher": True, "death_bowler": True, "expected_value_hint": 1050.0,
        "stats": {"matches": 16, "runs": 316, "batting_average": 28.50, "strike_rate": 184.80, "highest_score": "88*", "fifties": 3, "hundreds": 0, "sixes": 31, "overs": 37.5, "wickets": 13, "economy": 8.91, "best_bowling": "3/12"},
    },
    {
        "slug": "bhuvneshwar-kumar", "full_name": "Bhuvneshwar Kumar", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium-fast",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 11, "historical_team_code": "SRH",
        "is_retained_historically": True, "powerplay_bowler": True, "death_bowler": True, "expected_value_hint": 850.0,
        "stats": {"matches": 12, "runs": 13, "wickets": 9, "economy": 7.70, "best_bowling": "3/26"},
    },
    {
        "slug": "ravindra-jadeja", "full_name": "Ravindra Jadeja", "nationality": "India", "is_overseas": False,
        "primary_role": "AR", "sub_role": "spin_ar", "batting_style": "Left-hand bat", "bowling_style": "Slow left-arm orthodox",
        "base_price": 200.0, "lot_set": "Retained Core", "lot_order": 12, "historical_team_code": "CSK",
        "is_retained_historically": True, "is_finisher": True, "expected_value_hint": 750.0,
        "stats": {"matches": 16, "runs": 89, "wickets": 11, "economy": 7.27},
    },
    # --- AUCTION POOL (INCLUDING RTM-ELIGIBLE 2017/2015 PLAYERS) ---
    {
        "slug": "kane-williamson", "full_name": "Kane Williamson", "nationality": "New Zealand", "is_overseas": True,
        "primary_role": "BAT", "sub_role": "middle_order", "batting_style": "Right-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 150.0, "lot_set": "Marquee Batters", "lot_order": 13, "historical_team_code": "SRH",
        "previous_team_code": "SRH", "rtm_eligible": True, "expected_value_hint": 1000.0,
        "stats": {"matches": 17, "batting_innings": 17, "runs": 735, "batting_average": 52.50, "strike_rate": 142.44, "highest_score": "84", "hundreds": 0, "fifties": 8, "fours": 64, "sixes": 28},
    },
    {
        "slug": "kl-rahul", "full_name": "KL Rahul", "nationality": "India", "is_overseas": False,
        "primary_role": "WK", "sub_role": "opener", "batting_style": "Right-hand bat", "bowling_style": None,
        "base_price": 200.0, "lot_set": "Marquee Batters", "lot_order": 14, "historical_team_code": "PBKS",
        "previous_team_code": "RCB", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 1150.0,
        "stats": {"matches": 14, "batting_innings": 14, "runs": 659, "batting_average": 54.91, "strike_rate": 158.41, "highest_score": "95*", "hundreds": 0, "fifties": 6, "fours": 66, "sixes": 32},
    },
    {
        "slug": "rashid-khan", "full_name": "Rashid Khan", "nationality": "Afghanistan", "is_overseas": True,
        "primary_role": "BOWL", "sub_role": "spinner", "batting_style": "Right-hand bat", "bowling_style": "Right-arm legbreak googly",
        "base_price": 200.0, "lot_set": "Marquee Bowlers", "lot_order": 15, "historical_team_code": "SRH",
        "previous_team_code": "SRH", "rtm_eligible": True, "death_bowler": True, "expected_value_hint": 1050.0,
        "stats": {"matches": 17, "overs": 68.0, "wickets": 21, "economy": 6.73, "bowling_average": 22.28, "best_bowling": "3/19"},
    },
    {
        "slug": "shikhar-dhawan", "full_name": "Shikhar Dhawan", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "opener", "batting_style": "Left-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 200.0, "lot_set": "Marquee Batters", "lot_order": 16, "historical_team_code": "SRH",
        "previous_team_code": "SRH", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 780.0,
        "stats": {"matches": 16, "batting_innings": 16, "runs": 497, "batting_average": 38.23, "strike_rate": 136.91, "highest_score": "92*", "fifties": 4, "hundreds": 0},
    },
    {
        "slug": "ambati-rayudu", "full_name": "Ambati Rayudu", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "opener", "batting_style": "Right-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 100.0, "lot_set": "Batters", "lot_order": 17, "historical_team_code": "CSK",
        "previous_team_code": "MI", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 720.0,
        "stats": {"matches": 16, "batting_innings": 16, "runs": 602, "batting_average": 43.00, "strike_rate": 149.75, "highest_score": "100*", "hundreds": 1, "fifties": 3, "fours": 53, "sixes": 34},
    },
    {
        "slug": "shane-watson", "full_name": "Shane Watson", "nationality": "Australia", "is_overseas": True,
        "primary_role": "AR", "sub_role": "pace_ar", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast-medium",
        "base_price": 100.0, "lot_set": "All-Rounders", "lot_order": 18, "historical_team_code": "CSK",
        "previous_team_code": "RCB", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 800.0,
        "stats": {"matches": 15, "batting_innings": 15, "runs": 555, "batting_average": 39.64, "strike_rate": 154.59, "highest_score": "117*", "hundreds": 2, "fifties": 2, "fours": 44, "sixes": 35},
    },
    {
        "slug": "jos-buttler", "full_name": "Jos Buttler", "nationality": "England", "is_overseas": True,
        "primary_role": "WK", "sub_role": "opener", "batting_style": "Right-hand bat", "bowling_style": None,
        "base_price": 150.0, "lot_set": "Wicketkeepers", "lot_order": 19, "historical_team_code": "RR",
        "previous_team_code": "MI", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 880.0,
        "stats": {"matches": 13, "batting_innings": 13, "runs": 548, "batting_average": 54.80, "strike_rate": 155.24, "highest_score": "95*", "fifties": 5, "hundreds": 0},
    },
    {
        "slug": "suryakumar-yadav", "full_name": "Suryakumar Yadav", "nationality": "India", "is_overseas": False,
        "primary_role": "BAT", "sub_role": "opener", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium",
        "base_price": 50.0, "lot_set": "Batters", "lot_order": 20, "historical_team_code": "MI",
        "previous_team_code": "KKR", "rtm_eligible": True, "is_opener": True, "expected_value_hint": 650.0,
        "stats": {"matches": 14, "batting_innings": 14, "runs": 512, "batting_average": 36.57, "strike_rate": 133.33, "highest_score": "72", "fifties": 4, "hundreds": 0},
    },
    {
        "slug": "dinesh-karthik", "full_name": "Dinesh Karthik", "nationality": "India", "is_overseas": False,
        "primary_role": "WK", "sub_role": "finisher", "batting_style": "Right-hand bat", "bowling_style": None,
        "base_price": 200.0, "lot_set": "Wicketkeepers", "lot_order": 21, "historical_team_code": "KKR",
        "is_finisher": True, "expected_value_hint": 760.0,
        "stats": {"matches": 16, "batting_innings": 16, "runs": 498, "batting_average": 49.80, "strike_rate": 147.77, "highest_score": "52*", "fifties": 2, "hundreds": 0},
    },
    {
        "slug": "andrew-tye", "full_name": "Andrew Tye", "nationality": "Australia", "is_overseas": True,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium-fast",
        "base_price": 100.0, "lot_set": "Bowlers", "lot_order": 22, "historical_team_code": "PBKS",
        "death_bowler": True, "expected_value_hint": 820.0,
        "stats": {"matches": 14, "overs": 53.0, "wickets": 24, "economy": 8.00, "bowling_average": 18.67, "best_bowling": "4/16"},
    },
    {
        "slug": "siddarth-kaul", "full_name": "Siddarth Kaul", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium-fast",
        "base_price": 30.0, "lot_set": "Bowlers", "lot_order": 23, "historical_team_code": "SRH",
        "previous_team_code": "SRH", "rtm_eligible": True, "death_bowler": True, "expected_value_hint": 640.0,
        "stats": {"matches": 17, "overs": 63.2, "wickets": 21, "economy": 8.03, "bowling_average": 24.23, "best_bowling": "3/23"},
    },
    {
        "slug": "umesh-yadav", "full_name": "Umesh Yadav", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Right-arm fast",
        "base_price": 200.0, "lot_set": "Bowlers", "lot_order": 24, "historical_team_code": "RCB",
        "previous_team_code": "KKR", "rtm_eligible": True, "powerplay_bowler": True, "expected_value_hint": 680.0,
        "stats": {"matches": 14, "overs": 53.0, "wickets": 20, "economy": 7.86, "bowling_average": 20.60, "best_bowling": "3/23"},
    },
    {
        "slug": "trent-boult", "full_name": "Trent Boult", "nationality": "New Zealand", "is_overseas": True,
        "primary_role": "BOWL", "sub_role": "pacer", "batting_style": "Right-hand bat", "bowling_style": "Left-arm fast-medium",
        "base_price": 150.0, "lot_set": "Bowlers", "lot_order": 25, "historical_team_code": "DC",
        "previous_team_code": "KKR", "rtm_eligible": True, "powerplay_bowler": True, "death_bowler": True, "expected_value_hint": 640.0,
        "stats": {"matches": 14, "overs": 50.2, "wickets": 18, "economy": 8.78, "bowling_average": 24.55, "best_bowling": "2/20"},
    },
    {
        "slug": "dwayne-bravo", "full_name": "Dwayne Bravo", "nationality": "West Indies", "is_overseas": True,
        "primary_role": "AR", "sub_role": "pace_ar", "batting_style": "Right-hand bat", "bowling_style": "Right-arm medium-fast",
        "base_price": 200.0, "lot_set": "All-Rounders", "lot_order": 26, "historical_team_code": "CSK",
        "previous_team_code": "CSK", "rtm_eligible": True, "death_bowler": True, "is_finisher": True, "expected_value_hint": 660.0,
        "stats": {"matches": 16, "runs": 141, "wickets": 14, "economy": 9.47},
    },
    {
        "slug": "krunal-pandya", "full_name": "Krunal Pandya", "nationality": "India", "is_overseas": False,
        "primary_role": "AR", "sub_role": "spin_ar", "batting_style": "Left-hand bat", "bowling_style": "Slow left-arm orthodox",
        "base_price": 50.0, "lot_set": "All-Rounders", "lot_order": 27, "historical_team_code": "MI",
        "previous_team_code": "MI", "rtm_eligible": True, "is_finisher": True, "expected_value_hint": 780.0,
        "stats": {"matches": 14, "runs": 228, "wickets": 12, "economy": 7.07, "best_bowling": "3/28"},
    },
    {
        "slug": "yuzvendra-chahal", "full_name": "Yuzvendra Chahal", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "spinner", "batting_style": "Right-hand bat", "bowling_style": "Right-arm legbreak googly",
        "base_price": 200.0, "lot_set": "Bowlers", "lot_order": 28, "historical_team_code": "RCB",
        "previous_team_code": "RCB", "rtm_eligible": True, "expected_value_hint": 660.0,
        "stats": {"matches": 14, "runs": 0, "wickets": 12, "economy": 6.96},
    },
    {
        "slug": "r-ashwin", "full_name": "Ravichandran Ashwin", "nationality": "India", "is_overseas": False,
        "primary_role": "BOWL", "sub_role": "spinner", "batting_style": "Right-hand bat", "bowling_style": "Right-arm offbreak",
        "base_price": 200.0, "lot_set": "Bowlers", "lot_order": 29, "historical_team_code": "PBKS",
        "previous_team_code": "CSK", "rtm_eligible": True, "powerplay_bowler": True, "expected_value_hint": 640.0,
        "stats": {"matches": 14, "runs": 102, "wickets": 10, "economy": 8.09, "best_bowling": "2/18"},
    },
]
