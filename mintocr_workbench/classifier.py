"""Per-page document template classifier and PDF page-run splitter/merger.

Inspects EVERY page of a PDF before OCR using only tools already guaranteed by
an OCRmyPDF installation on Debian/Ubuntu/Linux Mint (Ghostscript `gs`, Pillow
`python3-pil`, `tesseract-ocr`, and `pikepdf` — zero additional APT packages):

- Detects per-page template type:
  1. `bank-monospace` — Bank statements, monospace/Monotype/Courier/dot-matrix prints
     (detected via financial keywords, IBAN/amount/date density, zebra stripes, thin strokes)
  2. `photo-capture` — Smartphone photos with uneven shadows / lighting gradients
  3. `poor-scan` — Faded/low-contrast photocopies or colored highlighters/stamps
  4. `tables-forms` — Structured tabular layouts & boxed forms
  5. `universal` — Clean office letters and standard mixed text
- Groups consecutive pages sharing the same detected profile into minimal
  contiguous `PageRun` slices so mixed multi-page PDFs get exact per-page
  optimization while homogeneous PDFs run in a single pass with zero splitting.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Callable, Optional, Sequence

from mintocr_workbench.dictionaries import (
    CLEAN_AMOUNT_PATTERN,
    CLEAN_DATE_PATTERN,
    IBAN_CANDIDATE_PATTERN,
)

BANK_STATEMENT_KEYWORDS: tuple[str, ...] = (
    "kontoauszug",
    "buchungstag",
    "buchungsdatum",
    "wertstellung",
    "valuta",
    "kontostand",
    "alter saldo",
    "neuer saldo",
    "saldo",
    "iban",
    "bic",
    "sepa",
    "lastschrift",
    "gutschrift",
    "überweisung",
    "ueberweisung",
    "dauerauftrag",
    "entgeltabschluss",
    "verwendungszweck",
    "mandatsreferenz",
    "girokonto",
    "bank statement",
    "account statement",
    "opening balance",
    "closing balance",
)

TABLE_FORM_KEYWORDS: tuple[str, ...] = (
    "position",
    "einzelpreis",
    "gesamtpreis",
    "menge",
    "mwst",
    "ust-idnr",
    "zwischensumme",
    "rechnungsnummer",
    "subtotal",
    "quantity",
    "unit price",
)


@dataclass(frozen=True)
class PageImageMetrics:
    """Pure-Pillow visual characteristics extracted from a rendered PDF page."""

    width: int
    height: int
    contrast_span: float
    paper_brightness: float
    shadow_gradient: float
    highlighter_ratio: float
    zebra_stripe_score: float
    thin_stroke_ratio: float
    grid_line_score: float


@dataclass(frozen=True)
class PageClassification:
    """Detected optimal OCR preset and rationale for a single 1-indexed PDF page."""

    page_number: int
    preset_id: str
    confidence: float
    reasons: tuple[str, ...]
    metrics: Optional[PageImageMetrics] = None


@dataclass(frozen=True)
class PageRun:
    """Contiguous range of 1-indexed pages sharing the same detected OCR preset."""

    start_page: int
    end_page: int
    preset_id: str
    page_numbers: tuple[int, ...]
    reasons: tuple[str, ...]

    @property
    def label(self) -> str:
        """Human-readable page range label (for example `p.2` or `p.2-5`)."""
        if self.start_page == self.end_page:
            return f"p.{self.start_page}"
        return f"p.{self.start_page}-{self.end_page}"


@dataclass(frozen=True)
class DocumentClassification:
    """Complete per-page classification summary for an entire PDF document."""

    pdf_path: Path
    page_count: int
    pages: tuple[PageClassification, ...]
    runs: tuple[PageRun, ...]

    @property
    def is_mixed(self) -> bool:
        """Return True when different pages require different OCR optimization presets."""
        return len(self.runs) > 1

    @property
    def primary_preset_id(self) -> str:
        """Return the preset of the first run (or `universal` if empty)."""
        return self.runs[0].preset_id if self.runs else "universal"


def _histogram_percentile(histogram: Sequence[int], percentile: float) -> float:
    """Compute a 0..255 percentile directly from a 256-bin grayscale histogram."""
    total = sum(histogram)
    if total <= 0:
        return 255.0
    threshold = total * (percentile / 100.0)
    cumulative = 0
    for intensity, count in enumerate(histogram):
        cumulative += count
        if cumulative >= threshold:
            return float(intensity)
    return 255.0


def analyze_page_image(image: Any) -> PageImageMetrics:
    """Compute C-speed pure-Pillow visual metrics for a single rendered PDF page."""
    from PIL import Image, ImageFilter

    width, height = image.size
    resample = getattr(Image, "Resampling", Image).BILINEAR

    # Downscale to a compact analysis canvas so every page finishes in ~20-40ms
    analysis_w = min(width, 480)
    analysis_h = max(32, int(round(height * (analysis_w / max(1, width)))))
    small_rgb = image.convert("RGB").resize((analysis_w, analysis_h), resample=resample)
    small_gray = small_rgb.convert("L")

    hist = small_gray.histogram()
    p02 = _histogram_percentile(hist, 2.0)
    p90 = _histogram_percentile(hist, 90.0)
    p98 = _histogram_percentile(hist, 98.0)
    contrast_span = max(0.0, p98 - p02)

    # 3x3 tile paper-brightness gradient detects phone capture shadows / uneven lighting
    tile_w = max(8, analysis_w // 3)
    tile_h = max(8, analysis_h // 3)
    tile_papers: list[float] = []
    for row in range(3):
        for col in range(3):
            x0 = col * tile_w
            y0 = row * tile_h
            x1 = analysis_w if col == 2 else (col + 1) * tile_w
            y1 = analysis_h if row == 2 else (row + 1) * tile_h
            crop = small_gray.crop((x0, y0, x1, y1))
            tile_papers.append(_histogram_percentile(crop.histogram(), 95.0))
    shadow_gradient = max(tile_papers) - min(tile_papers) if tile_papers else 0.0

    # Highlighter / pale stamp ratio in HSV
    hsv = small_rgb.convert("HSV")
    _hue, sat_band, val_band = hsv.split()
    sat_bytes = sat_band.tobytes()
    val_bytes = val_band.tobytes()
    total_px = max(1, len(sat_bytes))
    highlighted_px = sum(
        1 for s, v in zip(sat_bytes, val_bytes) if s >= 55 and v >= 155
    )
    highlighter_ratio = highlighted_px / total_px

    # Horizontal zebra-stripe detector (common on bank statements & ledgers):
    # compress horizontally so each row's high-percentile luminance represents row shading
    strip_w = 24
    strip_h = min(analysis_h, 300)
    strip = small_gray.resize((strip_w, strip_h), resample=resample)
    strip_bytes = strip.tobytes()
    row_states: list[int] = []
    for y in range(strip_h):
        row_slice = sorted(strip_bytes[y * strip_w : (y + 1) * strip_w])
        row_bg = row_slice[int(strip_w * 0.78)]
        if 175 <= row_bg <= 238:
            row_states.append(1)  # shaded grey zebra row
        elif row_bg >= 244:
            row_states.append(0)  # bright white row
        else:
            row_states.append(-1)

    transitions = 0
    shaded_rows = 0
    prev_state = -1
    for state in row_states:
        if state == 1:
            shaded_rows += 1
        if state in (0, 1) and prev_state in (0, 1) and state != prev_state:
            transitions += 1
        if state in (0, 1):
            prev_state = state
    shaded_fraction = shaded_rows / max(1, strip_h)
    zebra_stripe_score = (
        min(1.0, transitions / 12.0) if (transitions >= 4 and 0.12 <= shaded_fraction <= 0.75) else 0.0
    )

    # Thin stroke ratio: dark ink pixels adjacent to bright paper (high for thin Monotype/Courier)
    dilated_bright = small_gray.filter(ImageFilter.MaxFilter(3))
    gray_bytes = small_gray.tobytes()
    bright_bytes = dilated_bright.tobytes()
    dark_ink_px = 0
    edge_ink_px = 0
    for g, b in zip(gray_bytes, bright_bytes):
        if g < 165:
            dark_ink_px += 1
            if b >= 200:
                edge_ink_px += 1
    thin_stroke_ratio = (edge_ink_px / dark_ink_px) if dark_ink_px >= 60 else 0.0

    # Gridline detector for structured tables & forms
    grid_w, grid_h = 180, 240
    grid_img = small_gray.resize((grid_w, grid_h), resample=resample)
    grid_bytes = grid_img.tobytes()
    dark_rows = 0
    for y in range(grid_h):
        row_dark = sum(1 for x in range(grid_w) if grid_bytes[y * grid_w + x] < 190)
        if row_dark >= int(grid_w * 0.45):
            dark_rows += 1
    dark_cols = 0
    for x in range(grid_w):
        col_dark = sum(1 for y in range(grid_h) if grid_bytes[y * grid_w + x] < 190)
        if col_dark >= int(grid_h * 0.35):
            dark_cols += 1
    grid_line_score = min(1.0, (dark_rows / 10.0) * 0.6 + (dark_cols / 6.0) * 0.4)

    return PageImageMetrics(
        width=width,
        height=height,
        contrast_span=round(contrast_span, 1),
        paper_brightness=round(p90, 1),
        shadow_gradient=round(shadow_gradient, 1),
        highlighter_ratio=round(highlighter_ratio, 4),
        zebra_stripe_score=round(zebra_stripe_score, 3),
        thin_stroke_ratio=round(thin_stroke_ratio, 3),
        grid_line_score=round(grid_line_score, 3),
    )


def classify_page_from_signals(
    page_number: int,
    metrics: PageImageMetrics,
    probe_text: str = "",
) -> PageClassification:
    """Deterministically route a single page to its optimal OCRmyPDF preset."""
    lowered = probe_text.lower()

    bank_hits = [kw for kw in BANK_STATEMENT_KEYWORDS if kw in lowered]
    table_hits = [kw for kw in TABLE_FORM_KEYWORDS if kw in lowered]
    amount_count = len(CLEAN_AMOUNT_PATTERN.findall(probe_text))
    date_count = len(CLEAN_DATE_PATTERN.findall(probe_text))
    iban_count = len(IBAN_CANDIDATE_PATTERN.findall(probe_text))

    # 1. Bank statements & Monospace/Monotype ledgers
    bank_reasons: list[str] = []
    bank_score = 0.0
    if bank_hits:
        bank_score += min(0.55, 0.25 * len(bank_hits))
        bank_reasons.append(f"bank keywords ({', '.join(bank_hits[:3])})")
    if iban_count >= 1:
        bank_score += 0.35
        bank_reasons.append(f"IBAN detected ({iban_count})")
    if amount_count >= 3:
        bank_score += min(0.35, 0.08 * amount_count)
        bank_reasons.append(f"currency amounts ({amount_count})")
    if date_count >= 2:
        bank_score += min(0.25, 0.07 * date_count)
        bank_reasons.append(f"booking dates ({date_count})")
    if metrics.zebra_stripe_score >= 0.25:
        bank_score += 0.25
        bank_reasons.append(f"zebra table stripes ({metrics.zebra_stripe_score:.2f})")
    if metrics.thin_stroke_ratio >= 0.78 and (amount_count >= 2 or metrics.zebra_stripe_score >= 0.2):
        bank_score += 0.20
        bank_reasons.append(f"thin monospace strokes ({metrics.thin_stroke_ratio:.2f})")

    if bank_score >= 0.55:
        return PageClassification(
            page_number=page_number,
            preset_id="bank-monospace",
            confidence=round(min(0.99, bank_score), 2),
            reasons=tuple(bank_reasons),
            metrics=metrics,
        )

    # 2. Smartphone photos & uneven illumination shadows
    if metrics.shadow_gradient >= 38.0 or (
        metrics.paper_brightness < 205.0 and metrics.shadow_gradient >= 25.0
    ):
        return PageClassification(
            page_number=page_number,
            preset_id="photo-capture",
            confidence=round(min(0.95, 0.65 + (metrics.shadow_gradient / 150.0)), 2),
            reasons=(
                f"uneven shadow gradient ({metrics.shadow_gradient:.0f})",
                f"paper brightness ({metrics.paper_brightness:.0f})",
            ),
            metrics=metrics,
        )

    # 3. Poor scans, faded photocopies, or colored highlighters/stamps
    poor_reasons: list[str] = []
    if metrics.highlighter_ratio >= 0.015:
        poor_reasons.append(f"colored highlighters/stamps ({metrics.highlighter_ratio * 100:.1f}%)")
    if metrics.contrast_span < 135.0:
        poor_reasons.append(f"low contrast span ({metrics.contrast_span:.0f})")
    if metrics.paper_brightness < 190.0:
        poor_reasons.append(f"darkened scan paper ({metrics.paper_brightness:.0f})")
    if poor_reasons:
        return PageClassification(
            page_number=page_number,
            preset_id="poor-scan",
            confidence=0.82,
            reasons=tuple(poor_reasons),
            metrics=metrics,
        )

    # 4. Structured tables & forms
    if metrics.grid_line_score >= 0.25 or (len(table_hits) >= 3 and amount_count >= 2):
        table_reasons: list[str] = []
        if metrics.grid_line_score >= 0.25:
            table_reasons.append(f"table gridlines ({metrics.grid_line_score:.2f})")
        if table_hits:
            table_reasons.append(f"form headers ({', '.join(table_hits[:3])})")
        return PageClassification(
            page_number=page_number,
            preset_id="tables-forms",
            confidence=0.78,
            reasons=tuple(table_reasons),
            metrics=metrics,
        )

    # 5. Standard office document
    return PageClassification(
        page_number=page_number,
        preset_id="universal",
        confidence=0.80,
        reasons=(f"clean office scan (contrast {metrics.contrast_span:.0f})",),
        metrics=metrics,
    )


def group_contiguous_page_runs(
    pages: Sequence[PageClassification],
) -> list[PageRun]:
    """Group consecutive pages sharing the same preset into minimal contiguous slices."""
    if not pages:
        return []

    ordered = sorted(pages, key=lambda item: item.page_number)
    runs: list[PageRun] = []

    current_preset = ordered[0].preset_id
    current_pages: list[int] = [ordered[0].page_number]
    current_reasons: list[str] = list(ordered[0].reasons)

    for page in ordered[1:]:
        if (
            page.preset_id == current_preset
            and page.page_number == current_pages[-1] + 1
        ):
            current_pages.append(page.page_number)
            for reason in page.reasons:
                if reason not in current_reasons:
                    current_reasons.append(reason)
        else:
            runs.append(
                PageRun(
                    start_page=current_pages[0],
                    end_page=current_pages[-1],
                    preset_id=current_preset,
                    page_numbers=tuple(current_pages),
                    reasons=tuple(current_reasons[:4]),
                )
            )
            current_preset = page.preset_id
            current_pages = [page.page_number]
            current_reasons = list(page.reasons)

    runs.append(
        PageRun(
            start_page=current_pages[0],
            end_page=current_pages[-1],
            preset_id=current_preset,
            page_numbers=tuple(current_pages),
            reasons=tuple(current_reasons[:4]),
        )
    )
    return runs


def render_pdf_pages_for_classification(
    pdf_path: Path,
    output_dir: Path,
    *,
    dpi: int = 150,
) -> list[Path]:
    """Render every page of a PDF to PNG files using Ghostscript or pdftoppm."""
    output_dir.mkdir(parents=True, exist_ok=True)
    pdftoppm = shutil.which("pdftoppm")
    gs = shutil.which("gs")

    if pdftoppm:
        prefix = output_dir / "page"
        completed = subprocess.run(
            [pdftoppm, "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            rendered = sorted(output_dir.glob("page-*.png"))
            if rendered:
                return rendered

    if gs:
        pattern = str(output_dir / "page_%04d.png")
        completed = subprocess.run(
            [
                gs,
                "-q",
                "-dSAFER",
                "-dBATCH",
                "-dNOPAUSE",
                "-sDEVICE=png16m",
                f"-r{dpi}",
                f"-sOutputFile={pattern}",
                str(pdf_path),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0:
            return sorted(output_dir.glob("page_*.png"))

    return []


def run_fast_tesseract_probe(
    image_path: Path,
    languages: Sequence[str],
    *,
    tesseract_path: Optional[str] = None,
    env: Optional[dict[str, str]] = None,
    timeout_seconds: int = 15,
) -> str:
    """Run a fast single-page Tesseract probe to detect bank/table text signals."""
    binary = tesseract_path or shutil.which("tesseract")
    if not binary:
        return ""

    lang_arg = "+".join(languages) if languages else "deu+eng"
    command = [binary, str(image_path), "stdout", "-l", lang_arg, "--psm", "3"]
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            env=env,
            check=False,
        )
        return completed.stdout if completed.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def classify_pdf_document(
    pdf_path: Path,
    languages: Sequence[str] = ("deu", "eng"),
    *,
    tesseract_path: Optional[str] = None,
    env: Optional[dict[str, str]] = None,
    dpi: int = 150,
    on_log_line: Optional[Callable[[str], None]] = None,
) -> DocumentClassification:
    """Inspect EVERY page of a PDF and build optimal contiguous page-run routing."""
    try:
        from PIL import Image
    except ImportError:
        fallback_page = PageClassification(
            page_number=1,
            preset_id="universal",
            confidence=0.5,
            reasons=("Pillow unavailable; falling back to universal preset",),
        )
        return DocumentClassification(
            pdf_path=pdf_path,
            page_count=1,
            pages=(fallback_page,),
            runs=tuple(group_contiguous_page_runs([fallback_page])),
        )

    with tempfile.TemporaryDirectory(prefix="mintocr-classify-") as temp_dir_str:
        rendered_pages = render_pdf_pages_for_classification(
            pdf_path, Path(temp_dir_str), dpi=dpi
        )
        if not rendered_pages:
            fallback_page = PageClassification(
                page_number=1,
                preset_id="universal",
                confidence=0.5,
                reasons=("PDF preview renderer unavailable; using universal preset",),
            )
            return DocumentClassification(
                pdf_path=pdf_path,
                page_count=1,
                pages=(fallback_page,),
                runs=tuple(group_contiguous_page_runs([fallback_page])),
            )

        classifications: list[PageClassification] = []
        for idx, page_img_path in enumerate(rendered_pages, start=1):
            with Image.open(page_img_path) as pil_image:
                metrics = analyze_page_image(pil_image)
            probe_text = run_fast_tesseract_probe(
                page_img_path,
                languages,
                tesseract_path=tesseract_path,
                env=env,
            )
            page_cls = classify_page_from_signals(idx, metrics, probe_text)
            classifications.append(page_cls)
            if on_log_line:
                reason_str = "; ".join(page_cls.reasons)
                on_log_line(
                    f"[AUTO] Page {idx}/{len(rendered_pages)} -> {page_cls.preset_id} "
                    f"({int(page_cls.confidence * 100)}%): {reason_str}"
                )

        runs = group_contiguous_page_runs(classifications)
        return DocumentClassification(
            pdf_path=pdf_path,
            page_count=len(classifications),
            pages=tuple(classifications),
            runs=tuple(runs),
        )


def split_pdf_page_range(
    source_pdf: Path,
    target_pdf: Path,
    start_page: int,
    end_page: int,
) -> bool:
    """Extract a 1-indexed inclusive page range into a temporary slice PDF."""
    try:
        import pikepdf  # type: ignore[import-not-found]

        with pikepdf.open(str(source_pdf)) as src, pikepdf.new() as dst:
            for page_index in range(start_page - 1, end_page):
                dst.pages.append(src.pages[page_index])
            dst.save(str(target_pdf))
        return target_pdf.is_file()
    except ImportError:
        pass
    except Exception:
        return False

    gs = shutil.which("gs")
    if not gs:
        return False
    completed = subprocess.run(
        [
            gs,
            "-q",
            "-dSAFER",
            "-dBATCH",
            "-dNOPAUSE",
            "-sDEVICE=pdfwrite",
            f"-dFirstPage={start_page}",
            f"-dLastPage={end_page}",
            f"-sOutputFile={target_pdf}",
            str(source_pdf),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0 and target_pdf.is_file()


def merge_pdf_files(
    source_pdfs: Sequence[Path],
    target_pdf: Path,
    metadata_source: Optional[Path] = None,
) -> bool:
    """Merge OCR-processed slice PDFs back into exact page order."""
    if not source_pdfs:
        return False
    try:
        import pikepdf  # type: ignore[import-not-found]

        with pikepdf.new() as merged:
            for slice_path in source_pdfs:
                with pikepdf.open(str(slice_path)) as part:
                    merged.pages.extend(part.pages)
            if metadata_source is not None and metadata_source.is_file():
                try:
                    with pikepdf.open(str(metadata_source)) as original:
                        for key, val in original.docinfo.items():
                            merged.docinfo[key] = val
                except Exception:
                    pass
            merged.save(str(target_pdf))
        return target_pdf.is_file()
    except ImportError:
        pass
    except Exception:
        return False

    gs = shutil.which("gs")
    if not gs:
        return False
    completed = subprocess.run(
        [
            gs,
            "-q",
            "-dSAFER",
            "-dBATCH",
            "-dNOPAUSE",
            "-sDEVICE=pdfwrite",
            f"-sOutputFile={target_pdf}",
            *(str(path) for path in source_pdfs),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.returncode == 0 and target_pdf.is_file()
