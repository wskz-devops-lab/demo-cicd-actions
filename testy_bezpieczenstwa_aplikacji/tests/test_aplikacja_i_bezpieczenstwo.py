"""Testy funkcjonalne oraz regresyjne testy bezpieczeństwa aplikacji FastAPI (pytest).

Napisałem ten zestaw testów jako pierwszą linię obrony uruchamianą zarówno lokalnie,
jak i w CI/CD (bez żadnych kontenerów Dockera). Używam tutaj biblioteki `pytest`
wraz z wbudowanym w FastAPI/Starlette klientem HTTP (`TestClient` oparty o `httpx`).

Co nam dają te testy?
1. Sprawdzają w mniej niż sekundę, czy główne endpointy działają poprawnie (CRUD).
2. Pilnują, aby nikt w zespole przypadkowo nie zepsuł zabezpieczeń przy refaktoryzacji:
   - odporności wyszukiwarki na SQL Injection,
   - blokowania nieautoryzowanego usuwania zasobów (brak/błędny token),
   - obecności nagłówków obronnych przeglądarki (CSP, X-Frame-Options, nosniff),
   - bezpiecznego zachowania prostego frontendu (brak `innerHTML` w `app.js`).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from scripts.sprawdz_frontend_js import skanuj_plik


@pytest.fixture()
def klient_testowy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Przygotowuję izolowaną bazę SQLite i tymczasowy token dla każdego testu."""
    baza_testowa = tmp_path / "testowa_baza.db"
    monkeypatch.setenv("APP_DB_PATH", str(baza_testowa))
    monkeypatch.setenv("APP_ADMIN_TOKEN", "testowy-token-administratora-2026")
    with TestClient(app) as client:
        yield client


def test_healthcheck_dziala(klient_testowy: TestClient) -> None:
    """Sprawdzam, czy punkt kontrolny /api/health zwraca status 200 oraz poprawny JSON."""
    resp = klient_testowy.get("/api/health")
    assert resp.status_code == 200
    dane = resp.json()
    assert dane["status"] == "ok"


def test_dodanie_i_odczyt_zgloszenia(klient_testowy: TestClient) -> None:
    """Weryfikuję pełny cykl zapisu i odczytu poprawnego zgłoszenia."""
    odp_post = klient_testowy.post(
        "/api/zgloszenia",
        json={
            "tytul": "Wdrożyć skan Semgrep przed scaleniem PR",
            "opis": "Skonfigurować baseline w Gicie dla gałęzi main.",
            "priorytet": "wysoki",
        },
    )
    assert odp_post.status_code == 201
    utworzone = odp_post.json()
    assert utworzone["tytul"] == "Wdrożyć skan Semgrep przed scaleniem PR"
    assert utworzone["priorytet"] == "wysoki"

    odp_get = klient_testowy.get("/api/zgloszenia")
    assert odp_get.status_code == 200
    tytuly = [w["tytul"] for w in odp_get.json()]
    assert "Wdrożyć skan Semgrep przed scaleniem PR" in tytuly


def test_sql_injection_w_wyszukiwarce_zablokowany(klient_testowy: TestClient) -> None:
    """Sprawdzam, czy klasyczny payload SQLi `' OR 1=1 --` nie omija filtrowania LIKE."""
    resp = klient_testowy.get("/api/zgloszenia", params={"szukaj": "' OR 1=1 --"})
    assert resp.status_code == 200
    assert resp.json() == []


def test_walidacja_pydantic_odrzuca_zly_priorytet_i_za_krotki_tytul(
    klient_testowy: TestClient,
) -> None:
    """Pilnuję, aby niepoprawne lub obcięte dane wejściowe nie wpadły do bazy."""
    resp = klient_testowy.post(
        "/api/zgloszenia",
        json={"tytul": "ab", "opis": "opis ok", "priorytet": "krytyczny_spoza_listy"},
    )
    assert resp.status_code == 422


def test_usuwanie_bez_i_z_blednym_tokenem_zablokowane(klient_testowy: TestClient) -> None:
    """Testuję kontrolę dostępu: bez tokena (401) i z błędnym tokenem (403) nie wolno usunąć wpisu."""
    brak = klient_testowy.delete("/api/zgloszenia/1")
    assert brak.status_code == 401

    zly = klient_testowy.delete(
        "/api/zgloszenia/1",
        headers={"X-Admin-Token": "zgadywany-zly-token"},
    )
    assert zly.status_code == 403

    dobry = klient_testowy.delete(
        "/api/zgloszenia/1",
        headers={"X-Admin-Token": "testowy-token-administratora-2026"},
    )
    assert dobry.status_code == 204


def test_naglowki_bezpieczenstwa_http_obecne(klient_testowy: TestClient) -> None:
    """Sprawdzam obowiązkowe nagłówki chroniące przeglądarkę (clickjacking, MIME sniffing, XSS)."""
    resp = klient_testowy.get("/")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    csp = resp.headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp
    assert "script-src 'self'" in csp
    assert "object-src 'none'" in csp


def test_frontend_produkcja_nie_uzywa_innerhtml() -> None:
    """Weryfikuję statycznie, że aktywny skrypt frontendowy używa tylko bezpiecznego DOM/textContent."""
    sciezka_js = Path(__file__).resolve().parent.parent / "frontend" / "app.js"
    assert skanuj_plik(sciezka_js) == []
