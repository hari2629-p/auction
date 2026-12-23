export type Currency = "INR" | "USD";

export interface SeasonSummary {
  id: number;
  year: number;
  name: string;
  is_pre_ipl: boolean;
  auction_format: string;
  auction_date: string | null;
  venue: string | null;
  currency: Currency;
  data_status: "pre_ipl" | "verified_playable" | "metadata_only";
  data_notes: string | null;
  source_name: string | null;
  source_url: string | null;
  champion_note: string | null;
  team_count: number;
  player_count: number;
  retentions_count: number;
  total_purse: number;
  rtm_enabled: boolean;
  impact_player_enabled: boolean;
  max_overseas_in_squad: number;
  min_squad_size: number;
  max_squad_size: number;
}

export interface SeasonDetail extends Omit<SeasonSummary, "team_count" | "player_count" | "retentions_count" | "total_purse" | "rtm_enabled" | "impact_player_enabled" | "max_overseas_in_squad" | "min_squad_size" | "max_squad_size"> {
  rules: {
    currency: Currency;
    total_purse: number;
    min_spend_pct: number;
    min_squad_size: number;
    max_squad_size: number;
    max_overseas_in_squad: number;
    max_overseas_in_xi: number;
    max_retentions: number;
    max_retentions_plus_rtm: number;
    rtm_enabled: boolean;
    max_rtm_cards: number;
    rtm_final_counter_bid_allowed: boolean;
    impact_player_enabled: boolean;
    icon_player_rule: boolean;
    retention_slabs: number[];
    special_notes: string | null;
  } | null;
  teams: Array<{
    id: number;
    team_id: number;
    code: string;
    name: string;
    home_venue: string | null;
    primary_color: string;
    secondary_color: string;
    rtm_cards_available: number;
    notes: string | null;
  }>;
  retentions: Array<{
    id: number;
    team_code: string;
    team_name: string;
    player_name: string;
    role: string;
    is_overseas: boolean;
    cost: number;
    slot: number;
    is_uncapped: boolean;
    is_draft_pick: boolean;
    notes: string | null;
  }>;
  players: Array<{
    id: number;
    player_id: number;
    full_name: string;
    nationality: string;
    is_overseas: boolean;
    primary_role: "BAT" | "BOWL" | "AR" | "WK";
    sub_role: string | null;
    base_price: number;
    lot_set: string;
    is_retained_historically: boolean;
    rtm_eligible: boolean;
    previous_team_code: string | null;
    historical_team_code: string | null;
    stats_available: boolean;
    stats: {
      matches: number | null;
      runs: number | null;
      batting_average: number | null;
      strike_rate: number | null;
      wickets: number | null;
      economy: number | null;
      best_bowling: string | null;
    } | null;
    data_provenance: string;
  }>;
}

export interface RoomParticipant {
  id: number;
  display_name: string;
  is_host: boolean;
  role?: "franchise_owner" | "auctioneer" | "spectator";
  is_ready: boolean;
  is_connected: boolean;
  auto_skip?: boolean;
  selected_team_id: number | null;
  selected_team_code: string | null;
}

export interface SquadPurchase {
  id: number;
  season_player_id: number;
  player_id: number;
  full_name: string;
  nationality: string;
  is_overseas: boolean;
  primary_role: "BAT" | "BOWL" | "AR" | "WK";
  sub_role: string | null;
  is_opener: boolean;
  is_finisher: boolean;
  powerplay_bowler: boolean;
  death_bowler: boolean;
  price: number;
  acquisition_type: string;
  highest_bidding_team_code?: string | null;
  rtm_claiming_team_code?: string | null;
  stats_available: boolean;
}

export interface RoomTeam {
  id: number;
  team_id: number;
  code: string;
  name: string;
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  participant_id: number | null;
  owner_name: string;
  is_ai: boolean;
  ai_personality: string;
  ai_personality_label: string;
  is_disconnected_ai_takeover: boolean;
  starting_purse: number;
  remaining_purse: number;
  spent: number;
  rtm_cards_remaining: number;
  retentions_count: number;
  squad_count: number;
  overseas_count: number;
  roles: Record<string, number>;
  vacant_slots: number;
  budget_analysis?: {
    starting_purse: number;
    remaining_purse: number;
    spent: number;
    purse_used_pct: number;
    minimum_reserve: number;
    reserve_after_one_buy: number;
    safe_bidding_budget: number;
    safe_next_bid_budget: number;
    squad_size: number;
    min_squad_size: number;
    max_squad_size: number;
    players_required: number;
    vacant_slots: number;
    overseas_count: number;
    max_overseas_in_squad: number;
    remaining_overseas_slots: number;
    acquired_by_role: Record<string, number>;
    unfilled_roles: Array<{ key: string; label: string; have: number; needed: number }>;
    role_tracker?: Array<{
      key: string;
      category: string;
      label: string;
      available: number;
      required: number;
      remaining: number;
      status: "satisfied" | "low_depth" | "missing";
    }>;
    xi_role_allocation?: Record<string, number>;
    flexible_players?: Array<{
      season_player_id: number;
      full_name: string;
      primary_role: string;
      covers_roles: string[];
    }>;
    can_construct_valid_xi?: boolean;
  };
  purchases: SquadPurchase[];
}

export interface CurrentLot {
  season_player_id: number;
  player_id: number;
  full_name: string;
  nationality: string;
  is_overseas: boolean;
  primary_role: "BAT" | "BOWL" | "AR" | "WK";
  sub_role: string | null;
  batting_style: string | null;
  bowling_style: string | null;
  photo_url: string | null;
  lot_set: string;
  base_price: number;
  is_opener: boolean;
  is_finisher: boolean;
  powerplay_bowler: boolean;
  death_bowler: boolean;
  role_labels?: {
    primary: string;
    positions: string[];
    phases: string[];
  };
  rtm_eligible: boolean;
  previous_team_code: string | null;
  next_valid_bid: number;
  increment_step?: number;
  current_bid: number | null;
  current_bidder_team_id: number | null;
  final_winner_team_id?: number | null;
  rtm_eligible_auction_team_id: number | null;
  rtm_original_bid: number | null;
  rtm_counter_bid: number | null;
  stats?: {
    matches?: number | null;
    runs?: number | null;
    batting_average?: number | null;
    strike_rate?: number | null;
    highest_score?: string | null;
    hundreds?: number | null;
    fifties?: number | null;
    wickets?: number | null;
    economy?: number | null;
    bowling_average?: number | null;
    best_bowling?: string | null;
    stats_available: boolean;
  };
  forecast?: {
    predicted_min: number;
    predicted_max: number;
    demand_level: "Hot" | "Moderate" | "Value";
    contenders: Array<{
      code: string;
      primary_color: string;
      reason: string;
    }>;
  };
}

export interface RoomState {
  id: number;
  room_code: string;
  name: string;
  status: "lobby" | "retentions" | "live" | "paused" | "completed";
  season: {
    id: number;
    year: number;
    name: string;
    auction_format: string;
    currency: Currency;
    data_status: string;
    source_name: string | null;
  };
  rules: {
    currency: Currency;
    total_purse: number;
    min_squad_size: number;
    max_squad_size: number;
    max_overseas_in_squad: number;
    max_overseas_in_xi: number;
    rtm_enabled: boolean;
    rtm_final_counter_bid_allowed: boolean;
    impact_player_enabled: boolean;
    icon_player_rule: boolean;
    special_notes: string | null;
  };
  settings: {
    ai_difficulty: "easy" | "medium" | "hard";
    hammer_mode: "auto" | "manual";
    bid_timer_seconds: number;
    enable_retentions: boolean;
    enable_rtm: boolean;
    purse_mode: "historical" | "scaled";
    pre_auction_mode?: "authentic_historical" | "custom";
    effective_min_squad: number;
    effective_max_squad: number;
    weights: { performance: number; balance: number; depth: number };
  };
  host_participant_id: number;
  auctioneer_participant_id?: number | null;
  participants: RoomParticipant[];
  teams: RoomTeam[];
  auction: {
    round_number: number;
    lot_phase: string;
    current_lot_index: number;
    total_lots: number;
    unsold_count: number;
    skipped_participant_ids?: number[];
    skipped_team_codes?: string[];
    all_humans_skipped?: boolean;
    current_set_name?: string | null;
    current_set_remaining?: number;
    skip_auction_vote?: {
      active?: boolean;
      initiated_by?: number;
      expires_at?: string;
      votes?: Record<string, "agree" | "reject">;
      status?: "none" | "voting" | "approved" | "cancelled";
    };
    ai_completion_progress?: {
      active?: boolean;
      completed?: boolean;
      total_added?: number;
      total_teams?: number;
      completed_teams?: Array<{
        code: string;
        added: number;
        squad_size: number;
        overseas_count: number;
        remaining_purse: number;
      }>;
    };
    lineups_locked?: boolean;
    timer_seconds_remaining: number | null;
    auctioneer_call?: string;
    current_lot: CurrentLot | null;
    recent_bids?: Array<{
      id: number;
      team_code: string;
      team_color: string;
      amount: number;
      bid_type: string;
      is_ai: boolean;
    }>;
    upcoming_lots?: Array<{
      season_player_id: number;
      player_id?: number;
      full_name: string;
      photo_url?: string | null;
      primary_role: "BAT" | "BOWL" | "AR" | "WK";
      nationality?: string;
      is_overseas: boolean;
      base_price: number;
      lot_set?: string;
      rtm_eligible: boolean;
      previous_team_code: string | null;
      career_ability_rating?: number | null;
      data_confidence?: string;
      source_name?: string | null;
      auction_status?: string;
      role_labels?: { primary: string; positions: string[]; phases: string[] };
      ipl_season_stats?: {
        matches?: number | null;
        runs?: number | null;
        batting_average?: number | null;
        strike_rate?: number | null;
        wickets?: number | null;
        economy?: number | null;
        stats_available: boolean;
      };
      career_stats?: {
        ipl_matches?: number | null;
        ipl_runs?: number | null;
        ipl_wickets?: number | null;
        t20i_matches?: number | null;
        t20i_runs?: number | null;
        t20i_wickets?: number | null;
      };
    }>;
    upcoming_preview?: {
      hidden: boolean;
      reason?: string;
      remaining_count: number;
      players: NonNullable<RoomState["auction"]["upcoming_lots"]>;
    };
  };
  rtm_tracker?: Array<{
    season_player_id: number;
    player_id: number;
    player_name: string;
    primary_role: string;
    is_overseas: boolean;
    base_price: number;
    previous_franchise: string | null;
    rtm_eligible_franchise: string | null;
    applicable_rtm_rule: string;
    current_highest_bid: number | null;
    highest_bidding_franchise: string | null;
    rtm_status: string;
    final_acquisition_franchise: string | null;
    can_afford: boolean;
    ineligible_reason: string | null;
  }>;
  rtm_analytics?: {
    total_opportunities: number;
    exercised_count: number;
    passed_count: number;
    auto_passed_ineligible_count: number;
    total_rtm_value: number;
    decisions: Array<{
      player_name: string;
      team_code: string;
      reason: string;
      decision: string;
      estimated_value?: number;
      bid_amount?: number;
    }>;
  };
  demand_analytics?: {
    total_franchises: number;
    remaining_eligible_players: number;
    roles: Array<{
      key: string;
      label: string;
      category: string;
      teams_needing: number;
      teams_filled: number;
      total_teams: number;
      demand_pct: number;
      available_players: number;
      demand_supply_ratio: number;
      supply_status: string;
      shortage_warning: boolean;
      needing_team_codes: string[];
    }>;
    franchise_demands: Array<{
      auction_team_id: number;
      code: string;
      name: string;
      is_ai: boolean;
      squad_size: number;
      players_required: number;
      remaining_purse: number;
      minimum_reserve: number;
      safe_bidding_budget: number;
      remaining_overseas_slots: number;
      mandatory_needs: string[];
      tactical_needs: string[];
    }>;
    insights: string[];
  };
  predictions?: {
    predictions: Array<{
      id: number;
      participant_id: number;
      participant_name: string;
      season_player_id: number;
      player_name: string;
      predicted_price: number | null;
      predicted_team_id: number | null;
      predicted_team_code: string | null;
      predicted_outcome: "sold" | "unsold";
      predicted_rtm: boolean;
      is_locked: boolean;
      is_resolved: boolean;
      actual_price: number | null;
      actual_outcome: string;
      price_diff: number | null;
      accuracy_score: number | null;
      points_earned: number;
    }>;
    leaderboard: Array<{
      participant_id: number;
      display_name: string;
      total_points: number;
      predictions_count: number;
      avg_accuracy: number;
      exact_outcomes: number;
    }>;
  };
  events: Array<{
    ts: string;
    kind: string;
    message: string;
    meta?: Record<string, unknown>;
  }>;
  pool_summary?: {
    total_players: number;
    domestic_players: number;
    overseas_players: number;
    roles: Record<string, number>;
    base_price_distribution: Record<string, number>;
    sets: Array<{ name: string; count: number }>;
  };
  ai_intelligence?: Array<{
    auction_team_id: number;
    code: string;
    name: string;
    ai_personality: string;
    remaining_purse: number;
    spent: number;
    purse_used_pct: number;
    squad_size: number;
    remaining_slots: number;
    minimum_reserve: number;
    safe_bidding_budget: number;
    unfilled_roles: string[];
    spending_efficiency: number;
  }>;
  accelerated?: {
    active: boolean;
    phase: string;
    round_num: number;
    roles_catalog: Array<{ key: string; label: string; target: number }>;
    requirements: Record<string, Record<string, number>>;
    progress: Array<{
      team_code: string;
      auction_team_id: number;
      role_key: string;
      role_label: string;
      needed: number;
      filled: number;
    }>;
  };
  server_time: string;
}

export interface EvaluatedPlayer {
  purchase_id: number;
  season_player_id: number;
  player_id: number;
  full_name: string;
  nationality: string;
  is_overseas: boolean;
  role: "BAT" | "BOWL" | "AR" | "WK";
  sub_role: string | null;
  price: number;
  acquisition_type: string;
  team_code: string;
  team_name: string;
  perf_score: number | null;
  rated: boolean;
  rating_status?: "rated" | "partially_rated" | "estimated" | "insufficient_data";
  confidence?: number;
  bat_score: number | null;
  bowl_score: number | null;
  stat_note: string;
  stats: {
    matches: number | null;
    runs: number | null;
    batting_average: number | null;
    strike_rate: number | null;
    wickets: number | null;
    economy: number | null;
    bowling_average: number | null;
    best_bowling: string | null;
    stats_available: boolean;
  };
}

export interface EvaluatedTeam {
  auction_team_id: number;
  team_id: number;
  code: string;
  name: string;
  primary_color: string;
  secondary_color: string;
  is_ai: boolean;
  ai_personality: string;
  rank: number;
  is_champion: boolean;
  total_score: number;
  performance_score: number;
  balance_score: number;
  depth_score: number;
  total_spent: number;
  remaining_purse: number;
  squad_size: number;
  rated_players_count: number;
  partially_rated_count?: number;
  estimated_count?: number;
  insufficient_data_count?: number;
  data_coverage_pct?: number;
  playing_xi: EvaluatedPlayer[];
  impact_sub: EvaluatedPlayer | null;
  squad: EvaluatedPlayer[];
  balance_breakdown: Record<string, number>;
  strengths?: string[];
  weaknesses: string[];
  auction_efficiency_score?: number;
  retained_core_score?: number;
  batting_score?: number;
  bowling_score?: number;
  gaps_filled?: string[];
  overseas_in_xi: number;
  overseas_in_squad: number;
  bowling_options_in_xi: number;
  season_report?: {
    team_overview: {
      squad_size: number;
      retained_count: number;
      auction_purchases_count: number;
      rtm_purchases_count: number;
      total_spent: number;
      remaining_purse: number;
      overseas_count: number;
      role_distribution: Record<string, number>;
      retained_players: Array<any>;
      auction_purchases: Array<any>;
      rtm_purchases: Array<any>;
    };
    team_composition: {
      best_playing_xi: Array<any>;
      best_batting_combination: Array<any>;
      best_bowling_combination: Array<any>;
      all_rounder_coverage: number;
      wicketkeeper_options: number;
      bench_strength: number;
      strongest_department: string;
      weakest_department: string;
      missing_roles: string[];
    };
    auction_performance: {
      auction_efficiency_score: number;
      retained_core_score: number;
      gaps_filled: string[];
      best_buy: any;
      most_valuable_purchase: any;
      biggest_bargain: any;
      most_expensive_purchase: any;
      overpriced_purchase: any;
      best_rtm_decision: any;
      most_important_improvement: string;
      alternative_suggestions: Array<any>;
    };
    season_performance: {
      actual_historical: {
        available: boolean;
        is_actual_historical: boolean;
        source_url?: string;
        pos?: number;
        played?: number;
        won?: number;
        lost?: number;
        points?: number;
        nrr?: string;
        playoffs?: boolean;
        finish?: string;
        note?: string;
      };
      simulated_squad_projection: {
        is_simulated: boolean;
        top_run_scorer: any;
        top_wicket_taker: any;
        mvp: any;
        biggest_positive_surprise: any;
        biggest_disappointment: any;
      };
    };
  };
}

export interface ScenarioAnalysis {
  seed: string;
  scenarios: Array<{
    id: string;
    name: string;
    description: string;
    is_simulated: boolean;
    projected_winner: string | null;
    rankings: Array<{
      code: string;
      name: string;
      primary_color: string;
      score: number;
      rank: number;
      delta_vs_baseline: number;
    }>;
  }>;
}

export interface AuctionResultsPayload {
  room_code: string;
  season_year: number;
  season_name: string;
  currency: Currency;
  weights: { performance: number; balance: number; depth: number };
  champion: EvaluatedTeam | null;
  rankings: EvaluatedTeam[];
  awards: {
    best_batter: EvaluatedPlayer | null;
    best_bowler: EvaluatedPlayer | null;
    best_all_rounder: EvaluatedPlayer | null;
    most_expensive: EvaluatedPlayer | null;
    best_value: EvaluatedPlayer | null;
    biggest_mistake: EvaluatedPlayer | null;
    best_ai_strategy: {
      team_code: string;
      team_name: string;
      ai_personality: string;
      total_score: number;
    } | null;
  };
  distinctions: {
    best_auction_squad: string | null;
    best_auction_squad_name: string | null;
    best_projected_xi: string | null;
    best_projected_xi_name: string | null;
    best_historical_stats: string | null;
    best_historical_stats_name: string | null;
    disclaimer: string;
  };
  scenario_analysis?: ScenarioAnalysis;
  actual_season_standings?: {
    season_year: number;
    source_url: string;
    champion: string;
    runners_up: string;
    awards: Record<string, any>;
    standings: Array<{
      pos: number;
      code: string;
      played: number;
      won: number;
      lost: number;
      nr: number;
      points: number;
      nrr: string;
      playoffs: boolean;
      finish: string;
    }>;
  } | null;
}

export interface RoomSummary {
  room_code: string;
  name: string;
  season_year: number;
  season_name: string;
  status: string;
  participant_count: number;
  team_count: number;
  ai_difficulty: string;
  created_at: string;
}

export interface HistoryEntry {
  room_code: string;
  name: string;
  season_year: number;
  season_name: string;
  currency: Currency;
  participant_count: number;
  team_count: number;
  ai_difficulty: string;
  completed_at: string | null;
  champion: {
    code: string;
    name: string;
    total_score: number;
    total_spent: number;
    is_ai: boolean;
  } | null;
}

export interface LotBoardItem {
  season_player_id: number;
  full_name: string;
  nationality: string;
  is_overseas: boolean;
  primary_role: "BAT" | "BOWL" | "AR" | "WK";
  lot_set: string;
  base_price: number;
  rtm_eligible: boolean;
  previous_team_code: string | null;
  status: "retained" | "draft" | "sold" | "active" | "unsold" | "upcoming";
  sold_to: string | null;
  sold_price: number | null;
}

export interface LineupPlayerItem {
  season_player_id: number;
  player_id: number;
  full_name: string;
  nationality: string;
  is_overseas: boolean;
  role: "BAT" | "BOWL" | "AR" | "WK";
  sub_role: string | null;
  is_opener: boolean;
  is_finisher: boolean;
  powerplay_bowler: boolean;
  death_bowler: boolean;
  price: number;
  acquisition_type: string;
  perf_score: number;
  bat_score: number;
  bowl_score: number;
  rated: boolean;
}

export interface RoomLineupsResponse {
  room_code: string;
  season_year: number;
  lineups_locked: boolean;
  all_humans_confirmed?: boolean;
  max_overseas_in_xi: number;
  max_overseas_in_squad: number;
  teams: Array<{
    auction_team_id: number;
    code: string;
    name: string;
    primary_color: string;
    is_ai: boolean;
    ai_personality: string;
    participant_id: number | null;
    is_confirmed?: boolean;
    squad: LineupPlayerItem[];
    lineup: {
      player_ids?: number[];
      batting_order?: number[];
      captain_id?: number;
      vice_captain_id?: number;
      wicketkeeper_id?: number;
      primary_bowlers?: number[];
      secondary_bowlers?: number[];
      strategy?: string;
      is_auto?: boolean;
      confirmed?: boolean;
      overseas_count?: number;
    };
  }>;
}

export interface TournamentSimulationPayload {
  is_simulated: boolean;
  disclaimer: string;
  seed: string;
  scenario_mode?: string;
  simulations_count: number;
  season_year: number;
  projected_champion: string | null;
  projected_runner_up: string | null;
  featured_standings: Array<{
    pos: number;
    code: string;
    name: string;
    primary_color: string;
    played: number;
    won: number;
    lost: number;
    points: number;
    nrr: number;
    playoffs: boolean;
  }>;
  playoffs: Array<any>;
  sample_league_scorecards: Array<any>;
  featured_awards?: Record<string, any>;
  featured_headlines?: string[];
  featured_scenario_events?: Array<{ kind: string; team_code: string; player?: string; duration?: number; message: string }>;
  runs?: Array<{
    run_id: number;
    seed: string;
    scenario_mode?: string;
    champion_code: string | null;
    runner_up_code: string | null;
    standings: Array<any>;
    playoffs: Array<any>;
    sample_league_scorecards: Array<any>;
    awards: Record<string, any>;
    team_narratives: Record<string, string>;
    headlines?: string[];
    scenario_events?: Array<{ kind: string; team_code: string; player?: string; duration?: number; message: string }>;
    player_performances: Array<any>;
  }>;
  probabilities: Array<{
    code: string;
    name: string;
    primary_color: string;
    is_ai: boolean;
    is_auto_xi: boolean;
    xi_overall_rating: number;
    auto_xi_rating: number;
    xi_delta_vs_auto: number;
    titles?: number;
    win_probability: number;
    playoff_probability: number;
    expected_position: number;
    avg_points: number;
    expected_wins: number;
    expected_losses: number;
    avg_nrr?: number;
    best_finish: number;
    worst_finish: number;
    consistency_spread: number;
  }>;
  player_realities?: {
    most_frequent_mvp: Array<{ name: string; count: number }>;
    most_frequent_breakout: Array<{ name: string; count: number }>;
    largest_variation: Array<{ name: string; min_pts: number; max_pts: number; spread: number }>;
  };
  most_consistent_franchise: string | null;
  biggest_surprise_franchise: string | null;
  lineup_impact: {
    best_performing_lineup: string | null;
    most_effective_batting: string | null;
    most_effective_bowling: string | null;
    manual_vs_auto: Array<{
      code: string;
      is_auto_xi: boolean;
      submitted_xi_rating: number;
      auto_xi_rating: number;
      delta: number;
    }>;
  };
  actual_historical_standings?: any;
}

export type AppScreen =
  | "landing"
  | "seasons"
  | "lobby_browser"
  | "lobby"
  | "retentions"
  | "auction"
  | "squad"
  | "lineup"
  | "results"
  | "history";
