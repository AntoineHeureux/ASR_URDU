import { useCallback, useEffect, useRef, useState } from "react";
import { askRag, getRecorderStatus, listSources, searchSegments } from "./api";
import type { RagAnswerResponse, RecorderStatus, SearchResponse, SearchState, Tab } from "./types";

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

  // Une requête vide est permise : l'API liste alors tout l'archive.
  useEffect(() => {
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

// ---- Recorder status (polling) ----

export function useRecorderStatus(): RecorderStatus | null {
  const [status, setStatus] = useState<RecorderStatus | null>(null);

  useEffect(() => {
    let cancelled = false;
    const ctrl = new AbortController();

    const fetchStatus = async () => {
      try {
        const data = await getRecorderStatus(ctrl.signal);
        if (!cancelled) setStatus(data);
      } catch (e) {
        if ((e as Error).name !== "AbortError" && !cancelled) {
          console.warn("Failed to fetch recorder status:", e);
        }
      }
    };

    fetchStatus();
    const interval = setInterval(fetchStatus, 10000); // poll every 10 seconds

    return () => {
      cancelled = true;
      clearInterval(interval);
      ctrl.abort();
    };
  }, []);

  return status;
}

// ---- Tabs: the active tab lives in the URL hash ("#ask"), the search query stays in ?q= ----

const readTab = (): Tab => {
  if (location.hash === "#ask") return "ask";
  if (location.hash === "#source") return "source";
  if (location.hash === "#stack") return "stack";
  return "search";
};

export function useTab() {
  const [tab, setTab] = useState<Tab>(readTab);

  useEffect(() => {
    const sync = () => setTab(readTab());
    window.addEventListener("popstate", sync);
    window.addEventListener("hashchange", sync);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener("hashchange", sync);
    };
  }, []);

  const update = useCallback((next: Tab) => {
    const hash = next === "search" ? "" : `#${next}`;
    history.pushState(null, "", location.pathname + location.search + hash);
    setTab(next);
  }, []);

  return [tab, update] as const;
}

// ---- RAG answer ----

export type AnswerState =
  | { status: "idle" }
  | { status: "loading"; question: string }
  | { status: "error"; question: string; message: string }
  | { status: "done"; question: string; data: RagAnswerResponse };

export function useRagAnswer() {
  const [state, setState] = useState<AnswerState>({ status: "idle" });
  const ctrl = useRef<AbortController | null>(null);

  const ask = useCallback((question: string) => {
    ctrl.current?.abort(); // a new question replaces the one still running
    const c = new AbortController();
    ctrl.current = c;
    setState({ status: "loading", question });
    askRag(question, c.signal)
      .then((data) => setState({ status: "done", question, data }))
      .catch((e: Error) => {
        if (e.name !== "AbortError") setState({ status: "error", question, message: e.message });
      });
  }, []);

  useEffect(() => () => ctrl.current?.abort(), []);

  return [state, ask] as const;
}
