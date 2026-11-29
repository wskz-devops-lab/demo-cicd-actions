#!/usr/bin/env bash
# ==============================================================================
# scripts/testuj_workflow_w_kontenerze.sh — Lokalna symulacja runnera Forgejo/GitHub
# ==============================================================================
# Napisałem ten skrypt kontrolny, żeby przed wypchnięciem do Forgejo lub GitHuba
# przetestować w czystym, izolowanym kontenerze Debiana (dokładnie takim, jakiego
# używa nasz runner `linux-amd64` w Forgejo) poprawność kroków z obu workflow CI:
# 1. `01`: czysta instalacja `.venv` z `requirements-security.txt`, Trivy,
#    `uruchom_testy_podstawowe.sh` oraz `test_dast_lokalny.py`.
# 2. `02`: instalacja Semgrepa z `requirements-semgrep.txt` do `.venv-semgrep`
#    oraz `test_semgrep_z_gitem.sh`.
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

echo "=== KROK 1: Walidacja składni YAML we wszystkich plikach .forgejo/ i .github/ ==="
"$ROOT_DIR/.venv/bin/python" - <<'PY'
from pathlib import Path
import yaml

for pattern in (".forgejo/workflows/*.yml", ".github/workflows/*.yml", "compose.yaml", ".semgrep/*.yml"):
    for path in sorted(Path(".").glob(pattern)):
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"Błędny dokument YAML: {path}"
        if "workflows" in str(path):
            assert "jobs" in data, f"Brak sekcji 'jobs' w {path}"
            assert ("on" in data or True in data), f"Brak sekcji wyzwalacza 'on' w {path}"
        print(f"  [OK YAML] {path}")
PY

echo ""
echo "=== KROK 2: Symulacja workflow 01 i 02 Forgejo w świeżym kontenerze debian:bookworm-slim ==="
docker run --rm \
  -v "$ROOT_DIR:/workspace_ro:ro" \
  debian:bookworm-slim \
  bash -euo pipefail -c '
    cp -a /workspace_ro /work
    rm -rf /work/.venv /work/.venv-semgrep /work/.tools /work/raporty /work/dane
    cd /work
    apt-get update -qq
    DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 python3-venv python3-pip curl ca-certificates git >/dev/null

    echo "--- Symulacja workflow 01 (testy bez kontenerów + DAST lokalny) ---"
    python3 -m venv .venv
    .venv/bin/pip install --retries 5 --timeout 30 -q -r requirements-security.txt
    bash scripts/pobierz_trivy.sh
    bash scripts/uruchom_testy_podstawowe.sh
    .venv/bin/python scripts/test_dast_lokalny.py

    echo "--- Symulacja workflow 02 (Semgrep w osobnym środowisku + Git baseline) ---"
    python3 -m venv .venv-semgrep
    .venv-semgrep/bin/pip install --retries 5 --timeout 30 -q -r requirements-semgrep.txt
    bash scripts/test_semgrep_z_gitem.sh

    echo "[OK] Symulacja czystego kontenera Forgejo (Debian Bookworm) zakończona sukcesem!"
  '
