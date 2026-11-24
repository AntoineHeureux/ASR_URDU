FROM python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NUMBA_CACHE_DIR=/tmp/numba_cache

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --no-create-home -u 1000 -s /usr/sbin/nologin worker

# PyTorch CPU d'abord
RUN pip install torch==2.6.0 torchaudio==2.6.0 \
    --index-url https://download.pytorch.org/whl/cpu

# Installation des dépendances
COPY wheels/espnet-202604-py3-none-any.whl /tmp/
COPY requirements.txt /app/requirements.txt
RUN pip install /tmp/espnet-202604-py3-none-any.whl -r /app/requirements.txt \
    && rm /tmp/espnet-*.whl

# Modèle et scripts
COPY --chown=worker:worker model/ /app/model/
COPY --chown=worker:worker config.yaml /app/config/config.yaml
COPY --chown=worker:worker src/ /app/src/

RUN mkdir -p /app/data && chown worker:worker /app/data
VOLUME /app/data

USER worker
WORKDIR /app/model

ENTRYPOINT ["python", "/app/src/worker.py"]