"""Pre-Auction Franchise Management, Dynamic Retention Policy, RTM Planning,
Marquee Player Pricing, and Authentic Historical Setup Service (Sections 17 & 18).
"""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionParticipant,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    Retention,
    Season,
    SeasonPlayer,
)
from app.services.evaluation_engine import score_player_performance
from app.services.rule_engine import get_min_player_base_price
from app.services.squad_analysis import get_detailed_role_labels


def get_season_retention_policy(season: Season, rule: AuctionRule) -> dict:
    """Return dynamic, season-specific retention & RTM rules without hardcoding one policy."""
    slabs = list(rule.retention_slabs_json or [])
    max_ret = int(rule.max_retentions or 0)
    # Historical overseas retention limits by season
    if season.year == 2018:
        max_os_ret = 2
    elif season.year == 2022:
        max_os_ret = 2
    elif season.year >= 2025:
        max_os_ret = max_ret
    else:
        max_os_ret = min(2, max_ret)

    return {
        "season_year": season.year,
        "auction_format": season.auction_format,
        "currency": rule.currency,
        "total_purse": rule.total_purse,
        "retention_allowed": max_ret > 0,
        "max_retentions": max_ret,
        "max_overseas_retentions": max_os_ret,
        "max_retentions_plus_rtm": int(rule.max_retentions_plus_rtm or 0),
        "retention_slabs": slabs,
        "rtm_enabled": bool(rule.rtm_enabled),
        "max_rtm_cards": int(rule.max_rtm_cards or 0),
        "rtm_final_counter_bid_allowed": bool(rule.rtm_final_counter_bid_allowed),
        "icon_player_rule": bool(rule.icon_player_rule),
        "special_notes": rule.special_notes,
        "is_verified": season.data_status == "verified_playable",
        "source_name": season.source_name,
        "source_url": season.source_url,
    }


def _compute_retention_deduction(rule: AuctionRule, slot: int, is_uncapped: bool) -> float:
    """Compute salary deduction for retention slot `slot` (1-indexed) from season slabs."""
    slabs = list(rule.retention_slabs_json or [])
    if is_uncapped:
        for s in slabs:
            if isinstance(s, dict) and s.get("uncapped"):
                return float(s["cost"])
        return 300.0 if rule.currency == "INR" else 200.0

    capped_slabs = [s for s in slabs if isinstance(s, dict) and not s.get("uncapped")]
    if slot - 1 < len(capped_slabs):
        return float(capped_slabs[slot - 1].get("cost", 700.0))
    if capped_slabs:
        return float(capped_slabs[-1].get("cost", 700.0))
    return 700.0 if rule.currency == "INR" else 400.0


def set_pre_auction_mode(
    db: Session,
    room: AuctionRoom,
    participant: AuctionParticipant,
    mode: str,
) -> tuple[bool, str]:
    if room.status != "lobby":
        return False, "Pre-auction mode is locked once the auction has started."
    if not (participant.is_host or participant.role == "auctioneer"):
        return False, "Only the room host or auctioneer can change the pre-auction mode."
    if mode not in ("authentic_historical", "custom"):
        return False, "Invalid pre-auction mode. Choose 'authentic_historical' or 'custom'."

    room.pre_auction_mode = mode
    db.commit()
    return True, f"Pre-auction mode set to {'Authentic Historical Setup' if mode == 'authentic_historical' else 'Custom Franchise Management'}."


def update_team_custom_retentions(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    season_player_ids: list[int],
) -> tuple[bool, str, dict]:
    """Validate and save custom retentions (retain/release/swap) before auction starts."""
    if room.status != "lobby":
        return False, "Retention choices are locked once the auction begins.", {}
    if room.pre_auction_mode != "custom":
        return False, "Switch to Custom Franchise Management mode to edit retentions.", {}

    rule: AuctionRule = room.season.rules
    policy = get_season_retention_policy(room.season, rule)
    if not policy["retention_allowed"] or not room.enable_retentions:
        return False, f"Retentions are not permitted for IPL {room.season.year}.", {}

    unique_ids = list(dict.fromkeys(season_player_ids))
    if len(unique_ids) > policy["max_retentions"]:
        return False, f"Maximum {policy['max_retentions']} retained players allowed for IPL {room.season.year}.", {}

    sps = (
        db.query(SeasonPlayer)
        .filter(SeasonPlayer.season_id == room.season_id, SeasonPlayer.id.in_(unique_ids))
        .all()
    )
    sp_map = {sp.id: sp for sp in sps}

    os_count = 0
    total_cost = 0.0
    entries: list[dict] = []
    for idx, sp_id in enumerate(unique_ids, start=1):
        sp = sp_map.get(sp_id)
        if not sp:
            return False, "Selected player does not belong to this season.", {}
        # Must belong to this franchise's historical roster (previous_team or historical_team_code)
        belongs = (sp.previous_team_id == team.team_id) or (sp.historical_team_code == team.historical_code)
        if not belongs:
            return False, f"{sp.player.full_name} is not eligible for retention by {team.historical_code}.", {}
        if sp.player.is_overseas:
            os_count += 1
            if os_count > policy["max_overseas_retentions"]:
                return False, f"Maximum {policy['max_overseas_retentions']} overseas retentions allowed.", {}

        cost = _compute_retention_deduction(rule, idx, not sp.is_capped)
        if room.purse_mode == "scaled" and rule.total_purse > 0:
            cost = round(cost * (team.starting_purse / rule.total_purse), 2)
        total_cost = round(total_cost + cost, 2)
        entries.append(
            {
                "season_player_id": sp.id,
                "player_id": sp.player_id,
                "full_name": sp.player.full_name,
                "role": sp.player.primary_role,
                "is_overseas": sp.player.is_overseas,
                "is_uncapped": not sp.is_capped,
                "slot": idx,
                "cost": cost,
            }
        )

    if total_cost > team.starting_purse:
        return False, "Total retention deductions exceed the franchise's starting purse.", {}

    team.custom_retentions_json = entries
    team.pre_auction_confirmed = False
    db.commit()
    return True, "Custom retention selection updated.", {"retentions": entries, "total_deduction": total_cost}


def update_team_rtm_shortlist(
    db: Session,
    room: AuctionRoom,
    team: AuctionTeam,
    shortlist: list[dict],
) -> tuple[bool, str]:
    """Save a franchise's private RTM shortlist (does not grant extra RTM cards)."""
    rule: AuctionRule = room.season.rules
    if not (rule.rtm_enabled and room.enable_rtm):
        return False, f"RTM is not available for IPL {room.season.year}."

    cleaned: list[dict] = []
    seen: set[int] = set()
    for item in shortlist:
        sp_id = int(item.get("season_player_id", 0))
        if not sp_id or sp_id in seen:
            continue
        sp = (
            db.query(SeasonPlayer)
            .filter(SeasonPlayer.id == sp_id, SeasonPlayer.season_id == room.season_id)
            .first()
        )
        if not sp or not sp.rtm_eligible or sp.previous_team_id != team.team_id:
            continue
        seen.add(sp_id)
        prio = str(item.get("priority", "medium")).lower()
        if prio not in ("high", "medium", "low"):
            prio = "medium"
        cleaned.append(
            {
                "season_player_id": sp.id,
                "player_id": sp.player_id,
                "full_name": sp.player.full_name,
                "priority": prio,
                "notes": str(item.get("notes", ""))[:120],
            }
        )

    team.rtm_shortlist_json = cleaned
    db.commit()
    return True, f"Saved {len(cleaned)} RTM target(s) to private shortlist."


def confirm_team_pre_auction(db: Session, room: AuctionRoom, team: AuctionTeam) -> tuple[bool, str]:
    if room.status != "lobby":
        return False, "Auction has already started."
    team.pre_auction_confirmed = True
    db.commit()
    return True, f"{team.historical_code} pre-auction setup confirmed."


def get_marquee_players(db: Session, room: AuctionRoom) -> list[dict]:
    """Return marquee/high-profile players with Official Base Price vs Estimated Market Value vs Simulated Asking Price."""
    rule: AuctionRule = room.season.rules
    sps = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
            SeasonPlayer.is_retained_historically == False,  # noqa: E712
        )
        .order_by(SeasonPlayer.lot_order, SeasonPlayer.id)
        .all()
    )
    marquee = [
        sp for sp in sps
        if "marquee" in (sp.lot_set or "").lower() or sp.base_price >= (200.0 if rule.currency == "INR" else 300.0)
    ][:24]

    out: list[dict] = []
    for sp in marquee:
        pl = sp.player
        st = sp.stats
        perf = score_player_performance(sp, st)
        est_val = round(float(sp.expected_value_hint or sp.base_price * 2.4), 2)
        asking_sim = round(max(sp.base_price, est_val * 0.85), 2)
        out.append(
            {
                "season_player_id": sp.id,
                "player_id": pl.id,
                "full_name": pl.full_name,
                "nationality": pl.nationality,
                "is_overseas": pl.is_overseas,
                "primary_role": pl.primary_role,
                "role_labels": get_detailed_role_labels(sp),
                "lot_set": sp.lot_set,
                "career_ability_rating": perf.get("score"),
                "data_confidence": perf.get("rating_status", "estimated"),
                "official_base_price": round(sp.base_price, 2),
                "estimated_market_value": est_val,
                "estimated_bidding_range": {
                    "min": round(max(sp.base_price, est_val * 0.72), 2),
                    "max": round(est_val * 1.28, 2),
                },
                "simulated_asking_price": asking_sim,
                "asking_price_status": "simulated_indicative",
                "rtm_eligible": bool(sp.rtm_eligible and rule.rtm_enabled and room.enable_rtm),
                "previous_team_code": sp.previous_team.code if sp.previous_team else None,
            }
        )
    return out


def get_pre_auction_overview(
    db: Session,
    room: AuctionRoom,
    viewer: Optional[AuctionParticipant] = None,
) -> dict:
    """Return full pre-auction state: policy, historical vs custom mode, calculator, marquee, and readiness."""
    rule: AuctionRule = room.season.rules
    policy = get_season_retention_policy(room.season, rule)
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    hist_rets = (
        db.query(Retention)
        .filter(Retention.season_id == room.season_id)
        .order_by(Retention.team_id, Retention.retention_slot)
        .all()
    )
    all_sps = (
        db.query(SeasonPlayer)
        .filter(SeasonPlayer.season_id == room.season_id)
        .order_by(SeasonPlayer.lot_order, SeasonPlayer.id)
        .all()
    )
    min_base = get_min_player_base_price(rule.currency)

    team_summaries: list[dict] = []
    for t in teams:
        is_owner = bool(viewer and t.participant_id == viewer.id)
        if room.pre_auction_mode == "custom":
            active_rets = list(t.custom_retentions_json or [])
        else:
            active_rets = []
            for hr in hist_rets:
                if hr.team_id == t.team_id:
                    sp = next((x for x in all_sps if x.player_id == hr.player_id), None)
                    cost = hr.cost
                    if room.purse_mode == "scaled" and rule.total_purse > 0:
                        cost = round(cost * (t.starting_purse / rule.total_purse), 2)
                    active_rets.append(
                        {
                            "season_player_id": sp.id if sp else None,
                            "player_id": hr.player_id,
                            "full_name": hr.player.full_name,
                            "role": hr.player.primary_role,
                            "is_overseas": hr.player.is_overseas,
                            "is_uncapped": hr.is_uncapped,
                            "slot": hr.retention_slot,
                            "cost": cost,
                            "historical_notes": hr.notes,
                        }
                    )

        total_deduction = round(sum(float(r.get("cost", 0.0)) for r in active_rets), 2)
        rem_purse = round(max(0.0, t.starting_purse - total_deduction), 2)
        os_retained = sum(1 for r in active_rets if r.get("is_overseas"))
        rem_min_slots = max(0, room.effective_min_squad - len(active_rets))
        min_reserve = round(rem_min_slots * min_base, 2)
        safe_budget = round(max(0.0, rem_purse - min_reserve), 2)

        eligible_roster = [
            {
                "season_player_id": sp.id,
                "player_id": sp.player_id,
                "full_name": sp.player.full_name,
                "primary_role": sp.player.primary_role,
                "role_labels": get_detailed_role_labels(sp),
                "nationality": sp.player.nationality,
                "is_overseas": sp.player.is_overseas,
                "is_capped": sp.is_capped,
                "base_price": round(sp.base_price, 2),
                "rtm_eligible": bool(sp.rtm_eligible and rule.rtm_enabled and room.enable_rtm),
                "historical_price_note": sp.historical_price_note,
            }
            for sp in all_sps
            if (sp.previous_team_id == t.team_id or sp.historical_team_code == t.historical_code)
        ]

        team_summaries.append(
            {
                "auction_team_id": t.id,
                "code": t.historical_code,
                "name": t.historical_name,
                "primary_color": t.team.primary_color,
                "is_ai": t.is_ai,
                "participant_id": t.participant_id,
                "pre_auction_confirmed": bool(t.pre_auction_confirmed or room.pre_auction_mode == "authentic_historical" or t.is_ai),
                "starting_purse": round(t.starting_purse, 2),
                "retentions": active_rets,
                "total_deduction": total_deduction,
                "remaining_purse": rem_purse,
                "remaining_squad_slots": max(0, room.effective_max_squad - len(active_rets)),
                "remaining_overseas_slots": max(0, rule.max_overseas_in_squad - os_retained),
                "minimum_reserve": min_reserve,
                "safe_bidding_budget": safe_budget,
                "rtm_cards_available": t.rtm_cards_remaining,
                "eligible_roster": eligible_roster if is_owner else [],
                # Private RTM shortlist is only visible to the owning franchise manager
                "rtm_shortlist": list(t.rtm_shortlist_json or []) if is_owner else [],
            }
        )

    return {
        "room_code": room.room_code,
        "status": room.status,
        "pre_auction_mode": room.pre_auction_mode,
        "is_locked": room.status != "lobby",
        "policy": policy,
        "teams": team_summaries,
        "marquee_players": get_marquee_players(db, room),
    }
