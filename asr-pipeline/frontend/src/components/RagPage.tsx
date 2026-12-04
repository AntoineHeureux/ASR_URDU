import { Fragment, useState, type FormEvent, type KeyboardEvent } from "react";
import { useRagAnswer } from "../hooks";
import type { RagSource } from "../types";
import { citedRefs, fmt } from "../utils";
import { SegmentPlayer } from "./SegmentPlayer";

// split() with a capturing group keeps the citations at odd indexes
const CITATION = /(\[\d+(?:\s*,\s*\d+)*\])/;

/** The answer text, with each "[n]" turned into a button that jumps to passage n. */
function AnswerText({ text, known, onCite }: { text: string; known: Set<number>; onCite: (n: number) => void }) {
  return (
    <>
      {text.split(CITATION).map((part, i) => {
        if (i % 2 === 0) return part;
        const numbers = part.slice(1, -1).split(",").map((n) => Number(n.trim()));
        return (
          <Fragment key={i}>
            {numbers.map((n) =>
              known.has(n) ? (
                <button key={n} type="button" className="cite" aria-label={`Go to passage ${n}`} onClick={() => onCite(n)}>
                  {n}
                </button>
              ) : (
                `[${n}]`
              ),
            )}
          </Fragment>
        );
      })}
    </>
  );
}

interface SourceProps {
  source: RagSource;
  focused: boolean;
  active: boolean;
  onActivate: () => void;
}

function SourceItem({ source: s, focused, active, onActivate }: SourceProps) {
  return (
    <li id={`src-${s.ref}`} className={focused ? "hit focus" : "hit"}>
      <div className="hit-meta">
        <p className="hit-source">
          <span className="cite">{s.ref}</span> Recording {s.episode_id}
        </p>
        <p>{fmt(s.start_s)} into the recording</p>
      </div>

      <div className="hit-body">
        <p className="ur" dir="auto">
          {s.text}
        </p>
        <SegmentPlayer
          recordingId={s.episode_id}
          start={s.start_s}
          end={s.end_s}
          active={active}
          onActivate={onActivate}
        />
      </div>
    </li>
  );
}

export function RagPage() {
  const [state, ask] = useRagAnswer();
  const [draft, setDraft] = useState("");
  const [activeRef, setActiveRef] = useState<number | null>(null);
  const [focusRef, setFocusRef] = useState<number | null>(null);

  const submit = (e?: FormEvent) => {
    e?.preventDefault();
    const q = draft.trim();
    if (q.length < 2) return;
    setActiveRef(null);
    setFocusRef(null);
    ask(q);
  };

  // Enter sends the question, Shift+Enter adds a line
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      submit();
    }
  };

  const goToPassage = (n: number) => {
    setFocusRef(n);
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById(`src-${n}`)?.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" });
  };

  const renderResult = () => {
    switch (state.status) {
      case "idle":
        return (
          <p className="note">
            Ask a question in your own words. The answer is written only from the passages that match, and every
            passage can be played.
          </p>
        );

      case "loading":
        return (
          <p className="note" role="status">
            Reading the transcripts and writing an answer…
          </p>
        );

      case "error":
        return (
          <div className="note error" role="alert">
            <p>{state.message}</p>
            <button type="button" onClick={() => ask(state.question)}>
              Try again
            </button>
          </div>
        );

      case "done": {
        const { answer, sources, model } = state.data;
        if (sources.length === 0) {
          return (
            <p className="note">
              No passage matches “{state.question}”. Try rephrasing the question, or use “Find a word” with a single
              word.
            </p>
          );
        }

        const known = new Set(sources.map((s) => s.ref));
        const cited = citedRefs(answer);
        const relied = sources.filter((s) => cited.has(s.ref));
        // If the model cited nothing, show every passage rather than hide the evidence
        const shown = relied.length > 0 ? relied : sources;
        const others = relied.length > 0 ? sources.filter((s) => !cited.has(s.ref)) : [];

        const item = (s: RagSource) => (
          <SourceItem
            key={s.ref}
            source={s}
            focused={focusRef === s.ref}
            active={activeRef === s.ref}
            onActivate={() => setActiveRef(s.ref)}
          />
        );

        return (
          <>
            <section className="answer" aria-labelledby="answer-title">
              <h2 id="answer-title" className="sr-only">
                Answer
              </h2>
              <p className="answer-text" dir="auto">
                <AnswerText text={answer} known={known} onCite={goToPassage} />
              </p>
              {model && <p className="answer-model">Generated by {model}. Check it against the passages below.</p>}
            </section>

            <h2 className="sources-h">{relied.length > 0 ? "Passages cited in the answer" : "Passages found"}</h2>
            <ol className="hits">{shown.map(item)}</ol>

            {others.length > 0 && (
              <details className="more">
                <summary>
                  {others.length} other passage{others.length > 1 ? "s" : ""} retrieved
                </summary>
                <ol className="hits">{others.map(item)}</ol>
              </details>
            )}
          </>
        );
      }
    }
  };

  return (
    <>
      <form className="searchbar" onSubmit={submit}>
        <label htmlFor="question" className="sr-only">
          Your question
        </label>
        <textarea
          id="question"
          dir="auto"
          rows={2}
          maxLength={1000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask a question about what was said"
          spellCheck={false}
        />
        <button type="submit" disabled={state.status === "loading" || draft.trim().length < 2}>
          Ask
        </button>
      </form>

      {renderResult()}
    </>
  );
}
