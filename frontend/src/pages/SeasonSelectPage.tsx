import React, { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Info, Shield, Users, ArrowRight, Database } from "lucide-react";
import { api } from "../api";
import { formatMoney, roleBadgeClass } from "../lib/format";
import type { SeasonDetail, SeasonSummary } from "../types";

interface SeasonSelectPageProps {
  onCreateRoomForSeason: (year: number) => void;
}

export const SeasonSelectPage: React.FC<SeasonSelectPageProps> = ({ onCreateRoomForSeason }) => {
  const [seasons, setSeasons] = useState<SeasonSummary[]>([]);
  const [selectedYear, setSelectedYear] = useState<number>(2018);
  const [detail, setDetail] = useState<SeasonDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [coverage, setCoverage] = useState<Array<any>>([]);
  const [showCoverage, setShowCoverage] = useState(false);
  const [showQuality, setShowQuality] = useState(false);
  const [quality, setQuality] = useState<any | null>(null);
  const [enrichBusy, setEnrichBusy] = useState(false);

  const loadQuality = () => {
    api.getDataQuality().then(setQuality).catch(() => {});
  };

  useEffect(() => {
    api
      .getSeasons()
      .then((data) => {
        setSeasons(data);
        setLoading(false);
      })
      .catch(() => setLoading(false));
    api.getSeasonsCoverage().then(setCoverage).catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedYear) return;
    setDetailLoading(true);
    api
      .getSeasonDetail(selectedYear)
      .then((d) => {
        setDetail(d);
        setDetailLoading(false);
      })
      .catch(() => setDetailLoading(false));
  }, [selectedYear]);

  const preIpl = seasons.find((s) => s.year === 2007);
  const actualSeasons = seasons.filter((s) => !s.is_pre_ipl);

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-800 pb-5">
        <div>
          <h1 className="font-display font-extrabold text-4xl text-white tracking-wide">
            HISTORICAL SEASON <span className="text-amber-400">SELECTOR</span>
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Each season enforces its own historical franchises, purse currency, squad caps, retentions, and RTM rules.
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <span className="flex items-center gap-1.5 text-emerald-300">
            <CheckCircle2 className="w-3.5 h-3.5" /> Verified Playable ({actualSeasons.filter((s) => s.data_status === "verified_playable").length})
          </span>
          <span className="flex items-center gap-1.5 text-slate-400">
            <Database className="w-3.5 h-3.5" /> Metadata Only ({actualSeasons.filter((s) => s.data_status !== "verified_playable").length})
          </span>
          <button
            onClick={() => setShowCoverage((v) => !v)}
            className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1"
          >
            <Database className="w-3.5 h-3.5 text-amber-400" /> {showCoverage ? "Hide" : "Data Coverage"}
          </button>
          <button
            onClick={() => {
              const next = !showQuality;
              setShowQuality(next);
              if (next && !quality) loadQuality();
            }}
            className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 border-sky-500/40 text-sky-300"
          >
            <Shield className="w-3.5 h-3.5" /> {showQuality ? "Hide Quality" : "Admin Data Quality"}
          </button>
        </div>
      </div>

      {showQuality && quality && (
        <div className="broadcast-panel p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold uppercase tracking-widest text-sky-300">
                Admin Data Quality &amp; Automated Player Enrichment Dashboard
              </div>
              <p className="text-[11px] text-slate-400">
                Completeness: <strong className="text-amber-300">{quality.completeness_pct}%</strong> · Awaiting Verification:{" "}
                <strong className="text-rose-300">{quality.awaiting_verification}</strong>
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <button
                disabled={enrichBusy}
                onClick={async () => {
                  setEnrichBusy(true);
                  try {
                    const rep = await api.runEnrichment("season", String(selectedYear), 25);
                    setQuality(rep);
                  } finally {
                    setEnrichBusy(false);
                  }
                }}
                className="secondary-btn text-xs px-3 py-1.5"
              >
                {enrichBusy ? "Enriching…" : `Enrich IPL ${selectedYear}`}
              </button>
              <button
                disabled={enrichBusy}
                onClick={async () => {
                  setEnrichBusy(true);
                  try {
                    const rep = await api.runEnrichment("all", undefined, 30);
                    setQuality(rep);
                  } finally {
                    setEnrichBusy(false);
                  }
                }}
                className="gold-btn text-xs px-3 py-1.5"
              >
                {enrichBusy ? "Running…" : "Enrich All Incomplete"}
              </button>
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
            {[
              ["Total Players", quality.total_players, "text-white"],
              ["Fully Enriched", quality.fully_enriched, "text-emerald-300"],
              ["Partially Enriched", quality.partially_enriched, "text-amber-300"],
              ["Missing Batting Style", quality.missing_by_field?.batting_style ?? 0, "text-rose-300"],
              ["Missing Intl Stats", quality.missing_by_field?.international_stats ?? 0, "text-slate-300"],
            ].map(([lbl, val, cls]) => (
              <div key={String(lbl)} className="rounded-lg border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="text-[10px] uppercase text-slate-400">{lbl}</div>
                <div className={`text-sm font-bold mt-0.5 ${cls}`}>{val}</div>
              </div>
            ))}
          </div>

          {quality.conflicts && quality.conflicts.length > 0 && (
            <div className="space-y-1.5 pt-2 border-t border-slate-800">
              <div className="text-[11px] font-semibold uppercase text-amber-400">
                Conflicting Source Records ({quality.conflicts.length})
              </div>
              {quality.conflicts.map((c: any) => (
                <div key={c.stat_id} className="flex flex-wrap items-center justify-between gap-2 rounded bg-slate-900/80 px-3 py-2 text-xs">
                  <div className="text-slate-200">
                    <strong>{c.player_name}</strong> ({c.competition}): {c.discrepancy_note}
                  </div>
                  <div className="flex gap-1.5">
                    <button
                      onClick={() => api.resolveStatConflict(c.stat_id, "approve").then((r) => setQuality(r.report))}
                      className="rounded bg-emerald-500/20 px-2 py-0.5 text-[11px] text-emerald-300"
                    >
                      Approve
                    </button>
                    <button
                      onClick={() => api.resolveStatConflict(c.stat_id, "reject").then((r) => setQuality(r.report))}
                      className="rounded bg-rose-500/20 px-2 py-0.5 text-[11px] text-rose-300"
                    >
                      Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {showCoverage && coverage.length > 0 && (
        <div className="broadcast-panel p-5 space-y-3">
          <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
            Season Data Availability Dashboard (2008–2026)
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs">
              <thead>
                <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                  <th className="py-2 pr-3">Year</th>
                  <th className="py-2 pr-2 text-right">Pool</th>
                  <th className="py-2 pr-2 text-right">Retained</th>
                  <th className="py-2 pr-2 text-right">Sold/Hist</th>
                  <th className="py-2 pr-2 text-right">Unsold</th>
                  <th className="py-2 pr-2 text-right">Repl.</th>
                  <th className="py-2 pr-2 text-right">With Stats</th>
                  <th className="py-2 pr-2 text-right">Missing</th>
                  <th className="py-2 pr-2 text-right">Coverage</th>
                  <th className="py-2 text-right">Readiness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {coverage.map((c) => (
                  <tr key={c.year} onClick={() => setSelectedYear(c.year)} className="cursor-pointer hover:bg-slate-900/50" title={c.readiness_reason || ""}>
                    <td className="py-1.5 pr-3 font-bold text-white">{c.year}</td>
                    <td className="py-1.5 pr-2 text-right text-slate-200">{c.pool_size}</td>
                    <td className="py-1.5 pr-2 text-right text-slate-300">{c.retained_count}</td>
                    <td className="py-1.5 pr-2 text-right text-slate-300">{c.sold_count}</td>
                    <td className="py-1.5 pr-2 text-right text-slate-400">{c.unsold_count}</td>
                    <td className="py-1.5 pr-2 text-right text-slate-400">{c.replacement_count}</td>
                    <td className="py-1.5 pr-2 text-right text-emerald-300">{c.season_stats_count}</td>
                    <td className="py-1.5 pr-2 text-right text-rose-300">{c.missing_stats_count ?? 0}</td>
                    <td className="py-1.5 pr-2 text-right font-mono text-amber-300">{c.completeness_pct}%</td>
                    <td className="py-1.5 text-right">
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                          c.readiness_category === "complete"
                            ? "bg-emerald-500/20 text-emerald-300"
                            : c.readiness_category === "playable_with_limitations"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-slate-800 text-slate-400"
                        }`}
                      >
                        {(c.readiness_category || c.data_status).replace(/_/g, " ")}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {loading ? (
        <div className="broadcast-card p-12 text-center text-slate-400">Loading historical catalog…</div>
      ) : (
        <div className="grid lg:grid-cols-12 gap-6 items-start">
          {/* Left: Season timeline grid */}
          <div className="lg:col-span-7 space-y-4">
            {preIpl && (
              <button
                onClick={() => setSelectedYear(2007)}
                className={`w-full text-left p-4 rounded-xl border transition-all ${
                  selectedYear === 2007
                    ? "bg-amber-400/10 border-amber-400/60"
                    : "bg-slate-900/60 border-slate-800 hover:border-slate-700"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <span className="font-display-num text-2xl font-bold text-amber-300">2007</span>
                    <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider bg-slate-800 text-amber-300 border border-amber-400/30">
                      Pre-IPL Setup
                    </span>
                  </div>
                  <Info className="w-4 h-4 text-amber-300" />
                </div>
                <p className="text-xs text-slate-400 mt-1">
                  Not an actual IPL season — informational timeline of IPL&apos;s founding before the 2008 inaugural auction.
                </p>
              </button>
            )}

            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2.5">
              {actualSeasons.map((s) => {
                const isPlayable = s.data_status === "verified_playable";
                const isSelected = selectedYear === s.year;
                return (
                  <button
                    key={s.year}
                    onClick={() => setSelectedYear(s.year)}
                    className={`p-3 rounded-xl border text-left transition-all flex flex-col justify-between min-h-[104px] ${
                      isSelected
                        ? "bg-amber-400/12 border-amber-400 shadow-sm"
                        : isPlayable
                        ? "bg-[#0c1322] border-emerald-500/35 hover:border-emerald-400/70"
                        : "bg-[#0c1322]/60 border-slate-800/80 hover:border-slate-700 opacity-80"
                    }`}
                  >
                    <div className="flex items-center justify-between w-full">
                      <span className={`font-display-num text-2xl font-bold ${isSelected ? "text-amber-300" : "text-white"}`}>
                        {s.year}
                      </span>
                      {isPlayable ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                      ) : (
                        <AlertTriangle className="w-3.5 h-3.5 text-slate-500 shrink-0" />
                      )}
                    </div>
                    <div className="space-y-1 mt-2">
                      <div className="text-[11px] font-medium text-slate-300">
                        {s.team_count} teams · {formatMoney(s.total_purse, s.currency)}
                      </div>
                      <div className="flex flex-wrap gap-1">
                        {s.auction_format === "mega" && (
                          <span className="px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[9px] font-bold uppercase">
                            Mega
                          </span>
                        )}
                        {s.rtm_enabled && (
                          <span className="px-1.5 py-0.5 rounded bg-amber-400/20 text-amber-300 text-[9px] font-bold uppercase">
                            RTM
                          </span>
                        )}
                        {s.impact_player_enabled && (
                          <span className="px-1.5 py-0.5 rounded bg-cyan-500/20 text-cyan-300 text-[9px] font-bold uppercase">
                            IP
                          </span>
                        )}
                        {!isPlayable && (
                          <span className="px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 text-[9px] font-semibold uppercase">
                            Missing Data
                          </span>
                        )}
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          {/* Right: Selected season detail inspector */}
          <div className="lg:col-span-5 broadcast-panel p-5 space-y-5 sticky top-20">
            {detailLoading || !detail ? (
              <div className="py-12 text-center text-slate-400 text-sm">Loading season details…</div>
            ) : detail.is_pre_ipl ? (
              <div className="space-y-4">
                <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded bg-amber-400/15 text-amber-300 border border-amber-400/30 text-xs font-semibold">
                  <Info className="w-3.5 h-3.5" /> Pre-IPL Informational Entry
                </div>
                <h2 className="font-display font-extrabold text-3xl text-white">{detail.name}</h2>
                <p className="text-sm text-slate-300 leading-relaxed">{detail.data_notes}</p>
                <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-4 space-y-2 text-xs text-slate-300">
                  <div className="font-semibold text-amber-300 uppercase tracking-wider">Historical Timeline</div>
                  <div>• <span className="text-white">Sep 2007:</span> BCCI announces the Indian Premier League.</div>
                  <div>• <span className="text-white">Jan 2008:</span> Inaugural 8 franchise ownership auctions held.</div>
                  <div>• <span className="text-white">Feb 20, 2008:</span> First IPL player auction conducted in Mumbai ($5M USD cap).</div>
                </div>
                <button onClick={() => setSelectedYear(2008)} className="gold-btn w-full flex items-center justify-center gap-2">
                  Jump to IPL 2008 Inaugural Auction <ArrowRight className="w-4 h-4" />
                </button>
              </div>
            ) : (
              <>
                <div className="space-y-2 border-b border-slate-800 pb-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold uppercase tracking-widest text-amber-400">
                      {detail.auction_format} Auction • {detail.venue || "India"}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        detail.data_status === "verified_playable"
                          ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                          : "bg-slate-800 text-slate-400 border border-slate-700"
                      }`}
                    >
                      {detail.data_status === "verified_playable" ? "Verified Playable" : "Dataset Incomplete"}
                    </span>
                  </div>
                  <h2 className="font-display font-extrabold text-3xl text-white">{detail.name}</h2>
                  <p className="text-xs text-slate-400">{detail.auction_date} • {detail.champion_note}</p>
                </div>

                {detail.data_status !== "verified_playable" && (
                  <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3.5 text-xs text-amber-200 flex gap-2.5">
                    <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5 text-amber-400" />
                    <div>
                      <div className="font-semibold">Historical player data not yet imported</div>
                      <p className="text-amber-200/80 mt-0.5">
                        This season&apos;s franchise list and purse rules are verified, but player eligibility &amp; stats
                        are marked missing rather than fabricated. Use <code className="bg-slate-900 px-1 rounded">scripts/import_season_data.py</code> to import verified JSON data, or simulate 2008, 2016, 2018, or 2025 now.
                      </p>
                    </div>
                  </div>
                )}

                {/* Rules grid */}
                {detail.rules && (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">Purse Cap</div>
                      <div className="font-display-num text-lg font-bold text-amber-300">
                        {formatMoney(detail.rules.total_purse, detail.currency)}
                      </div>
                    </div>
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">Squad Size</div>
                      <div className="font-display-num text-lg font-bold text-white">
                        {detail.rules.min_squad_size}–{detail.rules.max_squad_size}
                      </div>
                    </div>
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">Overseas</div>
                      <div className="font-display-num text-lg font-bold text-white">
                        {detail.rules.max_overseas_in_squad} Sq / {detail.rules.max_overseas_in_xi} XI
                      </div>
                    </div>
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">RTM Cards</div>
                      <div className="text-xs font-bold mt-1 text-slate-100">
                        {detail.rules.rtm_enabled
                          ? detail.rules.rtm_final_counter_bid_allowed
                            ? "Yes (Counter-Bid)"
                            : `Yes (Max ${detail.rules.max_rtm_cards})`
                          : "No RTM"}
                      </div>
                    </div>
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">Impact Player</div>
                      <div className="text-xs font-bold mt-1 text-slate-100">
                        {detail.rules.impact_player_enabled ? "Active" : "Not Used"}
                      </div>
                    </div>
                    <div className="bg-slate-900/80 border border-slate-800 rounded-lg p-2.5">
                      <div className="text-[10px] uppercase text-slate-400">Verified Pool</div>
                      <div className="font-display-num text-lg font-bold text-emerald-400">
                        {detail.players.length} Players
                      </div>
                    </div>
                  </div>
                )}

                {/* Participating franchises */}
                <div className="space-y-2">
                  <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
                    <Shield className="w-3.5 h-3.5" /> Participating Franchises ({detail.teams.length})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {detail.teams.map((t) => (
                      <span
                        key={t.id}
                        className="inline-flex items-center gap-1.5 px-2 py-1 rounded-md bg-slate-900 border border-slate-700/80 text-xs font-medium"
                      >
                        <span className="w-2.5 h-2.5 rounded-sm" style={{ backgroundColor: t.primary_color }} />
                        <span className="text-white font-semibold">{t.code}</span>
                        {detail.rules?.rtm_enabled && t.rtm_cards_available > 0 && (
                          <span className="text-[10px] text-amber-300">RTM×{t.rtm_cards_available}</span>
                        )}
                      </span>
                    ))}
                  </div>
                </div>

                {/* Historical retentions preview */}
                {detail.retentions.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                      Pre-Auction Retentions / Draft Picks ({detail.retentions.length})
                    </div>
                    <div className="max-h-36 overflow-y-auto space-y-1 pr-1">
                      {detail.retentions.map((r) => (
                        <div key={r.id} className="flex items-center justify-between text-xs bg-slate-900/60 px-2.5 py-1.5 rounded border border-slate-800/80">
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-amber-300 w-9">{r.team_code}</span>
                            <span className="text-slate-100">{r.player_name}</span>
                            <span className={`px-1 rounded text-[9px] border ${roleBadgeClass(r.role)}`}>{r.role}</span>
                          </div>
                          <span className="font-mono text-slate-300">{formatMoney(r.cost, detail.currency)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div className="text-[11px] text-slate-400 bg-slate-950/60 border border-slate-800/80 rounded-lg p-3 leading-relaxed">
                  <div><span className="text-slate-200 font-semibold">Rules Note:</span> {detail.rules?.special_notes}</div>
                  <div className="mt-1"><span className="text-slate-200 font-semibold">Provenance:</span> {detail.source_name}</div>
                </div>

                <button
                  disabled={detail.data_status !== "verified_playable"}
                  onClick={() => onCreateRoomForSeason(detail.year)}
                  className="gold-btn w-full flex items-center justify-center gap-2"
                >
                  <Users className="w-4 h-4" />
                  {detail.data_status === "verified_playable"
                    ? `Create IPL ${detail.year} Auction Room`
                    : `Dataset Incomplete — Import Required`}
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
