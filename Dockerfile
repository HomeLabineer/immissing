# syntax=docker/dockerfile:1

# The admin panel, built once into static files (on the build machine, for every platform)
FROM --platform=$BUILDPLATFORM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json web/.npmrc ./
# The panel reads its version from here
COPY server/pyproject.toml /server/pyproject.toml
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# The server: checks Immich and serves the panel
FROM python:3.13-slim
LABEL org.opencontainers.image.licenses="AGPL-3.0-or-later"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    IMMISSING_DATA_DIR=/data \
    IMMISSING_WEB_DIR=/app/web \
    PORT=8090
WORKDIR /app
COPY server/pyproject.toml server/requirements.txt /tmp/server/
COPY server/immissing /tmp/server/immissing
# Exact versions first, then immissing itself; pip check fails the build if they don't fit together
RUN pip install --no-cache-dir -r /tmp/server/requirements.txt \
    && pip install --no-cache-dir --no-deps /tmp/server && pip check && rm -rf /tmp/server
COPY --from=web /web/build /app/web
COPY LICENSE THIRD_PARTY.md /app/
RUN useradd --system --uid 1000 --user-group --home-dir /data --no-create-home immissing \
    && mkdir -p /data && chown immissing:immissing /data
USER immissing
VOLUME /data
EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8090/api/health', timeout=4).status == 200 else 1)"]
ENTRYPOINT ["immissing"]
