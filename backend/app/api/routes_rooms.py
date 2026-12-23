from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import AuctionParticipant, AuctionRoom, AuctionTeam
from app.schemas.api_schemas import (
    AcceleratedRequirementsRequest,
    AssignRoleRequest,
    AutoSkipRequest,
    BidRequest,
    CreateRoomRequest,
    CustomRetentionsRequest,
    HostActionRequest,
    JoinRoomRequest,
    PreAuctionModeRequest,
    PredictionRequest,
    ReadyRequest,
    RtmCounterRequest,
    RtmDecisionRequest,
    RtmShortlistRequest,
    SelectTeamRequest,
    SkipEntireVoteRequest,
    UpdateRoomConfigRequest,
)
from app.services.auction_engine import (
    close_current_lot,
    complete_auction,
    end_accelerated_round,
    initiate_skip_entire_auction,
    is_auction_controller,
    launch_accelerated_round,
    pause_auction,
    place_bid,
    resolve_rtm_counter,
    resolve_rtm_decision,
    resume_auction,
    serialize_room_state,
    set_participant_auto_skip,
    skip_player,
    start_accelerated_requirements,
    start_auction,
    submit_accelerated_requirements,
    vote_skip_entire_auction,
)
from app.services.multiplayer import create_room, join_room, select_franchise, ws_manager

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


def _get_room_or_404(db: Session, code: str) -> AuctionRoom:
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    return room


def _get_participant_or_403(db: Session, room: AuctionRoom, token: str) -> AuctionParticipant:
    p = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == token)
        .first()
    )
    if not p:
        raise HTTPException(status_code=403, detail="Invalid session token for this room.")
    return p


@router.get("")
def list_rooms(db: Session = Depends(get_db)):
    rooms = db.query(AuctionRoom).order_by(AuctionRoom.created_at.desc()).limit(30).all()
    return [
        {
            "room_code": r.room_code,
            "name": r.name,
            "season_year": r.season.year,
            "season_name": r.season.name,
            "status": r.status,
            "participant_count": len(r.participants),
            "team_count": len(r.auction_teams),
            "ai_difficulty": r.ai_difficulty,
            "created_at": r.created_at.isoformat(),
        }
        for r in rooms
    ]


@router.post("")
async def api_create_room(body: CreateRoomRequest, db: Session = Depends(get_db)):
    try:
        room, host = create_room(
            db=db,
            season_year=body.season_year,
            room_name=body.room_name,
            host_name=body.host_name,
            ai_difficulty=body.ai_difficulty,
            hammer_mode=body.hammer_mode,
            bid_timer_seconds=body.bid_timer_seconds,
            enable_retentions=body.enable_retentions,
            enable_rtm=body.enable_rtm,
            purse_mode=body.purse_mode,
            host_role=body.host_role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    state = serialize_room_state(db, room)
    return {
        "session_token": host.session_token,
        "participant_id": host.id,
        "room": state,
    }


@router.post("/{code}/join")
async def api_join_room(code: str, body: JoinRoomRequest, db: Session = Depends(get_db)):
    try:
        room, participant, reconnected = join_room(
            db=db,
            room_code=code,
            display_name=body.display_name,
            session_token=body.session_token,
            role=body.role,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return {
        "session_token": participant.session_token,
        "participant_id": participant.id,
        "reconnected": reconnected,
        "room": state,
    }


@router.get("/{code}")
def api_get_room(code: str, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    return serialize_room_state(db, room)


@router.post("/{code}/select-team")
async def api_select_team(code: str, body: SelectTeamRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    try:
        select_franchise(db, room, participant, body.auction_team_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/ready")
async def api_set_ready(code: str, body: ReadyRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    participant.is_ready = body.is_ready
    db.commit()
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/config")
async def api_update_config(code: str, body: UpdateRoomConfigRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not participant.is_host:
        raise HTTPException(status_code=403, detail="Only the room host can update auction settings.")

    # Host may switch hammer_mode mid-auction; other settings require lobby
    only_hammer = (
        body.hammer_mode is not None
        and body.ai_difficulty is None
        and body.bid_timer_seconds is None
        and body.enable_retentions is None
        and body.enable_rtm is None
        and body.purse_mode is None
    )
    if room.status != "lobby" and not only_hammer:
        raise HTTPException(status_code=400, detail="Settings can only be changed in the lobby.")

    rule = room.season.rules
    if body.hammer_mode in ("auto", "manual"):
        room.hammer_mode = body.hammer_mode
    if body.ai_difficulty in ("easy", "medium", "hard"):
        room.ai_difficulty = body.ai_difficulty
    if body.bid_timer_seconds is not None:
        room.bid_timer_seconds = body.bid_timer_seconds
    if body.enable_retentions is not None:
        room.enable_retentions = body.enable_retentions
    if body.enable_rtm is not None:
        room.enable_rtm = bool(body.enable_rtm and rule.rtm_enabled)
        # Update RTM cards on teams accordingly
        from app.db.models import SeasonTeam
        for team in room.auction_teams:
            st = db.query(SeasonTeam).filter(SeasonTeam.season_id == room.season_id, SeasonTeam.team_id == team.team_id).first()
            team.rtm_cards_remaining = (st.rtm_cards_available if st else 0) if room.enable_rtm else 0
    if body.purse_mode in ("historical", "scaled"):
        room.purse_mode = body.purse_mode
        from app.db.models import SeasonPlayer, SeasonTeam, Retention
        eligible = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == room.season_id, SeasonPlayer.is_auction_eligible == True).count()  # noqa: E712
        ret_cnt = db.query(Retention).filter(Retention.season_id == room.season_id).count() if room.enable_retentions else 0
        avg = max(1, (eligible + ret_cnt) // max(1, len(room.auction_teams)))
        base_purse = rule.total_purse
        if room.purse_mode == "scaled":
            scale = min(1.0, max(0.35, avg / max(1, rule.min_squad_size)))
            base_purse = round(rule.total_purse * scale, 2)
        for team in room.auction_teams:
            st = db.query(SeasonTeam).filter(SeasonTeam.season_id == room.season_id, SeasonTeam.team_id == team.team_id).first()
            tp = st.starting_purse_override if (st and st.starting_purse_override and room.purse_mode == "historical") else base_purse
            team.starting_purse = tp
            team.remaining_purse = tp

    db.commit()
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/start")
async def api_start_auction(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not is_auction_controller(room, participant):
        raise HTTPException(status_code=403, detail="Only the assigned Auctioneer or Room Host can start the auction.")

    # Auto-assign a franchise to host only if host is a franchise_owner without a team
    if participant.role == "franchise_owner":
        host_team = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id).first()
        if not host_team:
            open_team = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == None).first()  # noqa: E711
            if open_team:
                open_team.participant_id = participant.id
                open_team.is_ai = False
                db.flush()

    # Check non-controller franchise owners' ready statuses
    not_ready = [p.display_name for p in room.participants if not p.is_host and p.role == "franchise_owner" and not p.is_ready]
    if not_ready:
        raise HTTPException(status_code=400, detail=f"Waiting for participant(s) to ready up: {', '.join(not_ready)}")

    try:
        start_auction(db, room)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.6)
    ws_manager.ensure_room_loop(room.room_code)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/bid")
async def api_place_bid(code: str, body: BidRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if participant.role != "franchise_owner":
        raise HTTPException(status_code=403, detail=f"Participants in '{participant.role}' mode cannot place bids.")
    team = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .first()
    )
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")

    ok, msg, _ = place_bid(db, room, team, body.amount, is_ai=False)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.4)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/skip")
async def api_skip_player(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg, all_skipped = skip_player(db, room, participant)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    if all_skipped:
        # Let AI teams evaluate immediately on next tick
        ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=0.25)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/auto-skip")
async def api_auto_skip(code: str, body: AutoSkipRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg, all_skipped = set_participant_auto_skip(db, room, participant, body.auto_skip)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    if all_skipped and room.status == "live" and room.lot_phase == "bidding":
        ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=0.25)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/skip-auction/initiate")
async def api_initiate_skip_entire_auction(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg, completed = initiate_skip_entire_auction(db, room, participant)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    if not completed:
        ws_manager.ensure_room_loop(room.room_code)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/skip-auction/vote")
async def api_vote_skip_entire_auction(code: str, body: SkipEntireVoteRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg, _ = vote_skip_entire_auction(db, room, participant, body.agree)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/accelerated/start")
async def api_accelerated_start(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg = start_accelerated_requirements(db, room, participant)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/accelerated/requirements")
async def api_accelerated_requirements(code: str, body: AcceleratedRequirementsRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if participant.role != "franchise_owner":
        raise HTTPException(status_code=403, detail=f"Participants in '{participant.role}' mode cannot place bids.")
    team = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .first()
    )
    if not team:
        raise HTTPException(status_code=400, detail="You must control a franchise to submit requirements.")
    ok, msg = submit_accelerated_requirements(db, room, team, body.requirements)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/accelerated/launch")
async def api_accelerated_launch(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg = launch_accelerated_round(db, room, participant)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    ws_manager.ensure_room_loop(room.room_code)
    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.1)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/accelerated/end")
async def api_accelerated_end(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg = end_accelerated_round(db, room, participant)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/rtm")
async def api_rtm_decision(code: str, body: RtmDecisionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    team = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id).first()
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")

    ok, msg = resolve_rtm_decision(db, room, team, body.exercise, is_ai=False)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.2)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/rtm-counter")
async def api_rtm_counter(code: str, body: RtmCounterRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    team = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id).first()
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")

    ok, msg = resolve_rtm_counter(db, room, team, body.raise_amount, is_ai=False)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)

    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.2)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/pause")
async def api_pause(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not is_auction_controller(room, participant):
        raise HTTPException(status_code=403, detail="Only the assigned Auctioneer or Host can pause.")
    pause_auction(db, room)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/resume")
async def api_resume(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not is_auction_controller(room, participant):
        raise HTTPException(status_code=403, detail="Only the assigned Auctioneer or Host can resume.")
    resume_auction(db, room)
    ws_manager.ensure_room_loop(room.room_code)
    ws_manager.reset_ai_cooldown(room.room_code, delay_seconds=1.3)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/close-lot")
async def api_close_lot(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    """Auctioneer gavel: immediately close bidding on current lot."""
    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not is_auction_controller(room, participant):
        raise HTTPException(status_code=403, detail="Only the assigned Auctioneer or Host can drop the gavel.")
    close_current_lot(db, room)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.post("/{code}/finish-now")
async def api_finish_now(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    """Auctioneer or Host can conclude the simulation and generate full results & rankings.
    Requires explicit confirmation (`force=True`) if any team has fewer than `effective_min_squad` (15) members.
    """
    from app.services.rule_engine import get_team_squad_counts

    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    if not is_auction_controller(room, participant):
        raise HTTPException(status_code=403, detail="Only the assigned Auctioneer or Host can end the auction.")

    under_min = []
    for t in room.auction_teams:
        cnt = get_team_squad_counts(db, room.id, t.id)["total"]
        if cnt < room.effective_min_squad:
            under_min.append(f"{t.historical_code} ({cnt}/{room.effective_min_squad})")
    if under_min and not body.force:
        raise HTTPException(
            status_code=400,
            detail=f"Teams still below the {room.effective_min_squad}-player minimum: {', '.join(under_min)}. Confirm end auction to proceed anyway.",
        )

    complete_auction(db, room)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.get("/{code}/lots")
def api_get_room_lots(code: str, db: Session = Depends(get_db)):
    """Return full lot status board for the room (retained, sold, active, upcoming, unsold)."""
    from app.db.models import AuctionPurchase, SeasonPlayer

    room = _get_room_or_404(db, code)
    purchases = {
        p.season_player_id: p
        for p in db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id).all()
    }
    team_map = {t.id: t for t in room.auction_teams}
    unsold_set = set(room.unsold_ids_json or [])
    all_sps = (
        db.query(SeasonPlayer)
        .filter(SeasonPlayer.season_id == room.season_id)
        .order_by(SeasonPlayer.lot_order, SeasonPlayer.id)
        .all()
    )
    out = []
    for sp in all_sps:
        pur = purchases.get(sp.id)
        if pur:
            bt = team_map.get(pur.auction_team_id)
            status = pur.acquisition_type if pur.acquisition_type in ("retained", "draft") else "sold"
            sold_to = bt.historical_code if bt else None
            sold_price = round(pur.price, 2)
        elif room.current_season_player_id == sp.id and room.status in ("live", "paused"):
            status = "active"
            sold_to = None
            sold_price = None
        elif sp.id in unsold_set:
            status = "unsold"
            sold_to = None
            sold_price = None
        else:
            status = "upcoming"
            sold_to = None
            sold_price = None

        out.append(
            {
                "season_player_id": sp.id,
                "full_name": sp.player.full_name,
                "nationality": sp.player.nationality,
                "is_overseas": sp.player.is_overseas,
                "primary_role": sp.player.primary_role,
                "lot_set": sp.lot_set,
                "base_price": round(sp.base_price, 2),
                "rtm_eligible": bool(sp.rtm_eligible and room.season.rules.rtm_enabled and room.enable_rtm),
                "previous_team_code": sp.previous_team.code if sp.previous_team else None,
                "status": status,
                "sold_to": sold_to,
                "sold_price": sold_price,
            }
        )
    return out


@router.post("/{code}/predictions")
async def api_submit_prediction(code: str, body: PredictionRequest, db: Session = Depends(get_db)):
    from app.services.auction_intelligence import submit_prediction

    room = _get_room_or_404(db, code)
    part = _get_participant_or_403(db, room, body.session_token)
    ok, msg, pred = submit_prediction(
        db=db,
        room=room,
        participant=part,
        season_player_id=body.season_player_id,
        predicted_price=body.predicted_price,
        predicted_team_id=body.predicted_team_id,
        predicted_outcome=body.predicted_outcome,
        predicted_rtm=body.predicted_rtm,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return {"message": msg, "prediction": pred}


@router.get("/{code}/demand-analytics")
def api_get_demand_analytics(code: str, db: Session = Depends(get_db)):
    from app.services.squad_analysis import compute_demand_analytics

    room = _get_room_or_404(db, code)
    return compute_demand_analytics(db, room)


@router.get("/{code}/hidden-gems")
def api_get_hidden_gems(code: str, token: str = "", db: Session = Depends(get_db)):
    from app.services.squad_analysis import detect_hidden_gems

    room = _get_room_or_404(db, code)
    team = None
    if token:
        part = (
            db.query(AuctionParticipant)
            .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == token)
            .first()
        )
        if part:
            team = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == part.id).first()
    return {"gems": detect_hidden_gems(db, room, team=team, limit=8)}


@router.post("/{code}/role")
async def api_assign_role(code: str, body: AssignRoleRequest, db: Session = Depends(get_db)):
    from app.services.multiplayer import set_participant_role

    room = _get_room_or_404(db, code)
    host = _get_participant_or_403(db, room, body.session_token)
    try:
        set_participant_role(db, room, host, body.target_participant_id, body.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return state


@router.get("/{code}/pre-auction")
def api_get_pre_auction(code: str, token: str = "", db: Session = Depends(get_db)):
    from app.services.pre_auction import get_pre_auction_overview

    room = _get_room_or_404(db, code)
    viewer = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == token)
        .first()
        if token
        else None
    )
    return get_pre_auction_overview(db, room, viewer)


@router.post("/{code}/pre-auction/mode")
async def api_set_pre_auction_mode(code: str, body: PreAuctionModeRequest, db: Session = Depends(get_db)):
    from app.services.pre_auction import set_pre_auction_mode

    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    ok, msg = set_pre_auction_mode(db, room, participant, body.mode)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    state = serialize_room_state(db, room)
    await ws_manager.broadcast_state(room.room_code, state)
    return {"message": msg, "room": state}


@router.post("/{code}/pre-auction/retentions")
async def api_update_custom_retentions(code: str, body: CustomRetentionsRequest, db: Session = Depends(get_db)):
    from app.services.pre_auction import get_pre_auction_overview, update_team_custom_retentions

    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    team = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .first()
    )
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")
    ok, msg, _ = update_team_custom_retentions(db, room, team, body.season_player_ids)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    await ws_manager.broadcast_state(room.room_code, serialize_room_state(db, room))
    return {"message": msg, "overview": get_pre_auction_overview(db, room, participant)}


@router.post("/{code}/pre-auction/rtm-shortlist")
def api_update_rtm_shortlist(code: str, body: RtmShortlistRequest, db: Session = Depends(get_db)):
    from app.services.pre_auction import get_pre_auction_overview, update_team_rtm_shortlist

    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    team = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .first()
    )
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")
    ok, msg = update_team_rtm_shortlist(db, room, team, body.shortlist)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"message": msg, "overview": get_pre_auction_overview(db, room, participant)}


@router.post("/{code}/pre-auction/confirm")
async def api_confirm_pre_auction(code: str, body: HostActionRequest, db: Session = Depends(get_db)):
    from app.services.pre_auction import confirm_team_pre_auction, get_pre_auction_overview

    room = _get_room_or_404(db, code)
    participant = _get_participant_or_403(db, room, body.session_token)
    team = (
        db.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == participant.id)
        .first()
    )
    if not team:
        raise HTTPException(status_code=400, detail="You do not control a franchise in this room.")
    ok, msg = confirm_team_pre_auction(db, room, team)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    db.refresh(room)
    await ws_manager.broadcast_state(room.room_code, serialize_room_state(db, room))
    return {"message": msg, "overview": get_pre_auction_overview(db, room, participant)}
