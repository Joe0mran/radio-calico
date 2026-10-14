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

# Nginx: reverse proxy in front of the prod app container. Pure proxy —
# Flask/Gunicorn still serves static files; nginx just forwards everything
# to the `prod` service over the compose network (see nginx/default.conf).
# Placed before `prod` below so `prod` stays the last stage in the file —
# that's what a plain `docker build .` with no --target produces.
FROM nginx:1.27-alpine AS nginx
COPY nginx/default.conf /etc/nginx/conf.d/default.conf
EXPOSE 80

# Prod: minimal image, no Node/test tooling, served by Gunicorn instead of
# the Flask debug server (gunicorn imports app:app directly, so the
# `if __name__ == "__main__": app.run(..., debug=True)` block never runs).
# requirements-prod.txt adds psycopg2-binary: prod talks to Postgres via
# DATABASE_URL (see docker-compose.yml), not the SQLite file dev/tests use.
# --preload runs app.py's module-level init_db() once in the master before
# forking workers -- without it, each worker imports app.py independently
# and they race creating the same Postgres SERIAL sequence on first boot.
FROM base AS prod
RUN pip install --no-cache-dir -r requirements-prod.txt
CMD ["gunicorn", "--preload", "--bind", "0.0.0.0:5000", "--workers", "2", "app:app"]
