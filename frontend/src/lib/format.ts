import type { Currency } from "../types";

export function formatMoney(amount: number | null | undefined, currency: Currency = "INR"): string {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return "—";
  if (currency === "USD") {
    if (amount >= 1000) return `$${(amount / 1000).toFixed(2)}M`;
    return `$${Math.round(amount)}K`;
  }
  if (amount >= 100) return `₹${(amount / 100).toFixed(2)} Cr`;
  return `₹${Math.round(amount)} L`;
}

export function roleLabel(role: string): string {
  switch (role) {
    case "BAT":
      return "Batter";
    case "BOWL":
      return "Bowler";
    case "AR":
      return "All-Rounder";
    case "WK":
      return "Wicketkeeper";
    default:
      return role;
  }
}

export function roleBadgeClass(role: string): string {
  switch (role) {
    case "BAT":
      return "bg-sky-500/15 text-sky-300 border-sky-500/30";
    case "BOWL":
      return "bg-emerald-500/15 text-emerald-300 border-emerald-500/30";
    case "AR":
      return "bg-purple-500/15 text-purple-300 border-purple-500/30";
    case "WK":
      return "bg-amber-500/15 text-amber-300 border-amber-500/30";
    default:
      return "bg-slate-700/40 text-slate-300 border-slate-600";
  }
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

export function formatBreakdownLabel(key: string): string {
  return key
    .split("_")
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(" ");
}
