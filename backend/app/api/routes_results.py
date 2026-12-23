from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import AuctionParticipant, AuctionResult, AuctionRoom, AuctionTeam
from app.schemas.api_schemas import (
    AutoLineupRequest,
    ReweightResultsRequest,
    SimulateTournamentRequest,
    SubmitLineupRequest,
)
from app.services.evaluation_engine import evaluate_room
from app.services.tournament_engine import (
    generate_auto_xi,
    get_room_lineups,
    simulate_tournament,
    submit_team_lineup,
)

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


@router.get("/rooms/{code}/lineups")
def api_get_room_lineups(code: str, db: Session = Depends(get_db)):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    return get_room_lineups(db, room)


@router.post("/rooms/{code}/lineups/auto")
def api_auto_lineup(code: str, body: AutoLineupRequest, db: Session = Depends(get_db)):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    participant = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == body.session_token)
        .first()
    )
    if not participant:
        raise HTTPException(status_code=403, detail="Invalid session token.")
    team = db.query(AuctionTeam).filter(AuctionTeam.id == body.auction_team_id, AuctionTeam.room_id == room.id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    if team.participant_id != participant.id and not participant.is_host:
        raise HTTPException(status_code=403, detail="You do not control this franchise.")
    if room.lineups_locked:
        raise HTTPException(status_code=400, detail="Lineups are locked for the simulated tournament.")

    lineup = generate_auto_xi(db, room, team, strategy=body.strategy)
    team.submitted_xi_json = lineup
    db.commit()
    return {"lineup": lineup, "room_lineups": get_room_lineups(db, room)}


@router.post("/rooms/{code}/lineups/submit")
def api_submit_lineup(code: str, body: SubmitLineupRequest, db: Session = Depends(get_db)):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    participant = (
        db.query(AuctionParticipant)
        .filter(AuctionParticipant.room_id == room.id, AuctionParticipant.session_token == body.session_token)
        .first()
    )
    if not participant:
        raise HTTPException(status_code=403, detail="Invalid session token.")
    team = db.query(AuctionTeam).filter(AuctionTeam.id == body.auction_team_id, AuctionTeam.room_id == room.id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    if team.participant_id != participant.id and not participant.is_host:
        raise HTTPException(status_code=403, detail="You do not control this franchise.")

    ok, errors, res = submit_team_lineup(
        db=db,
        room=room,
        team=team,
        player_ids=body.player_ids,
        captain_id=body.captain_id,
        vice_captain_id=body.vice_captain_id,
        wicketkeeper_id=body.wicketkeeper_id,
        primary_bowlers=body.primary_bowlers,
        secondary_bowlers=body.secondary_bowlers,
        is_auto=False,
    )
    if not ok:
        raise HTTPException(status_code=400, detail=" | ".join(errors))
    return {"lineup": res, "room_lineups": get_room_lineups(db, room)}


@router.post("/rooms/{code}/simulate-tournament")
def api_simulate_tournament(code: str, body: SimulateTournamentRequest, db: Session = Depends(get_db)):
    room = db.query(AuctionRoom).filter(AuctionRoom.room_code == code.strip().upper()).first()
    if not room:
        raise HTTPException(status_code=404, detail=f"Room '{code}' not found.")
    return simulate_tournament(
        db,
        room,
        num_simulations=body.num_simulations,
        seed=body.seed,
        lock_lineups=True,
        scenario_mode=body.scenario_mode,
    )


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
