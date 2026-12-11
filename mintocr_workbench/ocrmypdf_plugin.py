"""OCRmyPDF Pillow preprocessing plugin for MintOCR Workbench.

Loaded by OCRmyPDF via `--plugin <path>/ocrmypdf_plugin.py` and executed inside
OCRmyPDF's `filter_ocr_image` hook so ONLY the temporary OCR image fed to
Tesseract is enhanced while the visible PDF page image remains untouched.

Safety guarantees:
- NEVER converts grayscale back to 1-bit (`mode == "1"`) via Floyd-Steinberg
  dithering, which would otherwise destroy 1-bit scans with speckled noise.
- Always preserves `image.info["dpi"]` metadata so Tesseract knows exact DPI.
- Clamps background estimation floor (`>= 175`) and uses a wide morphological
  radius (~48 px) so bold headings, logos, and dark ink can never be hollowed out.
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
THIN_STROKE_BLEND_ALPHA = 0.35
BACKGROUND_FLOOR_MIN = 175


def _preserve_metadata(source: Any, target: Any) -> Any:
    """Copy DPI metadata from source PIL image to transformed output image."""
    source_info = getattr(source, "info", None)
    if isinstance(source_info, dict) and "dpi" in source_info:
        target.info["dpi"] = source_info["dpi"]
    return target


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
    """Replace bright saturated highlighter/stamp pixels with white while preserving dark ink."""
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
        return _preserve_metadata(image, cleaned_rgba)
    return _preserve_metadata(image, cleaned_rgb)


def flatten_zebra_and_shadows(image: Any) -> Any:
    """Flatten grey zebra table rows, light watermarks, and uneven shadows safely.

    Already-binarized 1-bit scans (`mode == "1"`) have no grey zebra rows or
    shadows and are returned untouched to avoid destructive dithering. For
    grayscale/color pages, uses a wide morphological background estimate clamped
    at `>= 175` so bold letters and dark logos can never be hollowed out.
    """
    from PIL import Image, ImageChops, ImageFilter

    if image.mode == "1":
        return image

    grayscale = image.convert("L")
    width, height = grayscale.size
    if width < 32 or height < 32:
        return image

    small_w = max(16, width // 8)
    small_h = max(16, height // 8)
    resample = getattr(Image, "Resampling", Image).BILINEAR

    bg_estimate = grayscale.resize((small_w, small_h), resample=resample)
    bg_estimate = bg_estimate.filter(ImageFilter.MaxFilter(7))
    bg_estimate = bg_estimate.filter(ImageFilter.MaxFilter(7))
    bg_estimate = bg_estimate.filter(ImageFilter.GaussianBlur(radius=1.0))
    bg_full = bg_estimate.resize((width, height), resample=resample)

    # Clamp background floor so dark headers, boxes, and thick strokes never invert to white
    bg_safe = bg_full.point(lambda p: p if p >= BACKGROUND_FLOOR_MIN else BACKGROUND_FLOOR_MIN)
    flattened = ImageChops.add(grayscale, ImageChops.invert(bg_safe))
    return _preserve_metadata(image, flattened)


def thicken_thin_strokes(
    image: Any,
    *,
    blend_alpha: float = THIN_STROKE_BLEND_ALPHA,
) -> Any:
    """Gently reinforce thin Monotype, Courier, and dot-matrix strokes before binarization.

    Always outputs 8-bit grayscale (`L`) rather than dithered 1-bit (`1`) so
    Tesseract's adaptive thresholding binarizes cleanly once without speckles.
    """
    from PIL import Image, ImageFilter

    grayscale = image.convert("L")
    reinforced = grayscale.filter(ImageFilter.MinFilter(3))
    blended = Image.blend(grayscale, reinforced, max(0.0, min(1.0, blend_alpha)))
    return _preserve_metadata(image, blended)


def enhance_ocr_contrast(
    image: Any,
    *,
    cutoff_percent: int = CONTRAST_CUTOFF_PERCENT,
    gamma: float = STROKE_GAMMA,
) -> Any:
    """Apply grayscale autocontrast, gentle stroke gamma darkening, and mild unsharp mask.

    Returns 1-bit scans untouched and outputs 8-bit grayscale (`L`) with DPI
    metadata preserved so Floyd-Steinberg dithering is never triggered.
    """
    from PIL import ImageFilter, ImageOps

    if image.mode == "1":
        return image

    grayscale = image.convert("L")
    stretched = ImageOps.autocontrast(grayscale, cutoff=cutoff_percent)
    gamma_adjusted = stretched.point(build_gamma_lut(gamma))
    sharpened = gamma_adjusted.filter(
        ImageFilter.UnsharpMask(radius=1.0, percent=85, threshold=6)
    )
    return _preserve_metadata(image, sharpened)


def preprocess_ocr_image(
    image: Any,
    *,
    enhance_contrast: bool = True,
    suppress_highlighter: bool = False,
    flatten_background: bool = False,
    thicken_strokes: bool = False,
) -> Any:
    """Run the configured Pillow preprocessing stages on an OCR page image."""
    processed = image
    if suppress_highlighter:
        processed = suppress_colored_highlights(processed)
    if flatten_background:
        processed = flatten_zebra_and_shadows(processed)
    if thicken_strokes:
        processed = thicken_thin_strokes(processed)
    if enhance_contrast:
        processed = enhance_ocr_contrast(processed)
    return _preserve_metadata(image, processed)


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
    group.add_argument(
        "--mintocr-flatten-background",
        action="store_true",
        default=False,
        help="Flatten grey zebra table rows, watermarks, and uneven shadows before OCR.",
    )
    group.add_argument(
        "--mintocr-thicken-strokes",
        action="store_true",
        default=False,
        help="Gently reinforce thin Monotype, Courier, and dot-matrix strokes before OCR.",
    )


@hookimpl
def filter_ocr_image(page: Any, image: Any) -> Any:
    """OCRmyPDF hook enhancing the temporary OCR image prior to Tesseract recognition."""
    options = getattr(page, "options", None)
    enhance_contrast = bool(getattr(options, "mintocr_enhance_contrast", False))
    suppress_highlighter = bool(getattr(options, "mintocr_suppress_highlighter", False))
    flatten_background = bool(getattr(options, "mintocr_flatten_background", False))
    thicken_strokes = bool(getattr(options, "mintocr_thicken_strokes", False))
    if not (
        enhance_contrast
        or suppress_highlighter
        or flatten_background
        or thicken_strokes
    ):
        return image
    return preprocess_ocr_image(
        image,
        enhance_contrast=enhance_contrast,
        suppress_highlighter=suppress_highlighter,
        flatten_background=flatten_background,
        thicken_strokes=thicken_strokes,
    )
