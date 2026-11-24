# Épingle le digest comme pour l'image Python
FROM postgres:17-bookworm@sha256:34d1113892d0a0ad0a2f646972c3b7961062cbb8e01967735310379db9c39d72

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
