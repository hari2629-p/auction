"""Tests for Sections 16, 17, and 18:
- Human Auctioneer Mode (1 Auctioneer + 8 Franchise Owners, permissions, no bidding, excluded from rankings)
- Pre-Auction Franchise Management (dynamic season retention rules for 2008/2018/2022/2025,
  custom retain/release/swap, salary deduction & purse calculator, private RTM shortlist, Marquee pricing)
- Authentic Historical Auction Option (skip pre-auction management, locked once auction starts)
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.data.seed import seed_all
from app.db.database import Base, get_db
from app.db.models import Season
from app.main import app
from app.services.pre_auction import get_season_retention_policy


@pytest.fixture()
def db_and_client():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    seed_all(session)

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield session, client
    finally:
        app.dependency_overrides.clear()
        session.close()


def test_human_auctioneer_plus_8_owners_and_permissions(db_and_client):
    _, client = db_and_client
    # Create room with host as dedicated Auctioneer
    res = client.post(
        "/api/rooms",
        json={
            "season_year": 2018,
            "room_name": "Auctioneer Room",
            "host_name": "Mr Auctioneer",
            "host_role": "auctioneer",
        },
    )
    assert res.status_code == 200, res.text
    auc_token = res.json()["session_token"]
    room = res.json()["room"]
    code = room["room_code"]
    assert room["auctioneer_participant_id"] == res.json()["participant_id"]

    # All 8 franchise slots must still be available for 8 human franchise owners!
    owner_tokens = []
    for idx, team in enumerate(room["teams"]):
        jr = client.post(
            f"/api/rooms/{code}/join",
            json={"display_name": f"Owner {idx + 1}", "role": "franchise_owner"},
        )
        assert jr.status_code == 200, jr.text
        tok = jr.json()["session_token"]
        owner_tokens.append(tok)
        sr = client.post(f"/api/rooms/{code}/select-team", json={"session_token": tok, "auction_team_id": team["id"]})
        assert sr.status_code == 200
        rr = client.post(f"/api/rooms/{code}/ready", json={"session_token": tok, "is_ready": True})
        assert rr.status_code == 200

    # Auctioneer cannot select a franchise
    bad_sel = client.post(
        f"/api/rooms/{code}/select-team",
        json={"session_token": auc_token, "auction_team_id": room["teams"][0]["id"]},
    )
    assert bad_sel.status_code == 400

    # Franchise owner cannot start auction when dedicated Auctioneer is assigned
    bad_start = client.post(f"/api/rooms/{code}/start", json={"session_token": owner_tokens[0]})
    assert bad_start.status_code == 403

    # Auctioneer starts the auction
    ok_start = client.post(f"/api/rooms/{code}/start", json={"session_token": auc_token})
    assert ok_start.status_code == 200, ok_start.text
    assert ok_start.json()["status"] == "live"

    # Auctioneer cannot place a bid
    bad_bid = client.post(f"/api/rooms/{code}/bid", json={"session_token": auc_token})
    assert bad_bid.status_code == 403

    # Franchise owner cannot pause when Auctioneer is assigned
    bad_pause = client.post(f"/api/rooms/{code}/pause", json={"session_token": owner_tokens[0]})
    assert bad_pause.status_code == 403

    # Auctioneer can pause, resume, and finish auction; results exclude Auctioneer
    assert client.post(f"/api/rooms/{code}/pause", json={"session_token": auc_token}).status_code == 200
    assert client.post(f"/api/rooms/{code}/resume", json={"session_token": auc_token}).status_code == 200
    fin = client.post(f"/api/rooms/{code}/finish-now", json={"session_token": auc_token, "force": True})
    assert fin.status_code == 200
    assert fin.json()["status"] == "completed"

    res_eval = client.get(f"/api/rooms/{code}/results")
    assert res_eval.status_code == 200
    assert len(res_eval.json()["rankings"]) == 8


def test_dynamic_season_retention_policies(db_and_client):
    db_session, _ = db_and_client
    for year, exp_ret, exp_rtm in [(2008, 0, False), (2018, 3, True), (2022, 4, False), (2025, 6, True)]:
        season = db_session.query(Season).filter(Season.year == year).first()
        assert season is not None
        pol = get_season_retention_policy(season, season.rules)
        assert pol["max_retentions"] == exp_ret
        assert pol["rtm_enabled"] is exp_rtm


def test_pre_auction_custom_vs_authentic_historical_mode(db_and_client):
    _, client = db_and_client
    res = client.post(
        "/api/rooms",
        json={"season_year": 2018, "room_name": "Pre-Auction Room", "host_name": "RCB Owner"},
    )
    assert res.status_code == 200
    token = res.json()["session_token"]
    room = res.json()["room"]
    code = room["room_code"]
    rcb = next(t for t in room["teams"] if t["code"] == "RCB")
    client.post(f"/api/rooms/{code}/select-team", json={"session_token": token, "auction_team_id": rcb["id"]})

    # Default mode is authentic_historical -> custom retention edits must be rejected
    pre_auth = client.get(f"/api/rooms/{code}/pre-auction?token={token}").json()
    assert pre_auth["pre_auction_mode"] == "authentic_historical"
    assert len(pre_auth["marquee_players"]) > 0
    mp0 = pre_auth["marquee_players"][0]
    assert mp0["official_base_price"] > 0
    assert mp0["asking_price_status"] == "simulated_indicative"

    bad_custom = client.post(
        f"/api/rooms/{code}/pre-auction/retentions",
        json={"session_token": token, "season_player_ids": []},
    )
    assert bad_custom.status_code == 400

    # Switch to custom mode
    sw = client.post(
        f"/api/rooms/{code}/pre-auction/mode",
        json={"session_token": token, "mode": "custom"},
    )
    assert sw.status_code == 200
    pre_cust = client.get(f"/api/rooms/{code}/pre-auction?token={token}").json()
    rcb_ov = next(t for t in pre_cust["teams"] if t["code"] == "RCB")
    eligible = rcb_ov["eligible_roster"]
    assert len(eligible) >= 2

    # Retain 1 player (e.g. Virat Kohli) -> deducts 1500 from 8000 purse -> 6500 remaining
    pick_id = eligible[0]["season_player_id"]
    upd = client.post(
        f"/api/rooms/{code}/pre-auction/retentions",
        json={"session_token": token, "season_player_ids": [pick_id]},
    )
    assert upd.status_code == 200
    rcb_after = next(t for t in upd.json()["overview"]["teams"] if t["code"] == "RCB")
    assert len(rcb_after["retentions"]) == 1
    assert rcb_after["remaining_purse"] < rcb_after["starting_purse"]

    # Private RTM shortlist
    rtm_cands = [p["season_player_id"] for p in eligible if p["rtm_eligible"] and p["season_player_id"] != pick_id]
    if rtm_cands:
        sl = client.post(
            f"/api/rooms/{code}/pre-auction/rtm-shortlist",
            json={"session_token": token, "shortlist": [{"season_player_id": rtm_cands[0], "priority": "high"}]},
        )
        assert sl.status_code == 200
        # Other viewers (without token) must NOT see private RTM shortlist
        pub_ov = client.get(f"/api/rooms/{code}/pre-auction").json()
        pub_rcb = next(t for t in pub_ov["teams"] if t["code"] == "RCB")
        assert pub_rcb["rtm_shortlist"] == []

    # Confirm setup and start auction -> mode is locked after auction starts
    assert client.post(f"/api/rooms/{code}/pre-auction/confirm", json={"session_token": token}).status_code == 200
    assert client.post(f"/api/rooms/{code}/start", json={"session_token": token}).status_code == 200
    locked_sw = client.post(
        f"/api/rooms/{code}/pre-auction/mode",
        json={"session_token": token, "mode": "authentic_historical"},
    )
    assert locked_sw.status_code == 400
