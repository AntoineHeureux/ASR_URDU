import type { KeyboardEvent } from "react";
import type { Tab } from "../types";

interface Props {
  tab: Tab;
  onTab: (tab: Tab) => void;
}

const TABS: { id: Tab; label: string }[] = [
  { id: "search", label: "Trouver un mot" },
  { id: "ask", label: "Poser une question" },
];

export function Tabs({ tab, onTab }: Props) {
  const onKeyDown = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    const next: Tab = tab === "search" ? "ask" : "search";
    onTab(next);
    document.getElementById(`tab-${next}`)?.focus();
    e.preventDefault();
  };

  return (
    <div className="tabs" role="tablist" aria-label="Mode de recherche">
      {TABS.map(({ id, label }) => (
        <button
          key={id}
          type="button"
          role="tab"
          id={`tab-${id}`}
          aria-selected={tab === id}
          aria-controls={`panel-${id}`}
          tabIndex={tab === id ? 0 : -1}
          onClick={() => onTab(id)}
          onKeyDown={onKeyDown}
        >
          {label}
        </button>
      ))}
    </div>
  );
}
