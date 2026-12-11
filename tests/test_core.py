"""Deterministic unit tests for MintOCR Workbench core and Wayland safety."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from mintocr_workbench import APP_ID, __version__
from mintocr_workbench.core import (
    OcrPipelineConfig,
    SystemCapabilities,
    build_ocrmypdf_command,
    format_command_preview,
    get_builtin_presets,
    parse_version_tuple,
    resolve_output_path,
    validate_pipeline_config,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCorePipeline(unittest.TestCase):
    """Verify SemVer metadata, preset validity, and OCRmyPDF argument generation."""

    def test_semver_and_freedesktop_app_id(self) -> None:
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")
        self.assertEqual(APP_ID, "io.github.mintocr.Workbench")

    def test_all_builtin_presets_are_valid_without_errors(self) -> None:
        capabilities = SystemCapabilities(
            ocrmypdf_path="/usr/bin/ocrmypdf",
            ocrmypdf_version=(15, 2, 0),
            tesseract_path="/usr/bin/tesseract",
            installed_languages=("deu", "eng"),
            has_unpaper=True,
            has_pngquant=True,
            has_jbig2=False,
            session_type="wayland",
            cpu_count=4,
        )
        presets = get_builtin_presets()
        self.assertGreaterEqual(len(presets), 6)

        for preset_id, preset in presets.items():
            issues = validate_pipeline_config(preset.config, capabilities)
            blocking = [issue for issue in issues if issue.severity == "error"]
            self.assertEqual(blocking, [], f"Preset {preset_id} failed validation: {blocking}")

            cmd = build_ocrmypdf_command(
                Path("scan.pdf"), Path("scan_ocr.pdf"), preset.config, capabilities
            )
            self.assertEqual(cmd[0], "/usr/bin/ocrmypdf")
            self.assertIn("-l", cmd)
            self.assertIn("deu+eng", cmd)

    def test_redo_ocr_rejects_image_transforms(self) -> None:
        config = OcrPipelineConfig(text_strategy="redo-ocr", deskew=True, clean=True)
        issues = validate_pipeline_config(config)
        codes = {issue.code for issue in issues}
        self.assertIn("REDO_OCR_INCOMPATIBLE_PREPROCESSING", codes)

    def test_clean_final_requires_clean(self) -> None:
        config = OcrPipelineConfig(clean=False, clean_final=True)
        issues = validate_pipeline_config(config)
        codes = {issue.code for issue in issues}
        self.assertIn("CLEAN_FINAL_REQUIRES_CLEAN", codes)

    def test_legacy_ocrmypdf_omits_thresholding_flag(self) -> None:
        legacy_caps = SystemCapabilities(
            ocrmypdf_path="/usr/bin/ocrmypdf",
            ocrmypdf_version=(13, 4, 0),
            tesseract_path="/usr/bin/tesseract",
            installed_languages=("deu", "eng"),
            has_unpaper=True,
            has_pngquant=False,
            has_jbig2=False,
            session_type="x11",
            cpu_count=4,
        )
        config = OcrPipelineConfig(tesseract_thresholding="sauvola")
        command = build_ocrmypdf_command(
            Path("in.pdf"), Path("out.pdf"), config, legacy_caps
        )
        self.assertNotIn("--tesseract-thresholding", command)

    def test_command_preview_quotes_spaces_safely(self) -> None:
        config = OcrPipelineConfig(languages=["deu", "eng"], oversample_dpi=400)
        command = build_ocrmypdf_command(
            Path("My Invoice 2026.pdf"),
            resolve_output_path(Path("My Invoice 2026.pdf")),
            config,
        )
        preview = format_command_preview(command)
        self.assertIn("'My Invoice 2026.pdf'", preview)
        self.assertIn("'My Invoice 2026_ocr.pdf'", preview)

    def test_parse_version_tuple(self) -> None:
        self.assertEqual(parse_version_tuple("15.2.0+dfsg1-1"), (15, 2, 0))
        self.assertEqual(parse_version_tuple("14.0.1"), (14, 0, 1))
        self.assertIsNone(parse_version_tuple("unknown"))

    def test_ui_modules_contain_no_x11_only_apis(self) -> None:
        """Ensure Wayland compatibility by forbidding X11-only APIs in GTK modules."""
        forbidden_patterns = (
            r"\bGdkX11\b",
            r"GDK_BACKEND=x11",
            r"\bxclip\b",
            r"\bxdotool\b",
            r"\.move\s*\(",
        )
        for filename in ("ui_gtk3.py", "ui_gtk4.py"):
            source = (REPO_ROOT / "mintocr_workbench" / filename).read_text(encoding="utf-8")
            for pattern in forbidden_patterns:
                self.assertIsNone(
                    re.search(pattern, source),
                    f"Forbidden X11-only pattern {pattern!r} found in {filename}",
                )

    def test_ui_modules_pin_gdk_and_gtk_versions_before_import(self) -> None:
        """Prevent PyGI Gdk 4.0/3.0 mismatch when both GTK3 and GTK4 exist on host."""
        expectations = (
            ("ui_gtk3.py", ('gi.require_version("Gdk", "3.0")', 'gi.require_version("Gtk", "3.0")')),
            (
                "ui_gtk4.py",
                (
                    'gi.require_version("Adw", "1")',
                    'gi.require_version("Gdk", "4.0")',
                    'gi.require_version("Gtk", "4.0")',
                ),
            ),
        )
        for filename, required_pins in expectations:
            source = (REPO_ROOT / "mintocr_workbench" / filename).read_text(encoding="utf-8")
            import_index = source.index("from gi.repository import")
            for pin in required_pins:
                self.assertIn(pin, source, f"Missing {pin} in {filename}")
                self.assertLess(
                    source.index(pin),
                    import_index,
                    f"{pin} must appear before `from gi.repository import` in {filename}",
                )


if __name__ == "__main__":
    unittest.main()
