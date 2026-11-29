# ==============================================================================
# Stage 1: Builder (Debian 13 Trixie + Python 3.13 — zgodny ABI z Distroless)
# ==============================================================================
FROM python:3.13-slim-trixie AS builder

WORKDIR /build

COPY backend/requirements.txt .
RUN pip install --no-cache-dir --target=/opt/site-packages -r requirements.txt \
    && mkdir -p /opt/app-data

# ==============================================================================
# Stage 2: Test target (docker build --target test) — nie trafia na produkcję
# ==============================================================================
FROM builder AS test

WORKDIR /app
ENV PYTHONPATH=/opt/site-packages:/app \
    PYTHONDONTWRITEBYTECODE=1

COPY requirements-security.txt .
RUN pip install --no-cache-dir -r requirements-security.txt
COPY ./backend ./backend
COPY ./frontend ./frontend
COPY ./tests ./tests
COPY ./pyproject.toml ./pyproject.toml

CMD ["pytest", "tests/", "-v"]

# ==============================================================================
# Stage 3: Production Runtime (Google Distroless Debian 13, non-root UID 65532)
# Brak powłoki (/bin/sh), brak apt/pip/curl — minimalna powierzchnia ataku (RCE)
# ==============================================================================
FROM gcr.io/distroless/python3-debian13:nonroot AS runtime

USER 65532:65532
WORKDIR /app
ENV PYTHONPATH=/opt/site-packages:/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    APP_DB_PATH=/app/data/zgloszenia.db

COPY --from=builder /opt/site-packages /opt/site-packages
COPY --from=builder --chown=65532:65532 /opt/app-data /app/data
COPY --chown=65532:65532 ./backend ./backend
COPY --chown=65532:65532 ./frontend ./frontend

EXPOSE 8000

# Uwaga: w obrazie Distroless NIE MA /bin/sh — wymagana forma tablicowa (exec form)
HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD ["/usr/bin/python3.13", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]

# Entrypoint w gcr.io/distroless/python3-debian13 to /usr/bin/python3.13
CMD ["-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
