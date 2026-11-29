"""Przykładowa aplikacja FastAPI („Tablica Zgłoszeń DevSecOps”) z warstwą zabezpieczeń.

Napisałem ten backend możliwie zwięźle i czytelnie, abyś na zajęciach mógł
skupić się na testach bezpieczeństwa, a nie na przekopywaniu się przez tysiące
linii kodu biznesowego. Ten główny plik stosuje dobre praktyki (parametryzacja SQL,
walidacja Pydantic, nagłówki bezpieczeństwa HTTP i bezpieczne porównywanie tokena).

Celowo osobno, w pliku `podatny_modul_demo.py`, umieściłem kilka klasycznych błędów,
żeby skanery SAST (Bandit, Ruff, Semgrep) oraz Trivy miały co realnie wykrywać.
"""

from __future__ import annotations

import hmac
import os
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def pobierz_sciezke_bazy() -> Path:
    """Zwracam ścieżkę do bazy SQLite (z env lub bezpiecznego katalogu danych projektu)."""
    domyslna_sciezka = os.environ.get("APP_DB_PATH")
    domyslna = Path(domyslna_sciezka) if domyslna_sciezka else (BASE_DIR / "dane" / "tablica_zgloszen.db")
    domyslna.parent.mkdir(parents=True, exist_ok=True)
    return domyslna


def polacz_z_baza() -> sqlite3.Connection:
    """Otwieram połączenie z SQLite i ustawiam zwracanie wierszy jako słowników."""
    conn = sqlite3.connect(pobierz_sciezke_bazy(), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def zainicjuj_baze() -> None:
    """Tworzę tabelę zgłoszeń i wstawiam dwa wpisy startowe, jeśli baza jest pusta."""
    with polacz_z_baza() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS zgloszenia (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tytul TEXT NOT NULL,
                opis TEXT NOT NULL,
                priorytet TEXT NOT NULL,
                utworzono TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        liczba = conn.execute("SELECT COUNT(*) FROM zgloszenia").fetchone()[0]
        if liczba == 0:
            conn.executemany(
                "INSERT INTO zgloszenia (tytul, opis, priorytet) VALUES (?, ?, ?)",
                [
                    (
                        "Przegląd nagłówków HTTP po stronie bramy",
                        "Zweryfikować Content-Security-Policy oraz X-Frame-Options w teście DAST.",
                        "wysoki",
                    ),
                    (
                        "Audyt zależności Pythona w CI/CD",
                        "Uruchomić Trivy oraz pip-audit przed każdym scaleniem gałęzi do main.",
                        "sredni",
                    ),
                ],
            )
        conn.commit()


class ZgloszenieWejscie(BaseModel):
    """Schemat wejściowy sprawdzający długość i dozwolone wartości priorytetu."""

    tytul: Annotated[str, Field(min_length=3, max_length=120)]
    opis: Annotated[str, Field(min_length=3, max_length=600)]
    priorytet: Annotated[str, Field(pattern=r"^(niski|sredni|wysoki)$")] = "sredni"


class ZgloszenieWyjscie(BaseModel):
    """Jawny model wyjściowy chroni przed przypadkowym wyciekiem nadmiarowych kolumn."""

    id: int
    tytul: str
    opis: str
    priorytet: str
    utworzono: str


@asynccontextmanager
async def cykl_zycia(_app: FastAPI):
    """Podczas startu serwera przygotowuję schemat bazy SQLite."""
    zainicjuj_baze()
    yield


app = FastAPI(
    title="Tablica Zgłoszeń DevSecOps",
    description="Prosty projekt szkoleniowy FastAPI do demonstracji testów bezpieczeństwa.",
    version="1.0.0",
    lifespan=cykl_zycia,
)


@app.middleware("http")
async def dodaj_naglowki_bezpieczenstwa(request: Request, call_next) -> Response:
    """Dokładam twarde nagłówki obrony przeglądarki do każdej odpowiedzi HTTP.

    Dzięki temu nawet bez serwera Nginx z przodu lokalna instancja Uvicorna
    spełnia podstawowe wymagania kontroli OWASP ZAP / testów nagłówków.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self'; "
        "img-src 'self' data:; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(Exception)
async def bezpieczna_obsluga_bledow(_request: Request, _exc: Exception) -> JSONResponse:
    """Nie zwracam śladów stosu (stack trace) klientowi — logika błędu zostaje po stronie serwera."""
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Wystąpił wewnętrzny błąd serwera."},
    )


@app.get("/api/health")
def stan_aplikacji() -> dict[str, str]:
    """Prosty punkt kontrolny (healthcheck) dla skryptów testowych i Docker Compose."""
    return {"status": "ok", "aplikacja": "tablica-zgloszen-devsecops"}


@app.get("/api/zgloszenia", response_model=list[ZgloszenieWyjscie])
def lista_zgloszen(
    szukaj: Annotated[str | None, Query(max_length=80)] = None,
) -> list[ZgloszenieWyjscie]:
    """Pobieram listę zgłoszeń z wykorzystaniem wyłącznie zapytań parametryzowanych `?`.

    Zwróć uwagę w testach `test_sql_injection_blocked`, że przekazanie `' OR 1=1 --`
    trafia jako zwykły ciąg znaków do parametru LIKE i nie omija filtrowania.
    """
    zainicjuj_baze()
    with polacz_z_baza() as conn:
        if szukaj:
            wzorzec = f"%{szukaj.strip()}%"
            wiersze = conn.execute(
                """
                SELECT id, tytul, opis, priorytet, utworzono
                FROM zgloszenia
                WHERE tytul LIKE ? OR opis LIKE ?
                ORDER BY id DESC
                """,
                (wzorzec, wzorzec),
            ).fetchall()
        else:
            wiersze = conn.execute(
                """
                SELECT id, tytul, opis, priorytet, utworzono
                FROM zgloszenia
                ORDER BY id DESC
                """
            ).fetchall()
    return [ZgloszenieWyjscie(**dict(w)) for w in wiersze]


@app.post(
    "/api/zgloszenia",
    response_model=ZgloszenieWyjscie,
    status_code=status.HTTP_201_CREATED,
)
def dodaj_zgloszenie(dane: ZgloszenieWejscie) -> ZgloszenieWyjscie:
    """Zapisuję nowe zgłoszenie po walidacji schematu przez Pydantic."""
    zainicjuj_baze()
    tytul = dane.tytul.strip()
    opis = dane.opis.strip()
    if len(tytul) < 3 or len(opis) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Tytuł i opis po usunięciu białych znaków muszą mieć min. 3 znaki.",
        )

    with polacz_z_baza() as conn:
        kursor = conn.execute(
            "INSERT INTO zgloszenia (tytul, opis, priorytet) VALUES (?, ?, ?)",
            (tytul, opis, dane.priorytet),
        )
        nowy_id = kursor.lastrowid
        conn.commit()
        wiersz = conn.execute(
            "SELECT id, tytul, opis, priorytet, utworzono FROM zgloszenia WHERE id = ?",
            (nowy_id,),
        ).fetchone()
    return ZgloszenieWyjscie(**dict(wiersz))


@app.delete("/api/zgloszenia/{zgloszenie_id}", status_code=status.HTTP_204_NO_CONTENT)
def usun_zgloszenie(
    zgloszenie_id: int,
    x_admin_token: Annotated[str | None, Header()] = None,
) -> Response:
    """Usuwam wpis wyłącznie po weryfikacji tokena administratora ze zmiennej środowiskowej.

    Celowo używam `hmac.compare_digest`, żeby porównanie działało w czasie stałym
    (ochrona przed atakiem czasowym — timing side-channel).
    """
    oczekiwany_token = os.environ.get("APP_ADMIN_TOKEN", "")
    if not oczekiwany_token or not x_admin_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Brak poprawnego nagłówka X-Admin-Token.",
        )
    if not hmac.compare_digest(x_admin_token, oczekiwany_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Nieprawidłowy token administratora.",
        )

    zainicjuj_baze()
    with polacz_z_baza() as conn:
        kursor = conn.execute("DELETE FROM zgloszenia WHERE id = ?", (zgloszenie_id,))
        conn.commit()
        if kursor.rowcount == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Nie znaleziono zgłoszenia o podanym ID.",
            )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


if FRONTEND_DIR.is_dir():
    # Podczas lokalnego uruchomienia przez Uvicorn serwuję frontend spod '/'.
    # W Docker Compose tę samą rolę przejmuje osobny kontener Nginx.
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
