import React, { useState } from "react";
import { Bot, Check, Copy, Crown, Play, Shield, UserCheck, Users, Eye } from "lucide-react";
import { api } from "../api";
import { formatMoney } from "../lib/format";
import type { AppScreen, RoomState } from "../types";

interface LobbyRoomPageProps {
  room: RoomState;
  sessionToken: string;
  participantId: number;
  onRoomUpdated: (room: RoomState) => void;
  onNavigate: (s: AppScreen) => void;
}

export const LobbyRoomPage: React.FC<LobbyRoomPageProps> = ({
  room,
  sessionToken,
  participantId,
  onRoomUpdated,
  onNavigate,
}) => {
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const me = room.participants.find((p) => p.id === participantId);
  const isHost = Boolean(me?.is_host);
  const humanCount = room.participants.length;
  const aiTeamCount = room.teams.filter((t) => t.is_ai).length;

  const copyCode = async () => {
    await navigator.clipboard.writeText(room.room_code).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const runAction = async (fn: () => Promise<RoomState>, after?: () => void) => {
    setError("");
    setBusy(true);
    try {
      const next = await fn();
      onRoomUpdated(next);
      after?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      {/* Header */}
      <div className="broadcast-panel p-5 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 text-xs text-amber-400 font-semibold uppercase tracking-widest">
            <span>IPL {room.season.year} Lobby</span>
            <span>•</span>
            <span>{room.teams.length} Participating Franchises</span>
          </div>
          <h1 className="font-display font-extrabold text-3xl text-white">{room.name}</h1>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <button
            onClick={copyCode}
            className="flex items-center gap-2 bg-slate-900 border border-amber-400/40 rounded-lg px-4 py-2 hover:bg-slate-800 transition-colors"
          >
            <span className="text-[11px] uppercase text-slate-400">Room Code</span>
            <span className="font-mono font-bold text-lg text-amber-300 tracking-widest">{room.room_code}</span>
            {copied ? <Check className="w-4 h-4 text-emerald-400" /> : <Copy className="w-4 h-4 text-slate-400" />}
          </button>

          <button onClick={() => onNavigate("retentions")} className="secondary-btn flex items-center gap-1.5 text-xs">
            <Eye className="w-3.5 h-3.5" /> Retentions
          </button>

          {room.status === "lobby" && !isHost && me && (
            <button
              disabled={busy}
              onClick={() => runAction(() => api.setReady(room.room_code, sessionToken, !me.is_ready))}
              className={me.is_ready ? "secondary-btn" : "gold-btn"}
            >
              {me.is_ready ? "Ready ✓ (Cancel)" : "Mark Ready"}
            </button>
          )}

          {room.status === "lobby" && isHost && (
            <button
              disabled={busy}
              onClick={() =>
                runAction(
                  () => api.startAuction(room.room_code, sessionToken),
                  () => onNavigate("auction")
                )
              }
              className="gold-btn flex items-center gap-2 px-6"
            >
              <Play className="w-4 h-4 fill-current" /> Start Auction
            </button>
          )}

          {room.status !== "lobby" && (
            <button onClick={() => onNavigate("auction")} className="gold-btn flex items-center gap-2">
              Enter Live Auction
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/15 border border-rose-500/40 text-rose-200 px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Franchise Picker (left 8 cols) */}
        <div className="lg:col-span-8 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-2">
              <Shield className="w-4 h-4 text-amber-400" />
              Select Your Franchise ({room.teams.length - aiTeamCount} Human · {aiTeamCount} AI Auto-Fill)
            </h2>
            <span className="text-xs text-slate-400">
              {room.settings.purse_mode === "historical" ? "Exact Historical Purse" : "Scaled MVP Purse"}
            </span>
          </div>

          <div className="grid sm:grid-cols-2 gap-3">
            {room.teams.map((t) => {
              const mine = t.participant_id === participantId;
              const takenByOther = t.participant_id !== null && !mine;
              return (
                <button
                  key={t.id}
                  disabled={room.status !== "lobby" || takenByOther || busy}
                  onClick={() => runAction(() => api.selectTeam(room.room_code, sessionToken, t.id))}
                  className={`text-left p-4 rounded-xl border transition-all relative overflow-hidden ${
                    mine
                      ? "bg-amber-400/10 border-amber-400 ring-1 ring-amber-400/40"
                      : takenByOther
                      ? "bg-slate-900/60 border-slate-800 opacity-75 cursor-not-allowed"
                      : "bg-[#0c1322] border-slate-800 hover:border-slate-600"
                  }`}
                >
                  <div
                    className="absolute left-0 top-0 bottom-0 w-1.5"
                    style={{ backgroundColor: t.primary_color }}
                  />
                  <div className="pl-2 flex items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-display font-extrabold text-xl text-white">{t.code}</span>
                        <span className="text-xs text-slate-300">{t.name}</span>
                      </div>
                      <div className="mt-1.5 flex items-center gap-2 text-xs">
                        {t.is_ai ? (
                          <span className="inline-flex items-center gap-1 text-slate-400">
                            <Bot className="w-3.5 h-3.5 text-indigo-400" />
                            AI • {t.ai_personality_label}
                          </span>
                        ) : (
                          <span className={`inline-flex items-center gap-1 font-semibold ${mine ? "text-amber-300" : "text-emerald-400"}`}>
                            <UserCheck className="w-3.5 h-3.5" />
                            {t.owner_name} {mine ? "(You)" : ""}
                          </span>
                        )}
                      </div>
                    </div>

                    <div className="text-right shrink-0">
                      <div className="font-display-num text-lg font-bold text-amber-300">
                        {formatMoney(t.remaining_purse, room.rules.currency)}
                      </div>
                      {room.settings.enable_rtm && room.rules.rtm_enabled && (
                        <div className="text-[10px] text-amber-400/90 font-semibold uppercase">
                          RTM × {t.rtm_cards_remaining}
                        </div>
                      )}
                    </div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Right: Participants + Host Config */}
        <div className="lg:col-span-4 space-y-5">
          <div className="broadcast-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-1.5">
                <Users className="w-4 h-4 text-amber-400" /> Participants ({humanCount}/8)
              </span>
              <span className="text-[11px] text-emerald-400 font-medium">Real-time synced</span>
            </div>
            <div className="space-y-2">
              {room.participants.map((p) => (
                <div
                  key={p.id}
                  className="flex items-center justify-between bg-slate-900/75 border border-slate-800 rounded-lg px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className={`w-2 h-2 rounded-full ${p.is_connected ? "bg-emerald-400" : "bg-rose-400"}`} />
                    <span className="text-white font-medium">{p.display_name}</span>
                    {p.is_host && <Crown className="w-3.5 h-3.5 text-amber-400" />}
                    {p.selected_team_code && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-amber-300 font-bold text-[10px]">
                        {p.selected_team_code}
                      </span>
                    )}
                  </div>
                  <span className={p.is_ready ? "text-emerald-400 font-semibold" : "text-slate-500"}>
                    {p.is_ready ? "Ready" : "Waiting"}
                  </span>
                </div>
              ))}
            </div>
            <p className="text-[11px] text-slate-400 leading-relaxed">
              Share room code <strong className="font-mono text-amber-300">{room.room_code}</strong> with up to 7 friends.
              Any franchise left unclaimed is automatically controlled by AI.
            </p>
          </div>

          <div className="broadcast-card p-5 space-y-4">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300">
              Auction Settings {isHost ? "(Host)" : "(Read-only)"}
            </div>
            <div className="space-y-3 text-xs">
              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">AI Difficulty</span>
                <select
                  disabled={!isHost || room.status !== "lobby"}
                  value={room.settings.ai_difficulty}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, { session_token: sessionToken, ai_difficulty: e.target.value })
                    )
                  }
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-white"
                >
                  <option value="easy">Easy</option>
                  <option value="medium">Medium</option>
                  <option value="hard">Hard</option>
                </select>
              </label>

              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">Auctioneer Hammer</span>
                <select
                  disabled={!isHost || room.status !== "lobby"}
                  value={room.settings.hammer_mode || "auto"}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, { session_token: sessionToken, hammer_mode: e.target.value })
                    )
                  }
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-white"
                >
                  <option value="auto">Bot Auto-Close</option>
                  <option value="manual">Manual Hammer</option>
                </select>
              </label>

              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">Timer (sec)</span>
                <select
                  disabled={!isHost || room.status !== "lobby"}
                  value={room.settings.bid_timer_seconds}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, {
                        session_token: sessionToken,
                        bid_timer_seconds: Number(e.target.value),
                      })
                    )
                  }
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-white"
                >
                  {[8, 10, 12, 15, 20].map((v) => (
                    <option key={v} value={v}>
                      {v}s
                    </option>
                  ))}
                </select>
              </label>

              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">Purse Mode</span>
                <select
                  disabled={!isHost || room.status !== "lobby"}
                  value={room.settings.purse_mode}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, { session_token: sessionToken, purse_mode: e.target.value })
                    )
                  }
                  className="bg-slate-900 border border-slate-700 rounded px-2.5 py-1.5 text-white"
                >
                  <option value="historical">Exact Historical</option>
                  <option value="scaled">Scaled MVP Pool</option>
                </select>
              </label>

              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">Pre-Auction Retentions</span>
                <input
                  type="checkbox"
                  disabled={!isHost || room.status !== "lobby"}
                  checked={room.settings.enable_retentions}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, {
                        session_token: sessionToken,
                        enable_retentions: e.target.checked,
                      })
                    )
                  }
                  className="accent-amber-400"
                />
              </label>

              <label className="flex items-center justify-between gap-2">
                <span className="text-slate-300">RTM Cards</span>
                <input
                  type="checkbox"
                  disabled={!isHost || room.status !== "lobby" || !room.rules.rtm_enabled}
                  checked={room.settings.enable_rtm && room.rules.rtm_enabled}
                  onChange={(e) =>
                    runAction(() =>
                      api.updateConfig(room.room_code, {
                        session_token: sessionToken,
                        enable_rtm: e.target.checked,
                      })
                    )
                  }
                  className="accent-amber-400"
                />
              </label>
            </div>
            <div className="pt-2 border-t border-slate-800 text-[11px] text-slate-400 leading-relaxed">
              {room.rules.special_notes}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
