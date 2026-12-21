import React, { useEffect, useState } from "react";
import { ArrowLeft, Shield } from "lucide-react";
import { api } from "../api";
import { formatMoney, roleBadgeClass } from "../lib/format";
import type { AppScreen, RoomState, SeasonDetail } from "../types";

interface RetentionsPageProps {
  room: RoomState;
  onNavigate: (s: AppScreen) => void;
}

export const RetentionsPage: React.FC<RetentionsPageProps> = ({ room, onNavigate }) => {
  const [detail, setDetail] = useState<SeasonDetail | null>(null);

  useEffect(() => {
    api.getSeasonDetail(room.season.year).then(setDetail).catch(() => {});
  }, [room.season.year]);

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="font-display font-extrabold text-4xl text-white">
            IPL {room.season.year} <span className="text-amber-400">PRE-AUCTION RETENTIONS</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            {room.settings.enable_retentions
              ? "These historically retained / drafted players will be assigned and deducted automatically when the auction starts."
              : "Retentions are toggled OFF for this room — all eligible players enter the auction pool."}
          </p>
        </div>
        <button onClick={() => onNavigate(room.status === "lobby" ? "lobby" : "auction")} className="secondary-btn flex items-center gap-2 text-xs">
          <ArrowLeft className="w-3.5 h-3.5" /> Back to {room.status === "lobby" ? "Lobby" : "Auction"}
        </button>
      </div>

      {!detail ? (
        <div className="broadcast-card p-10 text-center text-slate-400">Loading historical retention records…</div>
      ) : detail.retentions.length === 0 ? (
        <div className="broadcast-card p-10 text-center space-y-2">
          <Shield className="w-8 h-8 text-amber-400 mx-auto" />
          <div className="text-white font-semibold">No Pre-Auction Retentions for IPL {room.season.year}</div>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            {room.season.year === 2008
              ? "In the inaugural 2008 season, franchises started with fresh $5M purses (Icon players carried a historical 15% premium rule)."
              : "No pre-auction retentions are recorded in this season dataset."}
          </p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {detail.teams.map((t) => {
            const teamRets = detail.retentions.filter((r) => r.team_code === t.code);
            const totalDeduction = teamRets.reduce((sum, r) => sum + r.cost, 0);
            const startingPurse = room.teams.find((rt) => rt.code === t.code)?.starting_purse ?? (detail.rules?.total_purse || 0);
            const netPurse = Math.max(0, startingPurse - (room.settings.purse_mode === "historical" ? totalDeduction : 0));

            return (
              <div key={t.id} className="broadcast-card overflow-hidden">
                <div className="px-4 py-3 border-b border-slate-800 flex items-center justify-between" style={{ borderTop: `3px solid ${t.primary_color}` }}>
                  <div>
                    <div className="font-display font-bold text-xl text-white">{t.code}</div>
                    <div className="text-[11px] text-slate-400">{t.name}</div>
                  </div>
                  <div className="text-right">
                    <div className="text-[10px] uppercase text-slate-400">Est. Auction Purse</div>
                    <div className="font-display-num text-lg font-bold text-amber-300">
                      {formatMoney(netPurse, detail.currency)}
                    </div>
                  </div>
                </div>
                <div className="p-3 space-y-2">
                  {teamRets.length === 0 ? (
                    <div className="text-xs text-slate-500 py-3 text-center">No pre-auction retentions</div>
                  ) : (
                    teamRets.map((r) => (
                      <div key={r.id} className="bg-slate-900/70 border border-slate-800 rounded-lg px-3 py-2 flex items-center justify-between gap-2 text-xs">
                        <div>
                          <div className="flex items-center gap-1.5">
                            <span className="text-white font-medium">{r.player_name}</span>
                            <span className={`px-1 rounded text-[9px] border ${roleBadgeClass(r.role)}`}>{r.role}</span>
                            {r.is_overseas && <span className="text-[9px] px-1 rounded bg-amber-400/15 text-amber-300">OS</span>}
                          </div>
                          <div className="text-[10px] text-slate-400 mt-0.5">
                            {r.is_draft_pick ? "Draft Pick" : r.is_uncapped ? "Uncapped Retention" : "Retained"} • {r.notes}
                          </div>
                        </div>
                        <span className="font-mono font-semibold text-slate-200 shrink-0">
                          {formatMoney(r.cost, detail.currency)}
                        </span>
                      </div>
                    ))
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
