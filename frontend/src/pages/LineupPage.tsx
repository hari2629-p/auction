import React, { useEffect, useState } from "react";
import { ArrowDown, ArrowUp, CheckCircle2, Lock, Play, Shield, Sparkles, Trophy, Users, AlertTriangle } from "lucide-react";
import { api } from "../api";
import { roleBadgeClass } from "../lib/format";
import type { AppScreen, LineupPlayerItem, RoomLineupsResponse } from "../types";

interface LineupPageProps {
  roomCode: string;
  sessionToken: string;
  participantId: number;
  onNavigate: (s: AppScreen) => void;
}

export const LineupPage: React.FC<LineupPageProps> = ({
  roomCode,
  sessionToken,
  participantId,
  onNavigate,
}) => {
  const [data, setData] = useState<RoomLineupsResponse | null>(null);
  const [selectedTeamId, setSelectedTeamId] = useState<number | null>(null);
  const [xiIds, setXiIds] = useState<number[]>([]);
  const [captainId, setCaptainId] = useState<number | null>(null);
  const [viceCaptainId, setViceCaptainId] = useState<number | null>(null);
  const [wicketkeeperId, setWicketkeeperId] = useState<number | null>(null);
  const [primaryBowlers, setPrimaryBowlers] = useState<number[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [simRunsCount, setSimRunsCount] = useState<number>(10);

  const syncFromTeam = (team: RoomLineupsResponse["teams"][number]) => {
    const pids = team.lineup?.player_ids || [];
    setXiIds(pids);
    setCaptainId(team.lineup?.captain_id ?? pids[0] ?? null);
    setViceCaptainId(team.lineup?.vice_captain_id ?? pids[1] ?? null);
    setWicketkeeperId(team.lineup?.wicketkeeper_id ?? null);
    setPrimaryBowlers(team.lineup?.primary_bowlers ?? []);
  };

  useEffect(() => {
    api
      .getLineups(roomCode)
      .then((res) => {
        setData(res);
        const mine = res.teams.find((t) => t.participant_id === participantId) || res.teams[0];
        if (mine) {
          setSelectedTeamId(mine.auction_team_id);
          syncFromTeam(mine);
        }
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load lineups"));
  }, [roomCode, participantId]);

  if (!data) {
    return <div className="max-w-7xl mx-auto px-4 py-12 text-center text-slate-400">Loading Playing XI builder…</div>;
  }

  const team = data.teams.find((t) => t.auction_team_id === selectedTeamId) || data.teams[0];
  if (!team) return null;

  const isOwner = team.participant_id !== null && team.participant_id === participantId;
  const canEdit = !data.lineups_locked && !team.is_ai && (isOwner || participantId > 0);
  const squadMap = new Map<number, LineupPlayerItem>(team.squad.map((p) => [p.season_player_id, p]));
  const xiPlayers = xiIds.map((id) => squadMap.get(id)).filter(Boolean) as LineupPlayerItem[];
  const benchPlayers = team.squad.filter((p) => !xiIds.includes(p.season_player_id));
  const osInXi = xiPlayers.filter((p) => p.is_overseas).length;
  const wkInXi = xiPlayers.filter((p) => p.role === "WK").length;
  const bowlInXi = xiPlayers.filter((p) => p.role === "BOWL" || p.role === "AR").length;

  const validationErrors: string[] = [];
  if (xiIds.length !== 11) validationErrors.push(`Select exactly 11 players (${xiIds.length}/11).`);
  if (osInXi > data.max_overseas_in_xi) validationErrors.push(`Overseas limit exceeded (${osInXi}/${data.max_overseas_in_xi}).`);
  if (wkInXi < 1) validationErrors.push("Include at least 1 wicketkeeper.");
  if (!captainId || !xiIds.includes(captainId)) validationErrors.push("Select a captain from the XI.");
  if (!viceCaptainId || !xiIds.includes(viceCaptainId) || captainId === viceCaptainId) {
    validationErrors.push("Select a distinct vice-captain from the XI.");
  }

  const togglePlayer = (pid: number) => {
    if (data.lineups_locked || team.is_ai) return;
    setError("");
    setNotice("");
    if (xiIds.includes(pid)) {
      const next = xiIds.filter((x) => x !== pid);
      setXiIds(next);
      if (captainId === pid) setCaptainId(next[0] ?? null);
      if (viceCaptainId === pid) setViceCaptainId(next[1] ?? null);
      if (wicketkeeperId === pid) setWicketkeeperId(null);
      setPrimaryBowlers((prev) => prev.filter((b) => b !== pid));
    } else {
      if (xiIds.length >= 11) return;
      const next = [...xiIds, pid];
      setXiIds(next);
      const p = squadMap.get(pid);
      if (p?.role === "WK" && !wicketkeeperId) setWicketkeeperId(pid);
    }
  };

  const moveOrder = (idx: number, dir: -1 | 1) => {
    if (data.lineups_locked || team.is_ai) return;
    const target = idx + dir;
    if (target < 0 || target >= xiIds.length) return;
    const next = [...xiIds];
    [next[idx], next[target]] = [next[target], next[idx]];
    setXiIds(next);
  };

  const togglePrimaryBowler = (pid: number) => {
    if (!canEdit) return;
    setPrimaryBowlers((prev) =>
      prev.includes(pid) ? prev.filter((b) => b !== pid) : [...prev, pid]
    );
  };

  const handleAutoLineup = async () => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.autoLineup(roomCode, sessionToken, team.auction_team_id);
      setData(res.room_lineups);
      const updated = res.room_lineups.teams.find((t) => t.auction_team_id === team.auction_team_id);
      if (updated) syncFromTeam(updated);
      setNotice("Auto Lineup generated! You can now adjust batting order or roles before locking.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Auto Lineup failed");
    } finally {
      setBusy(false);
    }
  };

  const handleSubmitLineup = async () => {
    if (validationErrors.length > 0 || !captainId || !viceCaptainId) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await api.submitLineup(roomCode, {
        session_token: sessionToken,
        auction_team_id: team.auction_team_id,
        player_ids: xiIds,
        captain_id: captainId,
        vice_captain_id: viceCaptainId,
        wicketkeeper_id: wicketkeeperId ?? undefined,
        primary_bowlers: primaryBowlers,
      });
      setData(res.room_lineups);
      setNotice("Lineup saved successfully.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save lineup");
    } finally {
      setBusy(false);
    }
  };

  const handleSimulateTournament = async () => {
    setBusy(true);
    setError("");
    try {
      await api.simulateTournament(roomCode, simRunsCount);
      onNavigate("results");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Tournament simulation failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="broadcast-panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="text-xs font-semibold uppercase tracking-widest text-amber-400">
            Post-Auction Team Management · IPL {data.season_year}
          </div>
          <h1 className="font-display font-extrabold text-3xl text-white">
            PLAYING XI <span className="text-amber-400">BUILDER</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Select your 11-player match lineup (max {data.max_overseas_in_xi} overseas in XI). Submitted Playing XIs directly power the simulated IPL tournament.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {data.lineups_locked && (
            <span className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-amber-400/15 border border-amber-400/40 text-amber-300 text-xs font-semibold">
              <Lock className="w-3.5 h-3.5" /> Lineups Locked
            </span>
          )}
          <button onClick={() => onNavigate("results")} className="secondary-btn text-xs px-4 py-2">
            Back to Evaluation &amp; Report
          </button>
          <select
            value={simRunsCount}
            onChange={(e) => setSimRunsCount(Number(e.target.value))}
            className="bg-slate-900 border border-slate-700 rounded-lg px-2.5 py-2 text-xs text-white"
            title="Choose Single Tournament or Alternate Realities"
          >
            <option value={1}>Single Tournament (1x)</option>
            <option value={5}>Alternate Realities (5x)</option>
            <option value={10}>Alternate Realities (10x)</option>
            <option value={25}>Alternate Realities (25x)</option>
            <option value={50}>Alternate Realities (50x)</option>
          </select>
          <button
            disabled={busy}
            onClick={handleSimulateTournament}
            className="gold-btn text-xs px-5 py-2 flex items-center gap-1.5"
          >
            <Play className="w-3.5 h-3.5 fill-current" />{" "}
            {data.all_humans_confirmed ? "Lock XIs & Simulate Tournament" : "Auto-Fallback & Simulate"}
          </button>
        </div>
      </div>

      {/* Team Tabs */}
      <div className="flex flex-wrap gap-2">
        {data.teams.map((t) => {
          const confirmed = Boolean(t.lineup?.confirmed && (t.lineup?.player_ids?.length || 0) === 11);
          return (
            <button
              key={t.auction_team_id}
              onClick={() => {
                setSelectedTeamId(t.auction_team_id);
                syncFromTeam(t);
                setError("");
                setNotice("");
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-bold border flex items-center gap-1.5 transition-colors ${
                t.auction_team_id === team.auction_team_id
                  ? "bg-amber-400 text-slate-950 border-amber-300"
                  : "bg-slate-900 text-slate-300 border-slate-700 hover:border-slate-500"
              }`}
            >
              <span>{t.code}</span>
              {confirmed && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-500" />}
            </button>
          );
        })}
      </div>

      {error && <div className="bg-rose-500/15 border border-rose-500/40 text-rose-200 px-4 py-2.5 rounded-lg text-xs">{error}</div>}
      {notice && <div className="bg-emerald-500/15 border border-emerald-500/40 text-emerald-200 px-4 py-2.5 rounded-lg text-xs">{notice}</div>}

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Selected XI & Batting Order (left 7 cols) */}
        <div className="lg:col-span-7 broadcast-panel p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="font-display font-bold text-2xl text-white">
                {team.name} — Playing XI ({xiIds.length}/11)
              </h2>
              <div className="text-xs text-slate-400 mt-0.5">
                Overseas in XI: <strong className={osInXi > data.max_overseas_in_xi ? "text-rose-400" : "text-white"}>{osInXi}/{data.max_overseas_in_xi}</strong> · WKs: <strong>{wkInXi}</strong> · Bowling Options: <strong>{bowlInXi}</strong>
              </div>
            </div>
            {canEdit && !team.is_ai && (
              <div className="flex gap-2">
                <button disabled={busy} onClick={handleAutoLineup} className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 text-sky-300 border-sky-500/40">
                  <Sparkles className="w-3.5 h-3.5" /> Auto Lineup
                </button>
                <button
                  disabled={busy || validationErrors.length > 0}
                  onClick={handleSubmitLineup}
                  className="gold-btn text-xs px-4 py-1.5"
                >
                  Confirm XI
                </button>
              </div>
            )}
          </div>

          {validationErrors.length > 0 && (
            <div className="bg-amber-500/10 border border-amber-500/30 rounded-lg p-3 space-y-1">
              {validationErrors.map((e) => (
                <div key={e} className="text-xs text-amber-200 flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0 text-amber-400" /> {e}
                </div>
              ))}
            </div>
          )}

          <div className="space-y-1.5">
            {xiPlayers.map((p, idx) => (
              <div key={p.season_player_id} className="bg-slate-950/70 border border-slate-800 rounded-lg px-3 py-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2.5">
                  <span className="font-mono text-slate-400 w-5">#{idx + 1}</span>
                  <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${roleBadgeClass(p.role)}`}>{p.role}</span>
                  <span className="font-semibold text-white">{p.full_name}</span>
                  {p.is_overseas && <span className="px-1 rounded bg-amber-400/15 text-amber-300 text-[9px] font-bold">OS</span>}
                  {p.is_opener && <span className="text-[10px] text-sky-300">Opener</span>}
                  {p.is_finisher && <span className="text-[10px] text-purple-300">Finisher</span>}
                </div>
                <div className="flex items-center gap-1.5">
                  {canEdit && !team.is_ai && (
                    <>
                      <button
                        onClick={() => setCaptainId(p.season_player_id)}
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          captainId === p.season_player_id ? "bg-amber-400 text-slate-950 border-amber-300" : "border-slate-700 text-slate-400"
                        }`}
                      >
                        C
                      </button>
                      <button
                        onClick={() => setViceCaptainId(p.season_player_id)}
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                          viceCaptainId === p.season_player_id ? "bg-sky-400 text-slate-950 border-sky-300" : "border-slate-700 text-slate-400"
                        }`}
                      >
                        VC
                      </button>
                      {p.role === "WK" && (
                        <button
                          onClick={() => setWicketkeeperId(p.season_player_id)}
                          className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                            wicketkeeperId === p.season_player_id ? "bg-emerald-400 text-slate-950 border-emerald-300" : "border-slate-700 text-slate-400"
                          }`}
                          title="Designate Wicketkeeper"
                        >
                          WK
                        </button>
                      )}
                      {(p.role === "BOWL" || p.role === "AR") && (
                        <button
                          onClick={() => togglePrimaryBowler(p.season_player_id)}
                          className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                            primaryBowlers.includes(p.season_player_id) ? "bg-purple-400 text-slate-950 border-purple-300" : "border-slate-700 text-slate-400"
                          }`}
                          title="Toggle Primary Bowler"
                        >
                          P-BOWL
                        </button>
                      )}
                      <button onClick={() => moveOrder(idx, -1)} className="p-1 text-slate-400 hover:text-white"><ArrowUp className="w-3.5 h-3.5" /></button>
                      <button onClick={() => moveOrder(idx, 1)} className="p-1 text-slate-400 hover:text-white"><ArrowDown className="w-3.5 h-3.5" /></button>
                      <button onClick={() => togglePlayer(p.season_player_id)} className="text-rose-400 hover:text-rose-300 px-1.5">Remove</button>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Bench / Available Squad Pool (right 5 cols) */}
        <div className="lg:col-span-5 broadcast-panel p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-display font-bold text-xl text-white flex items-center gap-1.5">
              <Users className="w-4 h-4 text-amber-400" /> Squad Bench ({benchPlayers.length})
            </h3>
            <span className="text-[11px] text-slate-400">Click to add to XI</span>
          </div>
          <div className="space-y-1.5 max-h-[520px] overflow-y-auto pr-1">
            {benchPlayers.map((p) => (
              <div
                key={p.season_player_id}
                onClick={() => togglePlayer(p.season_player_id)}
                className={`bg-slate-950/60 border border-slate-800 rounded-lg px-3 py-2 flex items-center justify-between text-xs ${
                  canEdit && !team.is_ai ? "cursor-pointer hover:border-amber-400/50" : "opacity-80"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className={`px-1.5 py-0.5 rounded border text-[10px] font-semibold ${roleBadgeClass(p.role)}`}>{p.role}</span>
                  <span className="text-white font-medium">{p.full_name}</span>
                  {p.is_overseas && <span className="px-1 rounded bg-amber-400/15 text-amber-300 text-[9px] font-bold">OS</span>}
                </div>
                <span className="text-amber-300 font-mono text-[11px]">Rating {Math.round(p.perf_score)}</span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Tournament Lineup Overview */}
      <div className="broadcast-card p-5 space-y-3">
        <div className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center gap-1.5">
          <Shield className="w-3.5 h-3.5 text-emerald-400" /> All Franchises Lineup Readiness
        </div>
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
          {data.teams.map((t) => {
            const count = t.lineup?.player_ids?.length || 0;
            const ready = count === 11 && Boolean(t.lineup?.confirmed);
            return (
              <div key={t.auction_team_id} className="bg-slate-950/70 border border-slate-800 rounded-lg p-3 flex items-center justify-between">
                <div>
                  <div className="font-semibold text-white">{t.code} {t.is_ai ? "• AI" : "• Human"}</div>
                  <div className="text-[11px] text-slate-400">{count}/11 selected · {t.lineup?.is_auto ? "Auto XI" : "Manual XI"}</div>
                </div>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${ready ? "bg-emerald-500/20 text-emerald-300" : "bg-amber-500/20 text-amber-300"}`}>
                  {ready ? "READY" : "AUTO FALLBACK"}
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
};
