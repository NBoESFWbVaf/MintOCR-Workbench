"""Toolkit-independent OCRmyPDF optimization core, tessdata_best manager, and runner.

All GUI frontends (GTK3 primary and optional GTK4/libadwaita) delegate directly
to this module so OCR tuning, conflict detection, tessdata_best management, and
subprocess execution stay deterministic and testable using only the Python
standard library.
"""

from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Sequence

from mintocr_workbench.dictionaries import (
    evaluate_text_dictionary_coverage,
    find_system_dictionaries,
    get_dictionaries_dir,
    get_tesseract_config_path,
    write_tesseract_config_file,
)

TESSDATA_BEST_BASE_URL = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main"
)
VALID_LANG_CODE_RE = re.compile(r"^[a-z0-9_]{2,16}$")
SYSTEM_TESSDATA_CANDIDATES = (
    Path("/usr/share/tesseract-ocr/5/tessdata"),
    Path("/usr/share/tesseract-ocr/4.00/tessdata"),
    Path("/usr/share/tessdata"),
)


def get_tessdata_best_dir() -> Path:
    """Return user-space directory for downloaded tessdata_best models."""
    xdg_data_home = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg_data_home) if xdg_data_home else Path.home() / ".local" / "share"
    return base / "mintocr-workbench" / "tessdata_best"


def find_system_tessdata_dir() -> Optional[Path]:
    """Locate the host system's APT-managed Tesseract tessdata directory."""
    for candidate in SYSTEM_TESSDATA_CANDIDATES:
        if candidate.is_dir():
            return candidate
    return None


def list_installed_best_languages(best_dir: Optional[Path] = None) -> tuple[str, ...]:
    """Return sorted language codes backed by real (non-symlink) tessdata_best files."""
    directory = best_dir if best_dir is not None else get_tessdata_best_dir()
    if not directory.is_dir():
        return ()

    languages: list[str] = []
    for entry in directory.iterdir():
        if (
            entry.name.endswith(".traineddata")
            and entry.is_file()
            and not entry.is_symlink()
        ):
            code = entry.stem
            if code != "osd":
                languages.append(code)
    return tuple(sorted(set(languages)))


def sync_system_tessdata_symlinks(
    best_dir: Path,
    system_dir: Optional[Path] = None,
) -> None:
    """Symlink osd.traineddata, configs, and non-overridden system languages into best_dir.

    Tesseract searches only TESSDATA_PREFIX when set. Symlinking system helper
    files ensures `--rotate-pages` (osd.traineddata) and fallback languages keep
    working seamlessly without ever modifying `/usr/share/tesseract-ocr`.
    """
    best_dir.mkdir(parents=True, exist_ok=True)
    source_dir = system_dir if system_dir is not None else find_system_tessdata_dir()
    if source_dir is None or not source_dir.is_dir():
        return

    for entry in source_dir.iterdir():
        target = best_dir / entry.name
        if target.exists() or target.is_symlink():
            # Never overwrite a real downloaded tessdata_best model or existing link.
            continue
        if entry.name in {"osd.traineddata", "configs", "tessconfigs"} or entry.name.endswith(
            ".traineddata"
        ):
            try:
                target.symlink_to(entry)
            except OSError:
                continue


def validate_language_code(lang_code: str) -> str:
    """Validate a Tesseract language code before using it in URLs or file paths."""
    cleaned = lang_code.strip()
    if not VALID_LANG_CODE_RE.match(cleaned):
        raise ValueError(f"Invalid Tesseract language code: {lang_code!r}")
    return cleaned


def download_tessdata_best(
    languages: Sequence[str],
    target_dir: Optional[Path] = None,
    system_dir: Optional[Path] = None,
    on_progress: Optional[Callable[[str], None]] = None,
    timeout_seconds: int = 60,
) -> list[Path]:
    """Download official tessdata_best `.traineddata` models atomically into user space."""
    destination = target_dir if target_dir is not None else get_tessdata_best_dir()
    destination.mkdir(parents=True, exist_ok=True)
    downloaded_paths: list[Path] = []

    for raw_code in languages:
        code = validate_language_code(raw_code)
        filename = f"{code}.traineddata"
        url = f"{TESSDATA_BEST_BASE_URL}/{filename}"
        final_path = destination / filename
        temp_path = destination / f".{filename}.tmp"

        if on_progress:
            on_progress(f"Downloading tessdata_best/{filename}...")

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "MintOCR-Workbench/0.3.0"},
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
                data = response.read()
        except (urllib.error.URLError, OSError) as error:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise RuntimeError(f"Failed to download {url}: {error}") from error

        # Genuine tessdata_best models are multi-megabyte LSTM files; reject tiny HTML errors.
        if len(data) < 64_000:
            raise RuntimeError(
                f"Downloaded payload for {filename} is unexpectedly small ({len(data)} bytes)."
            )

        temp_path.write_bytes(data)
        if final_path.is_symlink():
            final_path.unlink()
        temp_path.replace(final_path)
        downloaded_paths.append(final_path)
        if on_progress:
            size_mb = len(data) / (1024 * 1024)
            on_progress(f"Installed tessdata_best/{filename} ({size_mb:.1f} MB).")

    sync_system_tessdata_symlinks(destination, system_dir=system_dir)
    return downloaded_paths


@dataclass(frozen=True)
class SystemCapabilities:
    """Detected host binaries, tessdata_best models, and display session capabilities."""

    ocrmypdf_path: Optional[str]
    ocrmypdf_version: Optional[tuple[int, int, int]]
    tesseract_path: Optional[str]
    installed_languages: tuple[str, ...]
    has_unpaper: bool
    has_pngquant: bool
    has_jbig2: bool
    session_type: str
    cpu_count: int
    tessdata_best_dir: Path = field(default_factory=get_tessdata_best_dir)
    best_languages: tuple[str, ...] = ()
    dictionaries_dir: Path = field(default_factory=get_dictionaries_dir)
    system_dictionaries: tuple[tuple[str, Path], ...] = ()

    @property
    def system_dictionary_map(self) -> dict[str, Path]:
        """Return detected system APT dictionaries keyed by Tesseract language code."""
        return dict(self.system_dictionaries)

    @property
    def supports_thresholding(self) -> bool:
        """Return True when OCRmyPDF supports --tesseract-thresholding (>= 14.0)."""
        if self.ocrmypdf_version is None:
            return True
        return self.ocrmypdf_version >= (14, 0, 0)

    @property
    def version_label(self) -> str:
        """Format detected OCRmyPDF version as a human-readable string."""
        if self.ocrmypdf_version is None:
            return "not installed"
        major, minor, patch = self.ocrmypdf_version
        return f"{major}.{minor}.{patch}"


@dataclass
class OcrPipelineConfig:
    """Complete OCRmyPDF optimization configuration for a document or batch."""

    preset_id: str = "universal"
    languages: list[str] = field(default_factory=lambda: ["deu", "eng"])
    use_tessdata_best: bool = False
    use_tesseract_config: bool = True
    use_dictionaries: bool = True
    use_system_dictionaries: bool = True
    oversample_dpi: int = 300
    deskew: bool = True
    rotate_pages: bool = True
    rotate_pages_threshold: float = 10.0
    clean: bool = True
    clean_final: bool = False
    remove_background: bool = False
    unpaper_args: str = ""
    tesseract_oem: int = 1
    tesseract_psm: int = 3
    tesseract_thresholding: str = "adaptive-otsu"
    downsample_large_images: bool = False
    output_type: str = "pdfa-2"
    optimize_level: int = 1
    jbig2_lossy: bool = False
    fast_web_view: bool = False
    text_strategy: str = "default"
    jobs: int = 4
    write_sidecar_text: bool = False
    output_suffix: str = "_ocr"


@dataclass(frozen=True)
class OptimizationPreset:
    """Curated OCRmyPDF preset tuned for a specific document category."""

    preset_id: str
    title: str
    summary: str
    config: OcrPipelineConfig


@dataclass(frozen=True)
class ValidationIssue:
    """Actionable warning or blocking error detected in an OCR configuration."""

    severity: str  # "error" or "warning"
    code: str
    message: str


@dataclass(frozen=True)
class JobResult:
    """Outcome of a single OCRmyPDF subprocess execution."""

    input_path: Path
    output_path: Path
    return_code: int
    command: list[str]
    log_output: str
    cancelled: bool = False

    @property
    def succeeded(self) -> bool:
        """Return True when OCRmyPDF completed with exit code 0."""
        return not self.cancelled and self.return_code == 0


def default_worker_jobs() -> int:
    """Select a conservative worker thread count leaving headroom for the desktop."""
    detected_cpus = os.cpu_count() or 2
    return max(1, min(detected_cpus, 8))


def get_builtin_presets() -> dict[str, OptimizationPreset]:
    """Return all six accuracy-tuned OCRmyPDF optimization presets."""
    worker_jobs = default_worker_jobs()
    presets = [
        OptimizationPreset(
            preset_id="universal",
            title="Universal Adaptive",
            summary=(
                "Balanced 300 DPI oversampling, auto-rotation, deskew, unpaper "
                "cleaning, and adaptive Otsu thresholding for mixed office PDFs."
            ),
            config=OcrPipelineConfig(
                preset_id="universal",
                languages=["deu", "eng"],
                oversample_dpi=300,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=10.0,
                clean=True,
                clean_final=False,
                remove_background=False,
                unpaper_args="",
                tesseract_oem=1,
                tesseract_psm=3,
                tesseract_thresholding="adaptive-otsu",
                output_type="pdfa-2",
                optimize_level=1,
                text_strategy="default",
                jobs=worker_jobs,
            ),
        ),
        OptimizationPreset(
            preset_id="poor-scan",
            title="Poor Scans & Skewed Photocopies",
            summary=(
                "Maximum accuracy pipeline: 400 DPI oversampling, Sauvola local "
                "binarization, deskew, clean-final, and background cleanup."
            ),
            config=OcrPipelineConfig(
                preset_id="poor-scan",
                languages=["deu", "eng"],
                oversample_dpi=400,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=5.0,
                clean=True,
                clean_final=True,
                remove_background=False,
                unpaper_args="--no-grayfilter --blurfilter-size 1,1",
                tesseract_oem=1,
                tesseract_psm=3,
                tesseract_thresholding="sauvola",
                output_type="pdfa-2",
                optimize_level=1,
                text_strategy="force-ocr",
                jobs=worker_jobs,
            ),
        ),
        OptimizationPreset(
            preset_id="photo-capture",
            title="Smartphone Photos & Uneven Shadows",
            summary=(
                "Handles shadow gradients and phone captures with Sauvola "
                "binarization, 350 DPI upscaling, and large-image downsampling."
            ),
            config=OcrPipelineConfig(
                preset_id="photo-capture",
                languages=["deu", "eng"],
                oversample_dpi=350,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=6.0,
                clean=True,
                clean_final=False,
                remove_background=False,
                unpaper_args="",
                tesseract_oem=1,
                tesseract_psm=6,
                tesseract_thresholding="sauvola",
                downsample_large_images=True,
                output_type="pdfa-2",
                optimize_level=2,
                text_strategy="default",
                jobs=worker_jobs,
            ),
        ),
        OptimizationPreset(
            preset_id="tables-forms",
            title="Structured Tables & Forms",
            summary=(
                "Preserves gridlines and column alignment with 400 DPI scaling, "
                "grid-safe unpaper masks, and single-column/table page segmentation."
            ),
            config=OcrPipelineConfig(
                preset_id="tables-forms",
                languages=["deu", "eng"],
                oversample_dpi=400,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=12.0,
                clean=True,
                clean_final=False,
                remove_background=False,
                unpaper_args="--no-mask-scan --no-border-scan --no-wipe",
                tesseract_oem=1,
                tesseract_psm=4,
                tesseract_thresholding="otsu",
                output_type="pdfa-2",
                optimize_level=1,
                text_strategy="default",
                jobs=worker_jobs,
            ),
        ),
        OptimizationPreset(
            preset_id="pdfa-archive",
            title="PDF/A Long-Term Archive",
            summary=(
                "ISO-compliant PDF/A-2 archival output with lossless image "
                "preservation, balanced compression, and searchable text sidecar."
            ),
            config=OcrPipelineConfig(
                preset_id="pdfa-archive",
                languages=["deu", "eng"],
                oversample_dpi=300,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=10.0,
                clean=True,
                clean_final=False,
                remove_background=False,
                unpaper_args="",
                tesseract_oem=1,
                tesseract_psm=3,
                tesseract_thresholding="auto",
                output_type="pdfa-2",
                optimize_level=2,
                jbig2_lossy=False,
                fast_web_view=True,
                text_strategy="skip-text",
                jobs=worker_jobs,
                write_sidecar_text=True,
            ),
        ),
        OptimizationPreset(
            preset_id="fast-batch",
            title="High-Throughput Batch Folders",
            summary=(
                "Parallel multi-core processing skipping already searchable "
                "pages while deskewing and oversampling scanned pages."
            ),
            config=OcrPipelineConfig(
                preset_id="fast-batch",
                languages=["deu", "eng"],
                oversample_dpi=300,
                deskew=True,
                rotate_pages=True,
                rotate_pages_threshold=12.0,
                clean=False,
                clean_final=False,
                remove_background=False,
                unpaper_args="",
                tesseract_oem=1,
                tesseract_psm=3,
                tesseract_thresholding="auto",
                output_type="pdfa",
                optimize_level=1,
                fast_web_view=True,
                text_strategy="skip-text",
                jobs=worker_jobs,
            ),
        ),
    ]
    return {preset.preset_id: preset for preset in presets}


def parse_version_tuple(raw_output: str) -> Optional[tuple[int, int, int]]:
    """Extract a semantic (major, minor, patch) version tuple from CLI output."""
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", raw_output)
    if not match:
        return None
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    return (major, minor, patch)


def probe_system_capabilities() -> SystemCapabilities:
    """Inspect installed stable Debian/Ubuntu OCR tools, tessdata_best, and session."""
    ocrmypdf_path = shutil.which("ocrmypdf")
    ocrmypdf_version: Optional[tuple[int, int, int]] = None
    if ocrmypdf_path:
        try:
            completed = subprocess.run(
                [ocrmypdf_path, "--version"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            ocrmypdf_version = parse_version_tuple(
                f"{completed.stdout} {completed.stderr}"
            )
        except (OSError, subprocess.SubprocessError):
            ocrmypdf_version = None

    tesseract_path = shutil.which("tesseract")
    installed_languages: list[str] = []
    if tesseract_path:
        try:
            completed = subprocess.run(
                [tesseract_path, "--list-langs"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            for line in completed.stdout.splitlines():
                stripped = line.strip()
                if stripped and not stripped.lower().startswith("list of available"):
                    installed_languages.append(stripped)
        except (OSError, subprocess.SubprocessError):
            installed_languages = []

    session_type = os.environ.get("XDG_SESSION_TYPE", "unknown").lower()
    if session_type == "unknown" and os.environ.get("WAYLAND_DISPLAY"):
        session_type = "wayland"
    elif session_type == "unknown" and os.environ.get("DISPLAY"):
        session_type = "x11"

    best_dir = get_tessdata_best_dir()
    best_languages = list_installed_best_languages(best_dir)
    system_dicts = tuple(sorted(find_system_dictionaries().items()))

    return SystemCapabilities(
        ocrmypdf_path=ocrmypdf_path,
        ocrmypdf_version=ocrmypdf_version,
        tesseract_path=tesseract_path,
        installed_languages=tuple(sorted(set(installed_languages))),
        has_unpaper=shutil.which("unpaper") is not None,
        has_pngquant=shutil.which("pngquant") is not None,
        has_jbig2=shutil.which("jbig2") is not None,
        session_type=session_type,
        cpu_count=os.cpu_count() or 2,
        tessdata_best_dir=best_dir,
        best_languages=best_languages,
        dictionaries_dir=get_dictionaries_dir(),
        system_dictionaries=system_dicts,
    )


def validate_pipeline_config(
    config: OcrPipelineConfig,
    capabilities: Optional[SystemCapabilities] = None,
) -> list[ValidationIssue]:
    """Validate OCRmyPDF flag combinations, tessdata_best availability, and host packages."""
    issues: list[ValidationIssue] = []

    if not config.languages:
        issues.append(
            ValidationIssue(
                severity="error",
                code="MISSING_LANGUAGE",
                message="Select at least one Tesseract OCR language (for example, deu or eng).",
            )
        )

    if config.clean_final and not config.clean:
        issues.append(
            ValidationIssue(
                severity="error",
                code="CLEAN_FINAL_REQUIRES_CLEAN",
                message="--clean-final requires --clean (unpaper preprocessing) to be enabled.",
            )
        )

    if config.unpaper_args.strip() and not config.clean:
        issues.append(
            ValidationIssue(
                severity="warning",
                code="UNPAPER_ARGS_UNUSED",
                message="Custom --unpaper-args only take effect when --clean is enabled.",
            )
        )

    if config.text_strategy not in {"default", "skip-text", "redo-ocr", "force-ocr"}:
        issues.append(
            ValidationIssue(
                severity="error",
                code="INVALID_TEXT_STRATEGY",
                message=f"Unsupported text strategy: {config.text_strategy}",
            )
        )

    if config.text_strategy == "redo-ocr" and (
        config.deskew or config.clean or config.remove_background
    ):
        issues.append(
            ValidationIssue(
                severity="error",
                code="REDO_OCR_INCOMPATIBLE_PREPROCESSING",
                message=(
                    "--redo-ocr cannot be combined with image-altering options "
                    "(--deskew, --clean, --remove-background). Use --force-ocr or "
                    "disable image modifications."
                ),
            )
        )

    if config.oversample_dpi and not (72 <= config.oversample_dpi <= 600):
        issues.append(
            ValidationIssue(
                severity="error",
                code="INVALID_OVERSAMPLE_DPI",
                message="--oversample DPI must be 0 (disabled) or between 72 and 600.",
            )
        )

    if config.jbig2_lossy and config.optimize_level < 1:
        issues.append(
            ValidationIssue(
                severity="warning",
                code="JBIG2_REQUIRES_OPTIMIZE",
                message="--jbig2-lossy requires --optimize 1 or higher to take effect.",
            )
        )

    if capabilities is not None:
        if config.use_tessdata_best and config.languages:
            missing_best = [
                lang for lang in config.languages if lang not in capabilities.best_languages
            ]
            if missing_best:
                langs_arg = " ".join(missing_best)
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="TESSDATA_BEST_MISSING",
                        message=(
                            f"tessdata_best model(s) not downloaded yet for: {', '.join(missing_best)}. "
                            f"Click 'Download tessdata_best' or run "
                            f"`mintocr-workbench --download-tessdata-best {langs_arg}`."
                        ),
                    )
                )

        if (config.clean or config.clean_final) and not capabilities.has_unpaper:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="UNPAPER_NOT_INSTALLED",
                    message=(
                        "unpaper is not installed. Install it with "
                        "`sudo apt install unpaper` or disable --clean."
                    ),
                )
            )
        if config.tesseract_thresholding != "auto" and not capabilities.supports_thresholding:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    code="THRESHOLDING_UNSUPPORTED",
                    message=(
                        "Detected OCRmyPDF version is older than 14.0; "
                        "--tesseract-thresholding will be omitted automatically."
                    ),
                )
            )
        if capabilities.installed_languages:
            missing_languages = [
                language
                for language in config.languages
                if language not in capabilities.installed_languages
                and language not in capabilities.best_languages
            ]
            if missing_languages:
                packages = " ".join(f"tesseract-ocr-{lang}" for lang in missing_languages)
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="MISSING_TESSERACT_PACK",
                        message=(
                            f"Missing Tesseract language pack(s): {', '.join(missing_languages)}. "
                            f"Install via `sudo apt install {packages}`."
                        ),
                    )
                )

        if (
            config.use_tesseract_config
            and config.use_dictionaries
            and config.use_system_dictionaries
        ):
            dict_pkg_map = {"deu": "wngerman", "eng": "wamerican"}
            missing_dict_pkgs = [
                dict_pkg_map[lang]
                for lang in config.languages
                if lang in dict_pkg_map and lang not in capabilities.system_dictionary_map
            ]
            if missing_dict_pkgs:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        code="SYSTEM_DICTIONARY_MISSING",
                        message=(
                            f"Optional APT system dictionary package(s) not installed: "
                            f"{', '.join(missing_dict_pkgs)}. Install via "
                            f"`sudo apt install {' '.join(missing_dict_pkgs)}` "
                            "(editable user DE/EN dictionaries remain active)."
                        ),
                    )
                )

    return issues


def resolve_output_path(
    input_path: Path,
    output_dir: Optional[Path] = None,
    suffix: str = "_ocr",
) -> Path:
    """Compute a non-destructive output PDF path for an input document."""
    target_directory = output_dir if output_dir is not None else input_path.parent
    return target_directory / f"{input_path.stem}{suffix}.pdf"


def build_ocrmypdf_env(
    config: OcrPipelineConfig,
    capabilities: Optional[SystemCapabilities] = None,
    base_env: Optional[dict[str, str]] = None,
) -> dict[str, str]:
    """Build subprocess environment variables, injecting TESSDATA_PREFIX when active."""
    env = dict(os.environ if base_env is None else base_env)
    if not config.use_tessdata_best:
        env.pop("TESSDATA_PREFIX", None)
        return env

    best_dir = (
        capabilities.tessdata_best_dir
        if capabilities is not None
        else get_tessdata_best_dir()
    )
    available_best = (
        capabilities.best_languages
        if capabilities is not None
        else list_installed_best_languages(best_dir)
    )
    if any(lang in available_best for lang in config.languages):
        sync_system_tessdata_symlinks(best_dir)
        env["TESSDATA_PREFIX"] = str(best_dir)
    else:
        env.pop("TESSDATA_PREFIX", None)
    return env


def build_ocrmypdf_command(
    input_path: Path,
    output_path: Path,
    config: OcrPipelineConfig,
    capabilities: Optional[SystemCapabilities] = None,
    tesseract_config_path: Optional[Path] = None,
) -> list[str]:
    """Build a deterministic, shell-safe OCRmyPDF argument vector."""
    binary = (
        capabilities.ocrmypdf_path
        if capabilities and capabilities.ocrmypdf_path
        else "ocrmypdf"
    )
    command: list[str] = [binary]

    if config.languages:
        command.extend(["-l", "+".join(config.languages)])

    if config.oversample_dpi > 0:
        command.extend(["--oversample", str(config.oversample_dpi)])

    if config.rotate_pages:
        command.append("--rotate-pages")
        command.extend(["--rotate-pages-threshold", f"{config.rotate_pages_threshold:g}"])

    if config.text_strategy == "skip-text":
        command.append("--skip-text")
    elif config.text_strategy == "force-ocr":
        command.append("--force-ocr")
    elif config.text_strategy == "redo-ocr":
        command.append("--redo-ocr")

    allow_image_transforms = config.text_strategy != "redo-ocr"
    if allow_image_transforms:
        if config.deskew:
            command.append("--deskew")
        if config.remove_background:
            command.append("--remove-background")
        if config.clean and (capabilities is None or capabilities.has_unpaper):
            command.append("--clean")
            if config.clean_final:
                command.append("--clean-final")
            if config.unpaper_args.strip():
                command.extend(["--unpaper-args", config.unpaper_args.strip()])

    command.extend(["--tesseract-oem", str(config.tesseract_oem)])
    command.extend(["--tesseract-pagesegmode", str(config.tesseract_psm)])

    if config.use_tesseract_config:
        cfg_path = (
            tesseract_config_path
            if tesseract_config_path is not None
            else get_tesseract_config_path(config.preset_id)
        )
        command.extend(["--tesseract-config", str(cfg_path)])

    if config.tesseract_thresholding != "auto" and (
        capabilities is None or capabilities.supports_thresholding
    ):
        command.extend(["--tesseract-thresholding", config.tesseract_thresholding])

    if config.downsample_large_images:
        command.append("--tesseract-downsample-large-images")

    command.extend(["--output-type", config.output_type])
    command.extend(["--optimize", str(config.optimize_level)])

    if config.jbig2_lossy and config.optimize_level >= 1:
        command.append("--jbig2-lossy")

    if config.fast_web_view:
        command.extend(["--fast-web-view", "1"])

    command.extend(["--jobs", str(max(1, config.jobs))])

    if config.write_sidecar_text:
        sidecar_path = output_path.with_suffix(".txt")
        command.extend(["--sidecar", str(sidecar_path)])

    command.extend([str(input_path), str(output_path)])
    return command


def format_command_preview(
    command: list[str],
    tessdata_prefix: Optional[Path] = None,
) -> str:
    """Format an argument vector (with optional TESSDATA_PREFIX) into a POSIX command."""
    joined = shlex.join(command)
    if tessdata_prefix is not None:
        return f"TESSDATA_PREFIX={shlex.quote(str(tessdata_prefix))} {joined}"
    return joined


def run_ocrmypdf_job(
    input_path: Path,
    output_path: Path,
    config: OcrPipelineConfig,
    capabilities: Optional[SystemCapabilities] = None,
    cancel_event: Optional[threading.Event] = None,
    on_log_line: Optional[Callable[[str], None]] = None,
) -> JobResult:
    """Execute a single OCRmyPDF job with streaming stderr/stdout log capture."""
    generated_cfg_path: Optional[Path] = None
    if config.use_tesseract_config:
        dict_dir = capabilities.dictionaries_dir if capabilities is not None else None
        sys_dicts = capabilities.system_dictionary_map if capabilities is not None else None
        generated_cfg_path = write_tesseract_config_file(
            config.preset_id,
            config.languages,
            use_dictionaries=config.use_dictionaries,
            use_system_dictionaries=config.use_system_dictionaries,
            dictionaries_dir=dict_dir,
            system_dictionaries=sys_dicts,
        )

    command = build_ocrmypdf_command(
        input_path,
        output_path,
        config,
        capabilities,
        tesseract_config_path=generated_cfg_path,
    )
    env = build_ocrmypdf_env(config, capabilities)
    collected_lines: list[str] = []

    if generated_cfg_path is not None and on_log_line:
        on_log_line(f"Using profile Tesseract config: {generated_cfg_path}")
    if "TESSDATA_PREFIX" in env and on_log_line:
        on_log_line(f"Using tessdata_best via TESSDATA_PREFIX={env['TESSDATA_PREFIX']}")

    try:
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env=env,
        )
    except OSError as error:
        message = f"Failed to launch ocrmypdf: {error}"
        if on_log_line:
            on_log_line(message)
        return JobResult(
            input_path=input_path,
            output_path=output_path,
            return_code=127,
            command=command,
            log_output=message,
        )

    assert process.stdout is not None
    cancelled = False
    for raw_line in process.stdout:
        line = raw_line.rstrip("\n")
        collected_lines.append(line)
        if on_log_line:
            on_log_line(line)
        if cancel_event and cancel_event.is_set():
            cancelled = True
            process.terminate()
            break

    return_code = process.wait()

    if return_code == 0 and not cancelled and config.write_sidecar_text:
        sidecar_path = output_path.with_suffix(".txt")
        if sidecar_path.is_file():
            sidecar_text = sidecar_path.read_text(encoding="utf-8", errors="ignore")
            report = evaluate_text_dictionary_coverage(
                sidecar_text,
                config.languages,
                dictionaries_dir=capabilities.dictionaries_dir if capabilities else None,
                system_dictionaries=(
                    capabilities.system_dictionary_map if capabilities else None
                ),
            )
            sources = ", ".join(report.dictionaries_used) or "none"
            summary_line = (
                f"[DICT] Dictionary match: {report.coverage_percent:.1f}% "
                f"({report.matched_words}/{report.total_words} words via {sources})"
            )
            collected_lines.append(summary_line)
            if on_log_line:
                on_log_line(summary_line)
            if report.unknown_sample:
                unknown_line = (
                    f"[DICT] Top unrecognized tokens: {', '.join(report.unknown_sample[:8])}"
                )
                collected_lines.append(unknown_line)
                if on_log_line:
                    on_log_line(unknown_line)

    return JobResult(
        input_path=input_path,
        output_path=output_path,
        return_code=return_code,
        command=command,
        log_output="\n".join(collected_lines),
        cancelled=cancelled,
    )
