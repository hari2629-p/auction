import React, { useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, Lock, Shield, Sparkles, Star, Target } from "lucide-react";
import { api } from "../api";
import { formatMoney, roleBadgeClass } from "../lib/format";
import type { AppScreen, RoomState } from "../types";

interface RetentionsPageProps {
  room: RoomState;
  sessionToken: string;
  participantId: number;
  onRoomUpdated: (room: RoomState) => void;
  onNavigate: (s: AppScreen) => void;
}

export const RetentionsPage: React.FC<RetentionsPageProps> = ({
  room,
  sessionToken,
  participantId,
  onRoomUpdated,
  onNavigate,
}) => {
  const [overview, setOverview] = useState<any | null>(null);
  const [tab, setTab] = useState<"franchise" | "marquee" | "auctioneer">("franchise");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const me = room.participants.find((p) => p.id === participantId);
  const isController = Boolean(
    me?.role === "auctioneer" || (me?.is_host && !room.auctioneer_participant_id)
  );
  const myTeam = room.teams.find((t) => t.participant_id === participantId);

  const loadOverview = () => {
    api
      .getPreAuction(room.room_code, sessionToken)
      .then(setOverview)
      .catch((e) => setErr(e instanceof Error ? e.message : "Failed to load pre-auction data"));
  };

  useEffect(() => {
    loadOverview();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [room.room_code, room.settings.pre_auction_mode, room.status]);

  const handleModeSwitch = async (mode: "authentic_historical" | "custom") => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await api.setPreAuctionMode(room.room_code, sessionToken, mode);
      onRoomUpdated(res.room);
      setMsg(res.message);
      loadOverview();
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to switch mode");
    } finally {
      setBusy(false);
    }
  };

  const myOverviewTeam = overview?.teams?.find((t: any) => t.auction_team_id === myTeam?.id);
  const selectedRetIds: number[] = (myOverviewTeam?.retentions || [])
    .map((r: any) => r.season_player_id)
    .filter(Boolean);

  const handleToggleRetention = async (spId: number) => {
    if (!myOverviewTeam) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    const nextIds = selectedRetIds.includes(spId)
      ? selectedRetIds.filter((id) => id !== spId)
      : [...selectedRetIds, spId];
    try {
      const res = await api.updateCustomRetentions(room.room_code, sessionToken, nextIds);
      setOverview(res.overview);
      setMsg(res.message);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update retentions");
    } finally {
      setBusy(false);
    }
  };

  const handleToggleRtmShortlist = async (spId: number, priority = "high") => {
    if (!myOverviewTeam) return;
    setBusy(true);
    setErr(null);
    setMsg(null);
    const current: any[] = myOverviewTeam.rtm_shortlist || [];
    const exists = current.some((x) => x.season_player_id === spId);
    const next = exists
      ? current.filter((x) => x.season_player_id !== spId)
      : [...current, { season_player_id: spId, priority }];
    try {
      const res = await api.updateRtmShortlist(room.room_code, sessionToken, next);
      setOverview(res.overview);
      setMsg(res.message);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to update RTM shortlist");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirm = async () => {
    setBusy(true);
    setErr(null);
    setMsg(null);
    try {
      const res = await api.confirmPreAuction(room.room_code, sessionToken);
      setOverview(res.overview);
      setMsg(res.message);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Failed to confirm setup");
    } finally {
      setBusy(false);
    }
  };

  const policy = overview?.policy;
  const mode = overview?.pre_auction_mode || room.settings.pre_auction_mode || "authentic_historical";
  const isLocked = Boolean(overview?.is_locked || room.status !== "lobby");

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="font-display font-extrabold text-4xl text-white">
            IPL {room.season.year} <span className="text-amber-400">PRE-AUCTION MANAGEMENT</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Choose between Authentic Historical Setup or Custom Franchise Management (retentions, RTM shortlist &amp; marquee valuation).
          </p>
        </div>
        <button
          onClick={() => onNavigate(room.status === "lobby" ? "lobby" : "auction")}
          className="secondary-btn flex items-center gap-2 text-xs"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to {room.status === "lobby" ? "Lobby" : "Auction"}
        </button>
      </div>

      {/* Mode Switcher (Section 18) */}
      <div className="broadcast-panel p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
            Pre-Auction Setup Mode {isLocked && <span className="ml-2 inline-flex items-center gap-1 text-slate-300"><Lock className="w-3 h-3" /> Locked</span>}
          </div>
          {policy && (
            <div className="text-[11px] text-slate-400">
              Max Retentions: <strong className="text-white">{policy.max_retentions}</strong> · Max OS Retained:{" "}
              <strong className="text-white">{policy.max_overseas_retentions}</strong> · RTM:{" "}
              <strong className="text-white">{policy.rtm_enabled ? `Yes (up to ${policy.max_rtm_cards})` : "Disabled"}</strong>
            </div>
          )}
        </div>

        <div className="grid md:grid-cols-2 gap-3">
          <button
            disabled={busy || isLocked || !isController}
            onClick={() => handleModeSwitch("authentic_historical")}
            className={`text-left rounded-xl border p-4 transition ${
              mode === "authentic_historical"
                ? "border-amber-400 bg-amber-400/10"
                : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
            } disabled:opacity-70`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold text-white text-sm">Skip Pre-Auction Management — Authentic Historical Setup</span>
              {mode === "authentic_historical" && <CheckCircle2 className="w-4 h-4 text-amber-400" />}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Uses verified historical retentions, official purse deductions, authentic RTM rights, and original auction player pool. (Users conduct a new auction with authentic setup.)
            </p>
          </button>

          <button
            disabled={busy || isLocked || !isController}
            onClick={() => handleModeSwitch("custom")}
            className={`text-left rounded-xl border p-4 transition ${
              mode === "custom"
                ? "border-sky-400 bg-sky-400/10"
                : "border-slate-800 bg-slate-950/60 hover:border-slate-700"
            } disabled:opacity-70`}
          >
            <div className="flex items-center justify-between">
              <span className="font-bold text-white text-sm">Custom Franchise Management</span>
              {mode === "custom" && <CheckCircle2 className="w-4 h-4 text-sky-400" />}
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Retain, release, or swap eligible players under IPL {room.season.year} rules, calculate salary deductions, and plan private RTM targets.
            </p>
          </button>
        </div>

        {msg && <div className="text-xs text-emerald-400">{msg}</div>}
        {err && <div className="text-xs text-rose-400">{err}</div>}
      </div>

      {/* Sub-tabs */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: "franchise", label: myTeam ? `My Franchise (${myTeam.code})` : "Franchise Retentions", icon: Shield },
          { id: "marquee", label: `Marquee Players & Asking Prices (${overview?.marquee_players?.length || 0})`, icon: Star },
          { id: "auctioneer", label: "Auctioneer Readiness Overview", icon: Sparkles },
        ].map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              onClick={() => setTab(t.id as typeof tab)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                tab === t.id ? "bg-amber-500 text-slate-950" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {t.label}
            </button>
          );
        })}
      </div>

      {/* TAB 1: FRANCHISE MANAGEMENT */}
      {tab === "franchise" && overview && (
        <div className="space-y-6">
          {myOverviewTeam && mode === "custom" && (
            <div className="broadcast-panel p-5 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-white">
                    {myOverviewTeam.name} ({myOverviewTeam.code}) — Retention &amp; Purse Calculator
                  </h2>
                  <p className="text-xs text-slate-400">
                    Retained players are deducted using IPL {room.season.year} slab rules; released players enter the auction pool.
                  </p>
                </div>
                {!isLocked && (
                  <button disabled={busy} onClick={handleConfirm} className="gold-btn text-xs px-4 py-2">
                    {myOverviewTeam.pre_auction_confirmed ? "Confirmed ✓" : "Confirm Franchise Setup"}
                  </button>
                )}
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
                {[
                  ["Original Purse", formatMoney(myOverviewTeam.starting_purse, room.rules.currency), "text-white"],
                  ["Retention Deductions", formatMoney(myOverviewTeam.total_deduction, room.rules.currency), "text-rose-300"],
                  ["Remaining Purse", formatMoney(myOverviewTeam.remaining_purse, room.rules.currency), "text-amber-300"],
                  ["Min Reserve", formatMoney(myOverviewTeam.minimum_reserve, room.rules.currency), "text-slate-300"],
                  ["Safe Bidding Budget", formatMoney(myOverviewTeam.safe_bidding_budget, room.rules.currency), "text-emerald-300"],
                ].map(([lbl, val, cls]) => (
                  <div key={lbl} className="rounded-xl border border-slate-800 bg-slate-950/70 p-3">
                    <div className="text-[10px] uppercase text-slate-400">{lbl}</div>
                    <div className={`mt-1 text-sm font-bold ${cls}`}>{val}</div>
                  </div>
                ))}
              </div>

              {/* Eligible Roster for Retain / Release & Private RTM Shortlist */}
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="text-left text-slate-400 uppercase border-b border-slate-800">
                      <th className="py-2 pr-3">Player</th>
                      <th className="py-2 pr-2">Role</th>
                      <th className="py-2 pr-2">Base / Hist</th>
                      <th className="py-2 pr-2">Retain / Release</th>
                      <th className="py-2">Private RTM Shortlist</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(myOverviewTeam.eligible_roster || []).map((ep: any) => {
                      const isRetained = selectedRetIds.includes(ep.season_player_id);
                      const isShortlisted = (myOverviewTeam.rtm_shortlist || []).some(
                        (s: any) => s.season_player_id === ep.season_player_id
                      );
                      return (
                        <tr key={ep.season_player_id}>
                          <td className="py-2 pr-3">
                            <div className="font-semibold text-white">
                              {ep.full_name} {ep.is_overseas ? "• OS" : ""}
                            </div>
                            <div className="text-[10px] text-slate-400">{ep.nationality}</div>
                          </td>
                          <td className="py-2 pr-2">
                            <span className={`px-1.5 py-0.5 rounded border text-[10px] ${roleBadgeClass(ep.primary_role)}`}>
                              {ep.primary_role}
                            </span>
                          </td>
                          <td className="py-2 pr-2 text-slate-300">
                            {formatMoney(ep.base_price, room.rules.currency)}
                          </td>
                          <td className="py-2 pr-2">
                            <button
                              disabled={busy || isLocked || !policy?.retention_allowed}
                              onClick={() => handleToggleRetention(ep.season_player_id)}
                              className={`rounded px-2.5 py-1 text-[11px] font-semibold ${
                                isRetained
                                  ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                                  : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                              }`}
                            >
                              {isRetained ? "Retained (Click to Release)" : "Retain"}
                            </button>
                          </td>
                          <td className="py-2">
                            {policy?.rtm_enabled && ep.rtm_eligible && !isRetained ? (
                              <button
                                disabled={busy}
                                onClick={() => handleToggleRtmShortlist(ep.season_player_id)}
                                className={`inline-flex items-center gap-1 rounded px-2.5 py-1 text-[11px] font-semibold ${
                                  isShortlisted
                                    ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                                    : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                                }`}
                              >
                                <Target className="w-3 h-3" />
                                {isShortlisted ? "Shortlisted (High)" : "Add RTM Target"}
                              </button>
                            ) : (
                              <span className="text-[10px] text-slate-500">
                                {!policy?.rtm_enabled ? "RTM N/A" : isRetained ? "Retained" : "Not RTM eligible"}
                              </span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* All Franchises Summary */}
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
            {(overview.teams || []).map((t: any) => (
              <div key={t.auction_team_id} className="broadcast-card overflow-hidden">
                <div
                  className="px-4 py-3 border-b border-slate-800 flex items-center justify-between"
                  style={{ borderTop: `3px solid ${t.primary_color}` }}
                >
                  <div>
                    <div className="font-display font-bold text-xl text-white">{t.code}</div>
                    <div className="text-[11px] text-slate-400">{t.name}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-[10px] uppercase text-slate-400">Net Auction Purse</div>
                    <div className="font-display-num text-lg font-bold text-amber-300">
                      {formatMoney(t.remaining_purse, room.rules.currency)}
                    </div>
                  </div>
                </div>
                <div className="p-3 space-y-2">
                  {(t.retentions || []).length === 0 ? (
                    <div className="text-xs text-slate-500 py-3 text-center">No pre-auction retentions</div>
                  ) : (
                    t.retentions.map((r: any, idx: number) => (
                      <div
                        key={idx}
                        className="bg-slate-900/70 border border-slate-800 rounded-lg px-3 py-2 flex items-center justify-between gap-2 text-xs"
                      >
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="text-white font-medium">{r.full_name}</span>
                            <span className={`px-1 rounded text-[9px] border ${roleBadgeClass(r.role)}`}>{r.role}</span>
                            {r.is_overseas && <span className="text-[9px] px-1 rounded bg-amber-400/15 text-amber-300">OS</span>}
                          </div>
                          {r.historical_notes && <div className="text-[10px] text-slate-400 mt-0.5">{r.historical_notes}</div>}
                        </div>
                        <span className="font-mono font-semibold text-slate-200 shrink-0">
                          {formatMoney(r.cost, room.rules.currency)}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* TAB 2: MARQUEE PLAYERS & ASKING PRICES */}
      {tab === "marquee" && overview && (
        <div className="broadcast-panel p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
              Marquee Players — Official Base Price vs Simulated Asking Price
            </div>
            <span className="text-[11px] text-slate-400">
              Simulated asking prices are indicative estimates only and never override official historical base prices.
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase border-b border-slate-800">
                  <th className="py-2 pr-3">Player</th>
                  <th className="py-2 pr-2">Role</th>
                  <th className="py-2 pr-2 text-right">Official Base Price</th>
                  <th className="py-2 pr-2 text-right">Est. Market Value</th>
                  <th className="py-2 pr-2 text-right">Asking Price (Simulated)</th>
                  <th className="py-2">RTM / Confidence</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(overview.marquee_players || []).map((mp: any) => (
                  <tr key={mp.season_player_id}>
                    <td className="py-2 pr-3">
                      <div className="font-semibold text-white">{mp.full_name}</div>
                      <div className="text-[10px] text-slate-400">
                        {mp.nationality} · {mp.lot_set}
                      </div>
                    </td>
                    <td className="py-2 pr-2">
                      <span className={`px-1.5 py-0.5 rounded border text-[10px] ${roleBadgeClass(mp.primary_role)}`}>
                        {mp.primary_role}
                      </span>
                    </td>
                    <td className="py-2 pr-2 text-right font-mono font-semibold text-white">
                      {formatMoney(mp.official_base_price, room.rules.currency)}
                    </td>
                    <td className="py-2 pr-2 text-right font-mono text-sky-300">
                      {formatMoney(mp.estimated_market_value, room.rules.currency)}
                    </td>
                    <td className="py-2 pr-2 text-right font-mono text-amber-300">
                      {formatMoney(mp.simulated_asking_price, room.rules.currency)}
                    </td>
                    <td className="py-2 text-[11px] text-slate-300">
                      {mp.rtm_eligible ? `RTM (${mp.previous_team_code}) · ` : ""}
                      <span className="capitalize text-emerald-300">{mp.data_confidence}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: AUCTIONEER READINESS OVERVIEW */}
      {tab === "auctioneer" && overview && (
        <div className="broadcast-panel p-5 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-widest text-indigo-300">
            Auctioneer Pre-Auction Readiness Dashboard
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase border-b border-slate-800">
                  <th className="py-2 pr-3">Franchise</th>
                  <th className="py-2 pr-2 text-right">Retained</th>
                  <th className="py-2 pr-2 text-right">Deduction</th>
                  <th className="py-2 pr-2 text-right">Net Purse</th>
                  <th className="py-2 pr-2 text-right">RTM Cards</th>
                  <th className="py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {(overview.teams || []).map((t: any) => (
                  <tr key={t.auction_team_id}>
                    <td className="py-2 pr-3 font-semibold text-white">
                      {t.code} — {t.name}
                    </td>
                    <td className="py-2 pr-2 text-right text-slate-200">{(t.retentions || []).length}</td>
                    <td className="py-2 pr-2 text-right font-mono text-rose-300">
                      {formatMoney(t.total_deduction, room.rules.currency)}
                    </td>
                    <td className="py-2 pr-2 text-right font-mono text-amber-300">
                      {formatMoney(t.remaining_purse, room.rules.currency)}
                    </td>
                    <td className="py-2 pr-2 text-right text-sky-300">{t.rtm_cards_available}</td>
                    <td className="py-2">
                      <span
                        className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                          t.pre_auction_confirmed
                            ? "bg-emerald-500/15 text-emerald-300"
                            : "bg-amber-500/15 text-amber-300"
                        }`}
                      >
                        {t.pre_auction_confirmed ? "Confirmed" : "Pending"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
