"""Deterministic unit tests for MintOCR Workbench core, tessdata_best, and Wayland safety."""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

from mintocr_workbench import APP_ID, __version__
from mintocr_workbench.core import (
    OcrPipelineConfig,
    SystemCapabilities,
    build_ocrmypdf_command,
    build_ocrmypdf_env,
    format_command_preview,
    get_builtin_presets,
    list_installed_best_languages,
    parse_version_tuple,
    resolve_output_path,
    sync_system_tessdata_symlinks,
    validate_language_code,
    validate_pipeline_config,
)
from mintocr_workbench.dictionaries import (
    build_active_user_words_file,
    ensure_user_dictionaries,
    evaluate_text_dictionary_coverage,
    write_tesseract_config_file,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


class TestCorePipeline(unittest.TestCase):
    """Verify SemVer metadata, preset validity, tessdata_best handling, and Wayland safety."""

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
            best_languages=("deu", "eng"),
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
            self.assertIn("--tesseract-config", cmd)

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

    def test_command_preview_quotes_spaces_and_prefix_safely(self) -> None:
        config = OcrPipelineConfig(languages=["deu", "eng"], oversample_dpi=400)
        command = build_ocrmypdf_command(
            Path("My Invoice 2026.pdf"),
            resolve_output_path(Path("My Invoice 2026.pdf")),
            config,
        )
        preview = format_command_preview(command, tessdata_prefix=Path("/tmp/my tessdata"))
        self.assertIn("TESSDATA_PREFIX='/tmp/my tessdata'", preview)
        self.assertIn("'My Invoice 2026.pdf'", preview)
        self.assertIn("'My Invoice 2026_ocr.pdf'", preview)

    def test_parse_version_tuple(self) -> None:
        self.assertEqual(parse_version_tuple("15.2.0+dfsg1-1"), (15, 2, 0))
        self.assertEqual(parse_version_tuple("14.0.1"), (14, 0, 1))
        self.assertIsNone(parse_version_tuple("unknown"))

    def test_tessdata_best_symlinks_preserve_osd_and_real_models(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            system_dir = root / "sys_tessdata"
            best_dir = root / "best_tessdata"
            system_dir.mkdir()
            best_dir.mkdir()

            (system_dir / "osd.traineddata").write_bytes(b"osd-data")
            (system_dir / "deu.traineddata").write_bytes(b"fast-deu")
            (system_dir / "fra.traineddata").write_bytes(b"fast-fra")
            (best_dir / "deu.traineddata").write_bytes(b"best-deu-float")

            sync_system_tessdata_symlinks(best_dir, system_dir=system_dir)

            # Real best model must stay intact and not be replaced by a symlink.
            self.assertFalse((best_dir / "deu.traineddata").is_symlink())
            self.assertEqual((best_dir / "deu.traineddata").read_bytes(), b"best-deu-float")
            # Helper osd and fallback fra must be symlinked.
            self.assertTrue((best_dir / "osd.traineddata").is_symlink())
            self.assertTrue((best_dir / "fra.traineddata").is_symlink())
            # list_installed_best_languages returns only real downloaded best models.
            self.assertEqual(list_installed_best_languages(best_dir), ("deu",))

    def test_tessdata_best_env_and_missing_warning(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            best_dir = Path(tmp) / "best"
            best_dir.mkdir()
            (best_dir / "deu.traineddata").write_bytes(b"best-deu")

            caps = SystemCapabilities(
                ocrmypdf_path="/usr/bin/ocrmypdf",
                ocrmypdf_version=(15, 2, 0),
                tesseract_path="/usr/bin/tesseract",
                installed_languages=("deu", "eng"),
                has_unpaper=True,
                has_pngquant=False,
                has_jbig2=False,
                session_type="wayland",
                cpu_count=4,
                tessdata_best_dir=best_dir,
                best_languages=("deu",),
            )
            config = OcrPipelineConfig(languages=["deu", "eng"], use_tessdata_best=True)
            issues = validate_pipeline_config(config, caps)
            self.assertTrue(any(issue.code == "TESSDATA_BEST_MISSING" for issue in issues))

            env_active = build_ocrmypdf_env(config, caps, base_env={"PATH": "/usr/bin"})
            self.assertEqual(env_active.get("TESSDATA_PREFIX"), str(best_dir))

            config_disabled = OcrPipelineConfig(languages=["deu", "eng"], use_tessdata_best=False)
            env_inactive = build_ocrmypdf_env(
                config_disabled, caps, base_env={"PATH": "/usr/bin", "TESSDATA_PREFIX": "/old"}
            )
            self.assertNotIn("TESSDATA_PREFIX", env_inactive)

    def test_validate_language_code_blocks_traversal(self) -> None:
        self.assertEqual(validate_language_code("deu"), "deu")
        self.assertEqual(validate_language_code("deu_frak"), "deu_frak")
        with self.assertRaises(ValueError):
            validate_language_code("../etc/passwd")
        with self.assertRaises(ValueError):
            validate_language_code("deu;rm -rf /")

    def test_profile_tesseract_config_and_combined_dictionaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dict_dir = root / "dictionaries"
            cfg_dir = root / "configs"
            sys_deu = root / "ngerman"
            sys_eng = root / "american-english"

            sys_deu.write_text(
                "Haus\nWärmepumpenförderung\nRechtschutzversicherung\nüberprüfen\n",
                encoding="utf-8",
            )
            sys_eng.write_text(
                "cat\nAuthorization\nacknowledgement\n",
                encoding="utf-8",
            )

            # Seed editable user dictionaries and append a custom term
            seeded = ensure_user_dictionaries(dict_dir)
            with seeded["deu"].open("a", encoding="utf-8") as handle:
                handle.write("SonderprojektX\n")

            # Re-seeding must never overwrite user edits
            ensure_user_dictionaries(dict_dir)
            self.assertIn("SonderprojektX", seeded["deu"].read_text(encoding="utf-8"))

            words_path, total_count = build_active_user_words_file(
                ["deu", "eng"],
                use_system_dictionaries=True,
                dictionaries_dir=dict_dir,
                system_dictionaries={"deu": sys_deu, "eng": sys_eng},
                max_system_words_per_lang=2,
            )
            words_text = words_path.read_text(encoding="utf-8")
            self.assertGreater(total_count, 50)
            self.assertIn("SonderprojektX", words_text)
            self.assertIn("Wärmepumpenförderung", words_text)
            self.assertIn("Authorization", words_text)

            tables_cfg = write_tesseract_config_file(
                "tables-forms",
                ["deu", "eng"],
                config_dir=cfg_dir,
                dictionaries_dir=dict_dir,
                system_dictionaries={"deu": sys_deu, "eng": sys_eng},
            )
            tables_content = tables_cfg.read_text(encoding="utf-8")
            self.assertIn("preserve_interword_spaces 1", tables_content)
            self.assertIn("load_system_dawg 1", tables_content)
            self.assertIn("tessedit_enable_dict_correction 1", tables_content)
            self.assertIn("user_words_file", tables_content)
            self.assertIn("user_patterns_file", tables_content)

            poor_cfg = write_tesseract_config_file(
                "poor-scan",
                ["deu", "eng"],
                config_dir=cfg_dir,
                dictionaries_dir=dict_dir,
                system_dictionaries={"deu": sys_deu, "eng": sys_eng},
            )
            self.assertIn("textord_heavy_nr 1", poor_cfg.read_text(encoding="utf-8"))

    def test_sidecar_dictionary_coverage_scoring(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dict_dir = root / "dictionaries"
            sys_deu = root / "ngerman"
            sys_eng = root / "american-english"
            sys_deu.write_text("Bescheid\nPrüfung\n", encoding="utf-8")
            sys_eng.write_text("Report\nVerified\n", encoding="utf-8")

            report = evaluate_text_dictionary_coverage(
                "Steuerbescheid Prüfung Verified Invoice XyzGlitchToken",
                ["deu", "eng"],
                dictionaries_dir=dict_dir,
                system_dictionaries={"deu": sys_deu, "eng": sys_eng},
            )
            self.assertEqual(report.total_words, 5)
            self.assertEqual(report.matched_words, 4)
            self.assertEqual(report.coverage_percent, 80.0)
            self.assertIn("XyzGlitchToken", report.unknown_sample)
            self.assertIn("ngerman", report.dictionaries_used)
            self.assertIn("american-english", report.dictionaries_used)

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
