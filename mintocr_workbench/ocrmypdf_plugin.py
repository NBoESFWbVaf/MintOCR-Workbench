"""OCRmyPDF Pillow preprocessing plugin for MintOCR Workbench.

Loaded by OCRmyPDF via `--plugin <path>/ocrmypdf_plugin.py` and executed inside
OCRmyPDF's `filter_ocr_image` hook so ONLY the temporary OCR image fed to
Tesseract is enhanced while the visible PDF page image remains untouched.

Uses exclusively `python3-pil` (Pillow) from stable Debian/Ubuntu repositories
with C-accelerated channel operations (zero NumPy or OpenCV dependencies):
- HSV highlighter and pale colored stamp suppression (`--mintocr-suppress-highlighter`)
- Adaptive contrast stretching, stroke gamma lift, and mild unsharp masking
  (`--mintocr-enhance-contrast`)
"""

from __future__ import annotations

from typing import Any, Callable

try:
    from ocrmypdf import hookimpl  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - fallback for headless unit tests without ocrmypdf
    def hookimpl(func: Callable[..., Any]) -> Callable[..., Any]:
        return func


HIGHLIGHTER_MIN_SATURATION = 55
HIGHLIGHTER_MIN_VALUE = 155
CONTRAST_CUTOFF_PERCENT = 1
STROKE_GAMMA = 1.15


def build_gamma_lut(gamma: float = STROKE_GAMMA) -> list[int]:
    """Build a 256-entry grayscale lookup table that gently deepens faded text strokes."""
    return [
        max(0, min(255, int(round(((value / 255.0) ** gamma) * 255.0))))
        for value in range(256)
    ]


def suppress_colored_highlights(
    image: Any,
    *,
    min_saturation: int = HIGHLIGHTER_MIN_SATURATION,
    min_value: int = HIGHLIGHTER_MIN_VALUE,
) -> Any:
    """Replace bright saturated highlighter/stamp pixels with white while preserving dark ink.

    Uses Pillow's C-level HSV band split and point masks so a 400 DPI page runs in
    tens of milliseconds without NumPy. Dark text crossing through a yellow highlighter
    or light colored stamp has low Value (`V < min_value`) and stays intact.
    """
    from PIL import Image, ImageChops

    if image.mode not in ("RGB", "RGBA"):
        return image

    rgb = image.convert("RGB")
    hsv = rgb.convert("HSV")
    _hue, saturation, value = hsv.split()

    sat_mask = saturation.point(lambda p: 255 if p >= min_saturation else 0)
    val_mask = value.point(lambda p: 255 if p >= min_value else 0)
    highlight_mask = ImageChops.darker(sat_mask, val_mask)

    white_canvas = Image.new("RGB", rgb.size, (255, 255, 255))
    cleaned_rgb = Image.composite(white_canvas, rgb, highlight_mask)
    if image.mode == "RGBA":
        cleaned_rgba = cleaned_rgb.convert("RGBA")
        cleaned_rgba.putalpha(image.getchannel("A"))
        return cleaned_rgba
    return cleaned_rgb


def enhance_ocr_contrast(
    image: Any,
    *,
    cutoff_percent: int = CONTRAST_CUTOFF_PERCENT,
    gamma: float = STROKE_GAMMA,
) -> Any:
    """Apply grayscale autocontrast, gentle stroke gamma darkening, and mild unsharp mask."""
    from PIL import ImageFilter, ImageOps

    original_mode = image.mode
    grayscale = image.convert("L")
    stretched = ImageOps.autocontrast(grayscale, cutoff=cutoff_percent)
    gamma_adjusted = stretched.point(build_gamma_lut(gamma))
    sharpened = gamma_adjusted.filter(
        ImageFilter.UnsharpMask(radius=1.2, percent=110, threshold=4)
    )
    if original_mode == "L":
        return sharpened
    return sharpened.convert(original_mode)


def preprocess_ocr_image(
    image: Any,
    *,
    enhance_contrast: bool = True,
    suppress_highlighter: bool = False,
) -> Any:
    """Run the configured Pillow preprocessing stages on an OCR page image."""
    processed = image
    if suppress_highlighter:
        processed = suppress_colored_highlights(processed)
    if enhance_contrast:
        processed = enhance_ocr_contrast(processed)
    return processed


@hookimpl
def add_options(parser: Any) -> None:
    """Register MintOCR Workbench preprocessing flags on OCRmyPDF's CLI parser."""
    group = parser.add_argument_group(
        "MintOCR Workbench preprocessing plugin",
        "Pillow-based image enhancements applied exclusively to the OCR copy.",
    )
    group.add_argument(
        "--mintocr-enhance-contrast",
        action="store_true",
        default=False,
        help="Normalize scan contrast, stroke gamma, and sharpness before Tesseract OCR.",
    )
    group.add_argument(
        "--mintocr-suppress-highlighter",
        action="store_true",
        default=False,
        help="Suppress bright colored highlighters and pale stamps while preserving dark text.",
    )


@hookimpl
def filter_ocr_image(page: Any, image: Any) -> Any:
    """OCRmyPDF hook enhancing the temporary OCR image prior to Tesseract recognition."""
    options = getattr(page, "options", None)
    enhance_contrast = bool(getattr(options, "mintocr_enhance_contrast", False))
    suppress_highlighter = bool(getattr(options, "mintocr_suppress_highlighter", False))
    if not (enhance_contrast or suppress_highlighter):
        return image
    return preprocess_ocr_image(
        image,
        enhance_contrast=enhance_contrast,
        suppress_highlighter=suppress_highlighter,
    )
