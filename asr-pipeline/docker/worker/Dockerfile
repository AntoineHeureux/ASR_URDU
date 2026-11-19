FROM python:3.11-slim-bullseye@sha256:e191a71397fd61fbddb6712cd43ef9a2c17df0b5e7ba67607128554cd6bff267

RUN pip install --no-cache-dir pyyaml

WORKDIR /app
COPY ./models /app/models
COPY ./src /app/src
COPY worker.py /app/worker.py
COPY config.yaml /app/config/config.yaml

ENTRYPOINT ["python", "worker.py"]