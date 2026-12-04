import { useEffect, useState } from "react";
import { PAGE_SIZE } from "./api";
import { Filters } from "./components/Filters";
import { Pagination } from "./components/Pagination";
import { RagPage } from "./components/RagPage";
import { ResultItem } from "./components/ResultItem";
import { SearchBar } from "./components/SearchBar";
import { Tabs } from "./components/Tabs";
import { useSearchResults, useSearchState, useSources, useTab } from "./hooks";
import type { ClockZone, SearchState } from "./types";

export default function App() {
  const [tab, setTab] = useTab();
  const [state, setState] = useSearchState();
  const sources = useSources();
  const [retry, setRetry] = useState(0);
  const results = useSearchResults(state, retry);
  const [zone, setZone] = useState<ClockZone>("pkt");
  const [activeId, setActiveId] = useState<number | null>(null);

  // Both tabs stay mounted (so an answer survives a trip to the other tab);
  // leaving a tab stops whatever is playing.
  useEffect(() => {
    document.querySelectorAll("audio").forEach((a) => a.pause());
  }, [tab]);

  // Any change to the query or filters goes back to the first page
  const patch = (p: Partial<SearchState>) => setState({ ...state, page: 0, ...p });
  const goToPage = (page: number) => {
    setState({ ...state, page });
    window.scrollTo({ top: 0 });
  };

  const renderResults = () => {
    switch (results.status) {
      case "idle":
        return <p className="note">Type an Urdu word or phrase to see where it was said, then play the moment.</p>;

      case "loading":
        return (
          <p className="note" role="status">
            Searching…
          </p>
        );

      case "error":
        return (
          <div className="note error" role="alert">
            <p>{results.message}</p>
            <button type="button" onClick={() => setRetry((n) => n + 1)}>
              Try again
            </button>
          </div>
        );

      case "done": {
        const { items, offset } = results.data;
        if (items.length === 0) {
          return state.page > 0 ? (
            <div className="note">
              <p>No more results.</p>
              <button type="button" onClick={() => goToPage(0)}>
                Back to the first page
              </button>
            </div>
          ) : (
            <p className="note">
              No segment matches “{state.q}”. Try a single word, or widen the dates.
            </p>
          );
        }
        return (
          <>
            <p className="count">
              Results {offset + 1}–{offset + items.length}
            </p>
            <ol className="hits">
              {items.map((hit) => (
                <ResultItem
                  key={hit.id}
                  hit={hit}
                  query={state.q}
                  zone={zone}
                  active={activeId === hit.id}
                  onActivate={() => setActiveId(hit.id)}
                />
              ))}
            </ol>
            <Pagination page={state.page} hasMore={items.length === PAGE_SIZE} onPage={goToPage} />
          </>
        );
      }
    }
  };

  return (
    <div className="shell">
      <header className="masthead">
        <h1 className="wordmark">
          Sada
          <span className="wordmark-ur" lang="ur" dir="rtl">
            صدا
          </span>
        </h1>
        <p className="tagline">Find the moment a word was said on Urdu radio, then hear it.</p>
      </header>

      <Tabs tab={tab} onTab={setTab} />

      <main>
        <section id="panel-search" role="tabpanel" aria-labelledby="tab-search" hidden={tab !== "search"}>
          <SearchBar value={state.q} onSearch={(q) => patch({ q })} />
          <Filters
            source={state.source}
            from={state.from}
            to={state.to}
            sources={sources}
            zone={zone}
            onChange={patch}
            onZone={setZone}
          />
          {renderResults()}
        </section>

        <section id="panel-ask" role="tabpanel" aria-labelledby="tab-ask" hidden={tab !== "ask"}>
          <RagPage />
        </section>
      </main>
    </div>
  );
}
