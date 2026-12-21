import React, { useEffect, useState } from "react";
import { Award, Bot, Info, Sliders, Trophy, Users } from "lucide-react";
import {
  BarChart,
  Bar,
  ComposedChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from "recharts";
import { api } from "../api";
import { formatBreakdownLabel, formatMoney, roleBadgeClass } from "../lib/format";
import type { AuctionResultsPayload, EvaluatedTeam } from "../types";

interface ResultsPageProps {
  roomCode: string;
}

export const ResultsPage: React.FC<ResultsPageProps> = ({ roomCode }) => {
  const [results, setResults] = useState<AuctionResultsPayload | null>(null);
  const [selectedTeamCode, setSelectedTeamCode] = useState<string | null>(null);
  const [inspectTab, setInspectTab] = useState<"xi" | "squad">("xi");
  const [wPerf, setWPerf] = useState(50);
  const [wBal, setWBal] = useState(30);
  const [wDep, setWDep] = useState(20);
  const [loading, setLoading] = useState(true);

  const load = (weights?: { performance: number; balance: number; depth: number }) => {
    setLoading(true);
    api
      .getResults(roomCode, weights)
      .then((data) => {
        setResults(data);
        if (!selectedTeamCode && data.champion) {
          setSelectedTeamCode(data.champion.code);
        }
        setLoading(false);
      })
      .catch(() => setLoading(false));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [roomCode]);

  const applyWeights = () => {
    const sum = Math.max(1, wPerf + wBal + wDep);
    load({ performance: wPerf / sum, balance: wBal / sum, depth: wDep / sum });
  };

  if (loading && !results) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-16 text-center text-slate-400">
        Evaluating squads using actual historical statistics…
      </div>
    );
  }

  if (!results) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-16 text-center text-rose-400">
        Could not load auction results.
      </div>
    );
  }

  const inspected: EvaluatedTeam | undefined =
    results.rankings.find((t) => t.code === selectedTeamCode) || results.rankings[0];

  const chartData = results.rankings.map((t) => ({
    code: t.code,
    Performance: t.performance_score,
    Balance: t.balance_score,
    Depth: t.depth_score,
    Total: t.total_score,
    SpentDisplay: results.currency === "USD" ? Number((t.total_spent / 1000).toFixed(2)) : Number((t.total_spent / 100).toFixed(2)),
  }));

  const inspectedList = inspected ? (inspectTab === "xi" ? inspected.playing_xi : inspected.squad) : [];

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      {/* Champion Hero */}
      {results.champion && (
        <div
          className="broadcast-panel p-6 md:p-8 relative overflow-hidden"
          style={{ borderTop: `4px solid ${results.champion.primary_color}` }}
        >
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-amber-400">
                <Trophy className="w-4 h-4" /> IPL {results.season_year} Simulated Auction Champion
              </div>
              <h1 className="font-display font-extrabold text-5xl text-white leading-none">
                {results.champion.name}
              </h1>
              <div className="flex flex-wrap items-center gap-3 text-sm text-slate-300">
                <span>
                  Total Score: <strong className="text-amber-300">{results.champion.total_score}</strong>
                </span>
                <span>•</span>
                <span>
                  Spent: <strong className="text-white">{formatMoney(results.champion.total_spent, results.currency)}</strong>
                </span>
                <span>•</span>
                <span>Squad: {results.champion.squad_size} players</span>
                {results.champion.is_ai && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-xs font-semibold">
                    <Bot className="w-3 h-3" /> AI ({results.champion.ai_personality})
                  </span>
                )}
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5 shrink-0">
              {[
                { label: "Perf", val: results.champion.performance_score },
                { label: "Balance", val: results.champion.balance_score },
                { label: "Depth", val: results.champion.depth_score },
              ].map((m) => (
                <div key={m.label} className="bg-slate-950/80 border border-slate-800 rounded-xl px-4 py-3 text-center">
                  <div className="text-[10px] uppercase tracking-wider text-slate-400">{m.label}</div>
                  <div className="font-display-num text-3xl font-extrabold text-white">{m.val}</div>
                </div>
              ))}
            </div>
          </div>

          <div className="mt-5 pt-4 border-t border-slate-800 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-slate-300">
            <div>
              <span className="text-slate-400">Best Auction Squad:</span>{" "}
              <strong className="text-amber-300">{results.distinctions.best_auction_squad_name}</strong>
            </div>
            <div>
              <span className="text-slate-400">Best Projected Playing XI:</span>{" "}
              <strong className="text-sky-300">{results.distinctions.best_projected_xi_name}</strong>
            </div>
            <div>
              <span className="text-slate-400">Best Historical Stat Avg:</span>{" "}
              <strong className="text-emerald-300">{results.distinctions.best_historical_stats_name}</strong>
            </div>
          </div>
          <div className="mt-2 flex items-start gap-1.5 text-[11px] text-slate-400">
            <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-400/80" />
            <span>{results.distinctions.disclaimer}</span>
          </div>
        </div>
      )}

      {/* How Final Metrics Work */}
      <div className="broadcast-card p-4 space-y-3">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-amber-400">
          <Info className="w-4 h-4" /> How Final Metrics Are Calculated (0–100 Scale)
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
          <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
            <div className="font-semibold text-amber-300">
              Performance ({Math.round(results.weights.performance * 100)}%)
            </div>
            <p className="text-slate-400 leading-relaxed">
              Average actual-season stat rating of your Best Playing XI, scaled by how close your XI is to 11 players.
            </p>
          </div>
          <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
            <div className="font-semibold text-sky-300">
              Balance ({Math.round(results.weights.balance * 100)}%)
            </div>
            <p className="text-slate-400 leading-relaxed">
              Covers 10 squad roles: openers, middle order, finisher, WK, spin, powerplay/death bowling, all-rounders, and overseas cap.
            </p>
          </div>
          <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
            <div className="font-semibold text-emerald-300">
              Depth ({Math.round(results.weights.depth * 100)}%)
            </div>
            <p className="text-slate-400 leading-relaxed">
              Bench size &amp; backup role coverage beyond your Playing XI (targets a 15+ player squad).
            </p>
          </div>
          <div className="bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 space-y-1">
            <div className="font-semibold text-white">Total Score</div>
            <p className="text-slate-400 leading-relaxed">
              Weighted combination of Performance, Balance, and Depth. Adjust the sliders below to test custom weights.
            </p>
          </div>
        </div>
      </div>

      {/* Configurable scoring weights */}
      <div className="broadcast-card p-4 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
          <Sliders className="w-4 h-4 text-amber-400" /> Configurable Scoring Weights
        </div>
        <div className="flex flex-wrap items-center gap-5 text-xs">
          <label className="flex items-center gap-2">
            <span className="text-slate-300">Perf {Math.round(results.weights.performance * 100)}%</span>
            <input type="range" min={10} max={90} value={wPerf} onChange={(e) => setWPerf(Number(e.target.value))} className="accent-amber-400 w-24" />
          </label>
          <label className="flex items-center gap-2">
            <span className="text-slate-300">Balance {Math.round(results.weights.balance * 100)}%</span>
            <input type="range" min={5} max={70} value={wBal} onChange={(e) => setWBal(Number(e.target.value))} className="accent-sky-400 w-24" />
          </label>
          <label className="flex items-center gap-2">
            <span className="text-slate-300">Depth {Math.round(results.weights.depth * 100)}%</span>
            <input type="range" min={0} max={50} value={wDep} onChange={(e) => setWDep(Number(e.target.value))} className="accent-emerald-400 w-24" />
          </label>
          <button onClick={applyWeights} className="secondary-btn text-xs px-3 py-1.5">
            Recalculate Rankings
          </button>
        </div>
      </div>

      {/* Awards Grid */}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        {[
          { label: "Best Batter", p: results.awards.best_batter, sub: results.awards.best_batter?.stats.runs ? `${results.awards.best_batter.stats.runs} runs` : undefined },
          { label: "Best Bowler", p: results.awards.best_bowler, sub: results.awards.best_bowler?.stats.wickets ? `${results.awards.best_bowler.stats.wickets} wkts` : undefined },
          { label: "Best All-Rounder", p: results.awards.best_all_rounder, sub: results.awards.best_all_rounder?.perf_score ? `Score ${results.awards.best_all_rounder.perf_score}` : undefined },
          { label: "Best Value Buy", p: results.awards.best_value, sub: results.awards.best_value ? formatMoney(results.awards.best_value.price, results.currency) : undefined },
          { label: "Most Expensive Buy", p: results.awards.most_expensive, sub: results.awards.most_expensive ? formatMoney(results.awards.most_expensive.price, results.currency) : undefined },
          { label: "Biggest Auction Mistake", p: results.awards.biggest_mistake, sub: results.awards.biggest_mistake ? formatMoney(results.awards.biggest_mistake.price, results.currency) : undefined },
        ].map((card) => (
          <div key={card.label} className="broadcast-card p-4 space-y-1">
            <div className="text-[10px] uppercase tracking-widest text-amber-400 font-semibold flex items-center gap-1">
              <Award className="w-3 h-3" /> {card.label}
            </div>
            {card.p ? (
              <>
                <div className="font-semibold text-white text-sm">{card.p.full_name}</div>
                <div className="text-xs text-slate-400">
                  {card.p.team_code} · {card.sub || "Rated"}
                </div>
              </>
            ) : (
              <div className="text-xs text-slate-500">N/A (no rated data)</div>
            )}
          </div>
        ))}
        {results.awards.best_ai_strategy && (
          <div className="broadcast-card p-4 space-y-1 sm:col-span-2">
            <div className="text-[10px] uppercase tracking-widest text-indigo-400 font-semibold flex items-center gap-1">
              <Bot className="w-3 h-3" /> Best AI Strategy
            </div>
            <div className="font-semibold text-white text-sm">
              {results.awards.best_ai_strategy.team_name} ({results.awards.best_ai_strategy.ai_personality})
            </div>
            <div className="text-xs text-slate-400">Total Score {results.awards.best_ai_strategy.total_score}</div>
          </div>
        )}
      </div>

      {/* Rankings Table + Dual Analytics Charts */}
      <div className="grid lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 broadcast-panel p-5 overflow-x-auto">
          <h2 className="font-display font-bold text-2xl text-white mb-3">Final Franchise Rankings</h2>
          <table className="w-full text-xs">
            <thead>
              <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                <th className="py-2 pr-2">#</th>
                <th className="py-2 pr-3">Franchise</th>
                <th className="py-2 pr-2 text-right">Total</th>
                <th className="py-2 pr-2 text-right">Perf</th>
                <th className="py-2 pr-2 text-right">Bal</th>
                <th className="py-2 pr-2 text-right">Dep</th>
                <th className="py-2 text-right">Spent</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {results.rankings.map((t) => (
                <tr
                  key={t.code}
                  onClick={() => setSelectedTeamCode(t.code)}
                  className={`cursor-pointer transition-colors ${
                    inspected?.code === t.code ? "bg-amber-400/10" : "hover:bg-slate-900/60"
                  }`}
                >
                  <td className="py-2.5 pr-2 font-display-num font-bold text-base text-slate-300">{t.rank}</td>
                  <td className="py-2.5 pr-3">
                    <div className="flex items-center gap-2">
                      <span className="w-2.5 h-6 rounded-sm" style={{ backgroundColor: t.primary_color }} />
                      <div>
                        <div className="font-semibold text-white">{t.code}</div>
                        <div className="text-[10px] text-slate-400">
                          {t.squad_size}/15 min ({t.rated_players_count} rated) {t.is_ai ? "• AI" : "• Human"}
                        </div>
                      </div>
                    </div>
                  </td>
                  <td className="py-2.5 pr-2 text-right font-display-num font-bold text-lg text-amber-300">{t.total_score}</td>
                  <td className="py-2.5 pr-2 text-right text-slate-200">{t.performance_score}</td>
                  <td className="py-2.5 pr-2 text-right text-slate-200">{t.balance_score}</td>
                  <td className="py-2.5 pr-2 text-right text-slate-200">{t.depth_score}</td>
                  <td className="py-2.5 text-right font-mono text-slate-300">
                    {formatMoney(t.total_spent, results.currency)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="lg:col-span-5 space-y-4">
          <div className="broadcast-panel p-5 space-y-2">
            <h2 className="font-display font-bold text-xl text-white">Component Scores</h2>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis dataKey="code" stroke="#94a3b8" fontSize={11} />
                  <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="Performance" fill="#f5c542" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Balance" fill="#38bdf8" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="Depth" fill="#10b981" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="broadcast-panel p-5 space-y-2">
            <h2 className="font-display font-bold text-xl text-white">
              Spend ({results.currency === "USD" ? "$M" : "₹ Cr"}) vs Total Score
            </h2>
            <p className="text-[11px] text-slate-400">Spending more never guarantees a higher squad score.</p>
            <div className="h-48">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart data={chartData}>
                  <XAxis dataKey="code" stroke="#94a3b8" fontSize={11} />
                  <YAxis yAxisId="left" stroke="#94a3b8" fontSize={11} />
                  <YAxis yAxisId="right" orientation="right" domain={[0, 100]} stroke="#f5c542" fontSize={11} />
                  <Tooltip contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar yAxisId="left" dataKey="SpentDisplay" name={results.currency === "USD" ? "Spent ($M)" : "Spent (₹ Cr)"} fill="#475569" radius={[3, 3, 0, 0]} />
                  <Line yAxisId="right" type="monotone" dataKey="Total" name="Total Score" stroke="#f5c542" strokeWidth={2.5} dot={{ r: 3 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      </div>

      {/* Inspected Franchise Best Playing XI + Full Squad Toggle */}
      {inspected && (
        <div className="broadcast-panel p-6 space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-amber-400 flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5" /> Franchise Inspector &amp; Actual Season Stats
              </div>
              <h3 className="font-display font-extrabold text-3xl text-white mt-0.5">{inspected.name}</h3>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <div className="flex bg-slate-900 border border-slate-700 rounded-lg p-0.5 text-xs">
                <button
                  onClick={() => setInspectTab("xi")}
                  className={`px-3 py-1 rounded-md font-semibold transition-colors ${
                    inspectTab === "xi" ? "bg-amber-400 text-slate-950" : "text-slate-300 hover:text-white"
                  }`}
                >
                  Best Playing XI ({inspected.playing_xi.length})
                </button>
                <button
                  onClick={() => setInspectTab("squad")}
                  className={`px-3 py-1 rounded-md font-semibold transition-colors ${
                    inspectTab === "squad" ? "bg-amber-400 text-slate-950" : "text-slate-300 hover:text-white"
                  }`}
                >
                  Full Squad ({inspected.squad.length})
                </button>
              </div>
              <div className="text-xs text-slate-300 space-x-3">
                <span>OS in XI: <strong>{inspected.overseas_in_xi}</strong></span>
                <span>Purse Left: <strong className="text-amber-300">{formatMoney(inspected.remaining_purse, results.currency)}</strong></span>
              </div>
            </div>
          </div>

          <div className="grid lg:grid-cols-12 gap-6">
            <div className="lg:col-span-8 overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                    <th className="py-2 pr-2">#</th>
                    <th className="py-2 pr-3">Player</th>
                    <th className="py-2 pr-2">Role</th>
                    <th className="py-2 pr-2 text-right">Runs / SR</th>
                    <th className="py-2 pr-2 text-right">Wkts / Econ</th>
                    <th className="py-2 pr-2 text-right">Price</th>
                    <th className="py-2 text-right">Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {inspectedList.map((p, idx) => (
                    <tr key={p.purchase_id}>
                      <td className="py-2 pr-2 text-slate-400">{idx + 1}</td>
                      <td className="py-2 pr-3 font-medium text-white">
                        {p.full_name} {p.is_overseas && <span className="text-[9px] text-amber-300 ml-1">OS</span>}
                        <span className="text-[10px] text-slate-500 ml-1.5 uppercase">{p.acquisition_type}</span>
                      </td>
                      <td className="py-2 pr-2">
                        <span className={`px-1.5 py-0.5 rounded border text-[10px] ${roleBadgeClass(p.role)}`}>{p.role}</span>
                      </td>
                      <td className="py-2 pr-2 text-right text-slate-300">
                        {p.stats.runs !== null ? `${p.stats.runs}${p.stats.strike_rate ? ` (${p.stats.strike_rate})` : ""}` : "—"}
                      </td>
                      <td className="py-2 pr-2 text-right text-slate-300">
                        {p.stats.wickets !== null ? `${p.stats.wickets}${p.stats.economy ? ` (${p.stats.economy})` : ""}` : "—"}
                      </td>
                      <td className="py-2 pr-2 text-right font-mono text-slate-300">{formatMoney(p.price, results.currency)}</td>
                      <td className="py-2 text-right font-semibold text-amber-300">
                        {p.perf_score !== null ? p.perf_score : "Unrated"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {inspectTab === "xi" && inspected.impact_sub && (
                <div className="mt-3 text-xs bg-cyan-500/10 border border-cyan-500/30 text-cyan-200 px-3 py-2 rounded-lg">
                  <strong>Recommended Impact Sub:</strong> {inspected.impact_sub.full_name} ({inspected.impact_sub.role})
                </div>
              )}
            </div>

            <div className="lg:col-span-4 space-y-3">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">Balance Breakdown</div>
              <div className="space-y-2">
                {Object.entries(inspected.balance_breakdown).map(([k, v]) => (
                  <div key={k} className="space-y-1">
                    <div className="flex justify-between text-[11px]">
                      <span className="text-slate-300">{formatBreakdownLabel(k)}</span>
                      <span className="font-semibold text-white">{v}</span>
                    </div>
                    <div className="h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div className="h-full bg-amber-400 rounded-full" style={{ width: `${Math.min(100, v)}%` }} />
                    </div>
                  </div>
                ))}
              </div>
              {inspected.weaknesses.length > 0 && (
                <div className="pt-2 space-y-1">
                  <div className="text-[11px] font-semibold text-amber-300 uppercase">Weaknesses</div>
                  {inspected.weaknesses.map((w) => (
                    <div key={w} className="text-[11px] text-slate-400">• {w}</div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
