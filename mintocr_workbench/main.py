"""Command-line launcher and toolkit router for MintOCR Workbench.

Defaults to GTK3 (`--toolkit gtk3`) for minimal stable dependencies on Linux Mint
Cinnamon, Debian, and Ubuntu, while supporting `--toolkit gtk4` (or `auto`) when
GTK4/libadwaita packages are installed.
"""

from __future__ import annotations

import argparse
import sys
from typing import Sequence

from mintocr_workbench import APP_NAME, __version__
from mintocr_workbench.core import get_builtin_presets, probe_system_capabilities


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
        help="Print detected OCRmyPDF, Tesseract, unpaper, and Wayland/X11 status.",
    )
    parser.add_argument(
        "--list-presets",
        action="store_true",
        help="List built-in OCR accuracy optimization presets and exit.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Parse CLI arguments and launch the requested MintOCR Workbench mode."""
    parser = build_argument_parser()
    args, remaining_args = parser.parse_known_args(argv)

    if args.check_system:
        caps = probe_system_capabilities()
        print(f"{APP_NAME} v{__version__}")
        print(f"Session:   {caps.session_type}")
        print(f"OCRmyPDF:  {caps.version_label} ({caps.ocrmypdf_path or 'missing'})")
        print(f"Tesseract: {caps.tesseract_path or 'missing'}")
        print(f"Languages: {', '.join(caps.installed_languages) or 'none detected'}")
        print(f"unpaper:   {'available' if caps.has_unpaper else 'missing (recommended)'}")
        print(f"pngquant:  {'available' if caps.has_pngquant else 'optional'}")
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
