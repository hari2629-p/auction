"""Authoritative IPL auction state machine.

Handles retentions, lot progression, bidding, RTM (classic + 2025 final counter-bid),
pause/resume, unsold re-auction, purse deduction, allocation, and full state serialization.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.config import DEFAULT_RTM_TIMER_SECONDS
from app.db.models import (
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    Bid,
    Retention,
    SeasonPlayer,
)
from app.services.ai_engine import PERSONALITY_LABELS
from app.services.evaluation_engine import evaluate_room
from app.services.rule_engine import (
    find_rtm_eligible_team,
    format_money,
    get_next_valid_bid,
    get_team_squad_counts,
    validate_bid,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def append_event(room: AuctionRoom, kind: str, message: str, meta: Optional[dict] = None) -> None:
    log = list(room.event_log_json or [])
    log.append(
        {
            "ts": utcnow().isoformat(),
            "kind": kind,
            "message": message,
            "meta": meta or {},
        }
    )
    room.event_log_json = log[-80:]


def apply_retentions_to_room(db: Session, room: AuctionRoom) -> list[dict]:
    """Apply historically applicable retentions for the room's season once."""
    if not room.enable_retentions:
        return []
    existing = (
        db.query(AuctionPurchase)
        .filter(
            AuctionPurchase.room_id == room.id,
            AuctionPurchase.acquisition_type.in_(["retained", "draft"]),
        )
        .count()
    )
    if existing > 0:
        return []

    retentions = (
        db.query(Retention)
        .filter(Retention.season_id == room.season_id)
        .order_by(Retention.team_id, Retention.retention_slot)
        .all()
    )
    applied: list[dict] = []
    rule: AuctionRule = room.season.rules
    for ret in retentions:
        team = (
            db.query(AuctionTeam)
            .filter(AuctionTeam.room_id == room.id, AuctionTeam.team_id == ret.team_id)
            .first()
        )
        sp = (
            db.query(SeasonPlayer)
            .filter(SeasonPlayer.season_id == room.season_id, SeasonPlayer.player_id == ret.player_id)
            .first()
        )
        if not team or not sp:
            continue
        cost = ret.cost
        if room.purse_mode == "scaled" and rule.total_purse > 0:
            cost = round(cost * (team.starting_purse / rule.total_purse), 2)
        if cost > team.remaining_purse:
            continue

        acq_type = "draft" if ret.is_draft_pick else "retained"
        db.add(
            AuctionPurchase(
                room_id=room.id,
                auction_team_id=team.id,
                season_player_id=sp.id,
                player_id=ret.player_id,
                price=cost,
                acquisition_type=acq_type,
                round_number=0,
            )
        )
        team.remaining_purse = round(team.remaining_purse - cost, 2)
        team.retentions_count += 1
        applied.append(
            {
                "team_code": team.historical_code,
                "player_name": sp.player.full_name,
                "cost": cost,
                "type": acq_type,
            }
        )
        append_event(
            room,
            "retention",
            f"{team.historical_code} {acq_type} {sp.player.full_name} for {format_money(cost, rule.currency)}",
        )
    db.flush()
    return applied


def build_lot_queue(db: Session, room: AuctionRoom) -> list[int]:
    """Return dynamically shuffled season_player_ids grouped by marquee tier so every auction feels fresh."""
    import random

    acquired_ids = {
        p.season_player_id
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    players = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
        )
        .order_by(SeasonPlayer.lot_order, SeasonPlayer.id)
        .all()
    )
    eligible = [sp for sp in players if sp.id not in acquired_ids]
    marquee = [sp.id for sp in eligible if "marquee" in (sp.lot_set or "").lower()]
    mid_tier = [sp.id for sp in eligible if "marquee" not in (sp.lot_set or "").lower() and "uncapped" not in (sp.lot_set or "").lower()]
    uncapped = [sp.id for sp in eligible if "uncapped" in (sp.lot_set or "").lower()]

    rng = random.Random(f"{room.id}:{room.room_code}")
    rng.shuffle(marquee)
    rng.shuffle(mid_tier)
    rng.shuffle(uncapped)
    return marquee + mid_tier + uncapped


def start_auction(db: Session, room: AuctionRoom) -> AuctionRoom:
    if room.status == "live":
        return room
    if room.status == "completed":
        raise ValueError("Auction is already completed.")

    apply_retentions_to_room(db, room)
    queue = build_lot_queue(db, room)
    if not queue:
        raise ValueError("No eligible auction players remain for this season.")

    rule: AuctionRule = room.season.rules
    room.effective_min_squad = 15
    room.effective_max_squad = max(15, rule.max_squad_size)

    room.lot_queue_json = queue
    room.unsold_ids_json = []
    room.current_lot_index = 0
    room.round_number = 1
    room.status = "live"
    room.started_at = utcnow()
    append_event(room, "system", f"IPL {room.season.year} auction started! {len(queue)} players in the pool.")
    open_current_lot(db, room)
    db.commit()
    db.refresh(room)
    return room


def open_current_lot(db: Session, room: AuctionRoom) -> Optional[SeasonPlayer]:
    queue = room.lot_queue_json or []
    if room.current_lot_index >= len(queue):
        return None
    sp_id = queue[room.current_lot_index]
    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == sp_id).first()
    if not sp:
        return None

    rule: AuctionRule = room.season.rules
    room.current_season_player_id = sp.id
    room.current_bid = None
    room.current_bidder_auction_team_id = None
    room.rtm_eligible_auction_team_id = None
    room.rtm_original_bid = None
    room.rtm_counter_bid = None
    room.lot_phase = "bidding"
    room.paused_remaining_seconds = None
    room.timer_ends_at = utcnow() + timedelta(seconds=room.bid_timer_seconds)
    append_event(
        room,
        "lot_open",
        f"Lot #{room.current_lot_index + 1}: {sp.player.full_name} ({sp.player.primary_role}) — Base price {format_money(sp.base_price, rule.currency)}",
        {"season_player_id": sp.id},
    )
    return sp


def place_bid(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    proposed_amount: Optional[float] = None,
    is_ai: bool = False,
) -> tuple[bool, str, Optional[float]]:
    if not room.current_season_player_id:
        return False, "No active player on the block.", None

    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    if not sp:
        return False, "Active player not found.", None

    rule: AuctionRule = room.season.rules
    check = validate_bid(db, room, rule, team, sp, proposed_amount)
    if not check.ok:
        return False, check.reason, None

    has_bid = room.current_bidder_auction_team_id is not None
    bid_amount = (
        round(float(proposed_amount), 2)
        if proposed_amount is not None
        else get_next_valid_bid(room.current_bid, sp.base_price, has_bid, rule)
    )

    room.current_bid = bid_amount
    room.current_bidder_auction_team_id = team.id
    room.timer_ends_at = utcnow() + timedelta(seconds=room.bid_timer_seconds)

    db.add(
        Bid(
            room_id=room.id,
            season_player_id=sp.id,
            auction_team_id=team.id,
            amount=bid_amount,
            bid_type="bid",
            is_ai=is_ai,
        )
    )
    append_event(
        room,
        "bid",
        f"{team.historical_code} bids {format_money(bid_amount, rule.currency)} for {sp.player.full_name}" + (" (AI)" if is_ai else ""),
        {"team_code": team.historical_code, "amount": bid_amount, "is_ai": is_ai},
    )
    db.commit()
    return True, "Bid placed", bid_amount


def _finalize_sale(
    db: Session,
    room: AuctionRoom,
    sp: SeasonPlayer,
    winner: AuctionTeam,
    price: float,
    acquisition_type: str = "auction",
) -> None:
    rule: AuctionRule = room.season.rules
    # Guard against double-purchase at application layer in addition to DB unique constraint
    existing = (
        db.query(AuctionPurchase)
        .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.season_player_id == sp.id)
        .first()
    )
    if existing:
        return

    db.add(
        AuctionPurchase(
            room_id=room.id,
            auction_team_id=winner.id,
            season_player_id=sp.id,
            player_id=sp.player_id,
            price=round(price, 2),
            acquisition_type=acquisition_type,
            round_number=room.round_number,
        )
    )
    winner.remaining_purse = round(max(0.0, winner.remaining_purse - price), 2)
    room.lot_phase = "sold"
    room.timer_ends_at = utcnow() + timedelta(seconds=3.0)
    label = "via RTM!" if acquisition_type == "rtm" else "SOLD!"
    append_event(
        room,
        "sold",
        f"{sp.player.full_name} {label} → {winner.historical_code} for {format_money(price, rule.currency)}",
        {"team_code": winner.historical_code, "price": price, "acquisition_type": acquisition_type},
    )


def close_current_lot(db: Session, room: AuctionRoom) -> str:
    """Close bidding on the current lot. Triggers RTM pending if eligible, else SOLD/UNSOLD."""
    if room.lot_phase != "bidding" or not room.current_season_player_id:
        return room.lot_phase

    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    if not sp:
        return "idle"

    rule: AuctionRule = room.season.rules
    if room.current_bidder_auction_team_id is None or room.current_bid is None:
        unsold = list(room.unsold_ids_json or [])
        if sp.id not in unsold:
            unsold.append(sp.id)
        room.unsold_ids_json = unsold
        room.lot_phase = "unsold"
        room.timer_ends_at = utcnow() + timedelta(seconds=2.0)
        append_event(room, "unsold", f"{sp.player.full_name} goes UNSOLD.", {"season_player_id": sp.id})
        db.commit()
        return "unsold"

    winner = db.query(AuctionTeam).filter(AuctionTeam.id == room.current_bidder_auction_team_id).first()
    if not winner:
        return "idle"

    rtm_team = find_rtm_eligible_team(db, room, rule, sp, winner, room.current_bid)
    if rtm_team:
        room.lot_phase = "rtm_pending"
        room.rtm_eligible_auction_team_id = rtm_team.id
        room.rtm_original_bid = room.current_bid
        room.timer_ends_at = utcnow() + timedelta(seconds=DEFAULT_RTM_TIMER_SECONDS)
        append_event(
            room,
            "rtm_prompt",
            f"RTM window! {rtm_team.historical_code} may match {winner.historical_code}'s bid of {format_money(room.current_bid, rule.currency)} for {sp.player.full_name}.",
            {"rtm_team_code": rtm_team.historical_code, "amount": room.current_bid},
        )
        db.commit()
        return "rtm_pending"

    _finalize_sale(db, room, sp, winner, room.current_bid, "auction")
    db.commit()
    return "sold"


def resolve_rtm_decision(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    exercise_rtm: bool,
    is_ai: bool = False,
) -> tuple[bool, str]:
    """Original franchise chooses to match (exercise) or decline RTM."""
    if room.lot_phase not in ("rtm_pending", "rtm_final_match"):
        return False, "No RTM decision is currently pending."
    if room.rtm_eligible_auction_team_id != team.id:
        return False, "Your franchise does not hold RTM rights for this player."

    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    winner = db.query(AuctionTeam).filter(AuctionTeam.id == room.current_bidder_auction_team_id).first()
    rule: AuctionRule = room.season.rules
    if not sp or not winner:
        return False, "Lot state invalid."

    current_price = float(room.current_bid or sp.base_price)

    if not exercise_rtm:
        db.add(
            Bid(
                room_id=room.id,
                season_player_id=sp.id,
                auction_team_id=team.id,
                amount=current_price,
                bid_type="rtm_decline",
                is_ai=is_ai,
            )
        )
        append_event(room, "rtm_decline", f"{team.historical_code} declines RTM on {sp.player.full_name}.")
        _finalize_sale(db, room, sp, winner, current_price, "auction")
        db.commit()
        return True, "RTM declined; sold to highest bidder."

    # Validate purse & card count
    if team.rtm_cards_remaining <= 0:
        return False, "No RTM cards remaining."
    if team.remaining_purse + 1e-6 < current_price:
        return False, "Insufficient purse to match bid via RTM."

    # In 2025+ updated RTM rule, after initial RTM match, winning bidder gets ONE final raise opportunity
    if room.lot_phase == "rtm_pending" and rule.rtm_final_counter_bid_allowed:
        room.lot_phase = "rtm_counter"
        room.timer_ends_at = utcnow() + timedelta(seconds=DEFAULT_RTM_TIMER_SECONDS)
        db.add(
            Bid(
                room_id=room.id,
                season_player_id=sp.id,
                auction_team_id=team.id,
                amount=current_price,
                bid_type="rtm_match",
                is_ai=is_ai,
            )
        )
        append_event(
            room,
            "rtm_counter_prompt",
            f"{team.historical_code} exercises RTM! Under IPL {room.season.year} rules, {winner.historical_code} gets one final raise opportunity.",
        )
        db.commit()
        return True, "RTM matched; awaiting final counter-bid."

    # Classic RTM (2014/2018) OR final match after 2025 counter-bid
    team.rtm_cards_remaining = max(0, team.rtm_cards_remaining - 1)
    db.add(
        Bid(
            room_id=room.id,
            season_player_id=sp.id,
            auction_team_id=team.id,
            amount=current_price,
            bid_type="rtm_match",
            is_ai=is_ai,
        )
    )
    _finalize_sale(db, room, sp, team, current_price, "rtm")
    db.commit()
    return True, f"RTM exercised by {team.historical_code}."


def resolve_rtm_counter(
    db: Session,
    room: AuctionRoom,
    winning_team: AuctionTeam,
    raise_amount: Optional[float] = None,
    is_ai: bool = False,
) -> tuple[bool, str]:
    """2025+ RTM rule: highest bidder either raises once or passes (letting RTM team win at original bid)."""
    if room.lot_phase != "rtm_counter":
        return False, "No RTM counter-bid window is active."
    if room.current_bidder_auction_team_id != winning_team.id:
        return False, "Only the highest bidder may make the final counter-bid."

    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    rtm_team = db.query(AuctionTeam).filter(AuctionTeam.id == room.rtm_eligible_auction_team_id).first()
    rule: AuctionRule = room.season.rules
    if not sp or not rtm_team:
        return False, "Lot state invalid."

    if raise_amount is None:
        # Pass on raising -> RTM team gets player at original bid
        rtm_team.rtm_cards_remaining = max(0, rtm_team.rtm_cards_remaining - 1)
        append_event(room, "rtm_pass", f"{winning_team.historical_code} holds final bid; {rtm_team.historical_code} claims {sp.player.full_name} via RTM.")
        _finalize_sale(db, room, sp, rtm_team, float(room.current_bid or sp.base_price), "rtm")
        db.commit()
        return True, "Counter-bid passed; RTM team acquires player."

    min_raise = get_next_valid_bid(room.current_bid, sp.base_price, True, rule)
    new_bid = round(float(raise_amount), 2)
    if new_bid < min_raise:
        return False, f"Counter-bid must be at least {format_money(min_raise, rule.currency)}."
    if new_bid > winning_team.remaining_purse + 1e-6:
        return False, "Insufficient purse for final counter-bid."

    room.current_bid = new_bid
    room.rtm_counter_bid = new_bid
    db.add(
        Bid(
            room_id=room.id,
            season_player_id=sp.id,
            auction_team_id=winning_team.id,
            amount=new_bid,
            bid_type="rtm_counter",
            is_ai=is_ai,
        )
    )
    append_event(
        room,
        "rtm_counter",
        f"{winning_team.historical_code} raises final counter-bid to {format_money(new_bid, rule.currency)}! {rtm_team.historical_code} must match or decline.",
    )
    if rtm_team.remaining_purse + 1e-6 < new_bid:
        append_event(room, "rtm_decline", f"{rtm_team.historical_code} cannot afford {format_money(new_bid, rule.currency)}.")
        _finalize_sale(db, room, sp, winning_team, new_bid, "auction")
    else:
        room.lot_phase = "rtm_final_match"
        room.timer_ends_at = utcnow() + timedelta(seconds=DEFAULT_RTM_TIMER_SECONDS)
    db.commit()
    return True, "Final counter-bid placed."


def advance_to_next_lot(db: Session, room: AuctionRoom) -> str:
    """Move to the next lot, launch accelerated unsold round (once), or complete & evaluate."""
    queue = room.lot_queue_json or []
    next_index = room.current_lot_index + 1

    if next_index < len(queue):
        room.current_lot_index = next_index
        open_current_lot(db, room)
        db.commit()
        return "live"

    # Optionally run 1 accelerated round for unsold players
    unsold = list(room.unsold_ids_json or [])
    if room.round_number == 1 and unsold:
        room.round_number = 2
        room.lot_queue_json = unsold
        room.unsold_ids_json = []
        room.current_lot_index = 0
        append_event(room, "system", f"Accelerated Round 2: {len(unsold)} unsold player(s) return to the block.")
        open_current_lot(db, room)
        db.commit()
        return "live"

    # Never auto-complete the auction; wait for the host to explicitly end it
    room.status = "paused"
    room.lot_phase = "pool_exhausted"
    room.current_season_player_id = None
    room.current_bid = None
    room.current_bidder_auction_team_id = None
    room.timer_ends_at = None
    room.paused_remaining_seconds = None
    append_event(
        room,
        "system",
        "All players in the pool have been auctioned. Waiting for the host to end the auction.",
    )
    db.commit()
    return "paused"


def complete_auction(db: Session, room: AuctionRoom) -> str:
    room.status = "completed"
    room.lot_phase = "completed"
    room.timer_ends_at = None
    room.completed_at = utcnow()
    append_event(room, "system", "Auction concluded! Evaluating squads using actual season statistics...")
    db.commit()
    evaluate_room(db, room)
    return "completed"


def pause_auction(db: Session, room: AuctionRoom) -> None:
    if room.status != "live":
        return
    now = utcnow()
    end = _ensure_aware(room.timer_ends_at)
    remaining = max(1.0, (end - now).total_seconds()) if end else float(room.bid_timer_seconds)
    room.paused_remaining_seconds = remaining
    room.status = "paused"
    room.timer_ends_at = None
    append_event(room, "system", "Auction paused by auctioneer.")
    db.commit()


def resume_auction(db: Session, room: AuctionRoom) -> None:
    if room.status != "paused" or room.lot_phase == "pool_exhausted":
        return
    remaining = float(room.paused_remaining_seconds or room.bid_timer_seconds)
    room.status = "live"
    room.timer_ends_at = utcnow() + timedelta(seconds=remaining)
    room.paused_remaining_seconds = None
    append_event(room, "system", "Auction resumed by auctioneer.")
    db.commit()


def _build_lot_forecast(sp: SeasonPlayer, team_payloads: list[dict], rule: AuctionRule) -> dict:
    """Compute a live, non-spoiler scouting forecast & likely contender list for the active lot."""
    role = sp.player.primary_role
    is_os = sp.player.is_overseas
    base = float(sp.base_price)

    contenders = []
    for t in team_payloads:
        if t["remaining_purse"] < base:
            continue
        if is_os and t["overseas_count"] >= rule.max_overseas_in_squad:
            continue
        if t["vacant_slots"] <= 0:
            continue
        role_cnt = t["roles"].get(role, 0)
        need_score = (3 - min(3, role_cnt)) * 30 + (t["remaining_purse"] / max(1.0, t["starting_purse"])) * 40
        reason = f"Needs {role}" if role_cnt == 0 else (f"Depth {role}" if role_cnt == 1 else "High Purse")
        contenders.append(
            {
                "code": t["code"],
                "primary_color": t["primary_color"],
                "reason": reason,
                "score": need_score,
            }
        )

    contenders.sort(key=lambda c: c["score"], reverse=True)
    top_contenders = [{"code": c["code"], "primary_color": c["primary_color"], "reason": c["reason"]} for c in contenders[:3]]

    hint = float(sp.expected_value_hint or (base * 2.2))
    pred_min = round(max(base, hint * 0.55), 2)
    pred_max = round(max(base * 1.5, hint * 0.95), 2)
    demand = "Hot" if (hint >= base * 3.5 or len(contenders) >= 6) else ("Moderate" if len(contenders) >= 3 else "Value")

    return {
        "predicted_min": pred_min,
        "predicted_max": pred_max,
        "demand_level": demand,
        "contenders": top_contenders,
    }


def serialize_room_state(db: Session, room: AuctionRoom) -> dict:
    rule: AuctionRule = room.season.rules
    participants = sorted(room.participants, key=lambda p: p.joined_at)
    teams = sorted(room.auction_teams, key=lambda t: t.id)

    all_purchases = db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    purchases_by_team: dict[int, list[dict]] = {t.id: [] for t in teams}
    for pur in all_purchases:
        sp = pur.season_player
        pl = pur.player
        st = sp.stats
        purchases_by_team.setdefault(pur.auction_team_id, []).append(
            {
                "id": pur.id,
                "season_player_id": sp.id,
                "player_id": pl.id,
                "full_name": pl.full_name,
                "nationality": pl.nationality,
                "is_overseas": pl.is_overseas,
                "primary_role": pl.primary_role,
                "sub_role": pl.sub_role,
                "is_opener": sp.is_opener,
                "is_finisher": sp.is_finisher,
                "powerplay_bowler": sp.powerplay_bowler,
                "death_bowler": sp.death_bowler,
                "price": round(pur.price, 2),
                "acquisition_type": pur.acquisition_type,
                "stats_available": bool(st and st.stats_available),
            }
        )

    team_payloads = []
    for t in teams:
        counts = get_team_squad_counts(db, room.id, t.id)
        team_payloads.append(
            {
                "id": t.id,
                "team_id": t.team_id,
                "code": t.historical_code,
                "name": t.historical_name,
                "primary_color": t.team.primary_color,
                "secondary_color": t.team.secondary_color,
                "accent_color": t.team.accent_color,
                "participant_id": t.participant_id,
                "owner_name": t.participant.display_name if t.participant else f"AI ({PERSONALITY_LABELS.get(t.ai_personality, t.ai_personality)})",
                "is_ai": t.is_ai,
                "ai_personality": t.ai_personality,
                "ai_personality_label": PERSONALITY_LABELS.get(t.ai_personality, t.ai_personality),
                "is_disconnected_ai_takeover": t.is_disconnected_ai_takeover,
                "starting_purse": round(t.starting_purse, 2),
                "remaining_purse": round(t.remaining_purse, 2),
                "spent": round(t.starting_purse - t.remaining_purse, 2),
                "rtm_cards_remaining": t.rtm_cards_remaining,
                "retentions_count": t.retentions_count,
                "squad_count": counts["total"],
                "overseas_count": counts["overseas"],
                "roles": counts["roles"],
                "vacant_slots": max(0, room.effective_max_squad - counts["total"]),
                "purchases": purchases_by_team.get(t.id, []),
            }
        )

    current_lot = None
    if room.current_season_player_id:
        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
        if sp:
            pl = sp.player
            has_bid = room.current_bidder_auction_team_id is not None
            next_bid = get_next_valid_bid(room.current_bid, sp.base_price, has_bid, rule)
            prev_team_code = sp.previous_team.code if sp.previous_team else None
            st = sp.stats
            current_lot = {
                "season_player_id": sp.id,
                "player_id": pl.id,
                "full_name": pl.full_name,
                "nationality": pl.nationality,
                "is_overseas": pl.is_overseas,
                "primary_role": pl.primary_role,
                "sub_role": pl.sub_role,
                "batting_style": pl.batting_style,
                "bowling_style": pl.bowling_style,
                "photo_url": pl.photo_url,
                "lot_set": sp.lot_set,
                "base_price": round(sp.base_price, 2),
                "is_opener": sp.is_opener,
                "is_finisher": sp.is_finisher,
                "powerplay_bowler": sp.powerplay_bowler,
                "death_bowler": sp.death_bowler,
                "rtm_eligible": bool(sp.rtm_eligible and rule.rtm_enabled and room.enable_rtm),
                "previous_team_code": prev_team_code,
                "next_valid_bid": next_bid,
                "current_bid": round(room.current_bid, 2) if room.current_bid is not None else None,
                "current_bidder_team_id": room.current_bidder_auction_team_id,
                "rtm_eligible_auction_team_id": room.rtm_eligible_auction_team_id,
                "rtm_original_bid": room.rtm_original_bid,
                "rtm_counter_bid": room.rtm_counter_bid,
                "stats": (
                    {
                        "matches": st.matches,
                        "runs": st.runs,
                        "batting_average": st.batting_average,
                        "strike_rate": st.strike_rate,
                        "highest_score": st.highest_score,
                        "hundreds": st.hundreds,
                        "fifties": st.fifties,
                        "wickets": st.wickets,
                        "economy": st.economy,
                        "bowling_average": st.bowling_average,
                        "best_bowling": st.best_bowling,
                        "stats_available": True,
                    }
                    if (st and st.stats_available)
                    else {"stats_available": False}
                ),
                "forecast": _build_lot_forecast(sp, team_payloads, rule),
            }

    remaining_sec = None
    if room.status == "paused" and room.paused_remaining_seconds is not None:
        remaining_sec = round(max(0.0, room.paused_remaining_seconds), 1)
    elif room.timer_ends_at:
        remaining_sec = round(max(0.0, (_ensure_aware(room.timer_ends_at) - utcnow()).total_seconds()), 1)

    # Bot Auctioneer live call
    auctioneer_call = "Auctioneer Bot: Standing by."
    if room.status == "paused":
        auctioneer_call = "Auctioneer Bot: Auction paused by host."
    elif room.lot_phase == "sold":
        auctioneer_call = "Auctioneer Bot: HAMMER DROPPED — SOLD!"
    elif room.lot_phase == "unsold":
        auctioneer_call = "Auctioneer Bot: No takers — UNSOLD."
    elif room.lot_phase in ("rtm_pending", "rtm_final_match"):
        auctioneer_call = "Auctioneer Bot: RTM Window open — awaiting franchise match decision."
    elif room.lot_phase == "rtm_counter":
        auctioneer_call = "Auctioneer Bot: Final Counter-Bid opportunity!"
    elif room.lot_phase == "bidding" and current_lot:
        if room.hammer_mode == "manual" and remaining_sec is not None and remaining_sec <= 0.0:
            auctioneer_call = "Auctioneer Bot: Going twice! Holding lot until Host drops the hammer."
        elif remaining_sec is not None and remaining_sec <= 2.5:
            auctioneer_call = "Auctioneer Bot: Going twice! Last call!"
        elif remaining_sec is not None and remaining_sec <= 5.0:
            auctioneer_call = "Auctioneer Bot: Going once…"
        elif current_lot["current_bid"] is not None:
            auctioneer_call = f"Auctioneer Bot: Current bid {format_money(current_lot['current_bid'], rule.currency)} — any advance?"
        else:
            auctioneer_call = f"Auctioneer Bot: Opening at base price {format_money(current_lot['base_price'], rule.currency)}!"

    # Active lot bidding war timeline (last 8 bids on current lot)
    recent_bids: list[dict] = []
    if room.current_season_player_id:
        lot_bids = (
            db.query(Bid)
            .filter(
                Bid.room_id == room.id,
                Bid.season_player_id == room.current_season_player_id,
            )
            .order_by(Bid.id.desc())
            .limit(8)
            .all()
        )
        team_map = {t.id: t for t in teams}
        for b in lot_bids:
            bt = team_map.get(b.auction_team_id)
            recent_bids.append(
                {
                    "id": b.id,
                    "team_code": bt.historical_code if bt else "?",
                    "team_color": bt.team.primary_color if bt else "#64748b",
                    "amount": round(b.amount, 2),
                    "bid_type": b.bid_type,
                    "is_ai": b.is_ai,
                }
            )

    # Next 10 upcoming lots so managers can plan purse strategy
    upcoming_lots: list[dict] = []
    queue = room.lot_queue_json or []
    next_slice = queue[room.current_lot_index + 1 : room.current_lot_index + 11]
    if next_slice:
        upcoming_sps = (
            db.query(SeasonPlayer)
            .filter(SeasonPlayer.id.in_(next_slice))
            .all()
        )
        sp_by_id = {sp.id: sp for sp in upcoming_sps}
        for sp_id in next_slice:
            sp_item = sp_by_id.get(sp_id)
            if not sp_item:
                continue
            upcoming_lots.append(
                {
                    "season_player_id": sp_item.id,
                    "full_name": sp_item.player.full_name,
                    "primary_role": sp_item.player.primary_role,
                    "is_overseas": sp_item.player.is_overseas,
                    "base_price": round(sp_item.base_price, 2),
                    "rtm_eligible": bool(sp_item.rtm_eligible and rule.rtm_enabled and room.enable_rtm),
                    "previous_team_code": sp_item.previous_team.code if sp_item.previous_team else None,
                }
            )

    return {
        "id": room.id,
        "room_code": room.room_code,
        "name": room.name,
        "status": room.status,
        "season": {
            "id": room.season.id,
            "year": room.season.year,
            "name": room.season.name,
            "auction_format": room.season.auction_format,
            "currency": rule.currency,
            "data_status": room.season.data_status,
            "source_name": room.season.source_name,
        },
        "rules": {
            "currency": rule.currency,
            "total_purse": rule.total_purse,
            "min_squad_size": rule.min_squad_size,
            "max_squad_size": rule.max_squad_size,
            "max_overseas_in_squad": rule.max_overseas_in_squad,
            "max_overseas_in_xi": rule.max_overseas_in_xi,
            "rtm_enabled": rule.rtm_enabled,
            "rtm_final_counter_bid_allowed": rule.rtm_final_counter_bid_allowed,
            "impact_player_enabled": rule.impact_player_enabled,
            "icon_player_rule": rule.icon_player_rule,
            "special_notes": rule.special_notes,
        },
        "settings": {
            "ai_difficulty": room.ai_difficulty,
            "hammer_mode": room.hammer_mode,
            "bid_timer_seconds": room.bid_timer_seconds,
            "enable_retentions": room.enable_retentions,
            "enable_rtm": room.enable_rtm,
            "purse_mode": room.purse_mode,
            "effective_min_squad": room.effective_min_squad,
            "effective_max_squad": room.effective_max_squad,
            "weights": room.weights_json,
        },
        "host_participant_id": room.host_participant_id,
        "participants": [
            {
                "id": p.id,
                "display_name": p.display_name,
                "is_host": p.is_host,
                "is_ready": p.is_ready,
                "is_connected": p.is_connected,
                "selected_team_id": next((t.id for t in teams if t.participant_id == p.id), None),
                "selected_team_code": next((t.historical_code for t in teams if t.participant_id == p.id), None),
            }
            for p in participants
        ],
        "teams": team_payloads,
        "auction": {
            "round_number": room.round_number,
            "lot_phase": room.lot_phase,
            "current_lot_index": room.current_lot_index,
            "total_lots": len(room.lot_queue_json or []),
            "unsold_count": len(room.unsold_ids_json or []),
            "timer_seconds_remaining": remaining_sec,
            "auctioneer_call": auctioneer_call,
            "current_lot": current_lot,
            "recent_bids": recent_bids,
            "upcoming_lots": upcoming_lots,
        },
        "events": list(room.event_log_json or [])[-30:],
        "server_time": utcnow().isoformat(),
    }
