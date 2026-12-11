"""Deterministic unit tests for MintOCR Workbench core, tessdata_best, and Wayland safety."""

from __future__ import annotations

import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

from mintocr_workbench import APP_ID, __version__
from mintocr_workbench.classifier import (
    PageClassification,
    PageImageMetrics,
    classify_page_from_signals,
    group_contiguous_page_runs,
)
from mintocr_workbench.core import (
    OcrPipelineConfig,
    SystemCapabilities,
    build_ocrmypdf_command,
    build_ocrmypdf_env,
    build_quality_fallback_config,
    build_routed_preset_config,
    format_command_preview,
    get_builtin_presets,
    is_fallback_result_better,
    list_installed_best_languages,
    parse_version_tuple,
    resolve_output_path,
    should_trigger_quality_fallback,
    sync_system_tessdata_symlinks,
    validate_language_code,
    validate_pipeline_config,
)
from mintocr_workbench.dictionaries import (
    DictionaryReport,
    FinancialQualityReport,
    build_active_user_words_file,
    ensure_user_dictionaries,
    evaluate_financial_ocr_quality,
    evaluate_text_dictionary_coverage,
    is_valid_iban,
    write_tesseract_config_file,
)
from mintocr_workbench.ocrmypdf_plugin import (
    build_gamma_lut,
    flatten_zebra_and_shadows,
    preprocess_ocr_image,
    thicken_thin_strokes,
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

    def test_pillow_plugin_cli_flags_and_gamma_lut(self) -> None:
        config = OcrPipelineConfig(
            plugin_enhance_contrast=True,
            plugin_suppress_highlighter=True,
        )
        command = build_ocrmypdf_command(Path("scan.pdf"), Path("scan_ocr.pdf"), config)
        self.assertIn("--plugin", command)
        self.assertIn("--mintocr-enhance-contrast", command)
        self.assertIn("--mintocr-suppress-highlighter", command)

        lut = build_gamma_lut(1.15)
        self.assertEqual(len(lut), 256)
        self.assertEqual(lut[0], 0)
        self.assertEqual(lut[255], 255)
        self.assertLess(lut[128], 128)

        if importlib.util.find_spec("PIL") is not None:
            from PIL import Image

            sample = Image.new("RGB", (4, 2), (255, 255, 255))
            # Yellow highlighter pixel vs dark ink pixel
            sample.putpixel((0, 0), (255, 255, 90))
            sample.putpixel((1, 0), (20, 20, 20))
            cleaned = preprocess_ocr_image(
                sample, enhance_contrast=False, suppress_highlighter=True
            )
            self.assertEqual(cleaned.getpixel((0, 0)), (255, 255, 255))
            self.assertEqual(cleaned.getpixel((1, 0)), (20, 20, 20))

    def test_two_pass_quality_fallback_trigger_and_selection(self) -> None:
        low_report = DictionaryReport(
            total_words=40,
            matched_words=24,
            coverage_percent=60.0,
            dictionaries_used=("user:deu",),
            unknown_sample=("Glitch",),
        )
        high_report = DictionaryReport(
            total_words=42,
            matched_words=38,
            coverage_percent=90.5,
            dictionaries_used=("user:deu",),
            unknown_sample=(),
        )
        tiny_report = DictionaryReport(
            total_words=3,
            matched_words=1,
            coverage_percent=33.3,
            dictionaries_used=("user:deu",),
            unknown_sample=("Xyz",),
        )
        empty_report = DictionaryReport(
            total_words=0,
            matched_words=0,
            coverage_percent=100.0,
            dictionaries_used=("user:deu",),
            unknown_sample=(),
        )

        self.assertTrue(should_trigger_quality_fallback(low_report, threshold_percent=75.0))
        self.assertFalse(should_trigger_quality_fallback(high_report, threshold_percent=75.0))
        self.assertFalse(should_trigger_quality_fallback(tiny_report, threshold_percent=75.0))
        self.assertTrue(should_trigger_quality_fallback(empty_report, threshold_percent=75.0))

        self.assertTrue(is_fallback_result_better(low_report, high_report))
        self.assertFalse(is_fallback_result_better(high_report, low_report))
        self.assertFalse(is_fallback_result_better(low_report, empty_report))

        escalated = build_quality_fallback_config(OcrPipelineConfig(oversample_dpi=300))
        self.assertEqual(escalated.oversample_dpi, 400)
        self.assertEqual(escalated.tesseract_thresholding, "sauvola")
        self.assertEqual(escalated.text_strategy, "force-ocr")
        self.assertTrue(escalated.plugin_enhance_contrast)
        self.assertTrue(escalated.plugin_suppress_highlighter)
        self.assertTrue(escalated.plugin_flatten_background)
        self.assertFalse(escalated.enable_quality_fallback)

    def test_bank_monospace_preset_config_and_iban_financial_fallback(self) -> None:
        presets = get_builtin_presets()
        self.assertEqual(next(iter(presets.keys())), "auto-smart")
        self.assertIn("bank-monospace", presets)

        bank_cfg = presets["bank-monospace"].config
        self.assertEqual(bank_cfg.oversample_dpi, 350)
        self.assertEqual(bank_cfg.tesseract_psm, 3)
        self.assertFalse(bank_cfg.clean)
        self.assertTrue(bank_cfg.plugin_flatten_background)
        self.assertFalse(bank_cfg.plugin_thicken_strokes)
        self.assertFalse(bank_cfg.plugin_enhance_contrast)
        self.assertEqual(presets["photo-capture"].config.tesseract_psm, 3)

        cmd = build_ocrmypdf_command(Path("auszug.pdf"), Path("auszug_ocr.pdf"), bank_cfg)
        self.assertIn("--mintocr-flatten-background", cmd)
        self.assertNotIn("--mintocr-thicken-strokes", cmd)
        self.assertNotIn("--clean", cmd)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg_path = write_tesseract_config_file(
                "bank-monospace",
                ["deu", "eng"],
                config_dir=root / "cfgs",
                dictionaries_dir=root / "dicts",
                system_dictionaries={},
            )
            cfg_text = cfg_path.read_text(encoding="utf-8")
            self.assertIn("load_system_dawg 1", cfg_text)
            self.assertIn("load_freq_dawg 1", cfg_text)
            self.assertIn("language_model_penalty_non_dict_word 0.05", cfg_text)
            self.assertNotIn("preserve_interword_spaces 1", cfg_text)
            self.assertIn("user_words_file", cfg_text)
            self.assertIn("user_patterns_file", cfg_text)
            patterns_text = (root / "dicts" / "patterns.txt").read_text(encoding="utf-8")
            self.assertNotIn(r"\d+", patterns_text)

        # ISO 13616 Mod-97 IBAN validation
        self.assertTrue(is_valid_iban("DE89 3704 0044 0532 0130 00"))
        self.assertFalse(is_valid_iban("DE00 3704 0044 0532 0130 00"))

        corrupted_text = (
            "Kontoauszug 01.04.2026 IBAN DE00 3704 0044 0532 0130 00 "
            "Saldo 1.2O4,56- 12.04.2026 Lastschrift 45,8O-"
        )
        clean_text = (
            "Kontoauszug 01.04.2026 IBAN DE89 3704 0044 0532 0130 00 "
            "Saldo 1.204,56- 12.04.2026 Lastschrift 45,80-"
        )
        bad_fin = evaluate_financial_ocr_quality(corrupted_text)
        good_fin = evaluate_financial_ocr_quality(clean_text)
        self.assertTrue(bad_fin.is_financial_document)
        self.assertEqual(bad_fin.invalid_ibans, 1)
        self.assertGreaterEqual(len(bad_fin.suspicious_numeric_tokens), 1)
        self.assertEqual(good_fin.valid_ibans, 1)
        self.assertEqual(good_fin.invalid_ibans, 0)
        self.assertEqual(good_fin.integrity_percent, 100.0)

        bad_dict_report = DictionaryReport(
            total_words=12,
            matched_words=11,
            coverage_percent=91.7,
            dictionaries_used=("user:deu",),
            unknown_sample=(),
            financial=bad_fin,
        )
        good_dict_report = DictionaryReport(
            total_words=12,
            matched_words=11,
            coverage_percent=91.7,
            dictionaries_used=("user:deu",),
            unknown_sample=(),
            financial=good_fin,
        )
        # Even with 91.7% word match, IBAN / numeric corruption MUST trigger Pass 2
        self.assertTrue(should_trigger_quality_fallback(bad_dict_report, threshold_percent=75.0))
        self.assertFalse(should_trigger_quality_fallback(good_dict_report, threshold_percent=75.0))
        self.assertTrue(is_fallback_result_better(bad_dict_report, good_dict_report))

        bank_pass2 = build_quality_fallback_config(bank_cfg)
        self.assertEqual(bank_pass2.preset_id, "bank-monospace")
        self.assertEqual(bank_pass2.oversample_dpi, 400)
        self.assertEqual(bank_pass2.tesseract_psm, 3)
        self.assertFalse(bank_pass2.clean)
        self.assertEqual(bank_pass2.tesseract_thresholding, "sauvola")
        self.assertFalse(bank_pass2.plugin_flatten_background)
        self.assertFalse(bank_pass2.plugin_thicken_strokes)
        self.assertFalse(bank_pass2.plugin_enhance_contrast)
        self.assertFalse(bank_pass2.plugin_suppress_highlighter)

    def test_fragmented_single_char_lines_trigger_clean_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dict_dir = Path(tmp) / "dicts"
            fragmented_text = "\n".join(list("Kontoauszug")) + "\n"
            clean_text = (
                "Kontoauszug Sparkasse 01.04.2026\n"
                "IBAN DE89 3704 0044 0532 0130 00\n"
                "Lastschrift Rechnung 45,80 EUR\n"
            )
            frag_report = evaluate_text_dictionary_coverage(
                fragmented_text,
                ["deu", "eng"],
                dictionaries_dir=dict_dir,
                system_dictionaries={},
            )
            clean_report = evaluate_text_dictionary_coverage(
                clean_text,
                ["deu", "eng"],
                dictionaries_dir=dict_dir,
                system_dictionaries={},
            )
            self.assertGreaterEqual(frag_report.non_empty_lines, 10)
            self.assertGreaterEqual(frag_report.fragmented_line_ratio, 0.9)
            self.assertTrue(should_trigger_quality_fallback(frag_report, threshold_percent=75.0))
            self.assertTrue(is_fallback_result_better(frag_report, clean_report))
            self.assertFalse(is_fallback_result_better(clean_report, frag_report))

    def test_pillow_plugin_never_dithers_1bit_and_preserves_dpi(self) -> None:
        plugin_source = (REPO_ROOT / "mintocr_workbench" / "ocrmypdf_plugin.py").read_text(
            encoding="utf-8"
        )
        self.assertNotIn('.convert("1")', plugin_source)
        self.assertNotIn(".convert('1')", plugin_source)
        self.assertIn("_preserve_metadata", plugin_source)
        self.assertIn("BACKGROUND_FLOOR_MIN", plugin_source)

    def test_per_page_classifier_and_mixed_document_page_runs(self) -> None:
        clean_metrics = PageImageMetrics(
            width=1200,
            height=1700,
            contrast_span=220.0,
            paper_brightness=252.0,
            shadow_gradient=6.0,
            highlighter_ratio=0.0,
            zebra_stripe_score=0.0,
            thin_stroke_ratio=0.45,
            grid_line_score=0.05,
        )
        bank_metrics = PageImageMetrics(
            width=1200,
            height=1700,
            contrast_span=205.0,
            paper_brightness=248.0,
            shadow_gradient=8.0,
            highlighter_ratio=0.0,
            zebra_stripe_score=0.42,
            thin_stroke_ratio=0.84,
            grid_line_score=0.18,
        )
        photo_metrics = PageImageMetrics(
            width=1200,
            height=1700,
            contrast_span=170.0,
            paper_brightness=210.0,
            shadow_gradient=54.0,
            highlighter_ratio=0.0,
            zebra_stripe_score=0.0,
            thin_stroke_ratio=0.40,
            grid_line_score=0.05,
        )
        highlighter_metrics = PageImageMetrics(
            width=1200,
            height=1700,
            contrast_span=180.0,
            paper_brightness=242.0,
            shadow_gradient=10.0,
            highlighter_ratio=0.032,
            zebra_stripe_score=0.0,
            thin_stroke_ratio=0.42,
            grid_line_score=0.05,
        )
        table_metrics = PageImageMetrics(
            width=1200,
            height=1700,
            contrast_span=220.0,
            paper_brightness=250.0,
            shadow_gradient=5.0,
            highlighter_ratio=0.0,
            zebra_stripe_score=0.0,
            thin_stroke_ratio=0.45,
            grid_line_score=0.48,
        )

        p1 = classify_page_from_signals(1, clean_metrics, "Sehr geehrte Damen und Herren")
        p2 = classify_page_from_signals(
            2,
            bank_metrics,
            "Kontoauszug Buchungstag Valuta IBAN DE89 3704 0044 0532 0130 00 01.04.2026 120,50- 02.04.2026 45,00- 1.200,00",
        )
        p3 = classify_page_from_signals(
            3,
            bank_metrics,
            "Kontoauszug Fortsetzung Saldo 03.04.2026 15,20- 04.04.2026 99,90- 1.084,90",
        )
        p4 = classify_page_from_signals(4, photo_metrics, "Quittung")
        p5 = classify_page_from_signals(5, highlighter_metrics, "Vertrag")
        p6 = classify_page_from_signals(6, table_metrics, "Position Menge Einzelpreis Gesamtpreis")

        self.assertEqual(p1.preset_id, "universal")
        self.assertEqual(p2.preset_id, "bank-monospace")
        self.assertEqual(p3.preset_id, "bank-monospace")
        self.assertEqual(p4.preset_id, "photo-capture")
        self.assertEqual(p5.preset_id, "poor-scan")
        self.assertEqual(p6.preset_id, "tables-forms")

        runs = group_contiguous_page_runs([p1, p2, p3, p4, p5, p6])
        self.assertEqual(
            [(r.label, r.preset_id) for r in runs],
            [
                ("p.1", "universal"),
                ("p.2-3", "bank-monospace"),
                ("p.4", "photo-capture"),
                ("p.5", "poor-scan"),
                ("p.6", "tables-forms"),
            ],
        )

        # Auto-Smart routed config must auto-prefer installed tessdata_best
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
            best_languages=("deu", "eng"),
        )
        routed = build_routed_preset_config(
            get_builtin_presets()["auto-smart"].config,
            "bank-monospace",
            caps,
        )
        self.assertEqual(routed.preset_id, "bank-monospace")
        self.assertFalse(routed.auto_detect_per_page)
        self.assertTrue(routed.use_tessdata_best)
        self.assertEqual(routed.oversample_dpi, 350)
        self.assertEqual(routed.tesseract_psm, 3)

        if importlib.util.find_spec("PIL") is not None:
            from PIL import Image

            zebra = Image.new("L", (64, 64), 255)
            for y in range(20, 44):
                for x in range(64):
                    zebra.putpixel((x, y), 205)
            zebra.putpixel((32, 32), 20)
            flat = flatten_zebra_and_shadows(zebra)
            self.assertGreaterEqual(flat.getpixel((5, 32)), 245)
            self.assertLess(flat.getpixel((32, 32)), 120)

            thick = thicken_thin_strokes(zebra)
            self.assertLess(thick.getpixel((31, 32)), 180)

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
