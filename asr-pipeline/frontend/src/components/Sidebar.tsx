import type { Tab } from "../types";

interface Props {
  tab: Tab;
  onTab: (tab: Tab) => void;
}

const MENU_ITEMS: { id: Tab; label: string }[] = [
  { id: "search", label: "Keyword search" },
  { id: "ask", label: "RAG search" },
  { id: "source", label: "Sources" },
  { id: "stack", label: "Stack technique" },
];

export function Sidebar({ tab, onTab }: Props) {
  return (
    <aside className="sidebar" role="navigation" aria-label="Menu principal">
      <nav>
        <ul className="sidebar-menu">
          {MENU_ITEMS.map(({ id, label }) => (
            <li key={id}>
              <button
                type="button"
                role="menuitem"
                aria-selected={tab === id}
                className={tab === id ? "active" : ""}
                onClick={() => onTab(id)}
              >
                {label}
              </button>
            </li>
          ))}
        </ul>
      </nav>
    </aside>
  );
}