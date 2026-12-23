from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 1. seasons
class Season(Base):
    __tablename__ = "seasons"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    year: Mapped[int] = mapped_column(Integer, unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    is_pre_ipl: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    auction_format: Mapped[str] = mapped_column(String(40), nullable=False, default="mini")  # pre_ipl, inaugural, mega, mini
    auction_date: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    venue: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")  # INR or USD
    data_status: Mapped[str] = mapped_column(String(30), nullable=False, default="metadata_only")  # pre_ipl, verified_playable, metadata_only
    data_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    champion_note: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    rules: Mapped[Optional["AuctionRule"]] = relationship("AuctionRule", back_populates="season", uselist=False, cascade="all, delete-orphan")
    season_teams: Mapped[list["SeasonTeam"]] = relationship("SeasonTeam", back_populates="season", cascade="all, delete-orphan")
    season_players: Mapped[list["SeasonPlayer"]] = relationship("SeasonPlayer", back_populates="season", cascade="all, delete-orphan")
    retentions: Mapped[list["Retention"]] = relationship("Retention", back_populates="season", cascade="all, delete-orphan")


# 2. teams
class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    city: Mapped[str] = mapped_column(String(60), nullable=False)
    primary_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#1E3A8A")
    secondary_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#F59E0B")
    accent_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#FFFFFF")


# 3. season_teams
class SeasonTeam(Base):
    __tablename__ = "season_teams"
    __table_args__ = (UniqueConstraint("season_id", "team_id", name="uq_season_team"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    historical_name: Mapped[str] = mapped_column(String(100), nullable=False)
    historical_code: Mapped[str] = mapped_column(String(12), nullable=False)
    home_venue: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    starting_purse_override: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # In base units (INR Lakhs or USD Thousands)
    rtm_cards_available: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    season: Mapped["Season"] = relationship("Season", back_populates="season_teams")
    team: Mapped["Team"] = relationship("Team")


# 4. players
class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    nationality: Mapped[str] = mapped_column(String(60), nullable=False)
    is_overseas: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    primary_role: Mapped[str] = mapped_column(String(24), nullable=False)  # BAT, BOWL, AR, WK
    sub_role: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)  # opener, middle_order, finisher, pacer, spinner, pace_ar, spin_ar, wk_bat
    batting_style: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    bowling_style: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    photo_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    date_of_birth: Mapped[Optional[str]] = mapped_column(String(24), nullable=True)
    source_ids_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    enrichment_status: Mapped[str] = mapped_column(String(32), default="partially_available", nullable=False)  # verified, cross_checked, partially_available, estimated, unavailable, pending_verification
    last_enriched_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    aliases: Mapped[list["PlayerAlias"]] = relationship("PlayerAlias", back_populates="player", cascade="all, delete-orphan")


class PlayerAlias(Base):
    __tablename__ = "player_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    alias_name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    source_name: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    player: Mapped["Player"] = relationship("Player", back_populates="aliases")


# 5. season_players
class SeasonPlayer(Base):
    __tablename__ = "season_players"
    __table_args__ = (UniqueConstraint("season_id", "player_id", name="uq_season_player"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    base_price: Mapped[float] = mapped_column(Float, nullable=False)  # INR Lakhs (e.g. 200 = ₹2 Cr) or USD Thousands (e.g. 250 = $250K)
    is_capped: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_auction_eligible: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_retained_historically: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    lot_set: Mapped[str] = mapped_column(String(40), default="Marquee", nullable=False)
    lot_order: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    previous_team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("teams.id", ondelete="SET NULL"), nullable=True)
    rtm_eligible: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    historical_team_code: Mapped[Optional[str]] = mapped_column(String(12), nullable=True)
    historical_price_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expected_value_hint: Mapped[Optional[float]] = mapped_column(Float, nullable=True)  # Optional AI valuation anchor (not a stat)
    powerplay_bowler: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    death_bowler: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_opener: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_finisher: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    eligible_roles_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    role_confidence: Mapped[str] = mapped_column(String(24), default="verified", nullable=False)
    data_provenance: Mapped[str] = mapped_column(String(300), default="verified", nullable=False)

    season: Mapped["Season"] = relationship("Season", back_populates="season_players")
    player: Mapped["Player"] = relationship("Player")
    previous_team: Mapped[Optional["Team"]] = relationship("Team", foreign_keys=[previous_team_id])
    stats: Mapped[Optional["PlayerStat"]] = relationship("PlayerStat", back_populates="season_player", uselist=False, cascade="all, delete-orphan")


# 6. player_stats
class PlayerStat(Base):
    __tablename__ = "player_stats"
    __table_args__ = (UniqueConstraint("season_player_id", name="uq_stat_season_player"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_player_id: Mapped[int] = mapped_column(ForeignKey("season_players.id", ondelete="CASCADE"), nullable=False, index=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)

    # Batting (nullable when unavailable/did not bat; never coerce missing to 0)
    matches: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    batting_innings: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    runs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    batting_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    strike_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    highest_score: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    fifties: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    hundreds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sixes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Bowling (nullable when unavailable/did not bowl)
    overs: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    wickets: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    economy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bowling_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bowling_strike_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    best_bowling: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    dot_balls: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Fielding / provenance
    catches: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stumpings: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    stats_available: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    source_name: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    season_player: Mapped["SeasonPlayer"] = relationship("SeasonPlayer", back_populates="stats")


# 7. auction_rules
class AuctionRule(Base):
    __tablename__ = "auction_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), unique=True, nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False, default="INR")
    total_purse: Mapped[float] = mapped_column(Float, nullable=False)  # INR Lakhs (e.g. 8000 = ₹80 Cr) or USD Thousands (5000 = $5M)
    min_spend_pct: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    min_squad_size: Mapped[int] = mapped_column(Integer, default=18, nullable=False)
    max_squad_size: Mapped[int] = mapped_column(Integer, default=25, nullable=False)
    max_overseas_in_squad: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    max_overseas_in_xi: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    max_retentions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_retentions_plus_rtm: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rtm_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    max_rtm_cards: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rtm_final_counter_bid_allowed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # True in 2025+
    impact_player_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # True in 2023+
    icon_player_rule: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # True in 2008
    retention_slabs_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    bid_increments_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    special_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    season: Mapped["Season"] = relationship("Season", back_populates="rules")


# 8. retentions
class Retention(Base):
    __tablename__ = "retentions"
    __table_args__ = (UniqueConstraint("season_id", "player_id", name="uq_retention_season_player"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    cost: Mapped[float] = mapped_column(Float, nullable=False)  # INR Lakhs or USD Thousands
    retention_slot: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_uncapped: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_draft_pick: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)  # e.g. RPS/GL 2016 draft
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    season: Mapped["Season"] = relationship("Season", back_populates="retentions")
    team: Mapped["Team"] = relationship("Team")
    player: Mapped["Player"] = relationship("Player")


# 9. auction_rooms
class AuctionRoom(Base):
    __tablename__ = "auction_rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_code: Mapped[str] = mapped_column(String(12), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="RESTRICT"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="lobby", index=True)  # lobby, retentions, live, paused, completed
    host_participant_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ai_difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")  # easy, medium, hard
    hammer_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="auto")  # auto (bot closes) or manual (wait for host hammer)
    bid_timer_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=12)
    enable_retentions: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    enable_rtm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    purse_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="historical")  # historical or scaled
    effective_min_squad: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    effective_max_squad: Mapped[int] = mapped_column(Integer, nullable=False, default=25)
    weights_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=lambda: {"performance": 0.50, "balance": 0.30, "depth": 0.20})

    # Live lot state (authoritative backend state)
    current_lot_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_season_player_id: Mapped[Optional[int]] = mapped_column(ForeignKey("season_players.id", ondelete="SET NULL"), nullable=True)
    current_bid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    current_bidder_auction_team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    final_winner_auction_team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    skipped_participant_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    lot_phase: Mapped[str] = mapped_column(String(24), nullable=False, default="idle")  # idle, bidding, rtm_pending, rtm_counter, sold, unsold, paused
    timer_ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    paused_remaining_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rtm_eligible_auction_team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rtm_original_bid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    rtm_counter_bid: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    lot_queue_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)  # list of season_player_ids
    unsold_ids_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    round_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    event_log_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    skip_auction_vote_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    ai_completion_progress_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    lineups_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tournament_sim_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    accelerated_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    accelerated_round_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    accelerated_phase: Mapped[str] = mapped_column(String(32), default="none", nullable=False)
    accelerated_requirements_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    normal_queue_backup_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    blind_lot_order: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rtm_analytics_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pre_auction_mode: Mapped[str] = mapped_column(String(32), default="authentic_historical", nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    season: Mapped["Season"] = relationship("Season")
    participants: Mapped[list["AuctionParticipant"]] = relationship("AuctionParticipant", back_populates="room", cascade="all, delete-orphan")
    auction_teams: Mapped[list["AuctionTeam"]] = relationship("AuctionTeam", back_populates="room", cascade="all, delete-orphan")
    bids: Mapped[list["Bid"]] = relationship("Bid", back_populates="room", cascade="all, delete-orphan")
    purchases: Mapped[list["AuctionPurchase"]] = relationship("AuctionPurchase", back_populates="room", cascade="all, delete-orphan")
    results: Mapped[list["AuctionResult"]] = relationship("AuctionResult", back_populates="room", cascade="all, delete-orphan")


# 10. auction_participants
class AuctionParticipant(Base):
    __tablename__ = "auction_participants"
    __table_args__ = (UniqueConstraint("room_id", "session_token", name="uq_participant_room_token"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(60), nullable=False)
    session_token: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    is_host: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    role: Mapped[str] = mapped_column(String(24), default="franchise_owner", nullable=False)  # franchise_owner, auctioneer, spectator
    is_ready: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_connected: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    auto_skip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom", back_populates="participants")


# 11. auction_teams
class AuctionTeam(Base):
    __tablename__ = "auction_teams"
    __table_args__ = (UniqueConstraint("room_id", "team_id", name="uq_auction_room_team"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True)
    historical_name: Mapped[str] = mapped_column(String(100), nullable=False)
    historical_code: Mapped[str] = mapped_column(String(12), nullable=False)
    participant_id: Mapped[Optional[int]] = mapped_column(ForeignKey("auction_participants.id", ondelete="SET NULL"), nullable=True, index=True)
    is_ai: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_personality: Mapped[str] = mapped_column(String(32), default="balanced", nullable=False)
    starting_purse: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_purse: Mapped[float] = mapped_column(Float, nullable=False)
    rtm_cards_remaining: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retentions_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_disconnected_ai_takeover: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    submitted_xi_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    custom_retentions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    rtm_shortlist_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    pre_auction_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom", back_populates="auction_teams")
    team: Mapped["Team"] = relationship("Team")
    participant: Mapped[Optional["AuctionParticipant"]] = relationship("AuctionParticipant")


# 12. bids
class Bid(Base):
    __tablename__ = "bids"
    __table_args__ = (
        Index("ix_bids_room_player", "room_id", "season_player_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    season_player_id: Mapped[int] = mapped_column(ForeignKey("season_players.id", ondelete="CASCADE"), nullable=False)
    auction_team_id: Mapped[int] = mapped_column(ForeignKey("auction_teams.id", ondelete="CASCADE"), nullable=False)
    amount: Mapped[float] = mapped_column(Float, nullable=False)
    bid_type: Mapped[str] = mapped_column(String(24), default="bid", nullable=False)  # bid, rtm_match, rtm_counter, rtm_decline
    is_ai: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom", back_populates="bids")
    auction_team: Mapped["AuctionTeam"] = relationship("AuctionTeam")


# 13. auction_purchases (enforces unique player purchase per room!)
class AuctionPurchase(Base):
    __tablename__ = "auction_purchases"
    __table_args__ = (
        UniqueConstraint("room_id", "season_player_id", name="uq_purchase_room_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    auction_team_id: Mapped[int] = mapped_column(ForeignKey("auction_teams.id", ondelete="CASCADE"), nullable=False, index=True)
    season_player_id: Mapped[int] = mapped_column(ForeignKey("season_players.id", ondelete="CASCADE"), nullable=False)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    acquisition_type: Mapped[str] = mapped_column(String(24), default="auction", nullable=False)  # auction, retained, rtm, draft
    highest_bidding_team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    rtm_claiming_team_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    round_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom", back_populates="purchases")
    auction_team: Mapped["AuctionTeam"] = relationship("AuctionTeam")
    season_player: Mapped["SeasonPlayer"] = relationship("SeasonPlayer")
    player: Mapped["Player"] = relationship("Player")


# 14. auction_results
class AuctionResult(Base):
    __tablename__ = "auction_results"
    __table_args__ = (UniqueConstraint("room_id", "auction_team_id", name="uq_result_room_team"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    auction_team_id: Mapped[int] = mapped_column(ForeignKey("auction_teams.id", ondelete="CASCADE"), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    total_score: Mapped[float] = mapped_column(Float, nullable=False)
    performance_score: Mapped[float] = mapped_column(Float, nullable=False)
    balance_score: Mapped[float] = mapped_column(Float, nullable=False)
    depth_score: Mapped[float] = mapped_column(Float, nullable=False)
    total_spent: Mapped[float] = mapped_column(Float, nullable=False)
    remaining_purse: Mapped[float] = mapped_column(Float, nullable=False)
    squad_size: Mapped[int] = mapped_column(Integer, nullable=False)
    playing_xi_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    impact_sub_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    analysis_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    is_champion: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom", back_populates="results")
    auction_team: Mapped["AuctionTeam"] = relationship("AuctionTeam")


# 15. auction_predictions
class AuctionPrediction(Base):
    __tablename__ = "auction_predictions"
    __table_args__ = (
        UniqueConstraint("room_id", "participant_id", "season_player_id", name="uq_prediction_room_part_player"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("auction_rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    participant_id: Mapped[int] = mapped_column(ForeignKey("auction_participants.id", ondelete="CASCADE"), nullable=False, index=True)
    season_player_id: Mapped[int] = mapped_column(ForeignKey("season_players.id", ondelete="CASCADE"), nullable=False, index=True)
    predicted_price: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    predicted_team_id: Mapped[Optional[int]] = mapped_column(ForeignKey("auction_teams.id", ondelete="SET NULL"), nullable=True)
    predicted_outcome: Mapped[str] = mapped_column(String(16), default="sold", nullable=False)  # sold, unsold
    predicted_rtm: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    accuracy_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    price_diff: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    points_earned: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    room: Mapped["AuctionRoom"] = relationship("AuctionRoom")
    participant: Mapped["AuctionParticipant"] = relationship("AuctionParticipant")
    season_player: Mapped["SeasonPlayer"] = relationship("SeasonPlayer")


# 16. player_global_stats
class PlayerGlobalStat(Base):
    __tablename__ = "player_global_stats"
    __table_args__ = (
        UniqueConstraint("player_id", "format", "competition", "source_org", name="uq_player_global_stat"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True)
    format: Mapped[str] = mapped_column(String(32), nullable=False, index=True)  # ipl_career, ipl_season, t20i, odi, test, domestic_t20, domestic_other
    competition: Mapped[str] = mapped_column(String(80), nullable=False)
    season_range: Mapped[Optional[str]] = mapped_column(String(40), nullable=True)
    matches: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    innings: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    runs: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    batting_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    strike_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    highest_score: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    hundreds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fifties: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    fours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    sixes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    overs: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    wickets: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    economy: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bowling_average: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    bowling_strike_rate: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    best_bowling: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    catches: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    stumpings: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    awards_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_org: Mapped[str] = mapped_column(String(300), nullable=False)  # ICC, BCCI, ECB, Cricket Australia, CSA, PCB, SLC, BCB, NZC, CWI, Cricsheet, ESPNcricinfo
    source_url: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    last_updated: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(32), default="verified", nullable=False)  # verified, provisional, discrepancy_flagged
    discrepancy_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    player: Mapped["Player"] = relationship("Player")


# 17. enrichment_sources
class EnrichmentSource(Base):
    __tablename__ = "enrichment_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)  # dataset, api, web
    supported_competitions_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    available_fields_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    retrieval_method: Mapped[str] = mapped_column(String(120), nullable=False)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    reliability_score: Mapped[float] = mapped_column(Float, default=0.9, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)  # active, degraded, disabled


# 18. enrichment_jobs
class EnrichmentJob(Base):
    __tablename__ = "enrichment_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scope: Mapped[str] = mapped_column(String(24), nullable=False)  # all, season, player
    target_key: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="running", nullable=False)  # running, completed, failed
    total_scanned: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    players_enriched: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fields_recovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    stats_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    conflicts_flagged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
