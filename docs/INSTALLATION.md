# Installation Guide

MintOCR Workbench runs on **Linux Mint 22.3 (Cinnamon)** as well as any modern stable **Debian** (12 Bookworm, 13 Trixie) or **Ubuntu** (22.04 LTS, 24.04 LTS) system using exclusively stable APT repositories.

## 1. Turnkey Script Installation (Recommended)

After cloning the repository, execute the bundled installer:

```bash
chmod +x install.sh
./install.sh
```

By default, `./install.sh` installs the following minimal stable APT packages:

| Package | Role | Category |
| --- | --- | --- |
| `python3` | Runtime (>= 3.10) | Required |
| `python3-gi`, `python3-gi-cairo` | GObject Introspection bindings | Required |
| `python3-pil` | Pillow imaging library for OCRmyPDF preprocessing plugin | Required |
| `gir1.2-gtk-3.0` | Primary GTK3 toolkit (pre-installed on Linux Mint Cinnamon) | Required |
| `ocrmypdf` | Core OCR PDF pipeline | Required |
| `tesseract-ocr` | LSTM OCR engine | Required |
| `tesseract-ocr-deu`, `tesseract-ocr-eng` | Default German and English language models | Required |
| `unpaper` | Scan speckle/border cleanup (`--clean` / `--clean-final`) | Recommended |
| `wngerman`, `wamerican` | Stable German & English system dictionaries for OCR enrichment and sidecar scoring | Recommended |

### Adding Optional GTK4 / libadwaita Support

If you run GNOME or want to try the optional GTK4/libadwaita frontend:

```bash
./install.sh --with-gtk4
```

This adds `gir1.2-gtk-4.0` and `gir1.2-adw-1` from stable repositories without changing the default GTK3 entrypoint. Launch GTK4 explicitly via:

```bash
mintocr-workbench --toolkit gtk4
```

### Enabling High-Accuracy `tessdata_best` Models (User Space)

Debian and Ubuntu ship quantized `tessdata_fast` models by default. To download the official floating-point `tessdata_best` LSTM models into your user directory (`~/.local/share/mintocr-workbench/tessdata_best`) without modifying system APT files:

```bash
./install.sh --with-tessdata-best
```

You can also download or add languages at any time after installation via the **Download tessdata_best** button in the GUI or from the terminal:

```bash
mintocr-workbench --download-tessdata-best deu eng
```

### Customizing OCR Languages

Pass space-separated ISO 639-2/T Tesseract language codes:

```bash
./install.sh --langs "deu eng fra spa"
```

## 2. Installing via Debian Package (`.deb`)

To build and install a native system package managed by `dpkg`/`apt`:

```bash
sudo apt-get update
sudo apt-get install -y debhelper dpkg-dev
./scripts/build-deb.sh
sudo apt-get install -y ../mintocr-workbench_0.4.0-1_all.deb
```

## 3. Verifying Your Installation

```bash
mintocr-workbench --check-system
```

Expected output on Linux Mint 22.3 (Ubuntu 24.04 Noble base):

- `OCRmyPDF: 15.2.0 (/usr/bin/ocrmypdf)`
- `Languages: deu, eng, osd`
- `tessdata_best: deu, eng (~/.local/share/mintocr-workbench/tessdata_best)` (when installed)
- `Dictionaries: deu=ngerman, eng=american-english (user dir: ~/.config/mintocr-workbench/dictionaries)`
- `Pillow plugin: available`
- `unpaper: available`
- `Session: wayland` or `x11`

## 4. Uninstalling

If installed via `./install.sh`:

```bash
./install.sh --uninstall
```

If installed via `.deb`:

```bash
sudo apt-get remove mintocr-workbench
```
