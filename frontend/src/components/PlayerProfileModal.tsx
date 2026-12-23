import React, { useEffect, useState } from "react";
import { AlertTriangle, ExternalLink, Globe, ShieldCheck, X } from "lucide-react";
import { api } from "../api";
import { PlayerAvatar } from "./PlayerAvatar";

interface Props {
  playerId: number | null;
  onClose: () => void;
}

const FORMAT_TABS = [
  { key: "ipl_career", label: "IPL Career" },
  { key: "ipl_season", label: "IPL Seasons" },
  { key: "t20i", label: "T20I" },
  { key: "odi", label: "ODI" },
  { key: "test", label: "Test" },
  { key: "domestic_t20", label: "Domestic T20" },
  { key: "domestic_other", label: "Other Domestic" },
];

const fmtVal = (v: number | string | null | undefined) => (v === null || v === undefined ? "N/A" : String(v));

export const PlayerProfileModal: React.FC<Props> = ({ playerId, onClose }) => {
  const [data, setData] = useState<Awaited<ReturnType<typeof api.getPlayerProfile>> | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState("ipl_career");

  useEffect(() => {
    if (!playerId) return;
    setLoading(true);
    setError(null);
    api
      .getPlayerProfile(playerId)
      .then((res) => {
        setData(res);
        const firstNonEmpty = FORMAT_TABS.find((t) => (res.stats_by_format[t.key] || []).length > 0);
        if (firstNonEmpty) setTab(firstNonEmpty.key);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load player profile"))
      .finally(() => setLoading(false));
  }, [playerId]);

  if (!playerId) return null;

  const records = data?.stats_by_format[tab] || [];

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="relative max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-700 bg-slate-900 p-6 shadow-2xl">
        <button
          onClick={onClose}
          className="absolute right-4 top-4 rounded-lg bg-slate-800 p-2 text-slate-400 hover:bg-slate-700 hover:text-white"
        >
          <X className="h-4 w-4" />
        </button>

        {loading && <div className="py-12 text-center text-sm text-slate-400">Loading global cricket profile...</div>}
        {error && <div className="py-8 text-center text-sm text-red-400">{error}</div>}

        {data && !loading && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-4 border-b border-slate-800 pb-4">
              <PlayerAvatar
                name={data.player.full_name}
                role={data.player.primary_role}
                size="lg"
              />
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-xl font-bold text-white">{data.player.full_name}</h3>
                  <span className="rounded bg-amber-500/20 px-2 py-0.5 text-xs font-semibold text-amber-300">
                    {data.player.primary_role}
                  </span>
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                    {data.player.nationality} {data.player.is_overseas ? "• Overseas" : "• Domestic"}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-400">
                  {data.player.date_of_birth && <span>DOB: {data.player.date_of_birth}</span>}
                  {data.player.batting_style && <span>Bat: {data.player.batting_style}</span>}
                  {data.player.bowling_style && <span>Bowl: {data.player.bowling_style}</span>}
                  {data.player.enrichment_status && (
                    <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-[10px] text-emerald-300 uppercase">
                      {data.player.enrichment_status.replace(/_/g, " ")}
                    </span>
                  )}
                  {data.player.aliases.length > 0 && (
                    <span>Also known as: {data.player.aliases.join(", ")}</span>
                  )}
                </div>
              </div>
            </div>

            {data.ratings?.career_up_to_season && (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Career Rating (Prior)</div>
                  <div className="mt-0.5 font-bold text-amber-300">
                    {data.ratings.career_up_to_season.career_rating ?? "Unavailable"}
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Prior IPL Matches</div>
                  <div className="mt-0.5 font-bold text-white">{data.ratings.career_up_to_season.prior_matches}</div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Rating Confidence</div>
                  <div className="mt-0.5 font-bold text-emerald-300">
                    {data.ratings.career_up_to_season.confidence_pct}%
                  </div>
                </div>
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                  <div className="text-[10px] uppercase text-slate-400">Data Status</div>
                  <div className="mt-0.5 font-semibold text-sky-300 uppercase">
                    {data.ratings.career_up_to_season.status}
                  </div>
                </div>
              </div>
            )}

            <div className="flex flex-wrap gap-1.5">
              {FORMAT_TABS.map((t) => {
                const cnt = (data.stats_by_format[t.key] || []).length;
                return (
                  <button
                    key={t.key}
                    onClick={() => setTab(t.key)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                      tab === t.key
                        ? "bg-amber-500 text-slate-950"
                        : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                    }`}
                  >
                    {t.label} ({cnt})
                  </button>
                );
              })}
            </div>

            {records.length === 0 ? (
              <div className="rounded-xl border border-slate-800 bg-slate-950/60 p-6 text-center text-xs text-slate-400">
                No verified records available for this format yet. Unavailable statistics are intentionally not coerced to zero.
              </div>
            ) : (
              <div className="space-y-3">
                {records.map((r) => (
                  <div key={r.id} className="rounded-xl border border-slate-800 bg-slate-950/70 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800/80 pb-2.5">
                      <div>
                        <div className="text-sm font-semibold text-white">{r.competition}</div>
                        <div className="text-[11px] text-slate-400">
                          {r.season_range ? `Span: ${r.season_range}` : "Season span N/A"}
                          {r.last_updated ? ` • Updated ${r.last_updated}` : ""}
                        </div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="inline-flex items-center gap-1 rounded bg-sky-500/15 px-2 py-0.5 text-[11px] font-medium text-sky-300">
                          <Globe className="h-3 w-3" /> {r.source_org}
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium ${
                            r.verification_status === "discrepancy_flagged"
                              ? "bg-amber-500/20 text-amber-300"
                              : "bg-emerald-500/15 text-emerald-300"
                          }`}
                        >
                          <ShieldCheck className="h-3 w-3" /> {r.verification_status.replace("_", " ")}
                        </span>
                        {r.source_url && (
                          <a
                            href={r.source_url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-slate-400 hover:text-amber-400"
                            title="Open source reference"
                          >
                            <ExternalLink className="h-3.5 w-3.5" />
                          </a>
                        )}
                      </div>
                    </div>

                    {r.discrepancy_note && (
                      <div className="mt-2 flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 p-2 text-[11px] text-amber-200">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                        <span>{r.discrepancy_note}</span>
                      </div>
                    )}

                    <div className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-6">
                      {[
                        ["Matches", fmtVal(r.matches)],
                        ["Innings", fmtVal(r.innings)],
                        ["Runs", fmtVal(r.runs)],
                        ["Bat Avg", fmtVal(r.batting_average)],
                        ["Bat SR", fmtVal(r.strike_rate)],
                        ["HS / 100s / 50s", `${fmtVal(r.highest_score)} (${fmtVal(r.hundreds)}/${fmtVal(r.fifties)})`],
                        ["Overs", fmtVal(r.overs)],
                        ["Wickets", fmtVal(r.wickets)],
                        ["Econ", fmtVal(r.economy)],
                        ["Bowl Avg", fmtVal(r.bowling_average)],
                        ["Bowl SR", fmtVal(r.bowling_strike_rate)],
                        ["Best / Ct / St", `${fmtVal(r.best_bowling)} / ${fmtVal(r.catches)} / ${fmtVal(r.stumpings)}`],
                      ].map(([lbl, val]) => (
                        <div key={lbl} className="rounded-lg bg-slate-900/90 px-2.5 py-2">
                          <div className="text-[10px] uppercase tracking-wider text-slate-500">{lbl}</div>
                          <div className="mt-0.5 text-xs font-semibold text-slate-100">{val}</div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
};
