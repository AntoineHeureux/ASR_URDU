import { useEffect, useState } from "react";
import { PAGE_SIZE } from "./api";
import { Filters } from "./components/Filters";
import { Pagination } from "./components/Pagination";
import { RagPage } from "./components/RagPage";
import { ResultItem } from "./components/ResultItem";
import { SearchBar } from "./components/SearchBar";
import { Sidebar } from "./components/Sidebar";
import { SourcePage } from "./components/SourcePage";
import { StackPage } from "./components/StackPage";
import { useRecorderStatus, useSearchResults, useSearchState, useSources, useTab } from "./hooks";
import type { ClockZone, RecorderStatus, SearchState } from "./types";

export default function App() {
  const [tab, setTab] = useTab();
  const [state, setState] = useSearchState();
  const sources = useSources();
  const recorderStatus = useRecorderStatus();
  const [retry, setRetry] = useState(0);
  const results = useSearchResults(state, retry);
  const [zone, setZone] = useState<ClockZone>("pkt");
  const [activeId, setActiveId] = useState<number | null>(null);
  const [showRecorderPopover, setShowRecorderPopover] = useState(false);

  // Both tabs stay mounted (so an answer survives a trip to the other tab);
  // leaving a tab stops whatever is playing.
  useEffect(() => {
    document.querySelectorAll("audio").forEach((a) => a.pause());
  }, [tab]);

  // Update document title with recorder counter
  useEffect(() => {
    if (recorderStatus) {
      const recording = recorderStatus.recording;
      document.title = `(${recording}) SADA - ASR pour l'ourdou`;
    } else {
      document.title = `SADA - ASR pour l'ourdou`;
    }
  }, [recorderStatus]);

  // Any change to the query or filters goes back to the first page
  const patch = (p: Partial<SearchState>) => setState({ ...state, page: 0, ...p });
  const goToPage = (page: number) => {
    setState({ ...state, page });
    window.scrollTo({ top: 0 });
  };

  // Compute recorder badge state
  const getRecorderBadgeState = (status: RecorderStatus | null) => {
    if (!status) return { color: "gray", label: "● — / — radios en enregistrement", title: "Statut inconnu" };
    
    const { recording, paused, late, unreachable, total } = status;
    
    if (unreachable) {
      return { 
        color: "red", 
        label: `${recording} / ${total} radios en enregistrement`, 
        title: "Recorder injoignable" 
      };
    }
    
    if (recording === 0 && paused === total) {
      return { 
        color: "gray", 
        label: `${recording} / ${total} radios en enregistrement`, 
        title: "Tout est en pause" 
      };
    }
    
    if (late > 0 || paused > 0) {
      return { 
        color: "orange", 
        label: `${recording} / ${total} radios en enregistrement`, 
        title: "Certaines radios sont en retard ou en pause" 
      };
    }
    
    return { 
      color: "green", 
      label: `${recording} / ${total} radios en enregistrement`, 
      title: "Tout est OK" 
    };
  };

  const badgeState = getRecorderBadgeState(recorderStatus);

  // Helper functions for popover
  const getStatusLabel = (status: string) => {
    switch (status) {
      case "recording": return "🔴 Enregistrement";
      case "paused": return "⏸️ En pause";
      case "late": return "🟡 En retard";
      case "unreachable": return "🔴 Injoignable";
      default: return status;
    }
  };

  const formatTime = (isoString: string) => {
    try {
      const date = new Date(isoString);
      return date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Karachi" });
    } catch {
      return isoString;
    }
  };

  const renderResults = () => {
    switch (results.status) {
      case "idle":
        return (
          <p className="note" role="status">
            Chargement des enregistrements…
          </p>
        );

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
          ) : state.q.trim() ? (
            <p className="note">
              Aucun segment ne correspond à « {state.q} ». Essayez un seul mot, ou élargissez les dates.
            </p>
          ) : (
            <p className="note">Aucun enregistrement transcrit pour le moment.</p>
          );
        }
        return (
          <>
            <p className="count">
              {state.q.trim() ? "Résultats" : "Enregistrements"} {offset + 1}–{offset + items.length}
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
          <div className="masthead-left">
            <h1 className="wordmark">
              Sada
              <span className="wordmark-ur" lang="ur" dir="rtl">
                صدا
              </span>
            </h1>
            <p className="tagline">Enregistrement et transcription en direct de radios ourdoues, archive consultable et recherche assistée par LLM.</p>
          </div>
          <div className="masthead-right">
            <div 
              className={`recorder-badge recorder-badge--${badgeState.color}`}
              onClick={() => setShowRecorderPopover(!showRecorderPopover)}
              onMouseEnter={() => setShowRecorderPopover(true)}
              onMouseLeave={() => setShowRecorderPopover(false)}
              role="button"
              tabIndex={0}
              aria-label={badgeState.title}
              aria-expanded={showRecorderPopover}
              aria-haspopup="true"
            >
              <span className="recorder-badge-dot" aria-hidden="true">●</span>
              <span className="recorder-badge-text">{badgeState.label}</span>
            </div>
            {showRecorderPopover && recorderStatus && (
              <div className="recorder-popover" role="tooltip">
                <h3>État des radios</h3>
                <ul className="recorder-popover-list">
                  {recorderStatus.sources.map((src) => (
                    <li key={src.slug} className={`recorder-popover-item recorder-popover-item--${src.status}`}>
                      <span className="recorder-popover-name">{src.name}</span>
                      <span className="recorder-popover-status">{getStatusLabel(src.status)}</span>
                      {src.last_segment_at && (
                        <span className="recorder-popover-time">
                          Dernier segment : {formatTime(src.last_segment_at)}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
                {recorderStatus.unreachable && (
                  <p className="recorder-popover-warning">⚠ Recorder injoignable</p>
                )}
              </div>
            )}
          </div>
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

          <section id="panel-source" role="tabpanel" aria-labelledby="tab-source" hidden={tab !== "source"}>
            <SourcePage />
          </section>

          <section id="panel-stack" role="tabpanel" aria-labelledby="tab-stack" hidden={tab !== "stack"}>
            <StackPage />
          </section>
        </main>
      </div>
    </div>
  );
}
