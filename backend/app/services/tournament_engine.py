"""Post-auction Playing XI Builder, Lineup Validation, Dynamic Match-Level Tournament Simulator,
and Alternate Tournament Realities Engine.

Core principles:
- Reduces reputation bias: career/season ratings influence potential, NOT guaranteed wins.
- Dynamic player form, breakthroughs, consistency, pressure, and match-specific scenarios
  produce plausible, non-deterministic outcomes across runs.
- Alternate Tournament Realities: simulates 1, 5, 10, 25, or 50 independent runs with stored
  seeds, preserving each run's standings, playoffs, scorecards, awards, and explanations.
- Strictly separates actual historical IPL records from all simulated realities.
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
)
from app.services.evaluation_engine import ACTUAL_SEASON_RECORDS, score_player_performance

PERSONALITY_TO_LINEUP_STRATEGY = {
    "batting_specialist": "batting_depth",
    "bowling_specialist": "bowling_strength",
    "star_collector": "batting_depth",
    "aggressive": "batting_depth",
    "economical": "bowling_strength",
    "balanced": "all_rounder_balance",
}

SCENARIO_MODES = {
    "realistic": {"injury_prob": 0.035, "form_volatility": 0.05, "event_prob": 0.14},
    "dynamic": {"injury_prob": 0.065, "form_volatility": 0.10, "event_prob": 0.24},
    "chaotic": {"injury_prob": 0.11, "form_volatility": 0.16, "event_prob": 0.36},
}

MATCH_SCENARIOS = [
    ("batting_paradise", "Batting-Friendly Pitch", {"bat": 1.12, "bowl": 0.90}),
    ("spin_friendly", "Spin-Friendly Track", {"spin_bonus": 10.0, "bat": 0.95, "bowl": 1.05}),
    ("pace_friendly", "Pace-Friendly Seam Track", {"pace_bonus": 10.0, "bat": 0.94, "bowl": 1.06}),
    ("dew_chase_advantage", "Heavy Dew (2nd Innings Chase Boost)", {"chase_boost": 9.0}),
    ("top_order_collapse", "Top-Order Collapse", {"top_penalty": 10.0, "mid_boost": 7.0}),
    ("middle_order_recovery", "Middle-Order Recovery", {"mid_boost": 9.0}),
    ("finisher_blitz", "Unexpected Finishing Blitz", {"fin_boost": 11.0}),
    ("bowling_stranglehold", "Bowling Dominance", {"bat": 0.88, "bowl": 1.12}),
    ("low_total_defense", "Low-Total Defense", {"bat": 0.86, "bowl": 1.10, "death_bonus": 8.0}),
    ("high_chase_thriller", "High-Scoring Chase", {"bat": 1.10, "chase_boost": 6.0}),
    ("star_off_day", "Key Star Off-Day", {"star_penalty": 12.0}),
    ("underdog_breakout", "Underrated Player Match-Winner", {"underdog_boost": 12.0}),
]


def _team_squad_players(db: Session, room: AuctionRoom, team: AuctionTeam) -> list[dict]:
    purchases = (
        db.query(AuctionPurchase)
        .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.auction_team_id == team.id)
        .all()
    )
    out = []
    for pur in purchases:
        sp = pur.season_player
        pl = pur.player
        perf = score_player_performance(sp, sp.stats)
        out.append(
            {
                "season_player_id": sp.id,
                "player_id": pl.id,
                "full_name": pl.full_name,
                "nationality": pl.nationality,
                "is_overseas": pl.is_overseas,
                "role": pl.primary_role,
                "sub_role": pl.sub_role,
                "bowling_style": pl.bowling_style,
                "is_opener": sp.is_opener,
                "is_finisher": sp.is_finisher,
                "powerplay_bowler": sp.powerplay_bowler,
                "death_bowler": sp.death_bowler,
                "is_capped": sp.is_capped,
                "base_price": float(sp.base_price),
                "price": round(pur.price, 2),
                "acquisition_type": pur.acquisition_type,
                "perf_score": perf["score"] if perf["score"] is not None else 40.0,
                "bat_score": perf["bat_score"] if perf["bat_score"] is not None else (38.0 if pl.primary_role in ("BAT", "WK", "AR") else 18.0),
                "bowl_score": perf["bowl_score"] if perf["bowl_score"] is not None else (38.0 if pl.primary_role in ("BOWL", "AR") else 12.0),
                "consistency": perf["reliability"],
                "rated": perf["rated"],
                "rating_status": perf.get("rating_status", "estimated"),
            }
        )
    return out


def validate_playing_xi(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    player_ids: list[int],
    captain_id: Optional[int],
    vice_captain_id: Optional[int],
    wicketkeeper_id: Optional[int] = None,
) -> tuple[bool, list[str], dict]:
    rule: AuctionRule = room.season.rules
    squad = _team_squad_players(db, room, team)
    squad_map = {p["season_player_id"]: p for p in squad}
    errors: list[str] = []

    if len(player_ids) != 11:
        errors.append(f"You must select exactly 11 players (currently {len(player_ids)}).")
    if len(set(player_ids)) != len(player_ids):
        errors.append("Duplicate players are not allowed in the Playing XI.")

    invalid_ids = [pid for pid in player_ids if pid not in squad_map]
    if invalid_ids:
        errors.append("This player does not belong to your franchise.")

    xi_players = [squad_map[pid] for pid in player_ids if pid in squad_map]
    os_count = sum(1 for p in xi_players if p["is_overseas"])
    if os_count > rule.max_overseas_in_xi:
        errors.append(
            f"Your lineup exceeds the overseas-player limit ({os_count}/{rule.max_overseas_in_xi} max for IPL {room.season.year})."
        )

    wk_players = [p for p in xi_players if p["role"] == "WK"]
    if not wk_players:
        errors.append("Playing XI must include at least 1 wicketkeeper.")
    elif wicketkeeper_id and wicketkeeper_id not in [p["season_player_id"] for p in xi_players]:
        errors.append("Selected wicketkeeper must be in the Playing XI.")

    if not captain_id or captain_id not in player_ids:
        errors.append("Captain must be selected from the Playing XI.")
    if not vice_captain_id or vice_captain_id not in player_ids:
        errors.append("Vice-captain must be selected from the Playing XI.")
    if captain_id and vice_captain_id and captain_id == vice_captain_id:
        errors.append("Captain and vice-captain must be different players.")

    bowl_opts = sum(1 for p in xi_players if p["role"] in ("BOWL", "AR"))
    if bowl_opts < 4 and len(xi_players) == 11:
        errors.append("Playing XI should include at least 4 bowling/all-rounder options.")

    summary = {
        "overseas_count": os_count,
        "max_overseas_in_xi": rule.max_overseas_in_xi,
        "wk_count": len(wk_players),
        "bowling_options": bowl_opts,
    }
    return len(errors) == 0, errors, summary


def generate_auto_xi(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    strategy: Optional[str] = None,
) -> dict:
    """Generate a balanced, legal Playing XI respecting season-specific overseas & role rules."""
    rule: AuctionRule = room.season.rules
    squad = _team_squad_players(db, room, team)
    strat = strategy or PERSONALITY_TO_LINEUP_STRATEGY.get(team.ai_personality, "balanced")
    max_os = rule.max_overseas_in_xi

    def score_for_strat(p: dict) -> float:
        base = p["perf_score"]
        if strat == "batting_depth":
            return base + (p["bat_score"] * 0.20 if p["role"] in ("BAT", "WK", "AR") else 0.0)
        if strat == "bowling_strength":
            return base + (p["bowl_score"] * 0.22 if p["role"] in ("BOWL", "AR") else 0.0)
        if strat == "all_rounder_balance":
            return base + (12.0 if p["role"] == "AR" else 0.0)
        return base

    ranked = sorted(squad, key=lambda p: (score_for_strat(p), p["price"]), reverse=True)
    selected: list[dict] = []
    selected_ids: set[int] = set()
    os_count = 0

    def try_add(p: dict) -> bool:
        nonlocal os_count
        if p["season_player_id"] in selected_ids or len(selected) >= 11:
            return False
        if p["is_overseas"] and os_count >= max_os:
            return False
        selected.append(p)
        selected_ids.add(p["season_player_id"])
        if p["is_overseas"]:
            os_count += 1
        return True

    for p in ranked:
        if p["role"] == "WK" and try_add(p):
            break
    for p in ranked:
        if p["is_opener"]:
            try_add(p)
            if sum(1 for x in selected if x["is_opener"]) >= 2:
                break
    for p in ranked:
        if p["role"] == "AR" and try_add(p):
            break
    for p in ranked:
        if p["sub_role"] in ("spinner", "spin_ar") and try_add(p):
            break
    for p in ranked:
        if p["role"] == "BOWL":
            try_add(p)
            if sum(1 for x in selected if x["role"] == "BOWL") >= 3:
                break
    for p in ranked:
        try_add(p)
        if len(selected) >= 11:
            break

    def bat_order_key(p: dict) -> tuple[int, float]:
        if p["is_opener"]:
            return (1, -p["bat_score"])
        if p["role"] in ("BAT", "WK") and not p["is_finisher"]:
            return (2, -p["bat_score"])
        if p["is_finisher"] and p["role"] in ("BAT", "WK"):
            return (3, -p["bat_score"])
        if p["role"] == "AR":
            return (4, -p["bat_score"])
        return (5, -p["bat_score"])

    ordered = sorted(selected, key=bat_order_key)
    player_ids = [p["season_player_id"] for p in ordered]
    wk_id = next((p["season_player_id"] for p in ordered if p["role"] == "WK"), player_ids[0] if player_ids else None)
    cap_candidates = sorted(ordered, key=lambda p: p["perf_score"], reverse=True)
    captain_id = cap_candidates[0]["season_player_id"] if cap_candidates else None
    vice_captain_id = cap_candidates[1]["season_player_id"] if len(cap_candidates) > 1 else captain_id

    bowlers = [p["season_player_id"] for p in ordered if p["role"] in ("BOWL", "AR")]
    return {
        "player_ids": player_ids,
        "batting_order": player_ids,
        "captain_id": captain_id,
        "vice_captain_id": vice_captain_id,
        "wicketkeeper_id": wk_id,
        "primary_bowlers": bowlers[:3],
        "secondary_bowlers": bowlers[3:6],
        "strategy": strat,
        "is_auto": True,
        "confirmed": True,
        "overseas_count": os_count,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }


def submit_team_lineup(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    player_ids: list[int],
    captain_id: int,
    vice_captain_id: int,
    wicketkeeper_id: Optional[int] = None,
    primary_bowlers: Optional[list[int]] = None,
    secondary_bowlers: Optional[list[int]] = None,
    is_auto: bool = False,
) -> tuple[bool, list[str], dict]:
    if room.lineups_locked:
        return False, ["Lineups are locked for the current tournament simulation."], {}

    ok, errors, summary = validate_playing_xi(db, room, team, player_ids, captain_id, vice_captain_id, wicketkeeper_id)
    if not ok:
        return False, errors, summary

    squad = _team_squad_players(db, room, team)
    squad_map = {p["season_player_id"]: p for p in squad}
    wk_id = wicketkeeper_id or next((pid for pid in player_ids if squad_map[pid]["role"] == "WK"), player_ids[0])

    lineup = {
        "player_ids": player_ids,
        "batting_order": player_ids,
        "captain_id": captain_id,
        "vice_captain_id": vice_captain_id,
        "wicketkeeper_id": wk_id,
        "primary_bowlers": primary_bowlers or [pid for pid in player_ids if squad_map[pid]["role"] in ("BOWL", "AR")][:3],
        "secondary_bowlers": secondary_bowlers or [pid for pid in player_ids if squad_map[pid]["role"] in ("BOWL", "AR")][3:6],
        "strategy": "manual" if not is_auto else "auto",
        "is_auto": is_auto,
        "confirmed": True,
        "overseas_count": summary["overseas_count"],
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }
    team.submitted_xi_json = lineup
    db.commit()
    return True, [], lineup


def get_room_lineups(db: Session, room: AuctionRoom) -> dict:
    rule: AuctionRule = room.season.rules
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    out_teams = []
    all_humans_confirmed = True
    for t in teams:
        squad = _team_squad_players(db, room, t)
        xi_data = dict(t.submitted_xi_json or {})
        if t.is_ai and not xi_data.get("player_ids") and len(squad) > 0:
            xi_data = generate_auto_xi(db, room, t)
            t.submitted_xi_json = xi_data
            db.commit()
        is_confirmed = bool(xi_data.get("confirmed") and len(xi_data.get("player_ids") or []) == 11)
        if not t.is_ai and not is_confirmed:
            all_humans_confirmed = False
        out_teams.append(
            {
                "auction_team_id": t.id,
                "code": t.historical_code,
                "name": t.historical_name,
                "primary_color": t.team.primary_color,
                "is_ai": t.is_ai,
                "ai_personality": t.ai_personality,
                "participant_id": t.participant_id,
                "squad": squad,
                "lineup": xi_data,
                "is_confirmed": is_confirmed,
            }
        )
    return {
        "room_code": room.room_code,
        "season_year": room.season.year,
        "lineups_locked": bool(room.lineups_locked),
        "all_humans_confirmed": all_humans_confirmed,
        "max_overseas_in_xi": rule.max_overseas_in_xi,
        "max_overseas_in_squad": rule.max_overseas_in_squad,
        "teams": out_teams,
    }


def _initialize_tournament_player_states(
    team_entries: list[dict],
    rng: random.Random,
    scenario_mode: str = "dynamic",
) -> dict[int, dict]:
    """Create per-tournament form, pressure, injury, and breakthrough states (reducing reputation bias)."""
    cfg = SCENARIO_MODES.get(scenario_mode, SCENARIO_MODES["dynamic"])
    vol = cfg["form_volatility"]
    states: dict[int, dict] = {}
    for t in team_entries:
        for p in t["squad"]:
            sid = p["season_player_id"]
            if sid in states:
                continue
            is_high_perf = p["perf_score"] >= 72.0
            is_underdog = p["perf_score"] < 62.0

            roll = rng.random()
            is_breakout = False
            is_slump = False
            if is_underdog and roll < (0.14 + vol):
                form_mult = rng.uniform(1.16, 1.36)
                is_breakout = True
                form_state = "breakout"
            elif is_high_perf and roll < (0.16 + vol):
                form_mult = rng.uniform(0.74, 0.88)
                is_slump = True
                form_state = "poor"
            else:
                form_mult = rng.uniform(0.90, 1.12)
                form_state = "good" if form_mult >= 1.04 else "average"

            states[sid] = {
                "season_player_id": sid,
                "full_name": p["full_name"],
                "team_code": t["code"],
                "role": p["role"],
                "is_capped": bool(p.get("is_capped", True)),
                "is_finisher": bool(p.get("is_finisher", False)),
                "is_captain": (t.get("lineup") or {}).get("captain_id") == sid,
                "rating_status": p.get("rating_status", "estimated"),
                "price": p["price"],
                "acquisition_type": p["acquisition_type"],
                "form_mult": form_mult,
                "form_state": form_state,
                "injured_matches_left": 0,
                "total_injured_matches": 0,
                "is_breakout": is_breakout,
                "is_slump": is_slump,
                "pressure_factor": rng.uniform(0.92, 1.10),
                "matches": 0,
                "runs": 0,
                "balls_faced": 0,
                "wickets": 0,
                "overs_bowled": 0.0,
                "runs_conceded": 0,
                "catches": 0,
                "stumpings": 0,
                "mvp_points": 0.0,
                "match_pts_history": [],
            }
    return states


def _compute_xi_strength(
    xi_players: list[dict],
    lineup: dict,
    full_squad: list[dict],
    player_states: Optional[dict[int, dict]] = None,
) -> dict:
    """Compute batting, bowling, and balance strength strictly from the selected Playing XI + tournament form."""
    if not xi_players:
        return {"bat": 35.0, "bowl": 35.0, "overall": 35.0, "spin": 0, "pace": 0, "death": 0, "pp": 0, "finishers": 0}

    def eff_bat(p: dict) -> float:
        st = player_states.get(p["season_player_id"]) if player_states else None
        return p["bat_score"] * (st["form_mult"] if st else 1.0)

    def eff_bowl(p: dict) -> float:
        st = player_states.get(p["season_player_id"]) if player_states else None
        return p["bowl_score"] * (st["form_mult"] if st else 1.0)

    top_order = xi_players[:3]
    middle_order = xi_players[3:7]
    lower_order = xi_players[7:11]

    top_bat = sum(eff_bat(p) for p in top_order) / max(1, len(top_order))
    mid_bat = sum(eff_bat(p) for p in middle_order) / max(1, len(middle_order))
    fin_bonus = 7.0 if any(p["is_finisher"] for p in xi_players[4:8]) else 0.0
    opener_bonus = 6.0 if sum(1 for p in top_order if p["is_opener"]) >= 2 else 0.0
    bat_strength = min(100.0, 0.45 * top_bat + 0.45 * mid_bat + fin_bonus + opener_bonus + len(lower_order) * 1.2)

    bowl_pool = [p for p in xi_players if p["role"] in ("BOWL", "AR")]
    bowl_avg = sum(eff_bowl(p) for p in bowl_pool) / max(1, len(bowl_pool)) if bowl_pool else 28.0
    spinners = sum(1 for p in xi_players if p["sub_role"] in ("spinner", "spin_ar"))
    pacers = max(0, len(bowl_pool) - spinners)
    death_cnt = sum(1 for p in xi_players if p["death_bowler"])
    pp_cnt = sum(1 for p in xi_players if p["powerplay_bowler"])
    bowl_count_bonus = min(14.0, len(bowl_pool) * 2.5)
    bowl_strength = min(
        100.0,
        bowl_avg * 0.74 + bowl_count_bonus + min(7.0, spinners * 3.5) + min(7.0, death_cnt * 3.5) + min(5.0, pp_cnt * 2.5),
    )

    xi_ids = {p["season_player_id"] for p in xi_players}
    bench_count = len([p for p in full_squad if p["season_player_id"] not in xi_ids])
    depth_bonus = min(6.0, bench_count * 1.0)
    cap_bonus = 2.0 if lineup.get("captain_id") in xi_ids else 0.0
    wk_bonus = 4.0 if any(p["role"] == "WK" for p in xi_players) else -10.0
    # Tactical consistency bonus: rewards balanced XIs where depth doesn't collapse after top 2 players
    xi_perfs = [p["perf_score"] for p in xi_players]
    mean_p = sum(xi_perfs) / len(xi_perfs)
    std_p = (sum((v - mean_p) ** 2 for v in xi_perfs) / len(xi_perfs)) ** 0.5
    consistency_bonus = max(-4.0, min(6.0, 5.0 - std_p * 0.25))

    overall = max(15.0, min(100.0, 0.45 * bat_strength + 0.45 * bowl_strength + depth_bonus + cap_bonus + wk_bonus + consistency_bonus))
    return {
        "bat": round(bat_strength, 2),
        "bowl": round(bowl_strength, 2),
        "overall": round(overall, 2),
        "spin": spinners,
        "pace": pacers,
        "death": death_cnt,
        "pp": pp_cnt,
        "finishers": sum(1 for p in xi_players if p["is_finisher"]),
    }


def _resolve_active_xi_with_injuries(
    team: dict,
    player_states: dict[int, dict],
    max_os_in_xi: int = 4,
) -> tuple[list[dict], list[str]]:
    """Replace any currently injured XI players with the best fit bench player from the team's own squad."""
    xi = list(team["xi"])
    active: list[dict] = []
    notes: list[str] = []
    xi_ids = {p["season_player_id"] for p in xi}
    bench = [
        p for p in team["squad"]
        if p["season_player_id"] not in xi_ids
        and player_states.get(p["season_player_id"], {}).get("injured_matches_left", 0) == 0
    ]

    os_count = sum(1 for p in xi if p["is_overseas"] and player_states.get(p["season_player_id"], {}).get("injured_matches_left", 0) == 0)
    for p in xi:
        st = player_states.get(p["season_player_id"])
        if st and st.get("injured_matches_left", 0) > 0:
            # Find suitable replacement from bench respecting overseas limit
            rep = next(
                (b for b in sorted(bench, key=lambda x: x["perf_score"], reverse=True)
                 if b["role"] == p["role"] and (not b["is_overseas"] or os_count < max_os_in_xi)),
                None,
            ) or next(
                (b for b in sorted(bench, key=lambda x: x["perf_score"], reverse=True)
                 if (not b["is_overseas"] or os_count < max_os_in_xi)),
                None,
            )
            if rep:
                bench.remove(rep)
                if rep["is_overseas"]:
                    os_count += 1
                active.append(rep)
                notes.append(f"{p['full_name']} unavailable (injury) -> replaced by {rep['full_name']}")
            else:
                active.append(p)
        else:
            active.append(p)
    return active, notes


def _simulate_single_match(
    home: dict,
    away: dict,
    rng: random.Random,
    player_states: dict[int, dict],
    stage: str = "League",
    include_scorecard: bool = False,
    team_momentum: Optional[dict[str, float]] = None,
    scenario_mode: str = "dynamic",
    max_os_in_xi: int = 4,
) -> dict:
    """Simulate a single T20 match using Playing XIs, dynamic player form, injuries, and match scenarios."""
    scen_id, scen_label, scen_mod = rng.choice(MATCH_SCENARIOS)
    bat_mult = scen_mod.get("bat", 1.0)
    bowl_mult = scen_mod.get("bowl", 1.0)
    home_xi, home_inj = _resolve_active_xi_with_injuries(home, player_states, max_os_in_xi)
    away_xi, away_inj = _resolve_active_xi_with_injuries(away, player_states, max_os_in_xi)

    def calc_innings(batting_team: dict, bat_xi: list[dict], bowling_team: dict, bowl_xi: list[dict], is_second_innings: bool) -> tuple[int, int]:
        hs = _compute_xi_strength(bat_xi, batting_team["lineup"], batting_team["squad"], player_states)
        bs = _compute_xi_strength(bowl_xi, bowling_team["lineup"], bowling_team["squad"], player_states)

        mom_b = (team_momentum or {}).get(batting_team["code"], 0.0)
        mom_w = (team_momentum or {}).get(bowling_team["code"], 0.0)
        bat_val = hs["bat"] * bat_mult + mom_b
        bowl_val = bs["bowl"] * bowl_mult + mom_w

        if "spin_bonus" in scen_mod:
            bowl_val += bs["spin"] * 3.2
        if "pace_bonus" in scen_mod:
            bowl_val += bs["pace"] * 2.4
        if "death_bonus" in scen_mod:
            bowl_val += bs["death"] * 3.0
        if "mid_boost" in scen_mod:
            bat_val += 4.0
        if "fin_boost" in scen_mod:
            bat_val += hs["finishers"] * 3.5
        if is_second_innings and "chase_boost" in scen_mod:
            bat_val += scen_mod["chase_boost"]
        if not is_second_innings:
            bat_val += 2.0  # subtle home familiarity

        # Playoff pressure factor
        if stage != "League":
            bat_val += rng.uniform(-4.0, 4.0)

        expected_runs = 160.0 + (bat_val - bowl_val) * 0.58 + rng.gauss(0.0, 18.0)
        runs = int(max(92, min(248, round(expected_runs))))
        expected_wkts = 6.2 + (bowl_val - bat_val) * 0.05 + rng.gauss(0.0, 1.9)
        wkts = int(max(1, min(10, round(expected_wkts))))
        return runs, wkts

    r1, w1 = calc_innings(home, home_xi, away, away_xi, is_second_innings=False)
    r2, w2 = calc_innings(away, away_xi, home, home_xi, is_second_innings=True)
    if r1 == r2:
        if rng.random() < 0.5:
            r1 += 1
        else:
            r2 += 1

    winner = home if r1 > r2 else away
    loser = away if r1 > r2 else home
    margin = f"{r1 - r2} runs" if r1 > r2 else f"{max(1, 10 - w2)} wickets"

    # Attribute individual player match contributions across both XIs & evolve form match-by-match
    vol = SCENARIO_MODES.get(scenario_mode, SCENARIO_MODES["dynamic"])["form_volatility"]

    def attribute_team_stats(team_xi: list[dict], team_runs: int, opp_wkts: int, is_win: bool) -> tuple[dict, dict]:
        xi = team_xi
        bat_cands = xi[:7] or xi
        weights_b = [
            max(1.0, p["bat_score"] * player_states[p["season_player_id"]]["form_mult"] * rng.uniform(0.6, 1.5))
            for p in bat_cands
        ]
        tot_wb = sum(weights_b) or 1.0
        top_bat_rec = {"name": "N/A", "runs": 0, "balls": 0}
        match_pts: dict[int, float] = defaultdict(float)
        for p, wb in zip(bat_cands, weights_b):
            st = player_states[p["season_player_id"]]
            st["matches"] += 1
            pruns = int(round((team_runs * 0.85) * (wb / tot_wb)))
            pballs = max(6, int(round(pruns / rng.uniform(1.18, 1.68)))) if pruns > 0 else rng.randint(2, 6)
            st["runs"] += pruns
            st["balls_faced"] += pballs
            if p["role"] == "WK":
                st["catches"] += 1 if rng.random() < 0.45 else 0
                st["stumpings"] += 1 if rng.random() < 0.12 else 0
            elif rng.random() < 0.35:
                st["catches"] += 1
            pts = pruns * 0.8 + (10.0 if is_win else 0.0)
            st["mvp_points"] += pts
            match_pts[p["season_player_id"]] += pts
            if pruns > top_bat_rec["runs"]:
                top_bat_rec = {"name": p["full_name"], "runs": pruns, "balls": max(10, int(round(pruns / rng.uniform(1.15, 1.65))))}

        bowl_cands = [p for p in xi if p["role"] in ("BOWL", "AR")] or xi
        weights_w = [
            max(1.0, p["bowl_score"] * player_states[p["season_player_id"]]["form_mult"] * rng.uniform(0.6, 1.6))
            for p in bowl_cands
        ]
        top_bowl_rec = {"name": "N/A", "wickets": 0, "runs_conceded": 0}
        rem_w = opp_wkts
        for idx, (p, ww) in enumerate(sorted(zip(bowl_cands, weights_w), key=lambda x: x[1], reverse=True)):
            st = player_states[p["season_player_id"]]
            if p not in bat_cands:
                st["matches"] += 1
            pw = min(rem_w, rng.randint(1, 3)) if (rem_w > 0 and idx < 3) else 0
            rem_w -= pw
            povers = 4.0 if idx < 4 else 2.0
            pconc = int(round(povers * rng.uniform(6.2, 10.2) - pw * 1.5))
            pconc = max(10, pconc)
            st["wickets"] += pw
            st["overs_bowled"] += povers
            st["runs_conceded"] += pconc
            pts = pw * 18.0 + (8.0 if is_win else 0.0)
            st["mvp_points"] += pts
            match_pts[p["season_player_id"]] += pts
            if pw > top_bowl_rec["wickets"] or (pw == top_bowl_rec["wickets"] and idx == 0):
                top_bowl_rec = {"name": p["full_name"], "wickets": pw, "runs_conceded": rng.randint(18, 38)}

        # Evolve form state based on match performance
        for p in xi:
            st = player_states[p["season_player_id"]]
            mpts = match_pts.get(p["season_player_id"], 0.0)
            st["match_pts_history"].append(round(mpts, 1))
            if mpts >= 48.0:
                st["form_mult"] = min(1.38, st["form_mult"] + vol * 0.5)
                st["form_state"] = "breakout" if st["is_breakout"] else "excellent"
            elif mpts >= 28.0:
                st["form_mult"] = min(1.25, st["form_mult"] + vol * 0.2)
                st["form_state"] = "good" if st["form_state"] != "breakout" else "breakout"
            elif mpts < 12.0:
                st["form_mult"] = max(0.72, st["form_mult"] - vol * 0.35)
                st["form_state"] = "recovering" if st["form_state"] == "poor" else "poor"

        return top_bat_rec, top_bowl_rec

    win_xi = home_xi if winner is home else away_xi
    lose_xi = away_xi if winner is home else home_xi
    win_bat, win_bowl = attribute_team_stats(win_xi, r1 if winner is home else r2, w2 if winner is home else w1, True)
    attribute_team_stats(lose_xi, r2 if winner is home else r1, w1 if winner is home else w2, False)

    potm = win_bat["name"] if win_bat["runs"] >= 45 or win_bowl["wickets"] < 2 else win_bowl["name"]
    card = None
    if include_scorecard:
        card = {
            "stage": stage,
            "scenario": scen_id,
            "pitch": scen_label,
            "home_code": home["code"],
            "away_code": away["code"],
            "home_score": f"{r1}/{w1}",
            "away_score": f"{r2}/{w2}",
            "winner_code": winner["code"],
            "margin": margin,
            "top_batter": win_bat,
            "top_bowler": win_bowl,
            "player_of_the_match": potm,
        }

    return {
        "home_code": home["code"],
        "away_code": away["code"],
        "home_runs": r1,
        "away_runs": r2,
        "winner_code": winner["code"],
        "loser_code": loser["code"],
        "margin": margin,
        "scenario": scen_label,
        "injury_notes": home_inj + away_inj,
        "scorecard": card,
    }


def _run_full_tournament_once(
    team_entries: list[dict],
    seed_str: str,
    run_id: int = 1,
    capture_scorecards: bool = True,
    scenario_mode: str = "dynamic",
    max_os_in_xi: int = 4,
    total_purse: float = 8000.0,
) -> dict:
    """Run one complete IPL league + playoff tournament with dynamic player form, injuries, & scenarios."""
    rng = random.Random(seed_str)
    player_states = _initialize_tournament_player_states(team_entries, rng, scenario_mode=scenario_mode)
    cfg = SCENARIO_MODES.get(scenario_mode, SCENARIO_MODES["dynamic"])
    team_momentum: dict[str, float] = {t["code"]: 0.0 for t in team_entries}
    scenario_events: list[dict] = []
    headlines: list[str] = []

    table = {
        t["code"]: {
            "code": t["code"],
            "name": t["name"],
            "primary_color": t["primary_color"],
            "played": 0,
            "won": 0,
            "lost": 0,
            "points": 0,
            "runs_for": 0,
            "runs_against": 0,
            "nrr": 0.0,
        }
        for t in team_entries
    }
    by_code = {t["code"]: t for t in team_entries}
    scorecards: list[dict] = []
    team_scenarios: dict[str, list[str]] = defaultdict(list)

    for i in range(len(team_entries)):
        for j in range(i + 1, len(team_entries)):
            for home, away in ((team_entries[i], team_entries[j]), (team_entries[j], team_entries[i])):
                # Tick down active injuries and occasionally trigger a realistic injury event
                for t_cur in (home, away):
                    for p in t_cur["xi"]:
                        st = player_states[p["season_player_id"]]
                        if st["injured_matches_left"] > 0:
                            st["injured_matches_left"] -= 1
                        elif rng.random() < (cfg["injury_prob"] / 11.0):
                            dur = rng.randint(1, 3)
                            st["injured_matches_left"] = dur
                            st["total_injured_matches"] += dur
                            msg = f"Major setback: {p['full_name']} ({t_cur['code']}) sidelined for {dur} match(es)."
                            scenario_events.append({"kind": "injury", "team_code": t_cur["code"], "player": p["full_name"], "duration": dur, "message": msg})
                            if len(headlines) < 10:
                                headlines.append(msg)

                m = _simulate_single_match(
                    home,
                    away,
                    rng,
                    player_states,
                    stage="League",
                    include_scorecard=capture_scorecards,
                    team_momentum=team_momentum,
                    scenario_mode=scenario_mode,
                    max_os_in_xi=max_os_in_xi,
                )
                team_momentum[m["winner_code"]] = min(5.0, team_momentum.get(m["winner_code"], 0.0) + 0.8)
                team_momentum[m["loser_code"]] = max(-5.0, team_momentum.get(m["loser_code"], 0.0) - 0.6)
                h_row = table[home["code"]]
                a_row = table[away["code"]]
                h_row["played"] += 1
                a_row["played"] += 1
                h_row["runs_for"] += m["home_runs"]
                h_row["runs_against"] += m["away_runs"]
                a_row["runs_for"] += m["away_runs"]
                a_row["runs_against"] += m["home_runs"]
                if m["winner_code"] == home["code"]:
                    h_row["won"] += 1
                    h_row["points"] += 2
                    a_row["lost"] += 1
                    team_scenarios[home["code"]].append(f"won ({m['scenario']})")
                    team_scenarios[away["code"]].append(f"lost ({m['scenario']})")
                else:
                    a_row["won"] += 1
                    a_row["points"] += 2
                    h_row["lost"] += 1
                    team_scenarios[away["code"]].append(f"won ({m['scenario']})")
                    team_scenarios[home["code"]].append(f"lost ({m['scenario']})")
                if capture_scorecards and m["scorecard"] and len(scorecards) < 12:
                    scorecards.append(m["scorecard"])

    for row in table.values():
        overs_total = max(1, row["played"] * 20)
        row["nrr"] = round((row["runs_for"] - row["runs_against"]) / overs_total, 3)

    standings = sorted(table.values(), key=lambda r: (r["points"], r["nrr"], r["won"]), reverse=True)
    for idx, row in enumerate(standings, start=1):
        row["pos"] = idx
        row["playoffs"] = idx <= 4

    playoff_cards: list[dict] = []
    if len(standings) >= 4:
        t1 = by_code[standings[0]["code"]]
        t2 = by_code[standings[1]["code"]]
        t3 = by_code[standings[2]["code"]]
        t4 = by_code[standings[3]["code"]]

        q1 = _simulate_single_match(t1, t2, rng, player_states, stage="Qualifier 1", include_scorecard=True)
        elim = _simulate_single_match(t3, t4, rng, player_states, stage="Eliminator", include_scorecard=True)
        q2 = _simulate_single_match(by_code[q1["loser_code"]], by_code[elim["winner_code"]], rng, player_states, stage="Qualifier 2", include_scorecard=True)
        final = _simulate_single_match(by_code[q1["winner_code"]], by_code[q2["winner_code"]], rng, player_states, stage="Final", include_scorecard=True)

        champion_code = final["winner_code"]
        runner_up_code = final["loser_code"]
        playoff_cards = [q1["scorecard"], elim["scorecard"], q2["scorecard"], final["scorecard"]]
    else:
        champion_code = standings[0]["code"] if standings else None
        runner_up_code = standings[1]["code"] if len(standings) > 1 else None

    # Dynamic, season- & run-specific award calculation (zero static fallbacks)
    all_p = list(player_states.values())
    qual = [x for x in all_p if x["matches"] >= 3] or [x for x in all_p if x["matches"] >= 1]
    if not qual:
        awards = {
            "status": "insufficient_data",
            "message": "Insufficient data",
        }
    else:
        def bat_index(x: dict) -> tuple[float, int]:
            sr = (x["runs"] / max(1, x["balls_faced"])) * 100.0 if x["balls_faced"] > 0 else 0.0
            avg = x["runs"] / max(1, x["matches"])
            score = x["runs"] * 0.72 + sr * 0.35 + avg * 2.2 + x["mvp_points"] * 0.15
            return (round(score, 2), x["runs"])

        def bowl_index(x: dict) -> tuple[float, int]:
            econ = (x["runs_conceded"] / max(1.0, x["overs_bowled"])) if x["overs_bowled"] > 0 else 9.5
            econ_bonus = max(0.0, (9.5 - econ) * 14.0)
            score = x["wickets"] * 12.0 + econ_bonus + x["mvp_points"] * 0.12
            return (round(score, 2), x["wickets"])

        mvp = max(qual, key=lambda x: (x["mvp_points"], x["runs"] + x["wickets"] * 20))
        bat_pool = [x for x in qual if x["runs"] > 0] or qual
        best_bat = max(bat_pool, key=bat_index)
        bowl_pool = [x for x in qual if x["overs_bowled"] > 0] or qual
        best_bowl = max(bowl_pool, key=bowl_index)

        ar_pool = [x for x in qual if x["runs"] >= 40 and x["wickets"] >= 3] or [x for x in qual if x["runs"] > 0 and x["wickets"] > 0]
        best_ar = max(ar_pool, key=lambda x: x["runs"] * 0.55 + x["wickets"] * 18.0 + x["mvp_points"] * 0.2) if ar_pool else None

        wk_pool = [x for x in qual if x["role"] == "WK"]
        best_wk = max(wk_pool, key=lambda x: x["runs"] * 0.7 + (x["catches"] + x["stumpings"]) * 12.0) if wk_pool else None

        fin_pool = [x for x in qual if x["is_finisher"] or (x["balls_faced"] > 0 and (x["runs"] / x["balls_faced"]) * 100.0 >= 140.0)]
        best_finisher = max(fin_pool, key=bat_index) if fin_pool else None

        emg_pool = [x for x in qual if not x["is_capped"]]
        emerging = max(emg_pool, key=lambda x: x["mvp_points"]) if emg_pool else None

        cap_pool = [x for x in qual if x["is_captain"]]
        stand_map = {r["code"]: r for r in standings}
        best_captain = max(
            cap_pool,
            key=lambda x: (stand_map.get(x["team_code"], {}).get("won", 0) * 18.0) + x["mvp_points"] * 0.4,
        ) if cap_pool else None

        breakout_cands = [x for x in qual if x["is_breakout"]] or qual
        breakout_p = max(breakout_cands, key=lambda x: x["mvp_points"])

        # Performance-to-Price Value Index (strictly auction/RTM purchases, never retained players)
        norm_ref_price = max(100.0, total_purse * 0.12)
        role_avgs: dict[str, float] = {}
        for rkey in ("BAT", "BOWL", "AR", "WK"):
            rvals = [x["mvp_points"] / max(1, x["matches"]) for x in qual if x["role"] == rkey]
            role_avgs[rkey] = (sum(rvals) / len(rvals)) if rvals else 20.0

        purchased_qual = [x for x in qual if x["acquisition_type"] in ("auction", "rtm", "ai_auto") and x["price"] > 0]
        value_entries: list[dict] = []
        for x in purchased_qual:
            per_match_perf = x["mvp_points"] / max(1, x["matches"])
            bench = max(8.0, role_avgs.get(x["role"], 20.0))
            norm_perf = min(100.0, (per_match_perf / bench) * 55.0 + min(30.0, x["mvp_points"] * 0.08))
            norm_cost = max(0.28, (x["price"] / norm_ref_price) ** 0.55)
            raw_vi = norm_perf / norm_cost
            value_entries.append({**x, "perf_score_norm": round(norm_perf, 1), "role_benchmark": round(bench, 1), "raw_vi": raw_vi})

        max_vi = max((v["raw_vi"] for v in value_entries), default=1.0) or 1.0
        for v in value_entries:
            v["value_index"] = round(min(99.5, (v["raw_vi"] / max_vi) * 96.5), 1)
        value_entries.sort(key=lambda v: (v["value_index"], v["mvp_points"]), reverse=True)

        best_val = value_entries[0] if value_entries else None
        best_val_bat = next((v for v in value_entries if v["role"] == "BAT"), None)
        best_val_bowl = next((v for v in value_entries if v["role"] == "BOWL"), None)
        best_val_ar = next((v for v in value_entries if v["role"] == "AR"), None)
        best_val_uncapped = next((v for v in value_entries if not v["is_capped"]), None)
        biggest_bargain = max(
            [v for v in value_entries if v["price"] <= norm_ref_price * 0.6],
            key=lambda v: v["value_index"],
            default=best_val,
        )
        exp_under = min(
            [v for v in value_entries if v["price"] >= norm_ref_price * 0.8],
            key=lambda v: v["value_index"],
            default=None,
        )

        slump_cands = [x for x in qual if x["is_slump"]] or [x for x in qual if x["price"] >= 300.0]
        underperformer = min(slump_cands, key=lambda x: x["mvp_points"], default=None)
        consistent_cands = [x for x in qual if x["matches"] >= 5] or qual
        most_consistent_player = max(
            consistent_cands,
            key=lambda x: (x["mvp_points"] / max(1, x["matches"])) - (
                (max(x["match_pts_history"]) - min(x["match_pts_history"])) * 0.12 if x["match_pts_history"] else 0.0
            ),
        )
        if breakout_p and len(headlines) < 12:
            headlines.append(f"Unexpected hero: {breakout_p['full_name']} ({breakout_p['team_code']}) surges to {round(breakout_p['mvp_points'], 1)} MVP pts.")
        if underperformer and len(headlines) < 12:
            headlines.append(f"Form slump: {underperformer['full_name']} ({underperformer['team_code']}) struggled for impact.")
        most_impactful_injury = max(
            [e for e in scenario_events if e["kind"] == "injury"],
            key=lambda e: e["duration"],
            default=None,
        )

        awards = {
            "status": "ok",
            "mvp": {"full_name": mvp["full_name"], "team_code": mvp["team_code"], "points": round(mvp["mvp_points"], 1), "runs": mvp["runs"], "wickets": mvp["wickets"]},
            "best_batter": {
                "full_name": best_bat["full_name"],
                "team_code": best_bat["team_code"],
                "runs": best_bat["runs"],
                "strike_rate": round((best_bat["runs"] / max(1, best_bat["balls_faced"])) * 100.0, 1),
                "average": round(best_bat["runs"] / max(1, best_bat["matches"]), 1),
            },
            "best_bowler": {
                "full_name": best_bowl["full_name"],
                "team_code": best_bowl["team_code"],
                "wickets": best_bowl["wickets"],
                "economy": round(best_bowl["runs_conceded"] / max(1.0, best_bowl["overs_bowled"]), 2),
            },
            "best_all_rounder": {"full_name": best_ar["full_name"], "team_code": best_ar["team_code"], "runs": best_ar["runs"], "wickets": best_ar["wickets"]} if best_ar else None,
            "best_wicketkeeper": {"full_name": best_wk["full_name"], "team_code": best_wk["team_code"], "runs": best_wk["runs"], "dismissals": best_wk["catches"] + best_wk["stumpings"]} if best_wk else None,
            "best_finisher": {"full_name": best_finisher["full_name"], "team_code": best_finisher["team_code"], "runs": best_finisher["runs"], "strike_rate": round((best_finisher["runs"] / max(1, best_finisher["balls_faced"])) * 100.0, 1)} if best_finisher else None,
            "emerging_player": {"full_name": emerging["full_name"], "team_code": emerging["team_code"], "points": round(emerging["mvp_points"], 1)} if emerging else None,
            "best_captaincy_impact": {"full_name": best_captain["full_name"], "team_code": best_captain["team_code"], "wins": stand_map.get(best_captain["team_code"], {}).get("won", 0)} if best_captain else None,
            "breakout_player": {"full_name": breakout_p["full_name"], "team_code": breakout_p["team_code"], "points": round(breakout_p["mvp_points"], 1)},
            "best_auction_purchase": {"full_name": best_val["full_name"], "team_code": best_val["team_code"], "price": best_val["price"], "value_index": best_val["value_index"]} if best_val else None,
            "best_value_buy": {
                "full_name": best_val["full_name"],
                "team_code": best_val["team_code"],
                "price": best_val["price"],
                "value_index": best_val["value_index"],
                "performance_score": best_val["perf_score_norm"],
                "mvp_points": round(best_val["mvp_points"], 1),
                "explanation": f"Delivered {round(best_val['mvp_points'], 1)} MVP pts across {best_val['matches']} matches (Value Index {best_val['value_index']}/100).",
            } if best_val else None,
            "best_value_batter": {"full_name": best_val_bat["full_name"], "team_code": best_val_bat["team_code"], "value_index": best_val_bat["value_index"], "price": best_val_bat["price"]} if best_val_bat else None,
            "best_value_bowler": {"full_name": best_val_bowl["full_name"], "team_code": best_val_bowl["team_code"], "value_index": best_val_bowl["value_index"], "price": best_val_bowl["price"]} if best_val_bowl else None,
            "best_value_all_rounder": {"full_name": best_val_ar["full_name"], "team_code": best_val_ar["team_code"], "value_index": best_val_ar["value_index"], "price": best_val_ar["price"]} if best_val_ar else None,
            "best_value_uncapped": {"full_name": best_val_uncapped["full_name"], "team_code": best_val_uncapped["team_code"], "value_index": best_val_uncapped["value_index"], "price": best_val_uncapped["price"]} if best_val_uncapped else None,
            "biggest_bargain": {"full_name": biggest_bargain["full_name"], "team_code": biggest_bargain["team_code"], "value_index": biggest_bargain["value_index"], "price": biggest_bargain["price"]} if biggest_bargain else None,
            "most_expensive_underperformer": {"full_name": exp_under["full_name"], "team_code": exp_under["team_code"], "value_index": exp_under["value_index"], "price": exp_under["price"]} if exp_under else None,
            "top_5_value_buys": [
                {
                    "full_name": v["full_name"],
                    "team_code": v["team_code"],
                    "role": v["role"],
                    "acquisition_type": v["acquisition_type"],
                    "purchase_price": v["price"],
                    "performance_score": v["perf_score_norm"],
                    "role_benchmark": v["role_benchmark"],
                    "value_index": v["value_index"],
                    "matches_played": v["matches"],
                    "data_confidence": v["rating_status"],
                }
                for v in value_entries[:5]
            ],
            "biggest_underperformer": {"full_name": underperformer["full_name"], "team_code": underperformer["team_code"], "points": round(underperformer["mvp_points"], 1)} if underperformer else None,
            "most_consistent_player": {"full_name": most_consistent_player["full_name"], "team_code": most_consistent_player["team_code"], "points": round(most_consistent_player["mvp_points"], 1)},
            "most_impactful_scenario": most_impactful_injury["message"] if most_impactful_injury else "Balanced tournament conditions with no prolonged star injuries.",
        }

    # Data-driven per-franchise explanation
    team_narratives: dict[str, str] = {}
    for row in standings:
        code = row["code"]
        t_players = [x for x in all_p if x["team_code"] == code]
        top_p = max(t_players, key=lambda x: x["mvp_points"], default=None)
        if code == champion_code:
            team_narratives[code] = (
                f"{code} won the title ({row['won']}W-{row['lost']}L, NRR {row['nrr']:+.3f}) powered by "
                f"{top_p['full_name'] if top_p else 'balanced XI'} ({top_p['runs']} runs, {top_p['wickets']} wkts)."
            )
        elif row["playoffs"]:
            team_narratives[code] = (
                f"{code} reached the playoffs (#{row['pos']}, {row['points']} pts) led by "
                f"{top_p['full_name'] if top_p else 'squad depth'}."
            )
        else:
            slumps = [x["full_name"] for x in t_players if x["is_slump"]]
            slump_note = f" Key slump: {', '.join(slumps[:2])}." if slumps else ""
            team_narratives[code] = (
                f"{code} missed playoffs (#{row['pos']}, {row['won']}W-{row['lost']}L, NRR {row['nrr']:+.3f}).{slump_note}"
            )

    # Data-driven per-franchise explanation (already computed above)
    pass

    return {
        "run_id": run_id,
        "seed": seed_str,
        "scenario_mode": scenario_mode,
        "standings": standings,
        "champion_code": champion_code,
        "runner_up_code": runner_up_code,
        "playoffs": playoff_cards,
        "sample_league_scorecards": scorecards,
        "awards": awards,
        "team_narratives": team_narratives,
        "headlines": headlines[:10],
        "scenario_events": scenario_events[:20],
        "player_performances": [
            {
                "full_name": x["full_name"],
                "team_code": x["team_code"],
                "runs": x["runs"],
                "wickets": x["wickets"],
                "mvp_points": round(x["mvp_points"], 1),
                "form_state": x["form_state"],
                "is_breakout": x["is_breakout"],
            }
            for x in sorted(all_p, key=lambda v: v["mvp_points"], reverse=True)[:15]
        ],
    }


def simulate_tournament(
    db: Session,
    room: AuctionRoom,
    num_simulations: int = 25,
    seed: Optional[str] = None,
    lock_lineups: bool = True,
    scenario_mode: str = "dynamic",
) -> dict:
    """Lock/fallback lineups and run 1..50 reproducible Alternate Tournament Realities."""
    if scenario_mode not in SCENARIO_MODES:
        scenario_mode = "dynamic"
    rule: AuctionRule = room.season.rules
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    team_entries: list[dict] = []

    for t in teams:
        squad = _team_squad_players(db, room, t)
        squad_map = {p["season_player_id"]: p for p in squad}
        lineup = dict(t.submitted_xi_json or {})
        pids = lineup.get("player_ids") or []
        ok, _, _ = validate_playing_xi(
            db,
            room,
            t,
            pids,
            lineup.get("captain_id"),
            lineup.get("vice_captain_id"),
            lineup.get("wicketkeeper_id"),
        )
        if not ok:
            lineup = generate_auto_xi(db, room, t)
            t.submitted_xi_json = lineup

        xi_players = [squad_map[pid] for pid in lineup["player_ids"] if pid in squad_map]
        strength = _compute_xi_strength(xi_players, lineup, squad)
        auto_xi = generate_auto_xi(db, room, t, strategy="balanced")
        auto_players = [squad_map[pid] for pid in auto_xi["player_ids"] if pid in squad_map]
        auto_strength = _compute_xi_strength(auto_players, auto_xi, squad)

        team_entries.append(
            {
                "code": t.historical_code,
                "name": t.historical_name,
                "primary_color": t.team.primary_color,
                "is_ai": t.is_ai,
                "squad": squad,
                "xi": xi_players,
                "lineup": lineup,
                "strength": strength,
                "auto_strength": auto_strength,
            }
        )

    if lock_lineups:
        room.lineups_locked = True

    base_seed = seed or f"TOURNAMENT:{room.room_code}:{room.season.year}:{num_simulations}"
    runs = max(1, min(50, int(num_simulations)))

    sim_runs: list[dict] = []
    agg = {
        t["code"]: {
            "code": t["code"],
            "name": t["name"],
            "primary_color": t["primary_color"],
            "is_ai": t["is_ai"],
            "is_auto_xi": bool(t["lineup"].get("is_auto", True)),
            "xi_overall_rating": t["strength"]["overall"],
            "auto_xi_rating": t["auto_strength"]["overall"],
            "xi_delta_vs_auto": round(t["strength"]["overall"] - t["auto_strength"]["overall"], 2),
            "titles": 0,
            "playoffs": 0,
            "positions": [],
            "points": [],
            "wins": [],
            "losses": [],
            "nrrs": [],
        }
        for t in team_entries
    }

    mvp_counts: Counter = Counter()
    breakout_counts: Counter = Counter()
    player_mvp_history: dict[str, list[float]] = defaultdict(list)

    for sim_idx in range(runs):
        run_seed = f"{base_seed}:run:{sim_idx + 1}"
        sim_res = _run_full_tournament_once(
            team_entries,
            run_seed,
            run_id=sim_idx + 1,
            capture_scorecards=True,
            scenario_mode=scenario_mode,
            max_os_in_xi=rule.max_overseas_in_xi,
            total_purse=rule.total_purse,
        )
        sim_runs.append(sim_res)

        if sim_res["champion_code"] in agg:
            agg[sim_res["champion_code"]]["titles"] += 1
        for row in sim_res["standings"]:
            a = agg[row["code"]]
            a["positions"].append(row["pos"])
            a["points"].append(row["points"])
            a["wins"].append(row["won"])
            a["losses"].append(row["lost"])
            a["nrrs"].append(row["nrr"])
            if row["playoffs"]:
                a["playoffs"] += 1

        if sim_res["awards"]["mvp"]:
            mvp_counts[sim_res["awards"]["mvp"]["full_name"]] += 1
        if sim_res["awards"]["breakout_player"]:
            breakout_counts[sim_res["awards"]["breakout_player"]["full_name"]] += 1
        for pp in sim_res["player_performances"]:
            player_mvp_history[pp["full_name"]].append(pp["mvp_points"])

    mc_summary = []
    for a in agg.values():
        n = len(a["positions"]) or 1
        mc_summary.append(
            {
                "code": a["code"],
                "name": a["name"],
                "primary_color": a["primary_color"],
                "is_ai": a["is_ai"],
                "is_auto_xi": a["is_auto_xi"],
                "xi_overall_rating": a["xi_overall_rating"],
                "auto_xi_rating": a["auto_xi_rating"],
                "xi_delta_vs_auto": a["xi_delta_vs_auto"],
                "titles": a["titles"],
                "win_probability": round((a["titles"] / n) * 100.0, 1),
                "playoff_probability": round((a["playoffs"] / n) * 100.0, 1),
                "expected_position": round(sum(a["positions"]) / n, 2),
                "avg_points": round(sum(a["points"]) / n, 1),
                "expected_wins": round(sum(a["wins"]) / n, 1),
                "expected_losses": round(sum(a["losses"]) / n, 1),
                "avg_nrr": round(sum(a["nrrs"]) / n, 3),
                "best_finish": min(a["positions"]),
                "worst_finish": max(a["positions"]),
                "consistency_spread": max(a["positions"]) - min(a["positions"]),
            }
        )

    mc_summary.sort(key=lambda x: (x["win_probability"], -x["expected_position"], x["avg_points"]), reverse=True)
    most_consistent = min(mc_summary, key=lambda x: (x["consistency_spread"], x["expected_position"]), default=None)
    biggest_surprise = max(
        mc_summary,
        key=lambda x: (x["playoff_probability"] - (100.0 - x["expected_position"] * 10.0), x["best_finish"] == 1),
        default=None,
    )

    player_realities = {
        "most_frequent_mvp": [{"name": k, "count": v} for k, v in mvp_counts.most_common(5)],
        "most_frequent_breakout": [{"name": k, "count": v} for k, v in breakout_counts.most_common(5)],
        "largest_variation": sorted(
            [
                {
                    "name": pname,
                    "min_pts": round(min(pts), 1),
                    "max_pts": round(max(pts), 1),
                    "spread": round(max(pts) - min(pts), 1),
                }
                for pname, pts in player_mvp_history.items()
                if len(pts) >= 2
            ],
            key=lambda x: x["spread"],
            reverse=True,
        )[:6],
    }

    featured = sim_runs[0]
    best_bat_team = max(team_entries, key=lambda t: t["strength"]["bat"], default=None)
    best_bowl_team = max(team_entries, key=lambda t: t["strength"]["bowl"], default=None)
    best_overall_team = max(team_entries, key=lambda t: t["strength"]["overall"], default=None)

    lineup_impact = {
        "best_performing_lineup": best_overall_team["code"] if best_overall_team else None,
        "most_effective_batting": best_bat_team["code"] if best_bat_team else None,
        "most_effective_bowling": best_bowl_team["code"] if best_bowl_team else None,
        "manual_vs_auto": [
            {
                "code": m["code"],
                "is_auto_xi": m["is_auto_xi"],
                "submitted_xi_rating": m["xi_overall_rating"],
                "auto_xi_rating": m["auto_xi_rating"],
                "delta": m["xi_delta_vs_auto"],
            }
            for m in mc_summary
        ],
    }

    payload = {
        "is_simulated": True,
        "disclaimer": "All tournament standings, match scorecards, and win probabilities are SIMULATED projections based on submitted Playing XIs and dynamic form — not actual historical IPL results.",
        "seed": base_seed,
        "scenario_mode": scenario_mode,
        "simulations_count": runs,
        "season_year": room.season.year,
        "projected_champion": featured["champion_code"],
        "projected_runner_up": featured["runner_up_code"],
        "featured_standings": featured["standings"],
        "playoffs": featured["playoffs"],
        "sample_league_scorecards": featured["sample_league_scorecards"],
        "featured_awards": featured["awards"],
        "featured_headlines": featured.get("headlines", []),
        "featured_scenario_events": featured.get("scenario_events", []),
        "runs": sim_runs,
        "probabilities": mc_summary,
        "player_realities": player_realities,
        "most_consistent_franchise": most_consistent["code"] if most_consistent else None,
        "biggest_surprise_franchise": biggest_surprise["code"] if biggest_surprise else None,
        "lineup_impact": lineup_impact,
        "actual_historical_standings": ACTUAL_SEASON_RECORDS.get(room.season.year),
    }

    room.tournament_sim_json = payload
    db.commit()
    return payload
