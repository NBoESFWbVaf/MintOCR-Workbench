# Debian Packaging & SemVer Release Guide

MintOCR Workbench builds an architecture-independent (`Architecture: all`) Debian binary package compatible with **Linux Mint 22.3**, **Ubuntu 22.04 / 24.04 LTS**, **Debian 12 (Bookworm)**, and **Debian 13 (Trixie)**.

## Dependency Classification (`debian/control`)

- **`Depends`**: Minimal stable runtime strictly required for GTK3 operation and German/English OCR (`python3 (>= 3.10)`, `python3-gi`, `python3-gi-cairo`, `gir1.2-gtk-3.0`, `ocrmypdf`, `tesseract-ocr`, `tesseract-ocr-deu`, `tesseract-ocr-eng`).
- **`Recommends`**: Tools that significantly improve OCR quality and file compression (`unpaper`, `pngquant`).
- **`Suggests`**: Optional enhancements not pulled by minimal installs (`gir1.2-gtk-4.0`, `gir1.2-adw-1`, `jbig2`).

## Building Locally

```bash
sudo apt-get install -y debhelper dpkg-dev
./scripts/build-deb.sh
dpkg-deb --info ../mintocr-workbench_0.1.0-1_all.deb
dpkg-deb --contents ../mintocr-workbench_0.1.0-1_all.deb
```

## Automated CI/CD (`.github/workflows/`)

Modeled directly on `ocrmypdf/OCRmyPDF/.github`:

- **`ci.yml`**: Runs on every push and pull request inside clean `ubuntu:24.04` (Linux Mint 22.3 base) and `debian:bookworm` containers. Validates `shellcheck`, Python bytecode, GTK3 and GTK4 GI imports, deterministic `unittest` coverage, and `.deb` packaging.
- **`release.yml`**: Triggered on Semantic Versioning tags (`vX.Y.Z`). Verifies the git tag matches `mintocr_workbench.__version__`, builds the `.deb`, generates `SHA256SUMS.txt`, and publishes a GitHub Release.

## Cutting a SemVer Release

1. Update version in `mintocr_workbench/__init__.py`, `pyproject.toml`, `debian/changelog`, and `CHANGELOG.md`.
2. Run `python3 -m unittest discover -s tests -v`.
3. Commit with `chore(release): prepare v0.2.0` and tag:

```bash
git tag -a v0.2.0 -m "Release v0.2.0"
git push origin main --tags
```
