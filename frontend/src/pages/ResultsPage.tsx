import React, { useEffect, useState } from "react";
import { Award, Bot, ClipboardList, Info, Play, Sliders, Trophy, Users } from "lucide-react";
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
import type { AuctionResultsPayload, EvaluatedTeam, TournamentSimulationPayload } from "../types";

interface ResultsPageProps {
  roomCode: string;
  onOpenLineup?: () => void;
}

export const ResultsPage: React.FC<ResultsPageProps> = ({ roomCode, onOpenLineup }) => {
  const [results, setResults] = useState<AuctionResultsPayload | null>(null);
  const [selectedTeamCode, setSelectedTeamCode] = useState<string | null>(null);
  const [inspectTab, setInspectTab] = useState<"xi" | "squad">("xi");
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>("average");
  const [wPerf, setWPerf] = useState(50);
  const [wBal, setWBal] = useState(30);
  const [wDep, setWDep] = useState(20);
  const [loading, setLoading] = useState(true);
  const [tourney, setTourney] = useState<TournamentSimulationPayload | null>(null);
  const [simBusy, setSimBusy] = useState(false);
  const [simCount, setSimCount] = useState<number>(10);
  const [scenarioMode, setScenarioMode] = useState<"realistic" | "dynamic" | "chaotic">("dynamic");
  const [selectedRunIdx, setSelectedRunIdx] = useState<number>(0);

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

  const runTournamentSim = async () => {
    setSimBusy(true);
    try {
      const res = await api.simulateTournament(roomCode, simCount, undefined, scenarioMode);
      setTourney(res);
      setSelectedRunIdx(0);
    } finally {
      setSimBusy(false);
    }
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
          <div className="mt-2 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-1.5 text-[11px] text-slate-400">
              <Info className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-400/80" />
              <span>{results.distinctions.disclaimer}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {onOpenLineup && (
                <button onClick={onOpenLineup} className="secondary-btn text-xs px-3.5 py-2 flex items-center gap-1.5 border-sky-500/40 text-sky-300">
                  <ClipboardList className="w-3.5 h-3.5" /> Manage Playing XI
                </button>
              )}
              <select
                value={scenarioMode}
                onChange={(e) => setScenarioMode(e.target.value as "realistic" | "dynamic" | "chaotic")}
                className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white"
                title="Scenario Volatility Mode"
              >
                <option value="realistic">Realistic Scenarios</option>
                <option value="dynamic">Dynamic Scenarios</option>
                <option value="chaotic">Chaotic Scenarios</option>
              </select>
              <select
                value={simCount}
                onChange={(e) => setSimCount(Number(e.target.value))}
                className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white"
              >
                <option value={1}>Single (1x)</option>
                <option value={5}>5 Realities</option>
                <option value={10}>10 Realities</option>
                <option value={25}>25 Realities</option>
                <option value={50}>50 Realities</option>
              </select>
              <button disabled={simBusy} onClick={runTournamentSim} className="gold-btn text-xs px-4 py-2 flex items-center gap-1.5">
                <Play className="w-3.5 h-3.5 fill-current" /> {simBusy ? "Simulating…" : `Simulate (${simCount}x)`}
              </button>
            </div>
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

      {/* Pre-Simulation Notice / Historical Reference */}
      {!tourney && (
        <div className="broadcast-card p-4 border border-amber-500/30 bg-amber-500/5 text-xs text-amber-200 flex items-center justify-between gap-3">
          <span>
            <strong>Simulated Tournament Awards:</strong> Awards will appear after tournament completion. Click <strong>Simulate</strong> above to generate dynamic, run-specific award winners and Value Index rankings.
          </span>
        </div>
      )}

      {/* Historical Season Stat Reference (Pre-Simulation) */}
      <div className="space-y-2">
        <div className="text-[11px] font-semibold uppercase tracking-widest text-slate-400">
          Historical Season Stat Reference (Actual IPL {results.season_year} Stats — Not Simulated Tournament Awards)
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {[
            { label: "Hist. Best Batter", p: results.awards.best_batter, sub: results.awards.best_batter?.stats.runs ? `${results.awards.best_batter.stats.runs} runs` : undefined },
            { label: "Hist. Best Bowler", p: results.awards.best_bowler, sub: results.awards.best_bowler?.stats.wickets ? `${results.awards.best_bowler.stats.wickets} wkts` : undefined },
            { label: "Hist. Best All-Rounder", p: results.awards.best_all_rounder, sub: results.awards.best_all_rounder?.perf_score ? `Score ${results.awards.best_all_rounder.perf_score}` : undefined },
            { label: "Hist. Value Buy", p: results.awards.best_value, sub: results.awards.best_value ? formatMoney(results.awards.best_value.price, results.currency) : undefined },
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
                <div className="text-xs text-slate-500">Insufficient data</div>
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
                          {t.squad_size}/15 min · {t.data_coverage_pct ?? 100}% stat coverage ({t.rated_players_count} rated, {t.estimated_count ?? 0} est.) {t.is_ai ? "• AI" : "• Human"}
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
                        <div>{p.perf_score !== null ? p.perf_score : "—"}</div>
                        <div className="text-[9px] text-slate-400 uppercase">
                          {p.rating_status || (p.rated ? "rated" : "estimated")}
                          {p.confidence !== undefined ? ` (${Math.round(p.confidence * 100)}%)` : ""}
                        </div>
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
              {inspected.strengths && inspected.strengths.length > 0 && (
                <div className="pt-2 space-y-1">
                  <div className="text-[11px] font-semibold text-emerald-300 uppercase">Strengths</div>
                  {inspected.strengths.map((s) => (
                    <div key={s} className="text-[11px] text-slate-300">• {s}</div>
                  ))}
                </div>
              )}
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

          {/* Comprehensive Franchise Season Report */}
          {inspected.season_report && (
            <div className="pt-5 border-t border-slate-800 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                  Franchise Season Report — {inspected.name}
                </div>
                <div className="flex items-center gap-2 text-[11px]">
                  <span className="px-2 py-0.5 rounded bg-indigo-500/20 text-indigo-300 border border-indigo-500/30">
                    Auction Efficiency: <strong>{inspected.season_report.auction_performance.auction_efficiency_score}</strong>
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
                    Retained Core: <strong>{inspected.season_report.auction_performance.retained_core_score}</strong>
                  </span>
                </div>
              </div>

              <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-1.5">
                  <div className="font-semibold text-amber-300 uppercase text-[10px] tracking-wider">1. Team Overview</div>
                  <div>Squad Size: <strong className="text-white">{inspected.season_report.team_overview.squad_size}</strong></div>
                  <div>Retained: <strong className="text-white">{inspected.season_report.team_overview.retained_count}</strong> · Auction: <strong className="text-white">{inspected.season_report.team_overview.auction_purchases_count}</strong> · RTM: <strong className="text-cyan-300">{inspected.season_report.team_overview.rtm_purchases_count}</strong></div>
                  <div>Spent: <strong className="text-white">{formatMoney(inspected.season_report.team_overview.total_spent, results.currency)}</strong> · Left: <strong className="text-amber-300">{formatMoney(inspected.season_report.team_overview.remaining_purse, results.currency)}</strong></div>
                  <div className="text-slate-400">
                    Roles: BAT {inspected.season_report.team_overview.role_distribution.BAT || 0} · BOWL {inspected.season_report.team_overview.role_distribution.BOWL || 0} · AR {inspected.season_report.team_overview.role_distribution.AR || 0} · WK {inspected.season_report.team_overview.role_distribution.WK || 0}
                  </div>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-1.5">
                  <div className="font-semibold text-sky-300 uppercase text-[10px] tracking-wider">2. Team Composition</div>
                  <div>Strongest: <strong className="text-emerald-300">{inspected.season_report.team_composition.strongest_department}</strong></div>
                  <div>Weakest: <strong className="text-amber-300">{inspected.season_report.team_composition.weakest_department}</strong></div>
                  <div>Bench Depth: <strong className="text-white">{inspected.season_report.team_composition.bench_strength} players</strong></div>
                  <div className="text-slate-400">
                    AR: {inspected.season_report.team_composition.all_rounder_coverage} · WK: {inspected.season_report.team_composition.wicketkeeper_options}
                  </div>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-1.5">
                  <div className="font-semibold text-emerald-300 uppercase text-[10px] tracking-wider">3. Auction Performance</div>
                  <div>Best Buy: <strong className="text-white">{inspected.season_report.auction_performance.best_buy?.full_name || "—"}</strong></div>
                  <div>Best Value: <strong className="text-emerald-300">{inspected.season_report.auction_performance.most_valuable_purchase?.full_name || "—"}</strong></div>
                  <div>Best RTM: <strong className="text-cyan-300">{inspected.season_report.auction_performance.best_rtm_decision?.full_name || "None"}</strong></div>
                  <div>Overpriced: <strong className="text-rose-300">{inspected.season_report.auction_performance.overpriced_purchase?.full_name || "—"}</strong></div>
                  <div className="text-[11px] text-slate-400">{inspected.season_report.auction_performance.most_important_improvement}</div>
                </div>

                <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-1.5">
                  <div className="font-semibold text-purple-300 uppercase text-[10px] tracking-wider">4. Season Performance</div>
                  {inspected.season_report.season_performance.actual_historical.available ? (
                    <div className="text-[11px] bg-slate-900/90 border border-slate-700 rounded p-1.5 space-y-0.5">
                      <div className="text-[9px] uppercase text-amber-400 font-bold">Actual IPL {results.season_year} Record</div>
                      <div>Pos #{inspected.season_report.season_performance.actual_historical.pos} ({inspected.season_report.season_performance.actual_historical.finish})</div>
                      <div>{inspected.season_report.season_performance.actual_historical.won}W-{inspected.season_report.season_performance.actual_historical.lost}L · {inspected.season_report.season_performance.actual_historical.points} pts</div>
                    </div>
                  ) : (
                    <div className="text-[11px] text-slate-500">Actual record unavailable</div>
                  )}
                  <div className="text-[10px] uppercase text-indigo-300 font-bold pt-1">Simulated Drafted Squad</div>
                  <div>Top Scorer: <strong className="text-white">{inspected.season_report.season_performance.simulated_squad_projection.top_run_scorer?.full_name || "—"}</strong></div>
                  <div>Top Wickets: <strong className="text-white">{inspected.season_report.season_performance.simulated_squad_projection.top_wicket_taker?.full_name || "—"}</strong></div>
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Multi-Scenario Simulation Analysis */}
      {results.scenario_analysis && (
        <div className="broadcast-panel p-6 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-indigo-400">
                Controlled Scenario Simulations (Simulated Projections)
              </div>
              <h3 className="font-display font-bold text-2xl text-white">How Rankings Shift Across Conditions</h3>
            </div>
            <span className="text-[11px] font-mono text-slate-400 bg-slate-900 border border-slate-800 px-2.5 py-1 rounded">
              Seed: {results.scenario_analysis.seed}
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            {results.scenario_analysis.scenarios.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedScenarioId(s.id)}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors ${
                  selectedScenarioId === s.id
                    ? "bg-indigo-500 text-white border-indigo-400"
                    : "bg-slate-900 text-slate-300 border-slate-700 hover:border-indigo-400/50"
                }`}
              >
                {s.name}
              </button>
            ))}
          </div>

          {(() => {
            const activeScen =
              results.scenario_analysis?.scenarios.find((s) => s.id === selectedScenarioId) ||
              results.scenario_analysis?.scenarios[0];
            if (!activeScen) return null;
            return (
              <div className="space-y-3">
                <p className="text-xs text-slate-300">
                  {activeScen.description} · Projected Winner:{" "}
                  <strong className="text-amber-300">{activeScen.projected_winner}</strong>
                </p>
                <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5">
                  {activeScen.rankings.map((r) => (
                    <div key={r.code} className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 flex items-center justify-between text-xs">
                      <div className="flex items-center gap-2">
                        <span className="font-display-num font-bold text-base text-slate-400">#{r.rank}</span>
                        <span className="w-2 h-5 rounded-sm" style={{ backgroundColor: r.primary_color }} />
                        <span className="font-semibold text-white">{r.code}</span>
                      </div>
                      <div className="text-right">
                        <div className="font-mono font-bold text-amber-300">{r.score}</div>
                        <div className={`text-[10px] ${r.delta_vs_baseline > 0 ? "text-emerald-400" : r.delta_vs_baseline < 0 ? "text-rose-400" : "text-slate-500"}`}>
                          {r.delta_vs_baseline > 0 ? `▲ +${r.delta_vs_baseline}` : r.delta_vs_baseline < 0 ? `▼ ${r.delta_vs_baseline}` : "—"}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })()}
        </div>
      )}

      {/* Simulated IPL Tournament Winner & Monte Carlo Projections */}
      {tourney && (
        <div className="broadcast-panel p-6 space-y-5 border-t-4 border-emerald-400">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-emerald-400">
                Simulated IPL {tourney.season_year} Tournament ({tourney.simulations_count} Runs)
              </div>
              <h3 className="font-display font-extrabold text-3xl text-white">
                Projected Champion: <span className="text-amber-300">{tourney.projected_champion}</span>
              </h3>
              <p className="text-xs text-slate-400 mt-0.5">{tourney.disclaimer}</p>
            </div>
            <div className="text-right text-xs font-mono text-slate-400 space-y-1">
              <div>Seed: {tourney.seed}</div>
              <div>Most Consistent: <strong className="text-emerald-300">{tourney.most_consistent_franchise}</strong> · Surprise: <strong className="text-sky-300">{tourney.biggest_surprise_franchise}</strong></div>
            </div>
          </div>

          {/* Monte Carlo Probabilities Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-3">Franchise</th>
                  <th className="py-2 pr-2 text-right">Win %</th>
                  <th className="py-2 pr-2 text-right">Playoff %</th>
                  <th className="py-2 pr-2 text-right">Exp Pos</th>
                  <th className="py-2 pr-2 text-right">Avg Pts</th>
                  <th className="py-2 pr-2 text-right">Exp W-L</th>
                  <th className="py-2 pr-2 text-right">Best / Worst</th>
                  <th className="py-2 text-right">XI Rating (vs Auto)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {tourney.probabilities.map((p) => (
                  <tr key={p.code}>
                    <td className="py-2 pr-3 font-semibold text-white">
                      {p.code} <span className="text-[10px] text-slate-400">({p.is_auto_xi ? "Auto XI" : "Manual XI"})</span>
                    </td>
                    <td className="py-2 pr-2 text-right font-bold text-amber-300">{p.win_probability}%</td>
                    <td className="py-2 pr-2 text-right text-emerald-300">{p.playoff_probability}%</td>
                    <td className="py-2 pr-2 text-right text-slate-200">{p.expected_position}</td>
                    <td className="py-2 pr-2 text-right text-slate-200">{p.avg_points}</td>
                    <td className="py-2 pr-2 text-right text-slate-300">{p.expected_wins}-{p.expected_losses}</td>
                    <td className="py-2 pr-2 text-right text-slate-400">#{p.best_finish} / #{p.worst_finish}</td>
                    <td className="py-2 text-right font-mono text-sky-300">
                      {p.xi_overall_rating} ({p.xi_delta_vs_auto >= 0 ? `+${p.xi_delta_vs_auto}` : p.xi_delta_vs_auto})
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Featured Playoffs & Sample Match Scorecards */}
          {tourney.playoffs.length > 0 && (
            <div className="space-y-2">
              <div className="text-xs font-semibold uppercase tracking-wider text-amber-400">Featured Simulation Playoffs</div>
              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
                {tourney.playoffs.map((m, i) => (
                  <div key={i} className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 space-y-1">
                    <div className="text-[10px] uppercase font-bold text-indigo-300">{m.stage} ({m.pitch} pitch)</div>
                    <div className="font-semibold text-white">{m.home_code} {m.home_score} vs {m.away_code} {m.away_score}</div>
                    <div className="text-emerald-300">{m.winner_code} won by {m.margin}</div>
                    <div className="text-[10px] text-slate-400">POTM: {m.player_of_the_match}</div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Lineup Impact Summary */}
          <div className="bg-slate-950/60 border border-slate-800 rounded-lg p-3 text-xs flex flex-wrap gap-x-6 gap-y-1 text-slate-300">
            <span>Best XI Lineup: <strong className="text-amber-300">{tourney.lineup_impact.best_performing_lineup}</strong></span>
            <span>Most Effective Batting: <strong className="text-sky-300">{tourney.lineup_impact.most_effective_batting}</strong></span>
            <span>Most Effective Bowling: <strong className="text-emerald-300">{tourney.lineup_impact.most_effective_bowling}</strong></span>
          </div>

          {/* Alternate Tournament Realities: Run-by-Run Inspector & Player Breakthroughs */}
          {tourney.runs && tourney.runs.length > 0 && (() => {
            const activeRun = tourney.runs[selectedRunIdx] || tourney.runs[0];
            return (
              <div className="pt-4 border-t border-slate-800 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-xs font-semibold uppercase tracking-widest text-indigo-400">
                      Alternate Realities Inspector ({tourney.runs.length} Runs)
                    </div>
                    <p className="text-[11px] text-slate-400">
                      Inspect individual simulation runs, tournament awards, and why each franchise won or lost.
                    </p>
                  </div>
                  <select
                    value={selectedRunIdx}
                    onChange={(e) => setSelectedRunIdx(Number(e.target.value))}
                    className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs text-white"
                  >
                    {tourney.runs.map((r, idx) => (
                      <option key={r.run_id} value={idx}>
                        Run #{r.run_id} — Champion: {r.champion_code}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Run Awards (Dynamic Simulated Results) */}
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2 text-xs">
                  {[
                    { label: "Champion", val: activeRun.champion_code || "Insufficient data" },
                    { label: "MVP", val: activeRun.awards?.mvp ? `${activeRun.awards.mvp.full_name} (${activeRun.awards.mvp.team_code} · ${activeRun.awards.mvp.points} pts)` : "Insufficient data" },
                    { label: "Best Batter", val: activeRun.awards?.best_batter ? `${activeRun.awards.best_batter.full_name} (${activeRun.awards.best_batter.runs}r · SR ${activeRun.awards.best_batter.strike_rate})` : "Insufficient data" },
                    { label: "Best Bowler", val: activeRun.awards?.best_bowler ? `${activeRun.awards.best_bowler.full_name} (${activeRun.awards.best_bowler.wickets}w · Econ ${activeRun.awards.best_bowler.economy})` : "Insufficient data" },
                    { label: "Best All-Rounder", val: activeRun.awards?.best_all_rounder ? `${activeRun.awards.best_all_rounder.full_name} (${activeRun.awards.best_all_rounder.runs}r/${activeRun.awards.best_all_rounder.wickets}w)` : "Insufficient data" },
                    { label: "Best Wicketkeeper", val: activeRun.awards?.best_wicketkeeper ? `${activeRun.awards.best_wicketkeeper.full_name} (${activeRun.awards.best_wicketkeeper.dismissals} dism)` : "Insufficient data" },
                    { label: "Best Finisher", val: activeRun.awards?.best_finisher ? `${activeRun.awards.best_finisher.full_name} (SR ${activeRun.awards.best_finisher.strike_rate})` : "Insufficient data" },
                    { label: "Emerging Player", val: activeRun.awards?.emerging_player ? `${activeRun.awards.emerging_player.full_name} (${activeRun.awards.emerging_player.team_code})` : "Insufficient data" },
                    { label: "Best Captaincy", val: activeRun.awards?.best_captaincy_impact ? `${activeRun.awards.best_captaincy_impact.full_name} (${activeRun.awards.best_captaincy_impact.wins}W)` : "Insufficient data" },
                    { label: "Most Consistent", val: activeRun.awards?.most_consistent_player ? `${activeRun.awards.most_consistent_player.full_name}` : "Insufficient data" },
                    { label: "Breakout Star", val: activeRun.awards?.breakout_player ? `${activeRun.awards.breakout_player.full_name} (${activeRun.awards.breakout_player.team_code})` : "Insufficient data" },
                    { label: "Underperformer", val: activeRun.awards?.biggest_underperformer ? `${activeRun.awards.biggest_underperformer.full_name}` : "Insufficient data" },
                  ].map((item) => (
                    <div key={item.label} className="bg-slate-950/70 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">{item.label}</div>
                      <div className="font-semibold text-white truncate mt-0.5">{item.val}</div>
                    </div>
                  ))}
                </div>

                {/* Best Value Buy (Performance-to-Price Value Index) & Top 5 Comparison */}
                {activeRun.awards?.best_value_buy && (
                  <div className="bg-slate-950/75 border border-emerald-500/30 rounded-xl p-4 space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <div className="text-[10px] uppercase font-bold text-emerald-400 tracking-wider">
                          Best Value Buy (Performance-to-Price Value Index)
                        </div>
                        <div className="text-base font-bold text-white mt-0.5">
                          {activeRun.awards.best_value_buy.full_name} ({activeRun.awards.best_value_buy.team_code}) — Purchased for{" "}
                          {formatMoney(activeRun.awards.best_value_buy.price, results.currency)}
                        </div>
                        <div className="text-[11px] text-slate-300">{activeRun.awards.best_value_buy.explanation}</div>
                      </div>
                      <div className="text-right">
                        <div className="text-[10px] uppercase text-slate-400">Value Index</div>
                        <div className="text-2xl font-extrabold text-emerald-300">
                          {activeRun.awards.best_value_buy.value_index}/100
                        </div>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2 pt-2 border-t border-slate-800/80">
                      {[
                        ["Value Batter", activeRun.awards.best_value_batter],
                        ["Value Bowler", activeRun.awards.best_value_bowler],
                        ["Value All-Rounder", activeRun.awards.best_value_all_rounder],
                        ["Value Uncapped", activeRun.awards.best_value_uncapped],
                        ["Biggest Bargain", activeRun.awards.biggest_bargain],
                        ["Exp. Underperformer", activeRun.awards.most_expensive_underperformer],
                      ].map(([lbl, obj]: any) => (
                        <div key={lbl} className="rounded bg-slate-900/90 p-2">
                          <div className="text-[10px] text-slate-400">{lbl}</div>
                          <div className="font-semibold text-white truncate">
                            {obj ? `${obj.full_name} (${obj.value_index})` : "Insufficient data"}
                          </div>
                        </div>
                      ))}
                    </div>

                    {activeRun.awards.top_5_value_buys && activeRun.awards.top_5_value_buys.length > 0 && (
                      <div className="overflow-x-auto pt-2 border-t border-slate-800/80">
                        <table className="w-full text-[11px]">
                          <thead>
                            <tr className="text-left text-slate-400 uppercase border-b border-slate-800">
                              <th className="py-1.5 pr-2">Player</th>
                              <th className="py-1.5 pr-2">Team</th>
                              <th className="py-1.5 pr-2">Role</th>
                              <th className="py-1.5 pr-2 text-right">Price</th>
                              <th className="py-1.5 pr-2 text-right">Perf Score</th>
                              <th className="py-1.5 pr-2 text-right">Matches</th>
                              <th className="py-1.5 text-right">Value Index</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-800/60">
                            {activeRun.awards.top_5_value_buys.map((vb: any) => (
                              <tr key={`${vb.full_name}-${vb.team_code}`}>
                                <td className="py-1.5 pr-2 font-semibold text-white">{vb.full_name}</td>
                                <td className="py-1.5 pr-2 text-amber-300">{vb.team_code}</td>
                                <td className="py-1.5 pr-2 text-slate-300">{vb.role} ({vb.acquisition_type})</td>
                                <td className="py-1.5 pr-2 text-right font-mono">{formatMoney(vb.purchase_price, results.currency)}</td>
                                <td className="py-1.5 pr-2 text-right text-sky-300">{vb.performance_score}</td>
                                <td className="py-1.5 pr-2 text-right text-slate-300">{vb.matches_played}</td>
                                <td className="py-1.5 text-right font-bold text-emerald-300">{vb.value_index}/100</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}

                {/* Tournament News & Scenario Events */}
                {activeRun.headlines && activeRun.headlines.length > 0 && (
                  <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 space-y-1.5 text-xs">
                    <div className="text-[10px] uppercase font-bold text-amber-400">
                      Tournament News &amp; Scenario Report ({activeRun.scenario_mode || tourney.scenario_mode || "dynamic"})
                    </div>
                    <div className="grid sm:grid-cols-2 gap-1.5">
                      {activeRun.headlines.map((hl, hi) => (
                        <div key={hi} className="text-slate-300 text-[11px]">• {hl}</div>
                      ))}
                    </div>
                    {activeRun.awards?.most_impactful_scenario && (
                      <div className="text-[11px] text-rose-300 pt-1 border-t border-slate-800/80">
                        <strong>Most Impactful Scenario:</strong> {activeRun.awards.most_impactful_scenario}
                      </div>
                    )}
                  </div>
                )}

                {/* Why Results Differ (Per-Franchise Explanations) */}
                <div className="grid sm:grid-cols-2 gap-2 text-xs">
                  {Object.entries(activeRun.team_narratives || {}).map(([code, msg]) => (
                    <div key={code} className="bg-slate-950/60 border border-slate-800 rounded-lg px-3 py-2 text-slate-300">
                      <strong className="text-amber-300">{code}:</strong> {msg}
                    </div>
                  ))}
                </div>

                {/* Player Performance Across Alternate Realities */}
                {tourney.player_realities && (
                  <div className="grid md:grid-cols-3 gap-3 text-xs">
                    <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 space-y-1">
                      <div className="text-[10px] uppercase font-bold text-amber-400">Most Frequent MVPs</div>
                      {tourney.player_realities.most_frequent_mvp.map((m) => (
                        <div key={m.name} className="flex justify-between text-slate-300">
                          <span>{m.name}</span><strong className="text-white">{m.count}x</strong>
                        </div>
                      ))}
                    </div>
                    <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 space-y-1">
                      <div className="text-[10px] uppercase font-bold text-emerald-400">Most Frequent Breakouts</div>
                      {tourney.player_realities.most_frequent_breakout.map((b) => (
                        <div key={b.name} className="flex justify-between text-slate-300">
                          <span>{b.name}</span><strong className="text-emerald-300">{b.count}x</strong>
                        </div>
                      ))}
                    </div>
                    <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 space-y-1">
                      <div className="text-[10px] uppercase font-bold text-sky-400">Largest Form Variation</div>
                      {tourney.player_realities.largest_variation.slice(0, 4).map((v) => (
                        <div key={v.name} className="flex justify-between text-slate-300">
                          <span>{v.name}</span><strong className="text-sky-300">{v.min_pts}–{v.max_pts}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })()}
        </div>
      )}

      {/* Actual Historical Standings (clearly separated from simulated results) */}
      {results.actual_season_standings && (
        <div className="broadcast-panel p-6 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                Actual Historical IPL {results.season_year} Standings (Real-World Record)
              </div>
              <p className="text-xs text-slate-400">
                Verified real-world tournament results — kept strictly separate from your simulated auction rankings above.
              </p>
            </div>
            <span className="text-xs text-emerald-300 font-semibold">
              Real Champion: {results.actual_season_standings.champion}
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-2">Pos</th>
                  <th className="py-2 pr-3">Team</th>
                  <th className="py-2 pr-2 text-right">P</th>
                  <th className="py-2 pr-2 text-right">W</th>
                  <th className="py-2 pr-2 text-right">L</th>
                  <th className="py-2 pr-2 text-right">Pts</th>
                  <th className="py-2 pr-2 text-right">NRR</th>
                  <th className="py-2 text-right">Finish</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {results.actual_season_standings.standings.map((row) => (
                  <tr key={row.code}>
                    <td className="py-2 pr-2 font-bold text-slate-300">{row.pos}</td>
                    <td className="py-2 pr-3 font-semibold text-white">{row.code}</td>
                    <td className="py-2 pr-2 text-right text-slate-300">{row.played}</td>
                    <td className="py-2 pr-2 text-right text-emerald-300">{row.won}</td>
                    <td className="py-2 pr-2 text-right text-rose-300">{row.lost}</td>
                    <td className="py-2 pr-2 text-right font-bold text-amber-300">{row.points}</td>
                    <td className="py-2 pr-2 text-right font-mono text-slate-300">{row.nrr}</td>
                    <td className="py-2 text-right text-slate-300">{row.finish}</td>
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
