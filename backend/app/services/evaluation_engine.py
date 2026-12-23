"""Historical player performance, multi-factor squad evaluation, scenario simulation,
and comprehensive IPL season report engine.

Design principles:
- Strictly uses actual corresponding-season stats (never career or other-season stats).
- Missing statistics (stats_available=False / None) are NEVER interpreted as zero performance.
- Sample-size reliability: low-appearance players (e.g. 1 match) are damped so they never
  outrank consistent full-season performers.
- Distinguishes retained core from auction/RTM purchases and scores auction efficiency
  (value for money + gap filling) so retained superstars never auto-win the auction.
- Generates controlled, reproducible scenario simulations with a recorded random seed,
  and clearly separates actual historical IPL records from simulated projections.
"""

from __future__ import annotations

import random
from typing import Optional

from sqlalchemy.orm import Session

from app.data.players_2018 import ACTUAL_SEASON_2018
from app.db.models import (
    AuctionPurchase,
    AuctionResult,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    PlayerStat,
    Season,
    SeasonPlayer,
)

ACTUAL_SEASON_RECORDS = {
    2018: ACTUAL_SEASON_2018,
}


def _clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, value))


def score_player_performance(sp: SeasonPlayer, stat: Optional[PlayerStat]) -> dict:
    """Compute a normalized 0-100 role-aware, appearance-weighted performance score with 4-tier rating status."""
    if not stat or not stat.stats_available:
        # Player-neutral baseline when no match stats exist (zero base-price or fame bias)
        return {
            "score": 40.0,
            "rated": False,
            "rating_status": "estimated",
            "confidence": 0.25,
            "bat_score": None,
            "bowl_score": None,
            "reliability": 0.25,
            "note": "No match stats for this season; neutral baseline applied (25% confidence; no reputation/base-price bias).",
        }

    role = sp.player.primary_role
    matches = stat.matches or 0
    # Appearance reliability: 1 match -> ~0.50, 5 matches -> ~0.73, 10+ matches -> 1.00
    reliability = 0.45 + 0.55 * min(1.0, matches / 10.0) if matches > 0 else 0.45

    bat_components: list[float] = []
    bowl_components: list[float] = []

    # Batting normalization (runs, average, strike rate, boundaries, consistency)
    if stat.runs is not None and (stat.runs > 0 or (stat.batting_innings or 0) > 0 or role in ("BAT", "WK")):
        boundary_runs = ((stat.fours or 0) * 4) + ((stat.sixes or 0) * 6)
        boundary_pct = round((boundary_runs / max(1, stat.runs)) * 100.0, 1) if stat.runs > 0 and (stat.fours is not None or stat.sixes is not None) else None
        boundary_bonus = min(10.0, ((stat.fours or 0) * 0.15) + ((stat.sixes or 0) * 0.35))
        milestone_bonus = min(12.0, (stat.hundreds or 0) * 6.0 + (stat.fifties or 0) * 2.5)
        runs_norm = _clamp((stat.runs / 520.0) * 80.0 + milestone_bonus + boundary_bonus * 0.5)
        bat_components.append(runs_norm)
        if stat.batting_average is not None:
            bat_components.append(_clamp((stat.batting_average / 42.0) * 90.0))
        if stat.strike_rate is not None:
            bat_components.append(_clamp(((stat.strike_rate - 95.0) / 65.0) * 100.0))
    else:
        boundary_pct = None

    # Bowling normalization (wickets, economy, bowling average, bowling strike rate, dots)
    if stat.wickets is not None and (stat.wickets > 0 or (stat.overs or 0) > 0 or role == "BOWL"):
        dot_bonus = min(6.0, (stat.dot_balls or 0) * 0.05)
        dot_ball_pct = round(((stat.dot_balls or 0) / max(1.0, (stat.overs or 0) * 6.0)) * 100.0, 1) if stat.dot_balls is not None and (stat.overs or 0) > 0 else None
        wkt_norm = _clamp((stat.wickets / 18.0) * 88.0 + dot_bonus)
        bowl_components.append(wkt_norm)
        if stat.economy is not None:
            bowl_components.append(_clamp(((10.2 - stat.economy) / 3.8) * 100.0))
        if stat.bowling_average is not None:
            bowl_components.append(_clamp(((34.0 - stat.bowling_average) / 18.0) * 100.0))
        if stat.bowling_strike_rate is not None:
            bowl_components.append(_clamp(((26.0 - stat.bowling_strike_rate) / 14.0) * 100.0))
    else:
        dot_ball_pct = None

    bat_score = sum(bat_components) / len(bat_components) if bat_components else None
    bowl_score = sum(bowl_components) / len(bowl_components) if bowl_components else None

    if bat_score is None and bowl_score is None:
        return {
            "score": None,
            "rated": False,
            "rating_status": "insufficient_data",
            "confidence": 0.0,
            "bat_score": None,
            "bowl_score": None,
            "reliability": round(reliability, 2),
            "note": "Insufficient verified stat fields to compute performance score.",
        }

    if role == "BOWL":
        if bowl_score is not None and bat_score is not None:
            final = 0.90 * bowl_score + 0.10 * bat_score
        else:
            final = bowl_score if bowl_score is not None else bat_score
    elif role == "AR":
        if bat_score is not None and bowl_score is not None:
            final = 0.52 * bat_score + 0.48 * bowl_score
        else:
            final = (bat_score if bat_score is not None else bowl_score) * 0.92
    else:  # BAT or WK
        if bat_score is not None and bowl_score is not None:
            final = 0.92 * bat_score + 0.08 * bowl_score
        else:
            final = bat_score if bat_score is not None else bowl_score

    # Fielding / WK contributions
    if stat.catches is not None:
        final += min(3.0, stat.catches * 0.35)
    if stat.stumpings is not None:
        final += min(2.5, stat.stumpings * 0.7)

    # Apply sample-size reliability so 1-match cameos don't outrank full-season performers
    reliable_final = final * reliability
    rating_status = "rated" if matches >= 3 else "partially_rated"
    score_val = round(_clamp(reliable_final), 2)
    conf_pct = round(reliability * 100.0, 1)

    reasons: list[str] = [f"{role} role evaluation across {matches} match(es) ({conf_pct}% confidence)"]
    if stat.runs is not None and stat.runs > 0:
        reasons.append(f"{stat.runs} runs @ SR {stat.strike_rate or 'N/A'}")
    if stat.wickets is not None and stat.wickets > 0:
        reasons.append(f"{stat.wickets} wkts @ Econ {stat.economy or 'N/A'}")
    if role == "WK" and (stat.catches or stat.stumpings):
        reasons.append(f"{(stat.catches or 0) + (stat.stumpings or 0)} WK dismissals")

    return {
        "score": score_val,
        "season_rating": score_val,
        "role_rating": score_val,
        "rated": True,
        "rating_status": rating_status,
        "confidence": round(reliability, 2),
        "confidence_pct": conf_pct,
        "bat_score": round(_clamp(bat_score * reliability), 2) if bat_score is not None else None,
        "bowl_score": round(_clamp(bowl_score * reliability), 2) if bowl_score is not None else None,
        "boundary_pct": boundary_pct,
        "dot_ball_pct": dot_ball_pct,
        "reliability": round(reliability, 2),
        "note": f"{'Rated' if rating_status == 'rated' else 'Partially rated'} from verified season stats ({matches} matches, {round(reliability * 100)}% confidence).",
        "explanation": "; ".join(reasons),
    }


def compute_career_rating_up_to_season(
    db: Session,
    player_id: int,
    before_season_year: int,
) -> dict:
    """Compute IPL career rating strictly from seasons BEFORE `before_season_year` (zero future-data leakage)."""
    prior_rows = (
        db.query(PlayerStat, SeasonPlayer, Season)
        .join(SeasonPlayer, PlayerStat.season_player_id == SeasonPlayer.id)
        .join(Season, PlayerStat.season_id == Season.id)
        .filter(
            PlayerStat.player_id == player_id,
            PlayerStat.stats_available == True,  # noqa: E712
            Season.year < before_season_year,
        )
        .order_by(Season.year.asc())
        .all()
    )
    if not prior_rows:
        return {
            "career_rating": None,
            "prior_seasons_count": 0,
            "prior_matches": 0,
            "confidence_pct": 0.0,
            "status": "unavailable",
            "note": f"No verified IPL stats recorded prior to {before_season_year}.",
        }

    weighted_scores: list[tuple[float, int]] = []
    total_matches = 0
    for st, sp, s in prior_rows:
        res = score_player_performance(sp, st)
        if res.get("score") is not None:
            m = max(1, st.matches or 1)
            weighted_scores.append((float(res["score"]), m))
            total_matches += m

    if not weighted_scores:
        return {
            "career_rating": None,
            "prior_seasons_count": len(prior_rows),
            "prior_matches": total_matches,
            "confidence_pct": 0.0,
            "status": "insufficient_data",
            "note": f"Prior seasons found before {before_season_year}, but insufficient stat fields.",
        }

    tot_w = sum(w for _, w in weighted_scores) or 1
    avg_score = sum(sc * w for sc, w in weighted_scores) / tot_w
    conf = round(min(100.0, 40.0 + min(60.0, total_matches * 1.5)), 1)
    return {
        "career_rating": round(avg_score, 2),
        "prior_seasons_count": len(prior_rows),
        "prior_matches": total_matches,
        "confidence_pct": conf,
        "status": "verified",
        "note": f"Computed strictly from {len(prior_rows)} IPL season(s) prior to {before_season_year} ({total_matches} matches).",
    }


def analyze_squad_strengths_and_weaknesses(items: list[dict], rule: AuctionRule, effective_min_squad: int) -> tuple[list[str], list[str]]:
    strengths: list[str] = []
    weaknesses: list[str] = []
    if not items:
        return [], ["Empty squad — no players acquired."]

    openers = sum(1 for x in items if x["is_opener"] or x["role"] in ("BAT", "WK"))
    true_openers = sum(1 for x in items if x["is_opener"])
    middle = sum(1 for x in items if x["role"] in ("BAT", "WK") and not x["is_opener"])
    wks = sum(1 for x in items if x["role"] == "WK")
    finishers = sum(1 for x in items if x["is_finisher"])
    ars = sum(1 for x in items if x["role"] == "AR")
    bowlers = sum(1 for x in items if x["role"] == "BOWL")
    pp_bowlers = sum(1 for x in items if x["powerplay_bowler"])
    death_bowlers = sum(1 for x in items if x["death_bowler"])
    spinners = sum(1 for x in items if x["sub_role"] in ("spinner", "spin_ar"))
    overseas = sum(1 for x in items if x["is_overseas"])

    if len(items) >= effective_min_squad:
        strengths.append(f"Full squad depth ({len(items)}/{effective_min_squad} minimum met).")
    else:
        weaknesses.append(f"Under minimum squad size ({len(items)}/{effective_min_squad} players).")

    if true_openers >= 2 or openers >= 4:
        strengths.append("Solid top-order / opening batting options.")
    else:
        weaknesses.append("Insufficient opening batters.")

    if middle >= 2:
        strengths.append("Reliable middle-order batting core.")
    elif middle < 1:
        weaknesses.append("Lack of middle-order batting depth.")

    if wks >= 2:
        strengths.append("Multiple wicketkeeping options.")
    elif wks < 1:
        weaknesses.append("Missing specialist wicketkeeper.")

    if finishers >= 1:
        strengths.append("Dedicated finishing firepower in the lower-middle order.")
    else:
        weaknesses.append("Lack of dedicated finishing ability.")

    if bowlers + ars >= 6:
        strengths.append(f"Deep bowling attack ({bowlers + ars} bowling options).")
    elif bowlers + ars < 5:
        weaknesses.append("Insufficient bowling options (need at least 5 bowlers/all-rounders).")

    if pp_bowlers >= 1 and death_bowlers >= 1:
        strengths.append("Covers both powerplay and death-over bowling phases.")
    else:
        if pp_bowlers < 1:
            weaknesses.append("Lack of powerplay bowling specialist.")
        if death_bowlers < 1:
            weaknesses.append("Lack of death-over specialist.")

    if spinners >= 1:
        strengths.append("Front-line spin option available.")
    else:
        weaknesses.append("No front-line spinner or spin all-rounder.")

    if ars >= 2:
        strengths.append("Strong all-rounder balance.")
    elif ars < 1:
        weaknesses.append("Insufficient all-rounders for XI flexibility.")

    if overseas > rule.max_overseas_in_squad:
        weaknesses.append(f"Too many overseas players ({overseas}/{rule.max_overseas_in_squad}).")

    return strengths, weaknesses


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
    excluded_ids: Optional[set[int]] = None,
) -> tuple[list[dict], Optional[dict]]:
    """Select the strongest legal Playing XI respecting max_overseas_in_xi."""
    max_os = rule.max_overseas_in_xi
    pool = [x for x in items if not excluded_ids or x["season_player_id"] not in excluded_ids]
    ranked = sorted(
        pool,
        key=lambda x: (x["perf_score"] if x["perf_score"] is not None else 40.0, x["price"]),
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
        if p["role"] == "BOWL":
            try_add(p)
            if sum(1 for x in selected if x["role"] == "BOWL") >= 3:
                break
    for p in ranked:
        try_add(p)
        if len(selected) >= 11:
            break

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


def compute_auction_efficiency(items: list[dict], currency: str) -> tuple[float, float, list[str]]:
    """Evaluate ONLY auction/RTM acquisitions (excluding retained/draft players)
    on value-for-money and how well they filled gaps left by retained players.
    Returns (auction_efficiency_score, retained_core_score, gaps_filled).
    """
    retained = [x for x in items if x["acquisition_type"] in ("retained", "draft")]
    bought = [x for x in items if x["acquisition_type"] not in ("retained", "draft")]

    ret_rated = [x["perf_score"] for x in retained if x["perf_score"] is not None]
    retained_core_score = round(sum(ret_rated) / len(ret_rated), 2) if ret_rated else 0.0

    if not bought:
        return 0.0, retained_core_score, []

    # Value-for-money of auction/RTM purchases
    unit = 100.0 if currency == "INR" else 1000.0  # 1 Cr or $1M
    val_scores: list[float] = []
    for p in bought:
        if p["perf_score"] is None:
            continue
        price_units = max(0.3, p["price"] / unit)
        # Expected perf per price unit: ~15 perf per Cr is solid value
        roi = _clamp((p["perf_score"] / (price_units ** 0.55)) * 1.15)
        val_scores.append(roi)

    roi_avg = sum(val_scores) / len(val_scores) if val_scores else 42.0

    # Gap-filling: roles missing in retained core that were filled via auction/RTM
    ret_roles = {x["role"] for x in retained}
    bought_roles = {x["role"] for x in bought}
    gaps_filled: list[str] = []
    for role, label in [("WK", "Wicketkeeper"), ("BOWL", "Specialist Bowler"), ("AR", "All-Rounder"), ("BAT", "Top/Middle Batter")]:
        if role not in ret_roles and role in bought_roles:
            gaps_filled.append(label)

    if not any(x["is_opener"] for x in retained) and any(x["is_opener"] for x in bought):
        gaps_filled.append("Opener")
    if not any(x["death_bowler"] for x in retained) and any(x["death_bowler"] for x in bought):
        gaps_filled.append("Death Bowler")
    if not any(x["powerplay_bowler"] for x in retained) and any(x["powerplay_bowler"] for x in bought):
        gaps_filled.append("Powerplay Bowler")

    gap_bonus = min(25.0, len(gaps_filled) * 5.0)
    volume_bonus = min(15.0, len(bought) * 1.1)
    efficiency = _clamp(roi_avg * 0.65 + gap_bonus + volume_bonus)
    return round(efficiency, 2), retained_core_score, gaps_filled


def _run_scenario_simulations(
    evaluated_teams: list[dict],
    rule: AuctionRule,
    seed_str: str,
) -> dict:
    """Run controlled, reproducible multi-scenario simulations without altering historical stats."""
    rng = random.Random(seed_str)
    baseline_ranks = {t["code"]: t["rank"] for t in evaluated_teams}

    scenarios_spec = [
        ("average", "Average / Historical Baseline", "Players perform near their verified historical season output."),
        ("best_case", "Best-Case Potential", "Key performers hit peak form while role players contribute efficiently."),
        ("injury_availability", "Injury & Availability Shock", "1–2 key players per franchise miss games; bench depth steps up."),
        ("poor_form", "Poor-Form / Slump", "Top stars underperform; balanced squads with multi-contributor depth thrive."),
        ("balanced_squad", "Balanced-Squad Synergy", "Role coverage, phase specialists, and overseas balance dominate."),
        ("bowling_dominant", "Bowling-Dominant Conditions", "Bowling attack, powerplay/death specialists, and economy carry extra weight."),
        ("batting_dominant", "Batting-Dominant Conditions", "Batting depth, strike rates, openers, and finishers drive outcomes."),
    ]

    scenarios_out: list[dict] = []
    for scen_id, scen_name, scen_desc in scenarios_spec:
        rows: list[dict] = []
        for t in evaluated_teams:
            xi = t["playing_xi"]
            items = t["squad"]
            if scen_id == "average":
                score = t["total_score"]
            elif scen_id == "best_case":
                peak_bonus = rng.uniform(4.0, 10.0) + (t["batting_score"] * 0.04)
                score = round(_clamp(t["total_score"] + peak_bonus), 2)
            elif scen_id == "injury_availability":
                # Randomly sideline up to 2 top-rated players and re-select XI
                rated_sorted = sorted([x for x in items if x["perf_score"] is not None], key=lambda x: x["perf_score"], reverse=True)
                drop_count = min(2, max(0, len(rated_sorted) - 1))
                injured = set()
                if drop_count > 0:
                    for cand in rng.sample(rated_sorted[: min(5, len(rated_sorted))], drop_count):
                        injured.add(cand["season_player_id"])
                alt_xi, _ = select_best_playing_xi(items, rule, excluded_ids=injured)
                alt_rated = [x["perf_score"] for x in alt_xi if x["perf_score"] is not None]
                alt_perf = (sum(alt_rated) / len(alt_rated)) * (0.35 + 0.65 * min(1.0, len(alt_xi) / 11.0)) if alt_rated else 0.0
                score = round(_clamp(0.45 * alt_perf + 0.25 * t["balance_score"] + 0.30 * t["depth_score"]), 2)
            elif scen_id == "poor_form":
                slump = rng.uniform(5.0, 12.0)
                score = round(_clamp(0.35 * max(0.0, t["performance_score"] - slump) + 0.35 * t["balance_score"] + 0.30 * t["depth_score"]), 2)
            elif scen_id == "balanced_squad":
                score = round(_clamp(0.30 * t["performance_score"] + 0.50 * t["balance_score"] + 0.20 * t["depth_score"]), 2)
            elif scen_id == "bowling_dominant":
                score = round(_clamp(0.30 * t["performance_score"] + 0.45 * t["bowling_score"] + 0.25 * t["balance_score"]), 2)
            else:  # batting_dominant
                score = round(_clamp(0.30 * t["performance_score"] + 0.45 * t["batting_score"] + 0.25 * t["balance_score"]), 2)

            rows.append({"code": t["code"], "name": t["name"], "primary_color": t["primary_color"], "score": score})

        rows.sort(key=lambda r: r["score"], reverse=True)
        for idx, r in enumerate(rows, start=1):
            r["rank"] = idx
            r["delta_vs_baseline"] = baseline_ranks.get(r["code"], idx) - idx

        scenarios_out.append(
            {
                "id": scen_id,
                "name": scen_name,
                "description": scen_desc,
                "is_simulated": True,
                "projected_winner": rows[0]["code"] if rows else None,
                "rankings": rows,
            }
        )

    return {"seed": seed_str, "scenarios": scenarios_out}


def _build_team_season_report(
    team_eval: dict,
    all_pool_players: list[dict],
    season_year: int,
    rule: AuctionRule,
) -> dict:
    items = team_eval["squad"]
    xi = team_eval["playing_xi"]
    xi_ids = {x["season_player_id"] for x in xi}

    retained = [x for x in items if x["acquisition_type"] in ("retained", "draft")]
    normal_buys = [x for x in items if x["acquisition_type"] == "auction"]
    rtm_buys = [x for x in items if x["acquisition_type"] == "rtm"]
    auction_and_rtm = normal_buys + rtm_buys

    roles = {"BAT": 0, "BOWL": 0, "AR": 0, "WK": 0}
    for x in items:
        roles[x["role"]] = roles.get(x["role"], 0) + 1

    # Team composition
    best_bat = sorted([x for x in xi if x["role"] in ("BAT", "WK", "AR")], key=lambda x: x["perf_score"] or 0, reverse=True)[:5]
    best_bowl = sorted([x for x in xi if x["role"] in ("BOWL", "AR")], key=lambda x: x["bowl_score"] or x["perf_score"] or 0, reverse=True)[:5]
    bench = [x for x in items if x["season_player_id"] not in xi_ids]

    dept_scores = {
        "Batting": team_eval["batting_score"],
        "Bowling": team_eval["bowling_score"],
        "All-Rounders": team_eval["all_rounder_score"],
        "Wicketkeeping": team_eval["wk_score"],
    }
    strongest_dept = max(dept_scores.items(), key=lambda kv: kv[1])[0] if items else "N/A"
    weakest_dept = min(dept_scores.items(), key=lambda kv: kv[1])[0] if items else "N/A"

    # Auction performance (strictly on auction & RTM buys)
    rated_buys = [x for x in auction_and_rtm if x["perf_score"] is not None]
    best_buy = max(rated_buys, key=lambda x: x["perf_score"], default=None)
    most_valuable = max(rated_buys, key=lambda x: x["perf_score"] / max(0.5, (x["price"] / 100.0) ** 0.55), default=None)
    bargains = [x for x in rated_buys if x["price"] <= (300.0 if rule.currency == "INR" else 300.0)]
    biggest_bargain = max(bargains, key=lambda x: x["perf_score"], default=most_valuable)
    most_expensive = max(auction_and_rtm, key=lambda x: x["price"], default=None)
    overpriced = min(
        [x for x in rated_buys if x["price"] >= (200.0 if rule.currency == "INR" else 200.0)],
        key=lambda x: x["perf_score"] / max(1.0, x["price"] / 100.0),
        default=None,
    )
    best_rtm = max(rtm_buys, key=lambda x: (x["perf_score"] or 0), default=None)

    # Alternative suggestions from pool (not bought by this team, same role as weakest buy or gap, higher perf/price)
    team_sp_ids = {x["season_player_id"] for x in items}
    alternatives = []
    if weakest_dept in ("Batting", "Bowling"):
        target_role = "BAT" if weakest_dept == "Batting" else "BOWL"
        cands = [
            p for p in all_pool_players
            if p["season_player_id"] not in team_sp_ids
            and p["role"] == target_role
            and p["perf_score"] is not None
        ]
        cands.sort(key=lambda p: p["perf_score"], reverse=True)
        alternatives = [{"full_name": c["full_name"], "role": c["role"], "perf_score": c["perf_score"], "base_price": c["base_price"]} for c in cands[:3]]

    # Squad season stats (simulated from actual-season stats of drafted squad)
    top_scorer = max([x for x in items if (x["stats"]["runs"] or 0) > 0], key=lambda x: x["stats"]["runs"] or 0, default=None)
    top_wicket = max([x for x in items if (x["stats"]["wickets"] or 0) > 0], key=lambda x: x["stats"]["wickets"] or 0, default=None)
    mvp_player = max(rated_buys or [x for x in items if x["perf_score"] is not None], key=lambda x: x["perf_score"] or 0, default=None)
    surprise = max(
        [x for x in rated_buys if x["price"] <= (250.0 if rule.currency == "INR" else 250.0)],
        key=lambda x: x["perf_score"] or 0,
        default=None,
    )
    disappointment = min(
        [x for x in rated_buys if x["price"] >= (300.0 if rule.currency == "INR" else 300.0)],
        key=lambda x: x["perf_score"] or 0,
        default=None,
    )

    # Actual historical IPL season record (clearly separated from simulated)
    actual_record = None
    season_rec = ACTUAL_SEASON_RECORDS.get(season_year)
    if season_rec:
        st_row = next((s for s in season_rec["standings"] if s["code"] == team_eval["code"]), None)
        if st_row:
            actual_record = {
                "available": True,
                "is_actual_historical": True,
                "source_url": season_rec["source_url"],
                **st_row,
            }
    if not actual_record:
        actual_record = {"available": False, "is_actual_historical": True, "note": f"Historical standings not imported for IPL {season_year}."}

    def _brief(p: Optional[dict]) -> Optional[dict]:
        if not p:
            return None
        return {
            "full_name": p["full_name"],
            "role": p["role"],
            "price": p["price"],
            "acquisition_type": p["acquisition_type"],
            "highest_bidding_team_code": p.get("highest_bidding_team_code"),
            "rtm_claiming_team_code": p.get("rtm_claiming_team_code"),
            "perf_score": p["perf_score"],
            "runs": p["stats"]["runs"],
            "wickets": p["stats"]["wickets"],
        }

    return {
        "team_overview": {
            "squad_size": len(items),
            "retained_count": len(retained),
            "auction_purchases_count": len(normal_buys),
            "rtm_purchases_count": len(rtm_buys),
            "total_spent": team_eval["total_spent"],
            "remaining_purse": team_eval["remaining_purse"],
            "overseas_count": team_eval["overseas_in_squad"],
            "role_distribution": roles,
            "retained_players": [_brief(x) for x in retained],
            "auction_purchases": [_brief(x) for x in normal_buys],
            "rtm_purchases": [_brief(x) for x in rtm_buys],
        },
        "team_composition": {
            "best_playing_xi": [_brief(x) for x in xi],
            "best_batting_combination": [_brief(x) for x in best_bat],
            "best_bowling_combination": [_brief(x) for x in best_bowl],
            "all_rounder_coverage": roles["AR"],
            "wicketkeeper_options": roles["WK"],
            "bench_strength": len(bench),
            "strongest_department": strongest_dept,
            "weakest_department": weakest_dept,
            "missing_roles": team_eval["weaknesses"],
        },
        "auction_performance": {
            "auction_efficiency_score": team_eval["auction_efficiency_score"],
            "retained_core_score": team_eval["retained_core_score"],
            "gaps_filled": team_eval["gaps_filled"],
            "best_buy": _brief(best_buy),
            "most_valuable_purchase": _brief(most_valuable),
            "biggest_bargain": _brief(biggest_bargain),
            "most_expensive_purchase": _brief(most_expensive),
            "overpriced_purchase": _brief(overpriced),
            "best_rtm_decision": _brief(best_rtm),
            "most_important_improvement": f"Filled {', '.join(team_eval['gaps_filled'])}" if team_eval["gaps_filled"] else "Reinforced core squad",
            "alternative_suggestions": alternatives,
        },
        "season_performance": {
            "actual_historical": actual_record,
            "simulated_squad_projection": {
                "is_simulated": True,
                "top_run_scorer": _brief(top_scorer),
                "top_wicket_taker": _brief(top_wicket),
                "mvp": _brief(mvp_player),
                "biggest_positive_surprise": _brief(surprise),
                "biggest_disappointment": _brief(disappointment),
            },
        },
    }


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
    team_by_id = {t.id: t for t in teams}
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
            hb_team = team_by_id.get(pur.highest_bidding_team_id) if pur.highest_bidding_team_id else None
            rtm_team = team_by_id.get(pur.rtm_claiming_team_id) if pur.rtm_claiming_team_id else None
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
                "highest_bidding_team_code": hb_team.historical_code if hb_team else team.historical_code,
                "rtm_claiming_team_code": rtm_team.historical_code if rtm_team else None,
                "team_code": team.historical_code,
                "team_name": team.historical_name,
                "perf_score": perf["score"],
                "rated": perf["rated"],
                "rating_status": perf["rating_status"],
                "confidence": perf["confidence"],
                "bat_score": perf["bat_score"],
                "bowl_score": perf["bowl_score"],
                "reliability": perf["reliability"],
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
        if xi_rated:
            xi_completeness = min(1.0, len(xi) / 11.0)
            avg_xi = sum(xi_rated) / len(xi_rated)
            perf_score = round(avg_xi * (0.35 + 0.65 * xi_completeness), 2)
        else:
            perf_score = 0.0

        balance_score, balance_breakdown = compute_balance_score(items, rule)
        depth_score = compute_depth_score(items, xi, room.effective_min_squad)
        auction_eff_score, retained_core_score, gaps_filled = compute_auction_efficiency(items, rule.currency)
        strengths, weaknesses = analyze_squad_strengths_and_weaknesses(items, rule, room.effective_min_squad)

        # Department scores for multi-factor evaluation & scenarios
        bat_vals = [x["bat_score"] or x["perf_score"] for x in xi if x["role"] in ("BAT", "WK", "AR") and (x["bat_score"] or x["perf_score"]) is not None]
        bowl_vals = [x["bowl_score"] or x["perf_score"] for x in xi if x["role"] in ("BOWL", "AR") and (x["bowl_score"] or x["perf_score"]) is not None]
        batting_score = round(sum(bat_vals) / len(bat_vals), 2) if bat_vals else 0.0
        bowling_score = round(sum(bowl_vals) / len(bowl_vals), 2) if bowl_vals else 0.0
        ar_count = sum(1 for x in items if x["role"] == "AR")
        wk_count = sum(1 for x in items if x["role"] == "WK")
        all_rounder_score = round(_clamp(ar_count * 40.0), 2)
        wk_score = round(_clamp(wk_count * 60.0), 2)

        # XI Consistency: rewards evenly distributed quality across all 11 spots over 1-2 star reliance
        if xi_rated:
            mean_xi = sum(xi_rated) / len(xi_rated)
            variance = sum((v - mean_xi) ** 2 for v in xi_rated) / len(xi_rated)
            std_dev = variance ** 0.5
            xi_consistency_score = round(_clamp(100.0 - std_dev * 1.6), 2)
        else:
            xi_consistency_score = 0.0

        # Holistic score blends weighted XI/balance/depth with XI consistency and auction efficiency (zero franchise bias)
        base_weighted = w_perf * perf_score + w_bal * balance_score + w_dep * depth_score
        total_score = round(0.75 * base_weighted + 0.15 * auction_eff_score + 0.10 * xi_consistency_score, 2)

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
                "auction_efficiency_score": auction_eff_score,
                "retained_core_score": retained_core_score,
                "batting_score": batting_score,
                "bowling_score": bowling_score,
                "all_rounder_score": all_rounder_score,
                "wk_score": wk_score,
                "gaps_filled": gaps_filled,
                "total_spent": round(total_spent, 2),
                "remaining_purse": round(team.remaining_purse, 2),
                "squad_size": len(items),
                "rated_players_count": len([x for x in items if x["rating_status"] == "rated"]),
                "partially_rated_count": len([x for x in items if x["rating_status"] == "partially_rated"]),
                "estimated_count": len([x for x in items if x["rating_status"] == "estimated"]),
                "insufficient_data_count": len([x for x in items if x["rating_status"] == "insufficient_data"]),
                "data_coverage_pct": round(
                    (len([x for x in items if x["rating_status"] in ("rated", "partially_rated")]) / max(1, len(items))) * 100.0,
                    1,
                ),
                "playing_xi": xi,
                "impact_sub": impact_sub,
                "squad": items,
                "balance_breakdown": balance_breakdown,
                "strengths": strengths,
                "weaknesses": weaknesses,
                "overseas_in_xi": sum(1 for x in xi if x["is_overseas"]),
                "overseas_in_squad": sum(1 for x in items if x["is_overseas"]),
                "bowling_options_in_xi": sum(1 for x in xi if x["role"] in ("BOWL", "AR")),
            }
        )

    evaluated_teams.sort(key=lambda t: (t["total_score"], t["auction_efficiency_score"], t["performance_score"]), reverse=True)
    for idx, t in enumerate(evaluated_teams, start=1):
        t["rank"] = idx
        t["is_champion"] = idx == 1

    # Pool summary for alternative suggestions
    all_season_sps = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == room.season_id).all()
    pool_evals = []
    for sp in all_season_sps:
        p_eval = score_player_performance(sp, sp.stats)
        pool_evals.append(
            {
                "season_player_id": sp.id,
                "full_name": sp.player.full_name,
                "role": sp.player.primary_role,
                "base_price": sp.base_price,
                "perf_score": p_eval["score"],
            }
        )

    for t in evaluated_teams:
        t["season_report"] = _build_team_season_report(t, pool_evals, room.season.year, rule)

    scenario_analysis = _run_scenario_simulations(
        evaluated_teams,
        rule,
        seed_str=f"{room.room_code}:{room.season.year}:{len(all_purchases)}",
    )

    # Awards (strictly distinguishing auction/RTM buys where appropriate)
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
        (p for p in all_player_evals if p["perf_score"] is not None and p["price"] > 0 and p["acquisition_type"] != "retained"),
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
            "statistics, auction efficiency, gap filling, and squad balance. Actual historical IPL standings are "
            "shown separately and are never mixed with simulated projections."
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
                    "strengths": t["strengths"],
                    "weaknesses": t["weaknesses"],
                    "auction_efficiency_score": t["auction_efficiency_score"],
                    "retained_core_score": t["retained_core_score"],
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
        "scenario_analysis": scenario_analysis,
        "actual_season_standings": ACTUAL_SEASON_RECORDS.get(room.season.year),
    }
