#!/usr/bin/env bash
# ==============================================================================
# scripts/test_semgrep_z_gitem.sh — Większy test SAST (Semgrep) + rola Gita
# ==============================================================================
# Napisałem ten skrypt, żeby pokazać Ci dwie kluczowe rzeczy w pracy z Semgrepem:
# 1. Jak działa głęboka analiza składniowa AST na własnych regułach (.semgrep/reguly_kursu.yml)
#    oraz (opcjonalnie, z siecią) na publicznych zestawach reguł OWASP/Python.
# 2. Jak w prawdziwym projekcie pomaga tutaj GIT:
#    Gdy aplikacja ma historyczny „dług techniczny” (u nas symbolizuje go
#    `backend/app/podatny_modul_demo.py` i `frontend/podatny_fragment_demo.js`),
#    nie musimy wyłączać skanera. Dzięki porównaniu zmian w Gicie (`--baseline-commit`
#    lub `git diff`) Semgrep ZABLOKUJE tylko NOWE błędy dopisane w bieżącym commicie/PR!
#
# Użycie:
#   ./scripts/test_semgrep_z_gitem.sh
#   BASE_REF=HEAD~1 ./scripts/test_semgrep_z_gitem.sh
#   USE_COMMUNITY_RULES=1 ./scripts/test_semgrep_z_gitem.sh
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

export PATH="$ROOT_DIR/.venv-semgrep/bin:$ROOT_DIR/.venv/bin:$PATH"
mkdir -p raporty

SEMGREP_BIN="semgrep"
if [[ -x "$ROOT_DIR/.venv-semgrep/bin/semgrep" ]]; then
  SEMGREP_BIN="$ROOT_DIR/.venv-semgrep/bin/semgrep"
elif [[ -x "$ROOT_DIR/.venv/bin/semgrep" ]]; then
  SEMGREP_BIN="$ROOT_DIR/.venv/bin/semgrep"
fi

if ! command -v "$SEMGREP_BIN" >/dev/null 2>&1; then
  echo "[BLAD] Nie znaleziono Semgrepa. Zainstaluj go w osobnym środowisku:" >&2
  echo "       python3 -m venv .venv-semgrep && .venv-semgrep/bin/pip install -r requirements-semgrep.txt" >&2
  exit 1
fi

CONFIG_ARGS=(--config .semgrep/reguly_kursu.yml)
if [[ "${USE_COMMUNITY_RULES:-0}" == "1" ]]; then
  CONFIG_ARGS+=(--config p/python --config p/javascript)
fi

echo "=================================================================="
echo " KROK 1: Walidacja składni naszych własnych reguł Semgrep"
echo "=================================================================="
"$SEMGREP_BIN" scan --validate --config .semgrep/reguly_kursu.yml --metrics=off

echo ""
echo "=================================================================="
echo " KROK 2: Skan ścisły kodu produkcyjnego (musi mieć 0 błędów!)"
echo "=================================================================="
"$SEMGREP_BIN" scan \
  "${CONFIG_ARGS[@]}" \
  --metrics=off \
  --error \
  backend/app/main.py \
  frontend/app.js
echo "[OK] Główny backend FastAPI i frontend JS mają 0 wykrytych naruszeń Semgrep."

echo ""
echo "=================================================================="
echo " KROK 3: Pełny skan repozytorium -> raport JSON i SARIF"
echo "=================================================================="
# Zapisuję dwa formaty (osobno JSON dla automatyzacji i SARIF dla GitHuba/Forgejo):
"$SEMGREP_BIN" scan \
  "${CONFIG_ARGS[@]}" \
  --metrics=off \
  --exclude ".venv" \
  --exclude ".venv-semgrep" \
  --exclude ".tools" \
  --exclude "dane" \
  --exclude "raporty" \
  --json --output raporty/semgrep.json \
  . >/dev/null || true

"$SEMGREP_BIN" scan \
  "${CONFIG_ARGS[@]}" \
  --metrics=off \
  --exclude ".venv" \
  --exclude ".venv-semgrep" \
  --exclude ".tools" \
  --exclude "dane" \
  --exclude "raporty" \
  --sarif --output raporty/semgrep.sarif \
  . >/dev/null || true

test -s raporty/semgrep.json
test -s raporty/semgrep.sarif

"$SEMGREP_BIN" scan \
  "${CONFIG_ARGS[@]}" \
  --metrics=off \
  --exclude ".venv" \
  --exclude ".venv-semgrep" \
  --exclude ".tools" \
  --exclude "dane" \
  --exclude "raporty" \
  . || true

echo ""
echo "=================================================================="
echo " KROK 4: Jak pomaga tutaj Git (--baseline-commit / git diff)"
echo "=================================================================="
if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  COMMIT_COUNT="$(git rev-list --count HEAD 2>/dev/null || echo 0)"
  BASE_REF="${BASE_REF:-}"

  if [[ -z "$BASE_REF" && "$COMMIT_COUNT" -ge 2 ]]; then
    BASE_REF="HEAD~1"
  fi

  if [[ -n "$BASE_REF" ]] && git rev-parse --verify "$BASE_REF" >/dev/null 2>&1; then
    echo "[INFO] Porównuję bieżący stan względem bazy Git: $BASE_REF"
    echo "[INFO] Stare błędy w plikach demo są ignorowane jako baseline,"
    echo "[INFO] ale każda NOWA podatność wprowadzona od $BASE_REF przerwie skrypt!"
    "$SEMGREP_BIN" scan \
      "${CONFIG_ARGS[@]}" \
      --metrics=off \
      --baseline-commit "$BASE_REF" \
      --exclude ".venv" \
      --exclude ".venv-semgrep" \
      --exclude ".tools" \
      --exclude "dane" \
      --exclude "raporty" \
      --error
    echo "[OK] Brak NOWYCH podatności względem $BASE_REF."
  else
    echo "[INFO] Repozytorium ma na razie pojedynczy commit (brak historii do porównania)."
    echo "[INFO] Po utworzeniu gałęzi lub kolejnego commita uruchom:"
    echo "       BASE_REF=main ./scripts/test_semgrep_z_gitem.sh"
  fi
else
  echo "[INFO] Katalog nie jest jeszcze repozytorium Git (pomijam tryb baseline)."
fi
