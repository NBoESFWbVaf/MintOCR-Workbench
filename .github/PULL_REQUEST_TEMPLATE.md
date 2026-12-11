## Summary

- Concise summary of the change and why it is needed.

## Verification Checklist (per `AGENTS.md`)

- [ ] Code, comments, docstrings, and commit messages are in English.
- [ ] Unit tests pass (`python3 -m unittest discover -s tests -v`).
- [ ] Shell scripts pass `shellcheck install.sh scripts/build-deb.sh`.
- [ ] No new unstable or PyPI dependencies were introduced.
- [ ] Changes preserve Wayland and X11 compatibility and active desktop theme inheritance.
- [ ] Documentation (`README.md`, `docs/`, `CHANGELOG.md`) updated if user-facing behavior changed.
