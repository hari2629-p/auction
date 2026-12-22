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
        base_career = 64.0 if sp.base_price >= 150.0 else (56.0 if sp.base_price >= 75.0 else 48.0)
        if not sp.is_capped:
            base_career -= 5.0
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
                "career_ability": base_career,
                "perf_score": perf["score"] if perf["score"] is not None else 42.0,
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
) -> dict[int, dict]:
    """Create per-tournament form, pressure, and breakthrough multipliers (reducing reputation bias)."""
    states: dict[int, dict] = {}
    for t in team_entries:
        for p in t["xi"]:
            sid = p["season_player_id"]
            if sid in states:
                continue
            is_star = p["perf_score"] >= 72.0 or p["career_ability"] >= 62.0
            is_underdog = p["price"] <= 200.0 or p["perf_score"] < 62.0

            # Stars can have a slump tournament (~22% chance); underdogs can break out (~20% chance)
            roll = rng.random()
            is_breakout = False
            is_slump = False
            if is_underdog and roll < 0.20:
                form_mult = rng.uniform(1.18, 1.38)
                is_breakout = True
            elif is_star and roll < 0.22:
                form_mult = rng.uniform(0.74, 0.88)
                is_slump = True
            else:
                form_mult = rng.uniform(0.88, 1.14)

            states[sid] = {
                "season_player_id": sid,
                "full_name": p["full_name"],
                "team_code": t["code"],
                "role": p["role"],
                "price": p["price"],
                "acquisition_type": p["acquisition_type"],
                "form_mult": form_mult,
                "is_breakout": is_breakout,
                "is_slump": is_slump,
                "pressure_factor": rng.uniform(0.92, 1.10),
                "matches": 0,
                "runs": 0,
                "wickets": 0,
                "mvp_points": 0.0,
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
        base = 0.55 * p["bat_score"] + 0.45 * p["career_ability"]
        st = player_states.get(p["season_player_id"]) if player_states else None
        return base * (st["form_mult"] if st else 1.0)

    def eff_bowl(p: dict) -> float:
        base = 0.55 * p["bowl_score"] + 0.45 * p["career_ability"]
        st = player_states.get(p["season_player_id"]) if player_states else None
        return base * (st["form_mult"] if st else 1.0)

    top_order = xi_players[:3]
    middle_order = xi_players[3:7]
    lower_order = xi_players[7:11]

    top_bat = sum(eff_bat(p) for p in top_order) / max(1, len(top_order))
    mid_bat = sum(eff_bat(p) for p in middle_order) / max(1, len(middle_order))
    fin_bonus = 6.0 if any(p["is_finisher"] for p in xi_players[4:8]) else 0.0
    opener_bonus = 5.0 if sum(1 for p in top_order if p["is_opener"]) >= 2 else 0.0
    bat_strength = min(100.0, 0.48 * top_bat + 0.42 * mid_bat + fin_bonus + opener_bonus + len(lower_order) * 1.2)

    bowl_pool = [p for p in xi_players if p["role"] in ("BOWL", "AR")]
    bowl_avg = sum(eff_bowl(p) for p in bowl_pool) / max(1, len(bowl_pool)) if bowl_pool else 28.0
    spinners = sum(1 for p in xi_players if p["sub_role"] in ("spinner", "spin_ar"))
    pacers = max(0, len(bowl_pool) - spinners)
    death_cnt = sum(1 for p in xi_players if p["death_bowler"])
    pp_cnt = sum(1 for p in xi_players if p["powerplay_bowler"])
    bowl_count_bonus = min(12.0, len(bowl_pool) * 2.2)
    bowl_strength = min(
        100.0,
        bowl_avg * 0.76 + bowl_count_bonus + min(6.0, spinners * 3.0) + min(6.0, death_cnt * 3.0) + min(4.0, pp_cnt * 2.0),
    )

    xi_ids = {p["season_player_id"] for p in xi_players}
    bench_count = len([p for p in full_squad if p["season_player_id"] not in xi_ids])
    depth_bonus = min(5.0, bench_count * 0.85)
    cap_bonus = 2.0 if lineup.get("captain_id") in xi_ids else 0.0
    wk_bonus = 3.0 if any(p["role"] == "WK" for p in xi_players) else -8.0

    overall = max(15.0, min(100.0, 0.48 * bat_strength + 0.48 * bowl_strength + depth_bonus + cap_bonus + wk_bonus))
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


def _simulate_single_match(
    home: dict,
    away: dict,
    rng: random.Random,
    player_states: dict[int, dict],
    stage: str = "League",
    include_scorecard: bool = False,
) -> dict:
    """Simulate a single T20 match using Playing XIs, dynamic player form, and match scenarios."""
    scen_id, scen_label, scen_mod = rng.choice(MATCH_SCENARIOS)
    bat_mult = scen_mod.get("bat", 1.0)
    bowl_mult = scen_mod.get("bowl", 1.0)

    def calc_innings(batting_team: dict, bowling_team: dict, is_second_innings: bool) -> tuple[int, int]:
        hs = _compute_xi_strength(batting_team["xi"], batting_team["lineup"], batting_team["squad"], player_states)
        bs = _compute_xi_strength(bowling_team["xi"], bowling_team["lineup"], bowling_team["squad"], player_states)

        bat_val = hs["bat"] * bat_mult
        bowl_val = bs["bowl"] * bowl_mult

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

    r1, w1 = calc_innings(home, away, is_second_innings=False)
    r2, w2 = calc_innings(away, home, is_second_innings=True)
    if r1 == r2:
        if rng.random() < 0.5:
            r1 += 1
        else:
            r2 += 1

    winner = home if r1 > r2 else away
    loser = away if r1 > r2 else home
    margin = f"{r1 - r2} runs" if r1 > r2 else f"{max(1, 10 - w2)} wickets"

    # Attribute individual player match contributions across both XIs
    def attribute_team_stats(team: dict, team_runs: int, opp_wkts: int, is_win: bool) -> tuple[dict, dict]:
        xi = team["xi"]
        bat_cands = xi[:7] or xi
        weights_b = [
            max(1.0, p["bat_score"] * player_states[p["season_player_id"]]["form_mult"] * rng.uniform(0.6, 1.5))
            for p in bat_cands
        ]
        tot_wb = sum(weights_b) or 1.0
        top_bat_rec = {"name": "N/A", "runs": 0, "balls": 0}
        for p, wb in zip(bat_cands, weights_b):
            st = player_states[p["season_player_id"]]
            st["matches"] += 1
            pruns = int(round((team_runs * 0.85) * (wb / tot_wb)))
            st["runs"] += pruns
            st["mvp_points"] += pruns * 0.8 + (10.0 if is_win else 0.0)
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
            st["wickets"] += pw
            st["mvp_points"] += pw * 18.0 + (8.0 if is_win else 0.0)
            if pw > top_bowl_rec["wickets"] or (pw == top_bowl_rec["wickets"] and idx == 0):
                top_bowl_rec = {"name": p["full_name"], "wickets": pw, "runs_conceded": rng.randint(18, 38)}

        return top_bat_rec, top_bowl_rec

    win_bat, win_bowl = attribute_team_stats(winner, r1 if winner is home else r2, w2 if winner is home else w1, True)
    attribute_team_stats(loser, r2 if winner is home else r1, w1 if winner is home else w2, False)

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
        "scorecard": card,
    }


def _run_full_tournament_once(
    team_entries: list[dict],
    seed_str: str,
    run_id: int = 1,
    capture_scorecards: bool = True,
) -> dict:
    """Run one complete IPL league + playoff tournament with dynamic player form & scenarios."""
    rng = random.Random(seed_str)
    player_states = _initialize_tournament_player_states(team_entries, rng)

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
                m = _simulate_single_match(
                    home,
                    away,
                    rng,
                    player_states,
                    stage="League",
                    include_scorecard=capture_scorecards,
                )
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

    all_p = list(player_states.values())
    mvp = max(all_p, key=lambda x: x["mvp_points"], default=None)
    best_bat = max(all_p, key=lambda x: x["runs"], default=None)
    best_bowl = max(all_p, key=lambda x: x["wickets"], default=None)
    breakout_cands = [x for x in all_p if x["is_breakout"]] or all_p
    breakout_p = max(breakout_cands, key=lambda x: x["mvp_points"], default=None)
    best_buy_cands = [x for x in all_p if x["acquisition_type"] in ("auction", "rtm") and x["price"] > 0]
    best_buy = max(best_buy_cands, key=lambda x: x["mvp_points"] / max(1.0, x["price"] / 100.0), default=mvp)
    slump_cands = [x for x in all_p if x["is_slump"]] or [x for x in all_p if x["price"] >= 300.0]
    underperformer = min(slump_cands, key=lambda x: x["mvp_points"], default=None)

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

    awards = {
        "mvp": {"full_name": mvp["full_name"], "team_code": mvp["team_code"], "points": round(mvp["mvp_points"], 1)} if mvp else None,
        "best_batter": {"full_name": best_bat["full_name"], "team_code": best_bat["team_code"], "runs": best_bat["runs"]} if best_bat else None,
        "best_bowler": {"full_name": best_bowl["full_name"], "team_code": best_bowl["team_code"], "wickets": best_bowl["wickets"]} if best_bowl else None,
        "breakout_player": {"full_name": breakout_p["full_name"], "team_code": breakout_p["team_code"], "points": round(breakout_p["mvp_points"], 1)} if breakout_p else None,
        "best_auction_purchase": {"full_name": best_buy["full_name"], "team_code": best_buy["team_code"], "price": best_buy["price"]} if best_buy else None,
        "biggest_underperformer": {"full_name": underperformer["full_name"], "team_code": underperformer["team_code"], "points": round(underperformer["mvp_points"], 1)} if underperformer else None,
    }

    return {
        "run_id": run_id,
        "seed": seed_str,
        "standings": standings,
        "champion_code": champion_code,
        "runner_up_code": runner_up_code,
        "playoffs": playoff_cards,
        "sample_league_scorecards": scorecards,
        "awards": awards,
        "team_narratives": team_narratives,
        "player_performances": [
            {
                "full_name": x["full_name"],
                "team_code": x["team_code"],
                "runs": x["runs"],
                "wickets": x["wickets"],
                "mvp_points": round(x["mvp_points"], 1),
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
) -> dict:
    """Lock/fallback lineups and run 1..50 reproducible Alternate Tournament Realities."""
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
        sim_res = _run_full_tournament_once(team_entries, run_seed, run_id=sim_idx + 1, capture_scorecards=True)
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
        "simulations_count": runs,
        "season_year": room.season.year,
        "projected_champion": featured["champion_code"],
        "projected_runner_up": featured["runner_up_code"],
        "featured_standings": featured["standings"],
        "playoffs": featured["playoffs"],
        "sample_league_scorecards": featured["sample_league_scorecards"],
        "featured_awards": featured["awards"],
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
