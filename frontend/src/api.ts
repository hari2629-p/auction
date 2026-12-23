import type {
  AuctionResultsPayload,
  HistoryEntry,
  LotBoardItem,
  RoomLineupsResponse,
  RoomState,
  RoomSummary,
  SeasonDetail,
  SeasonSummary,
  TournamentSimulationPayload,
} from "./types";

const api_base = "";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const fullUrl = url.startsWith("http") ? url : `${api_base}${url}`;
  const res = await fetch(fullUrl, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      // ignore json parse failure
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getSeasons: () => req<SeasonSummary[]>(`${api_base}/api/seasons`),
  getSeasonsCoverage: () => req<Array<{
    year: number;
    name: string;
    data_status: string;
    pool_size: number;
    retained_count: number;
    sold_count: number;
    unsold_count: number;
    replacement_count: number;
    season_stats_count: number;
    duplicate_identities?: number;
    completeness_pct: number;
  }>>(`${api_base}/api/seasons/coverage`),
  getDataQuality: () => req<any>(`${api_base}/api/seasons/data-quality`),
  runEnrichment: (scope: "all" | "season" | "player", target_key?: string, max_wiki_fetches = 30) =>
    req<any>(`${api_base}/api/seasons/data-quality/enrich`, {
      method: "POST",
      body: JSON.stringify({ scope, target_key, max_wiki_fetches }),
    }),
  resolveStatConflict: (statId: number, action: "approve" | "reject") =>
    req<any>(`${api_base}/api/seasons/data-quality/conflicts/${statId}/resolve`, {
      method: "POST",
      body: JSON.stringify({ action }),
    }),
  getSeasonDetail: (year: number) => req<SeasonDetail>(`${api_base}/api/seasons/${year}`),
  getRooms: () => req<RoomSummary[]>(`${api_base}/api/rooms`),
  createRoom: (payload: {
    season_year: number;
    room_name: string;
    host_name: string;
    ai_difficulty: string;
    hammer_mode?: string;
    bid_timer_seconds: number;
    enable_retentions: boolean;
    enable_rtm: boolean;
    purse_mode: string;
    host_role?: string;
  }) =>
    req<{ session_token: string; participant_id: number; room: RoomState }>("/api/rooms", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  joinRoom: (code: string, payload: { display_name: string; session_token?: string | null; role?: string }) =>
    req<{ session_token: string; participant_id: number; reconnected: boolean; room: RoomState }>(
      `/api/rooms/${encodeURIComponent(code)}/join`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  getRoom: (code: string) => req<RoomState>(`/api/rooms/${encodeURIComponent(code)}`),
  selectTeam: (code: string, session_token: string, auction_team_id: number) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/select-team`, {
      method: "POST",
      body: JSON.stringify({ session_token, auction_team_id }),
    }),
  setReady: (code: string, session_token: string, is_ready: boolean) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/ready`, {
      method: "POST",
      body: JSON.stringify({ session_token, is_ready }),
    }),
  updateConfig: (
    code: string,
    payload: {
      session_token: string;
      ai_difficulty?: string;
      hammer_mode?: string;
      bid_timer_seconds?: number;
      enable_retentions?: boolean;
      enable_rtm?: boolean;
      purse_mode?: string;
    }
  ) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/config`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  startAuction: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/start`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  placeBid: (code: string, session_token: string, amount?: number) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/bid`, {
      method: "POST",
      body: JSON.stringify({ session_token, amount }),
    }),
  skipPlayer: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/skip`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  toggleAutoSkip: (code: string, session_token: string, auto_skip: boolean) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/auto-skip`, {
      method: "POST",
      body: JSON.stringify({ session_token, auto_skip }),
    }),
  rtmDecision: (code: string, session_token: string, exercise: boolean) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/rtm`, {
      method: "POST",
      body: JSON.stringify({ session_token, exercise }),
    }),
  rtmCounter: (code: string, session_token: string, raise_amount: number | null) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/rtm-counter`, {
      method: "POST",
      body: JSON.stringify({ session_token, raise_amount }),
    }),
  pauseAuction: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/pause`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  resumeAuction: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/resume`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  closeLot: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/close-lot`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  finishNow: (code: string, session_token: string, force = false) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/finish-now`, {
      method: "POST",
      body: JSON.stringify({ session_token, force }),
    }),
  getResults: (code: string, weights?: { performance: number; balance: number; depth: number }) => {
    const qs = weights
      ? `?w_perf=${weights.performance}&w_bal=${weights.balance}&w_dep=${weights.depth}`
      : "";
    return req<AuctionResultsPayload>(`/api/rooms/${encodeURIComponent(code)}/results${qs}`);
  },
  getRoomLots: (code: string) => req<LotBoardItem[]>(`/api/rooms/${encodeURIComponent(code)}/lots`),
  getHistory: () => req<HistoryEntry[]>("/api/history"),
  initiateSkipEntireAuction: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/skip-auction/initiate`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  voteSkipEntireAuction: (code: string, session_token: string, agree: boolean) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/skip-auction/vote`, {
      method: "POST",
      body: JSON.stringify({ session_token, agree }),
    }),
  getLineups: (code: string) => req<RoomLineupsResponse>(`/api/rooms/${encodeURIComponent(code)}/lineups`),
  autoLineup: (code: string, session_token: string, auction_team_id: number, strategy?: string) =>
    req<{ lineup: any; room_lineups: RoomLineupsResponse }>(
      `/api/rooms/${encodeURIComponent(code)}/lineups/auto`,
      { method: "POST", body: JSON.stringify({ session_token, auction_team_id, strategy }) }
    ),
  submitLineup: (
    code: string,
    payload: {
      session_token: string;
      auction_team_id: number;
      player_ids: number[];
      captain_id: number;
      vice_captain_id: number;
      wicketkeeper_id?: number;
      primary_bowlers?: number[];
      secondary_bowlers?: number[];
    }
  ) =>
    req<{ lineup: any; room_lineups: RoomLineupsResponse }>(
      `/api/rooms/${encodeURIComponent(code)}/lineups/submit`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  simulateTournament: (code: string, num_simulations = 30, seed?: string, scenario_mode = "dynamic") =>
    req<TournamentSimulationPayload>(
      `/api/rooms/${encodeURIComponent(code)}/simulate-tournament`,
      { method: "POST", body: JSON.stringify({ num_simulations, seed, scenario_mode }) }
    ),
  submitPrediction: (
    code: string,
    payload: {
      session_token: string;
      season_player_id: number;
      predicted_price?: number | null;
      predicted_team_id?: number | null;
      predicted_outcome: "sold" | "unsold";
      predicted_rtm: boolean;
    }
  ) =>
    req<{ message: string; prediction: unknown }>(`/api/rooms/${encodeURIComponent(code)}/predictions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getPlayerProfile: (playerId: number, seasonYear?: number) =>
    req<{
      player: {
        id: number;
        slug: string;
        full_name: string;
        nationality: string;
        is_overseas: boolean;
        primary_role: string;
        sub_role: string | null;
        batting_style: string | null;
        bowling_style: string | null;
        date_of_birth?: string | null;
        enrichment_status?: string;
        source_ids?: Record<string, string>;
        photo_url: string | null;
        aliases: string[];
      };
      ratings?: {
        evaluation_season_year: number;
        career_up_to_season?: {
          career_rating: number | null;
          prior_seasons_count: number;
          prior_matches: number;
          confidence_pct: number;
          status: string;
          note: string;
        };
        selected_season?: {
          season_rating?: number | null;
          rating_status?: string;
          confidence_pct?: number;
          explanation?: string;
        } | null;
      };
      stats_by_format: Record<
        string,
        Array<{
          id: number;
          format: string;
          competition: string;
          season_range: string | null;
          matches: number | null;
          innings: number | null;
          runs: number | null;
          batting_average: number | null;
          strike_rate: number | null;
          highest_score: string | null;
          hundreds: number | null;
          fifties: number | null;
          overs: number | null;
          wickets: number | null;
          economy: number | null;
          bowling_average: number | null;
          bowling_strike_rate: number | null;
          best_bowling: string | null;
          catches: number | null;
          stumpings: number | null;
          source_org: string;
          source_url: string | null;
          last_updated: string | null;
          verification_status: string;
          discrepancy_note: string | null;
        }>
      >;
    }>(`/api/seasons/players/${playerId}/profile${seasonYear ? `?season_year=${seasonYear}` : ""}`),
  getHiddenGems: (code: string, token = "") =>
    req<{
      gems: Array<{
        season_player_id: number;
        player_id: number;
        full_name: string;
        primary_role: string;
        is_overseas: boolean;
        estimated_value: number;
        auction_price: number;
        value_difference: number;
        rating: number;
        confidence_pct: number;
        fills_gaps: string[];
        gem_score: number;
        reason: string;
      }>;
    }>(`/api/rooms/${encodeURIComponent(code)}/hidden-gems?token=${encodeURIComponent(token)}`),
  startAccelerated: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/accelerated/start`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  submitAcceleratedRequirements: (code: string, session_token: string, requirements: Record<string, number>) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/accelerated/requirements`, {
      method: "POST",
      body: JSON.stringify({ session_token, requirements }),
    }),
  launchAcceleratedRound: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/accelerated/launch`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  endAcceleratedRound: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/accelerated/end`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  assignRole: (code: string, session_token: string, target_participant_id: number, role: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/role`, {
      method: "POST",
      body: JSON.stringify({ session_token, target_participant_id, role }),
    }),
  getPreAuction: (code: string, token = "") =>
    req<any>(`/api/rooms/${encodeURIComponent(code)}/pre-auction?token=${encodeURIComponent(token)}`),
  setPreAuctionMode: (code: string, session_token: string, mode: "authentic_historical" | "custom") =>
    req<{ message: string; room: RoomState }>(`/api/rooms/${encodeURIComponent(code)}/pre-auction/mode`, {
      method: "POST",
      body: JSON.stringify({ session_token, mode }),
    }),
  updateCustomRetentions: (code: string, session_token: string, season_player_ids: number[]) =>
    req<{ message: string; overview: any }>(`/api/rooms/${encodeURIComponent(code)}/pre-auction/retentions`, {
      method: "POST",
      body: JSON.stringify({ session_token, season_player_ids }),
    }),
  updateRtmShortlist: (code: string, session_token: string, shortlist: Array<{ season_player_id: number; priority: string; notes?: string }>) =>
    req<{ message: string; overview: any }>(`/api/rooms/${encodeURIComponent(code)}/pre-auction/rtm-shortlist`, {
      method: "POST",
      body: JSON.stringify({ session_token, shortlist }),
    }),
  confirmPreAuction: (code: string, session_token: string) =>
    req<{ message: string; overview: any }>(`/api/rooms/${encodeURIComponent(code)}/pre-auction/confirm`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
};

export function roomWsUrl(roomCode: string, sessionToken: string): string {
  const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${proto}//${window.location.host}/ws/rooms/${encodeURIComponent(roomCode)}?token=${encodeURIComponent(
    sessionToken
  )}`;
}

// Local session persistence for seamless reconnection
const STORAGE_KEY = "ipl_auction_sessions_v1";

export interface SavedSession {
  roomCode: string;
  sessionToken: string;
  participantId: number;
  displayName: string;
}

export function saveSession(session: SavedSession): void {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const map: Record<string, SavedSession> = raw ? JSON.parse(raw) : {};
    map[session.roomCode.toUpperCase()] = session;
    localStorage.setItem(STORAGE_KEY, JSON.stringify(map));
  } catch {
    // ignore storage quota errors
  }
}

export function loadSession(roomCode: string): SavedSession | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const map: Record<string, SavedSession> = JSON.parse(raw);
    return map[roomCode.toUpperCase()] || null;
  } catch {
    return null;
  }
}
