# Épingle le digest comme pour l'image Python
FROM pgvector/pgvector:pg17-bookworm@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd
# Scripts exécutés une seule fois, à la première initialisation du volume
COPY initdb/ /docker-entrypoint-initdb.d/

# Réglages modestes pour une machine locale ; UTC pour éviter les surprises d'horodatage
CMD ["postgres", \
     "-c", "shared_buffers=256MB", \
     "-c", "work_mem=16MB", \
     "-c", "maintenance_work_mem=128MB", \
     "-c", "timezone=UTC", \
     "-c", "log_min_duration_statement=500"]

HEALTHCHECK --interval=10s --timeout=5s --retries=5 \
  CMD pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB" || exit 1
