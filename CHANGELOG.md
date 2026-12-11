# Changelog

All notable changes to **MintOCR Workbench** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project strictly adheres to [Semantic Versioning 2.0.0](https://semver.org/).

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
