import React from "react";
import { initials } from "../lib/format";

interface PlayerAvatarProps {
  name: string;
  role: string;
  isOverseas?: boolean;
  accentColor?: string;
  size?: "sm" | "md" | "lg";
}

export const PlayerAvatar: React.FC<PlayerAvatarProps> = ({
  name,
  role,
  isOverseas = false,
  accentColor = "#f5c542",
  size = "md",
}) => {
  const dims =
    size === "lg"
      ? "w-28 h-28 text-4xl rounded-2xl"
      : size === "sm"
      ? "w-10 h-10 text-sm rounded-lg"
      : "w-14 h-14 text-lg rounded-xl";

  return (
    <div
      className={`relative shrink-0 ${dims} flex items-center justify-center font-display font-extrabold tracking-wide text-white border border-slate-700/80 shadow-inner select-none`}
      style={{
        background: `linear-gradient(155deg, ${accentColor}38 0%, #0f172a 75%)`,
      }}
    >
      <span>{initials(name)}</span>
      <span
        className={`absolute -bottom-1.5 -right-1.5 px-1.5 py-0.5 rounded text-[10px] font-bold tracking-wider border ${
          role === "WK"
            ? "bg-amber-400 text-slate-950 border-amber-300"
            : role === "AR"
            ? "bg-purple-500 text-white border-purple-400"
            : role === "BOWL"
            ? "bg-emerald-500 text-slate-950 border-emerald-400"
            : "bg-sky-400 text-slate-950 border-sky-300"
        }`}
      >
        {role}
      </span>
      {isOverseas && size !== "sm" && (
        <span
          title="Overseas player"
          className="absolute -top-1.5 -left-1.5 px-1.5 py-0.5 rounded bg-slate-900 border border-amber-400/50 text-amber-300 text-[9px] font-bold uppercase tracking-wider"
        >
          OS
        </span>
      )}
    </div>
  );
};
