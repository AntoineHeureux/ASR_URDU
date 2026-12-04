import { useEffect, useState } from "react";
import { PAGE_SIZE } from "./api";
import { Filters } from "./components/Filters";
import { Pagination } from "./components/Pagination";
import { RagPage } from "./components/RagPage";
import { ResultItem } from "./components/ResultItem";
import { SearchBar } from "./components/SearchBar";
import { Sidebar } from "./components/Sidebar";
import { StackPage } from "./components/StackPage";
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
        return <p className="note">Tapez un mot ou une phrase en ourdou pour voir où il a été dit, puis écoutez le moment.</p>;

      case "loading":
        return (
          <p className="note" role="status">
            Recherche en cours…
          </p>
        );

      case "error":
        return (
          <div className="note error" role="alert">
            <p>{results.message}</p>
            <button type="button" onClick={() => setRetry((n) => n + 1)}>
              Réessayer
            </button>
          </div>
        );

      case "done": {
        const { items, offset } = results.data;
        if (items.length === 0) {
          return state.page > 0 ? (
            <div className="note">
              <p>Plus de résultats.</p>
              <button type="button" onClick={() => goToPage(0)}>
                Retour à la première page
              </button>
            </div>
          ) : (
            <p className="note">
              Aucun segment ne correspond à « {state.q} ». Essayez un seul mot, ou élargissez les dates.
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
      <Sidebar tab={tab} onTab={setTab} />

      <div className="content">
        <header className="masthead">
          <h1 className="wordmark">
            Sada
            <span className="wordmark-ur" lang="ur" dir="rtl">
              صدا
            </span>
          </h1>
          <p className="tagline">Enregistrement et transcription en direct de radios ourdoues, archive consultable et recherche assistée par LLM.</p>
        </header>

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

          <section id="panel-stack" role="tabpanel" aria-labelledby="tab-stack" hidden={tab !== "stack"}>
            <StackPage />
          </section>
        </main>
      </div>
    </div>
  );
}
