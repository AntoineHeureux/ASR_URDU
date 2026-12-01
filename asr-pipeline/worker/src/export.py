#!/usr/bin/env python3
"""export.py : transcriptions JSON -> PostgreSQL (avec index de recherche)."""
import argparse
import json
import os
import sys
import unicodedata
from pathlib import Path
import re
from datetime import datetime
from zoneinfo import ZoneInfo
import psycopg  # pip install "psycopg[binary]"

NAME_RE = re.compile(r"^(?P<channel>[a-zA-Z0-9-]+)_(?P<date>\d{8})_(?P<time>\d{6})$")

SCHEMA = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS episodes (
    id          INTEGER PRIMARY KEY,
    name        TEXT UNIQUE NOT NULL,      -- = stem du fichier (ex. radio_20261004_080000)
    channel     TEXT,
    show        TEXT,
    aired_at    TIMESTAMPTZ,
    status      TEXT NOT NULL DEFAULT 'transcribed',
    loaded_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS segments (
    id          BIGSERIAL PRIMARY KEY,
    episode_id  INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
    idx         INTEGER NOT NULL,           -- ordre dans l'épisode
    start_s     REAL NOT NULL,
    end_s       REAL NOT NULL,
    text        TEXT NOT NULL,
    score       REAL,
    tsv         TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
    UNIQUE (episode_id, idx)
);

CREATE INDEX IF NOT EXISTS segments_tsv_idx  ON segments USING GIN (tsv);
CREATE INDEX IF NOT EXISTS segments_trgm_idx ON segments USING GIN (text gin_trgm_ops);

CREATE TABLE IF NOT EXISTS chunks (
  id              BIGSERIAL PRIMARY KEY,
  episode_id      INTEGER NOT NULL REFERENCES episodes(id) ON DELETE CASCADE,
  idx_start       INT NOT NULL,          -- premier segment inclus
  idx_end         INT NOT NULL,          -- dernier segment inclus
  start_s         REAL NOT NULL,
  end_s           REAL NOT NULL,
  text            TEXT NOT NULL,         -- segments concaténés dans l'ordre
  text_tsv        TSVECTOR,              -- pour la recherche hybride
  chunking_ver    SMALLINT NOT NULL,     -- version de la règle de découpage
  embedding       vector(1024),          -- NULL tant que non calculé
  embedding_model TEXT,                  -- ex. 'intfloat/multilingual-e5-large-instruct'
  embedded_at     TIMESTAMPTZ,
  UNIQUE (episode_id, idx_start, idx_end, chunking_ver)
);

CREATE INDEX IF NOT EXISTS chunks_embedding_idx ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_idx ON chunks USING gin (text_tsv);
"""

def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def read_meta(stem, meta_dir):
    """Nom de fichier en repli, sidecar JSON prioritaire."""
    meta = {}
    m = NAME_RE.match(stem)
    if m:
        meta["channel"] = m["channel"]
        meta["aired_at"] = datetime.strptime(
            m["date"] + m["time"], "%Y%m%d%H%M%S").replace(tzinfo=ZoneInfo("Asia/Karachi"))
    sidecar = meta_dir / f"{stem}.json"
    if sidecar.exists():
        meta.update(json.loads(sidecar.read_text()))
    return meta


def load_episode(conn, json_path: Path, meta: dict) -> int:
    segments = json.loads(json_path.read_text())
    name = json_path.stem

    rows = []
    for i, s in enumerate(segments):
        text = normalize(s["text"])
        if text:
            rows.append((i, s["start"], s["end"], text, s.get("score")))

    # Une transaction par épisode : tout ou rien, et ré-exécutable
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO episodes (name, channel, show, aired_at, status)
                VALUES (%s, %s, %s, %s, 'loaded')
                ON CONFLICT (name) DO UPDATE
                   SET channel  = COALESCE(EXCLUDED.channel,  episodes.channel),
                       show     = COALESCE(EXCLUDED.show,     episodes.show),
                       aired_at = COALESCE(EXCLUDED.aired_at, episodes.aired_at),
                       status   = 'loaded',
                       loaded_at = now()
                RETURNING id
                """,
                (name, meta.get("channel"), meta.get("show"), meta.get("aired_at")),
            )
            episode_id = cur.fetchone()[0]

            cur.execute("DELETE FROM segments WHERE episode_id = %s", (episode_id,))
            cur.execute("DELETE FROM chunks WHERE episode_id = %s", (episode_id,))
            with cur.copy(
                "COPY segments (episode_id, idx, start_s, end_s, text, score) FROM STDIN"
            ) as cp:
                for r in rows:
                    cp.write_row((episode_id, *r))
    return len(rows)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input", nargs="?", type=Path, default="data/transcripts",
                   help="fichier .json ou dossier (défaut: data/transcripts)")
    p.add_argument("--meta-dir", type=Path, default="/app/data/audio/meta"),
    p.add_argument("--dsn", default=os.environ.get("DATABASE_URL"),
                   help="ex. postgresql://user:pass@localhost:5432/asr (ou env DATABASE_URL)")
    p.add_argument("--init-only", action="store_true", help="crée le schéma puis quitte")
    args = p.parse_args()

    if not args.dsn:
        sys.exit("DSN manquant : --dsn ou variable DATABASE_URL")

    
    files = (sorted(args.input.glob("*.json")) if args.input.is_dir()
             else [args.input])

    failed = 0
    with psycopg.connect(args.dsn) as conn:
        conn.execute(SCHEMA)
        conn.commit()
        if args.init_only:
            print("[ok] schéma créé")
            return

        for f in files:
            try:
                meta = read_meta(f.stem, args.meta_dir)
                n = load_episode(conn, f, meta)
                print(f"[ok] {f.stem}: {n} segments")
            except Exception as e:
                failed += 1
                print(f"[ERREUR] {f.stem}: {e}", file=sys.stderr)

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()