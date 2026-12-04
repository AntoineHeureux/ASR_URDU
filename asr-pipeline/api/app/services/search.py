#from app.normalize import normalize  # même fonction que l'entraînement

def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

SQL = """
SELECT s.id, s.episode_id, s.idx, s.start_s, s.end_s, s.text, similarity(s.text, %(q)s) as score, e.aired_at, e.channel as source
FROM segments s
JOIN episodes e ON s.episode_id = e.id
WHERE e.aired_at between %(date_from)s and %(date_to)s
ORDER BY similarity(s.text, %(q)s) DESC
LIMIT %(limit)s OFFSET %(offset)s
"""

def search_segments(conn, q, source, date_from, date_to, limit, offset):
    #q = normalize(q)
    params = dict(q=q, pattern=f"%{_escape_like(q)}%", source=source,
                  date_from=date_from, date_to=date_to,
                  limit=limit, offset=offset)
    rows = conn.execute(SQL, params).fetchall()
    return {"items": rows, "limit": limit, "offset": offset}