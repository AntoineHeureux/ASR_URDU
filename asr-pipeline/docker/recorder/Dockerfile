FROM python:3.11-slim-bullseye@sha256:e191a71397fd61fbddb6712cd43ef9a2c17df0b5e7ba67607128554cd6bff267

# 1. Correction des barres obliques (\ au lieu de /) pour la continuation de ligne
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pyyaml \
    && useradd -m -u 1000 recorder

ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY /workspace/asr-pipeline/src/record.py /app/record.py
RUN mkdir -p /app/audio/wav /app/config && chown -R recorder:recorder /app
USER recorder

ENTRYPOINT ["python", "record.py"]
CMD ["--config", "/app/config/streams.yaml", "--outdir", "/app/audio/wav"]