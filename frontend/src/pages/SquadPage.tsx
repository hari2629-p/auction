import React, { useState } from "react";
import { AlertTriangle, CheckCircle2, Shield } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import { formatMoney, roleBadgeClass } from "../lib/format";
import type { RoomState } from "../types";

interface SquadPageProps {
  room: RoomState;
  participantId: number;
}

export const SquadPage: React.FC<SquadPageProps> = ({ room, participantId }) => {
  const defaultTeamId =
    room.teams.find((t) => t.participant_id === participantId)?.id ?? room.teams[0]?.id;
  const [selectedId, setSelectedId] = useState<number>(defaultTeamId);

  const team = room.teams.find((t) => t.id === selectedId) ?? room.teams[0];
  if (!team) return null;

  const openers = team.purchases.filter((p) => p.is_opener).length;
  const finishers = team.purchases.filter((p) => p.is_finisher).length;
  const ppBowlers = team.purchases.filter((p) => p.powerplay_bowler).length;
  const deathBowlers = team.purchases.filter((p) => p.death_bowler).length;
  const spinners = team.purchases.filter((p) => p.sub_role === "spinner" || p.sub_role === "spin_ar").length;
  const wks = team.roles.WK || 0;
  const ars = team.roles.AR || 0;
  const bowlers = team.roles.BOWL || 0;

  const weaknesses: string[] = [];
  if (openers < 2) weaknesses.push("Insufficient opening batters (< 2).");
  if (wks < 1) weaknesses.push("Missing specialist wicketkeeper.");
  if (finishers < 1) weaknesses.push("Lack of finishing ability.");
  if (bowlers + ars < 5) weaknesses.push("Insufficient bowling options (< 5 bowlers/ARs).");
  if (ppBowlers < 1) weaknesses.push("Lack of powerplay bowling specialist.");
  if (deathBowlers < 1) weaknesses.push("Lack of death-over specialist.");
  if (spinners < 1) weaknesses.push("Missing front-line spinner / spin all-rounder.");
  if (ars < 1) weaknesses.push("Insufficient all-rounders for balance.");
  if (team.overseas_count > room.rules.max_overseas_in_squad) weaknesses.push("Too many overseas players.");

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

        <div className="flex flex-wrap gap-1.5">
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
          { label: "Total Players", val: `${team.squad_count}` },
          { label: "Vacant Slots", val: `${team.vacant_slots}` },
          { label: "Batters", val: `${team.roles.BAT || 0}` },
          { label: "Wicketkeepers", val: `${wks}` },
          { label: "All-Rounders", val: `${ars}` },
          { label: "Bowlers", val: `${bowlers}` },
          { label: "Overseas", val: `${team.overseas_count}/${room.rules.max_overseas_in_squad}` },
          { label: "Purse Left", val: formatMoney(team.remaining_purse, room.rules.currency), gold: true },
        ].map((kpi) => (
          <div key={kpi.label} className="broadcast-card p-3">
            <div className="text-[10px] uppercase tracking-wider text-slate-400">{kpi.label}</div>
            <div className={`font-display-num text-2xl font-bold mt-0.5 ${kpi.gold ? "text-amber-300" : "text-white"}`}>
              {kpi.val}
            </div>
          </div>
        ))}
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

          <div className="broadcast-card p-5 space-y-3">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-300">
              Weakness Analyzer
            </div>
            {weaknesses.length === 0 ? (
              <div className="flex items-center gap-2 text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg p-3">
                <CheckCircle2 className="w-4 h-4 shrink-0" /> Well-balanced squad! No major structural gaps detected.
              </div>
            ) : (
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
                        <div className="font-medium text-white flex items-center gap-1.5">
                          {p.full_name}
                          {p.is_overseas && (
                            <span className="px-1 rounded bg-amber-400/15 text-amber-300 text-[9px] font-bold">OS</span>
                          )}
                        </div>
                        <div className="text-[10px] text-slate-400">{p.nationality}</div>
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${roleBadgeClass(p.primary_role)}`}>
                          {p.primary_role}
                        </span>
                      </td>
                      <td className="py-2.5 pr-3 uppercase text-[10px] font-semibold text-slate-300">
                        {p.acquisition_type}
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
    </div>
  );
};
