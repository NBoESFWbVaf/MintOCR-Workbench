# Changelog

All notable changes to **MintOCR Workbench** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project strictly adheres to [Semantic Versioning 2.0.0](https://semver.org/).

## [0.5.1] - 2026-12-11

### Fixed

- **Eliminated 1-Bit Floyd-Steinberg Dithering & DPI Stripping (`mintocr_workbench/ocrmypdf_plugin.py`):** Fixed a critical regression where converting `"L"` images back to `"1"` applied Pillow's default Floyd-Steinberg dithering up to three times on 1-bit scans, producing speckled noise and 1-character-per-line OCR collapse. `flatten_zebra_and_shadows()` and `enhance_ocr_contrast()` now pass 1-bit scans through untouched, `thicken_thin_strokes()` always outputs 8-bit grayscale (`"L"`), every stage preserves `image.info["dpi"]`, and `flatten_zebra_and_shadows()` widens its morphological background radius (~48 px) with a safe brightness floor (`>= 175`) so dark logos and bold headers never hollow out.
- **Restored Full-Page `PSM 3`, Optimal `350 DPI`, and Valid Tesseract Config (`mintocr_workbench/core.py`, `dictionaries.py`):** Switched `bank-monospace` and `photo-capture` from `PSM 6` back to full-page `PSM 3` so multi-column bank statements with headers/logos never collapse vertically. Tuned `bank-monospace` to `350 DPI` (Tesseract 5 LSTM sweet spot), kept DE/EN DAWGs active while lowering non-dictionary penalties (`0.05`) so IBANs and amounts stay literal, removed invalid `\d+` regex syntax from `patterns.txt`, and made `--mintocr-thicken-strokes` opt-in rather than default.
- **Fixed False `photo-capture` Routing (`mintocr_workbench/classifier.py`):** Raised 3x3 tile paper-brightness estimation from the 85th to the 95th percentile and switched the fast probe from `--psm 6` to `--psm 3` so dark bank banners no longer masquerade as uneven shadows.
- **Added Fragmented-Line Detection & Clean Plugin-Free Pass 2 Recovery (`mintocr_workbench/core.py`, `dictionaries.py`):** Pass 1 now tracks `fragmented_line_ratio` (lines `<= 2` chars). When layout collapse occurs—or whenever a Pass 1 run using Pillow plugins or `bank-monospace` underperforms—Pass 2 automatically strips all Pillow plugins and recovers via clean native Tesseract 5 (`400 DPI`, `PSM 3`, Sauvola, `--force-ocr`).

## [0.5.0] - 2026-12-11

### Added

- **Auto-Smart Per-Page Auto-Detect (`auto-smart`, new default preset):** Inspects **every page** of single-page or mixed multi-page PDFs (`mintocr_workbench/classifier.py`) using already-installed Ghostscript, Pillow, and a fast Tesseract probe (zero new APT packages). Groups consecutive pages sharing the same detected template into minimal contiguous `PageRun` slices, processes each slice with its optimal specialized preset (auto-preferring installed `tessdata_best`), and merges mixed documents back in exact page order via `pikepdf` (with Ghostscript fallback).
- **Bank Statements & Monospace Preset (`bank-monospace`):** Available both as an Auto-Smart target and as a directly selectable preset tuned for Monotype, Courier, OCR-B, and dot-matrix statements: 450 DPI oversampling, `PSM 6`, `preserve_interword_spaces 1`, disabled DAWG over-correction (`load_system_dawg 0`, `load_freq_dawg 0`, `tessedit_enable_dict_correction 0`), and no destructive `unpaper` noise filter so decimal dots, commas, and minus signs remain intact.
- **Extended Pillow Preprocessing Plugin (`mintocr_workbench/ocrmypdf_plugin.py`):**
  - `--mintocr-flatten-background`: C-speed flat-field background normalization removing grey zebra table rows, light watermarks, and uneven shadows on the temporary OCR image only.
  - `--mintocr-thicken-strokes`: Gentle morphological stroke blend (`MinFilter(3)` + `Image.blend`) reinforcing thin Monotype/Courier/dot-matrix stems before binarization.
- **Financial & IBAN Mod-97 Quality Verification (`mintocr_workbench/dictionaries.py`):** Expanded DE/EN banking dictionary terms and patterns plus ISO 13616 Modulo-97 IBAN validation and monospace digit/letter confusion detection (`1.2O4,56`, `DE00...`) integrated into the two-pass quality fallback and `--check-dictionary`.
- **CLI Page Analyzer:** Added `mintocr-workbench --analyze-pdf <file.pdf>` to inspect per-page Auto-Smart routing from the terminal.

## [0.4.0] - 2026-12-11

### Added

- **Pillow OCRmyPDF Preprocessing Plugin (`mintocr_workbench/ocrmypdf_plugin.py`):** Hooks into OCRmyPDF's `filter_ocr_image` stage via `--plugin` so the visible PDF remains visually unaltered while Tesseract receives an enhanced OCR copy:
  - `--mintocr-suppress-highlighter`: C-accelerated HSV saturation/value band masking removes bright yellow/green/pink/cyan highlighters and pale stamps while preserving dark text strokes.
  - `--mintocr-enhance-contrast`: Grayscale autocontrast stretching, subtle stroke gamma lift (`1.15`), and mild `UnsharpMask` sharpening.
- **Automatic Two-Pass Quality Fallback (`enable_quality_fallback`):** Scores Pass 1 recognized text against DE/EN user + APT dictionaries; when coverage drops below 75% (or 0 words are detected), automatically runs Pass 2 at 400 DPI with Sauvola thresholding, `--force-ocr`, and the Pillow plugin, keeping Pass 2 strictly when dictionary match measurably improves.
- Explicit `python3-pil` stable APT dependency in `install.sh` and `debian/control`, Pillow plugin probe in `--check-system`, and native GTK3, GTK4/libadwaita, and Web Workbench controls.

## [0.3.0] - 2026-12-11

### Added

- Profile-specific `--tesseract-config` generation (`~/.config/mintocr-workbench/tesseract-configs/<preset>.cfg`) activating Tesseract system/frequency DAWGs (`load_system_dawg 1`, `load_freq_dawg 1`, `tessedit_enable_dict_correction 1`) plus profile tuning (`preserve_interword_spaces 1` for *Structured Tables & Forms*, `textord_heavy_nr 1` for *Poor Scans* and *Smartphone Photos*).
- Editable German and English user dictionaries (`deu.txt`, `eng.txt`) and OCR patterns (`patterns.txt` for dates, IBANs, and currency amounts) in `~/.config/mintocr-workbench/dictionaries/` passed via `user_words_file` and `user_patterns_file`.
- Authorized stable APT system dictionary integration (`wngerman` and `wamerican` in `install.sh` and `debian/control` `Recommends:`): high-value umlaut/compound terms are merged with a fast per-language cap for Tesseract while full system + user wordlists power automatic post-OCR `.txt` sidecar dictionary coverage scoring.
- CLI options `--init-dictionaries` and `--check-dictionary <file.txt>`, dictionary detection in `--check-system`, and GTK3/GTK4 toggles + *Open Dictionaries* buttons.

## [0.2.0] - 2026-12-11

### Added

- User-space **`tessdata_best`** floating-point LSTM model integration (`~/.local/share/mintocr-workbench/tessdata_best`) invoked exclusively via `TESSDATA_PREFIX` without modifying `/usr/share/tesseract-ocr`.
- Automatic symlink synchronization for `osd.traineddata`, `configs/`, `tessconfigs/`, and non-overridden system `.traineddata` files so `--rotate-pages` and fallback languages always work alongside `tessdata_best`.
- CLI sub-command `mintocr-workbench --download-tessdata-best [LANG ...]` (defaulting to `deu eng`) using only the Python standard library (`urllib.request`) with strict language-code validation and atomic file writes.
- GTK3 and GTK4/libadwaita toggles and one-click background download buttons for `tessdata_best`, plus live `TESSDATA_PREFIX=...` CLI preview and validation warning (`TESSDATA_BEST_MISSING`).
- Turnkey installer option `./install.sh --with-tessdata-best` that downloads models into the invoking desktop user's home directory even when executed under `sudo`.

### Fixed

- Explicitly pinned `gi.require_version("Gdk", "3.0")` in `ui_gtk3.py` and `Adw 1` / `Gdk 4.0` / `Gtk 4.0` in `ui_gtk4.py` to prevent `gi.RepositoryError` namespace collisions on Linux Mint / Debian / Ubuntu hosts with both GTK3 and GTK4 installed.

## [0.1.0] - 2026-12-10

### Added

- Toolkit-independent Python 3 core (`mintocr_workbench.core`) using only the Python standard library.
- Six accuracy-optimized OCRmyPDF presets covering universal scans, poor skewed photocopies, smartphone photos with shadows, structured tables/forms, PDF/A-2 long-term archiving, and parallel batch folder processing.
- Real-time flag conflict validator and host capability prober (`ocrmypdf --version`, `tesseract --list-langs`, `unpaper`, `pngquant`, Wayland/X11 detection).
- Primary **GTK3** graphical interface (`mintocr_workbench.ui_gtk3`) with native active desktop theme inheritance, XDG Desktop Portal file dialogs, drag-and-drop batch queue, live CLI command preview, and cancellable background execution.
- Supplemental **GTK4 / libadwaita** graphical interface (`mintocr_workbench.ui_gtk4`) launched via `--toolkit gtk4` with automatic `Adw.StyleManager` Light/Dark theme tracking.
- Turnkey `install.sh` script installing minimal stable Debian/Ubuntu APT dependencies including `tesseract-ocr-deu` and `tesseract-ocr-eng`, plus `--with-gtk4` and `--uninstall` options.
- Debian packaging metadata (`debian/control`, `debian/rules`, `debian/changelog`, `debian/copyright`) and `scripts/build-deb.sh`.
- GitHub Actions CI/CD workflows (`.github/workflows/ci.yml`, `.github/workflows/release.yml`), Dependabot configuration, issue templates, PR template, `SECURITY.md`, and `CODEOWNERS` modeled on `ocrmypdf/OCRmyPDF/.github`.
- Complete English Markdown documentation (`README.md`, `docs/*.md`, `CONTRIBUTING.md`) and `AGENTS.md` engineering directives.
- Deterministic Python `unittest` suite including static Wayland-safety verification.
