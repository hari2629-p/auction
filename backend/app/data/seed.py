"""Idempotent database seeder for canonical teams, historical seasons (2007-2026),
verified playable player pools (2008, 2016, 2018, 2025), retentions, and season stats.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.data.players_2008 import PLAYERS_2008, RETENTIONS_2008, SOURCE as SOURCE_2008
from app.data.players_2016 import PLAYERS_2016, RETENTIONS_2016, SOURCE as SOURCE_2016
from app.data.players_2018 import PLAYERS_2018, RETENTIONS_2018, SOURCE as SOURCE_2018
from app.data.players_2025 import PLAYERS_2025, RETENTIONS_2025, SOURCE as SOURCE_2025
from app.data.seasons_catalog import SEASONS_CATALOG, TEAMS_CATALOG
from app.db.database import Base, engine
from app.db.models import (
    AuctionRule,
    Player,
    PlayerStat,
    Retention,
    Season,
    SeasonPlayer,
    SeasonTeam,
    Team,
)


SEASON_DATASETS = {
    2008: (PLAYERS_2008, RETENTIONS_2008, SOURCE_2008),
    2016: (PLAYERS_2016, RETENTIONS_2016, SOURCE_2016),
    2018: (PLAYERS_2018, RETENTIONS_2018, SOURCE_2018),
    2025: (PLAYERS_2025, RETENTIONS_2025, SOURCE_2025),
}


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    # Lightweight additive column check for existing SQLite databases
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auction_rooms)").fetchall()]
            if cols and "hammer_mode" not in cols:
                conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN hammer_mode VARCHAR(16) NOT NULL DEFAULT 'auto'")


def seed_all(db: Session) -> None:
    """Seed canonical teams, all seasons 2007-2026, rules, retentions, players, and stats."""
    # 1. Teams
    teams_by_code: dict[str, Team] = {}
    for code, meta in TEAMS_CATALOG.items():
        team = db.query(Team).filter(Team.code == code).first()
        if not team:
            team = Team(
                code=code,
                name=meta["name"],
                city=meta["city"],
                primary_color=meta["primary_color"],
                secondary_color=meta["secondary_color"],
                accent_color=meta["accent_color"],
            )
            db.add(team)
            db.flush()
        teams_by_code[code] = team

    # 2. Seasons, Rules, SeasonTeams
    seasons_by_year: dict[int, Season] = {}
    for cfg in SEASONS_CATALOG:
        year = cfg["year"]
        season = db.query(Season).filter(Season.year == year).first()
        if not season:
            season = Season(
                year=year,
                name=cfg["name"],
                is_pre_ipl=cfg["is_pre_ipl"],
                auction_format=cfg["auction_format"],
                auction_date=cfg.get("auction_date"),
                venue=cfg.get("venue"),
                currency=cfg["currency"],
                data_status=cfg["data_status"],
                data_notes=cfg.get("data_notes"),
                source_name=cfg.get("source_name"),
                source_url=cfg.get("source_url"),
                champion_note=cfg.get("champion_note"),
            )
            db.add(season)
            db.flush()
        seasons_by_year[year] = season

        if not season.rules:
            r = cfg["rules"]
            rule = AuctionRule(season_id=season.id, **r)
            db.add(rule)
            db.flush()

        for tcfg in cfg["teams"]:
            team = teams_by_code[tcfg["code"]]
            existing_st = (
                db.query(SeasonTeam)
                .filter(SeasonTeam.season_id == season.id, SeasonTeam.team_id == team.id)
                .first()
            )
            if not existing_st:
                db.add(
                    SeasonTeam(
                        season_id=season.id,
                        team_id=team.id,
                        historical_name=tcfg["historical_name"],
                        historical_code=tcfg["historical_code"],
                        home_venue=tcfg.get("home_venue"),
                        starting_purse_override=tcfg.get("starting_purse_override"),
                        rtm_cards_available=tcfg.get("rtm_cards_available", 0),
                        notes=tcfg.get("notes"),
                    )
                )
    db.flush()

    # 3. Players, SeasonPlayers, PlayerStats, Retentions for verified playable seasons
    players_by_slug: dict[str, Player] = {p.slug: p for p in db.query(Player).all()}

    for year, (players_data, retentions_data, source_name) in SEASON_DATASETS.items():
        season = seasons_by_year[year]
        for pdata in players_data:
            slug = pdata["slug"]
            player = players_by_slug.get(slug)
            if not player:
                player = Player(
                    slug=slug,
                    full_name=pdata["full_name"],
                    nationality=pdata["nationality"],
                    is_overseas=pdata["is_overseas"],
                    primary_role=pdata["primary_role"],
                    sub_role=pdata.get("sub_role"),
                    batting_style=pdata.get("batting_style"),
                    bowling_style=pdata.get("bowling_style"),
                    photo_url=pdata.get("photo_url"),
                )
                db.add(player)
                db.flush()
                players_by_slug[slug] = player

            sp = (
                db.query(SeasonPlayer)
                .filter(SeasonPlayer.season_id == season.id, SeasonPlayer.player_id == player.id)
                .first()
            )
            prev_team_code = pdata.get("previous_team_code")
            prev_team_id = teams_by_code[prev_team_code].id if prev_team_code in teams_by_code else None

            if not sp:
                sp = SeasonPlayer(
                    season_id=season.id,
                    player_id=player.id,
                    base_price=pdata["base_price"],
                    is_capped=pdata.get("is_capped", True),
                    is_auction_eligible=pdata.get("is_auction_eligible", True),
                    is_retained_historically=pdata.get("is_retained_historically", False),
                    lot_set=pdata.get("lot_set", "Marquee"),
                    lot_order=pdata.get("lot_order", 100),
                    previous_team_id=prev_team_id,
                    rtm_eligible=pdata.get("rtm_eligible", False),
                    historical_team_code=pdata.get("historical_team_code"),
                    historical_price_note=pdata.get("historical_price_note"),
                    expected_value_hint=pdata.get("expected_value_hint"),
                    powerplay_bowler=pdata.get("powerplay_bowler", False),
                    death_bowler=pdata.get("death_bowler", False),
                    is_opener=pdata.get("is_opener", False),
                    is_finisher=pdata.get("is_finisher", False),
                    data_provenance=f"Verified stats / curated auction pool ({source_name})",
                )
                db.add(sp)
                db.flush()

            existing_stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == sp.id).first()
            if not existing_stat:
                sdict = pdata.get("stats")
                if sdict is None:
                    db.add(
                        PlayerStat(
                            season_player_id=sp.id,
                            season_id=season.id,
                            player_id=player.id,
                            is_verified=False,
                            stats_available=False,
                            source_name=source_name,
                            notes=pdata.get("stats_notes") or "Historical season stats not yet imported.",
                        )
                    )
                else:
                    db.add(
                        PlayerStat(
                            season_player_id=sp.id,
                            season_id=season.id,
                            player_id=player.id,
                            matches=sdict.get("matches"),
                            batting_innings=sdict.get("batting_innings"),
                            runs=sdict.get("runs"),
                            batting_average=sdict.get("batting_average"),
                            strike_rate=sdict.get("strike_rate"),
                            highest_score=sdict.get("highest_score"),
                            fifties=sdict.get("fifties"),
                            hundreds=sdict.get("hundreds"),
                            fours=sdict.get("fours"),
                            sixes=sdict.get("sixes"),
                            overs=sdict.get("overs"),
                            wickets=sdict.get("wickets"),
                            economy=sdict.get("economy"),
                            bowling_average=sdict.get("bowling_average"),
                            bowling_strike_rate=sdict.get("bowling_strike_rate"),
                            best_bowling=sdict.get("best_bowling"),
                            dot_balls=sdict.get("dot_balls"),
                            catches=sdict.get("catches"),
                            stumpings=sdict.get("stumpings"),
                            is_verified=True,
                            stats_available=True,
                            source_name=source_name,
                        )
                    )

        # Retentions
        for rdata in retentions_data:
            team = teams_by_code.get(rdata["team_code"])
            player = players_by_slug.get(rdata["slug"])
            if not team or not player:
                continue
            existing_ret = (
                db.query(Retention)
                .filter(Retention.season_id == season.id, Retention.player_id == player.id)
                .first()
            )
            if not existing_ret:
                db.add(
                    Retention(
                        season_id=season.id,
                        team_id=team.id,
                        player_id=player.id,
                        cost=rdata["cost"],
                        retention_slot=rdata.get("slot", 1),
                        is_uncapped=rdata.get("is_uncapped", False),
                        is_draft_pick=rdata.get("is_draft_pick", False),
                        notes=rdata.get("notes"),
                    )
                )

    db.commit()
