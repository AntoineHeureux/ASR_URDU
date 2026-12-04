import type { ClockZone, SearchState } from "../types";

interface Props {
  source: string;
  from: string;
  to: string;
  sources: string[];
  zone: ClockZone;
  onChange: (patch: Partial<Pick<SearchState, "source" | "from" | "to">>) => void;
  onZone: (zone: ClockZone) => void;
}

export function Filters({ source, from, to, sources, zone, onChange, onZone }: Props) {
  return (
    <div className="filters">
      <div className="field">
        <label htmlFor="f-source">Station</label>
        <select id="f-source" value={source} onChange={(e) => onChange({ source: e.target.value })}>
          <option value="">Toutes les stations</option>
          {sources.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>

      <div className="field">
        <label htmlFor="f-from">Du</label>
        <input id="f-from" type="date" value={from} max={to || undefined} onChange={(e) => onChange({ from: e.target.value })} />
      </div>

      <div className="field">
        <label htmlFor="f-to">Au</label>
        <input id="f-to" type="date" value={to} min={from || undefined} onChange={(e) => onChange({ to: e.target.value })} />
      </div>

      <div className="field zone">
        <span id="zone-label">Afficher les heures en</span>
        <div role="group" aria-labelledby="zone-label">
          <button type="button" aria-pressed={zone === "pkt"} onClick={() => onZone("pkt")}>
            Pakistan
          </button>
          <button type="button" aria-pressed={zone === "local"} onClick={() => onZone("local")}>
            France
          </button>
        </div>
      </div>
    </div>
  );
}
