#!/usr/bin/env bash
# ==============================================================================
# scripts/uruchom_testy_podstawowe.sh — Podstawowe testy bezpieczeństwa BEZ kontenerów
# ==============================================================================
# Napisałem ten skrypt jako pojedynczy punkt startowy do zajęć i lokalnej pracy.
# Wszystkie poniższe testy działają natywnie w zwykłym środowisku Pythona + jedna
# statyczna binarka Trivy — NIE wymagają uruchamiania ani budowania kontenerów!
#
# Jakie narzędzia tu uruchamiam i co każde z nich nam daje:
# 1. pytest          -> Testuje zachowanie API FastAPI oraz reguły bezpieczeństwa.
# 2. ruff (--select S)-> Błyskawicznie sprawdza styl i reguły bezpieczeństwa Pythona.
# 3. bandit          -> Skaner SAST wyszukujący groźne konstrukcje w kodzie Pythona.
# 4. pip-audit       -> Sprawdza zależności z PyPI pod kątem znanych podatności CVE.
# 5. trivy fs        -> Jedno narzędzie do skanu plików: CVE + wycieki sekretów + IaC.
# 6. sprawdz_frontend_js.py -> Lekki audyt naszego prostego frontendu pod kątem DOM XSS.
#
# Użycie:
#   ./scripts/uruchom_testy_podstawowe.sh
#   STRICT_DEMO=1 ./scripts/uruchom_testy_podstawowe.sh  # wymusi błąd na pliku demo
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PATH="$ROOT_DIR/.tools/bin:$ROOT_DIR/.venv/bin:$PATH"
PYTHON_BIN="python3"
if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
  PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
fi

mkdir -p raporty
STRICT_DEMO="${STRICT_DEMO:-0}"

echo "=================================================================="
echo " 1/6  PYTEST — testy funkcjonalne i bezpieczeństwa FastAPI"
echo "=================================================================="
"$PYTHON_BIN" -m pytest -v

echo ""
echo "=================================================================="
echo " 2/6  RUFF — błyskawiczny linter + reguły bezpieczeństwa (seria S)"
echo "=================================================================="
# Czysty kod produkcyjny i testy muszą przejść w 100% bez błędów (exit != 0 przerywa):
"$PYTHON_BIN" -m ruff check backend/app/main.py tests/ scripts/
echo "[OK] Główna aplikacja, testy i skrypty przeszły Ruffa bez ostrzeżeń."
echo "[DEMO] Podgląd celowych ostrzeżeń w pliku edukacyjnym podatny_modul_demo.py:"
"$PYTHON_BIN" -m ruff check backend/app/podatny_modul_demo.py || {
  if [[ "$STRICT_DEMO" == "1" ]]; then exit 1; fi
}

echo ""
echo "=================================================================="
echo " 3/6  BANDIT — skan SAST kodu Pythona"
echo "=================================================================="
"$PYTHON_BIN" -m bandit -q backend/app/main.py
echo "[OK] backend/app/main.py: 0 znalezionych podatności."
echo "[DEMO] Pełny raport Bandit dla katalogu backend/ (zapis do raporty/bandit.json):"
"$PYTHON_BIN" -m bandit -r backend/ -f json -o raporty/bandit.json || true
"$PYTHON_BIN" -m bandit -r backend/ || {
  echo "[INFO] Bandit poprawnie wykrył podatności w module dydaktycznym."
  if [[ "$STRICT_DEMO" == "1" ]]; then exit 1; fi
}

echo ""
echo "=================================================================="
echo " 4/6  PIP-AUDIT — weryfikacja bibliotek w requirements.txt (CVE)"
echo "=================================================================="
"$PYTHON_BIN" -m pip_audit -r backend/requirements.txt --format columns
echo "[OK] Zależności uruchomieniowe aplikacji nie mają znanych luk CVE."
echo "[DEMO] Sprawdź też ręcznie stary plik testowy: pip-audit -r przyklady_edukacyjne/requirements_stare_cve.txt"

echo ""
echo "=================================================================="
echo " 5/6  TRIVY FS — skan CVE, sekretów i konfiguracji (bez kontenera!)"
echo "=================================================================="
if ! command -v trivy >/dev/null 2>&1; then
  "$ROOT_DIR/scripts/pobierz_trivy.sh"
fi

# Wskazuję Trivy katalog główny, pomijając lokalne .venv i raporty.
# Celowo pokazuję pełne wykrycia tabeli; dla głównego kodu bez modułów demo
# wynik to brak błędów HIGH/CRITICAL.
trivy fs \
  --scanners vuln,secret,misconfig \
  --skip-dirs .venv,.tools,raporty,przyklady_edukacyjne \
  --severity MEDIUM,HIGH,CRITICAL \
  --format table \
  --output raporty/trivy-fs.txt \
  .
cat raporty/trivy-fs.txt

# Osobna bramka bez plików demo: gwarantuje, że realna aplikacja + Dockerfile/Compose
# nie zawierają błędów HIGH/CRITICAL!
trivy fs \
  --scanners vuln,secret,misconfig \
  --skip-dirs .venv,.tools,raporty,przyklady_edukacyjne \
  --skip-files backend/app/podatny_modul_demo.py,frontend/podatny_fragment_demo.js \
  --severity HIGH,CRITICAL \
  --exit-code 1 \
  .
echo "[OK] Bramka Trivy FS (kod główny + Docker/Compose): 0 błędów HIGH/CRITICAL."

echo ""
echo "=================================================================="
echo " 6/6  FRONTEND JS — własny lekki skan pod kątem DOM XSS"
echo "=================================================================="
"$PYTHON_BIN" "$ROOT_DIR/scripts/sprawdz_frontend_js.py"

echo ""
echo "=== PODSUMOWANIE: Wszystkie podstawowe testy bezkontenerowe zakończone! ==="
echo "Raporty zapisane w katalogu: $ROOT_DIR/raporty/"
