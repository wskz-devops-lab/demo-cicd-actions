#!/usr/bin/env bash
# ==============================================================================
# scripts/install-ci-tools.sh
# Bezpieczne pobranie binarek Trivy oraz Gitleaks z weryfikacją SHA-256
# pod lekki kontener Forgejo Runnera (linux-amd64) oraz GitHub Actions.
# ==============================================================================
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_BIN="$REPO_ROOT/.tools/bin"
mkdir -p "$TOOLS_BIN"

ARCH_RAW="$(uname -m)"
case "$ARCH_RAW" in
  x86_64|amd64)
    TRIVY_ARCH="Linux-64bit"
    GITLEAKS_ARCH="linux_x64"
    ;;
  aarch64|arm64)
    TRIVY_ARCH="Linux-ARM64"
    GITLEAKS_ARCH="linux_arm64"
    ;;
  *)
    echo "[ERROR] Nieobsługiwana architektura: $ARCH_RAW" >&2
    exit 1
    ;;
esac

install_trivy() {
  if command -v trivy >/dev/null 2>&1; then
    ln -sf "$(command -v trivy)" "$TOOLS_BIN/trivy"
    echo "[OK] Systemowe Trivy dostępne: $(command -v trivy)"
    return 0
  fi
  if [[ -x "$TOOLS_BIN/trivy" ]]; then
    echo "[OK] Lokalne Trivy dostępne: $TOOLS_BIN/trivy"
    return 0
  fi

  local ver="${TRIVY_VERSION:-}"
  if [[ -z "$ver" ]]; then
    ver="$(curl -fsSL https://api.github.com/repos/aquasecurity/trivy/releases/latest \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"].lstrip("v"))')"
  fi

  local asset="trivy_${ver}_${TRIVY_ARCH}.tar.gz"
  local checksums="trivy_${ver}_checksums.txt"
  local base_url="https://github.com/aquasecurity/trivy/releases/download/v${ver}"
  local tmp_dir
  tmp_dir="$(mktemp -d)"

  echo "[INFO] Pobieranie Trivy v${ver} (${TRIVY_ARCH})..."
  curl -fsSL "${base_url}/${asset}" -o "${tmp_dir}/${asset}"
  curl -fsSL "${base_url}/${checksums}" -o "${tmp_dir}/${checksums}"

  (
    cd "$tmp_dir"
    grep "  ${asset}$" "$checksums" > single.sha256
    sha256sum -c single.sha256
  )

  tar -xzf "${tmp_dir}/${asset}" -C "$TOOLS_BIN" trivy
  chmod +x "$TOOLS_BIN/trivy"
  rm -rf "$tmp_dir"
  echo "[OK] Zainstalowano Trivy v${ver} -> $TOOLS_BIN/trivy"
}

install_gitleaks() {
  if command -v gitleaks >/dev/null 2>&1; then
    ln -sf "$(command -v gitleaks)" "$TOOLS_BIN/gitleaks"
    echo "[OK] Systemowy Gitleaks dostępny: $(command -v gitleaks)"
    return 0
  fi
  if [[ -x "$TOOLS_BIN/gitleaks" ]]; then
    echo "[OK] Lokalny Gitleaks dostępny: $TOOLS_BIN/gitleaks"
    return 0
  fi

  local ver="${GITLEAKS_VERSION:-}"
  if [[ -z "$ver" ]]; then
    ver="$(curl -fsSL https://api.github.com/repos/gitleaks/gitleaks/releases/latest \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["tag_name"].lstrip("v"))')"
  fi

  local asset="gitleaks_${ver}_${GITLEAKS_ARCH}.tar.gz"
  local checksums="gitleaks_${ver}_checksums.txt"
  local base_url="https://github.com/gitleaks/gitleaks/releases/download/v${ver}"
  local tmp_dir
  tmp_dir="$(mktemp -d)"

  echo "[INFO] Pobieranie Gitleaks v${ver} (${GITLEAKS_ARCH})..."
  curl -fsSL "${base_url}/${asset}" -o "${tmp_dir}/${asset}"
  curl -fsSL "${base_url}/${checksums}" -o "${tmp_dir}/${checksums}"

  (
    cd "$tmp_dir"
    grep "  ${asset}$" "$checksums" > single.sha256
    sha256sum -c single.sha256
  )

  tar -xzf "${tmp_dir}/${asset}" -C "$TOOLS_BIN" gitleaks
  chmod +x "$TOOLS_BIN/gitleaks"
  rm -rf "$tmp_dir"
  echo "[OK] Zainstalowano Gitleaks v${ver} -> $TOOLS_BIN/gitleaks"
}

for tool in "$@"; do
  case "$tool" in
    trivy) install_trivy ;;
    gitleaks) install_gitleaks ;;
    all)
      install_trivy
      install_gitleaks
      ;;
    *)
      echo "Użycie: $0 [trivy|gitleaks|all]" >&2
      exit 1
      ;;
  esac
done
