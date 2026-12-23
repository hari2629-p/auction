"""Tests for Sections 11-15:
- Multi-role player classification (Kohli as Opener + Middle-Order without squad duplication)
- Live Squad Role Tracker vs Playing XI Role Allocation
- Percentage-based Demand Analytics & Demand-to-Supply ratio
- Next-in-Pool Preview & Blind Lot Order secrecy
- Dedicated RTM Tracker & Strategic AI RTM Decision Model
- Auction Prediction submission, lock on lot open, and accuracy scoring
- Global Cricket Statistics Profile (ICC, BCCI, ECB, CA, Cricsheet)
- 50-run Ultimate Dynamic Tournament Engine with Scenario Modes
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.data.seed import seed_all
from app.db.database import Base, get_db
from app.db.models import AuctionRoom, AuctionTeam, Player, SeasonPlayer
from app.main import app
from app.services.ai_engine import evaluate_ai_rtm_decision
from app.services.auction_intelligence import (
    compute_rtm_tracker,
    get_upcoming_lots_preview,
)
from app.services.squad_analysis import analyze_team_squad_and_budget
from app.services.tournament_engine import simulate_tournament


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


def _create_2018_room(client, host_name="Host"):
    res = client.post(
        "/api/rooms",
        json={
            "season_year": 2018,
            "room_name": "Intel Test Room",
            "host_name": host_name,
            "ai_difficulty": "medium",
            "hammer_mode": "auto",
            "bid_timer_seconds": 12,
            "enable_retentions": True,
            "enable_rtm": True,
            "purse_mode": "historical",
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    code = data["room"]["room_code"]
    token = data["session_token"]
    pid = data["participant_id"]
    teams = data["room"]["teams"]
    rcb = next(t for t in teams if t["code"] == "RCB")
    r_sel = client.post(f"/api/rooms/{code}/select-team", json={"session_token": token, "auction_team_id": rcb["id"]})
    assert r_sel.status_code == 200
    return code, token, pid, rcb["id"]


def test_multi_role_kohli_and_live_role_tracker(db_and_client):
    db_session, client = db_and_client
    code, token, _, rcb_id = _create_2018_room(client)
    r_start = client.post(f"/api/rooms/{code}/start", json={"session_token": token})
    assert r_start.status_code == 200, r_start.text

    room = db_session.query(AuctionRoom).filter(AuctionRoom.room_code == code).first()
    rcb = db_session.query(AuctionTeam).filter(AuctionTeam.id == rcb_id).first()

    analysis = analyze_team_squad_and_budget(db_session, room, rcb)
    assert analysis["squad_size"] == 3
    assert analysis["acquired_by_role"]["OPENER"] >= 1
    assert analysis["acquired_by_role"]["MIDDLE_ORDER"] >= 2

    tracker_map = {r["key"]: r for r in analysis["role_tracker"]}
    assert tracker_map["OPENER"]["available"] >= 1
    assert tracker_map["MIDDLE_ORDER"]["available"] >= 2
    assert len(analysis["flexible_players"]) >= 1


def test_percentage_based_demand_analytics(db_and_client):
    _, client = db_and_client
    code, token, _, _ = _create_2018_room(client)
    client.post(f"/api/rooms/{code}/start", json={"session_token": token})

    res = client.get(f"/api/rooms/{code}/demand-analytics")
    assert res.status_code == 200
    demand = res.json()
    assert demand["total_franchises"] == 8
    assert demand["remaining_eligible_players"] > 0

    roles_by_key = {r["key"]: r for r in demand["roles"]}
    wk_row = roles_by_key["WK"]
    expected_pct = round((wk_row["teams_needing"] / 8) * 100.0, 1)
    assert wk_row["demand_pct"] == expected_pct
    assert wk_row["teams_needing"] <= 8
    assert len(demand["franchise_demands"]) == 8


def test_predictions_lock_and_upcoming_preview(db_and_client):
    db_session, client = db_and_client
    code, token, _, rcb_id = _create_2018_room(client)
    client.post(f"/api/rooms/{code}/start", json={"session_token": token})

    room = db_session.query(AuctionRoom).filter(AuctionRoom.room_code == code).first()
    preview = get_upcoming_lots_preview(db_session, room, count=5)
    assert preview["hidden"] is False
    assert len(preview["players"]) == 5

    next_sp_id = preview["players"][0]["season_player_id"]
    base_p = preview["players"][0]["base_price"]

    r_pred = client.post(
        f"/api/rooms/{code}/predictions",
        json={
            "session_token": token,
            "season_player_id": next_sp_id,
            "predicted_price": base_p,
            "predicted_team_id": rcb_id,
            "predicted_outcome": "sold",
            "predicted_rtm": False,
        },
    )
    assert r_pred.status_code == 200, r_pred.text

    active_sp_id = room.current_season_player_id
    r_bad = client.post(
        f"/api/rooms/{code}/predictions",
        json={
            "session_token": token,
            "season_player_id": active_sp_id,
            "predicted_price": 500,
            "predicted_team_id": rcb_id,
            "predicted_outcome": "sold",
            "predicted_rtm": False,
        },
    )
    assert r_bad.status_code == 400

    room.blind_lot_order = True
    db_session.commit()
    hidden_preview = get_upcoming_lots_preview(db_session, room, count=5)
    assert hidden_preview["hidden"] is True
    assert hidden_preview["players"] == []


def test_rtm_tracker_and_strategic_ai_rtm(db_and_client):
    db_session, client = db_and_client
    code, token, _, _ = _create_2018_room(client)
    client.post(f"/api/rooms/{code}/start", json={"session_token": token})

    room = db_session.query(AuctionRoom).filter(AuctionRoom.room_code == code).first()
    tracker = compute_rtm_tracker(db_session, room)
    assert len(tracker) > 0
    assert all(
        item["rtm_status"]
        in (
            "available",
            "awaiting_decision",
            "claimed",
            "passed",
            "auto_passed_insufficient_purse",
            "no_longer_eligible",
        )
        for item in tracker
    )

    srh = (
        db_session.query(AuctionTeam)
        .filter(AuctionTeam.room_id == room.id, AuctionTeam.historical_code == "SRH")
        .first()
    )
    dhawan_sp = (
        db_session.query(SeasonPlayer)
        .join(Player)
        .filter(SeasonPlayer.season_id == room.season_id, Player.slug == "shikhar-dhawan")
        .first()
    )
    assert srh and dhawan_sp

    ex_high, reason_high, meta_high = evaluate_ai_rtm_decision(
        db_session, room, room.season.rules, srh, dhawan_sp, 99999.0
    )
    assert ex_high is False
    assert meta_high["decision"] == "auto_passed_insufficient_purse"
    assert "Insufficient purse" in reason_high

    ex_ok, reason_ok, _ = evaluate_ai_rtm_decision(
        db_session, room, room.season.rules, srh, dhawan_sp, 400.0
    )
    assert isinstance(ex_ok, bool)
    assert len(reason_ok) > 10


def test_global_player_profile_endpoint(db_and_client):
    db_session, client = db_and_client
    kohli = db_session.query(Player).filter(Player.slug == "virat-kohli").first()
    assert kohli is not None
    res = client.get(f"/api/seasons/players/{kohli.id}/profile")
    assert res.status_code == 200
    data = res.json()
    assert data["player"]["full_name"] == "Virat Kohli"
    assert len(data["stats_by_format"]["ipl_career"]) >= 1
    assert len(data["stats_by_format"]["t20i"]) >= 1
    assert data["stats_by_format"]["t20i"][0]["source_org"]


def test_50_tournament_realities_with_scenario_modes(db_and_client):
    db_session, client = db_and_client
    code, token, _, _ = _create_2018_room(client)
    client.post(f"/api/rooms/{code}/start", json={"session_token": token})
    r_skip = client.post(f"/api/rooms/{code}/skip-auction/initiate", json={"session_token": token})
    assert r_skip.status_code == 200
    if r_skip.json()["status"] != "completed":
        r_vote = client.post(f"/api/rooms/{code}/skip-auction/vote", json={"session_token": token, "agree": True})
        assert r_vote.status_code == 200

    room = db_session.query(AuctionRoom).filter(AuctionRoom.room_code == code).first()
    sim = simulate_tournament(
        db_session, room, num_simulations=50, seed="TEST-50-REALITIES", scenario_mode="dynamic"
    )
    assert sim["simulations_count"] == 50
    assert sim["scenario_mode"] == "dynamic"
    assert len(sim["runs"]) == 50

    champions = {r["champion_code"] for r in sim["runs"] if r["champion_code"]}
    assert len(champions) >= 2, "50 simulations should produce multiple plausible champions"
    assert len(sim["featured_headlines"]) >= 1

    sim2 = simulate_tournament(
        db_session, room, num_simulations=5, seed="TEST-50-REALITIES", scenario_mode="dynamic"
    )
    assert sim2["runs"][0]["champion_code"] == sim["runs"][0]["champion_code"]
    assert sim2["runs"][0]["standings"] == sim["runs"][0]["standings"]

    # Section 20: Dynamic Awards & Performance-to-Price Value Index across 3 seeds
    batters = set()
    bowlers = set()
    value_buys = set()
    for s_key in ("AWARD-SEED-A", "AWARD-SEED-B", "AWARD-SEED-C"):
        s_run = simulate_tournament(db_session, room, num_simulations=1, seed=s_key, scenario_mode="dynamic")
        aw = s_run["runs"][0]["awards"]
        assert aw["status"] == "ok"
        assert aw["best_batter"] is not None
        assert aw["best_bowler"] is not None
        assert aw["best_value_buy"] is not None
        assert 0.0 < aw["best_value_buy"]["value_index"] <= 100.0
        assert len(aw["top_5_value_buys"]) >= 1
        assert all(v["acquisition_type"] in ("auction", "rtm", "ai_auto") for v in aw["top_5_value_buys"])
        batters.add(aw["best_batter"]["full_name"])
        bowlers.add(aw["best_bowler"]["full_name"])
        value_buys.add(aw["best_value_buy"]["full_name"])
    assert len(batters | bowlers | value_buys) >= 4
