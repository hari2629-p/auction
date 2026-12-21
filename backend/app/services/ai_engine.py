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
    get_min_player_base_price,
    get_next_valid_bid,
    get_team_squad_counts,
    min_reserve_needed,
    validate_bid,
)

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
    "aggressive": {"global": 1.18, "star_bonus": 1.15, "BAT": 1.05, "WK": 1.05, "AR": 1.08, "BOWL": 1.02, "max_purse_share": 0.44},
    "economical": {"global": 0.84, "star_bonus": 0.92, "BAT": 1.00, "WK": 1.00, "AR": 1.05, "BOWL": 1.00, "max_purse_share": 0.28},
    "balanced": {"global": 1.00, "star_bonus": 1.02, "BAT": 1.02, "WK": 1.04, "AR": 1.06, "BOWL": 1.04, "max_purse_share": 0.34},
    "star_collector": {"global": 1.06, "star_bonus": 1.28, "BAT": 1.10, "WK": 1.08, "AR": 1.12, "BOWL": 0.96, "max_purse_share": 0.48},
    "bowling_specialist": {"global": 0.98, "star_bonus": 1.00, "BAT": 0.90, "WK": 0.98, "AR": 1.08, "BOWL": 1.24, "max_purse_share": 0.36},
    "batting_specialist": {"global": 0.98, "star_bonus": 1.04, "BAT": 1.24, "WK": 1.14, "AR": 1.06, "BOWL": 0.88, "max_purse_share": 0.36},
}

DIFFICULTY_PROFILES = {
    "easy": {"valuation_noise": 0.20, "discipline": 0.78, "bid_probability": 0.62},
    "medium": {"valuation_noise": 0.11, "discipline": 0.92, "bid_probability": 0.82},
    "hard": {"valuation_noise": 0.05, "discipline": 1.04, "bid_probability": 0.94},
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
    # ~35% of AI teams tactically sit out non-urgent lots so only 2-4 true suitors contest
    tactical_interest = rng.random()
    if role_count >= 1 and tactical_interest < 0.35:
        return round(sp.base_price * 0.9, 2)

    noise = 1.0 + rng.uniform(-diff["valuation_noise"], diff["valuation_noise"])

    raw_val = base_anchor * personality["global"] * personality.get(role, 1.0) * need_mult * star_mult * stage_mult * os_mult * noise

    # Purse protection & budget pacing per remaining slot
    min_base = get_min_player_base_price(rule.currency)
    reserve = min_reserve_needed(counts["total"], room.effective_min_squad, min_base)
    hard_cap = max(0.0, team.remaining_purse - reserve)
    remaining_needed = max(1, room.effective_min_squad - counts["total"])
    budget_pace_cap = (hard_cap / remaining_needed) * (2.3 if is_star else 1.55)
    soft_cap = team.starting_purse * personality["max_purse_share"] * diff["discipline"]

    # If the team still has lots of purse late in the auction, relax pace cap slightly
    if progress > 0.65 and counts["total"] < max(3, room.effective_min_squad):
        budget_pace_cap = max(budget_pace_cap, hard_cap * 0.70)

    final_max = min(raw_val, hard_cap, max(sp.base_price, soft_cap), max(sp.base_price * 1.5, budget_pace_cap))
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

    # Realistic pass chance when very close to ceiling
    willing.sort(key=lambda pair: pair[0], reverse=True)
    top_score, chosen = willing[0]
    if top_score < 0.12 and random.random() > diff["bid_probability"]:
        return None

    # Tactical jump bid when significantly below AI valuation to avoid 40 tiny +25L ticks
    max_val = compute_ai_valuation(db, room, rule, chosen, sp)
    bid_to_place = next_bid
    if has_bid and max_val > next_bid * 1.45 and chosen.ai_personality in ("aggressive", "star_collector", "balanced"):
        from app.services.rule_engine import get_bid_increment
        step = get_bid_increment(next_bid, rule)
        jump_candidate = round(next_bid + step * (2 if chosen.ai_personality == "balanced" else 3), 2)
        if jump_candidate <= max_val * 0.85 and validate_bid(db, room, rule, chosen, sp, jump_candidate).ok:
            bid_to_place = jump_candidate

    return chosen, bid_to_place


def ai_should_exercise_rtm(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    team: AuctionTeam,
    sp: SeasonPlayer,
    current_bid: float,
) -> bool:
    if not (team.is_ai or team.is_disconnected_ai_takeover):
        return False
    max_val = compute_ai_valuation(db, room, rule, team, sp)
    # Franchises love retaining former stars slightly above pure auction valuation
    return current_bid <= max_val * 1.10 and team.remaining_purse >= current_bid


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
    if next_bid <= max_val * 1.05 and winning_team.remaining_purse >= next_bid:
        return next_bid
    return None
