# syntax=docker/dockerfile:1

# Shared base: install runtime deps and copy the app. app.py resolves its
# default DB_PATH to "<dirname of app.py>/../data/radiocalico.db", so with
# WORKDIR /app that lands at /data/radiocalico.db — mount a volume there.
FROM python:3.12-slim AS base
WORKDIR /app
COPY app/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app/ .
ENV PYTHONUNBUFFERED=1
EXPOSE 5000

# Liveness probe against /healthz. slim has no curl, so use the stdlib.
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:5000/healthz', timeout=3)"]

# Dev: adds pytest + Node/Jest so both test suites can run inside the
# container, and runs the Flask debug/reload server. Pair with a bind
# mount of ./app over /app for live reload.
FROM base AS dev
RUN apt-get update \
    && apt-get install -y --no-install-recommends nodejs npm \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements-dev.txt
RUN npm ci
CMD ["python", "app.py"]

# Prod: minimal image, no Node/test tooling, served by Gunicorn instead of
# the Flask debug server (gunicorn imports app:app directly, so the
# `if __name__ == "__main__": app.run(..., debug=True)` block never runs).
FROM base AS prod
RUN pip install --no-cache-dir gunicorn==23.0.0
CMD ["gunicorn", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
