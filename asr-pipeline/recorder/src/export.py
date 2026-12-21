#!/usr/bin/env python3
"""export.py : crée la table `sources` et le trigger NOTIFY dans PostgreSQL"""
import argparse
import os
import sys
from pathlib import Path

import psycopg

SQL = """
CREATE TABLE IF NOT EXISTS sources (
    id          serial PRIMARY KEY,
    slug        text UNIQUE NOT NULL CHECK (slug ~ '^[a-z0-9_-]+$'),
    name        text NOT NULL,
    kind        text NOT NULL CHECK (kind IN ('radio', 'tv')),
    url         text NOT NULL,
    language    text,
    enabled     boolean NOT NULL DEFAULT true,
    created_at  timestamptz NOT NULL DEFAULT now(),
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE OR REPLACE FUNCTION notify_sources_changed() RETURNS trigger AS $$
BEGIN
    PERFORM pg_notify('sources_changed', '');
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS sources_notify ON sources;
CREATE TRIGGER sources_notify
AFTER INSERT OR UPDATE OR DELETE ON sources
FOR EACH STATEMENT EXECUTE FUNCTION notify_sources_changed();
"""


LOCK_ID = 727001  # numéro arbitraire du verrou consultatif


def init_db(dsn, sql=SQL):
    """Applique le schéma en une transaction.

    Le verrou consultatif sérialise les appels si plusieurs services
    (recorder, API...) lancent l'initialisation en même temps.
    """
    with psycopg.connect(dsn, connect_timeout=5) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (LOCK_ID,))
        conn.execute(sql)


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dsn", default=os.environ.get("DATABASE_URL"),
                   help="chaîne de connexion (défaut : variable DATABASE_URL)")
    p.add_argument("--sql", type=Path, default=None,
                   help="fichier SQL à exécuter à la place du script intégré")
    args = p.parse_args()

    if not args.dsn:
        sys.exit("DATABASE_URL manquant (ou utiliser --dsn)")

    sql = args.sql.read_text(encoding="utf-8") if args.sql else SQL

    try:
        init_db(args.dsn, sql)
    except psycopg.Error as e:
        sys.exit(f"[erreur] {e}")

    print("[ok] table `sources` et trigger `sources_notify` en place")


if __name__ == "__main__":
    main()