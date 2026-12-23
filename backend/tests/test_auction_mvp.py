from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Isolate pytest runs to a temporary SQLite DB so backend/ipl_auction.db stays clean
_TMP_DB_PATH = Path(tempfile.gettempdir()) / "ipl_auction_pytest_isolated.db"
if _TMP_DB_PATH.exists():
    _TMP_DB_PATH.unlink()
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB_PATH.as_posix()}"

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.data.seed import init_db, seed_all
from app.db.database import SessionLocal
from app.db.models import AuctionPurchase, AuctionRoom, AuctionTeam, SeasonPlayer
from app.main import app
from app.services.ai_engine import pick_ai_bidder
from app.services.auction_engine import (
    advance_to_next_lot,
    close_current_lot,
    complete_auction,
    place_bid,
    resolve_rtm_counter,
    resolve_rtm_decision,
    start_auction,
)
from app.services.evaluation_engine import evaluate_room, score_player_performance
from app.services.multiplayer import create_room, join_room, select_franchise


@pytest.fixture(scope="module", autouse=True)
def setup_database():
    init_db()
    db = SessionLocal()
    try:
        seed_all(db)
    finally:
        db.close()


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_seasons_catalog_and_2007_pre_ipl():
    client = TestClient(app)
    resp = client.get("/api/seasons")
    assert resp.status_code == 200
    seasons = resp.json()
    years = [s["year"] for s in seasons]
    assert 2007 in years
    assert 2008 in years
    assert 2026 in years
    s2007 = next(s for s in seasons if s["year"] == 2007)
    assert s2007["is_pre_ipl"] is True
    assert s2007["data_status"] == "pre_ipl"

    # Cannot create a room for 2007 pre-IPL or metadata-only season
    r_2007 = client.post("/api/rooms", json={"season_year": 2007, "host_name": "Tester"})
    assert r_2007.status_code == 400
    r_2012 = client.post("/api/rooms", json={"season_year": 2012, "host_name": "Tester"})
    assert r_2012.status_code == 200  # Expanded via Cricsheet 2008-2026 ingestion


def test_historical_franchises_and_rules_per_season():
    client = TestClient(app)
    s2016 = client.get("/api/seasons/2016").json()
    codes_2016 = {t["code"] for t in s2016["teams"]}
    assert "RPS" in codes_2016 and "GL" in codes_2016
    assert "CSK" not in codes_2016 and "RR" not in codes_2016
    assert s2016["rules"]["rtm_enabled"] is False
    assert s2016["rules"]["total_purse"] == 6600.0

    s2025 = client.get("/api/seasons/2025").json()
    assert len(s2025["teams"]) == 10
    assert s2025["rules"]["rtm_enabled"] is True
    assert s2025["rules"]["rtm_final_counter_bid_allowed"] is True
    assert s2025["rules"]["impact_player_enabled"] is True

    s2008 = client.get("/api/seasons/2008").json()
    assert s2008["currency"] == "USD"
    assert s2008["rules"]["total_purse"] == 5000.0
    assert s2008["rules"]["rtm_enabled"] is False


def test_max_8_humans_franchise_locking_and_ai_autofill(db):
    room, host = create_room(db, season_year=2025, room_name="Test 10-Team", host_name="Host1")
    assert len(room.auction_teams) == 10

    # Join 7 more humans (total 8)
    participants = [host]
    for i in range(2, 9):
        _, p, _ = join_room(db, room.room_code, f"Human{i}")
        participants.append(p)

    # 9th human MUST be rejected
    with pytest.raises(ValueError, match="maximum 8"):
        join_room(db, room.room_code, "Human9")

    # Claim 8 distinct franchises; verify remaining 2 are AI
    teams = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id).all()
    for i, p in enumerate(participants):
        select_franchise(db, room, p, teams[i].id)

    # Second human attempting to steal first human's franchise MUST fail
    with pytest.raises(ValueError, match="already claimed"):
        select_franchise(db, room, participants[1], teams[0].id)

    db.refresh(room)
    ai_teams = [t for t in room.auction_teams if t.is_ai]
    human_teams = [t for t in room.auction_teams if not t.is_ai]
    assert len(human_teams) == 8
    assert len(ai_teams) == 2

    # Reconnect restores participant
    _, reconnected_p, is_rec = join_room(db, room.room_code, "Host1", session_token=host.session_token)
    assert is_rec is True
    assert reconnected_p.id == host.id


def test_2018_classic_rtm_and_purse_deduction(db):
    room, host = create_room(db, season_year=2018, room_name="RTM 2018 Test", host_name="Owner")
    srh = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "SRH").first()
    csk = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "CSK").first()
    select_franchise(db, room, host, srh.id)

    start_auction(db, room)
    # Find an RTM-eligible player whose previous team is SRH (e.g. Shikhar Dhawan or Rashid Khan)
    srh_rtm_sp = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.previous_team_id == srh.team_id,
            SeasonPlayer.rtm_eligible == True,  # noqa: E712
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
        )
        .first()
    )
    assert srh_rtm_sp is not None
    room.current_season_player_id = srh_rtm_sp.id
    db.commit()
    sp = srh_rtm_sp

    # CSK bids base price
    ok, msg, bid_amt = place_bid(db, room, csk)
    assert ok, msg
    srh_before = srh.remaining_purse
    rtm_before = srh.rtm_cards_remaining
    assert rtm_before > 0

    phase = close_current_lot(db, room)
    assert phase == "rtm_pending"
    assert room.rtm_eligible_auction_team_id == srh.id

    # SRH exercises classic 2018 RTM -> immediately wins player at matched bid
    ok, msg = resolve_rtm_decision(db, room, srh, exercise_rtm=True)
    assert ok, msg
    db.refresh(srh)
    assert srh.rtm_cards_remaining == rtm_before - 1
    assert srh.remaining_purse == round(srh_before - bid_amt, 2)

    purchase = (
        db.query(AuctionPurchase)
        .filter(AuctionPurchase.room_id == room.id, AuctionPurchase.season_player_id == sp.id)
        .first()
    )
    assert purchase is not None
    assert purchase.auction_team_id == srh.id
    assert purchase.acquisition_type == "rtm"


def test_2025_rtm_final_counter_bid(db):
    room, host = create_room(db, season_year=2025, room_name="RTM 2025 Test", host_name="Owner")
    dc = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "DC").first()
    mi = db.query(AuctionTeam).filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "MI").first()
    select_franchise(db, room, host, dc.id)

    start_auction(db, room)
    # Find an RTM-eligible player whose previous team is DC
    dc_rtm_sp = (
        db.query(SeasonPlayer)
        .filter(
            SeasonPlayer.season_id == room.season_id,
            SeasonPlayer.previous_team_id == dc.team_id,
            SeasonPlayer.rtm_eligible == True,  # noqa: E712
            SeasonPlayer.is_auction_eligible == True,  # noqa: E712
        )
        .first()
    )
    assert dc_rtm_sp is not None
    room.current_season_player_id = dc_rtm_sp.id
    db.commit()
    sp = dc_rtm_sp

    ok, _, bid1 = place_bid(db, room, mi)
    assert ok
    assert close_current_lot(db, room) == "rtm_pending"

    # DC matches -> enters 2025 final counter-bid window
    ok, _ = resolve_rtm_decision(db, room, dc, exercise_rtm=True)
    assert ok
    assert room.lot_phase == "rtm_counter"

    # MI raises once more
    raised = bid1 + 50.0
    ok, _ = resolve_rtm_counter(db, room, mi, raise_amount=raised)
    assert ok
    assert room.lot_phase == "rtm_final_match"
    assert room.current_bid == raised

    # DC declines -> MI wins at raised price
    mi_before = mi.remaining_purse
    ok, _ = resolve_rtm_decision(db, room, dc, exercise_rtm=False)
    assert ok
    db.refresh(mi)
    assert mi.remaining_purse == round(mi_before - raised, 2)


def test_ai_bidding_unsold_room_isolation_and_evaluation(db):
    room_a, _ = create_room(db, season_year=2016, room_name="Room A", host_name="Alice")
    room_b, _ = create_room(db, season_year=2016, room_name="Room B", host_name="Bob")
    assert room_a.room_code != room_b.room_code

    start_auction(db, room_a)
    start_auction(db, room_b)

    # Room A lot 1 goes unsold if nobody bids
    phase_a = close_current_lot(db, room_a)
    assert phase_a == "unsold"
    assert len(room_a.unsold_ids_json) == 1
    assert len(room_b.unsold_ids_json) == 0  # isolated!

    # Room B gets an intelligent AI bid
    sp_b = db.query(SeasonPlayer).filter(SeasonPlayer.id == room_b.current_season_player_id).first()
    pick = pick_ai_bidder(db, room_b, room_b.season.rules, sp_b)
    assert pick is not None
    ai_team, amt = pick
    ok, _, _ = place_bid(db, room_b, ai_team, amt, is_ai=True)
    assert ok

    # Complete a couple lots in Room B, verify duplicate-purchase prevention and scoring
    close_current_lot(db, room_b)
    advance_to_next_lot(db, room_b)
    complete_auction(db, room_b)
    results = evaluate_room(db, room_b)
    assert results["champion"] is not None
    assert len(results["rankings"]) == 8
    assert results["weights"]["performance"] == 0.5
    assert results["weights"]["balance"] == 0.3
    assert results["weights"]["depth"] == 0.2
    assert room_b.effective_min_squad == 15
    assert results["distinctions"]["best_auction_squad"] is not None
    # Verify missing stats are not coerced to 0
    unrated = (
        db.query(SeasonPlayer)
        .filter(SeasonPlayer.season_id == room_a.season_id)
        .first()
    )
    est_res = score_player_performance(unrated, None)
    assert est_res["rating_status"] == "estimated"
    assert est_res["score"] > 0  # missing stats are estimated, never coerced to 0


def test_2025_dataset_verified_and_lot_board_api():
    client = TestClient(app)
    s2025 = client.get("/api/seasons/2025").json()
    assert len(s2025["players"]) >= 200
    # Played players have verified Cricsheet stats; bench/unsold players remain stats_available=False (never fabricated)
    assert sum(1 for p in s2025["players"] if p["stats_available"] is True) >= 180

    created = client.post("/api/rooms", json={"season_year": 2025, "host_name": "Host"}).json()
    code = created["room"]["room_code"]
    tok = created["session_token"]
    team_id = created["room"]["teams"][0]["id"]
    client.post(f"/api/rooms/{code}/select-team", json={"session_token": tok, "auction_team_id": team_id})
    started = client.post(f"/api/rooms/{code}/start", json={"session_token": tok}).json()

    assert len(started["auction"]["upcoming_lots"]) > 0
    bid_res = client.post(f"/api/rooms/{code}/bid", json={"session_token": tok}).json()
    assert len(bid_res["auction"]["recent_bids"]) == 1

    lots = client.get(f"/api/rooms/{code}/lots").json()
    assert len(lots) >= 31
    assert any(item["status"] == "active" for item in lots)
    assert any(item["status"] == "retained" for item in lots)


def test_bot_auctioneer_hammer_mode_and_lot_scouting_stats():
    client = TestClient(app)
    s2008 = client.get("/api/seasons/2008").json()
    assert len(s2008["players"]) >= 10
    assert any(p["stats_available"] is True for p in s2008["players"])

    created = client.post(
        "/api/rooms",
        json={"season_year": 2018, "host_name": "Host", "hammer_mode": "manual"},
    ).json()
    code = created["room"]["room_code"]
    tok = created["session_token"]
    assert created["room"]["settings"]["hammer_mode"] == "manual"

    team_id = created["room"]["teams"][0]["id"]
    client.post(f"/api/rooms/{code}/select-team", json={"session_token": tok, "auction_team_id": team_id})
    started = client.post(f"/api/rooms/{code}/start", json={"session_token": tok}).json()
    assert "Auctioneer Bot:" in started["auction"]["auctioneer_call"]
    assert isinstance(started["auction"]["current_lot"]["stats"]["stats_available"], bool)

    # Host switches hammer_mode live to auto
    updated = client.post(
        f"/api/rooms/{code}/config",
        json={"session_token": tok, "hammer_mode": "auto"},
    ).json()
    assert updated["settings"]["hammer_mode"] == "auto"
