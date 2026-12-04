import type { ClockZone, SegmentHit } from "../types";
import { escapeRegExp, fmt, formatAired } from "../utils";
import { SegmentPlayer } from "./SegmentPlayer";

function Highlight({ text, query }: { text: string; query: string }) {
  const words = query.split(/\s+/).filter(Boolean).map(escapeRegExp);
  if (words.length === 0) return <>{text}</>;
  // The capturing group makes split() keep the matches at odd indexes
  const parts = text.split(new RegExp(`(${words.join("|")})`, "gi"));
  return (
    <>
      {parts.map((part, i) => (i % 2 === 1 ? <mark key={i}>{part}</mark> : part))}
    </>
  );
}

interface Props {
  hit: SegmentHit;
  query: string;
  zone: ClockZone;
  active: boolean;
  onActivate: () => void;
}

export function ResultItem({ hit, query, zone, active, onActivate }: Props) {
  return (
    <li className="hit">
      <div className="hit-meta">
        <p className="hit-source">{hit.source ?? `Recording ${hit.episode_id}`}</p>
        {hit.aired_at && <time dateTime={hit.aired_at}>{formatAired(hit.aired_at, zone)}</time>}
        <p>{fmt(hit.start_s)} dans l'enregistrement</p>
      </div>

      <div className="hit-body">
        <p className="ur" lang="ur" dir="rtl">
          <Highlight text={hit.text} query={query} />
        </p>
        <SegmentPlayer
          recordingId={hit.episode_id}
          start={hit.start_s}
          end={hit.end_s}
          active={active}
          onActivate={onActivate}
        />
      </div>
    </li>
  );
}
