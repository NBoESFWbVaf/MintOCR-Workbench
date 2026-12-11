# Architecture & Wayland Design

MintOCR Workbench follows the engineering directives in [`AGENTS.md`](../AGENTS.md): **Locality of Behavior**, **KISS / YAGNI**, zero speculative abstractions, and zero external PyPI dependencies.

## Layered Architecture

```text
mintocr_workbench/
├── __init__.py   # SemVer __version__, APP_ID (io.github.mintocr.Workbench)
├── core.py       # Presets, validator, host capability prober, command builder, runner
├── ui_gtk3.py    # Primary GTK3 frontend (Wayland + X11, native user theme)
├── ui_gtk4.py    # Optional GTK4 / libadwaita frontend (--toolkit gtk4)
├── main.py       # CLI entrypoint and toolkit selector (GTK3-first default)
└── __main__.py   # python3 -m mintocr_workbench launcher
```

## GTK3-First with Optional GTK4 / libadwaita

- **Primary Frontend (`ui_gtk3.py`)**: Targets `gir1.2-gtk-3.0`, which ships pre-installed on Linux Mint 22.3 Cinnamon, Debian Xfce/MATE/Cinnamon, and Ubuntu Desktop. It is the default backend (`mintocr-workbench` or `--toolkit gtk3`).
- **Supplemental Frontend (`ui_gtk4.py`)**: Targets `gir1.2-gtk-4.0` and `gir1.2-adw-1` for GNOME/Wayland users who opt in via `--toolkit gtk4` or `./install.sh --with-gtk4`. In `debian/control`, GTK4/libadwaita packages are listed strictly under `Suggests:` so GTK3 systems never pull extra runtime libraries.
- **Graceful Fallback**: Requesting `--toolkit gtk4` on a host without GTK4/libadwaita prints a clear diagnostic and falls back cleanly to GTK3.

## Active User Theme Inheritance (Light & Dark Mode)

MintOCR Workbench never overrides desktop colors with custom CSS:

- **GTK3:** Uses standard system widgets and `Gtk.Settings.get_default()`, automatically matching the user's active Cinnamon Mint-Y, Mint-Y-Dark, Adwaita, or Yaru theme.
- **GTK4 / libadwaita:** Configures `Adw.StyleManager.get_default().set_color_scheme(Adw.ColorScheme.DEFAULT)`, reacting live to XDG Desktop Portal dark/light switches.

## Wayland & X11 Compatibility Guarantees

Both GUI frontends operate natively under Wayland (without requiring XWayland) and X11:

1. **No X11-only APIs:** Static unit tests (`tests/test_core.py`) forbid importing `GdkX11`, calling `.move(...)`, invoking `xclip`/`xdotool`, or hardcoding `GDK_BACKEND=x11`.
2. **XDG Desktop Portal Dialogs:** File and directory selection uses `Gtk.FileChooserNative`, integrating with portal backends on Wayland and native GTK dialogs on X11.
3. **Freedesktop Application Identity:** The `Gtk.Application` ID (`io.github.mintocr.Workbench`) matches `data/io.github.mintocr.Workbench.desktop` and `StartupWMClass`, ensuring Wayland compositors resolve window icons and taskbar grouping accurately.
4. **Safe Subprocess Execution:** OCRmyPDF is invoked strictly via `subprocess.Popen(argv, shell=False)` inside a background daemon thread, dispatching UI updates safely through `GLib.idle_add`.
