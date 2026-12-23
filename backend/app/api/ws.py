from __future__ import annotations

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.db.database import SessionLocal
from app.db.models import AuctionParticipant, AuctionRoom, AuctionTeam
from app.services.auction_engine import append_event, serialize_room_state
from app.services.multiplayer import ws_manager

router = APIRouter()


@router.websocket("/ws/rooms/{code}")
async def room_websocket(websocket: WebSocket, code: str, token: str = Query(default="")):
    room_code = code.strip().upper()
    participant_id = None

    db = SessionLocal()
    try:
        room = db.query(AuctionRoom).filter(AuctionRoom.room_code == room_code).first()
        if not room:
            await websocket.close(code=4004, reason="Room not found")
            return

        if token:
            p = (
                db.query(AuctionParticipant)
                .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == token)
                .first()
            )
            if p:
                participant_id = p.id
                p.is_connected = True
                owned = (
                    db.query(AuctionTeam)
                    .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == p.id)
                    .first()
                )
                if owned and owned.is_disconnected_ai_takeover:
                    owned.is_disconnected_ai_takeover = False
                    append_event(room, "system", f"{p.display_name} reconnected and resumed control of {owned.historical_code}.")
                db.commit()
                db.refresh(room)

        initial_state = serialize_room_state(db, room)
    finally:
        db.close()

    await ws_manager.connect(room_code, websocket, participant_id=participant_id)
    await websocket.send_json({"type": "state", "data": initial_state})
    await ws_manager.broadcast_state(room_code, initial_state)

    try:
        while True:
            msg = await websocket.receive_json()
            if msg.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        left_pid = ws_manager.disconnect(room_code, websocket)
        if left_pid:
            db = SessionLocal()
            try:
                room = db.query(AuctionRoom).filter(AuctionRoom.room_code == room_code).first()
                p = db.query(AuctionParticipant).filter(AuctionParticipant.id == left_pid).first()
                if room and p:
                    p.is_connected = False
                    owned = (
                        db.query(AuctionTeam)
                        .filter(AuctionTeam.room_id == room.id, AuctionTeam.participant_id == p.id)
                        .first()
                    )
                    if p.role == "auctioneer" and room.status == "live":
                        room.status = "paused"
                        append_event(
                            room,
                            "system",
                            f"Auctioneer {p.display_name} disconnected — auction paused safely until reconnection or host reassignment.",
                        )
                    elif owned and room.status in ("live", "paused"):
                        owned.is_disconnected_ai_takeover = True
                        append_event(
                            room,
                            "system",
                            f"{p.display_name} disconnected — AI taking temporary control of {owned.historical_code}.",
                        )
                    db.commit()
                    db.refresh(room)
                    state = serialize_room_state(db, room)
                else:
                    state = None
            finally:
                db.close()
            if state:
                await ws_manager.broadcast_state(room_code, state)
