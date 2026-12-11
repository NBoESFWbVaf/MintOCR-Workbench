#!/usr/bin/env bash
# MintOCR Workbench v0.5.1 turnkey installer for Linux Mint, Debian, and Ubuntu.
# Installs strictly stable APT packages (GTK3-first, optional GTK4/libadwaita,
# Auto-Smart per-page classifier + Pillow plugin, DE/EN dictionaries wngerman + wamerican).

set -euo pipefail

APP_NAME="mintocr-workbench"
APP_ID="io.github.mintocr.Workbench"
PREFIX="/usr/local"
WITH_GTK4=0
WITH_TESSDATA_BEST=0
SKIP_APT=0
UNINSTALL=0
OCR_LANGS=("deu" "eng")
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Install MintOCR Workbench and all required stable Debian/Ubuntu APT dependencies.

Options:
  --with-gtk4           Also install optional GTK4 / libadwaita packages
  --with-tessdata-best  Download official floating-point tessdata_best models into user space
  --langs "deu eng"     Space-separated Tesseract language packs (default: "deu eng")
  --prefix DIR          Installation prefix (default: /usr/local)
  --skip-apt            Skip APT package installation (application files only)
  --uninstall           Remove installed MintOCR Workbench files
  -h, --help            Show this help message and exit
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --with-gtk4)
      WITH_GTK4=1
      shift
      ;;
    --with-tessdata-best)
      WITH_TESSDATA_BEST=1
      shift
      ;;
    --langs)
      shift
      [[ $# -gt 0 ]] || { echo "Error: --langs requires a value." >&2; exit 2; }
      read -r -a OCR_LANGS <<< "$1"
      shift
      ;;
    --prefix)
      shift
      [[ $# -gt 0 ]] || { echo "Error: --prefix requires a directory." >&2; exit 2; }
      PREFIX="$1"
      shift
      ;;
    --skip-apt)
      SKIP_APT=1
      shift
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

SUDO=""
if [[ "${EUID}" -ne 0 ]]; then
  if command -v sudo >/dev/null 2>&1; then
    SUDO="sudo"
  else
    echo "Error: Run as root or install sudo to write to ${PREFIX}." >&2
    exit 1
  fi
fi

INSTALL_LIB="${PREFIX}/lib/${APP_NAME}"
INSTALL_BIN="${PREFIX}/bin/${APP_NAME}"
DESKTOP_DIR="${PREFIX}/share/applications"
ICON_DIR="${PREFIX}/share/icons/hicolor/scalable/apps"

if [[ "${UNINSTALL}" -eq 1 ]]; then
  echo "Removing MintOCR Workbench from ${PREFIX}..."
  ${SUDO} rm -rf "${INSTALL_LIB}"
  ${SUDO} rm -f "${INSTALL_BIN}"
  ${SUDO} rm -f "${DESKTOP_DIR}/${APP_ID}.desktop"
  ${SUDO} rm -f "${ICON_DIR}/${APP_ID}.svg"
  if command -v update-desktop-database >/dev/null 2>&1; then
    ${SUDO} update-desktop-database "${DESKTOP_DIR}" >/dev/null 2>&1 || true
  fi
  echo "Uninstall complete."
  exit 0
fi

if [[ "${SKIP_APT}" -eq 0 ]]; then
  if ! command -v apt-get >/dev/null 2>&1; then
    echo "Error: apt-get not found. This installer targets Debian, Ubuntu, and Linux Mint." >&2
    exit 1
  fi

  APT_PACKAGES=(
    python3
    python3-gi
    python3-gi-cairo
    python3-pil
    gir1.2-gtk-3.0
    ocrmypdf
    tesseract-ocr
    unpaper
    wngerman
    wamerican
  )

  for lang in "${OCR_LANGS[@]}"; do
    APT_PACKAGES+=("tesseract-ocr-${lang}")
  done

  if [[ "${WITH_GTK4}" -eq 1 ]]; then
    APT_PACKAGES+=(gir1.2-gtk-4.0 gir1.2-adw-1)
  fi

  echo "Installing stable APT dependencies: ${APT_PACKAGES[*]}"
  ${SUDO} apt-get update
  ${SUDO} apt-get install -y --no-install-recommends "${APT_PACKAGES[@]}"
fi

echo "Installing application package to ${INSTALL_LIB}..."
${SUDO} rm -rf "${INSTALL_LIB}"
${SUDO} install -d "${INSTALL_LIB}" "${PREFIX}/bin" "${DESKTOP_DIR}" "${ICON_DIR}"
${SUDO} cp -r "${SCRIPT_DIR}/mintocr_workbench" "${INSTALL_LIB}/mintocr_workbench"

${SUDO} tee "${INSTALL_BIN}" >/dev/null <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PYTHONPATH="${INSTALL_LIB}\${PYTHONPATH:+:\$PYTHONPATH}"
exec python3 -m mintocr_workbench "\$@"
EOF
${SUDO} chmod 0755 "${INSTALL_BIN}"

${SUDO} install -m 0644 "${SCRIPT_DIR}/data/${APP_ID}.desktop" "${DESKTOP_DIR}/${APP_ID}.desktop"
${SUDO} install -m 0644 "${SCRIPT_DIR}/data/${APP_ID}.svg" "${ICON_DIR}/${APP_ID}.svg"

if command -v update-desktop-database >/dev/null 2>&1; then
  ${SUDO} update-desktop-database "${DESKTOP_DIR}" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
  ${SUDO} gtk-update-icon-cache -q -t -f "${PREFIX}/share/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Initializing editable DE/EN user dictionaries..."
if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
  sudo -u "${SUDO_USER}" "${INSTALL_BIN}" --init-dictionaries
else
  "${INSTALL_BIN}" --init-dictionaries
fi

if [[ "${WITH_TESSDATA_BEST}" -eq 1 ]]; then
  echo "Downloading high-accuracy tessdata_best models (${OCR_LANGS[*]}) into user space..."
  if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
    sudo -u "${SUDO_USER}" "${INSTALL_BIN}" --download-tessdata-best "${OCR_LANGS[@]}"
  else
    "${INSTALL_BIN}" --download-tessdata-best "${OCR_LANGS[@]}"
  fi
fi

echo "Installation complete. Verifying detected environment:"
if [[ -n "${SUDO_USER:-}" && "${SUDO_USER}" != "root" ]]; then
  sudo -u "${SUDO_USER}" "${INSTALL_BIN}" --check-system || true
else
  "${INSTALL_BIN}" --check-system || true
fi
echo "Launch with: ${APP_NAME} (GTK3 default) or ${APP_NAME} --toolkit gtk4 (optional)"
