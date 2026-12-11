"""Primary GTK3 graphical frontend for MintOCR Workbench.

Designed GTK3-first for Linux Mint 22.3 (Cinnamon), Debian, and Ubuntu with
minimal stable APT dependencies (`python3-gi`, `gir1.2-gtk-3.0`).

Wayland & Theme Guarantees:
- Inherits the active user GTK3 theme (Light/Dark, Mint-Y, Adwaita, Yaru)
  directly from Gtk.Settings without hardcoded CSS color overrides.
- Uses Gtk.FileChooserNative (XDG Desktop Portal friendly), native Gtk.Clipboard,
  native drag-and-drop, and Gio.AppInfo.launch_default_for_uri.
- Contains zero X11-specific calls or absolute window coordinate manipulation.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional
from urllib.parse import unquote, urlparse

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

from mintocr_workbench import APP_ID, APP_NAME, __version__
from mintocr_workbench.core import (
    OcrPipelineConfig,
    build_ocrmypdf_command,
    download_tessdata_best,
    format_command_preview,
    get_builtin_presets,
    probe_system_capabilities,
    resolve_output_path,
    run_ocrmypdf_job,
    validate_pipeline_config,
)
from mintocr_workbench.dictionaries import ensure_user_dictionaries


class MintOcrGtk3Window(Gtk.ApplicationWindow):
    """Main GTK3 window adhering to active desktop theme and Wayland standards."""

    def __init__(self, application: Gtk.Application) -> None:
        super().__init__(application=application, title=APP_NAME)
        self.set_default_size(980, 680)
        self.set_icon_name(APP_ID)

        self.capabilities = probe_system_capabilities()
        self.presets = get_builtin_presets()
        self.config = OcrPipelineConfig()
        self.queue_paths: list[Path] = []
        self.output_directory: Optional[Path] = None
        self.cancel_event = threading.Event()
        self.worker_thread: Optional[threading.Thread] = None

        self._build_header_bar()
        self._build_layout()
        self._apply_preset("auto-smart")

    def _build_header_bar(self) -> None:
        header = Gtk.HeaderBar()
        header.set_show_close_button(True)
        header.props.title = APP_NAME
        header.props.subtitle = (
            f"v{__version__} · OCRmyPDF {self.capabilities.version_label} "
            f"· {self.capabilities.session_type.upper()}"
        )

        add_button = Gtk.Button.new_with_label("Add PDFs")
        add_button.connect("clicked", self._on_add_files_clicked)
        header.pack_start(add_button)

        self.run_button = Gtk.Button.new_with_label("Run OCR Queue")
        self.run_button.get_style_context().add_class("suggested-action")
        self.run_button.connect("clicked", self._on_run_clicked)
        header.pack_end(self.run_button)

        self.cancel_button = Gtk.Button.new_with_label("Cancel")
        self.cancel_button.set_sensitive(False)
        self.cancel_button.connect("clicked", self._on_cancel_clicked)
        header.pack_end(self.cancel_button)

        self.set_titlebar(header)

    def _build_layout(self) -> None:
        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        root_box.set_margin_top(16)
        root_box.set_margin_bottom(16)
        root_box.set_margin_start(16)
        root_box.set_margin_end(16)
        self.add(root_box)

        paned = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        paned.set_wide_handle(True)
        root_box.pack_start(paned, True, True, 0)

        # Left pane: PDF batch queue with native Wayland/X11 drag-and-drop
        queue_frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        queue_frame.set_size_request(360, -1)

        queue_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        queue_label = Gtk.Label(label="PDF Batch Queue (Drop PDF files here)")
        queue_label.set_xalign(0.0)
        queue_header.pack_start(queue_label, True, True, 0)

        clear_button = Gtk.Button.new_with_label("Clear")
        clear_button.connect("clicked", self._on_clear_queue_clicked)
        queue_header.pack_end(clear_button, False, False, 0)
        queue_frame.pack_start(queue_header, False, False, 0)

        scrolled_queue = Gtk.ScrolledWindow()
        scrolled_queue.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled_queue.set_shadow_type(Gtk.ShadowType.IN)

        self.queue_listbox = Gtk.ListBox()
        self.queue_listbox.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.queue_listbox.drag_dest_set(
            Gtk.DestDefaults.ALL,
            [Gtk.TargetEntry.new("text/uri-list", 0, 0)],
            Gdk.DragAction.COPY,
        )
        self.queue_listbox.connect("drag-data-received", self._on_drag_data_received)
        scrolled_queue.add(self.queue_listbox)
        queue_frame.pack_start(scrolled_queue, True, True, 0)

        output_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.output_dir_label = Gtk.Label(label="Output: Same folder as input (*_ocr.pdf)")
        self.output_dir_label.set_xalign(0.0)
        self.output_dir_label.set_ellipsize(3)
        output_row.pack_start(self.output_dir_label, True, True, 0)

        output_button = Gtk.Button.new_with_label("Output Folder")
        output_button.connect("clicked", self._on_choose_output_dir)
        output_row.pack_end(output_button, False, False, 0)
        queue_frame.pack_start(output_row, False, False, 0)

        paned.pack1(queue_frame, True, False)

        # Right pane: Accuracy optimization controls
        controls_scroll = Gtk.ScrolledWindow()
        controls_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        controls_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        controls_box.set_margin_start(12)
        controls_scroll.add(controls_box)

        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        preset_label = Gtk.Label(label="Optimization Preset:")
        preset_label.set_xalign(0.0)
        preset_row.pack_start(preset_label, False, False, 0)

        self.preset_combo = Gtk.ComboBoxText()
        for preset_id, preset in self.presets.items():
            self.preset_combo.append(preset_id, preset.title)
        self.preset_combo.connect("changed", self._on_preset_changed)
        preset_row.pack_start(self.preset_combo, True, True, 0)
        controls_box.pack_start(preset_row, False, False, 0)

        self.preset_summary_label = Gtk.Label()
        self.preset_summary_label.set_xalign(0.0)
        self.preset_summary_label.set_line_wrap(True)
        controls_box.pack_start(self.preset_summary_label, False, False, 0)

        grid = Gtk.Grid(column_spacing=12, row_spacing=8)
        controls_box.pack_start(grid, False, False, 0)

        grid.attach(self._left_label("Languages (+ separated):"), 0, 0, 1, 1)
        self.languages_entry = Gtk.Entry()
        self.languages_entry.set_text("deu+eng")
        self.languages_entry.connect("changed", self._on_control_changed)
        grid.attach(self.languages_entry, 1, 0, 1, 1)

        grid.attach(self._left_label("Oversample DPI:"), 0, 1, 1, 1)
        self.oversample_spin = Gtk.SpinButton.new_with_range(0, 600, 50)
        self.oversample_spin.connect("value-changed", self._on_control_changed)
        grid.attach(self.oversample_spin, 1, 1, 1, 1)

        grid.attach(self._left_label("Thresholding (Tesseract 5):"), 0, 2, 1, 1)
        self.threshold_combo = Gtk.ComboBoxText()
        for mode in ("auto", "otsu", "adaptive-otsu", "sauvola"):
            self.threshold_combo.append(mode, mode)
        self.threshold_combo.connect("changed", self._on_control_changed)
        grid.attach(self.threshold_combo, 1, 2, 1, 1)

        grid.attach(self._left_label("Text Layer Strategy:"), 0, 3, 1, 1)
        self.strategy_combo = Gtk.ComboBoxText()
        for strategy in ("default", "skip-text", "redo-ocr", "force-ocr"):
            self.strategy_combo.append(strategy, strategy)
        self.strategy_combo.connect("changed", self._on_control_changed)
        grid.attach(self.strategy_combo, 1, 3, 1, 1)

        grid.attach(self._left_label("Output Format:"), 0, 4, 1, 1)
        self.output_type_combo = Gtk.ComboBoxText()
        for output_type in ("pdfa-2", "pdfa", "pdfa-1", "pdfa-3", "pdf"):
            self.output_type_combo.append(output_type, output_type)
        self.output_type_combo.connect("changed", self._on_control_changed)
        grid.attach(self.output_type_combo, 1, 4, 1, 1)

        grid.attach(self._left_label("Compression Level (0-3):"), 0, 5, 1, 1)
        self.optimize_spin = Gtk.SpinButton.new_with_range(0, 3, 1)
        self.optimize_spin.connect("value-changed", self._on_control_changed)
        grid.attach(self.optimize_spin, 1, 5, 1, 1)

        grid.attach(self._left_label("Parallel Jobs:"), 0, 6, 1, 1)
        self.jobs_spin = Gtk.SpinButton.new_with_range(1, 16, 1)
        self.jobs_spin.connect("value-changed", self._on_control_changed)
        grid.attach(self.jobs_spin, 1, 6, 1, 1)

        self.deskew_check = Gtk.CheckButton.new_with_label("Deskew crooked pages (--deskew)")
        self.rotate_check = Gtk.CheckButton.new_with_label("Auto-rotate pages (--rotate-pages)")
        self.clean_check = Gtk.CheckButton.new_with_label("Clean scan noise with unpaper (--clean)")
        self.clean_final_check = Gtk.CheckButton.new_with_label(
            "Apply unpaper cleaning to output PDF (--clean-final)"
        )
        self.sidecar_check = Gtk.CheckButton.new_with_label("Write plain-text .txt sidecar")

        for toggle in (
            self.deskew_check,
            self.rotate_check,
            self.clean_check,
            self.clean_final_check,
            self.sidecar_check,
        ):
            toggle.connect("toggled", self._on_control_changed)
            controls_box.pack_start(toggle, False, False, 0)

        tessdata_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.tessdata_best_check = Gtk.CheckButton.new_with_label(
            "Use high-accuracy tessdata_best models (TESSDATA_PREFIX)"
        )
        self.tessdata_best_check.set_active(bool(self.capabilities.best_languages))
        self.tessdata_best_check.connect("toggled", self._on_control_changed)
        tessdata_row.pack_start(self.tessdata_best_check, True, True, 0)

        self.download_best_button = Gtk.Button.new_with_label("Download tessdata_best")
        self.download_best_button.connect("clicked", self._on_download_best_clicked)
        tessdata_row.pack_end(self.download_best_button, False, False, 0)
        controls_box.pack_start(tessdata_row, False, False, 0)

        dict_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.tesseract_config_check = Gtk.CheckButton.new_with_label(
            "Apply profile --tesseract-config & DE/EN dictionaries"
        )
        self.tesseract_config_check.set_active(True)
        self.tesseract_config_check.connect("toggled", self._on_control_changed)
        dict_row.pack_start(self.tesseract_config_check, True, True, 0)

        open_dict_button = Gtk.Button.new_with_label("Open Dictionaries")
        open_dict_button.connect("clicked", self._on_open_dictionaries_clicked)
        dict_row.pack_end(open_dict_button, False, False, 0)
        controls_box.pack_start(dict_row, False, False, 0)

        self.plugin_contrast_check = Gtk.CheckButton.new_with_label(
            "Pillow plugin: enhance contrast, gamma & sharpness (--mintocr-enhance-contrast)"
        )
        self.plugin_highlighter_check = Gtk.CheckButton.new_with_label(
            "Pillow plugin: suppress highlighters & pale stamps (--mintocr-suppress-highlighter)"
        )
        self.plugin_flatten_check = Gtk.CheckButton.new_with_label(
            "Pillow plugin: flatten zebra table rows & shadows (--mintocr-flatten-background)"
        )
        self.plugin_thicken_check = Gtk.CheckButton.new_with_label(
            "Pillow plugin: reinforce thin monospace/Monotype strokes (--mintocr-thicken-strokes)"
        )
        self.quality_fallback_check = Gtk.CheckButton.new_with_label(
            "Auto two-pass quality fallback (dict < 75% or IBAN/numeric errors)"
        )
        self.quality_fallback_check.set_active(True)
        for plugin_toggle in (
            self.plugin_contrast_check,
            self.plugin_highlighter_check,
            self.plugin_flatten_check,
            self.plugin_thicken_check,
            self.quality_fallback_check,
        ):
            plugin_toggle.connect("toggled", self._on_control_changed)
            controls_box.pack_start(plugin_toggle, False, False, 0)

        self.validation_label = Gtk.Label()
        self.validation_label.set_xalign(0.0)
        self.validation_label.set_line_wrap(True)
        controls_box.pack_start(self.validation_label, False, False, 0)

        command_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.command_entry = Gtk.Entry()
        self.command_entry.set_editable(False)
        command_row.pack_start(self.command_entry, True, True, 0)

        copy_button = Gtk.Button.new_with_label("Copy CLI")
        copy_button.connect("clicked", self._on_copy_command_clicked)
        command_row.pack_end(copy_button, False, False, 0)
        controls_box.pack_start(command_row, False, False, 0)

        paned.pack2(controls_scroll, True, False)

        # Bottom execution progress and log view
        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(True)
        self.progress_bar.set_text("Ready")
        root_box.pack_start(self.progress_bar, False, False, 0)

        log_scroll = Gtk.ScrolledWindow()
        log_scroll.set_min_content_height(120)
        log_scroll.set_shadow_type(Gtk.ShadowType.IN)
        self.log_buffer = Gtk.TextBuffer()
        log_view = Gtk.TextView.new_with_buffer(self.log_buffer)
        log_view.set_editable(False)
        log_view.set_monospace(True)
        log_scroll.add(log_view)
        root_box.pack_start(log_scroll, False, False, 0)

    @staticmethod
    def _left_label(text: str) -> Gtk.Label:
        label = Gtk.Label(label=text)
        label.set_xalign(0.0)
        return label

    def _apply_preset(self, preset_id: str) -> None:
        preset = self.presets[preset_id]
        cfg = preset.config
        self.preset_combo.set_active_id(preset_id)
        self.preset_summary_label.set_text(preset.summary)
        self.languages_entry.set_text("+".join(cfg.languages))
        self.oversample_spin.set_value(cfg.oversample_dpi)
        self.threshold_combo.set_active_id(cfg.tesseract_thresholding)
        self.strategy_combo.set_active_id(cfg.text_strategy)
        self.output_type_combo.set_active_id(cfg.output_type)
        self.optimize_spin.set_value(cfg.optimize_level)
        self.jobs_spin.set_value(cfg.jobs)
        self.deskew_check.set_active(cfg.deskew)
        self.rotate_check.set_active(cfg.rotate_pages)
        self.clean_check.set_active(cfg.clean)
        self.clean_final_check.set_active(cfg.clean_final)
        self.sidecar_check.set_active(cfg.write_sidecar_text)
        self.plugin_contrast_check.set_active(cfg.plugin_enhance_contrast)
        self.plugin_highlighter_check.set_active(cfg.plugin_suppress_highlighter)
        self.plugin_flatten_check.set_active(cfg.plugin_flatten_background)
        self.plugin_thicken_check.set_active(cfg.plugin_thicken_strokes)
        self.quality_fallback_check.set_active(cfg.enable_quality_fallback)
        self._sync_config_from_widgets()

    def _sync_config_from_widgets(self) -> None:
        preset_id = self.preset_combo.get_active_id() or "auto-smart"
        base_preset = self.presets[preset_id].config
        raw_langs = [
            token.strip()
            for token in self.languages_entry.get_text().replace(",", "+").split("+")
            if token.strip()
        ]
        use_profile_cfg = self.tesseract_config_check.get_active()
        self.config = OcrPipelineConfig(
            preset_id=preset_id,
            languages=raw_langs,
            use_tessdata_best=self.tessdata_best_check.get_active(),
            use_tesseract_config=use_profile_cfg,
            use_dictionaries=use_profile_cfg,
            use_system_dictionaries=use_profile_cfg,
            plugin_enhance_contrast=self.plugin_contrast_check.get_active(),
            plugin_suppress_highlighter=self.plugin_highlighter_check.get_active(),
            plugin_flatten_background=self.plugin_flatten_check.get_active(),
            plugin_thicken_strokes=self.plugin_thicken_check.get_active(),
            auto_detect_per_page=base_preset.auto_detect_per_page,
            enable_quality_fallback=self.quality_fallback_check.get_active(),
            oversample_dpi=int(self.oversample_spin.get_value()),
            deskew=self.deskew_check.get_active(),
            rotate_pages=self.rotate_check.get_active(),
            rotate_pages_threshold=base_preset.rotate_pages_threshold,
            clean=self.clean_check.get_active(),
            clean_final=self.clean_final_check.get_active(),
            unpaper_args=base_preset.unpaper_args,
            tesseract_oem=base_preset.tesseract_oem,
            tesseract_psm=base_preset.tesseract_psm,
            tesseract_thresholding=self.threshold_combo.get_active_id() or "auto",
            downsample_large_images=base_preset.downsample_large_images,
            output_type=self.output_type_combo.get_active_id() or "pdfa-2",
            optimize_level=int(self.optimize_spin.get_value()),
            fast_web_view=base_preset.fast_web_view,
            text_strategy=self.strategy_combo.get_active_id() or "default",
            jobs=int(self.jobs_spin.get_value()),
            write_sidecar_text=self.sidecar_check.get_active(),
        )
        issues = validate_pipeline_config(self.config, self.capabilities)
        if issues:
            self.validation_label.set_text(
                "\n".join(f"[{item.severity.upper()}] {item.message}" for item in issues)
            )
        else:
            self.validation_label.set_text("Configuration validated with no flag conflicts.")

        sample_in = self.queue_paths[0] if self.queue_paths else Path("input.pdf")
        sample_out = resolve_output_path(sample_in, self.output_directory)
        command = build_ocrmypdf_command(sample_in, sample_out, self.config, self.capabilities)
        tessdata_prefix = (
            self.capabilities.tessdata_best_dir if self.config.use_tessdata_best else None
        )
        self.command_entry.set_text(
            format_command_preview(command, tessdata_prefix=tessdata_prefix)
        )

    def _on_preset_changed(self, combo: Gtk.ComboBoxText) -> None:
        preset_id = combo.get_active_id()
        if preset_id and preset_id in self.presets:
            self._apply_preset(preset_id)

    def _on_control_changed(self, _widget: Gtk.Widget) -> None:
        self._sync_config_from_widgets()

    def _on_add_files_clicked(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileChooserNative.new(
            "Select PDF Documents",
            self,
            Gtk.FileChooserAction.OPEN,
            "Add",
            "Cancel",
        )
        dialog.set_select_multiple(True)
        pdf_filter = Gtk.FileFilter()
        pdf_filter.set_name("PDF documents (*.pdf)")
        pdf_filter.add_mime_type("application/pdf")
        pdf_filter.add_pattern("*.pdf")
        dialog.add_filter(pdf_filter)

        if dialog.run() == Gtk.ResponseType.ACCEPT:
            for filename in dialog.get_filenames():
                self._append_pdf(Path(filename))
        dialog.destroy()

    def _on_choose_output_dir(self, _button: Gtk.Button) -> None:
        dialog = Gtk.FileChooserNative.new(
            "Select Output Folder",
            self,
            Gtk.FileChooserAction.SELECT_FOLDER,
            "Select",
            "Cancel",
        )
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            selected = dialog.get_filename()
            if selected:
                self.output_directory = Path(selected)
                self.output_dir_label.set_text(f"Output: {self.output_directory}")
                self._sync_config_from_widgets()
        dialog.destroy()

    def _on_drag_data_received(
        self,
        _widget: Gtk.Widget,
        _context: Gdk.DragContext,
        _x: int,
        _y: int,
        selection: Gtk.SelectionData,
        _info: int,
        _timestamp: int,
    ) -> None:
        for uri in selection.get_uris():
            parsed = urlparse(uri)
            if parsed.scheme == "file":
                candidate = Path(unquote(parsed.path))
                if candidate.suffix.lower() == ".pdf" and candidate.is_file():
                    self._append_pdf(candidate)

    def _append_pdf(self, pdf_path: Path) -> None:
        if pdf_path in self.queue_paths:
            return
        self.queue_paths.append(pdf_path)
        row = Gtk.ListBoxRow()
        label = Gtk.Label(label=f"{pdf_path.name}  ({pdf_path.parent})")
        label.set_xalign(0.0)
        label.set_margin_top(6)
        label.set_margin_bottom(6)
        label.set_margin_start(8)
        label.set_margin_end(8)
        row.add(label)
        self.queue_listbox.add(row)
        self.queue_listbox.show_all()
        self._sync_config_from_widgets()

    def _on_clear_queue_clicked(self, _button: Gtk.Button) -> None:
        self.queue_paths.clear()
        for child in self.queue_listbox.get_children():
            self.queue_listbox.remove(child)
        self._sync_config_from_widgets()

    def _on_copy_command_clicked(self, _button: Gtk.Button) -> None:
        clipboard = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        clipboard.set_text(self.command_entry.get_text(), -1)
        self._append_log("Copied OCRmyPDF command to clipboard.")

    def _on_download_best_clicked(self, _button: Gtk.Button) -> None:
        languages = self.config.languages or ["deu", "eng"]
        self.download_best_button.set_sensitive(False)
        self._append_log(f"Starting tessdata_best download for: {'+'.join(languages)}")

        def worker() -> None:
            succeeded = False
            try:
                download_tessdata_best(
                    languages,
                    on_progress=lambda msg: GLib.idle_add(self._append_log, msg),
                )
                succeeded = True
            except (RuntimeError, ValueError) as error:
                GLib.idle_add(self._append_log, f"[ERROR] {error}")
            GLib.idle_add(self._on_download_best_finished, succeeded)

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_best_finished(self, succeeded: bool) -> None:
        self.download_best_button.set_sensitive(True)
        self.capabilities = probe_system_capabilities()
        if succeeded:
            self.tessdata_best_check.set_active(True)
            self._append_log(
                f"tessdata_best ready in {self.capabilities.tessdata_best_dir}"
            )
        self._sync_config_from_widgets()

    def _on_open_dictionaries_clicked(self, _button: Gtk.Button) -> None:
        ensure_user_dictionaries(self.capabilities.dictionaries_dir)
        Gio.AppInfo.launch_default_for_uri(self.capabilities.dictionaries_dir.as_uri(), None)
        self._append_log(
            f"Opened editable DE/EN user dictionaries: {self.capabilities.dictionaries_dir}"
        )

    def _append_log(self, message: str) -> None:
        end_iter = self.log_buffer.get_end_iter()
        self.log_buffer.insert(end_iter, f"{message}\n")

    def _on_run_clicked(self, _button: Gtk.Button) -> None:
        if not self.queue_paths:
            self._append_log("Queue is empty. Add one or more PDF files first.")
            return

        blocking = [
            issue
            for issue in validate_pipeline_config(self.config, self.capabilities)
            if issue.severity == "error"
        ]
        if blocking:
            self._append_log(f"Blocked by configuration error: {blocking[0].message}")
            return

        self.cancel_event.clear()
        self.run_button.set_sensitive(False)
        self.cancel_button.set_sensitive(True)
        files_snapshot = list(self.queue_paths)
        config_snapshot = self.config

        def worker() -> None:
            total = len(files_snapshot)
            for index, pdf_path in enumerate(files_snapshot, start=1):
                if self.cancel_event.is_set():
                    break
                output_path = resolve_output_path(pdf_path, self.output_directory)
                GLib.idle_add(
                    self.progress_bar.set_text,
                    f"Processing {index}/{total}: {pdf_path.name}",
                )
                GLib.idle_add(self.progress_bar.set_fraction, (index - 1) / total)
                result = run_ocrmypdf_job(
                    pdf_path,
                    output_path,
                    config_snapshot,
                    self.capabilities,
                    cancel_event=self.cancel_event,
                    on_log_line=lambda line: GLib.idle_add(self._append_log, line),
                )
                status = "OK" if result.succeeded else f"EXIT {result.return_code}"
                GLib.idle_add(self._append_log, f"[{status}] {pdf_path.name} -> {output_path.name}")
                GLib.idle_add(self.progress_bar.set_fraction, index / total)

            GLib.idle_add(self._on_batch_finished)

        self.worker_thread = threading.Thread(target=worker, daemon=True)
        self.worker_thread.start()

    def _on_cancel_clicked(self, _button: Gtk.Button) -> None:
        self.cancel_event.set()
        self._append_log("Cancellation requested...")

    def _on_batch_finished(self) -> None:
        self.run_button.set_sensitive(True)
        self.cancel_button.set_sensitive(False)
        self.progress_bar.set_text("Batch finished")
        if self.output_directory and self.output_directory.exists():
            Gio.AppInfo.launch_default_for_uri(self.output_directory.as_uri(), None)


class MintOcrGtk3Application(Gtk.Application):
    """GTK3 application container bound to the Freedesktop Application ID."""

    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            window = MintOcrGtk3Window(self)
        window.show_all()
        window.present()


def launch_gtk3(argv: list[str]) -> int:
    """Start the primary GTK3 desktop application."""
    application = MintOcrGtk3Application()
    return application.run(argv)
