import React from "react";
import { ClipboardList, Gavel, History, LayoutGrid, Trophy, Users, Shield } from "lucide-react";
import type { AppScreen, RoomState } from "../types";

interface NavbarProps {
  screen: AppScreen;
  room: RoomState | null;
  wsConnected: boolean;
  onNavigate: (s: AppScreen) => void;
}

export const Navbar: React.FC<NavbarProps> = ({ screen, room, wsConnected, onNavigate }) => {
  const navBtn = (target: AppScreen, label: string, Icon: React.ElementType, disabled = false) => {
    const active = screen === target;
    return (
      <button
        key={target}
        disabled={disabled}
        onClick={() => onNavigate(target)}
        className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
          active
            ? "bg-amber-400/15 text-amber-300 border border-amber-400/40"
            : "text-slate-300 hover:text-white hover:bg-slate-800/70 border border-transparent"
        } ${disabled ? "opacity-35 cursor-not-allowed hover:bg-transparent hover:text-slate-300" : ""}`}
      >
        <Icon className="w-3.5 h-3.5" />
        <span className="hidden sm:inline">{label}</span>
      </button>
    );
  };

  return (
    <header className="sticky top-0 z-40 bg-[#080d18]/92 backdrop-blur border-b border-slate-800/80">
      <div className="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between gap-3">
        <button onClick={() => onNavigate("landing")} className="flex items-center gap-2.5 group">
          <div className="w-8 h-8 rounded-lg bg-amber-400 text-slate-950 flex items-center justify-center font-display font-extrabold">
            <Gavel className="w-4 h-4" />
          </div>
          <div className="text-left leading-tight">
            <div className="font-display font-extrabold text-base tracking-wide text-white group-hover:text-amber-300 transition-colors">
              IPL AUCTION <span className="text-amber-400">SIM</span>
            </div>
            <div className="text-[10px] uppercase tracking-widest text-slate-400 hidden md:block">
              Historical Edition • 2008–2026
            </div>
          </div>
        </button>

        <nav className="flex items-center gap-1 overflow-x-auto">
          {navBtn("seasons", "Seasons", LayoutGrid)}
          {navBtn("lobby_browser", "Rooms", Users)}
          {room && navBtn("lobby", "Lobby", Shield)}
          {room && navBtn("auction", "Auction", Gavel, room.status === "lobby")}
          {room && navBtn("squad", "Squads", Users)}
          {room && navBtn("lineup", "Playing XI", ClipboardList, room.status !== "completed")}
          {room && navBtn("results", "Results", Trophy, room.status === "lobby")}
          {navBtn("history", "History", History)}
        </nav>

        <div className="hidden lg:flex items-center gap-2 text-xs">
          {room && (
            <div className="flex items-center gap-2 px-2.5 py-1 rounded-md bg-slate-900 border border-slate-700/80">
              <span
                className={`w-2 h-2 rounded-full ${wsConnected ? "bg-emerald-400" : "bg-amber-400 animate-pulse"}`}
              />
              <span className="font-mono text-amber-300 font-semibold">{room.room_code}</span>
              <span className="text-slate-400">•</span>
              <span className="text-slate-300">IPL {room.season.year}</span>
            </div>
          )}
        </div>
      </div>
    </header>
  );
};
