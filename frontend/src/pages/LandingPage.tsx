import React from "react";
import { ArrowRight, Gavel, Shield, Trophy, Users, BarChart3, Clock } from "lucide-react";
import type { AppScreen } from "../types";

interface LandingPageProps {
  onNavigate: (s: AppScreen) => void;
}

export const LandingPage: React.FC<LandingPageProps> = ({ onNavigate }) => {
  return (
    <div className="max-w-7xl mx-auto px-4 py-12 md:py-20 space-y-16">
      {/* Hero */}
      <section className="grid lg:grid-cols-12 gap-10 items-center">
        <div className="lg:col-span-7 space-y-6">
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-amber-400/10 border border-amber-400/30 text-amber-300 text-xs font-semibold tracking-wider uppercase">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            Historical Cricket Auction Engine • 2008–2026
          </div>

          <h1 className="font-display font-extrabold text-5xl md:text-6xl lg:text-7xl tracking-tight leading-[0.95] text-white">
            REBUILD ANY <span className="text-amber-400">IPL</span> AUCTION.
            <br />
            OUTBID. OUTTHINK. WIN.
          </h1>

          <p className="text-slate-300 text-base md:text-lg max-w-2xl leading-relaxed">
            Step into the auctioneer&apos;s room across historical IPL seasons. Compete with up to{" "}
            <span className="text-white font-semibold">8 human managers</span> while intelligent AI
            franchises fill every remaining slot—under season-accurate purses, retentions, Right to
            Match (RTM) cards, and overseas limits.
          </p>

          <div className="flex flex-wrap items-center gap-3 pt-2">
            <button onClick={() => onNavigate("seasons")} className="gold-btn flex items-center gap-2 text-sm px-6 py-3">
              Select Season &amp; Start
              <ArrowRight className="w-4 h-4" />
            </button>
            <button onClick={() => onNavigate("lobby_browser")} className="secondary-btn flex items-center gap-2 text-sm px-5 py-3">
              <Users className="w-4 h-4" />
              Join with Room Code
            </button>
            <button onClick={() => onNavigate("history")} className="text-slate-300 hover:text-amber-300 text-sm font-medium px-3 py-2 transition-colors">
              View Auction History
            </button>
          </div>
        </div>

        <div className="lg:col-span-5">
          <div className="broadcast-panel p-6 space-y-5 relative overflow-hidden">
            <div className="absolute top-0 right-0 w-40 h-40 bg-amber-400/10 blur-3xl pointer-events-none" />
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <span className="text-xs font-semibold uppercase tracking-widest text-amber-400">Live Simulation Snapshot</span>
              <span className="text-[11px] font-mono text-emerald-400 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" /> Authoritative Server
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3">
              {[
                { label: "Playable Seasons", val: "4 Verified", sub: "2008 · 2016 · 2018 · 2025" },
                { label: "Historical Catalog", val: "2007–2026", sub: "2007 Pre-IPL clearly flagged" },
                { label: "Human Capacity", val: "1–8 Players", sub: "AI occupies remaining teams" },
                { label: "Scoring Model", val: "65 / 25 / 10", sub: "Perf · Balance · Depth" },
              ].map((stat) => (
                <div key={stat.label} className="bg-slate-900/80 border border-slate-800 rounded-lg p-3.5">
                  <div className="text-[11px] uppercase tracking-wider text-slate-400">{stat.label}</div>
                  <div className="font-display-num text-2xl font-bold text-white mt-0.5">{stat.val}</div>
                  <div className="text-[11px] text-slate-400 mt-0.5">{stat.sub}</div>
                </div>
              ))}
            </div>

            <div className="bg-slate-950/70 border border-slate-800 rounded-lg p-3.5 text-xs text-slate-300 leading-relaxed">
              <span className="text-amber-300 font-semibold">Historical Integrity:</span> Spending the
              most money never guarantees victory. Final rankings combine actual corresponding-season
              statistics, Best Playing XI balance, overseas compliance, and squad depth.
            </div>
          </div>
        </div>
      </section>

      {/* Core pillars */}
      <section className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          {
            icon: Users,
            title: "1–8 Human Multiplayer",
            body: "Create rooms with unique 6-character codes, ready checks, reconnect recovery, and automatic temporary AI takeover if someone drops.",
          },
          {
            icon: Shield,
            title: "Season-Accurate Rules",
            body: "USD $5M purse in 2008, RPS & GL draft era in 2016, classic RTM in 2018, and 10-team counter-bid RTM + Impact Player in 2025.",
          },
          {
            icon: Gavel,
            title: "6 Strategic AI Profiles",
            body: "Aggressive, Economical, Balanced, Star Collector, Bowling Specialist, and Batting Specialist AI bots manage purse reserves smartly.",
          },
          {
            icon: BarChart3,
            title: "True Season Evaluation",
            body: "Actual corresponding-season stats only. Missing stats are marked unrated—never treated as zero. Configurable 65/25/10 scoring.",
          },
        ].map(({ icon: Icon, title, body }) => (
          <div key={title} className="broadcast-card p-5 space-y-2.5">
            <div className="w-9 h-9 rounded-lg bg-amber-400/10 border border-amber-400/25 flex items-center justify-center text-amber-400">
              <Icon className="w-4 h-4" />
            </div>
            <h3 className="font-semibold text-white text-sm">{title}</h3>
            <p className="text-xs text-slate-400 leading-relaxed">{body}</p>
          </div>
        ))}
      </section>

      {/* How it works bar */}
      <section className="broadcast-card p-6 md:p-8 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
        <div className="space-y-1">
          <div className="text-xs font-semibold uppercase tracking-widest text-amber-400 flex items-center gap-1.5">
            <Clock className="w-3.5 h-3.5" /> Quick Start Flow
          </div>
          <h2 className="font-display font-bold text-2xl text-white">From Season Pick to Auction Champion</h2>
          <p className="text-sm text-slate-400">
            Choose a verified season → Pick your franchise (solo or up to 8 friends) → Review historical retentions → Bid live → Inspect Best XI &amp; Rankings.
          </p>
        </div>
        <button onClick={() => onNavigate("seasons")} className="gold-btn shrink-0 flex items-center gap-2">
          <Trophy className="w-4 h-4" /> Explore 2008–2026 Seasons
        </button>
      </section>
    </div>
  );
};
