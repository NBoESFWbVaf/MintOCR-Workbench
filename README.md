# MintOCR Workbench

**Version:** `0.5.1` (Semantic Versioning 2.0.0)  
**Primary Test System:** Linux Mint 22.3 (Cinnamon)  
**Supported Distributions:** Debian 12 (Bookworm), Debian 13 (Trixie), Ubuntu 22.04/24.04 LTS, Linux Mint 22.x  
**Display Servers:** Native **Wayland** and **X11**

MintOCR Workbench is an accuracy-focused graphical application for [OCRmyPDF](https://github.com/ocrmypdf/OCRmyPDF). It is designed **GTK3-first** (with an optional **GTK4 / libadwaita** frontend) using exclusively packages from stable Debian and Ubuntu repositories—zero PyPI packages, zero PPAs, and zero Flatpak/Snap overhead.

## Key Capabilities

- **Auto-Smart Per-Page Auto-Detect (Default Preset):** Inspects **every page** of single-page or mixed multi-page PDFs (using already-installed Ghostscript, Pillow, and Tesseract — zero extra APT packages) and automatically routes each contiguous page range to its optimal pipeline (*Bank Statements & Monospace*, *Smartphone Photos*, *Poor Scans*, *Structured Tables*, or *Universal Adaptive*), splitting and re-merging mixed PDFs seamlessly.
- **Bank Statements & Monospace Optimization (`bank-monospace`):** Dedicated pipeline for Monotype, Courier, OCR-B, and dot-matrix statements combining 350 DPI (LSTM optimal), full-page `PSM 3`, active DE/EN DAWGs with low non-dictionary penalties (`0.05`) so IBANs and amounts stay literal, decimal-safe processing (no `unpaper` noise wipe), safe Pillow zebra-row flattening (`--mintocr-flatten-background`, preserving 1-bit scans and DPI metadata), opt-in thin-stroke reinforcement (`--mintocr-thicken-strokes`), and ISO 13616 IBAN Modulo-97 verification.
- **Accuracy-Maximized OCR Pipelines:** Eight curated presets (*Auto-Smart*, *Bank Statements & Monospace*, *Universal Adaptive*, *Poor Scans & Skewed Photocopies*, *Smartphone Photos & Uneven Shadows*, *Structured Tables & Forms*, *PDF/A Long-Term Archive*, *High-Throughput Batch Folders*) tuning oversampling DPI, deskew, rotation, grid-safe `unpaper` cleaning, and Tesseract 5 local adaptive binarization (`sauvola`, `adaptive-otsu`, `otsu`).
- **Pillow OCRmyPDF Preprocessing Plugin & Two-Pass Quality Fallback:** Enhances only the OCR raster copy (leaving the visible PDF untouched, preserving 1-bit scans and DPI metadata) with HSV highlighter/stamp suppression, zebra-row/shadow flattening, opt-in thin monospace stroke reinforcement, and contrast/gamma normalization, backed by an automatic two-pass fallback checking DE/EN dictionary match (< 75%), IBAN/numeric integrity, and fragmented single-character-line collapse (escaping cleanly to plugin-free native Tesseract 5 when Pass 1 used Pillow filters).
- **Profile `--tesseract-config` & Combined DE/EN Dictionaries:** Generates profile-tuned Tesseract configs (`preserve_interword_spaces`, `textord_heavy_nr`, DAWG dictionary correction) backed by editable German/English user dictionaries (`deu.txt`, `eng.txt`, `patterns.txt`) combined with stable APT dictionaries (`wngerman`, `wamerican`) for bounded compound enrichment and post-OCR dictionary match scoring.
- **Floating-Point `tessdata_best` Models (User Space):** Optional download and activation of official Tesseract floating-point LSTM models in `~/.local/share/mintocr-workbench/tessdata_best` via `TESSDATA_PREFIX`, automatically symlinking `osd.traineddata` and system configs without ever modifying `/usr/share/tesseract-ocr`.
- **Active Desktop Theme Synchronization:** Automatically inherits the user's active Light or Dark desktop theme via `Gtk.Settings` (GTK3) and `Adw.StyleManager` (GTK4/libadwaita) without hardcoded color overrides.
- **Native Wayland & X11 Compatibility:** Uses XDG Desktop Portal file dialogs (`Gtk.FileChooserNative`), native GTK clipboard and drag-and-drop, and matching Freedesktop Application ID (`io.github.mintocr.Workbench`) with zero X11-only API calls.
- **Minimal Stable Dependencies:** Core GTK3 installation requires only `python3`, `python3-gi`, `python3-gi-cairo`, `python3-pil`, `gir1.2-gtk-3.0`, `ocrmypdf`, `tesseract-ocr`, `tesseract-ocr-deu`, `tesseract-ocr-eng`, plus recommended `unpaper`, `wngerman`, and `wamerican`.
- **Conflict & Distro Compatibility Guard:** Automatically validates mutually exclusive OCRmyPDF flags (such as `--redo-ocr` vs `--deskew`/`--clean`) and adapts to the host's installed `ocrmypdf` version.

## Quick Installation

Clone the repository and run the turnkey installer:

```bash
git clone <your-repository-url> mintocr-workbench
cd mintocr-workbench
chmod +x install.sh
./install.sh
```

`install.sh` automatically installs all required stable APT packages including German (`tesseract-ocr-deu`) and English (`tesseract-ocr-eng`) Tesseract language data, registers the application launcher, and runs a system verification check.

### Optional Installer Flags

```bash
# Install with high-accuracy floating-point tessdata_best models (deu + eng)
./install.sh --with-tessdata-best

# Install with optional GTK4 / libadwaita frontend support
./install.sh --with-gtk4

# Customize Tesseract language packs
./install.sh --langs "deu eng fra"

# Remove installed application files
./install.sh --uninstall
```

## Launching

```bash
# Launch primary GTK3 interface (default)
mintocr-workbench

# Launch optional GTK4 / libadwaita interface
mintocr-workbench --toolkit gtk4

# Download or refresh floating-point tessdata_best models in user space
mintocr-workbench --download-tessdata-best deu eng

# Initialize editable DE/EN user dictionaries and patterns
mintocr-workbench --init-dictionaries

# Score an OCR sidecar text file against DE/EN APT + user dictionaries + IBAN Mod-97 checks
mintocr-workbench --check-dictionary document_ocr.txt

# Inspect every page of a PDF and preview Auto-Smart per-page routing
mintocr-workbench --analyze-pdf mixed_scan.pdf

# Inspect host binaries, languages, tessdata_best models, dictionaries, and Wayland/X11 session
mintocr-workbench --check-system
```

## Documentation

- [Installation Guide](docs/INSTALLATION.md) — APT dependencies, `./install.sh` options, and `.deb` installation
- [OCR Optimization Guide](docs/OPTIMIZATION_GUIDE.md) — How each preset and preprocessing flag maximizes recognition accuracy
- [Architecture & Wayland Design](docs/ARCHITECTURE.md) — Shared Python core, GTK3-first + GTK4/libadwaita layering, and theming
- [Debian Packaging & Release Guide](docs/PACKAGING_DEBIAN.md) — Building `.deb` packages and SemVer GitHub releases
- [Changelog](CHANGELOG.md) — Semantic Versioning release history
- [Contributing](CONTRIBUTING.md) — Commit conventions, testing, and review checklist
- [Engineering Directives](AGENTS.md) — Binding development and quality rules

## License

Released under the [MIT License](LICENSE).
