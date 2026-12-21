"""Historical player performance, squad balance, Best Playing XI, and auction evaluation engine.

Design principles:
- Strictly uses actual corresponding-season stats (never career or other-season stats).
- Missing statistics (stats_available=False / None) are NEVER interpreted as zero performance.
- Default weights: 65% actual player performance, 25% squad balance, 10% squad depth (configurable).
- Clearly distinguishes Best Auction Squad, Best Projected Playing XI, and Best Statistical Performance.
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionPurchase,
    AuctionResult,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    PlayerStat,
    SeasonPlayer,
)


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def score_player_performance(sp: SeasonPlayer, stat: Optional[PlayerStat]) -> dict:
    """Compute a normalized 0-100 role-aware performance score for a single season.

    Returns {"score": float | None, "rated": bool, "bat_score": float | None, "bowl_score": float | None, "note": str}.
    """
    if not stat or not stat.stats_available:
        return {
            "score": None,
            "rated": False,
            "bat_score": None,
            "bowl_score": None,
            "note": "Stats unavailable for this season (excluded from penalty; not counted as 0).",
        }

    role = sp.player.primary_role
    bat_components: list[float] = []
    bowl_components: list[float] = []

    # Batting normalization (feasible IPL season benchmarks)
    if stat.runs is not None and (stat.runs > 0 or (stat.batting_innings or 0) > 0 or role in ("BAT", "WK")):
        runs_norm = _clamp((stat.runs / 520.0) * 85.0 + min(15.0, (stat.hundreds or 0) * 6.0 + (stat.fifties or 0) * 2.5))
        bat_components.append(runs_norm)
        if stat.batting_average is not None:
            avg_norm = _clamp((stat.batting_average / 42.0) * 90.0)
            bat_components.append(avg_norm)
        if stat.strike_rate is not None:
            sr_norm = _clamp(((stat.strike_rate - 95.0) / 65.0) * 100.0)
            bat_components.append(sr_norm)

    # Bowling normalization (feasible IPL season benchmarks)
    if stat.wickets is not None and (stat.wickets > 0 or (stat.overs or 0) > 0 or role == "BOWL"):
        wkt_norm = _clamp((stat.wickets / 18.0) * 92.0)
        bowl_components.append(wkt_norm)
        if stat.economy is not None:
            econ_norm = _clamp(((10.2 - stat.economy) / 3.8) * 100.0)
            bowl_components.append(econ_norm)
        if stat.bowling_average is not None:
            bavg_norm = _clamp(((34.0 - stat.bowling_average) / 18.0) * 100.0)
            bowl_components.append(bavg_norm)

    bat_score = sum(bat_components) / len(bat_components) if bat_components else None
    bowl_score = sum(bowl_components) / len(bowl_components) if bowl_components else None

    if bat_score is None and bowl_score is None:
        return {
            "score": None,
            "rated": False,
            "bat_score": None,
            "bowl_score": None,
            "note": "Insufficient verified stat fields to compute performance score.",
        }

    # Combine fairly by role
    if role == "BOWL":
        if bowl_score is not None:
            final = bowl_score if bat_score is None else (0.90 * bowl_score + 0.10 * bat_score)
        else:
            final = bat_score
    elif role == "AR":
        if bat_score is not None and bowl_score is not None:
            final = 0.52 * bat_score + 0.48 * bowl_score
        else:
            final = (bat_score if bat_score is not None else bowl_score) * 0.95
    else:  # BAT or WK
        if bat_score is not None:
            final = bat_score if bowl_score is None else (0.92 * bat_score + 0.08 * bowl_score)
        else:
            final = bowl_score

    # Slight fielding / consistency bonus when verified
    if stat.catches is not None:
        final += min(3.0, stat.catches * 0.35)
    if stat.stumpings is not None:
        final += min(2.5, stat.stumpings * 0.7)

    return {
        "score": round(_clamp(final), 2),
        "rated": True,
        "bat_score": round(bat_score, 2) if bat_score is not None else None,
        "bowl_score": round(bowl_score, 2) if bowl_score is not None else None,
        "note": "Scored strictly from verified season stats.",
    }


def analyze_squad_weaknesses(items: list[dict], rule: AuctionRule) -> list[str]:
    weaknesses: list[str] = []
    if not items:
        return ["Empty squad — no players acquired."]

    openers = sum(1 for x in items if x["is_opener"])
    middle = sum(1 for x in items if x["role"] in ("BAT", "WK") and not x["is_opener"])
    wks = sum(1 for x in items if x["role"] == "WK")
    finishers = sum(1 for x in items if x["is_finisher"])
    ars = sum(1 for x in items if x["role"] == "AR")
    bowlers = sum(1 for x in items if x["role"] == "BOWL")
    pp_bowlers = sum(1 for x in items if x["powerplay_bowler"])
    death_bowlers = sum(1 for x in items if x["death_bowler"])
    spinners = sum(1 for x in items if x["sub_role"] in ("spinner", "spin_ar"))
    overseas = sum(1 for x in items if x["is_overseas"])

    if openers < 2:
        weaknesses.append("Insufficient opening batters (fewer than 2).")
    if middle < 1:
        weaknesses.append("Lack of middle-order batting depth.")
    if wks < 1:
        weaknesses.append("Missing specialist wicketkeeper.")
    if finishers < 1:
        weaknesses.append("Lack of dedicated finishing ability.")
    if bowlers + ars < 5:
        weaknesses.append("Insufficient bowling options (need at least 5 bowlers/all-rounders).")
    if pp_bowlers < 1:
        weaknesses.append("Lack of powerplay bowling specialist.")
    if death_bowlers < 1:
        weaknesses.append("Lack of death-over specialist.")
    if spinners < 1:
        weaknesses.append("No front-line spinner or spin all-rounder.")
    if ars < 1:
        weaknesses.append("Insufficient all-rounders for balance.")
    if overseas > rule.max_overseas_in_squad:
        weaknesses.append(f"Too many overseas players ({overseas}/{rule.max_overseas_in_squad}).")

    return weaknesses


def compute_balance_score(items: list[dict], rule: AuctionRule) -> tuple[float, dict]:
    if not items:
        return 0.0, {}

    openers = sum(1 for x in items if x["is_opener"])
    middle = sum(1 for x in items if x["role"] in ("BAT", "WK") and not x["is_opener"])
    finishers = sum(1 for x in items if x["is_finisher"])
    wks = sum(1 for x in items if x["role"] == "WK")
    pp_bowl = sum(1 for x in items if x["powerplay_bowler"])
    death_bowl = sum(1 for x in items if x["death_bowler"])
    spinners = sum(1 for x in items if x["sub_role"] in ("spinner", "spin_ar"))
    bowlers = sum(1 for x in items if x["role"] == "BOWL")
    ars = sum(1 for x in items if x["role"] == "AR")
    overseas = sum(1 for x in items if x["is_overseas"])

    breakdown = {
        "opening_combination": 100.0 if openers >= 2 else (65.0 if openers == 1 else 0.0),
        "middle_order": 100.0 if middle >= 2 else (65.0 if middle == 1 else 0.0),
        "finishing_ability": 100.0 if finishers >= 2 else (80.0 if finishers == 1 else 0.0),
        "wicketkeeping": 100.0 if wks >= 1 else 0.0,
        "powerplay_bowling": 100.0 if pp_bowl >= 2 else (80.0 if pp_bowl == 1 else 0.0),
        "middle_over_spin": 100.0 if spinners >= 2 else (80.0 if spinners == 1 else 0.0),
        "death_over_bowling": 100.0 if death_bowl >= 2 else (80.0 if death_bowl == 1 else 0.0),
        "all_rounders": 100.0 if ars >= 2 else (75.0 if ars == 1 else 0.0),
        "bowling_volume": _clamp(((bowlers + ars) / 5.0) * 100.0),
        "overseas_balance": 100.0 if overseas <= rule.max_overseas_in_squad else max(0.0, 100.0 - (overseas - rule.max_overseas_in_squad) * 25.0),
    }
    score = sum(breakdown.values()) / len(breakdown)
    return round(_clamp(score), 2), {k: round(v, 1) for k, v in breakdown.items()}


def select_best_playing_xi(
    items: list[dict],
    rule: AuctionRule,
) -> tuple[list[dict], Optional[dict]]:
    """Select the strongest legal Playing XI respecting max_overseas_in_xi.
    Also recommends an Impact Substitute where historically enabled (2023+).
    """
    max_os = rule.max_overseas_in_xi
    # Sort by performance score (rated players ranked ahead; unrated get neutral 50 tiebreak for XI ordering only)
    ranked = sorted(
        items,
        key=lambda x: (x["perf_score"] if x["perf_score"] is not None else 45.0, x["price"]),
        reverse=True,
    )

    selected: list[dict] = []
    selected_ids: set[int] = set()
    os_count = 0

    def try_add(player_item: dict) -> bool:
        nonlocal os_count
        if player_item["season_player_id"] in selected_ids:
            return False
        if len(selected) >= 11:
            return False
        if player_item["is_overseas"] and os_count >= max_os:
            return False
        selected.append(player_item)
        selected_ids.add(player_item["season_player_id"])
        if player_item["is_overseas"]:
            os_count += 1
        return True

    # Ensure role skeleton first: 1 WK, 2 openers/BAT, 1 AR, 3 BOWL
    for p in ranked:
        if p["role"] == "WK":
            if try_add(p):
                break
    for p in ranked:
        if p["is_opener"]:
            try_add(p)
            if sum(1 for x in selected if x["is_opener"]) >= 2:
                break
    for p in ranked:
        if p["role"] == "AR":
            if try_add(p):
                break
    for p in ranked:
        if p["role"] == "BOWL":
            try_add(p)
            if sum(1 for x in selected if x["role"] == "BOWL") >= 3:
                break
    # Fill remaining spots up to 11 with best available legal players
    for p in ranked:
        try_add(p)
        if len(selected) >= 11:
            break

    # Batting order heuristic
    def order_key(p: dict) -> int:
        if p["is_opener"]:
            return 1
        if p["role"] == "BAT":
            return 2
        if p["role"] == "WK" and not p["is_finisher"]:
            return 3
        if p["is_finisher"] and p["role"] in ("WK", "BAT"):
            return 4
        if p["role"] == "AR":
            return 5
        return 6

    selected_ordered = sorted(selected, key=lambda x: (order_key(x), -(x["perf_score"] or 0)))

    impact_sub: Optional[dict] = None
    if rule.impact_player_enabled:
        bench = [p for p in ranked if p["season_player_id"] not in selected_ids]
        for b in bench:
            if not b["is_overseas"] or os_count < max_os:
                impact_sub = b
                break

    return selected_ordered, impact_sub


def compute_depth_score(items: list[dict], xi: list[dict], effective_min_squad: int = 15) -> float:
    if not items:
        return 0.0
    xi_ids = {x["season_player_id"] for x in xi}
    bench = [x for x in items if x["season_player_id"] not in xi_ids]
    if not bench:
        return round(_clamp(len(items) * 2.5, 0.0, 25.0), 2)

    target_bench = max(4, effective_min_squad - 11)
    bench_size_score = min(35.0, (len(bench) / target_bench) * 35.0)
    bench_wk = 12.0 if any(x["role"] == "WK" for x in bench) else 0.0
    bench_bat = min(14.0, sum(7.0 for x in bench if x["role"] == "BAT"))
    bench_bowl = min(14.0, sum(7.0 for x in bench if x["role"] == "BOWL"))
    bench_ar = min(10.0, sum(5.0 for x in bench if x["role"] == "AR"))
    rated_bench = [x["perf_score"] for x in bench if x["perf_score"] is not None]
    bench_quality = (sum(rated_bench) / len(rated_bench)) * 0.15 if rated_bench else 8.0
    return round(_clamp(bench_size_score + bench_wk + bench_bat + bench_bowl + bench_ar + bench_quality), 2)


def evaluate_room(db: Session, room: AuctionRoom, weights: Optional[dict] = None) -> dict:
    """Evaluate all franchises in a completed (or active) room and persist AuctionResults."""
    rule: AuctionRule = room.season.rules
    w = weights or room.weights_json or {"performance": 0.50, "balance": 0.30, "depth": 0.20}
    w_perf = float(w.get("performance", 0.50))
    w_bal = float(w.get("balance", 0.30))
    w_dep = float(w.get("depth", 0.20))
    w_sum = w_perf + w_bal + w_dep
    if w_sum <= 0:
        w_perf, w_bal, w_dep, w_sum = 0.50, 0.30, 0.20, 1.0
    w_perf, w_bal, w_dep = w_perf / w_sum, w_bal / w_sum, w_dep / w_sum

    teams = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all()
    all_purchases = db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()

    purchases_by_team: dict[int, list[AuctionPurchase]] = {t.id: [] for t in teams}
    for pur in all_purchases:
        purchases_by_team.setdefault(pur.auction_team_id, []).append(pur)

    evaluated_teams: list[dict] = []
    all_player_evals: list[dict] = []

    for team in teams:
        items: list[dict] = []
        total_spent = 0.0
        for pur in purchases_by_team.get(team.id, []):
            sp = pur.season_player
            pl = pur.player
            stat = sp.stats
            perf = score_player_performance(sp, stat)
            total_spent += pur.price
            item = {
                "purchase_id": pur.id,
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
                "team_code": team.historical_code,
                "team_name": team.historical_name,
                "perf_score": perf["score"],
                "rated": perf["rated"],
                "bat_score": perf["bat_score"],
                "bowl_score": perf["bowl_score"],
                "stat_note": perf["note"],
                "stats": {
                    "matches": stat.matches if stat else None,
                    "runs": stat.runs if stat else None,
                    "batting_average": stat.batting_average if stat else None,
                    "strike_rate": stat.strike_rate if stat else None,
                    "wickets": stat.wickets if stat else None,
                    "economy": stat.economy if stat else None,
                    "bowling_average": stat.bowling_average if stat else None,
                    "best_bowling": stat.best_bowling if stat else None,
                    "stats_available": bool(stat and stat.stats_available),
                },
            }
            items.append(item)
            all_player_evals.append(item)

        xi, impact_sub = select_best_playing_xi(items, rule)
        xi_rated = [x["perf_score"] for x in xi if x["perf_score"] is not None]
        # Score based on best XI quality scaled by XI completeness (so tiny squads can't beat full 11s)
        if xi_rated:
            xi_completeness = min(1.0, len(xi) / 11.0)
            avg_xi = sum(xi_rated) / len(xi_rated)
            perf_score = round(avg_xi * (0.35 + 0.65 * xi_completeness), 2)
        else:
            perf_score = 0.0

        balance_score, balance_breakdown = compute_balance_score(items, rule)
        depth_score = compute_depth_score(items, xi, room.effective_min_squad)
        weaknesses = analyze_squad_weaknesses(items, rule)

        total_score = round(w_perf * perf_score + w_bal * balance_score + w_dep * depth_score, 2)

        evaluated_teams.append(
            {
                "auction_team_id": team.id,
                "team_id": team.team_id,
                "code": team.historical_code,
                "name": team.historical_name,
                "primary_color": team.team.primary_color,
                "secondary_color": team.team.secondary_color,
                "is_ai": team.is_ai,
                "ai_personality": team.ai_personality,
                "total_score": total_score,
                "performance_score": perf_score,
                "balance_score": balance_score,
                "depth_score": depth_score,
                "total_spent": round(total_spent, 2),
                "remaining_purse": round(team.remaining_purse, 2),
                "squad_size": len(items),
                "rated_players_count": len([x for x in items if x["rated"]]),
                "playing_xi": xi,
                "impact_sub": impact_sub,
                "squad": items,
                "balance_breakdown": balance_breakdown,
                "weaknesses": weaknesses,
                "overseas_in_xi": sum(1 for x in xi if x["is_overseas"]),
                "overseas_in_squad": sum(1 for x in items if x["is_overseas"]),
                "bowling_options_in_xi": sum(1 for x in xi if x["role"] in ("BOWL", "AR")),
            }
        )

    evaluated_teams.sort(key=lambda t: (t["total_score"], t["performance_score"], -t["total_spent"]), reverse=True)
    for idx, t in enumerate(evaluated_teams, start=1):
        t["rank"] = idx
        t["is_champion"] = idx == 1

    # Awards
    best_batter = max(
        (p for p in all_player_evals if p["role"] in ("BAT", "WK") and p["perf_score"] is not None),
        key=lambda p: (p["bat_score"] or p["perf_score"] or 0, p["stats"]["runs"] or 0),
        default=None,
    )
    best_bowler = max(
        (p for p in all_player_evals if p["role"] == "BOWL" and p["perf_score"] is not None),
        key=lambda p: (p["bowl_score"] or p["perf_score"] or 0, p["stats"]["wickets"] or 0),
        default=None,
    )
    best_ar = max(
        (p for p in all_player_evals if p["role"] == "AR" and p["perf_score"] is not None),
        key=lambda p: p["perf_score"] or 0,
        default=None,
    )
    most_expensive = max(all_player_evals, key=lambda p: p["price"], default=None)
    best_value = max(
        (p for p in all_player_evals if p["perf_score"] is not None and p["price"] > 0),
        key=lambda p: p["perf_score"] / (p["price"] ** 0.55),
        default=None,
    )
    biggest_mistake = min(
        (p for p in all_player_evals if p["perf_score"] is not None and p["price"] > 0 and p["acquisition_type"] != "retained"),
        key=lambda p: p["perf_score"] / max(1.0, p["price"] / 100.0),
        default=None,
    )
    best_ai = max((t for t in evaluated_teams if t["is_ai"]), key=lambda t: t["total_score"], default=None)
    best_xi_team = max(evaluated_teams, key=lambda t: t["performance_score"], default=None)
    best_stats_team = max(
        evaluated_teams,
        key=lambda t: (
            sum(p["perf_score"] for p in t["squad"] if p["perf_score"] is not None)
            / max(1, t["rated_players_count"])
        ),
        default=None,
    )

    awards = {
        "best_batter": best_batter,
        "best_bowler": best_bowler,
        "best_all_rounder": best_ar,
        "most_expensive": most_expensive,
        "best_value": best_value,
        "biggest_mistake": biggest_mistake,
        "best_ai_strategy": (
            {
                "team_code": best_ai["code"],
                "team_name": best_ai["name"],
                "ai_personality": best_ai["ai_personality"],
                "total_score": best_ai["total_score"],
            }
            if best_ai
            else None
        ),
    }

    distinctions = {
        "best_auction_squad": evaluated_teams[0]["code"] if evaluated_teams else None,
        "best_auction_squad_name": evaluated_teams[0]["name"] if evaluated_teams else None,
        "best_projected_xi": best_xi_team["code"] if best_xi_team else None,
        "best_projected_xi_name": best_xi_team["name"] if best_xi_team else None,
        "best_historical_stats": best_stats_team["code"] if best_stats_team else None,
        "best_historical_stats_name": best_stats_team["name"] if best_stats_team else None,
        "disclaimer": (
            "Simulated auction rankings evaluate your drafted squads using actual corresponding-season "
            "statistics and balance criteria. The simulated champion is NOT claimed to have won the real historical IPL tournament."
        ),
    }

    # Persist AuctionResult rows
    db.query(AuctionResult).filter(AuctionResult.room_id == room.id).delete()
    for t in evaluated_teams:
        db.add(
            AuctionResult(
                room_id=room.id,
                auction_team_id=t["auction_team_id"],
                rank=t["rank"],
                total_score=t["total_score"],
                performance_score=t["performance_score"],
                balance_score=t["balance_score"],
                depth_score=t["depth_score"],
                total_spent=t["total_spent"],
                remaining_purse=t["remaining_purse"],
                squad_size=t["squad_size"],
                playing_xi_json=t["playing_xi"],
                impact_sub_json=t["impact_sub"],
                analysis_json={
                    "balance_breakdown": t["balance_breakdown"],
                    "weaknesses": t["weaknesses"],
                    "squad": t["squad"],
                    "rated_players_count": t["rated_players_count"],
                    "overseas_in_xi": t["overseas_in_xi"],
                    "overseas_in_squad": t["overseas_in_squad"],
                    "bowling_options_in_xi": t["bowling_options_in_xi"],
                },
                is_champion=t["is_champion"],
            )
        )
    db.commit()

    return {
        "room_code": room.room_code,
        "season_year": room.season.year,
        "season_name": room.season.name,
        "currency": rule.currency,
        "weights": {"performance": round(w_perf, 2), "balance": round(w_bal, 2), "depth": round(w_dep, 2)},
        "champion": evaluated_teams[0] if evaluated_teams else None,
        "rankings": evaluated_teams,
        "awards": awards,
        "distinctions": distinctions,
    }
