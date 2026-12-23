import React, { useState } from "react";
import { ChevronDown, ChevronUp, ShieldCheck } from "lucide-react";
import { formatMoney } from "../lib/format";
import type { RoomState } from "../types";

interface Props {
  room: RoomState;
  onOpenPlayerProfile: (playerId: number) => void;
}

const STATUS_META: Record<string, { label: string; cls: string; priority: number }> = {
  awaiting_decision: {
    label: "Active",
    cls: "bg-amber-500/20 text-amber-300 border-amber-500/40 animate-pulse",
    priority: 0,
  },
  available: {
    label: "Available",
    cls: "bg-sky-500/15 text-sky-300 border-sky-500/30",
    priority: 1,
  },
  claimed: {
    label: "Exercised",
    cls: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
    priority: 2,
  },
  passed: {
    label: "Passed",
    cls: "bg-slate-800 text-slate-300 border-slate-700",
    priority: 3,
  },
  auto_passed_insufficient_purse: {
    label: "Unavailable",
    cls: "bg-red-500/15 text-red-300 border-red-500/30",
    priority: 4,
  },
  no_longer_eligible: {
    label: "Unavailable",
    cls: "bg-slate-900 text-slate-500 border-slate-800",
    priority: 5,
  },
};

export const RtmTrackerSidebar: React.FC<Props> = ({ room, onOpenPlayerProfile }) => {
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const tracker = room.rtm_tracker || [];

  const remainingRtm = room.teams.reduce((s, t) => s + (t.rtm_cards_remaining || 0), 0);
  const usedRtm = tracker.filter((r) => r.rtm_status === "claimed").length;
  const totalRtm = remainingRtm + usedRtm;
  const progressPct = totalRtm > 0 ? Math.round((remainingRtm / totalRtm) * 100) : 0;

  const sorted = [...tracker].sort((a, b) => {
    const pa = STATUS_META[a.rtm_status]?.priority ?? 9;
    const pb = STATUS_META[b.rtm_status]?.priority ?? 9;
    return pa - pb;
  });

  if (!room.rules.rtm_enabled || !room.settings.enable_rtm) {
    return (
      <div className="broadcast-panel p-4 space-y-1.5">
        <div className="text-xs font-semibold uppercase tracking-widest text-slate-400 flex items-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5 text-slate-500" /> RTM Tracker
        </div>
        <p className="text-[11px] text-slate-500">
          Right to Match (RTM) is not enabled for IPL {room.season.year}.
        </p>
      </div>
    );
  }

  return (
    <div className="broadcast-panel p-4 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="text-xs font-semibold uppercase tracking-widest text-amber-400 flex items-center gap-1.5">
          <ShieldCheck className="w-3.5 h-3.5" /> RTM Tracker ({tracker.length})
        </div>
        <div className="text-[11px] text-slate-300">
          <strong className="text-amber-300">{remainingRtm}</strong> left ·{" "}
          <strong className="text-emerald-300">{usedRtm}</strong> used
        </div>
      </div>

      {/* Remaining RTM rights progress bar */}
      <div className="space-y-1">
        <div className="flex justify-between text-[10px] text-slate-400">
          <span>Remaining RTM Rights</span>
          <span>
            {remainingRtm} / {totalRtm}
          </span>
        </div>
        <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full rounded-full bg-amber-400 transition-all"
            style={{ width: `${progressPct}%` }}
          />
        </div>
      </div>

      {/* Scrollable compact RTM player cards */}
      <div className="space-y-2 max-h-80 overflow-y-auto pr-1">
        {sorted.length === 0 ? (
          <div className="py-4 text-center text-xs text-slate-500">No RTM-eligible players in this pool.</div>
        ) : (
          sorted.map((r) => {
            const meta = STATUS_META[r.rtm_status] || STATUS_META.available;
            const isExp = expandedId === r.season_player_id;
            return (
              <div
                key={r.season_player_id}
                className={`rounded-xl border p-2.5 text-xs transition ${
                  r.rtm_status === "awaiting_decision"
                    ? "border-amber-400/60 bg-amber-500/10"
                    : "border-slate-800 bg-slate-950/70"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => onOpenPlayerProfile(r.player_id)}
                        className="truncate font-semibold text-white hover:text-amber-300 text-left"
                      >
                        {r.player_name}
                      </button>
                      <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
                        {r.rtm_eligible_franchise || r.previous_franchise || "—"}
                      </span>
                    </div>
                    <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[10px] text-slate-400">
                      <span>{r.primary_role}</span>
                      {r.current_highest_bid != null && (
                        <span>
                          Bid: <strong className="text-slate-200">{formatMoney(r.current_highest_bid, room.rules.currency)}</strong>
                          {r.highest_bidding_franchise ? ` (${r.highest_bidding_franchise})` : ""}
                        </span>
                      )}
                      {!r.can_afford && <span className="text-rose-400">Cannot afford</span>}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <span className={`rounded border px-1.5 py-0.5 text-[9px] font-bold uppercase ${meta.cls}`}>
                      {meta.label}
                    </span>
                    <button
                      onClick={() => setExpandedId(isExp ? null : r.season_player_id)}
                      className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
                      title="Toggle RTM details"
                    >
                      {isExp ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                    </button>
                  </div>
                </div>

                {isExp && (
                  <div className="mt-2 pt-2 border-t border-slate-800/80 space-y-1 text-[10px] text-slate-300">
                    <div>Rule: {r.applicable_rtm_rule}</div>
                    <div>
                      Base Price: {formatMoney(r.base_price, room.rules.currency)} · Final Owner:{" "}
                      <strong className="text-emerald-300">{r.final_acquisition_franchise || "Pending"}</strong>
                    </div>
                    {r.ineligible_reason && <div className="text-rose-300">Note: {r.ineligible_reason}</div>}
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};
