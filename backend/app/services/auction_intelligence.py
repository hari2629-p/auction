"""Auction Intelligence Services:
- Next-in-Pool Player Statistics Preview (respecting blind_lot_order)
- Dedicated RTM Tracker (live status, affordability, separate bidder/claimer/owner)
- Auction Prediction Submission, Lock, Scoring & Leaderboard
- AI RTM Utilization Analytics
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import (
    AuctionParticipant,
    AuctionPrediction,
    AuctionPurchase,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    PlayerGlobalStat,
    SeasonPlayer,
)
from app.services.evaluation_engine import score_player_performance
from app.services.rule_engine import check_rtm_eligibility, get_team_squad_counts
from app.services.squad_analysis import get_detailed_role_labels


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_upcoming_lots_preview(db: Session, room: AuctionRoom, count: int = 5) -> dict:
    """Return enriched statistics for the next `count` upcoming lots, respecting blind_lot_order."""
    if getattr(room, "blind_lot_order", False):
        queue = room.lot_queue_json or []
        remaining = max(0, len(queue) - (room.current_lot_index + 1))
        return {
            "hidden": True,
            "reason": "Upcoming player order is hidden in Blind Randomized Pool mode.",
            "remaining_count": remaining,
            "players": [],
        }

    queue = room.lot_queue_json or []
    next_slice = queue[room.current_lot_index + 1 : room.current_lot_index + 1 + count]
    if not next_slice:
        return {"hidden": False, "remaining_count": 0, "players": []}

    upcoming_sps = db.query(SeasonPlayer).filter(SeasonPlayer.id.in_(next_slice)).all()
    sp_by_id = {sp.id: sp for sp in upcoming_sps}
    purchased_ids = {
        p.season_player_id
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    unsold_ids = set(room.unsold_ids_json or [])

    players_out: list[dict] = []
    for sp_id in next_slice:
        sp = sp_by_id.get(sp_id)
        if not sp:
            continue
        pl = sp.player
        st = sp.stats
        perf = score_player_performance(sp, st)
        global_rows = db.query(PlayerGlobalStat).filter(PlayerGlobalStat.player_id == pl.id).all()
        ipl_career = next((g for g in global_rows if g.format == "ipl_career"), None)
        t20i = next((g for g in global_rows if g.format == "t20i"), None)

        if sp.id in purchased_ids:
            status = "sold"
        elif sp.id in unsold_ids:
            status = "unsold"
        elif not sp.is_auction_eligible:
            status = "withdrawn"
        else:
            status = "upcoming"

        players_out.append(
            {
                "season_player_id": sp.id,
                "player_id": pl.id,
                "full_name": pl.full_name,
                "photo_url": pl.photo_url,
                "primary_role": pl.primary_role,
                "role_labels": get_detailed_role_labels(sp),
                "nationality": pl.nationality,
                "is_overseas": pl.is_overseas,
                "base_price": round(sp.base_price, 2),
                "lot_set": sp.lot_set,
                "rtm_eligible": bool(sp.rtm_eligible and room.season.rules.rtm_enabled and room.enable_rtm),
                "previous_team_code": sp.previous_team.code if sp.previous_team else None,
                "career_ability_rating": perf.get("score"),
                "data_confidence": perf.get("rating_status", "estimated"),
                "source_name": st.source_name if st else sp.data_provenance,
                "auction_status": status,
                "ipl_season_stats": (
                    {
                        "matches": st.matches,
                        "runs": st.runs,
                        "batting_average": st.batting_average,
                        "strike_rate": st.strike_rate,
                        "wickets": st.wickets,
                        "economy": st.economy,
                        "stats_available": True,
                    }
                    if (st and st.stats_available)
                    else {"stats_available": False}
                ),
                "career_stats": (
                    {
                        "ipl_matches": ipl_career.matches if ipl_career else None,
                        "ipl_runs": ipl_career.runs if ipl_career else None,
                        "ipl_wickets": ipl_career.wickets if ipl_career else None,
                        "t20i_matches": t20i.matches if t20i else None,
                        "t20i_runs": t20i.runs if t20i else None,
                        "t20i_wickets": t20i.wickets if t20i else None,
                    }
                ),
            }
        )

    return {
        "hidden": False,
        "remaining_count": max(0, len(queue) - (room.current_lot_index + 1)),
        "players": players_out,
    }


def compute_rtm_tracker(db: Session, room: AuctionRoom) -> list[dict]:
    """Build real-time RTM Tracker across all RTM-eligible players in the room's season."""
    rule: AuctionRule = room.season.rules
    if not (rule.rtm_enabled and room.enable_rtm):
        return []

    teams = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all()
    team_by_id = {t.id: t for t in teams}
    team_by_real_id = {t.team_id: t for t in teams}

    rtm_sps = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.rtm_eligible == True,  # noqa: E712
        )
        .order_by(SeasonPlayer.lot_order, SeasonPlayer.id)
        .all()
    )
    purchases = db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    pur_by_sp = {p.season_player_id: p for p in purchases}
    unsold_set = set(room.unsold_ids_json or [])

    applicable_rule = (
        "2025+ RTM with Final Counter-Bid"
        if rule.rtm_final_counter_bid_allowed
        else f"IPL {room.season.year} Classic Match-Highest-Bid RTM"
    )

    tracker: list[dict] = []
    for sp in rtm_sps:
        prev_team = team_by_real_id.get(sp.previous_team_id) if sp.previous_team_id else None
        prev_code = sp.previous_team.code if sp.previous_team else (prev_team.historical_code if prev_team else None)
        pur = pur_by_sp.get(sp.id)

        highest_bid: Optional[float] = None
        highest_bidder_code: Optional[str] = None
        final_owner_code: Optional[str] = None
        rtm_status = "available"
        can_afford = True
        ineligible_reason: Optional[str] = None

        if prev_team:
            counts = get_team_squad_counts(db, room.id, prev_team.id)
            if prev_team.rtm_cards_remaining <= 0:
                can_afford = False
                ineligible_reason = "No RTM cards remaining"
            elif counts["total"] >= room.effective_max_squad:
                can_afford = False
                ineligible_reason = "Max squad limit reached"
            elif sp.player.is_overseas and counts["overseas"] >= rule.max_overseas_in_squad:
                can_afford = False
                ineligible_reason = "Overseas squad limit reached"
            elif prev_team.remaining_purse < sp.base_price:
                can_afford = False
                ineligible_reason = "Insufficient purse even for base price"

        if pur:
            hb_team = team_by_id.get(pur.highest_bidding_team_id) if pur.highest_bidding_team_id else None
            owner_team = team_by_id.get(pur.auction_team_id)
            highest_bid = round(pur.price, 2)
            highest_bidder_code = hb_team.historical_code if hb_team else (owner_team.historical_code if owner_team else None)
            final_owner_code = owner_team.historical_code if owner_team else None
            if pur.acquisition_type == "rtm":
                rtm_status = "claimed"
            elif pur.acquisition_type == "retained":
                rtm_status = "no_longer_eligible"
            else:
                if prev_team and prev_team.remaining_purse < pur.price:
                    rtm_status = "auto_passed_insufficient_purse"
                    can_afford = False
                elif ineligible_reason:
                    rtm_status = "no_longer_eligible"
                else:
                    rtm_status = "passed"
        elif room.current_season_player_id == sp.id:
            highest_bid = round(room.current_bid, 2) if room.current_bid is not None else None
            hb = team_by_id.get(room.current_bidder_auction_team_id) if room.current_bidder_auction_team_id else None
            highest_bidder_code = hb.historical_code if hb else None
            if room.lot_phase in ("rtm_pending", "rtm_final_match"):
                rtm_status = "awaiting_decision"
            elif prev_team and highest_bid is not None:
                _, reason = check_rtm_eligibility(db, room, rule, sp, hb or prev_team, highest_bid)
                if reason:
                    can_afford = False
                    ineligible_reason = reason
                    if "purse" in reason.lower():
                        rtm_status = "auto_passed_insufficient_purse"
                    else:
                        rtm_status = "no_longer_eligible"
        elif sp.id in unsold_set:
            rtm_status = "available"
        elif ineligible_reason:
            rtm_status = "auto_passed_insufficient_purse" if "purse" in ineligible_reason.lower() else "no_longer_eligible"

        tracker.append(
            {
                "season_player_id": sp.id,
                "player_id": sp.player_id,
                "player_name": sp.player.full_name,
                "primary_role": sp.player.primary_role,
                "is_overseas": sp.player.is_overseas,
                "base_price": round(sp.base_price, 2),
                "previous_franchise": prev_code,
                "rtm_eligible_franchise": prev_team.historical_code if prev_team else prev_code,
                "applicable_rtm_rule": applicable_rule,
                "current_highest_bid": highest_bid,
                "highest_bidding_franchise": highest_bidder_code,
                "rtm_status": rtm_status,
                "final_acquisition_franchise": final_owner_code,
                "can_afford": can_afford,
                "ineligible_reason": ineligible_reason,
            }
        )
    return tracker


def submit_prediction(
    db: Session,
    room: AuctionRoom,
    participant: AuctionParticipant,
    season_player_id: int,
    predicted_price: Optional[float],
    predicted_team_id: Optional[int],
    predicted_outcome: str = "sold",
    predicted_rtm: bool = False,
) -> tuple[bool, str, Optional[dict]]:
    """Submit or update a prediction BEFORE the player becomes active for bidding."""
    if room.current_season_player_id == season_player_id and room.lot_phase in ("bidding", "rtm_pending", "rtm_counter", "rtm_final_match", "sold", "unsold"):
        return False, "Predictions are locked once the player becomes active for bidding.", None

    already_sold = (
        db.query(AuctionPurchase)
        .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.season_player_id == season_player_id)
        .first()
    )
    if already_sold:
        return False, "This player has already been acquired.", None

    existing = (
        db.query(AuctionPrediction)
        .filter(
            AuctionPrediction.room_id == room.id,
            AuctionPrediction.participant_id == participant.id,
            AuctionPrediction.season_player_id == season_player_id,
        )
        .first()
    )
    if existing and existing.is_locked:
        return False, "Prediction is locked and cannot be edited.", None

    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == season_player_id, SeasonPlayer.season_id == room.season_id).first()
    if not sp:
        return False, "Player not found in this season's pool.", None

    outcome = "unsold" if predicted_outcome == "unsold" else "sold"
    if existing:
        existing.predicted_price = predicted_price if outcome == "sold" else None
        existing.predicted_team_id = predicted_team_id if outcome == "sold" else None
        existing.predicted_outcome = outcome
        existing.predicted_rtm = bool(predicted_rtm and outcome == "sold")
        pred = existing
    else:
        pred = AuctionPrediction(
            room_id=room.id,
            participant_id=participant.id,
            season_player_id=season_player_id,
            predicted_price=predicted_price if outcome == "sold" else None,
            predicted_team_id=predicted_team_id if outcome == "sold" else None,
            predicted_outcome=outcome,
            predicted_rtm=bool(predicted_rtm and outcome == "sold"),
            is_locked=False,
        )
        db.add(pred)
    db.commit()
    db.refresh(pred)
    return True, "Prediction saved.", {
        "id": pred.id,
        "season_player_id": pred.season_player_id,
        "predicted_price": pred.predicted_price,
        "predicted_team_id": pred.predicted_team_id,
        "predicted_outcome": pred.predicted_outcome,
        "predicted_rtm": pred.predicted_rtm,
        "is_locked": pred.is_locked,
    }


def lock_predictions_for_lot(db: Session, room: AuctionRoom, season_player_id: int) -> int:
    """Lock all submitted predictions when a player enters active bidding."""
    preds = (
        db.query(AuctionPrediction)
        .filter(
            AuctionPrediction.room_id == room.id,
            AuctionPrediction.season_player_id == season_player_id,
            AuctionPrediction.is_locked == False,  # noqa: E712
        )
        .all()
    )
    now = utcnow()
    for p in preds:
        p.is_locked = True
        p.locked_at = now
    return len(preds)


def score_predictions_for_lot(
    db: Session,
    room: AuctionRoom,
    season_player_id: int,
    actual_outcome: str,
    actual_price: Optional[float] = None,
    actual_team_id: Optional[int] = None,
    actual_rtm: bool = False,
) -> None:
    """Score locked predictions once a lot finishes (sold/unsold)."""
    preds = (
        db.query(AuctionPrediction)
        .filter(
            AuctionPrediction.room_id == room.id,
            AuctionPrediction.season_player_id == season_player_id,
        )
        .all()
    )
    now = utcnow()
    for p in preds:
        p.is_locked = True
        if not p.locked_at:
            p.locked_at = now
        pts = 0.0
        acc = 0.0
        if p.predicted_outcome == actual_outcome:
            pts += 30.0
            acc += 30.0
        if actual_outcome == "sold" and actual_price is not None:
            if p.predicted_team_id and p.predicted_team_id == actual_team_id:
                pts += 30.0
                acc += 30.0
            if bool(p.predicted_rtm) == bool(actual_rtm):
                pts += 15.0
                acc += 15.0
            if p.predicted_price is not None:
                diff = round(abs(p.predicted_price - actual_price), 2)
                p.price_diff = diff
                price_ratio = max(0.0, 1.0 - (diff / max(actual_price, 100.0)))
                pts += round(25.0 * price_ratio, 1)
                acc += round(25.0 * price_ratio, 1)
        elif actual_outcome == "unsold" and p.predicted_outcome == "unsold":
            pts = 100.0
            acc = 100.0
            p.price_diff = 0.0

        p.accuracy_score = round(min(100.0, acc), 1)
        p.points_earned = round(pts, 1)


def get_predictions_summary(db: Session, room: AuctionRoom) -> dict:
    """Return active lot predictions, revealed past predictions, and participant leaderboard."""
    preds = db.query(AuctionPrediction).filter(AuctionPrediction.room_id == room.id).all()
    parts = {p.id: p for p in room.participants}
    teams = {t.id: t for t in room.auction_teams}
    purchases = {
        p.season_player_id: p
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    unsold_set = set(room.unsold_ids_json or [])

    board: dict[int, dict] = {
        p.id: {
            "participant_id": p.id,
            "display_name": p.display_name,
            "total_points": 0.0,
            "predictions_count": 0,
            "scored_count": 0,
            "accuracy_sum": 0.0,
            "exact_outcomes": 0,
        }
        for p in room.participants
    }

    items: list[dict] = []
    for pr in preds:
        part = parts.get(pr.participant_id)
        pt = teams.get(pr.predicted_team_id) if pr.predicted_team_id else None
        pur = purchases.get(pr.season_player_id)
        is_resolved = bool(pur is not None or pr.season_player_id in unsold_set)
        items.append(
            {
                "id": pr.id,
                "participant_id": pr.participant_id,
                "participant_name": part.display_name if part else "Manager",
                "season_player_id": pr.season_player_id,
                "player_name": pr.season_player.player.full_name if pr.season_player else "Player",
                "predicted_price": pr.predicted_price,
                "predicted_team_id": pr.predicted_team_id,
                "predicted_team_code": pt.historical_code if pt else None,
                "predicted_outcome": pr.predicted_outcome,
                "predicted_rtm": pr.predicted_rtm,
                "is_locked": pr.is_locked,
                "is_resolved": is_resolved,
                "actual_price": round(pur.price, 2) if pur else None,
                "actual_outcome": "sold" if pur else ("unsold" if pr.season_player_id in unsold_set else "pending"),
                "price_diff": pr.price_diff,
                "accuracy_score": pr.accuracy_score,
                "points_earned": pr.points_earned,
            }
        )
        if pr.participant_id in board:
            b = board[pr.participant_id]
            b["predictions_count"] += 1
            if is_resolved:
                b["scored_count"] += 1
                b["total_points"] = round(b["total_points"] + pr.points_earned, 1)
                b["accuracy_sum"] += pr.accuracy_score or 0.0
                if (pr.predicted_outcome == "sold" and pur) or (pr.predicted_outcome == "unsold" and pr.season_player_id in unsold_set):
                    b["exact_outcomes"] += 1

    leaderboard = []
    for b in board.values():
        leaderboard.append(
            {
                "participant_id": b["participant_id"],
                "display_name": b["display_name"],
                "total_points": b["total_points"],
                "predictions_count": b["predictions_count"],
                "avg_accuracy": round(b["accuracy_sum"] / b["scored_count"], 1) if b["scored_count"] > 0 else 0.0,
                "exact_outcomes": b["exact_outcomes"],
            }
        )
    leaderboard.sort(key=lambda x: (x["total_points"], x["avg_accuracy"]), reverse=True)

    return {
        "predictions": items,
        "leaderboard": leaderboard,
    }


def summarize_rtm_analytics(room: AuctionRoom) -> dict:
    """Summarize AI RTM decision analytics recorded during the auction."""
    entries = list(room.rtm_analytics_json or [])
    exercised = [e for e in entries if e.get("decision") == "exercised"]
    passed = [e for e in entries if e.get("decision") == "passed"]
    auto_passed = [e for e in entries if str(e.get("decision", "")).startswith("auto_passed")]
    return {
        "total_opportunities": len(entries),
        "exercised_count": len(exercised),
        "passed_count": len(passed),
        "auto_passed_ineligible_count": len(auto_passed),
        "total_rtm_value": round(sum(float(e.get("bid_amount") or 0.0) for e in exercised), 2),
        "decisions": entries[-25:],
    }
