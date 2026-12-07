# One image, one Railway service: the FastAPI web process and, when RUN_JOBS=1,
# the Procrastinate worker beside it. Railway builds this file and runs start.sh.
# Phase 3 adds Node, headless Chromium and ffmpeg here for HyperFrames rendering.

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY engine ./engine
COPY migrations ./migrations
COPY alembic.ini start.sh ./
COPY docs ./docs

# Run as an ordinary user, not root.
RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

CMD ["bash", "start.sh"]
