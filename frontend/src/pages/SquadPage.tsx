import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Compass, Shield, TrendingUp } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
  PieChart,
  Pie,
  Legend,
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
} from "recharts";
import { formatMoney, roleBadgeClass } from "../lib/format";
import { PlayerProfileModal } from "../components/PlayerProfileModal";
import type { AppScreen, RoomState } from "../types";

interface SquadPageProps {
  room: RoomState;
  participantId: number;
  onNavigate?: (s: AppScreen) => void;
}

export const SquadPage: React.FC<SquadPageProps> = ({ room, participantId, onNavigate }) => {
  const defaultTeamId =
    room.teams.find((t) => t.participant_id === participantId)?.id ?? room.teams[0]?.id;
  const [selectedId, setSelectedId] = useState<number>(defaultTeamId);
  const [profilePlayerId, setProfilePlayerId] = useState<number | null>(null);

  const team = room.teams.find((t) => t.id === selectedId) ?? room.teams[0];
  if (!team) return null;

  const openers = team.budget_analysis?.acquired_by_role?.OPENER ?? team.purchases.filter((p) => p.is_opener).length;
  const middleOrder = team.budget_analysis?.acquired_by_role?.MIDDLE_ORDER ?? team.purchases.filter((p) => (p.primary_role === "BAT" || p.primary_role === "WK") && !p.is_opener).length;
  const finishers = team.budget_analysis?.acquired_by_role?.FINISHER ?? team.purchases.filter((p) => p.is_finisher).length;
  const ppBowlers = team.purchases.filter((p) => p.powerplay_bowler).length;
  const deathBowlers = team.purchases.filter((p) => p.death_bowler).length;
  const spinners = team.purchases.filter((p) => p.sub_role === "spinner" || p.sub_role === "spin_ar").length;
  const wks = team.roles.WK || 0;
  const ars = team.roles.AR || 0;
  const bowlers = team.roles.BOWL || 0;
  const batters = team.roles.BAT || 0;
  const domesticCount = team.squad_count - team.overseas_count;
  const remainingOsSlots = Math.max(0, room.rules.max_overseas_in_squad - team.overseas_count);
  const minTarget = room.settings.effective_min_squad || 15;
  const remainingNeededForMin = Math.max(0, minTarget - team.squad_count);
  const minBase = room.rules.currency === "USD" ? 75 : 30;
  const recommendedReserve = remainingNeededForMin * minBase;
  const spendPct = team.starting_purse > 0 ? Math.min(100, Math.round((team.spent / team.starting_purse) * 100)) : 0;
  const completenessPct = Math.min(100, Math.round((team.squad_count / minTarget) * 100));
  const benchStrength = Math.max(0, team.squad_count - 11);

  const weaknesses: string[] = [];
  const strengths: string[] = [];
  const recommendations: string[] = [];
  const strategyTips: string[] = [];

  if (openers >= 2) strengths.push(`Strong opening depth (${openers} openers).`);
  else {
    weaknesses.push("Insufficient opening batters (< 2).");
    recommendations.push("Prioritize an opening batter to stabilize the top order.");
  }
  if (middleOrder >= 2) strengths.push(`Solid middle-order batting (${middleOrder} options).`);
  else recommendations.push("Add middle-order batting depth to anchor innings.");

  if (wks >= 1) strengths.push(`Wicketkeeping covered (${wks} WK${wks > 1 ? "s" : ""}).`);
  else {
    weaknesses.push("Missing specialist wicketkeeper.");
    recommendations.push("You need a specialist wicketkeeper immediately.");
  }
  if (wks === 1 && team.squad_count >= 10) {
    recommendations.push("Consider adding a backup wicketkeeping option for squad depth.");
  }

  if (finishers >= 1) strengths.push(`Finishing firepower available (${finishers} finisher${finishers > 1 ? "s" : ""}).`);
  else {
    weaknesses.push("Lack of finishing ability.");
    recommendations.push("Your team lacks a reliable lower-middle-order finisher.");
  }

  if (bowlers + ars >= 5) strengths.push(`Healthy bowling volume (${bowlers + ars} bowling options).`);
  else {
    weaknesses.push("Insufficient bowling options (< 5 bowlers/ARs).");
    recommendations.push("Your squad needs more bowling options to cover 20 overs reliably.");
  }

  if (ppBowlers < 1) {
    weaknesses.push("Lack of powerplay bowling specialist.");
    recommendations.push("Target a new-ball / powerplay bowling specialist.");
  }
  if (deathBowlers < 1) {
    weaknesses.push("Lack of death-over specialist.");
    recommendations.push("Your pace attack needs a specialist death bowler.");
  }
  if (spinners < 1) {
    weaknesses.push("Missing front-line spinner / spin all-rounder.");
    recommendations.push("You have limited spin-bowling options; prioritize a front-line spinner.");
  }
  if (ars < 1) {
    weaknesses.push("Insufficient all-rounders for balance.");
    recommendations.push("Add at least 1–2 all-rounders for Playing XI flexibility.");
  }
  if (team.overseas_count > room.rules.max_overseas_in_squad) {
    weaknesses.push("Too many overseas players.");
  }

  if (remainingOsSlots <= 1 && remainingNeededForMin > 0) {
    strategyTips.push("Your overseas slots are nearly full. Prioritize domestic players for remaining positions.");
  } else if (remainingOsSlots >= 3) {
    strategyTips.push(`You still have ${remainingOsSlots} overseas slots open for high-impact foreign roles.`);
  }
  if (remainingNeededForMin > 0) {
    const avgPerSlot = team.remaining_purse / remainingNeededForMin;
    strategyTips.push(
      `Reserve at least ${formatMoney(recommendedReserve, room.rules.currency)} for ${remainingNeededForMin} remaining minimum slot(s) (~${formatMoney(avgPerSlot, room.rules.currency)}/slot available).`
    );
    if (avgPerSlot < minBase * 2.5) {
      strategyTips.push("Your remaining purse is tight relative to open slots — focus on base-price value picks.");
    } else {
      strategyTips.push("Your purse allows targeting a marquee upgrade in your weakest department.");
    }
  } else {
    strategyTips.push(`Minimum ${minTarget}-player squad met! Remaining purse can be used selectively for high-value backups.`);
  }

  const radarData = [
    { metric: "Openers", score: Math.min(100, openers * 50) },
    { metric: "Middle", score: Math.min(100, middleOrder * 50) },
    { metric: "Finishers", score: Math.min(100, finishers * 60) },
    { metric: "WK", score: Math.min(100, wks * 80) },
    { metric: "All-Round", score: Math.min(100, ars * 50) },
    { metric: "Pace/PP/Death", score: Math.min(100, (ppBowlers + deathBowlers) * 35) },
    { metric: "Spin", score: Math.min(100, spinners * 60) },
  ];

  const chartData = [
    { role: "BAT", count: team.roles.BAT || 0, color: "#38bdf8" },
    { role: "WK", count: team.roles.WK || 0, color: "#f5c542" },
    { role: "AR", count: team.roles.AR || 0, color: "#a855f7" },
    { role: "BOWL", count: team.roles.BOWL || 0, color: "#10b981" },
  ];

  const retained = team.purchases.filter((p) => p.acquisition_type === "retained" || p.acquisition_type === "draft");
  const bought = team.purchases.filter((p) => p.acquisition_type === "auction" || p.acquisition_type === "rtm");

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-4">
        <div>
          <h1 className="font-display font-extrabold text-4xl text-white">
            SQUAD <span className="text-amber-400">MANAGEMENT</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Inspect role distribution, purse utilization, overseas caps, and squad weaknesses for every franchise.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          {room.status === "completed" && onNavigate && (
            <button
              onClick={() => onNavigate("lineup")}
              className="gold-btn text-xs px-3 py-1.5 mr-2"
            >
              Manage Playing XI →
            </button>
          )}
          {room.teams.map((t) => (
            <button
              key={t.id}
              onClick={() => setSelectedId(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold border transition-colors ${
                t.id === team.id
                  ? "bg-amber-400 text-slate-950 border-amber-300"
                  : "bg-slate-900 text-slate-300 border-slate-700 hover:border-slate-500"
              }`}
            >
              {t.code} ({t.squad_count})
            </button>
          ))}
        </div>
      </div>

      {/* KPI Strip */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 gap-2.5">
        {[
          { label: "Total Players", val: `${team.squad_count}/${minTarget} min` },
          { label: "Domestic / OS", val: `${domesticCount} / ${team.overseas_count}` },
          { label: "OS Slots Left", val: `${remainingOsSlots}/${room.rules.max_overseas_in_squad}` },
          { label: "XI OS Limit", val: `${room.rules.max_overseas_in_xi}` },
          { label: "BAT / WK", val: `${batters} / ${wks}` },
          { label: "AR / BOWL", val: `${ars} / ${bowlers}` },
          { label: "Bench Depth", val: `${benchStrength}` },
          { label: "Purse Left", val: formatMoney(team.remaining_purse, room.rules.currency), gold: true },
        ].map((kpi) => (
          <div key={kpi.label} className="broadcast-card p-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">{kpi.label}</div>
            <div className={`font-display-num text-xl font-bold mt-0.5 ${kpi.gold ? "text-amber-300" : "text-white"}`}>
              {kpi.val}
            </div>
          </div>
        ))}
      </div>

      {/* Specialist & Purse Utilization Bars */}
      <div className="grid md:grid-cols-3 gap-4">
        <div className="broadcast-card p-4 space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-400 uppercase tracking-wider">Squad Completeness</span>
            <strong className="text-white">{completenessPct}% ({team.squad_count}/{minTarget})</strong>
          </div>
          <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-emerald-400 rounded-full" style={{ width: `${completenessPct}%` }} />
          </div>
          <div className="text-[11px] text-slate-400">
            Openers: {openers} · Middle: {middleOrder} · Finishers: {finishers}
          </div>
        </div>

        <div className="broadcast-card p-4 space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-400 uppercase tracking-wider">Purse Utilization</span>
            <strong className="text-amber-300">{spendPct}% spent</strong>
          </div>
          <div className="h-2 bg-slate-800 rounded-full overflow-hidden">
            <div className="h-full bg-amber-400 rounded-full" style={{ width: `${spendPct}%` }} />
          </div>
          <div className="text-[11px] text-slate-400">
            Spent {formatMoney(team.spent, room.rules.currency)} of {formatMoney(team.starting_purse, room.rules.currency)}
          </div>
        </div>

        <div className="broadcast-card p-4 space-y-2">
          <div className="flex justify-between text-xs">
            <span className="text-slate-400 uppercase tracking-wider">Bowling Phase Coverage</span>
            <strong className="text-sky-300">{bowlers + ars} options</strong>
          </div>
          <div className="text-xs text-slate-300 pt-1">
            Powerplay: <strong>{ppBowlers}</strong> · Spin: <strong>{spinners}</strong> · Death: <strong>{deathBowlers}</strong>
          </div>
          <div className="text-[11px] text-slate-400">
            Overseas Cap: {team.overseas_count}/{room.rules.max_overseas_in_squad} squad · {room.rules.max_overseas_in_xi} XI max
          </div>
        </div>
      </div>

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Composition chart + Weakness analysis */}
        <div className="lg:col-span-5 space-y-4">
          <div className="broadcast-panel p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-amber-400" /> {team.name} — Role Balance
            </div>
            <div className="h-52">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData}>
                  <XAxis dataKey="role" stroke="#94a3b8" fontSize={12} />
                  <YAxis allowDecimals={false} stroke="#94a3b8" fontSize={12} />
                  <Tooltip
                    contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }}
                  />
                  <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                    {chartData.map((d) => (
                      <Cell key={d.role} fill={d.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="broadcast-panel p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-1.5">
              <Compass className="w-3.5 h-3.5 text-sky-400" /> Purse Allocation &amp; Safe Budget
            </div>
            {team.budget_analysis ? (
              <div className="space-y-3">
                <div className="h-48">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={[
                          { name: "Spent", value: Math.max(0.01, team.budget_analysis.spent), color: "#64748b" },
                          { name: "Min Reserve", value: Math.max(0.01, team.budget_analysis.minimum_reserve), color: "#f59e0b" },
                          { name: "Safe Bidding Budget", value: Math.max(0.01, team.budget_analysis.safe_bidding_budget), color: "#10b981" },
                        ]}
                        dataKey="value"
                        nameKey="name"
                        innerRadius={45}
                        outerRadius={72}
                        paddingAngle={3}
                      >
                        <Cell fill="#64748b" />
                        <Cell fill="#f59e0b" />
                        <Cell fill="#10b981" />
                      </Pie>
                      <Tooltip
                        formatter={(v: number) => formatMoney(v, room.rules.currency)}
                        contentStyle={{ backgroundColor: "#0c1322", border: "1px solid #334155", borderRadius: 8, color: "#fff" }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
                <div className="grid grid-cols-3 gap-2 text-center text-[11px]">
                  <div className="bg-slate-950/70 border border-slate-800 rounded p-2">
                    <div className="text-slate-400">Spent</div>
                    <div className="font-bold text-slate-200">{formatMoney(team.budget_analysis.spent, room.rules.currency)}</div>
                  </div>
                  <div className="bg-slate-950/70 border border-slate-800 rounded p-2">
                    <div className="text-slate-400">Min Reserve</div>
                    <div className="font-bold text-amber-300">{formatMoney(team.budget_analysis.minimum_reserve, room.rules.currency)}</div>
                  </div>
                  <div className="bg-slate-950/70 border border-slate-800 rounded p-2">
                    <div className="text-slate-400">Safe Budget</div>
                    <div className="font-bold text-emerald-300">{formatMoney(team.budget_analysis.safe_bidding_budget, room.rules.currency)}</div>
                  </div>
                </div>
              </div>
            ) : null}
          </div>

          <div className="broadcast-panel p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-1.5">
              <Compass className="w-3.5 h-3.5 text-sky-400" /> Squad Balance Radar
            </div>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={radarData}>
                  <PolarGrid stroke="#334155" />
                  <PolarAngleAxis dataKey="metric" stroke="#94a3b8" fontSize={10} />
                  <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
                  <Radar dataKey="score" stroke="#f5c542" fill="#f5c542" fillOpacity={0.35} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="broadcast-card p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-indigo-300 flex items-center gap-1.5">
              <TrendingUp className="w-3.5 h-3.5" /> Strategic Role Recommendations
            </div>
            {recommendations.length === 0 ? (
              <div className="flex items-center gap-2 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-3">
                <CheckCircle2 className="w-4 h-4 shrink-0" /> Well-balanced squad! Focus on high-value backups.
              </div>
            ) : (
              <div className="space-y-1.5">
                {recommendations.map((rec) => (
                  <div key={rec} className="text-xs text-slate-200 bg-indigo-500/10 border border-indigo-500/25 rounded-lg p-2.5">
                    • {rec}
                  </div>
                ))}
              </div>
            )}
            <div className="pt-2 border-t border-slate-800 space-y-1">
              <div className="text-[10px] uppercase tracking-wider text-amber-400 font-semibold">Actionable Tips</div>
              {strategyTips.map((tip) => (
                <div key={tip} className="text-[11px] text-slate-300">→ {tip}</div>
              ))}
            </div>
          </div>

          <div className="broadcast-card p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300">
              Strengths &amp; Gaps
            </div>
            {strengths.map((s) => (
              <div key={s} className="flex items-start gap-2 text-xs text-emerald-200 bg-emerald-500/10 border border-emerald-500/25 rounded-lg p-2">
                <CheckCircle2 className="w-3.5 h-3.5 shrink-0 mt-0.5 text-emerald-400" />
                <span>{s}</span>
              </div>
            ))}
            {weaknesses.length > 0 && (
              <div className="space-y-2">
                {weaknesses.map((w) => (
                  <div key={w} className="flex items-start gap-2 text-xs text-amber-200 bg-amber-500/10 border border-amber-500/25 rounded-lg p-2.5">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-400" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Squad Table */}
        <div className="lg:col-span-7 broadcast-panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-display font-bold text-2xl text-white">
              {team.name} Squad ({team.purchases.length})
            </h2>
            <span className="text-xs text-slate-400">
              Retained/Draft: {retained.length} · Auction/RTM: {bought.length}
            </span>
          </div>

          {team.purchases.length === 0 ? (
            <div className="py-12 text-center text-slate-500 text-sm">No players acquired yet.</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                    <th className="py-2 pr-3">Player</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Type</th>
                    <th className="py-2 pr-3">Skills</th>
                    <th className="py-2 text-right">Price</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {team.purchases.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-900/50">
                      <td className="py-2.5 pr-3">
                        <button
                          onClick={() => setProfilePlayerId(p.player_id)}
                          className="font-medium text-white hover:text-amber-300 flex items-center gap-1.5 text-left"
                          title="View Global Cricket Profile"
                        >
                          {p.full_name}
                          {p.is_overseas && (
                            <span className="px-1 rounded bg-amber-400/15 text-amber-300 text-[9px] font-bold">OS</span>
                          )}
                        </button>
                        <div className="text-[10px] text-slate-400">{p.nationality}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${roleBadgeClass(p.primary_role)}`}>
                          {p.primary_role}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 uppercase text-[10px] font-semibold text-slate-300">
                        {p.acquisition_type === "rtm" && p.highest_bidding_team_code
                          ? `RTM (bid: ${p.highest_bidding_team_code})`
                          : p.acquisition_type === "ai_auto"
                          ? "AI AUTO"
                          : p.acquisition_type}
                      </td>
                      <td className="py-2.5 pr-3 text-[10px] text-slate-400">
                        {[
                          p.is_opener && "Opener",
                          p.is_finisher && "Finisher",
                          p.powerplay_bowler && "PP",
                          p.death_bowler && "Death",
                        ]
                          .filter(Boolean)
                          .join(" · ") || "—"}
                      </td>
                      <td className="py-2.5 text-right font-mono font-semibold text-amber-300">
                        {formatMoney(p.price, room.rules.currency)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Live Squad Role Tracker (Multi-Role Availability vs XI Allocation) */}
      {team.budget_analysis?.role_tracker && (
        <div className="broadcast-panel p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                Live Squad Role Tracker — {team.code}
              </div>
              <p className="text-[11px] text-slate-400">
                Squad Availability counts multi-role players across every position they can play without duplicating squad size. Selected XI Allocation counts each player once.
              </p>
            </div>
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-semibold ${
                team.budget_analysis.can_construct_valid_xi
                  ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                  : "bg-amber-500/15 text-amber-300 border border-amber-500/30"
              }`}
            >
              {team.budget_analysis.can_construct_valid_xi ? "Valid Playing XI Ready" : "Needs More Coverage for XI"}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Role</th>
                  <th className="py-2 pr-2 text-right">Squad Available</th>
                  <th className="py-2 pr-2 text-right">Required</th>
                  <th className="py-2 pr-2 text-right">Remaining</th>
                  <th className="py-2 pr-2 text-right">In Selected XI</th>
                  <th className="py-2 text-right">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {team.budget_analysis.role_tracker.map((r) => {
                  const xiCnt = team.budget_analysis?.xi_role_allocation?.[r.key] ?? 0;
                  return (
                    <tr key={r.key}>
                      <td className="py-2 pr-3 text-[11px] text-slate-400">{r.category}</td>
                      <td className="py-2 pr-3 font-medium text-white">{r.label}</td>
                      <td className="py-2 pr-2 text-right font-semibold text-sky-300">{r.available}</td>
                      <td className="py-2 pr-2 text-right text-slate-300">{r.required}</td>
                      <td className="py-2 pr-2 text-right font-semibold text-amber-300">{r.remaining}</td>
                      <td className="py-2 pr-2 text-right text-slate-300">{xiCnt}</td>
                      <td className="py-2 text-right">
                        <span
                          className={`rounded px-2 py-0.5 text-[10px] font-semibold uppercase ${
                            r.status === "satisfied"
                              ? "bg-emerald-500/15 text-emerald-300"
                              : r.status === "low_depth"
                              ? "bg-amber-500/15 text-amber-300"
                              : "bg-red-500/15 text-red-300"
                          }`}
                        >
                          {r.status.replace("_", " ")}
                        </span>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {team.budget_analysis.flexible_players && team.budget_analysis.flexible_players.length > 0 && (
            <div className="pt-2 border-t border-slate-800">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 mb-2">
                Multi-Role Flexible Players ({team.budget_analysis.flexible_players.length})
              </div>
              <div className="flex flex-wrap gap-2">
                {team.budget_analysis.flexible_players.map((fp) => (
                  <span
                    key={fp.season_player_id}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] text-slate-200"
                  >
                    <strong>{fp.full_name}</strong>: {fp.covers_roles.join(" + ")}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* AI Auction Intelligence Dashboard */}
      {room.ai_intelligence && room.ai_intelligence.length > 0 && (
        <div className="broadcast-panel p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="text-xs font-semibold uppercase tracking-widest text-indigo-400">
              AI Auction Intelligence Dashboard
            </div>
            <span className="text-[11px] text-slate-400">
              Tracks AI purse utilization, completion reserves, unfilled roles, and spending efficiency.
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-3">AI Franchise</th>
                  <th className="py-2 pr-2 text-right">Squad</th>
                  <th className="py-2 pr-2 text-right">Spent</th>
                  <th className="py-2 pr-2 text-right">Purse Left</th>
                  <th className="py-2 pr-2 text-right">Min Reserve</th>
                  <th className="py-2 pr-2 text-right">Safe Budget</th>
                  <th className="py-2 pr-3">Unfilled Roles</th>
                  <th className="py-2 text-right">Efficiency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {room.ai_intelligence.map((ai) => (
                  <tr key={ai.auction_team_id}>
                    <td className="py-2 pr-3 font-semibold text-white">
                      {ai.code} <span className="text-[10px] text-slate-400">({ai.ai_personality})</span>
                    </td>
                    <td className="py-2 pr-2 text-right text-slate-200">{ai.squad_size} ({ai.remaining_slots} left)</td>
                    <td className="py-2 pr-2 text-right font-mono text-slate-300">{formatMoney(ai.spent, room.rules.currency)}</td>
                    <td className="py-2 pr-2 text-right font-mono text-amber-300">{formatMoney(ai.remaining_purse, room.rules.currency)}</td>
                    <td className="py-2 pr-2 text-right font-mono text-slate-400">{formatMoney(ai.minimum_reserve, room.rules.currency)}</td>
                    <td className="py-2 pr-2 text-right font-mono text-emerald-300">{formatMoney(ai.safe_bidding_budget, room.rules.currency)}</td>
                    <td className="py-2 pr-3 text-[11px] text-slate-300">{ai.unfilled_roles.join(", ") || "All covered"}</td>
                    <td className="py-2 text-right font-bold text-sky-300">{ai.spending_efficiency}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <PlayerProfileModal playerId={profilePlayerId} onClose={() => setProfilePlayerId(null)} />
    </div>
  );
};
