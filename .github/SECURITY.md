# Security Policy

## Supported Versions

MintOCR Workbench follows [Semantic Versioning 2.0.0](https://semver.org/). Security updates apply to the latest minor release of the active major branch:

| Version | Supported |
| ------- | --------- |
| 0.1.x   | Yes       |

## Reporting a Vulnerability

OCRmyPDF processes untrusted PDF files via Ghostscript, QPDF, Tesseract, and unpaper. If you discover a command-injection issue, unsafe path handling, or packaging flaw in MintOCR Workbench:

1. Do **not** open a public GitHub issue with exploit payloads.
2. Use GitHub's private Security Advisory ("Report a vulnerability") on the repository.
3. Include affected version (`mintocr-workbench --version`), distribution, and minimal reproduction steps.

All subprocess invocations in `mintocr_workbench/core.py` strictly pass argument lists to `subprocess.Popen` (`shell=False`) to prevent shell injection.
