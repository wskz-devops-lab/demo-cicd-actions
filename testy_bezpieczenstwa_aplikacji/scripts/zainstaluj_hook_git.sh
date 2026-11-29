#!/usr/bin/env bash
# ==============================================================================
# scripts/zainstaluj_hook_git.sh — Jednorazowa aktywacja lokalnego hooka pre-commit
# ==============================================================================
# Ustawia `core.hooksPath` na katalog `.githooks/` śledzony w tym repozytorium.
# Dzięki temu każdy w zespole dostaje ten sam lokalny skrypt zabezpieczający.
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

chmod +x .githooks/pre-commit
git config core.hooksPath .githooks
echo "[OK] Aktywowałem hooki Git z katalogu .githooks/ (sprawdzenie przy każdym 'git commit')."
