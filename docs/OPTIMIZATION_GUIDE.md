# OCR Accuracy Optimization Guide

Default OCRmyPDF invocations preserve speed and original image fidelity, which can leave significant text recognition accuracy untapped on low-DPI office scans, skewed photocopies, shadowed smartphone captures, or dense tables. MintOCR Workbench configures OCRmyPDF's preprocessing and Tesseract 5 parameters to maximize character and word accuracy.

## Why Each Stage Improves Recognition

### 1. DPI Oversampling (`--oversample 300` / `--oversample 400`)

Tesseract 5's LSTM neural network achieves peak accuracy when capital letters span **30 to 33 pixels** in height. Many office scanners default to 150 or 200 DPI, starving the recognizer of stroke detail on 8–10 pt fonts and footnotes. `--oversample 300` (or `400` for fine print and tables) upscales low-resolution raster pages prior to OCR without altering already high-resolution pages.

### 2. Automatic Orientation & Deskew (`--rotate-pages`, `--deskew`)

Even a 1.5°–3° page tilt degrades Tesseract's baseline detection and causes dropped words or scrambled columns. Combining `--rotate-pages` (with tuned confidence threshold `--rotate-pages-threshold`) and `--deskew` aligns text lines horizontally before segmentation.

### 3. Local Adaptive Thresholding (`--tesseract-thresholding sauvola` / `adaptive-otsu`)

Global Otsu binarization fails on documents with book-gutter shadows, yellowed paper, or smartphone lighting gradients. Tesseract 5 (bundled in Debian 12 and Ubuntu 24.04 / Linux Mint 22.3) supports local adaptive thresholding:

- **`sauvola`**: Best for uneven lighting, shadows, coffee stains, and faded photocopies.
- **`adaptive-otsu`**: Balanced default for mixed office scans.
- **`otsu`**: Crisp, fast global threshold for clean high-contrast forms and tables.

### 4. Artifact Cleaning Without Erasing Table Grids (`--clean`, `--clean-final`, `--unpaper-args`)

- **`--clean`** runs `unpaper` on a temporary OCR image copy, removing speckles, punch holes, and bleed-through while leaving the visible PDF untouched.
- **`--clean-final`** writes the cleaned image into the final PDF (useful for heavily speckled archival scans).
- **Grid-Safe Tables (`--unpaper-args "--no-mask-scan --no-border-scan --no-wipe"`)**: Standard `unpaper` border detection can accidentally erase table edges and outer form cells. The *Structured Tables & Forms* preset passes explicit grid-preserving arguments.

### 5. Multi-Language Ordering (`-l deu+eng`)

Listing the primary document language first (`deu+eng`) biases Tesseract's dictionary and umlaut/ligature scoring toward German while seamlessly recognizing English technical terms.

### 6. Floating-Point `tessdata_best` LSTM Models (`TESSDATA_PREFIX`)

Debian, Ubuntu, and Linux Mint ship 8-bit quantized `tessdata_fast` models by default (`tesseract-ocr-deu`, `tesseract-ocr-eng`). While fast, quantization loses precision on German umlauts (`ä/ö/ü/ß`), serif fonts, ligatures, small footnotes, and degraded scans.

MintOCR Workbench can download the official full floating-point **`tessdata_best`** models into user space (`~/.local/share/mintocr-workbench/tessdata_best`) and pass `TESSDATA_PREFIX` strictly per OCRmyPDF subprocess. Because Tesseract stops searching `/usr/share/tesseract-ocr` when `TESSDATA_PREFIX` is set, MintOCR Workbench automatically symlinks `osd.traineddata`, `configs/`, `tessconfigs/`, and all non-overridden system `.traineddata` files into the user directory so `--rotate-pages` and fallback languages remain 100% functional without touching any system-managed APT files.

### 7. Profile-Specific `--tesseract-config` & Combined DE/EN Dictionaries

MintOCR Workbench generates a tailored Tesseract configuration file in `~/.config/mintocr-workbench/tesseract-configs/<preset>.cfg` and passes it via `--tesseract-config`:

- **DAWG Dictionary Correction:** Enables `load_system_dawg 1`, `load_freq_dawg 1`, and `tessedit_enable_dict_correction 1`.
- **Profile Tuning:** Activates `preserve_interword_spaces 1` for *Structured Tables & Forms* (keeping column alignment intact) and `textord_heavy_nr 1` for *Poor Scans* and *Smartphone Photos* (heavy noise reduction before line detection).
- **Combined Editable DE/EN + APT Dictionaries (`wngerman`, `wamerican`):** Seeds editable `deu.txt`, `eng.txt`, and `patterns.txt` in `~/.config/mintocr-workbench/dictionaries/` (preserving custom edits across updates) and merges a fast, bounded subset of high-value umlaut and compound terms from `/usr/share/dict/ngerman` and `/usr/share/dict/american-english` into `user_words_file` without slowing down per-page recognition.
- **Post-OCR Dictionary Scoring:** Whenever a `.txt` sidecar is generated (or when running `mintocr-workbench --check-dictionary <file.txt>`), the full `wngerman`, `wamerican`, and user wordlists calculate an overall dictionary match percentage and surface the most frequent unrecognized tokens.

### 8. Pillow OCRmyPDF Preprocessing Plugin (`--plugin`)

Yellow/green/pink highlighters, pale rubber stamps, grey zebra table rows on bank statements, and thin Monotype/Courier strokes often degrade Tesseract's line segmentation even with adaptive thresholding. MintOCR Workbench bundles a pure-Pillow OCRmyPDF plugin (`mintocr_workbench/ocrmypdf_plugin.py`) running inside `filter_ocr_image` so the visible PDF page remains completely unaltered while Tesseract receives a clean OCR raster:

- **`--mintocr-suppress-highlighter`**: Uses C-level HSV saturation/value band masking to replace bright colored highlighters and pale stamps with pure white while leaving dark ink strokes intact.
- **`--mintocr-flatten-background`**: Performs C-speed flat-field background normalization (~48 px morphological radius with a `>= 175` brightness floor clamp) to erase alternating grey zebra table stripes, light security watermarks, and uneven shadows without hollowing dark headers or touching 1-bit scans.
- **`--mintocr-thicken-strokes`**: Opt-in gentle morphological reinforcement (`MinFilter(3)` blended at 35% in 8-bit grayscale—never 1-bit dithered) for faint dot-matrix or ultra-thin monospace strokes.
- **`--mintocr-enhance-contrast`**: Stretches faded 8-bit grayscale histograms (`autocontrast`), deepens mid-tone strokes (`gamma = 1.15`), and applies mild `UnsharpMask` sharpening (1-bit scans pass through untouched, and `image.info["dpi"]` is preserved across every stage).

### 9. Automatic Two-Pass Quality Fallback (Dictionary + IBAN Mod-97 + Fragmentation Guard)

When enabled (default), MintOCR Workbench scores Pass 1 output against combined DE/EN dictionaries, structured financial integrity rules (ISO 13616 Modulo-97 IBAN checksums, German/ISO dates, currency amounts, and monospace digit/letter confusions such as `1.2O4,56` or `DE00...`), and line-fragmentation checks (`fragmented_line_ratio >= 55%` lines with `<= 2` characters). If Pass 1 falls below threshold or collapses into single-character lines, Pass 2 automatically retries—and whenever Pass 1 already used Pillow plugins or `bank-monospace`, Pass 2 deliberately strips all Pillow plugins and recovers via clean native Tesseract 5 (`400 DPI`, `PSM 3`, Sauvola, `--force-ocr`). Pass 2 replaces Pass 1 **only** when recognition measurably improves.

### 10. Auto-Smart Per-Page Classification for Mixed Multi-Page PDFs

Real-world scanned batches frequently mix cover letters, monospace bank statements, smartphone receipts, and highlighted contracts inside a single multi-page PDF. The default **`auto-smart`** preset inspects **every page** via Ghostscript, pure Pillow visual metrics (shadow gradients, contrast span, highlighter density, horizontal zebra-row periodicity, thin stroke ratio, gridlines), and a fast Tesseract text probe:

- Homogeneous documents route directly to their optimal single preset with zero splitting overhead.
- Mixed documents are automatically grouped into minimal contiguous page runs, split and processed with each run's optimal preset (auto-preferring installed `tessdata_best`), and merged back in exact original page order via `pikepdf` (with Ghostscript fallback).

## Built-In Preset Matrix

| Preset ID | Target Documents | Oversample | Thresholding | Cleaning | Text Strategy |
| --- | --- | --- | --- | --- | --- |
| `auto-smart` | Any / mixed multi-page PDFs (default) | Per-page | Per-page | Per-page | `default` |
| `bank-monospace` | Bank statements, Courier/Monotype/OCR-B | 350 DPI | `adaptive-otsu` | Off (decimal-safe) + Zebra Flatten | `default` |
| `universal` | Mixed office scans | 300 DPI | `adaptive-otsu` | `--clean` | `default` |
| `poor-scan` | Skewed, faded photocopies | 400 DPI | `sauvola` | `--clean --clean-final` + Pillow | `force-ocr` |
| `photo-capture` | Smartphone shots & shadows | 350 DPI | `sauvola` | `--clean` + Pillow | `default` |
| `tables-forms` | Spreadsheets, invoices, forms | 400 DPI | `otsu` | Grid-safe `--clean` | `default` |
| `pdfa-archive` | ISO PDF/A-2 archival + `.txt` | 300 DPI | `auto` | `--clean` | `skip-text` |
| `fast-batch` | Large multi-core folders | 300 DPI | `auto` | Off (fast) | `skip-text` |

## Conflict Prevention Rules

MintOCR Workbench enforces OCRmyPDF's flag invariants before execution:

1. `--redo-ocr` cannot be combined with image-mutating options (`--deskew`, `--clean`, `--remove-background`).
2. `--clean-final` requires `--clean` and the `unpaper` binary.
3. `--tesseract-thresholding` is omitted automatically if an older OCRmyPDF (`< 14.0`) is detected on the host.
