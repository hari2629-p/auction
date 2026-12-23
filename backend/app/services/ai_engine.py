"""Intelligent AI bidding engine with 6 personalities and 3 difficulty levels.

AI franchises consider:
- Available purse & mandatory reserve for remaining slots (never runs out of money early)
- Current squad composition & missing roles (WK, openers, pacers, spinners, ARs)
- Expected player value & quality
- Overseas restrictions
- Auction stage (early marquee vs late value rounds)
- Competition intensity & personality bias
"""

from __future__ import annotations

import random
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import AuctionRoom, AuctionRule, AuctionTeam, SeasonPlayer
from app.services.rule_engine import (
    format_money,
    get_min_player_base_price,
    get_next_valid_bid,
    get_team_squad_counts,
    min_reserve_needed,
    validate_bid,
)
from app.services.squad_analysis import analyze_team_squad_and_budget, player_matches_role

AI_PERSONALITIES = [
    "balanced",
    "aggressive",
    "economical",
    "star_collector",
    "bowling_specialist",
    "batting_specialist",
]

PERSONALITY_LABELS = {
    "aggressive": "Aggressive Bidder",
    "economical": "Economical Value Hunter",
    "balanced": "Balanced Strategist",
    "star_collector": "Star Collector",
    "bowling_specialist": "Bowling Specialist",
    "batting_specialist": "Batting Specialist",
}

PERSONALITY_PROFILES = {
    "aggressive": {"global": 0.86, "star_bonus": 1.12, "BAT": 1.04, "WK": 1.04, "AR": 1.05, "BOWL": 1.02, "max_purse_share": 0.25},
    "economical": {"global": 0.68, "star_bonus": 0.92, "BAT": 1.00, "WK": 1.00, "AR": 1.03, "BOWL": 1.00, "max_purse_share": 0.18},
    "balanced": {"global": 0.78, "star_bonus": 1.02, "BAT": 1.02, "WK": 1.03, "AR": 1.04, "BOWL": 1.03, "max_purse_share": 0.22},
    "star_collector": {"global": 0.84, "star_bonus": 1.16, "BAT": 1.06, "WK": 1.05, "AR": 1.08, "BOWL": 0.98, "max_purse_share": 0.26},
    "bowling_specialist": {"global": 0.78, "star_bonus": 1.00, "BAT": 0.94, "WK": 1.00, "AR": 1.05, "BOWL": 1.15, "max_purse_share": 0.22},
    "batting_specialist": {"global": 0.78, "star_bonus": 1.02, "BAT": 1.15, "WK": 1.08, "AR": 1.03, "BOWL": 0.92, "max_purse_share": 0.22},
}

DIFFICULTY_PROFILES = {
    "easy": {"valuation_noise": 0.20, "discipline": 0.74, "bid_probability": 0.56},
    "medium": {"valuation_noise": 0.12, "discipline": 0.88, "bid_probability": 0.76},
    "hard": {"valuation_noise": 0.06, "discipline": 1.00, "bid_probability": 0.88},
}


def compute_ai_valuation(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    team: AuctionTeam,
    sp: SeasonPlayer,
) -> float:
    """Compute the maximum amount this AI franchise is willing to pay for `sp`."""
    personality = PERSONALITY_PROFILES.get(team.ai_personality, PERSONALITY_PROFILES["balanced"])
    diff = DIFFICULTY_PROFILES.get(room.ai_difficulty, DIFFICULTY_PROFILES["medium"])

    # Anchor valuation without leaking exact future stats in easy/medium mode
    base_anchor = float(sp.expected_value_hint or (sp.base_price * 2.8))
    if rule.currency == "USD":
        base_anchor = max(base_anchor, sp.base_price * 1.4)

    # Scale if host chose proportional MVP purse
    if room.purse_mode == "scaled" and rule.total_purse > 0:
        scale = team.starting_purse / rule.total_purse
        # Keep above base price while adapting smoothly
        base_anchor = max(sp.base_price * 1.15, base_anchor * max(0.45, scale))

    counts = get_team_squad_counts(db, room.id, team.id)
    role = sp.player.primary_role
    role_count = counts["roles"].get(role, 0)

    # Role need multiplier — strong tactical drop-off when role is already covered
    need_mult = 1.0
    if role == "WK":
        if role_count == 0:
            need_mult = 1.25
        elif role_count == 1:
            need_mult = 0.62
        else:
            need_mult = 0.35
    elif role == "BOWL":
        if role_count < 2:
            need_mult = 1.18
        elif role_count == 2:
            need_mult = 0.92
        else:
            need_mult = 0.58
    elif role == "AR":
        if role_count == 0:
            need_mult = 1.22
        elif role_count == 1:
            need_mult = 0.95
        else:
            need_mult = 0.60
    elif role == "BAT":
        if role_count < 2:
            need_mult = 1.15
        elif role_count == 2:
            need_mult = 0.88
        else:
            need_mult = 0.55

    # Star prestige multiplier
    is_star = (sp.expected_value_hint or 0) >= (800.0 if rule.currency == "INR" else 750.0)
    star_mult = personality["star_bonus"] if is_star else 1.0

    # Stage factor (early lots slightly fiercer; late lots value hunting)
    total_lots = max(1, len(room.lot_queue_json or []))
    progress = room.current_lot_index / total_lots
    stage_mult = 1.04 if progress < 0.25 else (0.95 if progress < 0.75 else 0.85)

    # Overseas scarcity factor
    os_mult = 1.0
    if sp.player.is_overseas:
        remaining_os_slots = rule.max_overseas_in_squad - counts["overseas"]
        if remaining_os_slots <= 1:
            os_mult = 0.68
        elif remaining_os_slots <= 2:
            os_mult = 0.84

    # Hard AI mildly adjusts for scarcity of verified roles without cheating future rank
    if room.ai_difficulty == "hard" and (sp.death_bowler or sp.powerplay_bowler or sp.is_finisher):
        need_mult *= 1.08

    # Deterministic per-(team, lot, round) tactical interest & variance
    rng = random.Random(f"{room.id}:{team.id}:{sp.id}:{room.round_number}")
    tactical_interest = rng.random()

    # Purse protection & dynamic surplus-aware budget pacing
    min_base = get_min_player_base_price(rule.currency)
    reserve = min_reserve_needed(counts["total"], room.effective_min_squad, min_base)
    hard_cap = max(0.0, team.remaining_purse - reserve)
    remaining_needed = max(1, room.effective_min_squad - counts["total"])
    avg_per_slot = hard_cap / remaining_needed

    # In accelerated mode or when team still needs slots, avoid sitting out needed roles
    role_is_urgent = (role == "WK" and role_count == 0) or (role in ("BOWL", "AR", "BAT") and role_count < 2)
    if not role_is_urgent and role_count >= 2 and tactical_interest < 0.42:
        return round(sp.base_price * 0.88, 2)
    if not is_star and not role_is_urgent and tactical_interest < 0.22:
        return round(sp.base_price * 0.92, 2)

    noise = 1.0 + rng.uniform(-diff["valuation_noise"], diff["valuation_noise"])
    raw_val = base_anchor * personality["global"] * personality.get(role, 1.0) * need_mult * star_mult * stage_mult * os_mult * noise

    # Dynamic purse-utilization boost: if team has high surplus per remaining slot, compete harder so purse isn't hoarded
    if counts["total"] < room.effective_min_squad and avg_per_slot > sp.base_price * 2.5:
        surplus_floor = avg_per_slot * (1.35 if is_star or role_is_urgent else 0.85)
        raw_val = max(raw_val, min(surplus_floor, hard_cap * 0.45))

    budget_pace_cap = avg_per_slot * (2.25 if is_star else (1.75 if role_is_urgent else 1.40))
    soft_cap = team.starting_purse * personality["max_purse_share"] * diff["discipline"]

    # Late in auction or when under minimum squad, relax pace cap so AI completes its squad
    if (progress > 0.55 or room.accelerated_active) and counts["total"] < room.effective_min_squad:
        budget_pace_cap = max(budget_pace_cap, hard_cap * 0.72)

    final_max = min(raw_val, hard_cap, max(sp.base_price, soft_cap), max(sp.base_price * 1.6, budget_pace_cap))
    return round(final_max, 2)


def pick_ai_bidder(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    sp: SeasonPlayer,
) -> Optional[tuple[AuctionTeam, float]]:
    """Select an eligible AI team willing to place the next valid bid, if any."""
    candidates = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id)
        .all()
    )
    has_bid = room.current_bidder_auction_team_id is not None
    next_bid = get_next_valid_bid(room.current_bid, sp.base_price, has_bid, rule)
    diff = DIFFICULTY_PROFILES.get(room.ai_difficulty, DIFFICULTY_PROFILES["medium"])

    willing: list[tuple[float, AuctionTeam]] = []
    for team in candidates:
        # AI acts for AI-owned franchises OR disconnected human franchises (temporary AI takeover)
        if not (team.is_ai or team.is_disconnected_ai_takeover):
            continue
        check = validate_bid(db, room, rule, team, sp, next_bid)
        if not check.ok:
            continue
        max_val = compute_ai_valuation(db, room, rule, team, sp)
        if next_bid <= max_val + 1e-6:
            # Slight willingness margin so AI competes convincingly when well below its ceiling
            headroom = (max_val - next_bid) / max(1.0, max_val)
            score = headroom + random.uniform(0.0, 0.25)
            willing.append((score, team))

    if not willing:
        return None

    # Realistic pass chance when approaching ceiling (avoid aggressive escalation)
    willing.sort(key=lambda pair: pair[0], reverse=True)
    top_score, chosen = willing[0]
    if top_score < 0.18 and random.random() > diff["bid_probability"]:
        return None

    return chosen, next_bid


def evaluate_ai_rtm_decision(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    team: AuctionTeam,
    sp: SeasonPlayer,
    current_bid: float,
) -> tuple[bool, str, dict]:
    """Strategic AI RTM evaluator considering role gaps, reserve, overseas cap, personality, and value."""
    if not (team.is_ai or team.is_disconnected_ai_takeover):
        return False, "Human-controlled franchise.", {"decision": "skipped_human"}

    counts = get_team_squad_counts(db, room.id, team.id)
    if team.rtm_cards_remaining <= 0:
        return False, "RTM unavailable: No RTM cards remaining.", {"decision": "auto_passed_ineligible"}
    if counts["total"] >= room.effective_max_squad:
        return False, "RTM unavailable: Squad has reached maximum size.", {"decision": "auto_passed_ineligible"}
    if sp.player.is_overseas and counts["overseas"] >= rule.max_overseas_in_squad:
        return False, "RTM unavailable: Overseas squad limit reached.", {"decision": "auto_passed_ineligible"}
    if team.remaining_purse < current_bid:
        return False, "RTM unavailable: Insufficient purse to match the bid.", {"decision": "auto_passed_insufficient_purse"}

    analysis = analyze_team_squad_and_budget(db, room, team)
    safe_next = analysis["safe_next_bid_budget"]
    if current_bid > safe_next + 1e-6 and analysis["players_required"] > 1:
        return (
            False,
            f"RTM passed: Matching {format_money(current_bid, rule.currency)} would compromise mandatory reserve for remaining squad slots.",
            {"decision": "passed", "current_bid": current_bid, "safe_next_bid_budget": safe_next},
        )

    max_val = compute_ai_valuation(db, room, rule, team, sp)
    unfilled_keys = [r["key"] for r in analysis["unfilled_roles"]]
    matched_gaps = [r["label"] for r in analysis["unfilled_roles"] if player_matches_role(sp, r["key"])]

    # Personality-specific RTM threshold
    pers = team.ai_personality or "balanced"
    pers_mult = {
        "aggressive": 1.12,
        "star_collector": 1.10 if (sp.expected_value_hint or 0) >= 600 else 0.96,
        "economical": 0.92,
        "bowling_specialist": 1.12 if sp.player.primary_role in ("BOWL", "AR") else 0.92,
        "batting_specialist": 1.12 if sp.player.primary_role in ("BAT", "WK") else 0.92,
        "balanced": 1.04,
    }.get(pers, 1.04)

    gap_bonus = 1.12 if matched_gaps else 0.88
    effective_ceiling = round(max_val * pers_mult * gap_bonus, 2)

    if current_bid <= effective_ceiling + 1e-6:
        gap_txt = f"fills critical {', '.join(matched_gaps[:2])} gap(s)" if matched_gaps else "adds proven squad depth"
        reason = f"RTM exercised: {sp.player.full_name} {gap_txt} and {format_money(current_bid, rule.currency)} is within strategic value ({format_money(effective_ceiling, rule.currency)})."
        return True, reason, {
            "decision": "exercised",
            "estimated_value": effective_ceiling,
            "bid_amount": current_bid,
            "matched_gaps": matched_gaps,
            "personality": pers,
        }

    if not matched_gaps and unfilled_keys:
        reason = f"RTM passed: Franchise already has sufficient {sp.player.primary_role} depth and prefers reserving purse for {', '.join(unfilled_keys[:2])}."
    else:
        reason = f"RTM passed: Current bid ({format_money(current_bid, rule.currency)}) exceeds strategic valuation ({format_money(effective_ceiling, rule.currency)})."
    return False, reason, {
        "decision": "passed",
        "estimated_value": effective_ceiling,
        "bid_amount": current_bid,
        "matched_gaps": matched_gaps,
        "personality": pers,
    }


def ai_should_exercise_rtm(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    team: AuctionTeam,
    sp: SeasonPlayer,
    current_bid: float,
) -> bool:
    exercise, _, _ = evaluate_ai_rtm_decision(db, room, rule, team, sp, current_bid)
    return exercise


def ai_rtm_counter_bid_amount(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    winning_team: AuctionTeam,
    sp: SeasonPlayer,
    current_bid: float,
) -> Optional[float]:
    """For 2025+ RTM final counter-bid rule: decide whether winning bidder raises once more."""
    if not (winning_team.is_ai or winning_team.is_disconnected_ai_takeover):
        return None
    next_bid = get_next_valid_bid(current_bid, sp.base_price, True, rule)
    max_val = compute_ai_valuation(db, room, rule, winning_team, sp)
    if next_bid <= max_val * 0.96 and winning_team.remaining_purse >= next_bid:
        return next_bid
    return None


def complete_all_squads_by_ai(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    eligible_players: list[SeasonPlayer],
    apply_rtm_fn,
    record_purchase_fn,
) -> dict:
    """Complete all franchises' squads using AI valuation, role needs, purse reserves,
    overseas limits, and season-specific RTM rules. Returns progress summary.
    """
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    min_base = get_min_player_base_price(rule.currency)
    added_by_team: dict[str, int] = {t.historical_code: 0 for t in teams}
    total_added = 0

    # Two passes: Pass 1 = normal valuation-driven AI competition; Pass 2 = fill remaining min-squad gaps at base price
    for pass_num in (1, 2):
        for sp in eligible_players:
            from app.db.models import AuctionPurchase
            already = (
                db.query(AuctionPurchase)
                .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.season_player_id == sp.id)
                .first()
            )
            if already:
                continue

            best_team: Optional[AuctionTeam] = None
            best_val = 0.0
            second_val = float(sp.base_price)

            for team in teams:
                counts = get_team_squad_counts(db, room.id, team.id)
                if counts["total"] >= room.effective_max_squad:
                    continue
                if sp.player.is_overseas and counts["overseas"] >= rule.max_overseas_in_squad:
                    continue
                reserve = min_reserve_needed(counts["total"], room.effective_min_squad, min_base)
                max_affordable = team.remaining_purse - (reserve if counts["total"] < room.effective_min_squad else 0.0)
                if max_affordable + 1e-6 < sp.base_price:
                    continue

                if pass_num == 1:
                    val = compute_ai_valuation(db, room, rule, team, sp)
                    # Boost priority slightly if team is far below min squad size
                    if counts["total"] < room.effective_min_squad:
                        val = max(val, sp.base_price * 1.15)
                    capped_val = min(val, max_affordable)
                    if capped_val >= sp.base_price and capped_val > best_val:
                        second_val = max(sp.base_price, best_val)
                        best_val = capped_val
                        best_team = team
                else:
                    # Pass 2 only fills teams still below effective_min_squad with suitable affordable players
                    if counts["total"] >= room.effective_min_squad:
                        continue
                    role_cnt = counts["roles"].get(sp.player.primary_role, 0)
                    need_score = (10.0 - role_cnt) + (max_affordable / max(1.0, team.starting_purse))
                    if need_score > best_val:
                        best_val = need_score
                        best_team = team

            if not best_team:
                continue

            if pass_num == 1:
                # Simulated clearing price between base_price and second-highest valuation
                clearing_price = round(min(best_val, max(sp.base_price, second_val)), 2)
            else:
                clearing_price = round(sp.base_price, 2)

            # Check RTM eligibility if season & room permit
            winner_team = best_team
            acq_type = "ai_auto"
            rtm_claimer = None
            if room.enable_rtm and rule.rtm_enabled and sp.rtm_eligible and sp.previous_team_id:
                rtm_cand = apply_rtm_fn(db, room, rule, sp, best_team, clearing_price)
                if rtm_cand and ai_should_exercise_rtm(db, room, rule, rtm_cand, sp, clearing_price):
                    rtm_cand.rtm_cards_remaining = max(0, rtm_cand.rtm_cards_remaining - 1)
                    winner_team = rtm_cand
                    acq_type = "rtm"
                    rtm_claimer = rtm_cand

            record_purchase_fn(
                db=db,
                room=room,
                sp=sp,
                winner=winner_team,
                price=clearing_price,
                acquisition_type=acq_type,
                highest_bidder=best_team,
                rtm_claimer=rtm_claimer,
            )
            added_by_team[winner_team.historical_code] = added_by_team.get(winner_team.historical_code, 0) + 1
            total_added += 1

    completed_teams = []
    for t in teams:
        c = get_team_squad_counts(db, room.id, t.id)
        completed_teams.append(
            {
                "code": t.historical_code,
                "added": added_by_team.get(t.historical_code, 0),
                "squad_size": c["total"],
                "overseas_count": c["overseas"],
                "remaining_purse": round(t.remaining_purse, 2),
            }
        )

    return {
        "active": False,
        "completed": True,
        "total_added": total_added,
        "total_teams": len(teams),
        "completed_teams": completed_teams,
    }
