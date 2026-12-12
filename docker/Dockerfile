# syntax=docker/dockerfile:1
#
# Image for the Telegram translate/TTS bot (main.py).
#
# Build (from the repository root):
#   docker build -f docker/Dockerfile -t translate-bot:latest .
#
# Run (token supplied at runtime, never baked into the image):
#   docker run --rm --env-file docker/.env translate-bot:latest

FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 1) Dependencies first for better layer caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir -r requirements.txt

# 2) Application source (API_token.py intentionally excluded via .dockerignore).
COPY translator_core.py dataObject.py chuckSpliter.py pageLangDom.py main.py ./
COPY language_list.txt domain_list.txt translate_list.txt translate_utilities.json translate_config.json ./
COPY tests ./tests

# 3) Writable runtime folders for the persistence file and generated voice files.
RUN useradd --create-home --uid 10001 appuser \
 && mkdir -p /app/data /app/voice \
 && chown -R appuser:appuser /app
USER appuser

ENV PERSISTENCE_FILE=/app/data/conversationbot \
    BOT_TOKEN="" \
    ADMIN_ID=""

# Lightweight check: the container is only healthy if the data tables load.
HEALTHCHECK --interval=30s --timeout=10s --start-period=10s --retries=3 \
    CMD python -c "import translator_core as c; c.load_utilities()" || exit 1

CMD ["python", "main.py"]