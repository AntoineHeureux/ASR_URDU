import { useCallback, useEffect, useState } from "react";
import { listSources, searchSegments } from "./api";
import type { SearchResponse, SearchState } from "./types";

// ---- Search state lives in the URL, so every search is a shareable link ----

function readUrl(): SearchState {
  const p = new URLSearchParams(location.search);
  return {
    q: p.get("q") ?? "",
    source: p.get("source") ?? "",
    from: p.get("from") ?? "",
    to: p.get("to") ?? "",
    page: Math.max(0, Number(p.get("page") ?? 0) || 0),
  };
}

function writeUrl(s: SearchState) {
  const p = new URLSearchParams();
  if (s.q) p.set("q", s.q);
  if (s.source) p.set("source", s.source);
  if (s.from) p.set("from", s.from);
  if (s.to) p.set("to", s.to);
  if (s.page > 0) p.set("page", String(s.page));
  const qs = p.toString();
  history.pushState(null, "", qs ? `?${qs}` : location.pathname);
}

export function useSearchState() {
  const [state, setState] = useState<SearchState>(readUrl);

  useEffect(() => {
    const onPop = () => setState(readUrl());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const update = useCallback((next: SearchState) => {
    writeUrl(next);
    setState(next);
  }, []);

  return [state, update] as const;
}

// ---- Results ----

export type ResultsState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "done"; data: SearchResponse };

export function useSearchResults(s: SearchState, retryKey: number): ResultsState {
  const [state, setState] = useState<ResultsState>({ status: "idle" });
  const { q, source, from, to, page } = s;

  useEffect(() => {
    if (!q.trim()) {
      setState({ status: "idle" });
      return;
    }
    const ctrl = new AbortController();
    setState({ status: "loading" });
    searchSegments({ q: q.trim(), source, from, to, page }, ctrl.signal)
      .then((data) => setState({ status: "done", data }))
      .catch((e: Error) => {
        if (e.name !== "AbortError") setState({ status: "error", message: e.message });
      });
    return () => ctrl.abort();
  }, [q, source, from, to, page, retryKey]);

  return state;
}

export function useSources(): string[] {
  const [sources, setSources] = useState<string[]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    listSources(ctrl.signal)
      .then(setSources)
      .catch(() => {
        /* the source filter simply stays empty */
      });
    return () => ctrl.abort();
  }, []);
  return sources;
}
