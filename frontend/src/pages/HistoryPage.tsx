import React, { useEffect, useState } from "react";
import { History, Trophy, ArrowRight } from "lucide-react";
import { api } from "../api";
import { formatMoney } from "../lib/format";
import type { HistoryEntry } from "../types";

interface HistoryPageProps {
  onOpenResults: (roomCode: string) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ onOpenResults }) => {
  const [items, setItems] = useState<HistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .getHistory()
      .then((d) => {
        setItems(d);
        setLoading(false);
      })
      .catch(() => setLoading(false));
  }, []);

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="border-b border-slate-800 pb-4">
        <h1 className="font-display font-extrabold text-4xl text-white flex items-center gap-2.5">
          <History className="w-8 h-8 text-amber-400" />
          AUCTION <span className="text-amber-400">HISTORY</span>
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Inspect past completed simulations, champions, and corresponding-season evaluations.
        </p>
      </div>

      {loading ? (
        <div className="broadcast-card p-12 text-center text-slate-400">Loading history…</div>
      ) : items.length === 0 ? (
        <div className="broadcast-card p-12 text-center space-y-2">
          <Trophy className="w-8 h-8 text-slate-600 mx-auto" />
          <div className="text-white font-semibold">No completed auctions yet</div>
          <p className="text-xs text-slate-400">Finish a simulation room to save its rankings and champion here.</p>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {items.map((h) => (
            <div key={h.room_code} className="broadcast-card p-5 space-y-3 flex flex-col justify-between">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-xs font-bold text-amber-300">{h.room_code}</span>
                  <span className="text-[11px] text-slate-400">IPL {h.season_year}</span>
                </div>
                <div className="font-semibold text-white">{h.name}</div>
                <div className="text-xs text-slate-400">
                  {h.participant_count} human(s) · {h.team_count} teams · AI {h.ai_difficulty}
                </div>
                {h.champion && (
                  <div className="mt-2 bg-amber-400/10 border border-amber-400/30 rounded-lg px-3 py-2 text-xs">
                    <div className="text-amber-300 font-bold flex items-center gap-1">
                      <Trophy className="w-3 h-3" /> {h.champion.name}
                    </div>
                    <div className="text-slate-300 mt-0.5">
                      Score {h.champion.total_score} · Spent {formatMoney(h.champion.total_spent, h.currency)}
                    </div>
                  </div>
                )}
              </div>
              <button onClick={() => onOpenResults(h.room_code)} className="secondary-btn text-xs flex items-center justify-center gap-1.5">
                Inspect Results <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
