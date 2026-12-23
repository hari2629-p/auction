import React, { useState } from "react";
import { BookOpen, Bot, Check, Copy, Crown, FastForward, Play, Shield, UserCheck, Users, Eye } from "lucide-react";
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
  const isController = Boolean(
    me?.role === "auctioneer" || (isHost && !room.auctioneer_participant_id)
  );
  const myRole = me?.role || "franchise_owner";
  const humanCount = room.participants.filter((p) => (p.role || "franchise_owner") === "franchise_owner").length;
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

          {room.status === "lobby" && !isController && me && myRole === "franchise_owner" && (
            <button
              disabled={busy}
              onClick={() => runAction(() => api.setReady(room.room_code, sessionToken, !me.is_ready))}
              className={me.is_ready ? "secondary-btn" : "gold-btn"}
            >
              {me.is_ready ? "Ready ✓ (Cancel)" : "Mark Ready"}
            </button>
          )}

          {room.status === "lobby" && isController && (
            <>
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
              <button
                disabled={busy || Boolean(room.auction.skip_auction_vote?.active)}
                onClick={() =>
                  runAction(
                    () => api.initiateSkipEntireAuction(room.room_code, sessionToken),
                    () => {
                      if (room.participants.length <= 1) onNavigate("results");
                    }
                  )
                }
                className="secondary-btn flex items-center gap-1.5 text-xs border-indigo-500/40 text-indigo-300"
                title="Initiate unanimous vote to let AI complete all squads"
              >
                <FastForward className="w-3.5 h-3.5" /> Skip Entire Auction
              </button>
            </>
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

      {/* Unanimous Skip Entire Auction Modal */}
      {room.auction.skip_auction_vote?.active && (
        <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-md flex items-center justify-center p-4">
          <div className="broadcast-panel max-w-lg w-full p-6 md:p-8 space-y-5 border-2 border-indigo-400/70 shadow-2xl shadow-indigo-500/20">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-indigo-300">
                <FastForward className="w-4 h-4" /> Unanimous Confirmation Required
              </div>
              <h2 className="font-display font-extrabold text-3xl text-white">
                Skip Entire Remaining Auction?
              </h2>
              <p className="text-xs text-slate-300 leading-relaxed">
                The host initiated automatic AI squad completion. If <strong>every connected human participant</strong> agrees,
                AI will complete all franchises&apos; squads under IPL {room.season.year} rules. Disconnected participants cannot approve.
              </p>
            </div>
            <div className="grid sm:grid-cols-2 gap-2 text-xs">
              {room.participants.map((p) => {
                const v = room.auction.skip_auction_vote?.votes?.[String(p.id)];
                return (
                  <div
                    key={p.id}
                    className={`px-3 py-2 rounded-lg border flex items-center justify-between ${
                      v === "agree"
                        ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-200"
                        : v === "reject"
                        ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                        : "bg-slate-900 border-slate-700 text-slate-200"
                    }`}
                  >
                    <span className="font-semibold">{p.display_name}</span>
                    <span className="font-mono text-[10px] uppercase">{v ? v : p.is_connected ? "Pending" : "Disconnected"}</span>
                  </div>
                );
              })}
            </div>
            <div className="flex flex-wrap items-center justify-end gap-3 pt-2 border-t border-slate-800">
              {me && !room.auction.skip_auction_vote?.votes?.[String(me.id)] ? (
                <>
                  <button
                    disabled={busy}
                    onClick={() => runAction(() => api.voteSkipEntireAuction(room.room_code, sessionToken, false))}
                    className="secondary-btn text-xs px-4 py-2.5 border-rose-500/50 text-rose-200"
                  >
                    Reject &amp; Cancel
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => runAction(() => api.voteSkipEntireAuction(room.room_code, sessionToken, true))}
                    className="gold-btn text-xs px-5 py-2.5"
                  >
                    Agree &amp; Skip Entire Auction
                  </button>
                </>
              ) : (
                <div className="text-xs text-slate-400">Your vote is recorded. Waiting for remaining connected participants…</div>
              )}
            </div>
          </div>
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
                  disabled={room.status !== "lobby" || takenByOther || busy || myRole !== "franchise_owner"}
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
                  className="flex flex-wrap items-center justify-between gap-2 bg-slate-900/75 border border-slate-800 rounded-lg px-3 py-2 text-xs"
                >
                  <div className="flex items-center gap-2">
                    <span className={`w-2 h-2 rounded-full ${p.is_connected ? "bg-emerald-400" : "bg-rose-400"}`} />
                    <span className="text-white font-medium">{p.display_name}</span>
                    {p.is_host && <Crown className="w-3.5 h-3.5 text-amber-400" />}
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase ${
                        p.role === "auctioneer"
                          ? "bg-purple-500/20 text-purple-300 border border-purple-500/40"
                          : p.role === "spectator"
                          ? "bg-slate-800 text-slate-400"
                          : "bg-sky-500/15 text-sky-300"
                      }`}
                    >
                      {(p.role || "franchise_owner").replace("_", " ")}
                    </span>
                    {p.selected_team_code && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-800 text-amber-300 font-bold text-[10px]">
                        {p.selected_team_code}
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    {isHost && room.status === "lobby" && (
                      <select
                        value={p.role || "franchise_owner"}
                        onChange={(e) =>
                          runAction(() => api.assignRole(room.room_code, sessionToken, p.id, e.target.value))
                        }
                        className="bg-slate-950 border border-slate-700 rounded px-1.5 py-0.5 text-[10px] text-slate-200"
                        title="Assign participant role"
                      >
                        <option value="franchise_owner">Franchise Owner</option>
                        <option value="auctioneer">Auctioneer</option>
                        <option value="spectator">Spectator</option>
                      </select>
                    )}
                    <span className={p.is_ready ? "text-emerald-400 font-semibold" : "text-slate-500"}>
                      {p.is_ready ? "Ready" : "Waiting"}
                    </span>
                  </div>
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

      {/* Auction Manual / How This Auction Works */}
      <div className="broadcast-panel p-6 space-y-5">
        <div className="flex items-center gap-2 text-amber-400 font-display font-bold text-2xl">
          <BookOpen className="w-5 h-5" /> Auction Manual — IPL {room.season.year}
        </div>
        <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-2">
            <div className="font-semibold text-amber-300 uppercase tracking-wider text-[11px]">1. Auction Basics</div>
            <ul className="space-y-1 text-slate-300 list-disc pl-4">
              <li>Players enter in historical sets; each lot opens at its verified base price.</li>
              <li>Bids follow season increment tiers and reset the {room.settings.bid_timer_seconds}s countdown.</li>
              <li>If nobody bids (or all humans skip and no AI bids), the player goes UNSOLD and returns in Round 2.</li>
              <li>Use <strong>Skip Player</strong> to pass on a lot without blocking other human or AI bidders.</li>
            </ul>
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-2">
            <div className="font-semibold text-sky-300 uppercase tracking-wider text-[11px]">2. Season Rules (IPL {room.season.year})</div>
            <ul className="space-y-1 text-slate-300 list-disc pl-4">
              <li>Initial Purse: <strong className="text-white">{formatMoney(room.rules.total_purse, room.rules.currency)}</strong></li>
              <li>Squad Size: <strong className="text-white">{room.settings.effective_min_squad}–{room.settings.effective_max_squad}</strong> players</li>
              <li>Overseas Squad Cap: <strong className="text-white">{room.rules.max_overseas_in_squad}</strong> · XI Limit: <strong className="text-white">{room.rules.max_overseas_in_xi}</strong></li>
              <li>Retentions: <strong className="text-white">{room.settings.enable_retentions ? "Enabled" : "Disabled"}</strong></li>
              <li>RTM: <strong className="text-white">{room.rules.rtm_enabled && room.settings.enable_rtm ? (room.rules.rtm_final_counter_bid_allowed ? "Enabled (with Final Counter-Bid)" : "Classic RTM") : "Disabled"}</strong></li>
            </ul>
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-2">
            <div className="font-semibold text-emerald-300 uppercase tracking-wider text-[11px]">3. Player Pool Info</div>
            {room.pool_summary ? (
              <ul className="space-y-1 text-slate-300 list-disc pl-4">
                <li>Total Eligible: <strong className="text-white">{room.pool_summary.total_players}</strong> ({room.pool_summary.domestic_players} Domestic / {room.pool_summary.overseas_players} Overseas)</li>
                <li>BAT: <strong>{room.pool_summary.roles.BAT || 0}</strong> · BOWL: <strong>{room.pool_summary.roles.BOWL || 0}</strong> · AR: <strong>{room.pool_summary.roles.AR || 0}</strong> · WK: <strong>{room.pool_summary.roles.WK || 0}</strong></li>
                <li>Auction Sets: <strong className="text-white">{room.pool_summary.sets.length}</strong> categories (randomized within each set per room)</li>
              </ul>
            ) : (
              <p className="text-slate-400">Pool summary loads with room state.</p>
            )}
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-4 space-y-2">
            <div className="font-semibold text-purple-300 uppercase tracking-wider text-[11px]">4. Strategy Guide</div>
            <ul className="space-y-1 text-slate-300 list-disc pl-4">
              <li>Keep enough purse reserved for your remaining minimum {room.settings.effective_min_squad} slots.</li>
              <li>Track overseas slots ({room.rules.max_overseas_in_squad} squad / {room.rules.max_overseas_in_xi} XI) before bidding on foreign stars.</li>
              <li>Balance openers, middle-order, finishers, WK, spin, powerplay, and death bowlers.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
