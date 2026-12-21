#from app.normalize import normalize  # même fonction que l'entraînement

def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

# Une requête vide donne le motif '%%', qui matche tous les segments : on liste alors
# tout l'archive, du plus récent au plus ancien (word_similarity('', text) vaut 0).
SQL = """
SELECT s.id, s.episode_id, s.idx, s.start_s, s.end_s, s.text,
       word_similarity(%(q)s, s.text) AS score,
       e.aired_at, e.channel AS source
FROM segments s
JOIN episodes e ON s.episode_id = e.id
WHERE s.text ILIKE %(pattern)s
  AND (%(date_from)s::timestamptz IS NULL OR e.aired_at >= %(date_from)s::timestamptz)
  AND (%(date_to)s::timestamptz   IS NULL OR e.aired_at <= %(date_to)s::timestamptz)
  AND (%(source)s::text IS NULL OR e.channel = %(source)s::text)
ORDER BY score DESC, e.aired_at DESC, s.episode_id DESC, s.idx
LIMIT %(limit)s OFFSET %(offset)s
"""

def search_segments(conn, q, source, date_from, date_to, limit, offset):
    #q = normalize(q)
    params = dict(q=q, pattern=f"%{_escape_like(q)}%", source=source,
                  date_from=date_from, date_to=date_to,
                  limit=limit, offset=offset)
    rows = conn.execute(SQL, params).fetchall()
    return {"items": rows, "limit": limit, "offset": offset}
