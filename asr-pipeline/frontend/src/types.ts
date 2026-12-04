export interface SegmentHit {
  id: number;
  episode_id: number;
  idx: number;
  start_s: number;
  end_s: number;
  text: string;
  score: number;
  source: string;
  aired_at: string;
}

export interface SearchResponse {
  items: SegmentHit[];
  limit: number;
  offset: number;
}

export interface SearchState {
  q: string;
  from: string; // yyyy-mm-dd
  to: string; // yyyy-mm-dd
  page: number; // 0-based
  source: string; // "all" | "radio" | "tv"
}

export type ClockZone = "pkt" | "local";

export type Tab = "search" | "ask" | "stack";

export interface RagSource {
  ref: number; // the [n] used in the answer text
  episode_id: number;
  start_s: number;
  end_s: number;
  text: string;
  score: number | null;
  cited: boolean;
}

export interface RagAnswerResponse {
  answer: string;
  sources: RagSource[];
  model: string | null;
}
