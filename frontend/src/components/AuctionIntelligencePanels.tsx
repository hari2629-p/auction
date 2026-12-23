import React, { useState } from "react";
import {
  AlertTriangle,
  Award,
  BarChart3,
  Lock,
  Sparkles,
  Target,
} from "lucide-react";
import {
  Bar,
  BarChart,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "../api";
import { formatMoney } from "../lib/format";
import type { RoomState } from "../types";

interface Props {
  room: RoomState;
  sessionToken: string;
  participantId: number;
  onOpenPlayerProfile?: (playerId: number) => void;
  onRefreshState?: () => void;
}

export const AuctionIntelligencePanels: React.FC<Props> = ({
  room,
  sessionToken,
  participantId,
  onOpenPlayerProfile,
  onRefreshState,
}) => {
  const [activeTab, setActiveTab] = useState<"demand" | "predictions" | "gems">("demand");
  const [gems, setGems] = useState<Array<any>>([]);
  const [gemsLoading, setGemsLoading] = useState(false);
  const [predLotId, setPredLotId] = useState<string>("");
  const [predPrice, setPredPrice] = useState<string>("");
  const [predTeamId, setPredTeamId] = useState<string>("");
  const [predOutcome, setPredOutcome] = useState<"sold" | "unsold">("sold");
  const [predRtm, setPredRtm] = useState(false);
  const [predMsg, setPredMsg] = useState<string | null>(null);
  const [predErr, setPredErr] = useState<string | null>(null);
  const [selectedFranchiseId, setSelectedFranchiseId] = useState<number>(
    room.teams[0]?.id ?? 0
  );

  const upcomingPlayers = room.auction.upcoming_preview?.players || room.auction.upcoming_lots || [];
  const demand = room.demand_analytics;
  const predictions = room.predictions;

  const handleSubmitPrediction = async (e: React.FormEvent) => {
    e.preventDefault();
    const spId = Number(predLotId || upcomingPlayers[0]?.season_player_id);
    if (!spId) return;
    setPredErr(null);
    setPredMsg(null);
    try {
      const res = await api.submitPrediction(room.room_code, {
        session_token: sessionToken,
        season_player_id: spId,
        predicted_price: predOutcome === "sold" && predPrice ? Number(predPrice) : null,
        predicted_team_id: predOutcome === "sold" && predTeamId ? Number(predTeamId) : null,
        predicted_outcome: predOutcome,
        predicted_rtm: predRtm,
      });
      setPredMsg(res.message);
      onRefreshState?.();
    } catch (err) {
      setPredErr(err instanceof Error ? err.message : "Failed to save prediction");
    }
  };

  const selectedFranchiseDemand =
    demand?.franchise_demands.find((f) => f.auction_team_id === selectedFranchiseId) ||
    demand?.franchise_demands[0];

  return (
    <div className="broadcast-panel p-4 space-y-4">
      {/* Tab bar: Demand Analytics (%) first, Predictions & Board second */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "demand", label: "Demand Analytics (%)", icon: BarChart3 },
            { id: "predictions", label: `Predictions & Board (${predictions?.predictions.length || 0})`, icon: Target },
            { id: "gems", label: "Hidden Gems", icon: Sparkles },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                onClick={() => {
                  setActiveTab(t.id as typeof activeTab);
                  if (t.id === "gems") {
                    setGemsLoading(true);
                    api
                      .getHiddenGems(room.room_code, sessionToken)
                      .then((res) => setGems(res.gems || []))
                      .catch(() => {})
                      .finally(() => setGemsLoading(false));
                  }
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  activeTab === t.id
                    ? "bg-amber-500 text-slate-950"
                    : "bg-slate-800/80 text-slate-300 hover:bg-slate-700"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* 1. DEMAND ANALYTICS (%) */}
      {activeTab === "demand" && demand && (
        <div className="space-y-4">
          {demand.insights.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2">
              {demand.insights.map((ins, i) => (
                <div key={i} className="flex items-start gap-2 rounded-lg border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-xs text-amber-100">
                  <Sparkles className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                  <span>{ins}</span>
                </div>
              ))}
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-12">
            <div className="lg:col-span-7 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                Role-Wise Demand % Across {demand.total_franchises} Franchises
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={demand.roles.slice(0, 10)} layout="vertical" margin={{ left: 20 }}>
                    <XAxis type="number" domain={[0, 100]} stroke="#94a3b8" fontSize={11} unit="%" />
                    <YAxis type="category" dataKey="label" width={130} stroke="#cbd5e1" fontSize={11} />
                    <Tooltip
                      formatter={(val: number) => `${val}%`}
                      contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }}
                    />
                    <Bar dataKey="demand_pct" radius={[0, 6, 6, 0]}>
                      {demand.roles.slice(0, 10).map((entry) => (
                        <Cell
                          key={entry.key}
                          fill={entry.shortage_warning ? "#ef4444" : entry.demand_pct >= 50 ? "#f59e0b" : "#38bdf8"}
                        />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="lg:col-span-5 rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                Top Squad Requirement Share
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={demand.roles.filter((r) => r.teams_needing > 0).slice(0, 6)}
                      dataKey="teams_needing"
                      nameKey="label"
                      innerRadius={42}
                      outerRadius={72}
                      paddingAngle={3}
                    >
                      {demand.roles
                        .filter((r) => r.teams_needing > 0)
                        .slice(0, 6)
                        .map((r, idx) => (
                          <Cell
                            key={r.key}
                            fill={["#f59e0b", "#38bdf8", "#10b981", "#a855f7", "#ef4444", "#ec4899"][idx % 6]}
                          />
                        ))}
                    </Pie>
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }}
                    />
                    <Legend wrapperStyle={{ fontSize: 10 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-2 text-right">Teams Needing</th>
                  <th className="py-2 pr-2 text-right">Demand %</th>
                  <th className="py-2 pr-2 text-right">Eligible Pool</th>
                  <th className="py-2 pr-2 text-right">Demand:Supply</th>
                  <th className="py-2">Supply Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {demand.roles.map((r) => (
                  <tr key={r.key}>
                    <td className="py-2 pr-3 font-medium text-white">{r.label}</td>
                    <td className="py-2 pr-2 text-right text-slate-300">
                      {r.teams_needing}/{r.total_teams}
                    </td>
                    <td className="py-2 pr-2 text-right font-bold text-amber-300">{r.demand_pct}%</td>
                    <td className="py-2 pr-2 text-right text-sky-300">{r.available_players}</td>
                    <td className="py-2 pr-2 text-right font-mono text-slate-200">{r.demand_supply_ratio}x</td>
                    <td className="py-2">
                      {r.shortage_warning ? (
                        <span className="inline-flex items-center gap-1 rounded bg-red-500/15 px-2 py-0.5 text-[10px] font-semibold text-red-300">
                          <AlertTriangle className="h-3 w-3" /> Shortage ({r.supply_status.replace(/_/g, " ")})
                        </span>
                      ) : (
                        <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-[10px] font-semibold text-emerald-300">
                          {r.supply_status.replace(/_/g, " ")}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {selectedFranchiseDemand && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                  Franchise Demand Inspector
                </div>
                <select
                  value={selectedFranchiseDemand.auction_team_id}
                  onChange={(e) => setSelectedFranchiseId(Number(e.target.value))}
                  className="rounded bg-slate-900 border border-slate-700 px-2.5 py-1 text-xs text-white"
                >
                  {demand.franchise_demands.map((fd) => (
                    <option key={fd.auction_team_id} value={fd.auction_team_id}>
                      {fd.code} — {fd.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid gap-2 sm:grid-cols-4 text-[11px]">
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400">Safe Bidding Budget</div>
                  <div className="font-bold text-emerald-300">
                    {formatMoney(selectedFranchiseDemand.safe_bidding_budget, room.rules.currency)}
                  </div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400">Min Reserve</div>
                  <div className="font-bold text-amber-300">
                    {formatMoney(selectedFranchiseDemand.minimum_reserve, room.rules.currency)}
                  </div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400">Overseas Slots Left</div>
                  <div className="font-bold text-sky-300">{selectedFranchiseDemand.remaining_overseas_slots}</div>
                </div>
                <div className="rounded bg-slate-900 p-2">
                  <div className="text-slate-400">Mandatory Missing</div>
                  <div className="font-semibold text-red-300">
                    {selectedFranchiseDemand.mandatory_needs.join(", ") || "None"}
                  </div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 2. PREDICTIONS & LEADERBOARD */}
      {activeTab === "predictions" && predictions && (
        <div className="space-y-4">
          {upcomingPlayers.length > 0 && (
            <form
              onSubmit={handleSubmitPrediction}
              className="rounded-xl border border-amber-500/25 bg-slate-950/75 p-3.5 grid gap-2 sm:grid-cols-6 items-end text-xs"
            >
              <label className="sm:col-span-2 space-y-1">
                <span className="text-[10px] uppercase text-slate-400">Upcoming Player</span>
                <select
                  value={predLotId || String(upcomingPlayers[0]?.season_player_id || "")}
                  onChange={(e) => setPredLotId(e.target.value)}
                  className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-white"
                >
                  {upcomingPlayers.map((up) => (
                    <option key={up.season_player_id} value={up.season_player_id}>
                      {up.full_name} ({up.primary_role})
                    </option>
                  ))}
                </select>
              </label>
              <label className="space-y-1">
                <span className="text-[10px] uppercase text-slate-400">Outcome</span>
                <select
                  value={predOutcome}
                  onChange={(e) => setPredOutcome(e.target.value as "sold" | "unsold")}
                  className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-white"
                >
                  <option value="sold">Sold</option>
                  <option value="unsold">Unsold</option>
                </select>
              </label>
              {predOutcome === "sold" && (
                <>
                  <label className="space-y-1">
                    <span className="text-[10px] uppercase text-slate-400">Est. Price</span>
                    <input
                      type="number"
                      value={predPrice}
                      onChange={(e) => setPredPrice(e.target.value)}
                      placeholder="e.g. 500"
                      className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-white"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10px] uppercase text-slate-400">Franchise</span>
                    <select
                      value={predTeamId}
                      onChange={(e) => setPredTeamId(e.target.value)}
                      className="w-full rounded bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-white"
                    >
                      <option value="">Any</option>
                      {room.teams.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.code}
                        </option>
                      ))}
                    </select>
                  </label>
                </>
              )}
              <div className="flex items-center gap-2">
                <label className="flex items-center gap-1 text-[11px] text-slate-300">
                  <input type="checkbox" checked={predRtm} onChange={(e) => setPredRtm(e.target.checked)} />
                  RTM
                </label>
                <button type="submit" className="gold-btn px-3 py-1.5 text-xs flex-1">
                  Predict
                </button>
              </div>
            </form>
          )}
          {predMsg && <div className="text-xs text-emerald-400">{predMsg}</div>}
          {predErr && <div className="text-xs text-rose-400">{predErr}</div>}

          <div className="grid gap-4 lg:grid-cols-12">
            <div className="lg:col-span-5 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
                <Award className="h-3.5 w-3.5" /> Prediction Leaderboard
              </div>
              <div className="space-y-1.5">
                {predictions.leaderboard.map((row, i) => (
                  <div
                    key={row.participant_id}
                    className={`flex items-center justify-between rounded-lg px-3 py-2 text-xs ${
                      row.participant_id === participantId ? "bg-amber-500/10 border border-amber-500/30" : "bg-slate-900/90"
                    }`}
                  >
                    <div>
                      <span className="font-bold text-amber-300 mr-2">#{i + 1}</span>
                      <span className="font-semibold text-white">{row.display_name}</span>
                      <span className="ml-2 text-[10px] text-slate-400">
                        ({row.predictions_count} preds · {row.avg_accuracy}% avg acc)
                      </span>
                    </div>
                    <strong className="font-mono text-emerald-300">{row.total_points} pts</strong>
                  </div>
                ))}
              </div>
            </div>

            <div className="lg:col-span-7 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-sky-300">
                Submitted Predictions
              </div>
              {predictions.predictions.length === 0 ? (
                <div className="py-6 text-center text-xs text-slate-400">
                  No predictions yet. Submit a prediction above before a player&apos;s lot opens!
                </div>
              ) : (
                <div className="space-y-1.5 max-h-60 overflow-y-auto">
                  {predictions.predictions.map((pr) => (
                    <div key={pr.id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-900/90 px-3 py-2 text-xs">
                      <div>
                        <strong className="text-white">{pr.participant_name}</strong> →{" "}
                        <span className="text-amber-300">{pr.player_name}</span>:{" "}
                        {pr.predicted_outcome === "unsold"
                          ? "Unsold"
                          : `${pr.predicted_team_code || "Any"} @ ${pr.predicted_price ? formatMoney(pr.predicted_price, room.rules.currency) : "—"}`}
                      </div>
                      <div className="flex items-center gap-2 text-[11px]">
                        {pr.is_locked && (
                          <span className="inline-flex items-center gap-1 rounded bg-slate-800 px-1.5 py-0.5 text-slate-300">
                            <Lock className="h-2.5 w-2.5" /> Locked
                          </span>
                        )}
                        {pr.is_resolved && (
                          <span className="rounded bg-emerald-500/15 px-2 py-0.5 font-semibold text-emerald-300">
                            {pr.accuracy_score}% acc · +{pr.points_earned} pts
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {/* 3. HIDDEN GEMS */}
      {activeTab === "gems" && (
        <div className="space-y-3">
          {gemsLoading ? (
            <div className="py-6 text-center text-xs text-slate-400">Scanning remaining pool for undervalued high-confidence players…</div>
          ) : gems.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-400">No high-confidence undervalued gems detected in the remaining pool.</div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2">
              {gems.map((g) => (
                <div key={g.season_player_id} className="rounded-xl border border-emerald-500/25 bg-slate-950/75 p-3.5 space-y-1.5 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <button
                      onClick={() => onOpenPlayerProfile?.(g.player_id)}
                      className="font-bold text-white hover:text-amber-300 text-left"
                    >
                      {g.full_name} ({g.primary_role}{g.is_overseas ? " · OS" : ""})
                    </button>
                    <span className="rounded bg-emerald-500/20 px-2 py-0.5 text-[10px] font-bold text-emerald-300">
                      {g.confidence_pct}% conf
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-300">{g.reason}</div>
                  <div className="flex flex-wrap gap-3 text-[11px] text-slate-400 pt-1">
                    <span>Base: <strong className="text-white">{formatMoney(g.auction_price, room.rules.currency)}</strong></span>
                    <span>Est. Value: <strong className="text-sky-300">{formatMoney(g.estimated_value, room.rules.currency)}</strong></span>
                    <span>Upside: <strong className="text-emerald-300">+{formatMoney(g.value_difference, room.rules.currency)}</strong></span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
