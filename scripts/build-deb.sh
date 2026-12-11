#!/usr/bin/env bash
# Build an unsigned Debian binary package (.deb) for MintOCR Workbench.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if ! command -v dpkg-buildpackage >/dev/null 2>&1; then
  echo "Error: dpkg-buildpackage not found. Install build tools with:" >&2
  echo "  sudo apt-get install -y debhelper dpkg-dev devscripts" >&2
  exit 1
fi

cd "${REPO_ROOT}"
dpkg-buildpackage -us -uc -b
echo "Debian package built in parent directory: $(dirname "${REPO_ROOT}")"
