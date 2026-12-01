import type { ClockZone } from "./types";

/** 75.4 -> "1:15" */
export function fmt(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

export function formatAired(iso: string, zone: ClockZone): string {
  const opts: Intl.DateTimeFormatOptions = { dateStyle: "medium", timeStyle: "short" };
  if (zone === "pkt") opts.timeZone = "Asia/Karachi";
  return new Intl.DateTimeFormat("en-GB", opts).format(new Date(iso));
}

export function escapeRegExp(s: string): string {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
