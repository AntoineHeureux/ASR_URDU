import type { SearchResponse, SearchState } from "./types";

export const PAGE_SIZE = 20;

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, { signal });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the API. Check that it is running on port 8000.");
  }
  if (!res.ok) {
    throw new ApiError(res.status, `The API returned an error (HTTP ${res.status}).`);
  }
  return res.json() as Promise<T>;
}

export function searchSegments(s: SearchState, signal: AbortSignal) {
  const p = new URLSearchParams({
    q: s.q,
    limit: String(PAGE_SIZE),
    offset: String(s.page * PAGE_SIZE),
  });
  if (s.source) p.set("source", s.source);
  // Pakistan is UTC+5 all year (no daylight saving), so a fixed offset is safe.
  if (s.from) p.set("date_from", `${s.from}T00:00:00+05:00`);
  if (s.to) p.set("date_to", `${s.to}T23:59:59+05:00`);
  return getJson<SearchResponse>(`/search?${p}`, signal);
}

export async function listSources(signal: AbortSignal): Promise<string[]> {
  const data = await getJson<Array<string | { name: string }>>("/sources", signal);
  return data.map((s) => (typeof s === "string" ? s : s.name));
}
