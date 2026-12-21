"""Post-auction Playing XI Builder, Lineup Validation, and Match-Level IPL Tournament Simulator.

Core principles:
- Manual & Auto Playing XI selection strictly obey season-specific rules (11 players, max_overseas_in_xi, WK, etc.).
- Tournament simulation uses the ACTUAL submitted Playing XIs (batting order, bowling attack, captaincy),
  NOT merely full-squad averages.
- Generates match-level scorecards, league points tables with IPL tie-breakers (Pts -> NRR),
  playoffs (Q1, Eliminator, Q2, Final), and reproducible Monte Carlo probabilities.
- Clearly separates all simulated results from actual historical IPL records.
"""

from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    SeasonPlayer,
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
                "is_opener": sp.is_opener,
                "is_finisher": sp.is_finisher,
                "powerplay_bowler": sp.powerplay_bowler,
                "death_bowler": sp.death_bowler,
                "price": round(pur.price, 2),
                "acquisition_type": pur.acquisition_type,
                "perf_score": perf["score"] if perf["score"] is not None else 42.0,
                "bat_score": perf["bat_score"] if perf["bat_score"] is not None else (35.0 if pl.primary_role in ("BAT", "WK", "AR") else 15.0),
                "bowl_score": perf["bowl_score"] if perf["bowl_score"] is not None else (35.0 if pl.primary_role in ("BOWL", "AR") else 10.0),
                "rated": perf["rated"],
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
        errors.append(f"Playing XI must have exactly 11 players (currently {len(player_ids)}).")
    if len(set(player_ids)) != len(player_ids):
        errors.append("Duplicate players are not allowed in the Playing XI.")

    invalid_ids = [pid for pid in player_ids if pid not in squad_map]
    if invalid_ids:
        errors.append("Playing XI contains player(s) not belonging to this franchise's squad.")

    xi_players = [squad_map[pid] for pid in player_ids if pid in squad_map]
    os_count = sum(1 for p in xi_players if p["is_overseas"])
    if os_count > rule.max_overseas_in_xi:
        errors.append(
            f"Overseas limit in Playing XI exceeded ({os_count}/{rule.max_overseas_in_xi} max for IPL {room.season.year})."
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

    # 1. Wicketkeeper
    for p in ranked:
        if p["role"] == "WK" and try_add(p):
            break
    # 2. 2 Openers (or top batters)
    for p in ranked:
        if p["is_opener"]:
            try_add(p)
            if sum(1 for x in selected if x["is_opener"]) >= 2:
                break
    # 3. 1+ All-rounder
    for p in ranked:
        if p["role"] == "AR" and try_add(p):
            break
    # 4. 1+ Spinner & 3+ Bowlers
    for p in ranked:
        if p["sub_role"] in ("spinner", "spin_ar") and try_add(p):
            break
    for p in ranked:
        if p["role"] == "BOWL":
            try_add(p)
            if sum(1 for x in selected if x["role"] == "BOWL") >= 3:
                break
    # 5. Fill remaining up to 11
    for p in ranked:
        try_add(p)
        if len(selected) >= 11:
            break

    # Order batting lineup 1..11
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
    primary_bowlers = bowlers[:3]
    secondary_bowlers = bowlers[3:6]

    return {
        "player_ids": player_ids,
        "batting_order": player_ids,
        "captain_id": captain_id,
        "vice_captain_id": vice_captain_id,
        "wicketkeeper_id": wk_id,
        "primary_bowlers": primary_bowlers,
        "secondary_bowlers": secondary_bowlers,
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
    for t in teams:
        squad = _team_squad_players(db, room, t)
        xi_data = dict(t.submitted_xi_json or {})
        if t.is_ai and not xi_data.get("player_ids") and len(squad) > 0:
            xi_data = generate_auto_xi(db, room, t)
            t.submitted_xi_json = xi_data
            db.commit()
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
            }
        )
    return {
        "room_code": room.room_code,
        "season_year": room.season.year,
        "lineups_locked": bool(room.lineups_locked),
        "max_overseas_in_xi": rule.max_overseas_in_xi,
        "max_overseas_in_squad": rule.max_overseas_in_squad,
        "teams": out_teams,
    }


def _compute_xi_strength(xi_players: list[dict], lineup: dict, full_squad: list[dict]) -> dict:
    """Compute batting, bowling, balance, and depth strength strictly from the selected Playing XI."""
    if not xi_players:
        return {"bat": 30.0, "bowl": 30.0, "overall": 30.0, "openers": 0, "finishers": 0, "bowlers": 0, "spinners": 0}

    top_order = xi_players[:3]
    middle_order = xi_players[3:7]
    lower_order = xi_players[7:11]

    top_bat = sum(p["bat_score"] for p in top_order) / max(1, len(top_order))
    mid_bat = sum(p["bat_score"] for p in middle_order) / max(1, len(middle_order))
    fin_bonus = 6.0 if any(p["is_finisher"] for p in xi_players[4:8]) else 0.0
    opener_bonus = 5.0 if sum(1 for p in top_order if p["is_opener"]) >= 2 else 0.0
    bat_strength = min(100.0, 0.50 * top_bat + 0.40 * mid_bat + fin_bonus + opener_bonus + len(lower_order) * 1.2)

    bowl_pool = [p for p in xi_players if p["role"] in ("BOWL", "AR")]
    bowl_avg = sum(p["bowl_score"] for p in bowl_pool) / max(1, len(bowl_pool)) if bowl_pool else 25.0
    has_spin = any(p["sub_role"] in ("spinner", "spin_ar") for p in xi_players)
    has_death = any(p["death_bowler"] for p in xi_players)
    has_pp = any(p["powerplay_bowler"] for p in xi_players)
    bowl_count_bonus = min(12.0, len(bowl_pool) * 2.2)
    bowl_strength = min(100.0, bowl_avg * 0.78 + bowl_count_bonus + (4.0 if has_spin else 0.0) + (4.0 if has_death else 0.0) + (3.0 if has_pp else 0.0))

    xi_ids = {p["season_player_id"] for p in xi_players}
    bench_count = len([p for p in full_squad if p["season_player_id"] not in xi_ids])
    depth_bonus = min(5.0, bench_count * 0.9)
    cap_bonus = 2.0 if lineup.get("captain_id") in xi_ids else 0.0
    wk_bonus = 3.0 if any(p["role"] == "WK" for p in xi_players) else -8.0

    overall = max(10.0, min(100.0, 0.48 * bat_strength + 0.48 * bowl_strength + depth_bonus + cap_bonus + wk_bonus))
    return {
        "bat": round(bat_strength, 2),
        "bowl": round(bowl_strength, 2),
        "overall": round(overall, 2),
        "openers": sum(1 for p in top_order if p["is_opener"]),
        "finishers": sum(1 for p in xi_players if p["is_finisher"]),
        "bowlers": len(bowl_pool),
        "spinners": sum(1 for p in xi_players if p["sub_role"] in ("spinner", "spin_ar")),
    }


def _simulate_single_match(
    home: dict,
    away: dict,
    rng: random.Random,
    stage: str = "League",
    include_scorecard: bool = False,
) -> dict:
    """Simulate a T20 match between two franchises using their selected Playing XIs."""
    pitch_bias = rng.choice(["balanced", "batting", "bowling"])
    bat_mult = 1.07 if pitch_bias == "batting" else (0.93 if pitch_bias == "bowling" else 1.0)
    bowl_mult = 1.07 if pitch_bias == "bowling" else (0.94 if pitch_bias == "batting" else 1.0)

    home_adv = 2.5  # subtle home ground advantage

    def team_innings(batting_team: dict, bowling_team: dict, is_home: bool) -> tuple[int, int]:
        bat_s = batting_team["strength"]["bat"] * bat_mult + (home_adv if is_home else 0.0)
        bowl_s = bowling_team["strength"]["bowl"] * bowl_mult
        expected_runs = 158.0 + (bat_s - bowl_s) * 0.62 + rng.gauss(0.0, 16.0)
        runs = int(max(95, min(245, round(expected_runs))))
        expected_wkts = 6.2 + (bowl_s - bat_s) * 0.05 + rng.gauss(0.0, 1.8)
        wkts = int(max(1, min(10, round(expected_wkts))))
        return runs, wkts

    r1, w1 = team_innings(home, away, True)
    r2, w2 = team_innings(away, home, False)
    if r1 == r2:
        # Super over tie-breaker
        if rng.random() < (0.5 + (home["strength"]["overall"] - away["strength"]["overall"]) * 0.004):
            r1 += 1
        else:
            r2 += 1

    winner = home if r1 > r2 else away
    loser = away if r1 > r2 else home
    margin = f"{r1 - r2} runs" if r1 > r2 else f"{max(1, 10 - w2)} wickets"

    card = None
    if include_scorecard:
        # Pick top batter & bowler from the actual Playing XIs
        def pick_top_batter(t: dict, total_r: int) -> dict:
            cands = t["xi"][:6] or t["xi"]
            star = max(cands, key=lambda p: p["bat_score"] + rng.uniform(0, 18)) if cands else None
            return {
                "name": star["full_name"] if star else "N/A",
                "runs": min(total_r, int(round(total_r * rng.uniform(0.26, 0.42)))),
                "balls": rng.randint(24, 48),
            }

        def pick_top_bowler(t: dict, total_w: int) -> dict:
            cands = [p for p in t["xi"] if p["role"] in ("BOWL", "AR")] or t["xi"]
            star = max(cands, key=lambda p: p["bowl_score"] + rng.uniform(0, 18)) if cands else None
            wk = min(max(1, total_w), rng.randint(2, 4)) if total_w > 0 else 0
            return {
                "name": star["full_name"] if star else "N/A",
                "wickets": wk,
                "runs_conceded": rng.randint(18, 36),
            }

        bat_win = pick_top_batter(winner, r1 if winner is home else r2)
        bowl_win = pick_top_bowler(winner, w2 if winner is home else w1)
        potm = bat_win["name"] if bat_win["runs"] >= 45 or bowl_win["wickets"] < 2 else bowl_win["name"]
        card = {
            "stage": stage,
            "pitch": pitch_bias,
            "home_code": home["code"],
            "away_code": away["code"],
            "home_score": f"{r1}/{w1}",
            "away_score": f"{r2}/{w2}",
            "winner_code": winner["code"],
            "margin": margin,
            "top_batter": bat_win,
            "top_bowler": bowl_win,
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
        "scorecard": card,
    }


def _run_full_tournament_once(
    team_entries: list[dict],
    rng: random.Random,
    capture_scorecards: bool = False,
) -> dict:
    """Run one complete IPL league + playoff tournament."""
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

    # Double round-robin league stage
    for i in range(len(team_entries)):
        for j in range(i + 1, len(team_entries)):
            for home, away in ((team_entries[i], team_entries[j]), (team_entries[j], team_entries[i])):
                m = _simulate_single_match(home, away, rng, stage="League", include_scorecard=capture_scorecards)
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
                else:
                    a_row["won"] += 1
                    a_row["points"] += 2
                    h_row["lost"] += 1
                if capture_scorecards and m["scorecard"] and len(scorecards) < 12:
                    scorecards.append(m["scorecard"])

    for row in table.values():
        overs_total = max(1, row["played"] * 20)
        row["nrr"] = round((row["runs_for"] - row["runs_against"]) / overs_total, 3)

    standings = sorted(table.values(), key=lambda r: (r["points"], r["nrr"], r["won"]), reverse=True)
    for idx, row in enumerate(standings, start=1):
        row["pos"] = idx
        row["playoffs"] = idx <= 4

    # IPL Playoffs (Q1, Eliminator, Q2, Final)
    playoff_cards: list[dict] = []
    if len(standings) >= 4:
        t1 = by_code[standings[0]["code"]]
        t2 = by_code[standings[1]["code"]]
        t3 = by_code[standings[2]["code"]]
        t4 = by_code[standings[3]["code"]]

        q1 = _simulate_single_match(t1, t2, rng, stage="Qualifier 1", include_scorecard=True)
        elim = _simulate_single_match(t3, t4, rng, stage="Eliminator", include_scorecard=True)
        q2 = _simulate_single_match(by_code[q1["loser_code"]], by_code[elim["winner_code"]], rng, stage="Qualifier 2", include_scorecard=True)
        final = _simulate_single_match(by_code[q1["winner_code"]], by_code[q2["winner_code"]], rng, stage="Final", include_scorecard=True)

        champion_code = final["winner_code"]
        runner_up_code = final["loser_code"]
        playoff_cards = [q1["scorecard"], elim["scorecard"], q2["scorecard"], final["scorecard"]]
    else:
        champion_code = standings[0]["code"] if standings else None
        runner_up_code = standings[1]["code"] if len(standings) > 1 else None

    return {
        "standings": standings,
        "champion_code": champion_code,
        "runner_up_code": runner_up_code,
        "playoffs": playoff_cards,
        "sample_league_scorecards": scorecards,
    }


def simulate_tournament(
    db: Session,
    room: AuctionRoom,
    num_simulations: int = 30,
    seed: Optional[str] = None,
    lock_lineups: bool = True,
) -> dict:
    """Lock/fallback lineups and run N reproducible match-level tournament simulations."""
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    rule: AuctionRule = room.season.rules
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
                "xi": xi_players,
                "lineup": lineup,
                "strength": strength,
                "auto_strength": auto_strength,
            }
        )

    if lock_lineups:
        room.lineups_locked = True

    seed_str = seed or f"TOURNAMENT:{room.room_code}:{room.season.year}:{num_simulations}"
    rng = random.Random(seed_str)

    # Featured tournament run + Monte Carlo aggregation
    featured = _run_full_tournament_once(team_entries, rng, capture_scorecards=True)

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
        }
        for t in team_entries
    }

    runs = max(1, min(100, int(num_simulations)))
    for sim_idx in range(runs):
        sim_res = featured if sim_idx == 0 else _run_full_tournament_once(team_entries, rng, capture_scorecards=False)
        if sim_res["champion_code"] in agg:
            agg[sim_res["champion_code"]]["titles"] += 1
        for row in sim_res["standings"]:
            a = agg[row["code"]]
            a["positions"].append(row["pos"])
            a["points"].append(row["points"])
            a["wins"].append(row["won"])
            a["losses"].append(row["lost"])
            if row["playoffs"]:
                a["playoffs"] += 1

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
                "win_probability": round((a["titles"] / n) * 100.0, 1),
                "playoff_probability": round((a["playoffs"] / n) * 100.0, 1),
                "expected_position": round(sum(a["positions"]) / n, 2),
                "avg_points": round(sum(a["points"]) / n, 1),
                "expected_wins": round(sum(a["wins"]) / n, 1),
                "expected_losses": round(sum(a["losses"]) / n, 1),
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
        "disclaimer": "All tournament standings, match scorecards, and win probabilities are SIMULATED projections based on submitted Playing XIs and historical stats — not actual historical IPL results.",
        "seed": seed_str,
        "simulations_count": runs,
        "season_year": room.season.year,
        "projected_champion": featured["champion_code"],
        "projected_runner_up": featured["runner_up_code"],
        "featured_standings": featured["standings"],
        "playoffs": featured["playoffs"],
        "sample_league_scorecards": featured["sample_league_scorecards"],
        "probabilities": mc_summary,
        "most_consistent_franchise": most_consistent["code"] if most_consistent else None,
        "biggest_surprise_franchise": biggest_surprise["code"] if biggest_surprise else None,
        "lineup_impact": lineup_impact,
        "actual_historical_standings": ACTUAL_SEASON_RECORDS.get(room.season.year),
    }

    room.tournament_sim_json = payload
    db.commit()
    return payload
