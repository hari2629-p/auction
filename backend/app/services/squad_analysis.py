"""Shared Squad Analysis, Budget Reserve, Multi-Role Classification, and Demand Analytics Service.

Single source of truth used by:
- Demand-Based Accelerated Auction (role-wise demand %, supply ratio, live progress)
- Squad Management & Budget Visualization (safe bidding budget, reserve warnings, live role tracker)
- AI Bidding & RTM Engine (unfilled roles, purse utilization targets, smart competition)
- Playing XI Builder (squad depth vs XI role allocation)
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.data.player_enrichment import compute_eligible_roles_for_season_player
from app.db.models import (
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    SeasonPlayer,
)
from app.services.rule_engine import (
    format_money,
    get_min_player_base_price,
    get_team_squad_counts,
    min_reserve_needed,
)

ACCELERATED_ROLES = [
    {"key": "WK", "label": "Wicketkeeper", "target": 2, "category": "Wicketkeepers"},
    {"key": "OPENER", "label": "Opening Batter", "target": 3, "category": "Batting"},
    {"key": "TOP_ORDER", "label": "Top-Order Batter", "target": 2, "category": "Batting"},
    {"key": "MIDDLE_ORDER", "label": "Middle-Order Batter", "target": 4, "category": "Batting"},
    {"key": "FINISHER", "label": "Finisher", "target": 2, "category": "Batting"},
    {"key": "PACER", "label": "Pace Bowler", "target": 4, "category": "Bowlers"},
    {"key": "SPINNER", "label": "Spinner", "target": 2, "category": "Bowlers"},
    {"key": "PACE_AR", "label": "Pace All-Rounder", "target": 2, "category": "All-Rounders"},
    {"key": "SPIN_AR", "label": "Spin All-Rounder", "target": 1, "category": "All-Rounders"},
    {"key": "ALL_ROUNDER", "label": "General All-Rounder", "target": 2, "category": "All-Rounders"},
]

DETAILED_ROLE_TRACKER_SPEC = [
    # Batting
    {"key": "OPENER", "label": "Openers", "target": 3, "category": "Batting"},
    {"key": "MIDDLE_ORDER", "label": "Middle-Order Batters", "target": 4, "category": "Batting"},
    {"key": "FINISHER", "label": "Finishers", "target": 2, "category": "Batting"},
    # Wicketkeepers
    {"key": "WK", "label": "Wicketkeepers (All)", "target": 2, "category": "Wicketkeepers"},
    {"key": "OPENING_WK", "label": "Opening Wicketkeepers", "target": 1, "category": "Wicketkeepers"},
    {"key": "MIDDLE_ORDER_WK", "label": "Middle-Order Wicketkeepers", "target": 1, "category": "Wicketkeepers"},
    {"key": "FINISHING_WK", "label": "Finishing Wicketkeepers", "target": 1, "category": "Wicketkeepers"},
    # All-rounders
    {"key": "PACE_AR", "label": "Pace All-Rounders", "target": 2, "category": "All-Rounders"},
    {"key": "SPIN_AR", "label": "Spin All-Rounders", "target": 1, "category": "All-Rounders"},
    {"key": "BATTING_AR", "label": "Batting All-Rounders", "target": 1, "category": "All-Rounders"},
    {"key": "BOWLING_AR", "label": "Bowling All-Rounders", "target": 1, "category": "All-Rounders"},
    # Bowlers
    {"key": "FAST_BOWLER", "label": "Fast Bowlers", "target": 3, "category": "Bowlers"},
    {"key": "MEDIUM_PACER", "label": "Medium Pacers", "target": 2, "category": "Bowlers"},
    {"key": "SPINNER", "label": "Spinners", "target": 2, "category": "Bowlers"},
    {"key": "POWERPLAY_BOWLER", "label": "Powerplay Bowlers", "target": 2, "category": "Bowlers"},
    {"key": "MIDDLE_OVERS_BOWLER", "label": "Middle-Over Bowlers", "target": 2, "category": "Bowlers"},
    {"key": "DEATH_BOWLER", "label": "Death-Over Bowlers", "target": 2, "category": "Bowlers"},
]


def get_player_eligible_roles(sp: SeasonPlayer) -> list[str]:
    """Return all role keys a SeasonPlayer is genuinely eligible to fulfill."""
    if sp.eligible_roles_json:
        return list(sp.eligible_roles_json)
    roles, _ = compute_eligible_roles_for_season_player(sp)
    return roles


def get_detailed_role_labels(sp: SeasonPlayer) -> dict:
    """Return multi-label primary, secondary position, and phase suitability tags from verified metadata."""
    pl = sp.player
    role = pl.primary_role
    sub = (pl.sub_role or "").lower()
    bstyle = (pl.bowling_style or "").lower()
    elig = set(get_player_eligible_roles(sp))

    positions: list[str] = []
    phases: list[str] = []

    if role == "WK" or "WK" in elig:
        if "OPENING_WK" in elig or sp.is_opener or sub == "opener":
            positions.append("Opening Wicketkeeper")
        if "FINISHING_WK" in elig or sp.is_finisher or sub == "finisher":
            positions.append("Finishing Wicketkeeper")
        if "MIDDLE_ORDER_WK" in elig or not positions or sub in ("middle_order", "wk_bat"):
            positions.append("Middle-Order Wicketkeeper")

    if role == "BAT":
        if "OPENER" in elig or sp.is_opener or sub == "opener":
            positions.append("Opener")
        if "TOP_ORDER" in elig and "Opener" not in positions:
            positions.append("Top-Order Batter")
        if "MIDDLE_ORDER" in elig or sub in ("middle_order", "top_order", "batter"):
            positions.append("Middle-Order Batter")
        if "FINISHER" in elig or sp.is_finisher or sub == "finisher":
            positions.append("Finisher")
    elif role == "AR":
        if "SPIN_AR" in elig or "spin" in sub or any(k in bstyle for k in ("spin", "orthodox", "chinaman", "break")):
            positions.append("Spin All-Rounder")
        elif "PACE_AR" in elig or "pace" in sub or any(k in bstyle for k in ("fast", "medium", "seam")):
            positions.append("Pace All-Rounder")
        else:
            positions.append("All-Rounder")
        if "OPENER" in elig or sp.is_opener:
            positions.append("Opener")
        if "MIDDLE_ORDER" in elig and "Opener" not in positions:
            positions.append("Middle Order")
        if "FINISHER" in elig or sp.is_finisher:
            positions.append("Finisher")
    elif role == "BOWL":
        if "leg" in bstyle:
            positions.append("Leg Spinner")
        elif "off" in bstyle:
            positions.append("Off Spinner")
        elif "orthodox" in bstyle or "slow left" in bstyle:
            positions.append("Left-Arm Orthodox Spinner")
        elif "SPINNER" in elig or "spin" in sub or "spin" in bstyle:
            positions.append("Spin Bowler")
        elif "fast-medium" in bstyle:
            positions.append("Fast-Medium Bowler")
        elif "FAST_BOWLER" in elig or "fast" in bstyle:
            positions.append("Fast Bowler")
        elif "MEDIUM_PACER" in elig or "medium" in bstyle:
            positions.append("Medium Pacer")
        else:
            positions.append("Pace Bowler" if sub != "spinner" else "Spin Bowler")

    if sp.powerplay_bowler or "POWERPLAY_BOWLER" in elig:
        phases.append("Powerplay Specialist")
    if sp.death_bowler or "DEATH_BOWLER" in elig:
        phases.append("Death-Overs Specialist")
    if (sp.is_opener or "OPENER" in elig) and role in ("BAT", "WK", "AR"):
        phases.append("Powerplay Batting")
    if sp.is_finisher or "FINISHER" in elig:
        phases.append("Death-Overs Batting")
    if not phases and role in ("BOWL", "AR"):
        phases.append("Middle-Overs Specialist")

    return {
        "primary": role,
        "positions": list(dict.fromkeys(positions)),
        "phases": list(dict.fromkeys(phases)),
        "eligible_roles": sorted(elig),
        "confidence": getattr(sp, "role_confidence", "verified") or "verified",
    }


def player_matches_role(sp: SeasonPlayer, role_key: str) -> bool:
    """Return True if SeasonPlayer `sp` satisfies the requested role key (multi-role aware)."""
    rk = role_key.upper()
    elig = set(get_player_eligible_roles(sp))
    if rk in elig:
        return True

    # Compatibility mappings across broad vs specific role keys
    if rk == "PACER":
        return bool(elig & {"PACER", "FAST_BOWLER", "MEDIUM_PACER"})
    if rk == "FAST_BOWLER":
        return bool(elig & {"FAST_BOWLER", "PACER"})
    if rk == "ALL_ROUNDER":
        return bool(elig & {"ALL_ROUNDER", "PACE_AR", "SPIN_AR", "BATTING_AR", "BOWLING_AR"})
    return False


def _compute_xi_role_allocation(purchases: list[AuctionPurchase], submitted_xi: dict) -> dict[str, int]:
    """Count each player in the confirmed Playing XI under exactly ONE assigned role (no double counting)."""
    allocation: dict[str, int] = {r["key"]: 0 for r in DETAILED_ROLE_TRACKER_SPEC}
    player_ids = list((submitted_xi or {}).get("player_ids") or [])
    if not player_ids:
        return allocation
    pur_by_sp = {p.season_player_id: p.season_player for p in purchases}
    wk_id = submitted_xi.get("wicketkeeper_id")

    for idx, sp_id in enumerate(player_ids):
        sp = pur_by_sp.get(sp_id)
        if not sp:
            continue
        pl = sp.player
        if sp_id == wk_id or (wk_id is None and pl.primary_role == "WK"):
            allocation["WK"] += 1
            if idx < 2:
                allocation["OPENING_WK"] += 1
            elif idx >= 5:
                allocation["FINISHING_WK"] += 1
            else:
                allocation["MIDDLE_ORDER_WK"] += 1
        elif pl.primary_role == "AR":
            elig = set(get_player_eligible_roles(sp))
            if "SPIN_AR" in elig:
                allocation["SPIN_AR"] += 1
            else:
                allocation["PACE_AR"] += 1
        elif pl.primary_role == "BOWL":
            elig = set(get_player_eligible_roles(sp))
            if "SPINNER" in elig:
                allocation["SPINNER"] += 1
            elif "FAST_BOWLER" in elig:
                allocation["FAST_BOWLER"] += 1
            else:
                allocation["MEDIUM_PACER"] += 1
        else:
            if idx < 2:
                allocation["OPENER"] += 1
            elif idx >= 5:
                allocation["FINISHER"] += 1
            else:
                allocation["MIDDLE_ORDER"] += 1
    return allocation


def _scaled_role_target(base_target: int, effective_min_squad: int) -> int:
    """Scale role targets proportionally to the room's season squad size."""
    if effective_min_squad >= 18:
        return base_target
    ratio = max(0.5, effective_min_squad / 18.0)
    return max(1, round(base_target * ratio))


def analyze_team_squad_and_budget(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
) -> dict:
    """Compute authoritative squad role availability, XI role allocation, unfilled gaps, reserve, and safe budget."""
    rule: AuctionRule = room.season.rules
    purchases = (
        db.query(AuctionPurchase)
        .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.auction_team_id == team.id)
        .all()
    )
    counts = get_team_squad_counts(db, room.id, team.id)
    squad_size = counts["total"]
    min_squad = room.effective_min_squad
    max_squad = room.effective_max_squad
    remaining_required = max(0, min_squad - squad_size)
    vacant_max = max(0, max_squad - squad_size)

    min_base = get_min_player_base_price(rule.currency)
    reserve_full = round(remaining_required * min_base, 2)
    reserve_after_one = min_reserve_needed(squad_size, min_squad, min_base)
    safe_bidding_budget = round(max(0.0, team.remaining_purse - reserve_full), 2)
    safe_next_bid_budget = round(max(0.0, team.remaining_purse - reserve_after_one), 2)

    # Squad Role Availability (multi-role capable players counted under each eligible role; player never duplicated in squad)
    acquired_by_role: dict[str, int] = {r["key"]: 0 for r in ACCELERATED_ROLES}
    detailed_avail: dict[str, int] = {r["key"]: 0 for r in DETAILED_ROLE_TRACKER_SPEC}
    flexible_players: list[dict] = []

    for pur in purchases:
        sp = pur.season_player
        matched_accel = []
        for r in ACCELERATED_ROLES:
            if player_matches_role(sp, r["key"]):
                acquired_by_role[r["key"]] += 1
                matched_accel.append(r["label"])
        for r in DETAILED_ROLE_TRACKER_SPEC:
            if player_matches_role(sp, r["key"]):
                detailed_avail[r["key"]] += 1
        if len(matched_accel) >= 2:
            flexible_players.append(
                {
                    "season_player_id": sp.id,
                    "full_name": sp.player.full_name,
                    "primary_role": sp.player.primary_role,
                    "covers_roles": matched_accel,
                }
            )

    role_tracker: list[dict] = []
    for r in DETAILED_ROLE_TRACKER_SPEC:
        req = _scaled_role_target(r["target"], min_squad)
        have = detailed_avail[r["key"]]
        rem = max(0, req - have)
        role_tracker.append(
            {
                "key": r["key"],
                "category": r["category"],
                "label": r["label"],
                "available": have,
                "required": req,
                "remaining": rem,
                "status": "satisfied" if rem == 0 else ("low_depth" if have > 0 else "missing"),
            }
        )

    unfilled_roles: list[dict] = []
    for r in ACCELERATED_ROLES:
        req = _scaled_role_target(r["target"], min_squad)
        have = acquired_by_role[r["key"]]
        needed = max(0, req - have)
        if needed > 0:
            unfilled_roles.append({"key": r["key"], "label": r["label"], "have": have, "needed": needed})

    xi_allocation = _compute_xi_role_allocation(purchases, team.submitted_xi_json or {})
    can_construct_valid_xi = (
        squad_size >= 11
        and counts["roles"].get("WK", 0) >= 1
        and (counts["roles"].get("BOWL", 0) + counts["roles"].get("AR", 0)) >= 4
        and (squad_size - counts["overseas"]) >= max(0, 11 - rule.max_overseas_in_xi)
    )

    spent = round(team.starting_purse - team.remaining_purse, 2)
    purse_used_pct = round((spent / team.starting_purse) * 100.0, 1) if team.starting_purse > 0 else 0.0

    return {
        "auction_team_id": team.id,
        "code": team.historical_code,
        "name": team.historical_name,
        "is_ai": team.is_ai,
        "starting_purse": round(team.starting_purse, 2),
        "remaining_purse": round(team.remaining_purse, 2),
        "spent": spent,
        "purse_used_pct": purse_used_pct,
        "minimum_reserve": reserve_full,
        "reserve_after_one_buy": reserve_after_one,
        "safe_bidding_budget": safe_bidding_budget,
        "safe_next_bid_budget": safe_next_bid_budget,
        "squad_size": squad_size,
        "min_squad_size": min_squad,
        "max_squad_size": max_squad,
        "players_required": remaining_required,
        "vacant_slots": vacant_max,
        "overseas_count": counts["overseas"],
        "max_overseas_in_squad": rule.max_overseas_in_squad,
        "remaining_overseas_slots": max(0, rule.max_overseas_in_squad - counts["overseas"]),
        "acquired_by_role": acquired_by_role,
        "unfilled_roles": unfilled_roles,
        "role_tracker": role_tracker,
        "xi_role_allocation": xi_allocation,
        "flexible_players": flexible_players,
        "can_construct_valid_xi": can_construct_valid_xi,
    }


def compute_demand_analytics(db: Session, room: AuctionRoom) -> dict:
    """Compute percentage-based role demand, available supply, demand-to-supply ratio, and live insights."""
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    total_teams = len(teams)
    acquired_ids = {
        p.season_player_id
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    unsold_ids = set(room.unsold_ids_json or [])
    allow_unsold = bool(room.accelerated_active or room.round_number >= 2)

    all_sp = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
        )
        .all()
    )
    remaining_pool = [
        sp for sp in all_sp
        if sp.id not in acquired_ids and (allow_unsold or sp.id not in unsold_ids)
    ]

    team_analyses = {t.id: analyze_team_squad_and_budget(db, room, t) for t in teams}
    explicit_reqs = room.accelerated_requirements_json or {}

    roles_summary: list[dict] = []
    for r in DETAILED_ROLE_TRACKER_SPEC:
        rk = r["key"]
        teams_needing = 0
        needing_codes: list[str] = []
        for t in teams:
            ta = team_analyses[t.id]
            t_req_map = explicit_reqs.get(str(t.id))
            if isinstance(t_req_map, dict) and t_req_map:
                need = int(t_req_map.get(rk, 0)) > 0
            else:
                tracker_row = next((x for x in ta["role_tracker"] if x["key"] == rk), None)
                need = bool(tracker_row and tracker_row["remaining"] > 0)
            if need:
                teams_needing += 1
                needing_codes.append(t.historical_code)

        demand_pct = round((teams_needing / max(1, total_teams)) * 100.0, 1)
        teams_filled = max(0, total_teams - teams_needing)
        avail_players = sum(1 for sp in remaining_pool if player_matches_role(sp, rk))
        ratio = round(teams_needing / avail_players, 2) if avail_players > 0 else (float(teams_needing) if teams_needing > 0 else 0.0)

        high_demand = demand_pct >= 50.0
        low_supply = avail_players == 0 or ratio >= 1.2
        if high_demand and low_supply:
            supply_status = "high_demand_low_supply"
        elif high_demand:
            supply_status = "high_demand_sufficient_supply"
        elif low_supply and teams_needing > 0:
            supply_status = "low_demand_low_supply"
        else:
            supply_status = "low_demand_sufficient_supply"

        roles_summary.append(
            {
                "key": rk,
                "label": r["label"],
                "category": r["category"],
                "teams_needing": teams_needing,
                "teams_filled": teams_filled,
                "total_teams": total_teams,
                "demand_pct": demand_pct,
                "available_players": avail_players,
                "demand_supply_ratio": ratio,
                "supply_status": supply_status,
                "shortage_warning": teams_needing > avail_players,
                "needing_team_codes": needing_codes,
            }
        )

    roles_summary.sort(key=lambda x: (x["demand_pct"], x["demand_supply_ratio"]), reverse=True)

    franchise_demands: list[dict] = []
    for t in teams:
        ta = team_analyses[t.id]
        missing = [x for x in ta["role_tracker"] if x["remaining"] > 0]
        franchise_demands.append(
            {
                "auction_team_id": t.id,
                "code": t.historical_code,
                "name": t.historical_name,
                "is_ai": t.is_ai,
                "squad_size": ta["squad_size"],
                "players_required": ta["players_required"],
                "remaining_purse": ta["remaining_purse"],
                "minimum_reserve": ta["minimum_reserve"],
                "safe_bidding_budget": ta["safe_bidding_budget"],
                "remaining_overseas_slots": ta["remaining_overseas_slots"],
                "mandatory_needs": [x["label"] for x in missing if x["available"] == 0][:5],
                "tactical_needs": [x["label"] for x in missing if x["available"] > 0][:5],
            }
        )

    insights: list[str] = []
    for row in roles_summary[:4]:
        if row["teams_needing"] > 0:
            insights.append(
                f"{row['label']} are in demand: {row['demand_pct']}% of franchises ({row['teams_needing']}/{total_teams}) still require one."
            )
        if row["shortage_warning"]:
            insights.append(
                f"Supply alert: Only {row['available_players']} eligible {row['label'].lower()} remain for {row['teams_needing']} interested franchises."
            )

    return {
        "total_franchises": total_teams,
        "remaining_eligible_players": len(remaining_pool),
        "roles": roles_summary,
        "franchise_demands": franchise_demands,
        "insights": insights[:6],
    }


def detect_hidden_gems(
    db: Session,
    room: AuctionRoom,
    team: Optional[AuctionTeam] = None,
    limit: int = 8,
) -> list[dict]:
    """Identify undervalued, high-confidence players in the remaining pool who fit squad needs."""
    from app.services.evaluation_engine import (
        compute_career_rating_up_to_season,
        score_player_performance,
    )

    acquired_ids = {
        p.season_player_id
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    remaining = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
        )
        .all()
    )
    pool = [sp for sp in remaining if sp.id not in acquired_ids]

    team_analysis = analyze_team_squad_and_budget(db, room, team) if team else None
    unfilled_keys = [r["key"] for r in (team_analysis["unfilled_roles"] if team_analysis else [])]

    gems: list[dict] = []
    for sp in pool:
        if team_analysis and sp.player.is_overseas and team_analysis["remaining_overseas_slots"] <= 0:
            continue
        prior = compute_career_rating_up_to_season(db, sp.player_id, room.season.year)
        perf = score_player_performance(sp, sp.stats)
        # Only recommend players when sufficient verified information is available (zero future leakage)
        if prior["career_rating"] is not None and prior["confidence_pct"] >= 45.0:
            rating = float(prior["career_rating"])
            conf_pct = float(prior["confidence_pct"])
            basis = f"Prior IPL career ({prior['prior_seasons_count']} seasons)"
        elif perf["rated"] and perf.get("confidence", 0.0) >= 0.55 and perf.get("score") is not None:
            rating = float(perf["score"])
            conf_pct = round(float(perf["confidence"]) * 100.0, 1)
            basis = "Verified season metrics"
        else:
            continue

        if rating < 52.0:
            continue

        est_val = round(float(sp.expected_value_hint or (sp.base_price * (rating / 25.0))), 2)
        val_diff = round(est_val - sp.base_price, 2)
        if val_diff <= 0:
            continue

        matched_gaps = [rk for rk in unfilled_keys if player_matches_role(sp, rk)]
        gap_bonus = len(matched_gaps) * 12.0
        gem_score = (rating * 0.65) + min(40.0, (val_diff / max(1.0, sp.base_price)) * 12.0) + gap_bonus

        reason_parts = [f"Rating {rating:.1f} ({basis}) vs base {format_money(sp.base_price, room.season.rules.currency)}"]
        if matched_gaps:
            reason_parts.append(f"Fills {', '.join(matched_gaps[:2])} gap")

        gems.append(
            {
                "season_player_id": sp.id,
                "player_id": sp.player_id,
                "full_name": sp.player.full_name,
                "primary_role": sp.player.primary_role,
                "is_overseas": sp.player.is_overseas,
                "estimated_value": est_val,
                "auction_price": round(sp.base_price, 2),
                "value_difference": val_diff,
                "rating": round(rating, 1),
                "confidence_pct": conf_pct,
                "fills_gaps": matched_gaps,
                "gem_score": round(gem_score, 1),
                "reason": " · ".join(reason_parts),
            }
        )

    gems.sort(key=lambda g: g["gem_score"], reverse=True)
    return gems[:limit]


def evaluate_bid_risk(db: Session, room: AuctionRoom, team: AuctionTeam, proposed_bid: float) -> dict:
    """Distinguish legal bids from strategically risky bids that eat into completion reserve."""
    rule: AuctionRule = room.season.rules
    analysis = analyze_team_squad_and_budget(db, room, team)
    safe_next = analysis["safe_next_bid_budget"]
    is_risky = proposed_bid > safe_next + 1e-6 and analysis["players_required"] > 1
    warning = None
    if is_risky:
        rem_str = format_money(analysis["remaining_purse"], rule.currency)
        res_str = format_money(analysis["reserve_after_one_buy"], rule.currency)
        slots_after = max(0, analysis["players_required"] - 1)
        warning = (
            f"You have {rem_str} remaining, but {res_str} should be reserved to fill your remaining "
            f"{slots_after} minimum squad slot(s). Spending this amount now could prevent you from completing your squad."
        )
    return {
        "is_risky": is_risky,
        "safe_bidding_budget": analysis["safe_bidding_budget"],
        "safe_next_bid_budget": safe_next,
        "warning": warning,
    }


def analyze_ai_intelligence(db: Session, room: AuctionRoom) -> list[dict]:
    """Return AI auction intelligence metrics for every AI-controlled franchise."""
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    out = []
    for t in teams:
        if not t.is_ai:
            continue
        a = analyze_team_squad_and_budget(db, room, t)
        completeness = min(1.0, a["squad_size"] / max(1, a["min_squad_size"]))
        eff = round((a["purse_used_pct"] * 0.45) + (completeness * 100.0 * 0.55), 1)
        out.append(
            {
                "auction_team_id": t.id,
                "code": t.historical_code,
                "name": t.historical_name,
                "ai_personality": t.ai_personality,
                "remaining_purse": a["remaining_purse"],
                "spent": a["spent"],
                "purse_used_pct": a["purse_used_pct"],
                "squad_size": a["squad_size"],
                "remaining_slots": a["players_required"],
                "minimum_reserve": a["minimum_reserve"],
                "safe_bidding_budget": a["safe_bidding_budget"],
                "unfilled_roles": [r["label"] for r in a["unfilled_roles"][:4]],
                "spending_efficiency": eff,
            }
        )
    return out
