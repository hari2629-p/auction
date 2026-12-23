"""Tests for Sections 22 & 23: Centralized Player Data Enrichment & Admin Data Quality Dashboard."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.data.seed import seed_all
from app.db.database import Base, get_db
from app.db.models import Player, PlayerGlobalStat
from app.main import app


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


def test_steve_smith_enrichment_idempotency_and_quality_api(db_and_client):
    db_session, client = db_and_client

    r_q0 = client.get("/api/seasons/data-quality")
    assert r_q0.status_code == 200
    q0 = r_q0.json()
    assert q0["total_players"] > 500
    assert len(q0["sources"]) >= 4

    # Enrich Steve Smith (uses cached Wikipedia infobox if present, or live API)
    r_en = client.post(
        "/api/seasons/data-quality/enrich",
        json={"scope": "player", "target_key": "steve-smith", "max_wiki_fetches": 1},
    )
    assert r_en.status_code == 200, r_en.text
    q1 = r_en.json()
    assert len(q1["jobs"]) >= 1
    assert q1["jobs"][0]["status"] == "completed"

    smith = db_session.query(Player).filter(Player.slug == "steve-smith").first()
    assert smith is not None
    assert smith.nationality == "Australia"
    assert smith.date_of_birth == "1989-06-02"
    assert smith.batting_style == "Right-hand bat"
    assert smith.bowling_style is not None

    sg_1 = db_session.query(PlayerGlobalStat).filter(PlayerGlobalStat.player_id == smith.id).all()
    formats_1 = {g.format for g in sg_1}
    assert "test" in formats_1 and "odi" in formats_1

    # Re-running enrichment must be idempotent (no duplicate PlayerGlobalStat rows)
    r_en2 = client.post(
        "/api/seasons/data-quality/enrich",
        json={"scope": "player", "target_key": "steve-smith", "max_wiki_fetches": 1},
    )
    assert r_en2.status_code == 200
    sg_2 = db_session.query(PlayerGlobalStat).filter(PlayerGlobalStat.player_id == smith.id).all()
    assert len(sg_2) == len(sg_1)

    # Conflict flagging & resolution endpoint
    flagged = PlayerGlobalStat(
        player_id=smith.id,
        format="domestic_other",
        competition="Test Conflict Comp",
        matches=10,
        runs=400,
        source_org="Test Source",
        verification_status="discrepancy_flagged",
        discrepancy_note="Sample discrepancy",
    )
    db_session.add(flagged)
    db_session.commit()
    db_session.refresh(flagged)

    r_res = client.post(
        f"/api/seasons/data-quality/conflicts/{flagged.id}/resolve",
        json={"action": "approve"},
    )
    assert r_res.status_code == 200
    db_session.refresh(flagged)
    assert flagged.verification_status == "verified"


def test_leakage_free_career_rating_readiness_and_hidden_gems(db_and_client):
    db_session, client = db_and_client

    # Season readiness categories
    cov = client.get("/api/seasons/coverage").json()
    assert len(cov) >= 18
    for row in cov:
        assert row["readiness_category"] in (
            "complete",
            "playable_with_limitations",
            "metadata_only",
            "under_verification",
        )
        assert "verified_stats_count" in row and "missing_stats_count" in row

    # Leakage-free career rating: Virat Kohli in 2008 (prior to 2008 -> 0 prior seasons),
    # vs in 2018 (prior to 2018 -> uses only < 2018 seasons, never 2025!)
    kohli = db_session.query(Player).filter(Player.slug == "virat-kohli").first()
    p2008 = client.get(f"/api/seasons/players/{kohli.id}/profile?season_year=2008").json()
    assert p2008["ratings"]["career_up_to_season"]["prior_seasons_count"] == 0
    assert p2008["ratings"]["career_up_to_season"]["career_rating"] is None

    p2018 = client.get(f"/api/seasons/players/{kohli.id}/profile?season_year=2018").json()
    assert p2018["ratings"]["career_up_to_season"]["prior_seasons_count"] >= 1
    assert p2018["ratings"]["career_up_to_season"]["career_rating"] is not None

    # Hidden Gem Detector
    cr = client.post("/api/rooms", json={"season_year": 2018, "host_name": "Host"}).json()
    code = cr["room"]["room_code"]
    tok = cr["session_token"]
    rcb = next(t for t in cr["room"]["teams"] if t["code"] == "RCB")
    client.post(f"/api/rooms/{code}/select-team", json={"session_token": tok, "auction_team_id": rcb["id"]})
    client.post(f"/api/rooms/{code}/start", json={"session_token": tok})

    gems_res = client.get(f"/api/rooms/{code}/hidden-gems?token={tok}")
    assert gems_res.status_code == 200
    gems = gems_res.json()["gems"]
    assert len(gems) >= 1
    for g in gems:
        assert g["confidence_pct"] >= 45.0
        assert g["value_difference"] > 0
