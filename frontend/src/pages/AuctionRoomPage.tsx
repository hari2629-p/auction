import React, { useEffect, useRef, useState } from "react";
import {
  Bot,
  Check,
  Copy,
  FastForward,
  Flag,
  Gavel,
  List,
  Pause,
  Play,
  Shield,
  SkipForward,
  Timer,
  Trophy,
  Users,
  Volume2,
  VolumeX,
  X,
  Zap,
} from "lucide-react";
import { api } from "../api";
import { AuctionIntelligencePanels } from "../components/AuctionIntelligencePanels";
import { PlayerAvatar } from "../components/PlayerAvatar";
import { PlayerProfileModal } from "../components/PlayerProfileModal";
import { RtmTrackerSidebar } from "../components/RtmTrackerSidebar";
import { formatMoney, roleBadgeClass, roleLabel } from "../lib/format";
import { playBidSound, playGavelSound, playRtmSound } from "../lib/sound";
import type { AppScreen, LotBoardItem, RoomState } from "../types";

interface AuctionRoomPageProps {
  room: RoomState;
  sessionToken: string;
  participantId: number;
  onRoomUpdated: (room: RoomState) => void;
  onNavigate: (s: AppScreen) => void;
}

export const AuctionRoomPage: React.FC<AuctionRoomPageProps> = ({
  room,
  sessionToken,
  participantId,
  onRoomUpdated,
  onNavigate,
}) => {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [profilePlayerId, setProfilePlayerId] = useState<number | null>(null);
  const [localTimer, setLocalTimer] = useState<number>(room.auction.timer_seconds_remaining ?? 0);
  const [customCounter, setCustomCounter] = useState<string>("");
  const [soundOn, setSoundOn] = useState<boolean>(true);
  const [copied, setCopied] = useState<boolean>(false);
  const [showLotBoard, setShowLotBoard] = useState<boolean>(false);
  const [showFinishConfirm, setShowFinishConfirm] = useState<boolean>(false);
  const [accelDraft, setAccelDraft] = useState<Record<string, number>>({});
  const [lotBoard, setLotBoard] = useState<LotBoardItem[]>([]);
  const [lotFilter, setLotFilter] = useState<string>("all");

  // Fun live prediction mini-game per lot
  type PredChoice = "bargain" | "fair" | "war" | "unsold";
  const [predictions, setPredictions] = useState<Record<number, PredChoice>>({});
  const [predScore, setPredScore] = useState<{ correct: number; total: number; streak: number }>({
    correct: 0,
    total: 0,
    streak: 0,
  });
  const [lastPredResult, setLastPredResult] = useState<{ lotId: number; won: boolean; label: string } | null>(null);
  const scoredLotsRef = useRef<Set<number>>(new Set());

  const prevBidRef = useRef<number | null>(room.auction.current_lot?.current_bid ?? null);
  const prevPhaseRef = useRef<string>(room.auction.lot_phase);

  useEffect(() => {
    setLocalTimer(room.auction.timer_seconds_remaining ?? 0);
  }, [room.auction.timer_seconds_remaining, room.server_time]);

  useEffect(() => {
    if (room.status !== "live") return;
    const id = window.setInterval(() => {
      setLocalTimer((prev) => Math.max(0, Number((prev - 0.1).toFixed(1))));
    }, 100);
    return () => window.clearInterval(id);
  }, [room.status, room.server_time]);

  // Subtle broadcast audio cues on live updates
  useEffect(() => {
    const bidNow = room.auction.current_lot?.current_bid ?? null;
    const phaseNow = room.auction.lot_phase;
    if (soundOn) {
      if (bidNow !== null && bidNow !== prevBidRef.current && phaseNow === "bidding") {
        playBidSound();
      }
      if ((phaseNow === "sold" || phaseNow === "unsold") && prevPhaseRef.current !== phaseNow) {
        playGavelSound();
      }
      if ((phaseNow === "rtm_pending" || phaseNow === "rtm_counter") && prevPhaseRef.current !== phaseNow) {
        playRtmSound();
      }
    }
    prevBidRef.current = bidNow;
    prevPhaseRef.current = phaseNow;
  }, [room.auction.current_lot?.current_bid, room.auction.lot_phase, soundOn]);

  // Score user's prediction when a lot closes (SOLD or UNSOLD)
  useEffect(() => {
    const curLot = room.auction.current_lot;
    const phaseNow = room.auction.lot_phase;
    if (!curLot || (phaseNow !== "sold" && phaseNow !== "unsold")) return;
    if (scoredLotsRef.current.has(curLot.season_player_id)) return;

    const choice = predictions[curLot.season_player_id];
    if (!choice) return;
    scoredLotsRef.current.add(curLot.season_player_id);

    let actual: PredChoice = "unsold";
    if (phaseNow === "sold" && curLot.current_bid !== null) {
      const ratio = curLot.current_bid / Math.max(1, curLot.base_price);
      actual = ratio >= 4 ? "war" : ratio >= 2 ? "fair" : "bargain";
    }
    const won = choice === actual;
    setPredScore((prev) => ({
      correct: prev.correct + (won ? 1 : 0),
      total: prev.total + 1,
      streak: won ? prev.streak + 1 : 0,
    }));
    const labels: Record<PredChoice, string> = {
      bargain: "Bargain (<2x Base)",
      fair: "Fair Value (2x–4x)",
      war: "Bidding War (4x+)",
      unsold: "Unsold",
    };
    setLastPredResult({ lotId: curLot.season_player_id, won, label: labels[actual] });
  }, [room.auction.current_lot, room.auction.lot_phase, predictions]);

  useEffect(() => {
    if (room.status === "completed") {
      onNavigate("results");
    }
  }, [room.status, onNavigate]);

  const openLotBoard = async () => {
    setShowLotBoard(true);
    try {
      const items = await api.getRoomLots(room.room_code);
      setLotBoard(items);
    } catch {
      // ignore fetch error
    }
  };

  const copyCode = async () => {
    await navigator.clipboard.writeText(room.room_code).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  };

  const me = room.participants.find((p) => p.id === participantId);
  const isHost = Boolean(me?.role === "auctioneer" || (me?.is_host && !room.auctioneer_participant_id));
  const myTeam = me?.role === "auctioneer" || me?.role === "spectator" ? undefined : room.teams.find((t) => t.participant_id === participantId);
  const lot = room.auction.current_lot;
  const highestTeam = lot?.current_bidder_team_id
    ? room.teams.find((t) => t.id === lot.current_bidder_team_id)
    : null;
  const rtmTeam = lot?.rtm_eligible_auction_team_id
    ? room.teams.find((t) => t.id === lot.rtm_eligible_auction_team_id)
    : null;

  const isMyRtmDecision =
    (room.auction.lot_phase === "rtm_pending" || room.auction.lot_phase === "rtm_final_match") &&
    myTeam &&
    lot?.rtm_eligible_auction_team_id === myTeam.id;

  const isMyRtmCounter =
    room.auction.lot_phase === "rtm_counter" &&
    myTeam &&
    lot?.current_bidder_team_id === myTeam.id;

  const canBid =
    room.status === "live" &&
    room.auction.lot_phase === "bidding" &&
    myTeam &&
    lot &&
    lot.current_bidder_team_id !== myTeam.id &&
    myTeam.remaining_purse >= lot.next_valid_bid &&
    myTeam.squad_count < room.settings.effective_max_squad &&
    (!lot.is_overseas || myTeam.overseas_count < room.rules.max_overseas_in_squad);

  const runAction = async (fn: () => Promise<RoomState>) => {
    setError("");
    setBusy(true);
    try {
      const updated = await fn();
      onRoomUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  const timerPct = Math.min(100, (localTimer / Math.max(1, room.settings.bid_timer_seconds)) * 100);
  const phase = room.auction.lot_phase;
  const recentBids = room.auction.recent_bids ?? [];
  const upcomingLots = room.auction.upcoming_lots ?? [];

  // Quick-jump increments tailored to INR (Lakhs) vs USD (Thousands)
  const quickJumps =
    room.rules.currency === "USD"
      ? [
          { label: "+$100K", delta: 100 },
          { label: "+$250K", delta: 250 },
          { label: "+$500K", delta: 500 },
        ]
      : [
          { label: "+₹50L", delta: 50 },
          { label: "+₹1 Cr", delta: 100 },
          { label: "+₹2 Cr", delta: 200 },
        ];

  const filteredBoard = lotBoard.filter((item) => (lotFilter === "all" ? true : item.status === lotFilter));

  return (
    <div className="max-w-[1440px] mx-auto px-4 py-5 space-y-4">
      {/* Top Broadcast Strip */}
      <div className="broadcast-panel px-4 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="px-2 py-0.5 rounded bg-amber-400 text-slate-950 font-bold uppercase tracking-wider">
            IPL {room.season.year}
          </span>
          <button
            onClick={copyCode}
            title="Copy room invite code"
            className="flex items-center gap-1 font-mono text-amber-300 bg-slate-900 border border-slate-700 px-2 py-0.5 rounded hover:border-amber-400/60"
          >
            {room.room_code}
            {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3 text-slate-400" />}
          </button>
          <span className="font-semibold text-white">
            Round {room.auction.round_number} · Lot {Math.min(room.auction.current_lot_index + 1, room.auction.total_lots)}/{room.auction.total_lots}
          </span>
          <span className="text-slate-400">|</span>
          <span className="text-slate-300">Unsold: {room.auction.unsold_count}</span>
          <span className="text-slate-400">|</span>
          <span
            className={`font-semibold uppercase ${
              room.status === "live"
                ? "text-emerald-400"
                : room.status === "paused"
                ? "text-amber-300"
                : "text-slate-300"
            }`}
          >
            {room.status}
          </span>
          {predScore.total > 0 && (
            <span className="px-2 py-0.5 rounded bg-indigo-500/15 border border-indigo-400/35 text-indigo-200 font-semibold">
              🎯 {predScore.correct}/{predScore.total}
              {predScore.streak >= 2 ? ` · 🔥${predScore.streak}` : ""}
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={() => setSoundOn((v) => !v)}
            title={soundOn ? "Mute broadcast audio" : "Enable broadcast audio"}
            className="secondary-btn text-xs px-2.5 py-1.5 flex items-center gap-1"
          >
            {soundOn ? <Volume2 className="w-3.5 h-3.5 text-amber-300" /> : <VolumeX className="w-3.5 h-3.5 text-slate-400" />}
          </button>
          <button onClick={openLotBoard} className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1.5">
            <List className="w-3.5 h-3.5" /> Lot Board
          </button>
          <button onClick={() => onNavigate("squad")} className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1.5">
            <Users className="w-3.5 h-3.5" /> Squads
          </button>
          {isHost && room.status === "live" && (
            <>
              <button
                disabled={busy}
                onClick={() =>
                  runAction(() =>
                    api.updateConfig(room.room_code, {
                      session_token: sessionToken,
                      hammer_mode: room.settings.hammer_mode === "manual" ? "auto" : "manual",
                    })
                  )
                }
                title="Switch between Bot Auto-Close and Manual Hammer mode"
                className={`secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 ${
                  room.settings.hammer_mode === "manual"
                    ? "border-amber-400/60 text-amber-300 bg-amber-400/10"
                    : "text-slate-300"
                }`}
              >
                <Bot className="w-3.5 h-3.5" />
                {room.settings.hammer_mode === "manual" ? "Hammer: Manual" : "Hammer: Bot Auto"}
              </button>
              <button
                disabled={busy}
                onClick={() => runAction(() => api.pauseAuction(room.room_code, sessionToken))}
                className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1"
              >
                <Pause className="w-3.5 h-3.5" /> Pause
              </button>
              <button
                disabled={busy || phase !== "bidding"}
                onClick={() => runAction(() => api.closeLot(room.room_code, sessionToken))}
                className={`text-xs px-3 py-1.5 flex items-center gap-1 ${
                  room.settings.hammer_mode === "manual" && localTimer <= 0 && phase === "bidding"
                    ? "gold-btn animate-pulse"
                    : "secondary-btn text-amber-300 border-amber-400/40"
                }`}
              >
                <Gavel className="w-3.5 h-3.5" /> Drop Hammer
              </button>
              <button
                disabled={busy || Boolean(room.auction.skip_auction_vote?.active)}
                onClick={() =>
                  runAction(async () => {
                    const next = await api.initiateSkipEntireAuction(room.room_code, sessionToken);
                    if (next.status === "completed") onNavigate("results");
                    return next;
                  })
                }
                className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 text-indigo-300 border-indigo-500/40"
                title="Initiate unanimous vote to skip remaining auction and let AI complete squads"
              >
                <FastForward className="w-3.5 h-3.5" /> Skip Entire Auction
              </button>
              <button
                disabled={busy}
                onClick={() =>
                  runAction(() =>
                    room.accelerated?.active
                      ? api.endAcceleratedRound(room.room_code, sessionToken)
                      : api.startAccelerated(room.room_code, sessionToken)
                  )
                }
                className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 text-sky-300 border-sky-500/40"
              >
                <Zap className="w-3.5 h-3.5" />
                {room.accelerated?.active ? "End Accelerated" : "Accelerated Auction"}
              </button>
              <button
                disabled={busy}
                onClick={() => setShowFinishConfirm(true)}
                className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 text-emerald-300 border-emerald-500/40"
              >
                <Flag className="w-3.5 h-3.5" /> End Auction
              </button>
            </>
          )}
          {isHost && room.status === "paused" && (
            <>
              {phase !== "pool_exhausted" && (
                <button
                  disabled={busy}
                  onClick={() => runAction(() => api.resumeAuction(room.room_code, sessionToken))}
                  className="gold-btn text-xs px-3 py-1.5 flex items-center gap-1"
                >
                  <Play className="w-3.5 h-3.5 fill-current" /> Resume
                </button>
              )}
              <button
                disabled={busy}
                onClick={() =>
                  runAction(() =>
                    room.accelerated?.active
                      ? api.endAcceleratedRound(room.room_code, sessionToken)
                      : api.startAccelerated(room.room_code, sessionToken)
                  )
                }
                className="secondary-btn text-xs px-3 py-1.5 flex items-center gap-1 text-sky-300 border-sky-500/40"
              >
                <Zap className="w-3.5 h-3.5" />
                {room.accelerated?.active ? "End Accelerated" : "Accelerated Auction"}
              </button>
              <button
                disabled={busy}
                onClick={() => setShowFinishConfirm(true)}
                className={`text-xs px-3 py-1.5 flex items-center gap-1 ${
                  phase === "pool_exhausted"
                    ? "gold-btn"
                    : "secondary-btn text-emerald-300 border-emerald-500/40"
                }`}
              >
                <Flag className="w-3.5 h-3.5" /> End Auction &amp; Score
              </button>
            </>
          )}
          {room.status === "completed" && (
            <button onClick={() => onNavigate("results")} className="gold-btn text-xs px-3 py-1.5 flex items-center gap-1">
              <Trophy className="w-3.5 h-3.5" /> Results
            </button>
          )}
        </div>
      </div>

      {error && (
        <div className="bg-rose-500/15 border border-rose-500/40 text-rose-200 px-4 py-2.5 rounded-lg text-xs">
          {error}
        </div>
      )}

      {room.auction.skip_auction_vote?.active && (
        <div className="fixed inset-0 z-50 bg-slate-950/85 backdrop-blur-md flex items-center justify-center p-4">
          <div className="broadcast-panel max-w-lg w-full p-6 md:p-8 space-y-5 border-2 border-indigo-400/70 shadow-2xl shadow-indigo-500/20">
            <div className="space-y-2">
              <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-indigo-300">
                <FastForward className="w-4 h-4" /> Unanimous Confirmation Required
              </div>
              <h2 className="font-display font-extrabold text-3xl text-white">
                Skip Entire Remaining Auction?
              </h2>
              <p className="text-xs text-slate-300 leading-relaxed">
                The host has requested to skip the entire remaining auction. If <strong>every connected human participant</strong> agrees,
                AI will automatically complete all franchises&apos; squads under IPL {room.season.year} purse, squad-size, overseas, and RTM rules.
                Disconnected participants cannot approve.
              </p>
            </div>

            <div className="space-y-2">
              <div className="text-[11px] uppercase tracking-wider text-slate-400 font-semibold">Participant Approval Status</div>
              <div className="grid sm:grid-cols-2 gap-2 text-xs">
                {room.participants.map((p) => {
                  const v = room.auction.skip_auction_vote?.votes?.[String(p.id)];
                  return (
                    <div
                      key={p.id}
                      className={`px-3 py-2 rounded-lg border flex items-center justify-between ${
                        v === "agree"
                          ? "bg-emerald-500/15 border-emerald-500/40 text-emerald-200"
                          : v === "reject"
                          ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                          : "bg-slate-900 border-slate-700 text-slate-200"
                      }`}
                    >
                      <span className="font-semibold">{p.display_name}</span>
                      <span className="font-mono text-[10px] uppercase">
                        {v ? v : p.is_connected ? "Pending" : "Disconnected"}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-3 pt-2 border-t border-slate-800">
              {!room.auction.skip_auction_vote?.votes?.[String(participantId)] ? (
                <>
                  <button
                    disabled={busy}
                    onClick={() => runAction(() => api.voteSkipEntireAuction(room.room_code, sessionToken, false))}
                    className="secondary-btn text-xs px-4 py-2.5 border-rose-500/50 text-rose-200"
                  >
                    Reject &amp; Keep Auctioning
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => runAction(() => api.voteSkipEntireAuction(room.room_code, sessionToken, true))}
                    className="gold-btn text-xs px-5 py-2.5"
                  >
                    Agree &amp; Skip Entire Auction
                  </button>
                </>
              ) : (
                <div className="text-xs text-slate-400">
                  Your vote is recorded. Waiting for remaining connected participants…
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {/* Demand-Based Accelerated Auction: Requirement Selection & Live Progress */}
      {room.accelerated?.active && (
        <div className="broadcast-panel p-5 border border-sky-500/40 bg-sky-500/5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <div className="text-xs font-bold uppercase tracking-widest text-sky-400">
                Demand-Based Accelerated Auction {room.accelerated.round_num > 0 ? `(Round #${room.accelerated.round_num})` : ""}
              </div>
              <p className="text-xs text-slate-300 mt-0.5">
                {room.accelerated.phase === "collecting_requirements"
                  ? "Select your franchise's remaining role requirements below. Host will launch the combined deduplicated pool."
                  : "Accelerated round in progress! Progress updates automatically after every purchase or RTM claim."}
              </p>
            </div>
            {isHost && (
              <div className="flex gap-2">
                {room.accelerated.phase === "collecting_requirements" && (
                  <button
                    disabled={busy}
                    onClick={() => runAction(() => api.launchAcceleratedRound(room.room_code, sessionToken))}
                    className="gold-btn text-xs px-4 py-2"
                  >
                    Launch Accelerated Round
                  </button>
                )}
                <button
                  disabled={busy}
                  onClick={() => runAction(() => api.endAcceleratedRound(room.room_code, sessionToken))}
                  className="secondary-btn text-xs px-3 py-2"
                >
                  Return to Normal Auction
                </button>
              </div>
            )}
          </div>

          {room.accelerated.phase === "collecting_requirements" && myTeam && (
            <div className="space-y-3 pt-2 border-t border-slate-800">
              <div className="text-xs text-slate-300">
                <strong>{myTeam.code}</strong> Remaining Capacity: <strong>{myTeam.vacant_slots}</strong> slots · Overseas left:{" "}
                <strong>{Math.max(0, room.rules.max_overseas_in_squad - myTeam.overseas_count)}</strong>
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                {room.accelerated.roles_catalog.map((r) => (
                  <label key={r.key} className="bg-slate-950/70 border border-slate-800 rounded-lg p-2 text-xs space-y-1">
                    <div className="text-slate-300 font-medium">{r.label}</div>
                    <input
                      type="number"
                      min={0}
                      max={myTeam.vacant_slots}
                      value={accelDraft[r.key] ?? room.accelerated?.requirements?.[String(myTeam.id)]?.[r.key] ?? 0}
                      onChange={(e) => setAccelDraft((prev) => ({ ...prev, [r.key]: Math.max(0, Number(e.target.value)) }))}
                      className="w-full bg-slate-900 border border-slate-700 rounded px-2 py-1 text-white"
                    />
                  </label>
                ))}
              </div>
              <button
                disabled={busy}
                onClick={() => runAction(() => api.submitAcceleratedRequirements(room.room_code, sessionToken, accelDraft))}
                className="gold-btn text-xs px-4 py-2"
              >
                Submit {myTeam.code} Requirements
              </button>
            </div>
          )}

          {room.accelerated.progress.length > 0 && (
            <div className="overflow-x-auto pt-2 border-t border-slate-800">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                    <th className="py-1.5 pr-3">Team</th>
                    <th className="py-1.5 pr-3">Requirement</th>
                    <th className="py-1.5 pr-2 text-right">Needed</th>
                    <th className="py-1.5 text-right">Filled</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {room.accelerated.progress.map((row, idx) => (
                    <tr key={idx}>
                      <td className="py-1.5 pr-3 font-semibold text-white">{row.team_code}</td>
                      <td className="py-1.5 pr-3 text-slate-300">{row.role_label}</td>
                      <td className="py-1.5 pr-2 text-right text-slate-200">{row.needed}</td>
                      <td className={`py-1.5 text-right font-bold ${row.filled >= row.needed ? "text-emerald-300" : "text-amber-300"}`}>
                        {row.filled}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {phase === "pool_exhausted" && (
        <div className="bg-amber-500/15 border border-amber-400/40 text-amber-200 px-4 py-3 rounded-lg text-xs flex flex-wrap items-center justify-between gap-3">
          <span>
            All players in the auction pool have been processed. The auction will only end once the host clicks{" "}
            <strong>End Auction &amp; Score</strong>.
          </span>
          {isHost && (
            <button
              disabled={busy}
              onClick={() => setShowFinishConfirm(true)}
              className="gold-btn text-xs px-3 py-1.5 flex items-center gap-1"
            >
              <Flag className="w-3.5 h-3.5" /> End Auction &amp; Score
            </button>
          )}
        </div>
      )}

      {showFinishConfirm && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="broadcast-panel max-w-md w-full p-6 space-y-4 border border-slate-700">
            <div className="flex items-center gap-2 text-amber-400 font-display font-bold text-xl">
              <Flag className="w-5 h-5" /> Confirm End Auction
            </div>
            <p className="text-xs text-slate-300 leading-relaxed">
              Ending the auction will lock all squads and generate final rankings. Each franchise is expected to have at
              least <strong>{room.settings.effective_min_squad}</strong> players.
            </p>
            {(() => {
              const underMin = room.teams.filter((t) => t.squad_count < room.settings.effective_min_squad);
              if (underMin.length === 0) {
                return (
                  <div className="bg-emerald-500/10 border border-emerald-500/30 text-emerald-200 px-3 py-2 rounded-lg text-xs">
                    All franchises meet the {room.settings.effective_min_squad}-player minimum.
                  </div>
                );
              }
              return (
                <div className="bg-amber-500/10 border border-amber-500/30 text-amber-200 px-3 py-2.5 rounded-lg text-xs space-y-1">
                  <div className="font-semibold">
                    {underMin.length} franchise(s) are still below {room.settings.effective_min_squad} players:
                  </div>
                  <div className="text-[11px] text-amber-100/90">
                    {underMin.map((t) => `${t.code} (${t.squad_count}/${room.settings.effective_min_squad})`).join(" · ")}
                  </div>
                </div>
              );
            })()}
            <div className="flex items-center justify-end gap-2 pt-2">
              <button
                disabled={busy}
                onClick={() => setShowFinishConfirm(false)}
                className="secondary-btn text-xs px-4 py-2"
              >
                Keep Auctioning
              </button>
              <button
                disabled={busy}
                onClick={async () => {
                  await runAction(() => api.finishNow(room.room_code, sessionToken, true));
                  setShowFinishConfirm(false);
                }}
                className="gold-btn text-xs px-4 py-2"
              >
                Confirm &amp; End Auction
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main 12-col layout */}
      <div className="grid lg:grid-cols-12 gap-4 items-start">
        {/* Left: Live Auction Podium (8 cols) */}
        <div className="lg:col-span-8 space-y-4">
          {lot ? (
            <div
              key={lot.season_player_id}
              className="broadcast-panel overflow-hidden relative animate-bid-pop"
              style={{
                borderTop: `4px solid ${highestTeam?.primary_color || "#f5c542"}`,
              }}
            >
              {/* Countdown bar */}
              <div className="h-1.5 bg-slate-900 w-full">
                <div
                  className={`h-full transition-all duration-100 ${
                    localTimer <= 3 ? "bg-rose-500" : localTimer <= 6 ? "bg-amber-400" : "bg-emerald-400"
                  }`}
                  style={{ width: `${timerPct}%` }}
                />
              </div>

              <div className="p-6 space-y-5">
                {/* Player Header */}
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-5">
                  <div className="flex items-center gap-5">
                    <PlayerAvatar
                      name={lot.full_name}
                      role={lot.primary_role}
                      isOverseas={lot.is_overseas}
                      accentColor={highestTeam?.primary_color || "#f5c542"}
                      size="lg"
                    />
                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="px-2 py-0.5 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 text-[10px] font-bold uppercase tracking-wider">
                          Lot #{room.auction.current_lot_index + 1}
                        </span>
                        <span className="text-[11px] uppercase tracking-widest text-amber-400 font-semibold">
                          {lot.lot_set}
                          {room.auction.current_set_name ? ` (${room.auction.current_set_remaining ?? 0} left in set)` : ""}
                        </span>
                        <span className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${roleBadgeClass(lot.primary_role)}`}>
                          {roleLabel(lot.primary_role)}
                        </span>
                        {lot.rtm_eligible && lot.previous_team_code && (
                          <span className="px-2 py-0.5 rounded text-[10px] font-bold uppercase bg-amber-400/20 text-amber-300 border border-amber-400/40">
                            RTM Eligible • {lot.previous_team_code}
                          </span>
                        )}
                      </div>
                      <button
                        onClick={() => setProfilePlayerId(lot.player_id)}
                        className="font-display font-extrabold text-4xl md:text-5xl text-white hover:text-amber-300 leading-none text-left transition"
                        title="View Global Cricket Profile"
                      >
                        {lot.full_name}
                      </button>
                      <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-300">
                        <span>{lot.nationality}</span>
                        {lot.batting_style && <span>• {lot.batting_style}</span>}
                        {lot.bowling_style && <span>• {lot.bowling_style}</span>}
                      </div>
                      <div className="flex flex-wrap gap-1.5 pt-1">
                        {(lot.role_labels?.positions || []).map((pos) => (
                          <span key={pos} className="tag-pill border-sky-500/40 text-sky-200">{pos}</span>
                        ))}
                        {(lot.role_labels?.phases || []).map((ph) => (
                          <span key={ph} className="tag-pill border-amber-500/40 text-amber-200">{ph}</span>
                        ))}
                        {!lot.role_labels && (
                          <>
                            {lot.is_opener && <span className="tag-pill">Opener</span>}
                            {lot.is_finisher && <span className="tag-pill">Finisher</span>}
                            {lot.powerplay_bowler && <span className="tag-pill">Powerplay</span>}
                            {lot.death_bowler && <span className="tag-pill">Death Overs</span>}
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Timer Badge */}
                  <div className="flex sm:flex-col items-center justify-between sm:justify-center bg-slate-950/80 border border-slate-800 rounded-xl px-5 py-3 min-w-[116px]">
                    <div className="flex items-center gap-1 text-[10px] uppercase tracking-widest text-slate-400">
                      <Timer className="w-3 h-3" /> Timer
                    </div>
                    <div
                      className={`font-display-num text-5xl font-extrabold leading-none ${
                        localTimer <= 3 ? "text-rose-400" : localTimer <= 6 ? "text-amber-300" : "text-white"
                      }`}
                    >
                      {room.status === "paused"
                        ? "PAUSED"
                        : room.settings.hammer_mode === "manual" && localTimer <= 0 && phase === "bidding"
                        ? "HOLD"
                        : `${localTimer.toFixed(1)}s`}
                    </div>
                  </div>
                </div>

                {/* Auctioneer Bot Call Banner */}
                {room.auction.auctioneer_call && (
                  <div className="flex items-center justify-between gap-3 bg-slate-900/90 border border-slate-700/80 rounded-lg px-3.5 py-2 text-xs">
                    <div className="flex items-center gap-2 text-amber-200 font-medium">
                      <Bot className="w-4 h-4 text-amber-400 shrink-0" />
                      <span>{room.auction.auctioneer_call}</span>
                    </div>
                    <span className="text-[10px] uppercase tracking-wider text-slate-400 shrink-0">
                      {room.settings.hammer_mode === "manual" ? "Manual Hammer" : "Bot Auto-Hammer"}
                    </span>
                  </div>
                )}

                {/* Season Scouting Stats Card for Analysing & Bidding */}
                {lot.stats && (
                  <div className="bg-slate-900/65 border border-slate-800 rounded-xl p-3.5 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="uppercase tracking-widest text-sky-300 font-semibold">
                        IPL {room.season.year} Scouting &amp; Performance Stats
                      </span>
                      {myTeam && (
                        <span className="text-slate-300">
                          Squad Fit:{" "}
                          <strong className="text-amber-300">
                            {(myTeam.roles[lot.primary_role] || 0) === 0
                              ? `High Need (${lot.primary_role})`
                              : `${myTeam.roles[lot.primary_role]} ${lot.primary_role} in squad`}
                          </strong>
                        </span>
                      )}
                    </div>
                    {lot.stats.stats_available ? (
                      <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 text-xs">
                        {lot.stats.matches !== null && lot.stats.matches !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Matches</div>
                            <div className="font-display-num text-lg font-bold text-white">{lot.stats.matches}</div>
                          </div>
                        )}
                        {lot.stats.runs !== null && lot.stats.runs !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Runs</div>
                            <div className="font-display-num text-lg font-bold text-sky-300">{lot.stats.runs}</div>
                          </div>
                        )}
                        {lot.stats.batting_average !== null && lot.stats.batting_average !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Bat Avg</div>
                            <div className="font-display-num text-lg font-bold text-white">{lot.stats.batting_average}</div>
                          </div>
                        )}
                        {lot.stats.strike_rate !== null && lot.stats.strike_rate !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Strike Rate</div>
                            <div className="font-display-num text-lg font-bold text-amber-300">{lot.stats.strike_rate}</div>
                          </div>
                        )}
                        {lot.stats.highest_score && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">High Score</div>
                            <div className="font-display-num text-lg font-bold text-white">{lot.stats.highest_score}</div>
                          </div>
                        )}
                        {(lot.stats.fifties !== null && lot.stats.fifties !== undefined) ||
                        (lot.stats.hundreds !== null && lot.stats.hundreds !== undefined) ? (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">100s / 50s</div>
                            <div className="font-display-num text-lg font-bold text-white">
                              {lot.stats.hundreds ?? 0} / {lot.stats.fifties ?? 0}
                            </div>
                          </div>
                        ) : null}
                        {lot.stats.wickets !== null && lot.stats.wickets !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Wickets</div>
                            <div className="font-display-num text-lg font-bold text-emerald-300">{lot.stats.wickets}</div>
                          </div>
                        )}
                        {lot.stats.economy !== null && lot.stats.economy !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Economy</div>
                            <div className="font-display-num text-lg font-bold text-white">{lot.stats.economy}</div>
                          </div>
                        )}
                        {lot.stats.bowling_average !== null && lot.stats.bowling_average !== undefined && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Bowl Avg</div>
                            <div className="font-display-num text-lg font-bold text-white">{lot.stats.bowling_average}</div>
                          </div>
                        )}
                        {lot.stats.best_bowling && (
                          <div className="bg-slate-950/70 rounded px-2.5 py-1.5">
                            <div className="text-[10px] text-slate-400">Best Bowl</div>
                            <div className="font-display-num text-lg font-bold text-emerald-300">{lot.stats.best_bowling}</div>
                          </div>
                        )}
                      </div>
                    ) : (
                      <div className="text-xs text-slate-400">
                        Verified season stats unavailable for this player (flagged as unrated).
                      </div>
                    )}
                  </div>
                )}

                {/* Live Auction Forecast & Fun Prediction Mini-Game */}
                {lot.forecast && (
                  <div className="bg-slate-950/60 border border-slate-800 rounded-xl p-3.5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-[11px] uppercase tracking-wider text-indigo-300 font-semibold">
                          Market Forecast:
                        </span>
                        <span className="font-mono font-bold text-white">
                          {formatMoney(lot.forecast.predicted_min, room.rules.currency)} –{" "}
                          {formatMoney(lot.forecast.predicted_max, room.rules.currency)}
                        </span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                            lot.forecast.demand_level === "Hot"
                              ? "bg-rose-500/20 text-rose-300 border border-rose-500/40"
                              : lot.forecast.demand_level === "Moderate"
                              ? "bg-amber-400/20 text-amber-300 border border-amber-400/40"
                              : "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                          }`}
                        >
                          {lot.forecast.demand_level} Demand
                        </span>
                      </div>

                      {lot.forecast.contenders.length > 0 && (
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[10px] uppercase text-slate-400">Likely Suitors:</span>
                          {lot.forecast.contenders.map((c) => (
                            <span
                              key={c.code}
                              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 border border-slate-700 text-[10px]"
                              title={c.reason}
                            >
                              <span className="w-2 h-2 rounded-full" style={{ backgroundColor: c.primary_color }} />
                              <strong className="text-white">{c.code}</strong>
                              <span className="text-slate-400">({c.reason})</span>
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    {phase === "bidding" && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-slate-800/80 text-[11px]">
                        <span className="text-slate-400 mr-1">🎯 Your Call:</span>
                        {(
                          [
                            { id: "bargain", label: "Bargain (<2x)" },
                            { id: "fair", label: "Fair (2x–4x)" },
                            { id: "war", label: "Bidding War (4x+)" },
                            { id: "unsold", label: "Unsold" },
                          ] as const
                        ).map((opt) => {
                          const picked = predictions[lot.season_player_id] === opt.id;
                          return (
                            <button
                              key={opt.id}
                              type="button"
                              onClick={() =>
                                setPredictions((prev) => ({ ...prev, [lot.season_player_id]: opt.id }))
                              }
                              className={`px-2.5 py-1 rounded-md border font-medium transition-colors ${
                                picked
                                  ? "bg-indigo-500 text-white border-indigo-400"
                                  : "bg-slate-900 text-slate-300 border-slate-700 hover:border-indigo-400/60"
                              }`}
                            >
                              {opt.label}
                            </button>
                          );
                        })}
                      </div>
                    )}
                  </div>
                )}

                {/* Bid Display Banner */}
                <div className="grid sm:grid-cols-3 gap-3 bg-slate-950/70 border border-slate-800/90 rounded-xl p-4">
                  <div>
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Base Price</div>
                    <div className="font-display-num text-3xl font-bold text-slate-200 mt-0.5">
                      {formatMoney(lot.base_price, room.rules.currency)}
                    </div>
                  </div>
                  <div key={lot.current_bid ?? 0} className="animate-bid-pop">
                    <div className="text-[11px] uppercase tracking-wider text-amber-400">
                      {lot.current_bid ? "Current Highest Bid" : "Opening Bid"}
                    </div>
                    <div className="font-display-num text-4xl font-extrabold text-amber-300 mt-0.5">
                      {formatMoney(lot.current_bid ?? lot.base_price, room.rules.currency)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[11px] uppercase tracking-wider text-slate-400">Highest Bidder</div>
                    {highestTeam ? (
                      <div className="flex items-center gap-2 mt-1">
                        <span
                          className="w-3.5 h-8 rounded-sm shrink-0"
                          style={{ backgroundColor: highestTeam.primary_color }}
                        />
                        <div>
                          <div className="font-display font-bold text-2xl text-white leading-none">
                            {highestTeam.code}
                          </div>
                          <div className="text-[11px] text-slate-400 flex items-center gap-1">
                            {highestTeam.is_ai ? <Bot className="w-3 h-3" /> : null}
                            {highestTeam.owner_name}
                          </div>
                        </div>
                      </div>
                    ) : (
                      <div className="text-sm text-slate-500 mt-2">No bids yet</div>
                    )}
                  </div>
                </div>

                {/* Live Bidding War Strip */}
                {recentBids.length > 0 && (
                  <div className="flex items-center gap-2 overflow-x-auto pb-1">
                    <span className="text-[10px] uppercase tracking-wider text-slate-500 shrink-0">Bid War:</span>
                    {recentBids.map((b, i) => (
                      <span
                        key={b.id}
                        className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-full text-[11px] border shrink-0 ${
                          i === 0
                            ? "bg-amber-400/15 border-amber-400/50 text-amber-200 font-semibold"
                            : "bg-slate-900 border-slate-800 text-slate-300"
                        }`}
                      >
                        <span className="w-2 h-2 rounded-full" style={{ backgroundColor: b.team_color }} />
                        <span>{b.team_code}</span>
                        <span className="font-mono">{formatMoney(b.amount, room.rules.currency)}</span>
                      </span>
                    ))}
                  </div>
                )}

                {/* Phase Banners: SOLD / UNSOLD / RTM */}
                {phase === "sold" && (() => {
                  const winnerTeam = room.teams.find(
                    (t) => t.id === (lot.final_winner_team_id ?? lot.current_bidder_team_id)
                  );
                  if (!winnerTeam) return null;
                  const isRtmClaim = Boolean(rtmTeam && winnerTeam.id === rtmTeam.id && lot.rtm_original_bid !== null);
                  return (
                    <div className="bg-emerald-500/15 border border-emerald-400/50 rounded-xl p-4 text-center space-y-1">
                      <div className="font-display font-extrabold text-3xl text-emerald-300 tracking-wide">
                        {isRtmClaim ? "RTM CLAIMED BY" : "SOLD TO"} {winnerTeam.name.toUpperCase()} FOR{" "}
                        {formatMoney(lot.current_bid, room.rules.currency)}!
                      </div>
                      {isRtmClaim && (
                        <div className="text-xs text-emerald-200/80">
                          Acquired via Right to Match card (matched highest bid of {formatMoney(lot.rtm_original_bid, room.rules.currency)})
                        </div>
                      )}
                    </div>
                  );
                })()}

                {phase === "unsold" && (
                  <div className="bg-slate-800/80 border border-slate-600 rounded-xl p-4 text-center">
                    <div className="font-display font-extrabold text-3xl text-slate-300 tracking-wide">
                      UNSOLD — {room.auction.round_number === 1 ? "Returns in Accelerated Round 2" : "Remains Unsold"}
                    </div>
                  </div>
                )}

                {(phase === "rtm_pending" || phase === "rtm_final_match") && rtmTeam && (
                  <div className="bg-amber-400/15 border border-amber-400/60 rounded-xl p-4 flex flex-col sm:flex-row items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-bold uppercase tracking-widest text-amber-300">
                        {phase === "rtm_final_match" ? "Final RTM Match Decision" : "Right to Match (RTM) Active!"}
                      </div>
                      <div className="text-sm text-white mt-0.5">
                        <strong>{rtmTeam.code}</strong> can match{" "}
                        <strong>{formatMoney(lot.current_bid, room.rules.currency)}</strong> to reclaim {lot.full_name} ({rtmTeam.rtm_cards_remaining} RTM left).
                      </div>
                    </div>
                    {isMyRtmDecision && (
                      <div className="flex gap-2 shrink-0">
                        <button
                          disabled={busy}
                          onClick={() => runAction(() => api.rtmDecision(room.room_code, sessionToken, true))}
                          className="gold-btn text-xs px-4 py-2"
                        >
                          Exercise RTM
                        </button>
                        <button
                          disabled={busy}
                          onClick={() => runAction(() => api.rtmDecision(room.room_code, sessionToken, false))}
                          className="secondary-btn text-xs px-4 py-2"
                        >
                          Decline
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {phase === "rtm_counter" && highestTeam && rtmTeam && (
                  <div className="bg-indigo-500/15 border border-indigo-400/60 rounded-xl p-4 space-y-3">
                    <div className="text-xs font-bold uppercase tracking-widest text-indigo-300">
                      IPL {room.season.year} Updated RTM Counter-Bid
                    </div>
                    <p className="text-sm text-white">
                      <strong>{rtmTeam.code}</strong> matched your bid! As highest bidder, <strong>{highestTeam.code}</strong> gets ONE final raise opportunity.
                    </p>
                    {isMyRtmCounter && (
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="number"
                          placeholder={`Min ${lot.next_valid_bid}`}
                          value={customCounter}
                          onChange={(e) => setCustomCounter(e.target.value)}
                          className="bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-sm text-white w-44"
                        />
                        <button
                          disabled={busy}
                          onClick={() =>
                            runAction(() =>
                              api.rtmCounter(
                                room.room_code,
                                sessionToken,
                                customCounter ? Number(customCounter) : lot.next_valid_bid
                              )
                            )
                          }
                          className="gold-btn text-xs px-4 py-2"
                        >
                          Raise Final Bid
                        </button>
                        <button
                          disabled={busy}
                          onClick={() => runAction(() => api.rtmCounter(room.room_code, sessionToken, null))}
                          className="secondary-btn text-xs px-4 py-2"
                        >
                          Pass (Let {rtmTeam.code} Match)
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {/* Bidding Action Bar + Quick Jump Controls */}
                {myTeam ? (
                  <div className="flex flex-col gap-3 pt-1 border-t border-slate-800/80">
                    <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-300">
                      <div>
                        Controlling: <strong className="text-white">{myTeam.code}</strong> · Purse:{" "}
                        <strong className="text-amber-300">{formatMoney(myTeam.remaining_purse, room.rules.currency)}</strong>
                      </div>
                      <div className="text-slate-400">
                        Squad: {myTeam.squad_count}/{room.settings.effective_max_squad} · Overseas:{" "}
                        <strong className="text-white">
                          {myTeam.overseas_count}/{room.rules.max_overseas_in_squad}
                        </strong>{" "}
                        (XI limit: {room.rules.max_overseas_in_xi})
                        {room.settings.enable_rtm && room.rules.rtm_enabled ? ` · RTM: ${myTeam.rtm_cards_remaining}` : ""}
                      </div>
                    </div>

                    {myTeam.budget_analysis &&
                      phase === "bidding" &&
                      lot.next_valid_bid > myTeam.budget_analysis.safe_next_bid_budget &&
                      myTeam.budget_analysis.players_required > 1 && (
                        <div className="text-[11px] bg-amber-500/10 border border-amber-500/30 text-amber-200 rounded-lg px-3 py-2">
                          <strong>Reserve Warning:</strong> You have {formatMoney(myTeam.remaining_purse, room.rules.currency)} remaining,
                          but {formatMoney(myTeam.budget_analysis.reserve_after_one_buy, room.rules.currency)} should be reserved for your
                          remaining {myTeam.budget_analysis.players_required - 1} minimum slot(s). Safe bidding budget:{" "}
                          <strong>{formatMoney(myTeam.budget_analysis.safe_bidding_budget, room.rules.currency)}</strong>.
                        </div>
                      )}

                    {(room.auction.skipped_team_codes?.length || room.auction.all_humans_skipped) && phase === "bidding" && (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] bg-slate-900/80 border border-slate-800 rounded-lg px-3 py-1.5">
                        <span className="text-slate-400">
                          Skipped:{" "}
                          <strong className="text-slate-200">
                            {room.auction.skipped_team_codes?.length
                              ? room.auction.skipped_team_codes.join(", ")
                              : "None"}
                          </strong>
                        </span>
                        {room.auction.all_humans_skipped && (
                          <span className="text-indigo-300 font-semibold flex items-center gap-1">
                            <Bot className="w-3.5 h-3.5" /> All humans skipped — AI evaluating &amp; bidding…
                          </span>
                        )}
                      </div>
                    )}

                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        disabled={!canBid || busy}
                        onClick={() => runAction(() => api.placeBid(room.room_code, sessionToken, lot.next_valid_bid))}
                        className="gold-btn flex-1 min-w-[200px] flex items-center justify-center gap-2 text-base px-5 py-3 shadow-lg shadow-amber-400/10"
                      >
                        <Zap className="w-5 h-5" />
                        {lot.current_bidder_team_id === myTeam.id
                          ? "You Hold Highest Bid"
                          : `Bid ${formatMoney(lot.next_valid_bid, room.rules.currency)}${
                              lot.increment_step ? ` (+${formatMoney(lot.increment_step, room.rules.currency)})` : ""
                            }`}
                      </button>

                      <button
                        disabled={
                          busy ||
                          phase !== "bidding" ||
                          room.status !== "live" ||
                          Boolean(room.auction.skipped_participant_ids?.includes(participantId))
                        }
                        onClick={() => runAction(() => api.skipPlayer(room.room_code, sessionToken))}
                        className="secondary-btn text-xs px-4 py-3 flex items-center gap-1.5 border-slate-600 text-slate-200 hover:border-rose-400/60"
                        title="Skip bidding on this player (AI & other teams can still bid)"
                      >
                        <SkipForward className="w-4 h-4" />
                        {room.auction.skipped_participant_ids?.includes(participantId) ? "Skipped ✓" : "Skip Player"}
                      </button>

                      {(() => {
                        const meP = room.participants.find((p) => p.id === participantId);
                        const isAutoSkip = Boolean(meP?.auto_skip);
                        return (
                          <button
                            disabled={busy}
                            onClick={() => runAction(() => api.toggleAutoSkip(room.room_code, sessionToken, !isAutoSkip))}
                            className={`text-xs px-3.5 py-3 rounded-lg border font-semibold transition-colors ${
                              isAutoSkip
                                ? "bg-indigo-500/25 border-indigo-400 text-indigo-200"
                                : "bg-slate-900 border-slate-700 text-slate-300 hover:border-indigo-400/60"
                            }`}
                            title="Automatically skip eligible lots until turned off"
                          >
                            Auto-Skip: {isAutoSkip ? "ON" : "OFF"}
                          </button>
                        );
                      })()}
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-400 text-center py-2">
                    Spectator mode — you do not control a franchise in this room.
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="broadcast-card p-12 text-center text-slate-400">Waiting for next lot…</div>
          )}

          {/* Upcoming Lots Preview Strip */}
          {upcomingLots.length > 0 && (
            <div className="broadcast-card p-4 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold uppercase tracking-widest text-slate-400">Up Next on the Block</span>
                <button onClick={openLotBoard} className="text-amber-400 hover:text-amber-300 font-medium">
                  View Full Pool →
                </button>
              </div>
              <div className="flex gap-2 overflow-x-auto pb-1">
                {upcomingLots.slice(0, 8).map((u) => (
                  <div
                    key={u.season_player_id}
                    className="bg-slate-900/80 border border-slate-800 rounded-lg px-3 py-2 shrink-0 min-w-[148px]"
                  >
                    <div className="flex items-center justify-between gap-1">
                      <span className={`px-1 rounded text-[9px] font-bold border ${roleBadgeClass(u.primary_role)}`}>
                        {u.primary_role}
                      </span>
                      <span className="text-[10px] font-mono text-amber-300">
                        {formatMoney(u.base_price, room.rules.currency)}
                      </span>
                    </div>
                    <div className="text-xs font-medium text-white truncate mt-1">{u.full_name}</div>
                    <div className="text-[10px] text-slate-400 flex items-center gap-1 mt-0.5">
                      {u.is_overseas ? "Overseas" : "Indian"}
                      {u.rtm_eligible && u.previous_team_code && (
                        <span className="text-amber-300 font-semibold">• RTM {u.previous_team_code}</span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Live Event Feed */}
          <div className="broadcast-card p-4 space-y-2.5">
            <div className="text-xs font-semibold uppercase tracking-widest text-slate-400">Live Auction Feed</div>
            <div className="max-h-44 overflow-y-auto space-y-1.5 pr-1 flex flex-col-reverse">
              {room.events
                .slice()
                .reverse()
                .map((ev, idx) => (
                  <div
                    key={`${ev.ts}-${idx}`}
                    className={`text-xs px-3 py-1.5 rounded border ${
                      ev.kind === "sold"
                        ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-200 font-medium"
                        : ev.kind === "rtm_prompt" || ev.kind === "rtm_counter_prompt"
                        ? "bg-amber-400/10 border-amber-400/30 text-amber-200 font-medium"
                        : ev.kind === "bid"
                        ? "bg-slate-900/90 border-slate-800 text-slate-100"
                        : "bg-slate-950/60 border-slate-800/60 text-slate-400"
                    }`}
                  >
                    {ev.message}
                  </div>
                ))}
            </div>
          </div>
        </div>

        {/* Right: All Franchise Purses (4 cols) */}
        <div className="lg:col-span-4 space-y-2.5">
          <div className="text-xs font-semibold uppercase tracking-widest text-slate-300 flex items-center justify-between px-1">
            <span className="flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-amber-400" /> Franchise Purses ({room.teams.length})
            </span>
            <span className="text-[11px] text-slate-400">AI + Human</span>
          </div>

          <div className="space-y-2">
            {room.teams.map((t) => {
              const isLeading = lot?.current_bidder_team_id === t.id;
              const isMine = t.participant_id === participantId;
              const ownerP = room.participants.find((p) => p.id === t.participant_id);
              const pursePct = Math.min(100, (t.remaining_purse / Math.max(1, t.starting_purse)) * 100);
              return (
                <div
                  key={t.id}
                  style={
                    isLeading
                      ? { borderColor: t.primary_color, boxShadow: `0 0 18px ${t.primary_color}40` }
                      : undefined
                  }
                  className={`p-3 rounded-xl border transition-all ${
                    isLeading
                      ? "bg-slate-900/95 border-2"
                      : isMine
                      ? "bg-slate-900 border-sky-500/60"
                      : "bg-[#0c1322] border-slate-800"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className="w-2.5 h-8 rounded-sm shrink-0"
                        style={{ backgroundColor: t.primary_color }}
                      />
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="font-display font-bold text-lg text-white leading-none">{t.code}</span>
                          {isLeading && (
                            <span
                              className="px-1.5 py-0.5 rounded text-[9px] font-bold uppercase text-slate-950"
                              style={{ backgroundColor: t.primary_color }}
                            >
                              Leading
                            </span>
                          )}
                          {isMine && (
                            <span className="px-1 py-0.5 rounded bg-sky-500/20 text-sky-300 text-[9px] font-bold uppercase">You</span>
                          )}
                          {ownerP?.auto_skip && (
                            <span className="px-1 py-0.5 rounded bg-indigo-500/20 text-indigo-300 text-[9px] font-bold uppercase">Auto-Skip</span>
                          )}
                          {t.is_disconnected_ai_takeover && (
                            <span className="px-1 py-0.5 rounded bg-rose-500/20 text-rose-300 text-[9px] font-bold uppercase">AI Sub</span>
                          )}
                          {t.is_ai && <Bot className="w-3 h-3 text-slate-500 shrink-0" />}
                        </div>
                        <div className="text-[10px] text-slate-400 truncate">
                          {t.squad_count}/{room.settings.effective_min_squad} min · {t.overseas_count}/{room.rules.max_overseas_in_squad} OS
                          {room.settings.enable_rtm && room.rules.rtm_enabled ? ` · RTM ${t.rtm_cards_remaining}` : ""}
                        </div>
                      </div>
                    </div>

                    <div className="text-right shrink-0">
                      <div className="font-display-num text-xl font-bold text-amber-300 leading-none">
                        {formatMoney(t.remaining_purse, room.rules.currency)}
                      </div>
                      <div className="text-[10px] text-slate-500 mt-0.5">
                        B:{t.roles.BAT || 0} W:{t.roles.WK || 0} A:{t.roles.AR || 0} Bo:{t.roles.BOWL || 0}
                      </div>
                    </div>
                  </div>
                  <div className="mt-2 h-1 bg-slate-800 rounded-full overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{ width: `${pursePct}%`, backgroundColor: t.primary_color }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <RtmTrackerSidebar room={room} onOpenPlayerProfile={(pid) => setProfilePlayerId(pid)} />
        </div>
      </div>

      {/* SOLD / UNSOLD Broadcast Popup Overlay */}
      {lot && (phase === "sold" || phase === "unsold") && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4 pointer-events-none">
          <div
            className="broadcast-panel w-full max-w-lg p-7 text-center space-y-4 shadow-2xl animate-bid-pop border-2"
            style={{
              borderColor: phase === "sold" && highestTeam ? highestTeam.primary_color : "#64748b",
            }}
          >
            <div className="flex justify-center">
              <PlayerAvatar
                name={lot.full_name}
                role={lot.primary_role}
                isOverseas={lot.is_overseas}
                accentColor={phase === "sold" && highestTeam ? highestTeam.primary_color : "#64748b"}
                size="lg"
              />
            </div>

            {phase === "sold" && highestTeam ? (
              <>
                <div className="inline-block px-4 py-1 rounded-full bg-emerald-500/20 border border-emerald-400 text-emerald-300 font-display font-extrabold text-2xl tracking-widest uppercase">
                  SOLD!
                </div>
                <h3 className="font-display font-extrabold text-4xl text-white leading-none">{lot.full_name}</h3>
                <div className="bg-slate-950/80 border border-slate-800 rounded-xl p-4 space-y-1">
                  <div className="text-xs uppercase tracking-widest text-slate-400">Acquired By</div>
                  <div className="font-display font-extrabold text-3xl text-white flex items-center justify-center gap-2">
                    <span className="w-3.5 h-3.5 rounded-sm" style={{ backgroundColor: highestTeam.primary_color }} />
                    {highestTeam.name} ({highestTeam.code})
                  </div>
                  <div className="font-display-num text-4xl font-extrabold text-amber-300 pt-1">
                    {formatMoney(lot.current_bid, room.rules.currency)}
                  </div>
                </div>
              </>
            ) : (
              <>
                <div className="inline-block px-4 py-1 rounded-full bg-slate-700/40 border border-slate-500 text-slate-200 font-display font-extrabold text-2xl tracking-widest uppercase">
                  UNSOLD
                </div>
                <h3 className="font-display font-extrabold text-4xl text-white leading-none">{lot.full_name}</h3>
                <p className="text-sm text-slate-300">
                  {room.auction.round_number === 1
                    ? "No bids received — will return in Accelerated Round 2."
                    : "Remains unsold for this auction."}
                </p>
              </>
            )}

            {lastPredResult && lastPredResult.lotId === lot.season_player_id && (
              <div
                className={`rounded-lg px-4 py-2 text-xs font-semibold border ${
                  lastPredResult.won
                    ? "bg-indigo-500/20 border-indigo-400 text-indigo-200"
                    : "bg-slate-900 border-slate-700 text-slate-300"
                }`}
              >
                {lastPredResult.won
                  ? `🎯 Prediction Nailed! (${lastPredResult.label}) · Streak: ${predScore.streak}`
                  : `🎯 Prediction Missed — Outcome: ${lastPredResult.label}`}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Full Lot Board Modal */}
      {showLotBoard && (
        <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="broadcast-panel w-full max-w-4xl max-h-[82vh] flex flex-col overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between gap-3">
              <div>
                <h3 className="font-display font-bold text-2xl text-white">
                  IPL {room.season.year} Full Lot Board
                </h3>
                <p className="text-xs text-slate-400">{lotBoard.length} total players in this season dataset</p>
              </div>
              <button onClick={() => setShowLotBoard(false)} className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-300">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="px-5 py-2.5 border-b border-slate-800 flex flex-wrap gap-1.5 text-xs">
              {["all", "active", "upcoming", "sold", "retained", "draft", "unsold"].map((f) => (
                <button
                  key={f}
                  onClick={() => setLotFilter(f)}
                  className={`px-2.5 py-1 rounded-md capitalize font-medium border ${
                    lotFilter === f
                      ? "bg-amber-400 text-slate-950 border-amber-300"
                      : "bg-slate-900 text-slate-300 border-slate-700 hover:border-slate-500"
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
            <div className="overflow-y-auto p-4">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-400 uppercase tracking-wider border-b border-slate-800">
                    <th className="py-2 pr-3">Player</th>
                    <th className="py-2 pr-3">Role</th>
                    <th className="py-2 pr-3">Base</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2 text-right">Team / Price</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {filteredBoard.map((item) => (
                    <tr key={item.season_player_id}>
                      <td className="py-2 pr-3 font-medium text-white">
                        {item.full_name}{" "}
                        {item.is_overseas && <span className="text-[9px] text-amber-300 ml-1">OS</span>}
                      </td>
                      <td className="py-2 pr-3">
                        <span className={`px-1.5 py-0.5 rounded border text-[10px] ${roleBadgeClass(item.primary_role)}`}>
                          {item.primary_role}
                        </span>
                      </td>
                      <td className="py-2 pr-3 font-mono text-slate-400">
                        {formatMoney(item.base_price, room.rules.currency)}
                      </td>
                      <td className="py-2 pr-3 uppercase text-[10px] font-bold">
                        <span
                          className={
                            item.status === "sold"
                              ? "text-emerald-400"
                              : item.status === "active"
                              ? "text-amber-300"
                              : item.status === "unsold"
                              ? "text-rose-400"
                              : item.status === "retained" || item.status === "draft"
                              ? "text-sky-400"
                              : "text-slate-400"
                          }
                        >
                          {item.status}
                        </span>
                      </td>
                      <td className="py-2 text-right font-mono text-slate-200">
                        {item.sold_to
                          ? `${item.sold_to} · ${formatMoney(item.sold_price, room.rules.currency)}`
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      <AuctionIntelligencePanels
        room={room}
        sessionToken={sessionToken}
        participantId={participantId}
        onOpenPlayerProfile={(pid) => setProfilePlayerId(pid)}
        onRefreshState={() => api.getRoom(room.room_code).then(onRoomUpdated).catch(() => {})}
      />

      <PlayerProfileModal playerId={profilePlayerId} onClose={() => setProfilePlayerId(null)} />

      <style>{`
        .tag-pill {
          padding: 2px 7px;
          border-radius: 9999px;
          font-size: 10px;
          font-weight: 600;
          text-transform: uppercase;
          letter-spacing: 0.04em;
          background: rgba(30, 41, 59, 0.9);
          border: 1px solid rgba(71, 85, 105, 0.6);
          color: #cbd5e1;
        }
      `}</style>
    </div>
  );
};
