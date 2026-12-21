import type {
  AuctionResultsPayload,
  HistoryEntry,
  LotBoardItem,
  RoomState,
  RoomSummary,
  SeasonDetail,
  SeasonSummary,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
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
  getSeasons: () => req<SeasonSummary[]>("/api/seasons"),
  getSeasonDetail: (year: number) => req<SeasonDetail>(`/api/seasons/${year}`),
  getRooms: () => req<RoomSummary[]>("/api/rooms"),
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
  }) =>
    req<{ session_token: string; participant_id: number; room: RoomState }>("/api/rooms", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  joinRoom: (code: string, payload: { display_name: string; session_token?: string | null }) =>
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
  finishNow: (code: string, session_token: string) =>
    req<RoomState>(`/api/rooms/${encodeURIComponent(code)}/finish-now`, {
      method: "POST",
      body: JSON.stringify({ session_token }),
    }),
  getResults: (code: string, weights?: { performance: number; balance: number; depth: number }) => {
    const qs = weights
      ? `?w_perf=${weights.performance}&w_bal=${weights.balance}&w_dep=${weights.depth}`
      : "";
    return req<AuctionResultsPayload>(`/api/rooms/${encodeURIComponent(code)}/results${qs}`);
  },
  getRoomLots: (code: string) => req<LotBoardItem[]>(`/api/rooms/${encodeURIComponent(code)}/lots`),
  getHistory: () => req<HistoryEntry[]>("/api/history"),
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
