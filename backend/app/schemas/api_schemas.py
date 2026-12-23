from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class CreateRoomRequest(BaseModel):
    season_year: int
    room_name: str = Field(default="IPL Auction Room", max_length=100)
    host_name: str = Field(min_length=1, max_length=60)
    ai_difficulty: str = Field(default="medium")
    hammer_mode: str = Field(default="auto")
    bid_timer_seconds: int = Field(default=12, ge=5, le=45)
    enable_retentions: bool = True
    enable_rtm: bool = True
    purse_mode: str = Field(default="historical")
    host_role: str = Field(default="franchise_owner")


class JoinRoomRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)
    session_token: Optional[str] = None
    role: str = Field(default="franchise_owner")


class AssignRoleRequest(BaseModel):
    session_token: str
    target_participant_id: int
    role: str


class PreAuctionModeRequest(BaseModel):
    session_token: str
    mode: str


class CustomRetentionsRequest(BaseModel):
    session_token: str
    season_player_ids: list[int]


class RtmShortlistRequest(BaseModel):
    session_token: str
    shortlist: list[dict]


class SelectTeamRequest(BaseModel):
    session_token: str
    auction_team_id: int


class ReadyRequest(BaseModel):
    session_token: str
    is_ready: bool


class UpdateRoomConfigRequest(BaseModel):
    session_token: str
    ai_difficulty: Optional[str] = None
    hammer_mode: Optional[str] = None
    bid_timer_seconds: Optional[int] = Field(default=None, ge=5, le=45)
    enable_retentions: Optional[bool] = None
    enable_rtm: Optional[bool] = None
    purse_mode: Optional[str] = None


class HostActionRequest(BaseModel):
    session_token: str
    force: bool = False


class SkipEntireVoteRequest(BaseModel):
    session_token: str
    agree: bool


class AutoSkipRequest(BaseModel):
    session_token: str
    auto_skip: bool


class BidRequest(BaseModel):
    session_token: str
    amount: Optional[float] = None


class RtmDecisionRequest(BaseModel):
    session_token: str
    exercise: bool


class RtmCounterRequest(BaseModel):
    session_token: str
    raise_amount: Optional[float] = None


class ReweightResultsRequest(BaseModel):
    performance: float = Field(default=0.50, ge=0.0, le=1.0)
    balance: float = Field(default=0.30, ge=0.0, le=1.0)
    depth: float = Field(default=0.20, ge=0.0, le=1.0)


class SubmitLineupRequest(BaseModel):
    session_token: str
    auction_team_id: int
    player_ids: list[int]
    captain_id: int
    vice_captain_id: int
    wicketkeeper_id: Optional[int] = None
    primary_bowlers: Optional[list[int]] = None
    secondary_bowlers: Optional[list[int]] = None


class AutoLineupRequest(BaseModel):
    session_token: str
    auction_team_id: int
    strategy: Optional[str] = None


class SimulateTournamentRequest(BaseModel):
    session_token: Optional[str] = None
    num_simulations: int = Field(default=30, ge=1, le=100)
    seed: Optional[str] = None
    scenario_mode: str = Field(default="dynamic")


class PredictionRequest(BaseModel):
    session_token: str
    season_player_id: int
    predicted_price: Optional[float] = None
    predicted_team_id: Optional[int] = None
    predicted_outcome: str = Field(default="sold")
    predicted_rtm: bool = False


class AcceleratedRequirementsRequest(BaseModel):
    session_token: str
    requirements: dict[str, int]
