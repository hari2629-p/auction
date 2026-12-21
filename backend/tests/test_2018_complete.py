"""Comprehensive validation tests for IPL 2018 pool, RTM ownership, Skip Player,
AI bidding, multi-factor evaluation, scenario simulations, and season reports.
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import AuctionPurchase, AuctionRoom, AuctionTeam, Season, SeasonPlayer
from app.data.seed import seed_all
from app.services.ai_engine import pick_ai_bidder
from app.services.auction_engine import (
    advance_to_next_lot,
    close_current_lot,
    complete_auction,
    open_current_lot,
    place_bid,
    resolve_rtm_decision,
    serialize_room_state,
    skip_player,
    start_auction,
)
from app.services.evaluation_engine import evaluate_room
from app.services.multiplayer import create_room, join_room, select_franchise


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    seed_all(session)
    yield session
    session.close()


def test_2018_complete_pool_and_no_duplicates(db):
    season = db.query(Season).filter(Season.year == 2018).first()
    assert season is not None
    sps = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == season.id).all()
    assert len(sps) >= 200  # 18 retentions + 169 sold + 11 replacements + 24 unsold = 222
    player_ids = [sp.player_id for sp in sps]
    assert len(player_ids) == len(set(player_ids))
    unsold_pool = [sp for sp in sps if "unsold" in sp.lot_set.lower()]
    assert len(unsold_pool) >= 20


def test_2018_rtm_ownership_and_attribution(db):
    room, host = create_room(db, season_year=2018, room_name="RTM Ownership", host_name="Alice")
    mi = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "MI").first()
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, csk.id)
    start_auction(db, room)

    # Find an RTM-eligible player whose previous team is MI
    rtm_sp = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.rtm_eligible == True,  # noqa: E712
            SeasonPlayer.previous_team_id == mi.team_id,
        )
        .first()
    )
    assert rtm_sp is not None

    queue = list(room.lot_queue_json)
    room.current_lot_index = queue.index(rtm_sp.id)
    open_current_lot(db, room)
    db.commit()

    # CSK (Team A) places the highest bid
    csk_before = csk.remaining_purse
    mi_before = mi.remaining_purse
    ok, _, amt = place_bid(db, room, csk, rtm_sp.base_price)
    assert ok

    phase = close_current_lot(db, room)
    assert phase == "rtm_pending"
    assert room.rtm_eligible_auction_team_id == mi.id

    # MI (Team B) exercises RTM
    ok_rtm, _ = resolve_rtm_decision(db, room, mi, exercise_rtm=True)
    assert ok_rtm
    db.refresh(room)
    db.refresh(mi)
    db.refresh(csk)

    # Verify MI is the sole owner everywhere, and CSK is NOT charged or given the player
    pur = db.query(AuctionPurchase).filter(AuctionPurchase.room_id == room.id, AuctionPurchase.season_player_id == rtm_sp.id).first()
    assert pur is not None
    assert pur.auction_team_id == mi.id
    assert pur.acquisition_type == "rtm"
    assert pur.rtm_claiming_team_id == mi.id
    assert pur.highest_bidding_team_id == csk.id
    assert room.final_winner_auction_team_id == mi.id
    assert room.current_bidder_auction_team_id == mi.id
    assert mi.remaining_purse == round(mi_before - amt, 2)
    assert csk.remaining_purse == csk_before

    state = serialize_room_state(db, room)
    mi_state = next(t for t in state["teams"] if t["code"] == "MI")
    csk_state = next(t for t in state["teams"] if t["code"] == "CSK")
    assert any(p["season_player_id"] == rtm_sp.id and p["acquisition_type"] == "rtm" for p in mi_state["purchases"])
    assert not any(p["season_player_id"] == rtm_sp.id for p in csk_state["purchases"])


def test_skip_player_flows(db):
    room, host = create_room(db, season_year=2018, room_name="Skip Test", host_name="Alice")
    _, p2, _ = join_room(db, room.room_code, "Bob")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    mi = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "MI").first()
    select_franchise(db, room, host, csk.id)
    select_franchise(db, room, p2, mi.id)
    start_auction(db, room)

    # 1. Partial skip: host skips, Bob has NOT skipped yet
    ok, _, all_skipped = skip_player(db, room, host)
    assert ok and not all_skipped

    # Bob can still bid
    sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    ok_bid, _, _ = place_bid(db, room, mi, sp.base_price)
    assert ok_bid

    # 2. Next lot: all humans skip -> AI evaluates and can buy or go unsold
    close_current_lot(db, room)
    advance_to_next_lot(db, room)
    ok1, _, all1 = skip_player(db, room, host)
    assert ok1 and not all1
    ok2, _, all2 = skip_player(db, room, p2)
    assert ok2 and all2

    sp2 = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
    ai_pick = pick_ai_bidder(db, room, room.season.rules, sp2)
    if ai_pick:
        ai_team, amt = ai_pick
        ok_ai, _, _ = place_bid(db, room, ai_team, amt, is_ai=True)
        assert ok_ai
    else:
        ph = close_current_lot(db, room)
        assert ph == "unsold"


def test_2018_evaluation_scenarios_and_season_report(db):
    room, host = create_room(db, season_year=2018, room_name="Eval 2018", host_name="Alice")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, csk.id)
    start_auction(db, room)

    # Simulate 25 AI purchases across teams so multiple teams have squads
    for _ in range(25):
        sp = db.query(SeasonPlayer).filter(SeasonPlayer.id == room.current_season_player_id).first()
        if not sp:
            break
        pick = pick_ai_bidder(db, room, room.season.rules, sp)
        if pick:
            ai_team, amt = pick
            place_bid(db, room, ai_team, amt, is_ai=True)
        ph = close_current_lot(db, room)
        if ph == "rtm_pending":
            rtm_t = db.query(AuctionTeam).filter(AuctionTeam.id == room.rtm_eligible_auction_team_id).first()
            resolve_rtm_decision(db, room, rtm_t, False, is_ai=True)
        advance_to_next_lot(db, room)

    complete_auction(db, room)
    res = evaluate_room(db, room)
    assert res["scenario_analysis"] is not None
    assert len(res["scenario_analysis"]["scenarios"]) == 7
    assert res["actual_season_standings"]["champion"] == "CSK"

    for team_eval in res["rankings"]:
        rep = team_eval["season_report"]
        assert "team_overview" in rep
        assert "team_composition" in rep
        assert "auction_performance" in rep
        assert "season_performance" in rep
        assert rep["season_performance"]["actual_historical"]["is_actual_historical"] is True
        assert rep["season_performance"]["simulated_squad_projection"]["is_simulated"] is True
