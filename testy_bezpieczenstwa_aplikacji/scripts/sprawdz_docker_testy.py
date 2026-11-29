#!/usr/bin/env python3
"""Skrypt kontrolny weryfikujący pełne środowisko Docker Compose i testy HTTP/DAST.

Napisałem ten skrypt, żebyś po uruchomieniu `docker compose` miał pewność,
że wszystkie komponenty (backend FastAPI + baza SQLite + brama Nginx z frontendem)
faktycznie wstały poprawnie, komunikują się po sieci wewnętrznej i przechodzą
testy dynamiczne HTTP (z opcjonalnym uruchomieniem kontenera OWASP ZAP).

Użycie:
  ./scripts/sprawdz_docker_testy.py              # start + test stosu + sprzątanie
  ./scripts/sprawdz_docker_testy.py --keep       # zostawia kontenery działające po teście
  ./scripts/sprawdz_docker_testy.py --with-zap   # dodatkowo odpala OWASP ZAP (wymaga pobrania obrazu)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCKER_BIN = shutil.which("docker") or "docker"


def uruchom(cmd: list[str], env: dict[str, str] | None = None, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Wykonuję polecenie systemowe i w razie błędu drukuję czytelną diagnostykę."""
    print(f"$ {' '.join(cmd)}")
    wynik = subprocess.run(cmd, cwd=ROOT, env=env, text=True, capture_output=False)
    if check and wynik.returncode != 0:
        raise RuntimeError(f"Polecenie zakończone kodem {wynik.returncode}: {' '.join(cmd)}")
    return wynik


def main() -> int:
    parser = argparse.ArgumentParser(description="Weryfikacja środowiska Docker Compose i testów DAST.")
    parser.add_argument("--keep", action="store_true", help="Nie zatrzymuj kontenerów po zakończeniu testów.")
    parser.add_argument("--with-zap", action="store_true", help="Uruchom dodatkowo pełny skan OWASP ZAP w kontenerze.")
    parser.add_argument("--port", default=os.environ.get("WEB_PORT", "18080"), help="Port na hoście dla Nginx (domyślnie 18080).")
    args = parser.parse_args()

    token = os.environ.get("APP_ADMIN_TOKEN", "docker-demo-token-zmien-na-wlasny-2026")
    env = os.environ.copy()
    env["WEB_PORT"] = str(args.port)
    env["APP_ADMIN_TOKEN"] = token

    py_bin = str(ROOT / ".venv" / "bin" / "python") if (ROOT / ".venv" / "bin" / "python").is_file() else sys.executable

    try:
        print("=== KROK 1: Sprawdzenie demona Docker ===")
        uruchom([DOCKER_BIN, "info", "--format", "Docker Server: {{.ServerVersion}}"], env=env)

        print("\n=== KROK 2: Budowanie i uruchomienie kontenerów backend + frontend ===")
        uruchom([DOCKER_BIN, "compose", "up", "-d", "--build", "--wait", "backend", "frontend"], env=env)

        print("\n=== KROK 3: Status usług w Docker Compose ===")
        uruchom([DOCKER_BIN, "compose", "ps"], env=env)

        print("\n=== KROK 4: Dynamiczny test DAST przez bramę Nginx -> FastAPI ===")
        env_dast = env.copy()
        env_dast["TARGET_URL"] = f"http://127.0.0.1:{args.port}"
        uruchom([py_bin, str(ROOT / "scripts" / "test_dast_lokalny.py")], env=env_dast)

        print("\n=== KROK 5: Wewnętrzny test kontenerowy `dast-probe` po sieci Docker ===")
        uruchom([DOCKER_BIN, "compose", "--profile", "testy", "run", "--rm", "dast-probe"], env=env)

        if args.with_zap:
            print("\n=== KROK 6: Pełny skan OWASP ZAP Baseline przeciw http://frontend:8080 ===")
            (ROOT / "raporty").mkdir(parents=True, exist_ok=True)
            uruchom([DOCKER_BIN, "compose", "--profile", "zap", "run", "--rm", "zap"], env=env)

        print("\n[OK] Całe środowisko Docker Compose przeszło testy poprawnie!")
        return 0
    except Exception as exc:
        print(f"\n[BLAD KRYTYCZNY] Test środowiska Docker Compose nie powiódł się: {exc}", file=sys.stderr)
        print("\n--- Ostatnie logi kontenerów (pomoc diagnostyczna) ---", file=sys.stderr)
        subprocess.run([DOCKER_BIN, "compose", "logs", "--tail", "30"], cwd=ROOT, env=env, check=False)
        return 1
    finally:
        if not args.keep:
            print("\n=== Sprzątanie tymczasowych kontenerów ===")
            subprocess.run([DOCKER_BIN, "compose", "--profile", "testy", "--profile", "zap", "down", "-v"], cwd=ROOT, env=env, check=False)


if __name__ == "__main__":
    sys.exit(main())
