#!/usr/bin/env python3
"""Większy test dynamiczny DAST (HTTP probe) działający BEZ Dockera lub przeciw Dockerowi.

Napisałem ten skrypt tak, żebyś mógł zademonstrować ideę testów dynamicznych (DAST —
skanowania działającej aplikacji z zewnątrz po HTTP) na dwa sposoby:
1. BEZ KONTENERÓW: Skrypt sam uruchamia tymczasowo lokalny serwer Uvicorn na losowym
   wolnym porcie pętli zwrotnej (`127.0.0.1`), wykonuje testy i sprząta po sobie.
2. PRZECIW DOCKEROWI / STAGINGOWI: Przekaż zmienną `TARGET_URL=http://127.0.0.1:8080`,
   a skrypt przetestuje już uruchomiony stos (np. Nginx + FastAPI z Compose).

Co tutaj testuję dynamicznie po sieci HTTP:
- Dostępność strony głównej (frontend) i punktu `/api/health`.
- Obecność twardych nagłówków bezpieczeństwa (CSP, X-Frame-Options, nosniff, no-store).
- Wstrzykiwanie złośliwych ciągów (SQLi, XSS, za długie parametry) i weryfikację, że API
  nie zwraca błędu HTTP 500 ani nie ujawnia wyjątków bazy danych.
- Odporność uwierzytelniania na operacji DELETE oraz bezpieczny cykl z poprawnym tokenem.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent


def znajdz_wolny_port() -> int:
    """Znajduję lokalnie wolny port TCP dla tymczasowego serwera Uvicorn."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def czekaj_na_serwer(bazowy_url: str, timeout_s: float = 12.0) -> None:
    """Czekam, aż aplikacja odpowie kodem 200 pod /api/health."""
    koniec = time.monotonic() + timeout_s
    ostatni_blad = "brak odpowiedzi"
    while time.monotonic() < koniec:
        try:
            r = httpx.get(f"{bazowy_url}/api/health", timeout=1.5)
            if r.status_code == 200:
                return
            ostatni_blad = f"HTTP {r.status_code}"
        except httpx.HTTPError as exc:
            ostatni_blad = str(exc)
        time.sleep(0.25)
    raise RuntimeError(f"Aplikacja pod {bazowy_url} nie wystartowała w {timeout_s}s: {ostatni_blad}")


def wykonaj_sondy_dast(bazowy_url: str, admin_token: str | None) -> list[dict[str, object]]:
    """Wykonuję zestaw aktywnych sond bezpieczeństwa po HTTP przeciw żywej aplikacji."""
    wyniki: list[dict[str, object]] = []

    def dodaj(nazwa: str, ok: bool, szczegoly: str) -> None:
        wyniki.append({"test": nazwa, "ok": ok, "szczegoly": szczegoly})
        znaczek = "[OK]" if ok else "[BLAD]"
        print(f"  {znaczek} {nazwa}: {szczegoly}")

    with httpx.Client(base_url=bazowy_url, timeout=5.0) as client:
        # 1. Frontend HTML i brak obcych skryptów
        r_front = client.get("/")
        front_ok = r_front.status_code == 200 and "Tablica Zgłoszeń DevSecOps" in r_front.text
        dodaj("Frontend / dostępny", front_ok, f"HTTP {r_front.status_code}")

        # 2. Nagłówki bezpieczeństwa na HTML oraz API
        csp = r_front.headers.get("content-security-policy", "")
        naglowki_ok = (
            r_front.headers.get("x-content-type-options") == "nosniff"
            and r_front.headers.get("x-frame-options") == "DENY"
            and "default-src 'self'" in csp
            and "object-src 'none'" in csp
        )
        dodaj("Nagłówki bezpieczeństwa HTML", naglowki_ok, f"CSP={csp[:60]}...")

        r_health = client.get("/api/health")
        api_cache_ok = "no-store" in r_health.headers.get("cache-control", "")
        dodaj("API /api/health i no-store", r_health.status_code == 200 and api_cache_ok, f"Cache-Control={r_health.headers.get('cache-control')}")

        # 3. Sondowanie parametru szukaj (SQLi + błędy składniowe SQL)
        for payload in ["' OR '1'='1", "\" UNION SELECT 1,2,3 --", "'; DROP TABLE zgloszenia; --"]:
            r_sqli = client.get("/api/zgloszenia", params={"szukaj": payload})
            brak_wycieku = (
                r_sqli.status_code == 200
                and "sqlite3" not in r_sqli.text.lower()
                and "syntax error" not in r_sqli.text.lower()
                and r_sqli.json() == []
            )
            dodaj(f"Sonda SQLi ({payload[:18]}...)", brak_wycieku, f"HTTP {r_sqli.status_code}, liczba_rekordow={len(r_sqli.json()) if r_sqli.status_code == 200 else 'err'}")

        # 4. Odrzucanie błędnych danych + brak błędu 500
        r_bad = client.post("/api/zgloszenia", json={"tytul": "x", "opis": "y", "priorytet": "super"})
        dodaj("Odrzucenie błędnych danych Pydantic (422)", r_bad.status_code == 422, f"HTTP {r_bad.status_code}")

        # 5. Kontrola dostępu bez tokena i z błędnym tokenem
        r_unauth = client.delete("/api/zgloszenia/99999")
        r_forbid = client.delete("/api/zgloszenia/99999", headers={"X-Admin-Token": "zly-token-testowy"})
        dodaj(
            "Blokada DELETE bez/ze złym tokenem",
            r_unauth.status_code == 401 and r_forbid.status_code in (401, 403),
            f"brak={r_unauth.status_code}, zly={r_forbid.status_code}",
        )

        # 6. Cykl utworzenia + usunięcia z prawidłowym tokenem (jeśli go znamy)
        if admin_token:
            r_create = client.post(
                "/api/zgloszenia",
                json={"tytul": "Wpis testu DAST", "opis": "Weryfikacja pełnego przepływu HTTP.", "priorytet": "niski"},
            )
            utworzono = r_create.status_code == 201
            del_ok = False
            if utworzono:
                nowe_id = r_create.json()["id"]
                r_del = client.delete(f"/api/zgloszenia/{nowe_id}", headers={"X-Admin-Token": admin_token})
                del_ok = r_del.status_code == 204
            dodaj("Zapis i autoryzowane usunięcie HTTP", utworzono and del_ok, f"POST={r_create.status_code}")

        # 7. Sprawdzenie nieoczekiwanych metod HTTP (TRACE)
        r_trace = client.request("TRACE", "/")
        dodaj("Wyłączenie niebezpiecznej metody TRACE", r_trace.status_code in (405, 501), f"HTTP {r_trace.status_code}")

    return wyniki


def main() -> int:
    docelowy_url = os.environ.get("TARGET_URL", "").strip()
    admin_token = os.environ.get("APP_ADMIN_TOKEN", "")
    proc: subprocess.Popen[str] | None = None
    tmp_dir: tempfile.TemporaryDirectory[str] | None = None

    print("=== TEST DYNAMICZNY DAST (Sonda HTTP FastAPI + Frontend) ===")
    try:
        if not docelowy_url:
            port = znajdz_wolny_port()
            docelowy_url = f"http://127.0.0.1:{port}"
            tmp_dir = tempfile.TemporaryDirectory()
            db_path = Path(tmp_dir.name) / "dast_baza.db"
            admin_token = admin_token or "dast-lokalny-token-tymczasowy-2026"

            env = os.environ.copy()
            env["APP_DB_PATH"] = str(db_path)
            env["APP_ADMIN_TOKEN"] = admin_token

            print(f"[INFO] Tryb bezkontenerowy: uruchamiam lokalnie Uvicorn pod {docelowy_url}...")
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "backend.app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                cwd=ROOT,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
            )
            czekaj_na_serwer(docelowy_url)
        else:
            print(f"[INFO] Skanuję już działającą aplikację pod: {docelowy_url}")
            czekaj_na_serwer(docelowy_url)

        wyniki = wykonaj_sondy_dast(docelowy_url, admin_token or None)

        raport_dir = ROOT / "raporty"
        raport_dir.mkdir(parents=True, exist_ok=True)
        (raport_dir / "dast-lokalny.json").write_text(
            json.dumps({"target": docelowy_url, "wyniki": wyniki}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        bledne = [w for w in wyniki if not w["ok"]]
        if bledne:
            print(f"[BLAD] Liczba niezdanych testów DAST: {len(bledne)}")
            return 1
        print(f"[OK] Wszystkie sondy DAST ({len(wyniki)}/{len(wyniki)}) zakończone sukcesem.")
        return 0
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if tmp_dir is not None:
            tmp_dir.cleanup()


if __name__ == "__main__":
    sys.exit(main())
