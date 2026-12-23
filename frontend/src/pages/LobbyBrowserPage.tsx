import React, { useEffect, useState } from "react";
import { Plus, LogIn, RefreshCw, Users } from "lucide-react";
import { api, loadSession } from "../api";
import type { RoomSummary, SeasonSummary } from "../types";

interface LobbyBrowserPageProps {
  defaultSeasonYear?: number;
  onRoomEntered: (payload: { roomCode: string; sessionToken: string; participantId: number; displayName: string }) => void;
}

export const LobbyBrowserPage: React.FC<LobbyBrowserPageProps> = ({
  defaultSeasonYear = 2018,
  onRoomEntered,
}) => {
  const [seasons, setSeasons] = useState<SeasonSummary[]>([]);
  const [rooms, setRooms] = useState<RoomSummary[]>([]);
  const [seasonYear, setSeasonYear] = useState<number>(defaultSeasonYear);
  const [roomName, setRoomName] = useState(`IPL ${defaultSeasonYear} Mega Room`);
  const [hostName, setHostName] = useState("Team Owner");
  const [aiDifficulty, setAiDifficulty] = useState("medium");
  const [hammerMode, setHammerMode] = useState<"auto" | "manual">("auto");
  const [timerSec, setTimerSec] = useState(12);
  const [enableRetentions, setEnableRetentions] = useState(true);
  const [enableRtm, setEnableRtm] = useState(true);
  const [purseMode, setPurseMode] = useState("historical");
  const [hostRole, setHostRole] = useState<"franchise_owner" | "auctioneer" | "spectator">("franchise_owner");

  const [joinCode, setJoinCode] = useState("");
  const [joinName, setJoinName] = useState("Challenger");
  const [joinRole, setJoinRole] = useState<"franchise_owner" | "auctioneer" | "spectator">("franchise_owner");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const loadRooms = () => {
    api.getRooms().then(setRooms).catch(() => {});
  };

  useEffect(() => {
    api.getSeasons().then((list) => {
      const playable = list.filter((s) => s.data_status === "verified_playable");
      setSeasons(playable);
      if (playable.some((s) => s.year === defaultSeasonYear)) {
        setSeasonYear(defaultSeasonYear);
      } else if (playable.length) {
        setSeasonYear(playable[0].year);
      }
    });
    loadRooms();
  }, [defaultSeasonYear]);

  const selectedSeason = seasons.find((s) => s.year === seasonYear);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const res = await api.createRoom({
        season_year: seasonYear,
        room_name: roomName.trim() || `IPL ${seasonYear} Auction`,
        host_name: hostName.trim() || "Host",
        ai_difficulty: aiDifficulty,
        hammer_mode: hammerMode,
        bid_timer_seconds: timerSec,
        enable_retentions: enableRetentions,
        enable_rtm: enableRtm,
        purse_mode: purseMode,
        host_role: hostRole,
      });
      onRoomEntered({
        roomCode: res.room.room_code,
        sessionToken: res.session_token,
        participantId: res.participant_id,
        displayName: hostName.trim() || "Host",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create room");
    } finally {
      setBusy(false);
    }
  };

  const handleJoin = async (codeOverride?: string) => {
    const code = (codeOverride ?? joinCode).trim().toUpperCase();
    if (!code) {
      setError("Enter a 6-character room code.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      const existing = loadSession(code);
      const res = await api.joinRoom(code, {
        display_name: existing?.displayName || joinName.trim() || "Player",
        session_token: existing?.sessionToken || null,
        role: joinRole,
      });
      onRoomEntered({
        roomCode: res.room.room_code,
        sessionToken: res.session_token,
        participantId: res.participant_id,
        displayName: existing?.displayName || joinName.trim() || "Player",
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to join room");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 py-8 space-y-6">
      <div className="border-b border-slate-800 pb-4">
        <h1 className="font-display font-extrabold text-4xl text-white">
          MULTIPLAYER <span className="text-amber-400">AUCTION ROOMS</span>
        </h1>
        <p className="text-sm text-slate-400 mt-1">
          Up to 8 human managers per room. AI automatically takes control of every unclaimed franchise.
        </p>
      </div>

      {error && (
        <div className="bg-rose-500/15 border border-rose-500/40 text-rose-200 px-4 py-3 rounded-lg text-sm">
          {error}
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-6">
        {/* Create Room */}
        <form onSubmit={handleCreate} className="lg:col-span-7 broadcast-panel p-6 space-y-4">
          <div className="flex items-center gap-2 text-amber-400 font-semibold text-sm uppercase tracking-wider">
            <Plus className="w-4 h-4" /> Create New Auction Room
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">IPL Season (Verified)</span>
              <select
                value={seasonYear}
                onChange={(e) => {
                  const y = Number(e.target.value);
                  setSeasonYear(y);
                  setRoomName(`IPL ${y} Auction Room`);
                }}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                {seasons.map((s) => (
                  <option key={s.year} value={s.year}>
                    IPL {s.year} ({s.team_count} teams · {s.currency}{s.rtm_enabled ? " · RTM" : ""})
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">Your Manager Name</span>
              <input
                value={hostName}
                onChange={(e) => setHostName(e.target.value)}
                required
                maxLength={60}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs sm:col-span-2">
              <span className="text-slate-300 font-medium">Room Name</span>
              <input
                value={roomName}
                onChange={(e) => setRoomName(e.target.value)}
                maxLength={100}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">AI Difficulty</span>
              <select
                value={aiDifficulty}
                onChange={(e) => setAiDifficulty(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                <option value="easy">Easy (Relaxed bidding)</option>
                <option value="medium">Medium (Balanced strategy)</option>
                <option value="hard">Hard (Disciplined &amp; aggressive)</option>
              </select>
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">Purse Mode</span>
              <select
                value={purseMode}
                onChange={(e) => setPurseMode(e.target.value)}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                <option value="historical">Exact Historical Purse</option>
                <option value="scaled">Scaled MVP Pool Purse</option>
              </select>
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">Bid Countdown Timer (sec)</span>
              <input
                type="number"
                min={5}
                max={45}
                value={timerSec}
                onChange={(e) => setTimerSec(Number(e.target.value))}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              />
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">Auctioneer Bot Hammer</span>
              <select
                value={hammerMode}
                onChange={(e) => setHammerMode(e.target.value as "auto" | "manual")}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                <option value="auto">Bot Auto-Hammer (Closes on timer)</option>
                <option value="manual">Manual Hammer (Wait until Host drops hammer)</option>
              </select>
            </label>

            <label className="space-y-1.5 text-xs">
              <span className="text-slate-300 font-medium">Your Role</span>
              <select
                value={hostRole}
                onChange={(e) => setHostRole(e.target.value as "franchise_owner" | "auctioneer" | "spectator")}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                <option value="franchise_owner">Franchise Owner (Bid &amp; Manage)</option>
                <option value="auctioneer">Auctioneer Only (Control Auction)</option>
                <option value="spectator">Spectator (Watch Only)</option>
              </select>
            </label>

            <div className="flex flex-col justify-center gap-2 pt-2 text-xs">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={enableRetentions}
                  onChange={(e) => setEnableRetentions(e.target.checked)}
                  className="accent-amber-400"
                />
                <span className="text-slate-200">Apply historical pre-auction retentions</span>
              </label>
              <label className={`flex items-center gap-2 ${selectedSeason?.rtm_enabled ? "cursor-pointer" : "opacity-45"}`}>
                <input
                  type="checkbox"
                  disabled={!selectedSeason?.rtm_enabled}
                  checked={enableRtm && Boolean(selectedSeason?.rtm_enabled)}
                  onChange={(e) => setEnableRtm(e.target.checked)}
                  className="accent-amber-400"
                />
                <span className="text-slate-200">
                  Enable Right to Match (RTM){selectedSeason && !selectedSeason.rtm_enabled ? ` — N/A in ${selectedSeason.year}` : ""}
                </span>
              </label>
            </div>
          </div>

          <button disabled={busy} type="submit" className="gold-btn w-full py-3">
            {busy ? "Creating Room…" : "Create Room & Enter Lobby"}
          </button>
        </form>

        {/* Join by Code + Recent Rooms */}
        <div className="lg:col-span-5 space-y-5">
          <div className="broadcast-card p-6 space-y-4">
            <div className="flex items-center gap-2 text-sky-400 font-semibold text-sm uppercase tracking-wider">
              <LogIn className="w-4 h-4" /> Join Room by Code
            </div>
            <div className="space-y-3">
              <input
                value={joinCode}
                onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                placeholder="Enter 6-char code (e.g. A7K2M9)"
                maxLength={12}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white font-mono tracking-widest text-sm uppercase focus:border-amber-400 outline-none"
              />
              <input
                value={joinName}
                onChange={(e) => setJoinName(e.target.value)}
                placeholder="Your manager name"
                maxLength={60}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              />
              <select
                value={joinRole}
                onChange={(e) => setJoinRole(e.target.value as "franchise_owner" | "auctioneer" | "spectator")}
                className="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2.5 text-white text-sm focus:border-amber-400 outline-none"
              >
                <option value="franchise_owner">Join as Franchise Owner</option>
                <option value="auctioneer">Join as Auctioneer Only</option>
                <option value="spectator">Join as Spectator</option>
              </select>
              <button disabled={busy} onClick={() => handleJoin()} className="secondary-btn w-full">
                Join Auction Room
              </button>
            </div>
          </div>

          <div className="broadcast-card p-5 space-y-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
                <Users className="w-3.5 h-3.5" /> Recent Rooms
              </span>
              <button onClick={loadRooms} className="text-slate-400 hover:text-white p-1" title="Refresh">
                <RefreshCw className="w-3.5 h-3.5" />
              </button>
            </div>
            {rooms.length === 0 ? (
              <div className="text-xs text-slate-500 py-4 text-center">No rooms created yet.</div>
            ) : (
              <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                {rooms.slice(0, 10).map((r) => (
                  <div
                    key={r.room_code}
                    className="flex items-center justify-between gap-2 bg-slate-900/70 border border-slate-800 rounded-lg px-3 py-2"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-mono font-bold text-amber-300">{r.room_code}</span>
                        <span className="text-white truncate">{r.name}</span>
                      </div>
                      <div className="text-[11px] text-slate-400">
                        IPL {r.season_year} · {r.participant_count}/8 humans · {r.status}
                      </div>
                    </div>
                    <button
                      onClick={() => handleJoin(r.room_code)}
                      className="text-xs px-2.5 py-1 rounded bg-slate-800 hover:bg-amber-400 hover:text-slate-950 text-slate-200 font-medium transition-colors shrink-0"
                    >
                      Enter
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
