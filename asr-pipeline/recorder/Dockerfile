FROM python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --no-create-home -u 1000 -s /usr/sbin/nologin recorder

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

RUN mkdir -p /app/data/audio/wav /app/config \
    && chown -R recorder:recorder /app/data

COPY --chown=recorder:recorder src/recorder.py ./recorder.py
COPY --chown=recorder:recorder config/streams.yaml ./config/streams.yaml

USER recorder
VOLUME /app/data

ENTRYPOINT ["python", "recorder.py"]
CMD ["--config", "/app/config/streams.yaml", "--outdir", "/app/data/audio/wav"]