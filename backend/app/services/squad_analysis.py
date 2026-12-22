"""Shared Squad Analysis, Budget Reserve, Role Classification, and Accelerated Auction Service.

Single source of truth used by:
- Demand-Based Accelerated Auction (role matching, requirement validation, live progress)
- Squad Management & Budget Visualization (safe bidding budget, reserve warnings, role gaps)
- AI Bidding Engine (unfilled roles, purse utilization targets, smart competition)
"""

from __future__ import annotations

from sqlalchemy.orm import Session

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
    {"key": "WK", "label": "Wicketkeeper", "target": 2},
    {"key": "OPENER", "label": "Opening Batter", "target": 2},
    {"key": "TOP_ORDER", "label": "Top-Order Batter", "target": 2},
    {"key": "MIDDLE_ORDER", "label": "Middle-Order Batter", "target": 3},
    {"key": "FINISHER", "label": "Finisher", "target": 2},
    {"key": "PACER", "label": "Pace Bowler", "target": 4},
    {"key": "SPINNER", "label": "Spin Bowler", "target": 2},
    {"key": "PACE_AR", "label": "Fast-Bowling All-Rounder", "target": 1},
    {"key": "SPIN_AR", "label": "Spin-Bowling All-Rounder", "target": 1},
    {"key": "ALL_ROUNDER", "label": "General All-Rounder", "target": 2},
]


def get_detailed_role_labels(sp: SeasonPlayer) -> dict:
    """Return multi-label primary, secondary position, and phase suitability tags from verified metadata."""
    pl = sp.player
    role = pl.primary_role
    sub = (pl.sub_role or "").lower()
    bstyle = (pl.bowling_style or "").lower()

    positions: list[str] = []
    phases: list[str] = []

    if role == "WK":
        if sp.is_opener or sub == "opener":
            positions.append("Opening Wicketkeeper")
        if sp.is_finisher or sub == "finisher":
            positions.append("Finishing Wicketkeeper")
        if not positions or sub in ("middle_order", "wk_bat"):
            positions.append("Middle-Order Wicketkeeper")
    elif role == "BAT":
        if sp.is_opener or sub == "opener":
            positions.append("Opener")
        if sp.is_finisher or sub == "finisher":
            positions.append("Finisher")
        if not positions or sub in ("middle_order", "top_order", "batter"):
            positions.append("Middle-Order Batter" if not sp.is_opener else "Top-Order Batter")
    elif role == "AR":
        if "spin" in sub or any(k in bstyle for k in ("spin", "orthodox", "chinaman", "break")):
            positions.append("Spin All-Rounder")
        elif "pace" in sub or any(k in bstyle for k in ("fast", "medium", "seam")):
            positions.append("Pace All-Rounder")
        else:
            positions.append("All-Rounder")
        if sp.is_opener:
            positions.append("Opener")
        elif sp.is_finisher:
            positions.append("Finisher")
        else:
            positions.append("Middle Order")
    elif role == "BOWL":
        if "leg" in bstyle:
            positions.append("Leg Spinner")
        elif "off" in bstyle:
            positions.append("Off Spinner")
        elif "orthodox" in bstyle or "slow left" in bstyle:
            positions.append("Left-Arm Orthodox Spinner")
        elif "spin" in sub or "spin" in bstyle:
            positions.append("Spin Bowler")
        elif "fast-medium" in bstyle:
            positions.append("Fast-Medium Bowler")
        elif "fast" in bstyle:
            positions.append("Fast Bowler")
        elif "medium" in bstyle:
            positions.append("Medium Pacer")
        else:
            positions.append("Pace Bowler" if sub != "spinner" else "Spin Bowler")

    if sp.powerplay_bowler:
        phases.append("Powerplay Specialist")
    if sp.death_bowler:
        phases.append("Death-Overs Specialist")
    if sp.is_opener and role in ("BAT", "WK", "AR"):
        phases.append("Powerplay Batting")
    if sp.is_finisher:
        phases.append("Death-Overs Batting")
    if not phases and role in ("BOWL", "AR"):
        phases.append("Middle-Overs Specialist")

    return {
        "primary": role,
        "positions": positions,
        "phases": phases,
    }


def player_matches_role(sp: SeasonPlayer, role_key: str) -> bool:
    """Return True if SeasonPlayer `sp` satisfies the requested accelerated role key."""
    pl = sp.player
    p_role = pl.primary_role
    sub = (pl.sub_role or "").lower()
    rk = role_key.upper()

    if rk == "WK":
        return p_role == "WK"
    if rk == "OPENER":
        return bool(sp.is_opener or sub == "opener")
    if rk == "TOP_ORDER":
        return p_role in ("BAT", "WK") and (bool(sp.is_opener) or sub in ("opener", "top_order", "batter"))
    if rk == "MIDDLE_ORDER":
        return p_role in ("BAT", "WK") and not sp.is_opener
    if rk == "FINISHER":
        return bool(sp.is_finisher or sub == "finisher")
    if rk == "PACER":
        return p_role == "BOWL" and sub not in ("spinner", "spin_ar")
    if rk == "SPINNER":
        return p_role == "BOWL" and sub in ("spinner", "spin_ar")
    if rk == "PACE_AR":
        return p_role == "AR" and sub not in ("spinner", "spin_ar")
    if rk == "SPIN_AR":
        return p_role == "AR" and sub in ("spinner", "spin_ar")
    if rk == "ALL_ROUNDER":
        return p_role == "AR"
    return False


def analyze_team_squad_and_budget(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
) -> dict:
    """Compute authoritative squad role counts, unfilled role gaps, reserve, and safe bidding budget."""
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
    # Reserve is for remaining slots up to min_squad (excluding the 1 slot being bid on, or full remaining for dashboard)
    reserve_full = round(remaining_required * min_base, 2)
    reserve_after_one = min_reserve_needed(squad_size, min_squad, min_base)
    safe_bidding_budget = round(max(0.0, team.remaining_purse - reserve_full), 2)
    safe_next_bid_budget = round(max(0.0, team.remaining_purse - reserve_after_one), 2)

    acquired_by_role: dict[str, int] = {r["key"]: 0 for r in ACCELERATED_ROLES}
    for pur in purchases:
        sp = pur.season_player
        for r in ACCELERATED_ROLES:
            if player_matches_role(sp, r["key"]):
                acquired_by_role[r["key"]] += 1

    unfilled_roles: list[dict] = []
    for r in ACCELERATED_ROLES:
        have = acquired_by_role[r["key"]]
        needed = max(0, r["target"] - have)
        if needed > 0:
            unfilled_roles.append({"key": r["key"], "label": r["label"], "have": have, "needed": needed})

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
    }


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
