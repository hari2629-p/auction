"""Comprehensive tests for Canonical Player Identity, Demand-Based Accelerated Auction,
Budget Reserve Risk, Smarter AI (6 Humans + 2 AI), 4-Tier Player Ratings, and Season Coverage.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.data.seed import seed_all
from app.db.database import Base
from app.db.models import AuctionTeam, Player, SeasonPlayer
from app.services.ai_engine import pick_ai_bidder
from app.services.auction_engine import (
    close_current_lot,
    end_accelerated_round,
    launch_accelerated_round,
    place_bid,
    serialize_room_state,
    start_accelerated_requirements,
    start_auction,
    submit_accelerated_requirements,
)
from app.services.evaluation_engine import evaluate_room, score_player_performance
from app.services.multiplayer import create_room, join_room, select_franchise
from app.services.player_identity import consolidate_duplicate_players, resolve_canonical_player
from app.services.squad_analysis import analyze_team_squad_and_budget, evaluate_bid_risk


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    seed_all(session)
    yield session
    session.close()


def test_canonical_player_identity_and_no_false_merges(db):
    p1 = resolve_canonical_player(db, "JP Duminy", nationality="South Africa")
    p2 = resolve_canonical_player(db, "Jean-Paul Duminy", nationality="South Africa")
    assert p1.id == p2.id
    assert p1.full_name == "Jean-Paul Duminy"

    # Different nationality must not be blindly merged
    p3 = resolve_canonical_player(db, "Jean-Paul Duminy", nationality="England")
    assert p3.id != p1.id

    res = consolidate_duplicate_players(db)
    assert res["detected"] == 0  # already canonicalized


def test_demand_based_accelerated_auction_flow(db):
    room, host = create_room(db, season_year=2018, room_name="Accel Test", host_name="Alice")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, csk.id)
    start_auction(db, room)

    ok_s, _ = start_accelerated_requirements(db, room, host)
    assert ok_s
    assert room.accelerated_active is True
    assert room.accelerated_phase == "collecting_requirements"

    ok_r, _ = submit_accelerated_requirements(db, room, csk, {"WK": 1, "FINISHER": 1, "PACER": 1})
    assert ok_r

    ok_l, _ = launch_accelerated_round(db, room, host)
    assert ok_l
    assert room.accelerated_phase == "bidding"
    # No duplicate season_player_ids in accelerated pool
    q = list(room.lot_queue_json or [])
    assert len(q) == len(set(q)) and len(q) > 0

    state = serialize_room_state(db, room)
    assert state["accelerated"]["active"] is True
    assert len(state["accelerated"]["progress"]) == 3

    ok_e, _ = end_accelerated_round(db, room, host)
    assert ok_e
    assert room.accelerated_active is False


def test_budget_reserve_and_smarter_ai_6_humans_2_ai(db):
    room, host = create_room(db, season_year=2018, room_name="6H2A", host_name="H1")
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    select_franchise(db, room, host, teams[0].id)
    for idx in range(1, 6):
        _, p, _ = join_room(db, room.room_code, f"H{idx + 1}")
        select_franchise(db, room, p, teams[idx].id)

    start_auction(db, room)

    # Check reserve risk warning on teams[0]
    b = analyze_team_squad_and_budget(db, room, teams[0])
    assert b["safe_bidding_budget"] <= b["remaining_purse"]
    risk_high = evaluate_bid_risk(db, room, teams[0], b["remaining_purse"] - 10.0)
    assert risk_high["is_risky"] is True
    assert risk_high["warning"] is not None

    # Simulate 25 lots where AI teams (teams[6], teams[7]) actively compete
    ai_buys = 0
    for _ in range(25):
        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
        if not sp:
            break
        pick = pick_ai_bidder(db, room, room.season.rules, sp)
        if pick:
            ai_team, amt = pick
            if ai_team.is_ai:
                ok, _, _ = place_bid(db, room, ai_team, amt, is_ai=True)
                if ok:
                    ai_buys += 1
        close_current_lot(db, room)
        from app.services.auction_engine import advance_to_next_lot
        advance_to_next_lot(db, room)

    assert ai_buys >= 5  # AI actively competes rather than hoarding purse


def test_four_tier_rating_status_and_coverage(db):
    room, host = create_room(db, season_year=2018, room_name="Ratings", host_name="H1")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, csk.id)
    start_auction(db, room)

    sps = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == room.season_id).all()
    statuses = set()
    for sp in sps:
        r = score_player_performance(sp, sp.stats)
        statuses.add(r["rating_status"])
        if r["rating_status"] == "estimated":
            assert r["score"] is not None and r["score"] > 0.0  # never coerced to 0
            assert r["confidence"] == 0.25

    assert "rated" in statuses
    assert "estimated" in statuses

    res = evaluate_room(db, room)
    for t in res["rankings"]:
        assert "data_coverage_pct" in t
