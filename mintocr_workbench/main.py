"""Command-line launcher and toolkit router for MintOCR Workbench.

Defaults to GTK3 (`--toolkit gtk3`) for minimal stable dependencies on Linux Mint
Cinnamon, Debian, and Ubuntu, while supporting `--toolkit gtk4` (or `auto`) when
GTK4/libadwaita packages are installed.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Sequence

from mintocr_workbench import APP_NAME, __version__
from mintocr_workbench.classifier import classify_pdf_document
from mintocr_workbench.core import (
    download_tessdata_best,
    get_builtin_presets,
    probe_system_capabilities,
)
from mintocr_workbench.dictionaries import (
    ensure_user_dictionaries,
    evaluate_text_dictionary_coverage,
)


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser for MintOCR Workbench."""
    parser = argparse.ArgumentParser(
        prog="mintocr-workbench",
        description="Accuracy-focused GTK graphical workbench for OCRmyPDF.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"{APP_NAME} {__version__}",
    )
    parser.add_argument(
        "--toolkit",
        choices=("gtk3", "gtk4", "auto"),
        default="gtk3",
        help="GUI toolkit backend (default: gtk3; optional: gtk4 or auto).",
    )
    parser.add_argument(
        "--check-system",
        action="store_true",
        help="Print detected OCRmyPDF, Tesseract, tessdata_best, and Wayland/X11 status.",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="List built-in OCR accuracy optimization presets and exit.",
    )
    parser.add_argument(
        "--download-tessdata-best",
        nargs="*",
        metavar="LANG",
        help=(
            "Download high-accuracy tessdata_best models into user space "
            "(defaults to: deu eng) and exit."
        ),
    )
    parser.add_argument(
        "--init-dictionaries",
        action="store_true",
        help="Initialize editable DE/EN user dictionaries and OCR patterns in user config.",
    )
    parser.add_argument(
        "--check-dictionary",
        metavar="TXT_FILE",
        help="Score an OCR .txt file against installed DE/EN APT and user dictionaries + IBAN checks.",
    )
    parser.add_argument(
        "--analyze-pdf",
        metavar="PDF_FILE",
        help="Inspect every page of a PDF and print Auto-Smart per-page preset routing.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and launch the requested MintOCR Workbench mode."""
    parser = build_argument_parser()
    args, remaining_args = parser.parse_known_args(argv)

    if args.init_dictionaries:
        seeded = ensure_user_dictionaries()
        print("User dictionaries initialized:")
        for key, file_path in seeded.items():
            print(f"  {key:8s} -> {file_path}")
        return 0

    if args.check_dictionary:
        target = Path(args.check_dictionary)
        if not target.is_file():
            print(f"Error: File not found: {target}", file=sys.stderr)
            return 1
        report = evaluate_text_dictionary_coverage(
            target.read_text(encoding="utf-8", errors="ignore"),
            ["deu", "eng"],
        )
        sources = ", ".join(report.dictionaries_used) or "none"
        print(
            f"Dictionary match: {report.coverage_percent:.1f}% "
            f"({report.matched_words}/{report.total_words} words via {sources})"
        )
        if report.financial and report.financial.is_financial_document:
            fin = report.financial
            print(
                f"Financial check:  {fin.integrity_percent:.1f}% integrity "
                f"(valid IBANs: {fin.valid_ibans}, invalid IBANs: {fin.invalid_ibans}, "
                f"amounts: {fin.currency_amounts}, dates: {fin.dates_found})"
            )
            if fin.suspicious_numeric_tokens:
                print(
                    f"Suspicious numbers: {', '.join(fin.suspicious_numeric_tokens)}"
                )
        if report.unknown_sample:
            print(f"Top unrecognized tokens: {', '.join(report.unknown_sample)}")
        return 0

    if args.analyze_pdf:
        target = Path(args.analyze_pdf)
        if not target.is_file():
            print(f"Error: File not found: {target}", file=sys.stderr)
            return 1
        doc_cls = classify_pdf_document(target, ["deu", "eng"], on_log_line=print)
        print(
            f"Summary: {doc_cls.page_count} page(s), "
            f"{'mixed document' if doc_cls.is_mixed else 'uniform document'} -> "
            + ", ".join(f"{run.label}={run.preset_id}" for run in doc_cls.runs)
        )
        return 0

    if args.download_tessdata_best is not None:
        languages = args.download_tessdata_best or ["deu", "eng"]
        try:
            download_tessdata_best(languages, on_progress=print)
        except (RuntimeError, ValueError) as error:
            print(f"Error: {error}", file=sys.stderr)
            return 1
        return 0

    if args.check_system:
        caps = probe_system_capabilities()
        sys_dicts = ", ".join(
            f"{lang}={path.name}" for lang, path in caps.system_dictionaries
        )
        print(f"{APP_NAME} v{__version__}")
        print(f"Session:       {caps.session_type}")
        print(f"OCRmyPDF:      {caps.version_label} ({caps.ocrmypdf_path or 'missing'})")
        print(f"Tesseract:     {caps.tesseract_path or 'missing'}")
        print(f"Languages:     {', '.join(caps.installed_languages) or 'none detected'}")
        print(
            f"tessdata_best: {', '.join(caps.best_languages) or 'not downloaded'} "
            f"({caps.tessdata_best_dir})"
        )
        print(
            f"Dictionaries:  {sys_dicts or 'user-only'} (user dir: {caps.dictionaries_dir})"
        )
        print(
            f"Pillow plugin: {'available' if caps.has_pillow else 'missing (install python3-pil)'}"
        )
        print(f"unpaper:       {'available' if caps.has_unpaper else 'missing (recommended)'}")
        print(f"pngquant:      {'available' if caps.has_pngquant else 'optional'}")
        return 0 if caps.ocrmypdf_path else 1

    if args.list_presets:
        for preset in get_builtin_presets().values():
            print(f"{preset.preset_id:15s}  {preset.title} — {preset.summary}")
        return 0

    gui_argv = [sys.argv[0], *remaining_args]
    if args.toolkit == "gtk4":
        try:
            from mintocr_workbench.ui_gtk4 import launch_gtk4

            return launch_gtk4(gui_argv)
        except (ImportError, ValueError) as error:
            print(
                f"GTK4/libadwaita unavailable ({error}). Falling back to GTK3...",
                file=sys.stderr,
            )

    if args.toolkit == "auto":
        try:
            from mintocr_workbench.ui_gtk4 import launch_gtk4

            return launch_gtk4(gui_argv)
        except (ImportError, ValueError):
            pass

    from mintocr_workbench.ui_gtk3 import launch_gtk3

    return launch_gtk3(gui_argv)


if __name__ == "__main__":
    raise SystemExit(main())
