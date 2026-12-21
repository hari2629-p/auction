"""End-to-end tests for Skip Entire Auction, AI Squad Completion, Set-Preserving Randomization,
Playing XI Builder (Manual + Auto + Validation), and Match-Level Tournament Simulation (2018 & 2025).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.data.seed import seed_all
from app.db.database import Base
from app.db.models import AuctionPurchase, AuctionTeam
from app.services.auction_engine import (
    build_lot_queue,
    initiate_skip_entire_auction,
    serialize_room_state,
    vote_skip_entire_auction,
)
from app.services.multiplayer import create_room, join_room, select_franchise
from app.services.tournament_engine import (
    generate_auto_xi,
    get_room_lineups,
    simulate_tournament,
    submit_team_lineup,
    validate_playing_xi,
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    seed_all(session)
    yield session
    session.close()


def test_skip_entire_auction_consent_disconnect_and_ai_completion(db):
    room, host = create_room(db, season_year=2018, room_name="Skip All", host_name="Alice")
    _, p2, _ = join_room(db, room.room_code, "Bob")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    mi = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "MI").first()
    select_franchise(db, room, host, csk.id)
    select_franchise(db, room, p2, mi.id)

    # 1. Disconnected participant -> cannot initiate skip
    p2.is_connected = False
    db.commit()
    ok_disc, msg_disc, _ = initiate_skip_entire_auction(db, room, host)
    assert not ok_disc
    assert "disconnected" in msg_disc.lower()

    # 2. Reconnect p2 -> initiate -> p2 rejects -> cancelled
    p2.is_connected = True
    db.commit()
    ok_init, _, completed_init = initiate_skip_entire_auction(db, room, host)
    assert ok_init and not completed_init
    ok_rej, _, completed_rej = vote_skip_entire_auction(db, room, p2, agree=False)
    assert ok_rej and not completed_rej
    assert room.skip_auction_vote_json["status"] == "cancelled"
    assert room.status == "lobby"

    # 3. Re-initiate -> p2 agrees -> unanimous -> AI completes all 8 squads legally
    ok_init2, _, _ = initiate_skip_entire_auction(db, room, host)
    assert ok_init2
    ok_acc, _, completed_acc = vote_skip_entire_auction(db, room, p2, agree=True)
    assert ok_acc and completed_acc
    assert room.status == "completed"

    state = serialize_room_state(db, room)
    assert state["pool_summary"]["total_players"] >= 200
    for t in state["teams"]:
        assert t["squad_count"] >= 15
        assert t["squad_count"] <= room.effective_max_squad
        assert t["overseas_count"] <= room.season.rules.max_overseas_in_squad
        assert t["remaining_purse"] >= 0.0


def test_reproducible_set_preserving_randomization(db):
    r1, _ = create_room(db, season_year=2018, room_name="Seed 1", host_name="A")
    r2, _ = create_room(db, season_year=2018, room_name="Seed 2", host_name="B")
    q1_a = build_lot_queue(db, r1)
    q1_b = build_lot_queue(db, r1)
    q2 = build_lot_queue(db, r2)
    assert q1_a == q1_b
    assert q1_a != q2


def test_playing_xi_builder_and_tournament_sim_2018_and_2025(db):
    # 1. IPL 2018 full workflow
    room18, host18 = create_room(db, season_year=2018, room_name="Tourney 2018", host_name="Host18")
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room18.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room18, host18, csk.id)
    ok, _, completed = initiate_skip_entire_auction(db, room18, host18)
    assert ok and completed

    lineups = get_room_lineups(db, room18)
    assert len(lineups["teams"]) == 8
    csk_data = next(t for t in lineups["teams"] if t["code"] == "CSK")

    # Invalid manual XI (only 5 players) must fail validation
    ok_bad, errs_bad, _ = validate_playing_xi(db, room18, csk, [p["season_player_id"] for p in csk_data["squad"][:5]], None, None)
    assert not ok_bad and len(errs_bad) > 0

    # Auto Lineup generates legal 11-player XI
    auto_xi = generate_auto_xi(db, room18, csk)
    assert len(auto_xi["player_ids"]) == 11
    assert auto_xi["overseas_count"] <= room18.season.rules.max_overseas_in_xi

    # Submit manual XI (reordered)
    reordered = list(reversed(auto_xi["player_ids"]))
    ok_sub, errs_sub, _ = submit_team_lineup(
        db,
        room18,
        csk,
        player_ids=reordered,
        captain_id=auto_xi["captain_id"],
        vice_captain_id=auto_xi["vice_captain_id"],
        wicketkeeper_id=auto_xi["wicketkeeper_id"],
    )
    assert ok_sub and not errs_sub

    # Simulate 2018 Tournament (using submitted XIs)
    sim18 = simulate_tournament(db, room18, num_simulations=15, seed="TEST2018")
    assert sim18["is_simulated"] is True
    assert len(sim18["featured_standings"]) == 8
    assert len(sim18["playoffs"]) == 4
    assert len(sim18["probabilities"]) == 8
    assert sim18["actual_historical_standings"]["champion"] == "CSK"

    # 2. IPL 2025 (10-team, ₹120 Cr, updated RTM)
    room25, host25 = create_room(db, season_year=2025, room_name="Tourney 2025", host_name="Host25")
    mi25 = db.query(AuctionTeam).filter(AuctionTeam.room_id == room25.id, AuctionTeam.historical_code == "MI").first()
    select_franchise(db, room25, host25, mi25.id)
    ok25, _, comp25 = initiate_skip_entire_auction(db, room25, host25)
    assert ok25 and comp25
    sim25 = simulate_tournament(db, room25, num_simulations=10, seed="TEST2025")
    assert sim25["season_year"] == 2025
    assert len(sim25["featured_standings"]) == 10
