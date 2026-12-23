"""Idempotent database seeder for canonical teams, historical seasons (2007-2026),
verified playable player pools (2008, 2016, 2018, 2025), retentions, and season stats.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.data.player_enrichment import (
    compute_eligible_roles_for_season_player,
    sync_global_stats_for_seeded_players,
)
from app.data.players_2008 import PLAYERS_2008, RETENTIONS_2008, SOURCE as SOURCE_2008
from app.data.players_2011 import PLAYERS_2011, RETENTIONS_2011, SOURCE as SOURCE_2011
from app.data.players_2014 import PLAYERS_2014, RETENTIONS_2014, SOURCE as SOURCE_2014
from app.data.players_2016 import PLAYERS_2016, RETENTIONS_2016, SOURCE as SOURCE_2016
from app.data.players_2018 import PLAYERS_2018, RETENTIONS_2018, SOURCE as SOURCE_2018
from app.data.players_2022 import PLAYERS_2022, RETENTIONS_2022, SOURCE as SOURCE_2022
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
from app.services.player_identity import consolidate_duplicate_players, resolve_canonical_player


SEASON_DATASETS = {
    2008: (PLAYERS_2008, RETENTIONS_2008, SOURCE_2008),
    2011: (PLAYERS_2011, RETENTIONS_2011, SOURCE_2011),
    2014: (PLAYERS_2014, RETENTIONS_2014, SOURCE_2014),
    2016: (PLAYERS_2016, RETENTIONS_2016, SOURCE_2016),
    2018: (PLAYERS_2018, RETENTIONS_2018, SOURCE_2018),
    2022: (PLAYERS_2022, RETENTIONS_2022, SOURCE_2022),
    2025: (PLAYERS_2025, RETENTIONS_2025, SOURCE_2025),
}


def init_db() -> None:
    Base.metadata.create_all(bind=engine)
    # Lightweight additive column check for existing SQLite databases
    if engine.dialect.name == "sqlite":
        with engine.begin() as conn:
            room_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auction_rooms)").fetchall()]
            if room_cols:
                if "hammer_mode" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN hammer_mode VARCHAR(16) NOT NULL DEFAULT 'auto'")
                if "final_winner_auction_team_id" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN final_winner_auction_team_id INTEGER")
                if "skipped_participant_ids_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN skipped_participant_ids_json JSON NOT NULL DEFAULT '[]'")
                if "skip_auction_vote_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN skip_auction_vote_json JSON NOT NULL DEFAULT '{}'")
                if "ai_completion_progress_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN ai_completion_progress_json JSON NOT NULL DEFAULT '{}'")
                if "lineups_locked" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN lineups_locked BOOLEAN NOT NULL DEFAULT 0")
                if "tournament_sim_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN tournament_sim_json JSON NOT NULL DEFAULT '{}'")
                if "accelerated_active" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN accelerated_active BOOLEAN NOT NULL DEFAULT 0")
                if "accelerated_round_num" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN accelerated_round_num INTEGER NOT NULL DEFAULT 0")
                if "accelerated_phase" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN accelerated_phase VARCHAR(32) NOT NULL DEFAULT 'none'")
                if "accelerated_requirements_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN accelerated_requirements_json JSON NOT NULL DEFAULT '{}'")
                if "normal_queue_backup_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN normal_queue_backup_json JSON NOT NULL DEFAULT '{}'")
                if "blind_lot_order" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN blind_lot_order BOOLEAN NOT NULL DEFAULT 0")
                if "rtm_analytics_json" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN rtm_analytics_json JSON NOT NULL DEFAULT '[]'")
                if "pre_auction_mode" not in room_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_rooms ADD COLUMN pre_auction_mode VARCHAR(32) NOT NULL DEFAULT 'authentic_historical'")
            sp_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(season_players)").fetchall()]
            if sp_cols:
                if "eligible_roles_json" not in sp_cols:
                    conn.exec_driver_sql("ALTER TABLE season_players ADD COLUMN eligible_roles_json JSON NOT NULL DEFAULT '[]'")
                if "role_confidence" not in sp_cols:
                    conn.exec_driver_sql("ALTER TABLE season_players ADD COLUMN role_confidence VARCHAR(24) NOT NULL DEFAULT 'verified'")
            player_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(players)").fetchall()]
            if player_cols:
                if "date_of_birth" not in player_cols:
                    conn.exec_driver_sql("ALTER TABLE players ADD COLUMN date_of_birth VARCHAR(24)")
                if "source_ids_json" not in player_cols:
                    conn.exec_driver_sql("ALTER TABLE players ADD COLUMN source_ids_json JSON NOT NULL DEFAULT '{}'")
                if "enrichment_status" not in player_cols:
                    conn.exec_driver_sql("ALTER TABLE players ADD COLUMN enrichment_status VARCHAR(32) NOT NULL DEFAULT 'partially_available'")
                if "last_enriched_at" not in player_cols:
                    conn.exec_driver_sql("ALTER TABLE players ADD COLUMN last_enriched_at DATETIME")
            team_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auction_teams)").fetchall()]
            if team_cols:
                if "submitted_xi_json" not in team_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_teams ADD COLUMN submitted_xi_json JSON NOT NULL DEFAULT '{}'")
                if "custom_retentions_json" not in team_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_teams ADD COLUMN custom_retentions_json JSON NOT NULL DEFAULT '[]'")
                if "rtm_shortlist_json" not in team_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_teams ADD COLUMN rtm_shortlist_json JSON NOT NULL DEFAULT '[]'")
                if "pre_auction_confirmed" not in team_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_teams ADD COLUMN pre_auction_confirmed BOOLEAN NOT NULL DEFAULT 0")
            part_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auction_participants)").fetchall()]
            if part_cols:
                if "auto_skip" not in part_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_participants ADD COLUMN auto_skip BOOLEAN NOT NULL DEFAULT 0")
                if "role" not in part_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_participants ADD COLUMN role VARCHAR(24) NOT NULL DEFAULT 'franchise_owner'")
            pur_cols = [row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auction_purchases)").fetchall()]
            if pur_cols:
                if "highest_bidding_team_id" not in pur_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_purchases ADD COLUMN highest_bidding_team_id INTEGER")
                if "rtm_claiming_team_id" not in pur_cols:
                    conn.exec_driver_sql("ALTER TABLE auction_purchases ADD COLUMN rtm_claiming_team_id INTEGER")
    elif engine.dialect.name == "postgresql":
        # Ensure existing PostgreSQL volumes get widened column types
        with engine.begin() as conn:
            conn.exec_driver_sql("ALTER TABLE IF EXISTS season_players ALTER COLUMN historical_price_note TYPE TEXT")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS season_players ALTER COLUMN data_provenance TYPE VARCHAR(300)")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS player_stats ALTER COLUMN source_name TYPE VARCHAR(300)")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS retentions ALTER COLUMN notes TYPE TEXT")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_rooms ADD COLUMN IF NOT EXISTS blind_lot_order BOOLEAN NOT NULL DEFAULT FALSE")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_rooms ADD COLUMN IF NOT EXISTS rtm_analytics_json JSON NOT NULL DEFAULT '[]'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS season_players ADD COLUMN IF NOT EXISTS eligible_roles_json JSON NOT NULL DEFAULT '[]'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS season_players ADD COLUMN IF NOT EXISTS role_confidence VARCHAR(24) NOT NULL DEFAULT 'verified'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS player_global_stats ALTER COLUMN source_org TYPE VARCHAR(300)")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_rooms ADD COLUMN IF NOT EXISTS pre_auction_mode VARCHAR(32) NOT NULL DEFAULT 'authentic_historical'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_participants ADD COLUMN IF NOT EXISTS role VARCHAR(24) NOT NULL DEFAULT 'franchise_owner'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_teams ADD COLUMN IF NOT EXISTS custom_retentions_json JSON NOT NULL DEFAULT '[]'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_teams ADD COLUMN IF NOT EXISTS rtm_shortlist_json JSON NOT NULL DEFAULT '[]'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS auction_teams ADD COLUMN IF NOT EXISTS pre_auction_confirmed BOOLEAN NOT NULL DEFAULT FALSE")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS players ADD COLUMN IF NOT EXISTS enrichment_status VARCHAR(32) NOT NULL DEFAULT 'partially_available'")
            conn.exec_driver_sql("ALTER TABLE IF EXISTS players ADD COLUMN IF NOT EXISTS last_enriched_at TIMESTAMPTZ")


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
                player = resolve_canonical_player(
                    db=db,
                    full_name=pdata["full_name"],
                    nationality=pdata["nationality"],
                    primary_role=pdata["primary_role"],
                    sub_role=pdata.get("sub_role"),
                    batting_style=pdata.get("batting_style"),
                    bowling_style=pdata.get("bowling_style"),
                    photo_url=pdata.get("photo_url"),
                    source_name=source_name,
                )
                players_by_slug[slug] = player
                players_by_slug[player.slug] = player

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

            if not sp.eligible_roles_json:
                roles, conf = compute_eligible_roles_for_season_player(sp)
                sp.eligible_roles_json = roles
                sp.role_confidence = conf

            existing_stat = db.query(PlayerStat).filter(PlayerStat.season_player_id == sp.id).first()
            sdict = pdata.get("stats")
            if not existing_stat:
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
            elif sdict is not None:
                existing_stat.matches = sdict.get("matches")
                existing_stat.batting_innings = sdict.get("batting_innings")
                existing_stat.runs = sdict.get("runs")
                existing_stat.batting_average = sdict.get("batting_average")
                existing_stat.strike_rate = sdict.get("strike_rate")
                existing_stat.highest_score = sdict.get("highest_score")
                existing_stat.fifties = sdict.get("fifties")
                existing_stat.hundreds = sdict.get("hundreds")
                existing_stat.fours = sdict.get("fours")
                existing_stat.sixes = sdict.get("sixes")
                existing_stat.overs = sdict.get("overs")
                existing_stat.wickets = sdict.get("wickets")
                existing_stat.economy = sdict.get("economy")
                existing_stat.bowling_average = sdict.get("bowling_average")
                existing_stat.bowling_strike_rate = sdict.get("bowling_strike_rate")
                existing_stat.best_bowling = sdict.get("best_bowling")
                existing_stat.dot_balls = sdict.get("dot_balls")
                existing_stat.catches = sdict.get("catches")
                existing_stat.stumpings = sdict.get("stumpings")
                existing_stat.is_verified = True
                existing_stat.stats_available = True
                existing_stat.source_name = source_name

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
    consolidate_duplicate_players(db)
    sync_global_stats_for_seeded_players(db)
    db.commit()
