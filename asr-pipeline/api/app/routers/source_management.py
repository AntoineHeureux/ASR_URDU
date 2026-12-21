"""source_management.py : routeur FastAPI de gestion des sources d'enregistrement.

Le recorder surveille la table `sources` (LISTEN/NOTIFY) :
    - POST   /admin/sources              -> ajoute une source (l'enregistrement démarre)
    - DELETE /admin/sources/{slug}       -> supprime la source (l'enregistrement s'arrête)
    - POST   /admin/sources/{slug}/pause   -> enabled = false (ffmpeg arrêté, historique conservé)
    - POST   /admin/sources/{slug}/resume  -> enabled = true  (ffmpeg relancé)

"""
import os
from datetime import datetime
from typing import Literal, Optional
from db import get_conn

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response, status
from psycopg import errors
from psycopg.rows import dict_row
from schemas import SourceCreate, SourceOut

COLS = "id, slug, name, kind, url, language, enabled, created_at, updated_at"

router = APIRouter(prefix="/admin/sources", tags=["source-management"])


def _not_found(slug: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Source '{slug}' introuvable")


@router.get("", response_model=list[SourceOut])
def list_sources(enabled: Optional[bool] = None,
                 kind: Optional[Literal["radio", "tv"]] = None,
                 conn=Depends(get_conn)):
    rows = conn.execute(
        f"""SELECT {COLS} FROM sources
            WHERE (%(enabled)s::boolean IS NULL OR enabled = %(enabled)s)
              AND (%(kind)s::text IS NULL OR kind = %(kind)s)
            ORDER BY slug""",
        {"enabled": enabled, "kind": kind},
    ).fetchall()
    return rows


@router.get("/{slug}", response_model=SourceOut)
def get_source(slug: str, conn=Depends(get_conn)):
    row = conn.execute(f"SELECT {COLS} FROM sources WHERE slug = %s", (slug,)).fetchone()
    if row is None:
        raise _not_found(slug)
    return row


@router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def add_source(body: SourceCreate, conn=Depends(get_conn)):
    try:
        row = conn.execute(
            f"""INSERT INTO sources (slug, name, kind, url, language)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING {COLS}""",
            (body.slug, body.name, body.kind, body.url, body.language),
        ).fetchone()
    except errors.UniqueViolation:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Une source '{body.slug}' existe déjà")
    return row


def _set_enabled(conn, slug: str, value: bool):
    row = conn.execute(
        f"""UPDATE sources SET enabled = %s, updated_at = now()
            WHERE slug = %s
            RETURNING {COLS}""",
        (value, slug),
    ).fetchone()
    if row is None:
        raise _not_found(slug)
    return row


@router.post("/{slug}/pause", response_model=SourceOut)
def pause_source(slug: str, conn=Depends(get_conn)):
    """Arrête l'enregistrement sans rien supprimer (idempotent)."""
    return _set_enabled(conn, slug, False)


@router.post("/{slug}/resume", response_model=SourceOut)
def resume_source(slug: str, conn=Depends(get_conn)):
    """Relance l'enregistrement (idempotent)."""
    return _set_enabled(conn, slug, True)


@router.delete("/{slug}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(slug: str, conn=Depends(get_conn)):
    """Supprime la source. Refusé (409) si des données y sont rattachées : utiliser /pause."""
    try:
        row = conn.execute("DELETE FROM sources WHERE slug = %s RETURNING id",
                           (slug,)).fetchone()
    except errors.ForeignKeyViolation:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Des enregistrements sont rattachés à cette source ; "
            "utilise /pause pour l'arrêter en conservant l'historique")
    if row is None:
        raise _not_found(slug)
    return Response(status_code=status.HTTP_204_NO_CONTENT)