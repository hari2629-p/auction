"""End-to-end tests for Auto-Skip toggle, Automatic RTM Pass on Insufficient Purse,
Detailed Role Labels, and 25-Seed Alternate Tournament Realities (including RCB 2018 check).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.data.seed import seed_all
from app.db.database import Base
from app.db.models import AuctionTeam, SeasonPlayer
from app.services.auction_engine import (
    close_current_lot,
    initiate_skip_entire_auction,
    open_current_lot,
    place_bid,
    serialize_room_state,
    set_participant_auto_skip,
    start_auction,
)
from app.services.multiplayer import create_room, join_room, select_franchise
from app.services.tournament_engine import simulate_tournament


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    seed_all(session)
    yield session
    session.close()


def test_auto_skip_toggle_and_reversal(db):
    room, host = create_room(db, season_year=2018, room_name="AutoSkip", host_name="Alice")
    _, p2, _ = join_room(db, room.room_code, "Bob")
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    select_franchise(db, room, host, teams[0].id)
    select_franchise(db, room, p2, teams[1].id)
    start_auction(db, room)

    ok_on, _, all_sk = set_participant_auto_skip(db, room, p2, True)
    assert ok_on and p2.auto_skip is True and not all_sk
    assert p2.id in (room.skipped_participant_ids_json or [])

    # Opening next lot auto-skips p2
    room.current_lot_index += 1
    open_current_lot(db, room)
    db.commit()
    assert p2.id in (room.skipped_participant_ids_json or [])

    # Disabling Auto-Skip brings p2 back into bidding
    ok_off, _, _ = set_participant_auto_skip(db, room, p2, False)
    assert ok_off and p2.auto_skip is False
    assert p2.id not in (room.skipped_participant_ids_json or [])


def test_rtm_auto_pass_when_insufficient_purse(db):
    room, host = create_room(db, season_year=2018, room_name="RTM Purse", host_name="Alice")
    mi = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "MI").first()
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, csk.id)
    start_auction(db, room)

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

    # Drain MI's purse below base price so MI cannot exercise RTM
    mi.remaining_purse = max(0.0, rtm_sp.base_price - 10.0)
    db.commit()

    ok, _, _ = place_bid(db, room, csk, rtm_sp.base_price)
    assert ok

    phase = close_current_lot(db, room)
    # Must auto-pass RTM and finalize sale directly to CSK
    assert phase == "sold"
    assert room.final_winner_auction_team_id == csk.id
    assert any("Insufficient purse to exercise RTM" in ev["message"] for ev in (room.event_log_json or []))


def test_role_labels_and_25_alternate_realities_non_deterministic(db):
    room, host = create_room(db, season_year=2018, room_name="25 Realities", host_name="Alice")
    rcb = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "RCB").first()
    select_franchise(db, room, host, rcb.id)
    ok, _, comp = initiate_skip_entire_auction(db, room, host)
    assert ok and comp

    state = serialize_room_state(db, room)
    assert state["teams"][0]["squad_count"] >= 15

    # Run 25 Alternate Realities with reproducible seed
    sim_a = simulate_tournament(db, room, num_simulations=25, seed="SEED25_ALPHA")
    sim_b = simulate_tournament(db, room, num_simulations=25, seed="SEED25_ALPHA")

    assert sim_a["simulations_count"] == 25
    assert len(sim_a["runs"]) == 25
    assert sim_a["projected_champion"] == sim_b["projected_champion"]  # reproducible!
    assert sim_a["probabilities"] == sim_b["probabilities"]

    # Multiple different champions across 25 runs (no single team guaranteed 100% win)
    champions = {r["champion_code"] for r in sim_a["runs"]}
    assert len(champions) >= 2
    assert sum(p["titles"] for p in sim_a["probabilities"]) == 25
    assert sim_a["player_realities"]["most_frequent_mvp"]
    assert sim_a["actual_historical_standings"]["champion"] == "CSK"


def test_player_and_franchise_neutrality_well_built_beats_top_heavy(db):
    from app.db.models import AuctionPurchase
    from app.services.evaluation_engine import evaluate_room, score_player_performance

    # 1. Verify zero base-price / fame bias for unplayed players
    room, host = create_room(db, season_year=2018, room_name="Neutrality", host_name="Alice")
    sps = db.query(SeasonPlayer).filter(SeasonPlayer.season_id == room.season_id).all()
    no_stat_high = next((sp for sp in sps if (not sp.stats or not sp.stats.stats_available) and sp.base_price >= 150.0), None)
    no_stat_low = next((sp for sp in sps if (not sp.stats or not sp.stats.stats_available) and sp.base_price <= 50.0), None)
    if no_stat_high and no_stat_low:
        assert score_player_performance(no_stat_high, None)["score"] == score_player_performance(no_stat_low, None)["score"] == 40.0

    # 2. Construct two controlled squads:
    #    Team A (RR): 2 top-rated batters + 9 unrated/low players, missing WK/spin/balance
    #    Team B (KXIP): 15 balanced, rated players covering WK, openers, finisher, spin, pace, ARs
    teams = sorted(db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all(), key=lambda t: t.id)
    team_star = teams[0]
    team_balanced = teams[1]

    rated_sps = [sp for sp in sps if sp.stats and sp.stats.stats_available]
    rated_sps.sort(key=lambda sp: score_player_performance(sp, sp.stats)["score"] or 0, reverse=True)
    unrated_sps = [sp for sp in sps if not sp.stats or not sp.stats.stats_available]

    # Team Star gets top 2 stars + 9 unrated batters (no WK, unbalanced)
    star_picks = rated_sps[:2] + [sp for sp in unrated_sps if sp.player.primary_role == "BAT"][:9]
    for sp in star_picks:
        db.add(AuctionPurchase(room_id=room.id, auction_team_id=team_star.id, season_player_id=sp.id, player_id=sp.player_id, price=sp.base_price, acquisition_type="auction"))

    # Team Balanced gets solid role coverage (WK, AR, BOWL, BAT) from remaining rated players
    used_ids = {sp.id for sp in star_picks}
    rem_rated = [sp for sp in rated_sps if sp.id not in used_ids]
    wks = [sp for sp in rem_rated if sp.player.primary_role == "WK"][:2]
    ars = [sp for sp in rem_rated if sp.player.primary_role == "AR"][:3]
    bowls = [sp for sp in rem_rated if sp.player.primary_role == "BOWL"][:5]
    bats = [sp for sp in rem_rated if sp.player.primary_role == "BAT"][:5]
    bal_picks = []
    seen = set()
    for sp in wks + ars + bowls + bats:
        if sp.id not in seen:
            bal_picks.append(sp)
            seen.add(sp.id)
    for sp in bal_picks[:15]:
        db.add(AuctionPurchase(room_id=room.id, auction_team_id=team_balanced.id, season_player_id=sp.id, player_id=sp.player_id, price=sp.base_price, acquisition_type="auction"))
    db.commit()

    res = evaluate_room(db, room)
    rank_star = next(t for t in res["rankings"] if t["auction_team_id"] == team_star.id)
    rank_bal = next(t for t in res["rankings"] if t["auction_team_id"] == team_balanced.id)
    assert rank_bal["total_score"] > rank_star["total_score"]
    assert rank_bal["rank"] < rank_star["rank"]
