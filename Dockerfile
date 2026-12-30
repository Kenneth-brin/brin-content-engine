# One image, one Railway service (start.sh):
#   Next.js (web/)  the dashboard and every public address, on Railway's $PORT
#   FastAPI         the engine's pages and private API, reachable only inside the container
#   the worker      Procrastinate, when RUN_JOBS=1
# Phase 3: Node, FFmpeg and Chrome headless shell, for HyperFrames rendering.

# Node 22.19 or later is what the HyperFrames CLI needs; taken from the official image.
FROM node:22-bookworm-slim AS node

# --- The dashboard (web/), built once into a small standalone server (same Node as at run time).
FROM node:22-bookworm-slim AS web
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# The dashboard shows times on the engine's clock; Railway passes service variables to the build as ARGs.
ARG SCHEDULE_TIMEZONE=America/Chicago
ENV NEXT_PUBLIC_SCHEDULE_TIMEZONE=$SCHEDULE_TIMEZONE
RUN npm run build

# --- The running service. Debian bookworm, named, so the library names below stay valid.
FROM python:3.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    # The CLI quietly: no usage reports, no update checks, no installs at render time.
    HYPERFRAMES_NO_TELEMETRY=1 \
    DO_NOT_TRACK=1 \
    HYPERFRAMES_NO_UPDATE_CHECK=1 \
    HYPERFRAMES_NO_AUTO_INSTALL=1 \
    HYPERFRAMES_NO_OPTIONAL_INSTALL=1 \
    RENDERS_DIR=/app/renders
WORKDIR /app

COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# FFmpeg for the render and the probe; the libraries Chrome headless shell needs; a fallback font.
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg ca-certificates fonts-liberation \
      libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libdbus-1-3 libexpat1 \
      libxkbcommon0 libx11-6 libxcb1 libxext6 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 \
      libxshmfence1 libgbm1 libasound2 libpango-1.0-0 libcairo2 \
 && rm -rf /var/lib/apt/lists/*

# The HyperFrames CLI, pinned to the version the templates were made with (reels/*/package.json).
RUN npm install -g hyperframes@0.10.22 && npm cache clean --force

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY engine ./engine
COPY migrations ./migrations
COPY alembic.ini start.sh ./
COPY docs ./docs
COPY reels ./reels
COPY images ./images
# The brag agent: its style skill, kit and patterns, and the /brag skill itself (agent/skills/brag/SOURCE.md).
COPY agent ./agent

# The dashboard: only the standalone server and its static files, not the build tools.
COPY --from=web /web/.next/standalone ./web
COPY --from=web /web/.next/static ./web/.next/static
COPY --from=web /web/public ./web/public

# The narrator (BRAG_VOICE_ENABLED): Kokoro in its own environment, away from the engine's packages.
RUN python -m venv /opt/kokoro && /opt/kokoro/bin/pip install --no-cache-dir kokoro-onnx==0.7.0 soundfile==0.14.0
ENV HYPERFRAMES_PYTHON=/opt/kokoro/bin/python

# Run as an ordinary user, not root.
RUN useradd --create-home --uid 10001 app && mkdir -p /app/renders && chown -R app /app
USER app

# Chrome headless shell, fetched now into the app user's cache, so no render waits on a download.
RUN hyperframes browser ensure
# The narrator's voice model, fetched now for the same reason; saying one word proves it works in this image.
RUN hyperframes tts "Ready." --voice af_heart --output /tmp/ready.wav && test -s /tmp/ready.wav && rm /tmp/ready.wav
# The HyperFrames skills the brag agent reads (hyperframes, hyperframes-cli, media-use), from the pinned package
# itself (Apache-2.0): the same version as the renderer, no git, no download. Into ~/.claude/skills, where
# engine/content/brag_agent.py looks for them.
RUN mkdir -p ~/.claude/skills && cp -r /usr/local/lib/node_modules/hyperframes/dist/skills/. ~/.claude/skills/

CMD ["bash", "start.sh"]
