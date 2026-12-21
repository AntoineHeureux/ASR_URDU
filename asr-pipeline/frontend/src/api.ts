import type { RagAnswerResponse, RecorderStatus, SearchResponse, SearchState, Source, SourceCreate } from "./types";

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

const RAG_LIMIT = 6; // passages retrieved per question (the API accepts 1-12)

async function postJson<T>(url: string, body: unknown, signal?: AbortSignal): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the API. Check that it is running on port 8000.");
  }
  if (!res.ok) {
    // FastAPI explains its errors in { detail: "..." }
    let detail = "";
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      /* no JSON body */
    }
    const what =
      res.status === 503
        ? "The embedding service is unreachable."
        : res.status === 502
          ? "The language model request failed."
          : `The API returned an error (HTTP ${res.status}).`;
    throw new ApiError(res.status, detail ? `${what} ${detail}` : what);
  }
  return res.json() as Promise<T>;
}

export function askRag(question: string, signal: AbortSignal) {
  return postJson<RagAnswerResponse>("/v1/rag/answer", { question, limit: RAG_LIMIT }, signal);
}

// ---- Source management ----

export async function listSourcesFull(signal: AbortSignal): Promise<Source[]> {
  return getJson<Source[]>("/admin/sources", signal);
}

export async function addSource(body: SourceCreate, signal: AbortSignal): Promise<Source> {
  return postJson<Source>("/admin/sources", body, signal);
}

export async function pauseSource(slug: string, signal: AbortSignal): Promise<Source> {
  return postJson<Source>(`/admin/sources/${slug}/pause`, {}, signal);
}

export async function resumeSource(slug: string, signal: AbortSignal): Promise<Source> {
  return postJson<Source>(`/admin/sources/${slug}/resume`, {}, signal);
}

export async function deleteSource(slug: string, signal: AbortSignal): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/admin/sources/${slug}`, {
      method: "DELETE",
      signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "Cannot reach the API. Check that it is running on port 8000.");
  }
  if (!res.ok) {
    let detail = "";
    try {
      const data = await res.json();
      if (typeof data?.detail === "string") detail = data.detail;
    } catch {
      /* no JSON body */
    }
    throw new ApiError(res.status, detail || `The API returned an error (HTTP ${res.status}).`);
  }
}

export async function getRecorderStatus(signal: AbortSignal): Promise<RecorderStatus> {
  return getJson<RecorderStatus>("/admin/recorder/status", signal);
}
