"""Multiplayer room management, WebSocket synchronization, disconnect AI takeover,
and background room auction loop (handles timer expiration + delayed strategic AI bidding).
"""

from __future__ import annotations

import asyncio
import random
import secrets
import string
from datetime import datetime, timezone
from typing import Optional

from fastapi import WebSocket
from sqlalchemy.orm import Session

from app.config import MAX_HUMAN_PLAYERS
from app.db.database import SessionLocal
from app.db.models import (
    AuctionParticipant,
    AuctionRoom,
    AuctionRule,
    AuctionTeam,
    Retention,
    Season,
    SeasonPlayer,
    SeasonTeam,
)
from app.services.ai_engine import (
    AI_PERSONALITIES,
    ai_rtm_counter_bid_amount,
    evaluate_ai_rtm_decision,
    pick_ai_bidder,
)
from app.services.auction_engine import (
    advance_to_next_lot,
    all_humans_skipped,
    append_event,
    check_skip_vote_timeout,
    close_current_lot,
    place_bid,
    resolve_rtm_counter,
    resolve_rtm_decision,
    serialize_room_state,
)


def _generate_room_code(db: Session) -> str:
    alphabet = string.ascii_uppercase + string.digits
    for _ in range(25):
        code = "".join(random.choice(alphabet) for _ in range(6))
        if not db.query(AuctionRoom).filter(AuctionRoom.room_code == code).first():
            return code
    return secrets.token_hex(3).upper()


def create_room(
    db: Session,
    season_year: int,
    room_name: str,
    host_name: str,
    ai_difficulty: str = "medium",
    hammer_mode: str = "auto",
    bid_timer_seconds: int = 12,
    enable_retentions: bool = True,
    enable_rtm: bool = True,
    purse_mode: str = "historical",
    host_role: str = "franchise_owner",
) -> tuple[AuctionRoom, AuctionParticipant]:
    season = db.query(Season).filter(Season.year == season_year).first()
    if not season:
        raise ValueError(f"Season {season_year} not found.")
    if season.is_pre_ipl:
        raise ValueError("2007 is a pre-IPL setup year, not a playable season.")
    if season.data_status != "verified_playable":
        raise ValueError(
            f"IPL {season_year} dataset is incomplete (metadata only). Import verified player pool & stats before creating a simulation room."
        )

    rule: AuctionRule = season.rules
    season_teams = (
        db.query(SeasonTeam)
        .filter(SeasonTeam.season_id == season.id)
        .order_by(SeasonTeam.id)
        .all()
    )
    if not season_teams:
        raise ValueError(f"No participating franchises found for IPL {season_year}.")

    eligible_count = (
        db.query(SeasonPlayer)
        .filter(SeasonPlayer.season_id == season.id, SeasonPlayer.is_auction_eligible == True)  # noqa: E712
        .count()
    )
    ret_count = db.query(Retention).filter(Retention.season_id == season.id).count() if enable_retentions else 0
    avg_players = max(1, (eligible_count + ret_count) // max(1, len(season_teams)))

    room_code = _generate_room_code(db)
    room = AuctionRoom(
        room_code=room_code,
        name=(room_name or f"IPL {season_year} Auction").strip()[:100],
        season_id=season.id,
        status="lobby",
        ai_difficulty=ai_difficulty if ai_difficulty in ("easy", "medium", "hard") else "medium",
        hammer_mode=hammer_mode if hammer_mode in ("auto", "manual") else "auto",
        bid_timer_seconds=max(5, min(45, int(bid_timer_seconds))),
        enable_retentions=bool(enable_retentions),
        enable_rtm=bool(enable_rtm and rule.rtm_enabled),
        purse_mode=purse_mode if purse_mode in ("historical", "scaled") else "historical",
        effective_min_squad=15,
        effective_max_squad=max(15, rule.max_squad_size),
        lot_queue_json=[],
        unsold_ids_json=[],
        event_log_json=[],
    )
    db.add(room)
    db.flush()

    valid_role = host_role if host_role in ("franchise_owner", "auctioneer", "spectator") else "franchise_owner"
    token = secrets.token_urlsafe(24)
    host = AuctionParticipant(
        room_id=room.id,
        display_name=host_name.strip()[:60] or "Host",
        session_token=token,
        is_host=True,
        role=valid_role,
        is_ready=True,
        is_connected=True,
    )
    db.add(host)
    db.flush()
    room.host_participant_id = host.id

    # Compute starting purse (exact historical OR proportional MVP purse)
    base_purse = rule.total_purse
    if room.purse_mode == "scaled":
        scale = min(1.0, max(0.35, avg_players / max(1, rule.min_squad_size)))
        base_purse = round(rule.total_purse * scale, 2)

    for idx, st in enumerate(season_teams):
        personality = AI_PERSONALITIES[idx % len(AI_PERSONALITIES)]
        team_purse = st.starting_purse_override if (st.starting_purse_override and room.purse_mode == "historical") else base_purse
        db.add(
            AuctionTeam(
                room_id=room.id,
                team_id=st.team_id,
                historical_name=st.historical_name,
                historical_code=st.historical_code,
                participant_id=None,
                is_ai=True,
                ai_personality=personality,
                starting_purse=team_purse,
                remaining_purse=team_purse,
                rtm_cards_remaining=st.rtm_cards_available if (enable_rtm and rule.rtm_enabled) else 0,
                retentions_count=0,
            )
        )

    append_event(room, "system", f"Room {room_code} created by {host.display_name} for IPL {season_year} ({len(season_teams)} franchises).")
    db.commit()
    db.refresh(room)
    db.refresh(host)
    return room, host


def join_room(
    db: Session,
    room_code: str,
    display_name: str,
    session_token: Optional[str] = None,
    role: str = "franchise_owner",
) -> tuple[AuctionRoom, AuctionParticipant, bool]:
    """Join or reconnect to a room. Enforces MAX_HUMAN_PLAYERS=8 for franchise owners (auctioneer/spectator do not consume franchise slots)."""
    code = room_code.strip().upper()
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code).first()
    if not room:
        raise ValueError(f"Room '{code}' not found.")

    # Reconnect path using session_token
    if session_token:
        existing = (
            db.query(AuctionParticipant)
            .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == session_token)
            .first()
        )
        if existing:
            existing.is_connected = True
            existing.last_seen_at = datetime.now(timezone.utc)
            # Reclaim franchise from temporary AI takeover
            owned = (
                db.query(AuctionTeam)
                .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == existing.id)
                .first()
            )
            if owned and owned.is_disconnected_ai_takeover:
                owned.is_disconnected_ai_takeover = False
                append_event(room, "system", f"{existing.display_name} reconnected and resumed control of {owned.historical_code}.")
            db.commit()
            db.refresh(room)
            db.refresh(existing)
            return room, existing, True

    valid_role = role if role in ("franchise_owner", "auctioneer", "spectator") else "franchise_owner"
    if valid_role == "auctioneer":
        existing_auc = (
            db.query(AuctionParticipant)
            .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.role == "auctioneer")
            .first()
        )
        if existing_auc:
            raise ValueError(f"An Auctioneer ({existing_auc.display_name}) is already assigned to this room.")

    owner_count = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.role == "franchise_owner")
        .count()
    )
    if valid_role == "franchise_owner" and owner_count >= MAX_HUMAN_PLAYERS:
        raise ValueError(f"Room is full (maximum {MAX_HUMAN_PLAYERS} human franchise owners allowed). Join as Spectator instead.")

    token = secrets.token_urlsafe(24)
    participant = AuctionParticipant(
        room_id=room.id,
        display_name=display_name.strip()[:60] or f"Player {owner_count + 1}",
        session_token=token,
        is_host=False,
        role=valid_role,
        is_ready=(valid_role != "franchise_owner"),
        is_connected=True,
    )
    db.add(participant)
    role_tag = f" as {valid_role.replace('_', ' ').title()}" if valid_role != "franchise_owner" else ""
    append_event(room, "system", f"{participant.display_name} joined the lobby{role_tag}.")
    db.commit()
    db.refresh(room)
    db.refresh(participant)
    return room, participant, False


def set_participant_role(
    db: Session,
    room: AuctionRoom,
    host: AuctionParticipant,
    target_participant_id: int,
    new_role: str,
) -> AuctionParticipant:
    """Host assigns or reassigns participant role (franchise_owner, auctioneer, spectator)."""
    if not host.is_host:
        raise ValueError("Only the room host can assign participant roles.")
    if new_role not in ("franchise_owner", "auctioneer", "spectator"):
        raise ValueError("Invalid role.")
    target = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.id == target_participant_id, AuctionParticipant.room_id == room.id)
        .first()
    )
    if not target:
        raise ValueError("Participant not found in this room.")

    if room.status != "lobby" and new_role != "auctioneer" and target.role != "auctioneer":
        raise ValueError("Non-auctioneer roles can only be changed while in the lobby.")

    if new_role == "auctioneer":
        # Demote any previous auctioneer to spectator (or franchise_owner if in lobby)
        prev_aucs = (
            db.query(AuctionParticipant)
            .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.role == "auctioneer", AuctionParticipant.id != target.id)
            .all()
        )
        for pa in prev_aucs:
            pa.role = "spectator"

    if new_role in ("auctioneer", "spectator"):
        # Release any owned franchise back to AI
        owned_teams = (
            db.query(AuctionTeam)
            .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == target.id)
            .all()
        )
        for ot in owned_teams:
            ot.participant_id = None
            ot.is_ai = True
            ot.is_disconnected_ai_takeover = False
    elif new_role == "franchise_owner":
        owner_count = (
            db.query(AuctionParticipant)
            .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.role == "franchise_owner", AuctionParticipant.id != target.id)
            .count()
        )
        if owner_count >= MAX_HUMAN_PLAYERS:
            raise ValueError(f"All {MAX_HUMAN_PLAYERS} human franchise slots are full.")

    target.role = new_role
    append_event(room, "system", f"{target.display_name} assigned role: {new_role.replace('_', ' ').title()}.")
    db.commit()
    db.refresh(target)
    return target


def select_franchise(
    db: Session,
    room: AuctionRoom,
    participant: AuctionParticipant,
    auction_team_id: int,
) -> AuctionTeam:
    """Assign a franchise to a human participant, preventing duplicate human ownership."""
    if room.status != "lobby":
        raise ValueError("Franchises can only be selected while in the lobby.")
    if participant.role in ("auctioneer", "spectator"):
        raise ValueError(f"Participants with role '{participant.role}' cannot own or control a franchise.")

    target = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.id == auction_team_id, AuctionTeam.room_id == room.id)
        .first()
    )
    if not target:
        raise ValueError("Franchise not found in this room.")

    if target.participant_id is not None and target.participant_id != participant.id:
        raise ValueError(f"{target.historical_code} is already claimed by another participant.")

    # Release participant's previous franchise back to AI
    prev_teams = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .all()
    )
    for pt in prev_teams:
        if pt.id != target.id:
            pt.participant_id = None
            pt.is_ai = True
            pt.is_disconnected_ai_takeover = False

    target.participant_id = participant.id
    target.is_ai = False
    target.is_disconnected_ai_takeover = False
    append_event(room, "system", f"{participant.display_name} selected {target.historical_name} ({target.historical_code}).")
    db.commit()
    db.refresh(target)
    return target


class RoomConnectionManager:
    """Manages WebSocket connections and independent per-room async auction ticks."""

    def __init__(self) -> None:
        self._connections: dict[str, dict[WebSocket, Optional[int]]] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._next_ai_action_at: dict[str, float] = {}

    async def connect(self, room_code: str, ws: WebSocket, participant_id: Optional[int] = None) -> None:
        await ws.accept()
        code = room_code.upper()
        self._connections.setdefault(code, {})[ws] = participant_id
        self.ensure_room_loop(code)

    def disconnect(self, room_code: str, ws: WebSocket) -> Optional[int]:
        code = room_code.upper()
        conns = self._connections.get(code, {})
        participant_id = conns.pop(ws, None)
        if not conns and code in self._connections:
            self._connections.pop(code, None)
        return participant_id

    async def broadcast_state(self, room_code: str, state: dict) -> None:
        code = room_code.upper()
        conns = list(self._connections.get(code, {}).keys())
        if not conns:
            return
        dead: list[WebSocket] = []
        payload = {"type": "state", "data": state}
        for ws in conns:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(code, ws)

    async def broadcast_notice(self, room_code: str, kind: str, message: str) -> None:
        code = room_code.upper()
        conns = list(self._connections.get(code, {}).keys())
        for ws in conns:
            try:
                await ws.send_json({"type": "notice", "kind": kind, "message": message})
            except Exception:
                pass

    def ensure_room_loop(self, room_code: str) -> None:
        code = room_code.upper()
        existing = self._tasks.get(code)
        if existing and not existing.done():
            return
        try:
            loop = asyncio.get_running_loop()
            self._tasks[code] = loop.create_task(self._room_tick_loop(code))
        except RuntimeError:
            pass

    def reset_ai_cooldown(self, room_code: str, delay_seconds: Optional[float] = None) -> None:
        code = room_code.upper()
        now = asyncio.get_running_loop().time()
        self._next_ai_action_at[code] = now + (delay_seconds if delay_seconds is not None else random.uniform(1.1, 2.0))

    async def _room_tick_loop(self, room_code: str) -> None:
        while True:
            await asyncio.sleep(0.45)
            try:
                state_to_broadcast: Optional[dict] = None
                db = SessionLocal()
                try:
                    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == room_code).first()
                    if not room or room.status == "completed":
                        break
                    if check_skip_vote_timeout(db, room):
                        db.refresh(room)
                        state_to_broadcast = serialize_room_state(db, room)
                    if room.status in ("lobby", "paused"):
                        if state_to_broadcast:
                            pass
                        else:
                            continue

                    now_dt = datetime.now(timezone.utc)
                    now_mono = asyncio.get_running_loop().time()
                    end_dt = room.timer_ends_at
                    if end_dt and end_dt.tzinfo is None:
                        end_dt = end_dt.replace(tzinfo=timezone.utc)

                    rule: AuctionRule = room.season.rules
                    changed = False

                    if room.lot_phase == "bidding":
                        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
                        humans_done = all_humans_skipped(db, room)
                        if sp and end_dt and now_dt >= end_dt:
                            if room.hammer_mode == "auto":
                                close_current_lot(db, room)
                                self._next_ai_action_at[room_code] = now_mono + 1.2
                                changed = True
                        elif sp and now_mono >= self._next_ai_action_at.get(room_code, 0.0):
                            # Trigger strategic AI bid with realistic delay
                            decision = pick_ai_bidder(db, room, rule, sp)
                            if decision:
                                ai_team, amount = decision
                                ok, _, _ = place_bid(db, room, ai_team, amount, is_ai=True)
                                if ok:
                                    changed = True
                                self._next_ai_action_at[room_code] = now_mono + (
                                    0.45 if humans_done else random.uniform(1.1, 2.0)
                                )
                            else:
                                if humans_done and room.hammer_mode == "auto":
                                    # All humans skipped and no AI wants to bid further -> close lot immediately
                                    close_current_lot(db, room)
                                    self._next_ai_action_at[room_code] = now_mono + 1.0
                                    changed = True
                                else:
                                    self._next_ai_action_at[room_code] = now_mono + random.uniform(1.1, 2.0)

                    elif room.lot_phase == "rtm_pending":
                        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
                        rtm_team = db.query(AuctionTeam).filter(AuctionTeam.id == room.rtm_eligible_auction_team_id).first()
                        if sp and rtm_team:
                            if (rtm_team.is_ai or rtm_team.is_disconnected_ai_takeover) and now_mono >= self._next_ai_action_at.get(room_code, 0.0):
                                should_match, rtm_reason, rtm_meta = evaluate_ai_rtm_decision(
                                    db, room, rule, rtm_team, sp, float(room.current_bid or sp.base_price)
                                )
                                rtm_log = list(room.rtm_analytics_json or [])
                                rtm_log.append(
                                    {
                                        "player_name": sp.player.full_name,
                                        "team_code": rtm_team.historical_code,
                                        "reason": rtm_reason,
                                        **rtm_meta,
                                    }
                                )
                                room.rtm_analytics_json = rtm_log[-60:]
                                resolve_rtm_decision(db, room, rtm_team, should_match, is_ai=True)
                                self._next_ai_action_at[room_code] = now_mono + 1.2
                                changed = True
                            elif end_dt and now_dt >= end_dt:
                                resolve_rtm_decision(db, room, rtm_team, False, is_ai=False)
                                changed = True

                    elif room.lot_phase == "rtm_counter":
                        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
                        winner = db.query(AuctionTeam).filter(AuctionTeam.id == room.current_bidder_auction_team_id).first()
                        if sp and winner:
                            if (winner.is_ai or winner.is_disconnected_ai_takeover) and now_mono >= self._next_ai_action_at.get(room_code, 0.0):
                                raise_amt = ai_rtm_counter_bid_amount(db, room, rule, winner, sp, float(room.current_bid or sp.base_price))
                                resolve_rtm_counter(db, room, winner, raise_amt, is_ai=True)
                                self._next_ai_action_at[room_code] = now_mono + 1.2
                                changed = True
                            elif end_dt and now_dt >= end_dt:
                                resolve_rtm_counter(db, room, winner, None, is_ai=False)
                                changed = True

                    elif room.lot_phase == "rtm_final_match":
                        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
                        rtm_team = db.query(AuctionTeam).filter(AuctionTeam.id == room.rtm_eligible_auction_team_id).first()
                        if sp and rtm_team:
                            if (rtm_team.is_ai or rtm_team.is_disconnected_ai_takeover) and now_mono >= self._next_ai_action_at.get(room_code, 0.0):
                                should_match, rtm_reason, rtm_meta = evaluate_ai_rtm_decision(
                                    db, room, rule, rtm_team, sp, float(room.current_bid or sp.base_price)
                                )
                                rtm_log = list(room.rtm_analytics_json or [])
                                rtm_log.append(
                                    {
                                        "player_name": sp.player.full_name,
                                        "team_code": rtm_team.historical_code,
                                        "reason": rtm_reason,
                                        **rtm_meta,
                                    }
                                )
                                room.rtm_analytics_json = rtm_log[-60:]
                                resolve_rtm_decision(db, room, rtm_team, should_match, is_ai=True)
                                changed = True
                            elif end_dt and now_dt >= end_dt:
                                resolve_rtm_decision(db, room, rtm_team, False, is_ai=False)
                                changed = True

                    elif room.lot_phase in ("sold", "unsold"):
                        if end_dt and now_dt >= end_dt:
                            advance_to_next_lot(db, room)
                            self._next_ai_action_at[room_code] = now_mono + random.uniform(1.0, 1.8)
                            changed = True

                    if changed:
                        db.refresh(room)
                        state_to_broadcast = serialize_room_state(db, room)
                finally:
                    db.close()

                if state_to_broadcast:
                    await self.broadcast_state(room_code, state_to_broadcast)
            except asyncio.CancelledError:
                break
            except Exception as exc:
                print(f"[room_loop:{room_code}] error: {exc}")
                await asyncio.sleep(1.0)


ws_manager = RoomConnectionManager()
