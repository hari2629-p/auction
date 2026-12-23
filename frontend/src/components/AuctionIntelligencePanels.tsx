import React, { useState } from "react";
import {
  AlertTriangle,
  Award,
  BarChart3,
  Clock,
  Lock,
  ShieldCheck,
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
import { formatMoney, roleBadgeClass } from "../lib/format";
import type { RoomState } from "../types";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  room: RoomState;
  sessionToken: string;
  participantId: number;
  onOpenPlayerProfile: (playerId: number) => void;
  onRefreshState?: () => void;
}

const RTM_STATUS_STYLES: Record<string, string> = {
  available: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  awaiting_decision: "bg-amber-500/20 text-amber-300 border-amber-500/40 animate-pulse",
  claimed: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  passed: "bg-slate-800 text-slate-300 border-slate-700",
  auto_passed_insufficient_purse: "bg-red-500/15 text-red-300 border-red-500/30",
  no_longer_eligible: "bg-slate-900 text-slate-500 border-slate-800",
};

export const AuctionIntelligencePanels: React.FC<Props> = ({
  room,
  sessionToken,
  participantId,
  onOpenPlayerProfile,
  onRefreshState,
}) => {
  const [activeTab, setActiveTab] = useState<"upcoming" | "rtm" | "demand" | "predictions">("upcoming");
  const [predLotId, setPredLotId] = useState<number | null>(null);
  const [predPrice, setPredPrice] = useState<string>("");
  const [predTeamId, setPredTeamId] = useState<string>("");
  const [predOutcome, setPredOutcome] = useState<"sold" | "unsold">("sold");
  const [predRtm, setPredRtm] = useState(false);
  const [predMsg, setPredMsg] = useState<string | null>(null);
  const [predErr, setPredErr] = useState<string | null>(null);
  const [selectedFranchiseId, setSelectedFranchiseId] = useState<number>(
    room.teams[0]?.id ?? 0
  );

  const preview = room.auction.upcoming_preview;
  const upcomingPlayers = preview?.players || room.auction.upcoming_lots || [];
  const rtmTracker = room.rtm_tracker || [];
  const demand = room.demand_analytics;
  const predictions = room.predictions;

  const handleSubmitPrediction = async (spId: number) => {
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
      setPredLotId(null);
      onRefreshState?.();
    } catch (err) {
      setPredErr(err instanceof Error ? err.message : "Failed to save prediction");
    }
  };

  const myPredsBySp = new Map(
    (predictions?.predictions || [])
      .filter((p) => p.participant_id === participantId)
      .map((p) => [p.season_player_id, p])
  );

  const selectedFranchiseDemand =
    demand?.franchise_demands.find((f) => f.auction_team_id === selectedFranchiseId) ||
    demand?.franchise_demands[0];

  return (
    <div className="broadcast-panel p-4 space-y-4">
      {/* Tab bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "upcoming", label: `Coming Up Next (${upcomingPlayers.length})`, icon: Clock },
            { id: "rtm", label: `RTM Tracker (${rtmTracker.length})`, icon: ShieldCheck },
            { id: "demand", label: "Demand Analytics (%)", icon: BarChart3 },
            { id: "predictions", label: `Predictions & Board (${predictions?.predictions.length || 0})`, icon: Target },
          ].map((t) => {
            const Icon = t.icon;
            return (
              <button
                key={t.id}
                onClick={() => setActiveTab(t.id as typeof activeTab)}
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

      {/* 1. COMING UP NEXT */}
      {activeTab === "upcoming" && (
        <div className="space-y-3">
          {preview?.hidden ? (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-5 text-center text-xs text-slate-400">
              <Lock className="mx-auto mb-2 h-5 w-5 text-amber-400" />
              {preview.reason || "Upcoming lot order is hidden in this mode."} ({preview.remaining_count} lots remaining)
            </div>
          ) : upcomingPlayers.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-5 text-center text-xs text-slate-400">
              No more upcoming lots in the current queue.
            </div>
          ) : (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {upcomingPlayers.map((up) => {
                const myPred = myPredsBySp.get(up.season_player_id);
                const isEditing = predLotId === up.season_player_id;
                return (
                  <div
                    key={up.season_player_id}
                    className="rounded-xl border border-slate-800 bg-slate-950/75 p-3.5 space-y-2.5"
                  >
                    <div className="flex items-start gap-3">
                      <PlayerAvatar
                        name={up.full_name}
                        role={up.primary_role}
                        size="sm"
                      />
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center justify-between gap-1">
                          <button
                            onClick={() => up.player_id && onOpenPlayerProfile(up.player_id)}
                            className="truncate text-sm font-bold text-white hover:text-amber-300 text-left"
                          >
                            {up.full_name}
                          </button>
                          <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${roleBadgeClass(up.primary_role)}`}>
                            {up.primary_role}
                          </span>
                        </div>
                        <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[10px] text-slate-400">
                          <span>{up.nationality || "N/A"}</span>
                          <span>• {up.is_overseas ? "Overseas" : "Domestic"}</span>
                          <span>• Base {formatMoney(up.base_price, room.rules.currency)}</span>
                        </div>
                        {up.role_labels?.positions && up.role_labels.positions.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {up.role_labels.positions.slice(0, 3).map((pos) => (
                              <span key={pos} className="rounded bg-slate-800 px-1.5 py-0.5 text-[9px] text-sky-300">
                                {pos}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-1.5 text-[10px]">
                      <div className="rounded bg-slate-900 px-2 py-1">
                        <div className="text-slate-500">Rating</div>
                        <div className="font-semibold text-amber-300">
                          {up.career_ability_rating != null ? up.career_ability_rating.toFixed(1) : "Est."}
                        </div>
                      </div>
                      <div className="rounded bg-slate-900 px-2 py-1">
                        <div className="text-slate-500">IPL Season</div>
                        <div className="font-semibold text-slate-200">
                          {up.ipl_season_stats?.stats_available
                            ? `${up.ipl_season_stats.runs ?? 0}r / ${up.ipl_season_stats.wickets ?? 0}w`
                            : "Unavail."}
                        </div>
                      </div>
                      <div className="rounded bg-slate-900 px-2 py-1">
                        <div className="text-slate-500">Confidence</div>
                        <div className="font-semibold text-emerald-300 capitalize">
                          {up.data_confidence || "verified"}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-800/70 text-[10px]">
                      <span className="text-slate-400">
                        Status: <strong className="uppercase text-slate-200">{up.auction_status || "upcoming"}</strong>
                        {up.rtm_eligible && up.previous_team_code ? ` · RTM (${up.previous_team_code})` : ""}
                      </span>
                      {myPred ? (
                        <span className="inline-flex items-center gap-1 rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300">
                          {myPred.is_locked ? <Lock className="h-2.5 w-2.5" /> : null}
                          Pred: {myPred.predicted_outcome === "unsold" ? "Unsold" : `${myPred.predicted_team_code || "Any"} @ ${myPred.predicted_price ? formatMoney(myPred.predicted_price, room.rules.currency) : "—"}`}
                        </span>
                      ) : (
                        <button
                          onClick={() => {
                            setPredLotId(isEditing ? null : up.season_player_id);
                            setPredPrice(String(up.base_price));
                            setPredTeamId("");
                            setPredOutcome("sold");
                            setPredRtm(false);
                          }}
                          className="rounded bg-amber-500/15 px-2 py-0.5 font-semibold text-amber-300 hover:bg-amber-500/25"
                        >
                          {isEditing ? "Cancel" : "Predict Lot"}
                        </button>
                      )}
                    </div>

                    {isEditing && (
                      <div className="rounded-lg border border-amber-500/30 bg-slate-900/90 p-2.5 space-y-2 text-[11px]">
                        <div className="grid grid-cols-2 gap-2">
                          <select
                            value={predOutcome}
                            onChange={(e) => setPredOutcome(e.target.value as "sold" | "unsold")}
                            className="rounded bg-slate-950 border border-slate-700 px-2 py-1 text-white"
                          >
                            <option value="sold">Sold</option>
                            <option value="unsold">Unsold</option>
                          </select>
                          {predOutcome === "sold" && (
                            <input
                              type="number"
                              value={predPrice}
                              onChange={(e) => setPredPrice(e.target.value)}
                              placeholder="Price"
                              className="rounded bg-slate-950 border border-slate-700 px-2 py-1 text-white"
                            />
                          )}
                        </div>
                        {predOutcome === "sold" && (
                          <div className="flex items-center gap-2">
                            <select
                              value={predTeamId}
                              onChange={(e) => setPredTeamId(e.target.value)}
                              className="flex-1 rounded bg-slate-950 border border-slate-700 px-2 py-1 text-white"
                            >
                              <option value="">Any Franchise</option>
                              {room.teams.map((t) => (
                                <option key={t.id} value={t.id}>
                                  {t.code}
                                </option>
                              ))}
                            </select>
                            {up.rtm_eligible && (
                              <label className="flex items-center gap-1 text-slate-300">
                                <input
                                  type="checkbox"
                                  checked={predRtm}
                                  onChange={(e) => setPredRtm(e.target.checked)}
                                />
                                RTM?
                              </label>
                            )}
                          </div>
                        )}
                        <button
                          onClick={() => handleSubmitPrediction(up.season_player_id)}
                          className="w-full rounded bg-amber-500 py-1 font-bold text-slate-950 hover:bg-amber-400"
                        >
                          Save Prediction (Locks When Lot Opens)
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
          {predMsg && <div className="text-xs text-emerald-400">{predMsg}</div>}
          {predErr && <div className="text-xs text-red-400">{predErr}</div>}
        </div>
      )}

      {/* 2. RTM TRACKER */}
      {activeTab === "rtm" && (
        <div className="space-y-4">
          {rtmTracker.length === 0 ? (
            <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-5 text-center text-xs text-slate-400">
              RTM is not active for this season or room configuration.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                    <th className="py-2 pr-3">Player</th>
                    <th className="py-2 pr-2">RTM Franchise</th>
                    <th className="py-2 pr-2">Rule</th>
                    <th className="py-2 pr-2 text-right">Highest Bid</th>
                    <th className="py-2 pr-2">Highest Bidder</th>
                    <th className="py-2 pr-2">Status</th>
                    <th className="py-2">Final Owner</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {rtmTracker.map((r) => (
                    <tr key={r.season_player_id}>
                      <td className="py-2 pr-3">
                        <button
                          onClick={() => onOpenPlayerProfile(r.player_id)}
                          className="font-semibold text-white hover:text-amber-300 text-left"
                        >
                          {r.player_name}
                        </button>
                        <div className="text-[10px] text-slate-400">
                          {r.primary_role} {r.is_overseas ? "• OS" : "• DOM"}
                        </div>
                      </td>
                      <td className="py-2 pr-2 font-semibold text-amber-300">
                        {r.rtm_eligible_franchise || r.previous_franchise || "—"}
                        {!r.can_afford && (
                          <div className="text-[10px] font-normal text-red-400">{r.ineligible_reason}</div>
                        )}
                      </td>
                      <td className="py-2 pr-2 text-[11px] text-slate-400">{r.applicable_rtm_rule}</td>
                      <td className="py-2 pr-2 text-right font-mono text-slate-200">
                        {r.current_highest_bid != null ? formatMoney(r.current_highest_bid, room.rules.currency) : "—"}
                      </td>
                      <td className="py-2 pr-2 text-slate-300">{r.highest_bidding_franchise || "—"}</td>
                      <td className="py-2 pr-2">
                        <span
                          className={`inline-block rounded border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            RTM_STATUS_STYLES[r.rtm_status] || RTM_STATUS_STYLES.available
                          }`}
                        >
                          {r.rtm_status.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="py-2 font-bold text-emerald-300">{r.final_acquisition_franchise || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {room.rtm_analytics && room.rtm_analytics.decisions.length > 0 && (
            <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-indigo-300">
                  AI RTM Decision Analysis
                </div>
                <div className="text-[11px] text-slate-400">
                  Exercised: <strong className="text-emerald-300">{room.rtm_analytics.exercised_count}</strong> · Passed:{" "}
                  <strong className="text-slate-200">{room.rtm_analytics.passed_count}</strong> · Auto-Passed:{" "}
                  <strong className="text-red-300">{room.rtm_analytics.auto_passed_ineligible_count}</strong>
                </div>
              </div>
              <div className="space-y-1.5 max-h-40 overflow-y-auto">
                {room.rtm_analytics.decisions.map((d, i) => (
                  <div key={i} className="rounded bg-slate-900/90 px-2.5 py-1.5 text-[11px] text-slate-300">
                    <strong className="text-white">{d.team_code}</strong> on{" "}
                    <strong className="text-amber-300">{d.player_name}</strong>: {d.reason}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* 3. DEMAND ANALYTICS (%) */}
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

          {/* Demand vs Supply Table */}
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

          {/* Franchise-Specific Inspector */}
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

      {/* 4. PREDICTIONS & LEADERBOARD */}
      {activeTab === "predictions" && predictions && (
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="lg:col-span-5 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 space-y-2">
            <div className="text-xs font-semibold uppercase tracking-wider text-amber-400 flex items-center gap-1.5">
              <Award className="h-3.5 w-3.5" /> Prediction Leaderboard
            </div>
            <div className="space-y-1.5">
              {predictions.leaderboard.map((row, i) => (
                <div
                  key={row.participant_id}
                  className="flex items-center justify-between rounded-lg bg-slate-900/90 px-3 py-2 text-xs"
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
                No predictions yet. Use &ldquo;Predict Lot&rdquo; on any player in Coming Up Next before their lot opens!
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
      )}
    </div>
  );
};
