# Contributing to MintOCR Workbench

Thank you for contributing to MintOCR Workbench. All contributions must follow the engineering directives in [`AGENTS.md`](AGENTS.md).

## Language Policy

- **Source code, comments, docstrings, UI labels, documentation, and git commit messages:** Strictly English.

## Commit Conventions

Use [Conventional Commits](https://www.conventionalcommits.org/) in English so Semantic Versioning releases remain unambiguous:

- `feat(core): add adaptive deskew threshold tuning` (MINOR bump)
- `fix(gtk3): prevent duplicate entries on drag-and-drop` (PATCH bump)
- `docs(optimization): clarify Sauvola thresholding on shadowed scans`
- `ci(debian): verify Bookworm and Noble package builds`
- `test(core): assert Wayland-only API boundaries`

## Local Verification Before Opening a Pull Request

Run all deterministic checks locally:

```bash
# 1. Run unit tests (zero external test runners required)
python3 -m unittest discover -s tests -v

# 2. Byte-compile all Python modules
python3 -m compileall -q mintocr_workbench tests

# 3. Validate shell scripts
shellcheck install.sh scripts/build-deb.sh

# 4. Verify CLI diagnostics
python3 -m mintocr_workbench --version
python3 -m mintocr_workbench --list-presets
```

## Dependency Discipline

MintOCR Workbench intentionally uses **zero PyPI dependencies** and relies strictly on packages available in **stable Debian and Ubuntu repositories**. Any pull request introducing unstable PPAs, third-party wheel dependencies, or X11-only desktop APIs will not be merged.
