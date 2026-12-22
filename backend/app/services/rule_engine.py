"""Season-specific IPL auction rule engine.

All validation is authoritative on the backend; the frontend never decides legality.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    SeasonPlayer,
)


@dataclass
class ValidationResult:
    ok: bool
    reason: str = ""
    code: str = "OK"


DEFAULT_INR_INCREMENTS = [
    {"up_to": 100.0, "step": 5.0},
    {"up_to": 200.0, "step": 10.0},
    {"up_to": 500.0, "step": 20.0},
    {"up_to": 999999.0, "step": 25.0},
]


def format_money(amount: float | None, currency: str = "INR") -> str:
    if amount is None:
        return "—"
    if currency == "USD":
        if amount >= 1000.0:
            return f"${amount / 1000.0:.2f}M"
        return f"${amount:.0f}K"
    if amount >= 100.0:
        return f"₹{amount / 100.0:.2f} Cr"
    return f"₹{amount:.0f} L"


def get_bid_increment(current_amount: float, rule: AuctionRule) -> float:
    tiers = rule.bid_increments_json or DEFAULT_INR_INCREMENTS
    for tier in tiers:
        if current_amount < float(tier["up_to"]):
            return float(tier["step"])
    return float(tiers[-1]["step"])


def get_next_valid_bid(
    current_bid: Optional[float],
    base_price: float,
    has_bid: bool,
    rule: AuctionRule,
) -> float:
    if not has_bid or current_bid is None:
        return round(float(base_price), 2)
    step = get_bid_increment(current_bid, rule)
    return round(float(current_bid) + step, 2)


def get_team_squad_counts(db: Session, room_id: int, auction_team_id: int) -> dict:
    purchases = (
        db.query(AuctionPurchase)
        .filter(
            AuctionPurchase.room_id == room_id,
            AuctionPurchase.auction_team_id == auction_team_id,
        )
        .all()
    )
    overseas = 0
    roles = {"BAT": 0, "BOWL": 0, "AR": 0, "WK": 0}
    for p in purchases:
        if p.player.is_overseas:
            overseas += 1
        roles[p.player.primary_role] = roles.get(p.player.primary_role, 0) + 1
    return {
        "total": len(purchases),
        "overseas": overseas,
        "indian": len(purchases) - overseas,
        "roles": roles,
    }


def min_reserve_needed(
    current_squad_size: int,
    effective_min_squad: int,
    min_player_price: float,
) -> float:
    """Purse reserve required after buying 1 more player to still fill remaining minimum slots."""
    remaining_after_buy = max(0, effective_min_squad - (current_squad_size + 1))
    return round(remaining_after_buy * min_player_price, 2)


def get_min_player_base_price(currency: str) -> float:
    return 75.0 if currency == "USD" else 30.0


def validate_bid(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    team: AuctionTeam,
    sp: SeasonPlayer,
    proposed_amount: Optional[float] = None,
) -> ValidationResult:
    if room.status != "live" or room.lot_phase != "bidding":
        return ValidationResult(False, "Bidding is not currently open for this lot.", "LOT_CLOSED")

    if room.current_season_player_id != sp.id:
        return ValidationResult(False, "This player is not the active auction lot.", "WRONG_LOT")

    if not sp.is_auction_eligible:
        return ValidationResult(False, "This player is not eligible for auction.", "INELIGIBLE")

    already_sold = (
        db.query(AuctionPurchase)
        .filter(
            AuctionPurchase.room_id == room.id,
            AuctionPurchase.season_player_id == sp.id,
        )
        .first()
    )
    if already_sold:
        return ValidationResult(False, "Player has already been acquired in this room.", "DUPLICATE_PURCHASE")

    has_bid = room.current_bidder_auction_team_id is not None
    if has_bid and room.current_bidder_auction_team_id == team.id:
        return ValidationResult(False, "Your franchise already holds the highest bid.", "ALREADY_HIGHEST")

    min_next = get_next_valid_bid(room.current_bid, sp.base_price, has_bid, rule)
    bid_amount = round(float(proposed_amount), 2) if proposed_amount is not None else min_next

    if bid_amount < min_next:
        return ValidationResult(
            False,
            f"Bid must be at least {format_money(min_next, rule.currency)}.",
            "BID_TOO_LOW",
        )

    if bid_amount > team.remaining_purse + 1e-6:
        return ValidationResult(
            False,
            f"Insufficient purse ({format_money(team.remaining_purse, rule.currency)} available).",
            "INSUFFICIENT_PURSE",
        )

    counts = get_team_squad_counts(db, room.id, team.id)
    if counts["total"] >= room.effective_max_squad:
        return ValidationResult(
            False,
            f"Squad limit reached ({room.effective_max_squad} players max).",
            "SQUAD_FULL",
        )

    if sp.player.is_overseas and counts["overseas"] >= rule.max_overseas_in_squad:
        return ValidationResult(
            False,
            f"Overseas squad cap reached ({rule.max_overseas_in_squad} max for IPL {room.season.year}).",
            "OVERSEAS_LIMIT",
        )

    reserve = min_reserve_needed(counts["total"], room.effective_min_squad, get_min_player_base_price(rule.currency))
    if bid_amount > team.remaining_purse - reserve + 1e-6 and counts["total"] < room.effective_min_squad:
        return ValidationResult(
            False,
            f"Must reserve {format_money(reserve, rule.currency)} for remaining minimum squad slots.",
            "RESERVE_VIOLATION",
        )

    return ValidationResult(True, "Valid bid", "OK")


def check_rtm_eligibility(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    sp: SeasonPlayer,
    winning_team: AuctionTeam,
    winning_bid: float,
) -> tuple[Optional[AuctionTeam], Optional[str]]:
    """Check RTM eligibility and return (eligible_team, None) or (None, ineligibility_reason_if_applicable)."""
    if not room.enable_rtm or not rule.rtm_enabled:
        return None, None
    if not sp.rtm_eligible or not sp.previous_team_id:
        return None, None

    candidate = (
        db.query(AuctionTeam)
        .filter(
            AuctionTeam.room_id == room.id,
            AuctionTeam.team_id == sp.previous_team_id,
        )
        .first()
    )
    if not candidate or candidate.id == winning_team.id or candidate.rtm_cards_remaining <= 0:
        return None, None

    if candidate.remaining_purse + 1e-6 < winning_bid:
        return None, f"{candidate.historical_code}: Insufficient purse to exercise RTM."

    counts = get_team_squad_counts(db, room.id, candidate.id)
    if counts["total"] >= room.effective_max_squad:
        return None, f"{candidate.historical_code}: Squad limit reached; cannot exercise RTM."
    if sp.player.is_overseas and counts["overseas"] >= rule.max_overseas_in_squad:
        return None, f"{candidate.historical_code}: Overseas squad cap reached; cannot exercise RTM."

    return candidate, None


def find_rtm_eligible_team(
    db: Session,
    room: AuctionRoom,
    rule: AuctionRule,
    sp: SeasonPlayer,
    winning_team: AuctionTeam,
    winning_bid: float,
) -> Optional[AuctionTeam]:
    """Return the AuctionTeam eligible to exercise RTM on this lot, or None."""
    team, _ = check_rtm_eligibility(db, room, rule, sp, winning_team, winning_bid)
    return team
