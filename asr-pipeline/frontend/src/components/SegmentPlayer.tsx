import { useEffect, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { fmt } from "../utils";

/** Seconds of context played before and after the matched segment. */
const MARGIN = 2;
/** Recordings are at most one minute; used to scale the strip before the audio is loaded. */
const DEFAULT_SPAN = 60;

type Status = "idle" | "loading" | "playing" | "paused" | "error";

interface Props {
  recordingId: number;
  start: number;
  end: number;
  active: boolean;
  onActivate: () => void;
}

function Icon({ status }: { status: Status }) {
  const common = { viewBox: "0 0 24 24", width: 20, height: 20, "aria-hidden": true } as const;
  if (status === "loading") {
    return (
      <svg {...common} className="spin">
        <circle cx="12" cy="12" r="8" fill="none" stroke="currentColor" strokeWidth="3" strokeDasharray="38 20" />
      </svg>
    );
  }
  if (status === "playing") {
    return (
      <svg {...common}>
        <rect x="6" y="5" width="4" height="14" fill="currentColor" />
        <rect x="14" y="5" width="4" height="14" fill="currentColor" />
      </svg>
    );
  }
  return (
    <svg {...common}>
      <path d="M8 5v14l11-7z" fill="currentColor" />
    </svg>
  );
}

export function SegmentPlayer({ recordingId, start, end, active, onActivate }: Props) {
  const ref = useRef<HTMLAudioElement>(null);
  const seeked = useRef(false); // true once the initial jump to the segment is done
  const autoStop = useRef(true); // stop once, at the end of the segment; free playback after
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState<number | null>(null);
  const [status, setStatus] = useState<Status>("idle");

  // Only one segment plays at a time
  useEffect(() => {
    if (!active) ref.current?.pause();
  }, [active]);

  const span = duration ?? Math.max(DEFAULT_SPAN, end + MARGIN);
  const segLeft = (start / span) * 100;
  const segWidth = Math.max(((end - start) / span) * 100, 0.8);
  const headLeft = Math.min(100, (time / span) * 100);

  const toggle = () => {
    const a = ref.current;
    if (!a) return;
    if (!a.paused) {
      a.pause();
      return;
    }
    if (!seeked.current) setStatus("loading");
    a.play().catch((e: Error) => {
      if (e.name !== "AbortError") setStatus("error");
    });
  };

  const seekTo = (t: number) => {
    const a = ref.current;
    if (!a || !seeked.current) return;
    autoStop.current = false;
    a.currentTime = Math.min(Math.max(0, t), a.duration || span);
  };

  const onStripClick = (e: MouseEvent<HTMLDivElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    seekTo(((e.clientX - r.left) / r.width) * span);
  };

  const onStripKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === "ArrowRight") seekTo(time + 5);
    else if (e.key === "ArrowLeft") seekTo(time - 5);
    else return;
    e.preventDefault();
  };

  return (
    <div className="player">
      <audio
        ref={ref}
        src={`/audio/${recordingId}`}
        preload="none"
        onLoadedMetadata={(e) => {
          const a = e.currentTarget;
          a.currentTime = Math.max(0, start - MARGIN);
          seeked.current = true;
          setDuration(Number.isFinite(a.duration) ? a.duration : null);
        }}
        onPlay={() => {
          onActivate();
          setStatus("playing");
        }}
        onPlaying={() => setStatus("playing")}
        onWaiting={() => setStatus("loading")}
        onPause={() => setStatus("paused")}
        onEnded={() => setStatus("paused")}
        onError={() => setStatus("error")}
        onTimeUpdate={(e) => {
          const a = e.currentTarget;
          setTime(a.currentTime);
          if (autoStop.current && a.currentTime >= end + MARGIN) {
            a.pause();
            autoStop.current = false;
          }
        }}
      />

      <button
        type="button"
        className="play"
        onClick={toggle}
        aria-label={status === "playing" ? "Mettre en pause le segment" : "Lire le segment"}
      >
        <Icon status={status} />
      </button>

      <div className="track">
        <div
          className="strip"
          role="slider"
          tabIndex={0}
          aria-label="Position dans l'enregistrement"
          aria-valuemin={0}
          aria-valuemax={Math.round(span)}
          aria-valuenow={Math.round(time)}
          aria-valuetext={fmt(time)}
          onClick={onStripClick}
          onKeyDown={onStripKey}
        >
          <div className="strip-seg" style={{ left: `${segLeft}%`, width: `${segWidth}%` }} />
          <div className="strip-head" style={{ left: `${headLeft}%` }} />
        </div>
        <div className="times">
          <span>
            Correspondance {fmt(start)}–{fmt(end)}
          </span>
          <span>{status === "error" ? "Audio indisponible" : fmt(time)}</span>
        </div>
      </div>
    </div>
  );
}
