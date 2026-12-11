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

Yellow/green/pink highlighters, pale rubber stamps, and faded low-contrast photocopies often degrade Tesseract's line segmentation even with adaptive thresholding. MintOCR Workbench bundles a pure-Pillow OCRmyPDF plugin (`mintocr_workbench/ocrmypdf_plugin.py`) running inside `filter_ocr_image` so the visible PDF page remains completely unaltered while Tesseract receives a clean OCR raster:

- **`--mintocr-suppress-highlighter`**: Uses C-level HSV saturation/value band masking to replace bright colored highlighters and pale stamps with pure white while leaving dark ink strokes intact.
- **`--mintocr-enhance-contrast`**: Stretches faded grayscale histograms (`autocontrast`), deepens mid-tone strokes (`gamma = 1.15`), and applies mild `UnsharpMask` sharpening.

### 9. Automatic Two-Pass Quality Fallback

When enabled (default), MintOCR Workbench scores Pass 1 output against the combined DE/EN dictionaries. If dictionary coverage falls below **75%** (for documents with ≥ 10 recognized words) or yields 0 words, a second pass automatically retries with an escalated profile (`400 DPI`, `sauvola`, `--force-ocr`, `poor-scan` Tesseract config, and the Pillow plugin). Pass 2 replaces Pass 1 **only** when dictionary match measurably improves—ensuring fallback never degrades an already clean page.

## Built-In Preset Matrix

| Preset ID | Target Documents | Oversample | Thresholding | Cleaning | Text Strategy |
| --- | --- | --- | --- | --- | --- |
| `universal` | Mixed office scans | 300 DPI | `adaptive-otsu` | `--clean` | `default` |
| `poor-scan` | Skewed, faded photocopies | 400 DPI | `sauvola` | `--clean --clean-final` | `force-ocr` |
| `photo-capture` | Smartphone shots & shadows | 350 DPI | `sauvola` | `--clean` | `default` |
| `tables-forms` | Spreadsheets, invoices, forms | 400 DPI | `otsu` | Grid-safe `--clean` | `default` |
| `pdfa-archive` | ISO PDF/A-2 archival + `.txt` | 300 DPI | `auto` | `--clean` | `skip-text` |
| `fast-batch` | Large multi-core folders | 300 DPI | `auto` | Off (fast) | `skip-text` |

## Conflict Prevention Rules

MintOCR Workbench enforces OCRmyPDF's flag invariants before execution:

1. `--redo-ocr` cannot be combined with image-mutating options (`--deskew`, `--clean`, `--remove-background`).
2. `--clean-final` requires `--clean` and the `unpaper` binary.
3. `--tesseract-thresholding` is omitted automatically if an older OCRmyPDF (`< 14.0`) is detected on the host.
