# ==============================================================================
# docker/backend.Dockerfile — Kontener produkcyjny FastAPI (bez root!)
# ==============================================================================
# Celowo nie wrzucam tutaj narzędzi deweloperskich (Semgrep, Bandit, pytest)
# z requirements-security.txt. Obraz produkcyjny powinien być jak najmniejszy
# (minimalna powierzchnia ataku) i uruchomiony jako użytkownik bez uprawnień roota.
# ==============================================================================

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Tworzę dedykowanego użytkownika bez uprawnień administratora (`appuser`),
# żeby ewentualna podatność w aplikacji nie dawała dostępu root wewnątrz kontenera.
RUN useradd --create-home --shell /bin/sh appuser

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend ./backend
RUN mkdir -p /data && chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
  CMD python3 -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"

CMD ["uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
