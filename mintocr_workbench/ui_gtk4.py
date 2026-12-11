"""Optional GTK4 / libadwaita frontend for MintOCR Workbench.

Provided as a supplemental frontend (`mintocr-workbench --toolkit gtk4`) for
GNOME/Wayland desktops where `gir1.2-gtk-4.0` and `gir1.2-adw-1` are installed.
Declared strictly as `Suggests:` in `debian/control` so GTK3-first systems keep
a minimal dependency footprint.

Wayland & Theme Guarantees:
- Synchronizes with the active user Light/Dark theme via
  `Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.DEFAULT)`.
- Uses native GTK4 / XDG Desktop Portal file dialogs, Gdk.Clipboard, and
  Gtk.DropTarget with zero X11-specific APIs.
"""

from __future__ import annotations

from dataclasses import replace
import threading
from pathlib import Path
from typing import Optional

import gi

gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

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


class MintOcrGtk4Window(Adw.ApplicationWindow):
    """Supplemental GTK4/libadwaita main window following active system theme."""

    def __init__(self, application: Adw.Application) -> None:
        super().__init__(application=application, title=APP_NAME)
        self.set_default_size(980, 680)

        self.capabilities = probe_system_capabilities()
        self.presets = get_builtin_presets()
        self.preset_ids = list(self.presets.keys())
        self.config = OcrPipelineConfig()
        self.queue_paths: list[Path] = []
        self.cancel_event = threading.Event()

        root_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.set_content(root_box)

        header = Adw.HeaderBar()
        title_widget = Adw.WindowTitle.new(
            APP_NAME,
            f"v{__version__} · GTK4/libadwaita · {self.capabilities.session_type.upper()}",
        )
        header.set_title_widget(title_widget)

        add_button = Gtk.Button(label="Add PDFs")
        add_button.connect("clicked", self._on_add_files_clicked)
        header.pack_start(add_button)

        self.run_button = Gtk.Button(label="Run OCR Queue")
        self.run_button.add_css_class("suggested-action")
        self.run_button.connect("clicked", self._on_run_clicked)
        header.pack_end(self.run_button)
        root_box.append(header)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content_box.set_margin_top(16)
        content_box.set_margin_bottom(16)
        content_box.set_margin_start(16)
        content_box.set_margin_end(16)
        root_box.append(content_box)

        preset_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        preset_row.append(Gtk.Label(label="Optimization Preset:"))
        preset_titles = Gtk.StringList.new(
            [self.presets[pid].title for pid in self.preset_ids]
        )
        self.preset_dropdown = Gtk.DropDown(model=preset_titles)
        self.preset_dropdown.connect("notify::selected", self._on_preset_selected)
        preset_row.append(self.preset_dropdown)
        content_box.append(preset_row)

        self.preset_summary_label = Gtk.Label(xalign=0.0, wrap=True)
        content_box.append(self.preset_summary_label)

        tessdata_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.tessdata_best_check = Gtk.CheckButton(
            label="Use high-accuracy tessdata_best models (TESSDATA_PREFIX)"
        )
        self.tessdata_best_check.set_active(bool(self.capabilities.best_languages))
        self.tessdata_best_check.set_hexpand(True)
        self.tessdata_best_check.connect("toggled", self._on_tessdata_best_toggled)
        tessdata_row.append(self.tessdata_best_check)

        self.download_best_button = Gtk.Button(label="Download tessdata_best")
        self.download_best_button.connect("clicked", self._on_download_best_clicked)
        tessdata_row.append(self.download_best_button)
        content_box.append(tessdata_row)

        dict_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.tesseract_config_check = Gtk.CheckButton(
            label="Apply profile --tesseract-config & DE/EN dictionaries"
        )
        self.tesseract_config_check.set_active(True)
        self.tesseract_config_check.set_hexpand(True)
        self.tesseract_config_check.connect("toggled", self._on_tesseract_config_toggled)
        dict_row.append(self.tesseract_config_check)

        open_dict_button = Gtk.Button(label="Open Dictionaries")
        open_dict_button.connect("clicked", self._on_open_dictionaries_clicked)
        dict_row.append(open_dict_button)
        content_box.append(dict_row)

        plugin_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.plugin_contrast_check = Gtk.CheckButton(label="Contrast/gamma")
        self.plugin_highlighter_check = Gtk.CheckButton(label="Suppress highlighters")
        self.plugin_flatten_check = Gtk.CheckButton(label="Flatten zebra/shadows")
        self.plugin_thicken_check = Gtk.CheckButton(label="Reinforce monospace")
        self.quality_fallback_check = Gtk.CheckButton(label="Two-pass fallback")
        self.quality_fallback_check.set_active(True)
        for toggle in (
            self.plugin_contrast_check,
            self.plugin_highlighter_check,
            self.plugin_flatten_check,
            self.plugin_thicken_check,
            self.quality_fallback_check,
        ):
            toggle.connect("toggled", self._on_plugin_or_fallback_toggled)
            plugin_row.append(toggle)
        content_box.append(plugin_row)

        self.queue_listbox = Gtk.ListBox()
        self.queue_listbox.add_css_class("boxed-list")
        drop_target = Gtk.DropTarget.new(Gio.File, Gdk.DragAction.COPY)
        drop_target.connect("drop", self._on_file_dropped)
        self.queue_listbox.add_controller(drop_target)

        queue_scroll = Gtk.ScrolledWindow(vexpand=True)
        queue_scroll.set_child(self.queue_listbox)
        content_box.append(queue_scroll)

        command_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.command_entry = Gtk.Entry(editable=False, hexpand=True)
        command_row.append(self.command_entry)

        copy_button = Gtk.Button(label="Copy CLI")
        copy_button.connect("clicked", self._on_copy_command_clicked)
        command_row.append(copy_button)
        content_box.append(command_row)

        self.status_label = Gtk.Label(xalign=0.0, label="Ready (Drop PDF files or click Add PDFs)")
        content_box.append(self.status_label)

        self._apply_preset("auto-smart")

    def _apply_preset(self, preset_id: str) -> None:
        preset = self.presets[preset_id]
        use_profile_cfg = self.tesseract_config_check.get_active()
        self.plugin_contrast_check.set_active(preset.config.plugin_enhance_contrast)
        self.plugin_highlighter_check.set_active(preset.config.plugin_suppress_highlighter)
        self.plugin_flatten_check.set_active(preset.config.plugin_flatten_background)
        self.plugin_thicken_check.set_active(preset.config.plugin_thicken_strokes)
        self.quality_fallback_check.set_active(preset.config.enable_quality_fallback)
        self.config = replace(
            preset.config,
            use_tessdata_best=self.tessdata_best_check.get_active(),
            use_tesseract_config=use_profile_cfg,
            use_dictionaries=use_profile_cfg,
            use_system_dictionaries=use_profile_cfg,
        )
        self.preset_summary_label.set_label(preset.summary)
        self._refresh_command_preview()

    def _refresh_command_preview(self) -> None:
        sample_in = self.queue_paths[0] if self.queue_paths else Path("input.pdf")
        sample_out = resolve_output_path(sample_in)
        command = build_ocrmypdf_command(sample_in, sample_out, self.config, self.capabilities)
        tessdata_prefix = (
            self.capabilities.tessdata_best_dir if self.config.use_tessdata_best else None
        )
        self.command_entry.set_text(
            format_command_preview(command, tessdata_prefix=tessdata_prefix)
        )

    def _on_tessdata_best_toggled(self, _check: Gtk.CheckButton) -> None:
        self.config = replace(
            self.config,
            use_tessdata_best=self.tessdata_best_check.get_active(),
        )
        self._refresh_command_preview()

    def _on_tesseract_config_toggled(self, _check: Gtk.CheckButton) -> None:
        use_profile_cfg = self.tesseract_config_check.get_active()
        self.config = replace(
            self.config,
            use_tesseract_config=use_profile_cfg,
            use_dictionaries=use_profile_cfg,
            use_system_dictionaries=use_profile_cfg,
        )
        self._refresh_command_preview()

    def _on_plugin_or_fallback_toggled(self, _check: Gtk.CheckButton) -> None:
        self.config = replace(
            self.config,
            plugin_enhance_contrast=self.plugin_contrast_check.get_active(),
            plugin_suppress_highlighter=self.plugin_highlighter_check.get_active(),
            plugin_flatten_background=self.plugin_flatten_check.get_active(),
            plugin_thicken_strokes=self.plugin_thicken_check.get_active(),
            enable_quality_fallback=self.quality_fallback_check.get_active(),
        )
        self._refresh_command_preview()

    def _on_open_dictionaries_clicked(self, _button: Gtk.Button) -> None:
        ensure_user_dictionaries(self.capabilities.dictionaries_dir)
        Gio.AppInfo.launch_default_for_uri(self.capabilities.dictionaries_dir.as_uri(), None)
        self.status_label.set_label(
            f"Opened user dictionaries: {self.capabilities.dictionaries_dir}"
        )

    def _on_download_best_clicked(self, _button: Gtk.Button) -> None:
        languages = self.config.languages or ["deu", "eng"]
        self.download_best_button.set_sensitive(False)
        self.status_label.set_label(f"Downloading tessdata_best ({'+'.join(languages)})...")

        def worker() -> None:
            succeeded = False
            error_message = ""
            try:
                download_tessdata_best(
                    languages,
                    on_progress=lambda msg: GLib.idle_add(self.status_label.set_label, msg),
                )
                succeeded = True
            except (RuntimeError, ValueError) as error:
                error_message = str(error)
            GLib.idle_add(self._on_download_best_finished, succeeded, error_message)

        threading.Thread(target=worker, daemon=True).start()

    def _on_download_best_finished(self, succeeded: bool, error_message: str) -> None:
        self.download_best_button.set_sensitive(True)
        self.capabilities = probe_system_capabilities()
        if succeeded:
            self.tessdata_best_check.set_active(True)
            self.status_label.set_label(
                f"tessdata_best installed in {self.capabilities.tessdata_best_dir}"
            )
        else:
            self.status_label.set_label(f"Download failed: {error_message}")
        self._refresh_command_preview()

    def _on_preset_selected(self, dropdown: Gtk.DropDown, _param: object) -> None:
        index = dropdown.get_selected()
        if 0 <= index < len(self.preset_ids):
            self._apply_preset(self.preset_ids[index])

    def _on_file_dropped(
        self, _target: Gtk.DropTarget, value: object, _x: float, _y: float
    ) -> bool:
        if isinstance(value, Gio.File):
            path_str = value.get_path()
            if path_str and path_str.lower().endswith(".pdf"):
                self._append_pdf(Path(path_str))
                return True
        return False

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
        dialog.add_filter(pdf_filter)

        def on_response(native: Gtk.FileChooserNative, response_id: int) -> None:
            if response_id == Gtk.ResponseType.ACCEPT:
                files = native.get_files()
                for idx in range(files.get_n_items()):
                    item = files.get_item(idx)
                    if isinstance(item, Gio.File) and item.get_path():
                        self._append_pdf(Path(item.get_path()))
            native.destroy()

        dialog.connect("response", on_response)
        dialog.show()

    def _append_pdf(self, pdf_path: Path) -> None:
        if pdf_path in self.queue_paths:
            return
        self.queue_paths.append(pdf_path)
        row = Adw.ActionRow(title=pdf_path.name, subtitle=str(pdf_path.parent))
        self.queue_listbox.append(row)
        self._refresh_command_preview()

    def _on_copy_command_clicked(self, _button: Gtk.Button) -> None:
        display = Gdk.Display.get_default()
        if display is not None:
            display.get_clipboard().set(self.command_entry.get_text())
            self.status_label.set_label("Copied OCRmyPDF command to clipboard.")

    def _on_run_clicked(self, _button: Gtk.Button) -> None:
        if not self.queue_paths:
            self.status_label.set_label("Add at least one PDF file before running OCR.")
            return
        issues = [
            issue
            for issue in validate_pipeline_config(self.config, self.capabilities)
            if issue.severity == "error"
        ]
        if issues:
            self.status_label.set_label(issues[0].message)
            return

        self.run_button.set_sensitive(False)
        files_snapshot = list(self.queue_paths)
        config_snapshot = self.config

        def worker() -> None:
            completed_count = 0
            for pdf_path in files_snapshot:
                output_path = resolve_output_path(pdf_path)
                GLib.idle_add(self.status_label.set_label, f"Processing {pdf_path.name}...")
                result = run_ocrmypdf_job(
                    pdf_path, output_path, config_snapshot, self.capabilities
                )
                if result.succeeded:
                    completed_count += 1
            GLib.idle_add(
                self.status_label.set_label,
                f"Finished {completed_count}/{len(files_snapshot)} PDF documents.",
            )
            GLib.idle_add(self.run_button.set_sensitive, True)

        threading.Thread(target=worker, daemon=True).start()


class MintOcrGtk4Application(Adw.Application):
    """Optional GTK4/libadwaita application synced to active system theme."""

    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.FLAGS_NONE)

    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.DEFAULT)

    def do_activate(self) -> None:
        window = self.props.active_window
        if window is None:
            window = MintOcrGtk4Window(self)
        window.present()


def launch_gtk4(argv: list[str]) -> int:
    """Start the supplemental GTK4/libadwaita desktop application."""
    application = MintOcrGtk4Application()
    return application.run(argv)
