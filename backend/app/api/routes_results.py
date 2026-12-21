from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import AuctionResult, AuctionRoom
from app.schemas.api_schemas import ReweightResultsRequest
from app.services.evaluation_engine import evaluate_room

router = APIRouter(prefix="/api", tags=["results"])


@router.get("/rooms/{code}/results")
def get_room_results(
    code: str,
    w_perf: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    w_bal: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    w_dep: Optional[float] = Query(default=None, ge=0.0, le=1.0),
    db: Session = Depends(get_db),
):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")

    custom_weights = None
    if w_perf is not None and w_bal is not None and w_dep is not None:
        custom_weights = {"performance": w_perf, "balance": w_bal, "depth": w_dep}
        room.weights_json = custom_weights
        db.commit()

    return evaluate_room(db, room, weights=custom_weights)


@router.post("/rooms/{code}/results/reweight")
def reweight_room_results(code: str, body: ReweightResultsRequest, db: Session = Depends(get_db)):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    weights = {"performance": body.performance, "balance": body.balance, "depth": body.depth}
    room.weights_json = weights
    db.commit()
    return evaluate_room(db, room, weights=weights)


@router.get("/history")
def list_history(db: Session = Depends(get_db)):
    rooms = (
        db.query(AuctionRoom)
        .filter(AuctionRoom.status == "completed")
        .order_by(AuctionRoom.completed_at.desc())
        .limit(50)
        .all()
    )
    out = []
    for r in rooms:
        champ = (
            db.query(AuctionResult)
            .filter(AuctionResult.room_id == r.id, AuctionResult.is_champion == True)  # noqa: E712
            .first()
        )
        out.append(
            {
                "room_code": r.room_code,
                "name": r.name,
                "season_year": r.season.year,
                "season_name": r.season.name,
                "currency": r.season.currency,
                "participant_count": len(r.participants),
                "team_count": len(r.auction_teams),
                "ai_difficulty": r.ai_difficulty,
                "completed_at": r.completed_at.isoformat() if r.completed_at else None,
                "champion": (
                    {
                        "code": champ.auction_team.historical_code,
                        "name": champ.auction_team.historical_name,
                        "total_score": champ.total_score,
                        "total_spent": champ.total_spent,
                        "is_ai": champ.auction_team.is_ai,
                    }
                    if champ
                    else None
                ),
            }
        )
    return out
