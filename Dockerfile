# AI Video Pro — Production Dockerfile for Coolify + DigitalOcean
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5001 \
    OUTPUT_TTL_HOURS=24

# System dependencies:
# - ffmpeg: video/audio muxing, BGM preservation, subtitle burn-in
# - deno (official yt-dlp JS runtime, >=20 compatible) + unzip: solves YouTube JS challenges reliably on Linux
# - fonts-noto-core + fontconfig: crisp Khmer Unicode subtitle rendering on Linux
# - curl: container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    unzip \
    fonts-noto-core \
    fontconfig \
    curl \
    ca-certificates \
    && curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh \
    && fc-cache -f \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python dependencies first (better Docker layer caching)
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt gunicorn

# Copy application source
COPY . .

# Ensure runtime directories exist
RUN mkdir -p temp outputs/translate_output outputs/recap_output outputs/story_output outputs/extracted_text outputs/tts_output config

EXPOSE 5001

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:5001/health || exit 1

# IMPORTANT: --workers 1 --threads 8 keeps in-memory TASKS shared across requests
# while allowing 8 concurrent HTTP requests + unlimited background translation threads.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-5001} --workers 1 --threads 8 --timeout 600 --graceful-timeout 120 main:app"]
