#!/usr/bin/env bash
# ==============================================================================
# scripts/pobierz_trivy.sh — Bezpieczne pobranie binarki Trivy z kontrolą SHA-256
# ==============================================================================
# Napisałem ten skrypt pomocniczy, żebyś mógł uruchamiać skaner Trivy zarówno
# na własnym komputerze, jak i w lekkim kontenerze Forgejo Runnera (`linux-amd64`)
# bez potrzeby instalowania całego Dockera.
#
# Co nam daje ten skrypt:
# - Nie wykonuje niezweryfikowanego `curl ... | sh` z internetu.
# - Pobiera oficjalną paczkę `.tar.gz` oraz plik `checksums.txt` z GitHub Releases.
# - Weryfikuje sumę kontrolną SHA-256 przed rozpakowaniem pliku binarnego do `.tools/bin`.
# ==============================================================================

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="$ROOT_DIR/.tools/bin"
mkdir -p "$TOOLS_BIN"

if command -v trivy >/dev/null 2>&1; then
  echo "[OK] Systemowe Trivy jest już dostępne: $(command -v trivy)"
  trivy --version | head -n 2
  exit 0
fi

if [[ -x "$TOOLS_BIN/trivy" ]]; then
  echo "[OK] Lokalne Trivy w .tools/bin jest już gotowe:"
  "$TOOLS_BIN/trivy" --version | head -n 2
  exit 0
fi

ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
  x86_64|amd64) TRIVY_ARCH="Linux-64bit" ;;
  aarch64|arm64) TRIVY_ARCH="Linux-ARM64" ;;
  *)
    echo "[BLAD] Nieobsługiwana architektura: $ARCH_RAW" >&2
    exit 1
    ;;
esac

# Przypinam sprawdzoną wersję lub pobieram najnowszą przez API GitHuba
TRIVY_VERSION="${TRIVY_VERSION:-}"
if [[ -z "$TRIVY_VERSION" ]]; then
  TRIVY_VERSION="$(curl -fsSL https://api.github.com/repos/aquasecurity/trivy/releases/latest \
    | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"].lstrip("v"))')"
fi

ASSET="trivy_${TRIVY_VERSION}_${TRIVY_ARCH}.tar.gz"
CHECKSUMS="trivy_${TRIVY_VERSION}_checksums.txt"
BASE_URL="https://github.com/aquasecurity/trivy/releases/download/v${TRIVY_VERSION}"

TMP_DIR="$(mktemp -d)"
trap 'rm -rf "$TMP_DIR"' EXIT

echo "[INFO] Pobieram Trivy v${TRIVY_VERSION} (${TRIVY_ARCH})..."
curl -fsSL "${BASE_URL}/${ASSET}" -o "${TMP_DIR}/${ASSET}"
curl -fsSL "${BASE_URL}/${CHECKSUMS}" -o "${TMP_DIR}/${CHECKSUMS}"

echo "[INFO] Weryfikuję podpis SHA-256 pobranej paczki..."
(
  cd "$TMP_DIR"
  grep "  ${ASSET}$" "$CHECKSUMS" > single_checksum.txt
  sha256sum -c single_checksum.txt
)

tar -xzf "${TMP_DIR}/${ASSET}" -C "$TOOLS_BIN" trivy
chmod +x "$TOOLS_BIN/trivy"

echo "[OK] Zainstalowałem Trivy w: $TOOLS_BIN/trivy"
"$TOOLS_BIN/trivy" --version | head -n 2
