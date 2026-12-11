/**
 * Single Source of Truth loader: imports the actual Linux repository files
 * directly from the workspace via Vite `?raw` imports so the Web Workbench,
 * Documentation Hub, and .tar.gz Release Exporter stay 100% synchronized with
 * the files pushed to GitHub.
 */

import agentsMd from '../AGENTS.md?raw';
import gitignoreRaw from '../.gitignore?raw';
import gitattributesRaw from '../.gitattributes?raw';
import installSh from '../install.sh?raw';
import pyprojectToml from '../pyproject.toml?raw';
import readmeMd from '../README.md?raw';
import changelogMd from '../CHANGELOG.md?raw';
import contributingMd from '../CONTRIBUTING.md?raw';
import licenseTxt from '../LICENSE?raw';

import pkgInitPy from '../mintocr_workbench/__init__.py?raw';
import pkgClassifierPy from '../mintocr_workbench/classifier.py?raw';
import pkgCorePy from '../mintocr_workbench/core.py?raw';
import pkgDictPy from '../mintocr_workbench/dictionaries.py?raw';
import pkgPluginPy from '../mintocr_workbench/ocrmypdf_plugin.py?raw';
import pkgGtk3Py from '../mintocr_workbench/ui_gtk3.py?raw';
import pkgGtk4Py from '../mintocr_workbench/ui_gtk4.py?raw';
import pkgMainPy from '../mintocr_workbench/main.py?raw';
import pkgDunderMainPy from '../mintocr_workbench/__main__.py?raw';
import testCorePy from '../tests/test_core.py?raw';

import desktopEntry from '../data/io.github.mintocr.Workbench.desktop?raw';
import appIconSvg from '../data/io.github.mintocr.Workbench.svg?raw';
import buildDebSh from '../scripts/build-deb.sh?raw';

import debianControl from '../debian/control?raw';
import debianRules from '../debian/rules?raw';
import debianChangelog from '../debian/changelog?raw';
import debianCopyright from '../debian/copyright?raw';

import ghCiYml from '../.github/workflows/ci.yml?raw';
import ghReleaseYml from '../.github/workflows/release.yml?raw';
import ghDependabotYml from '../.github/dependabot.yml?raw';
import ghBugReportYml from '../.github/ISSUE_TEMPLATE/bug_report.yml?raw';
import ghFeatureReqYml from '../.github/ISSUE_TEMPLATE/feature_request.yml?raw';
import ghPrTemplateMd from '../.github/PULL_REQUEST_TEMPLATE.md?raw';
import ghSecurityMd from '../.github/SECURITY.md?raw';
import ghCodeowners from '../.github/CODEOWNERS?raw';

import docInstallMd from '../docs/INSTALLATION.md?raw';
import docOptimizationMd from '../docs/OPTIMIZATION_GUIDE.md?raw';
import docArchMd from '../docs/ARCHITECTURE.md?raw';
import docPackagingMd from '../docs/PACKAGING_DEBIAN.md?raw';

export type RepositoryCategory =
  | 'Core & Installer'
  | 'GTK3 UI (Primary)'
  | 'GTK4 / libadwaita (Optional)'
  | 'Debian Packaging'
  | '.github CI/CD'
  | 'Docs & Governance';

export interface RepositoryFile {
  path: string;
  category: RepositoryCategory;
  language: string;
  description: string;
  content: string;
  executable?: boolean;
}

export const REPOSITORY_FILES: RepositoryFile[] = [
  {
    path: 'install.sh',
    category: 'Core & Installer',
    language: 'bash',
    description: 'Turnkey APT installer (python3-pil, deu+eng, wngerman+wamerican, GTK3 default, optional --with-tessdata-best & --with-gtk4)',
    content: installSh,
    executable: true,
  },
  {
    path: 'mintocr_workbench/__init__.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'SemVer v0.5.1 package metadata and Freedesktop APP_ID',
    content: pkgInitPy,
  },
  {
    path: 'mintocr_workbench/classifier.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Per-page document template classifier (bank/monospace, photos, scans, tables) and mixed-PDF page-run splitter/merger',
    content: pkgClassifierPy,
  },
  {
    path: 'mintocr_workbench/core.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Toolkit-independent OCR presets (Auto-Smart default + Bank/Monospace), tessdata_best manager, two-pass IBAN/dict fallback, and runner',
    content: pkgCorePy,
  },
  {
    path: 'mintocr_workbench/dictionaries.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Profile --tesseract-config generator, DE/EN + banking dictionaries, and ISO 13616 IBAN Mod-97 & numeric integrity scorer',
    content: pkgDictPy,
  },
  {
    path: 'mintocr_workbench/ocrmypdf_plugin.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Pillow OCRmyPDF filter_ocr_image plugin: HSV highlighter removal, zebra/shadow flattening, monospace stroke reinforcement, and contrast/gamma',
    content: pkgPluginPy,
  },
  {
    path: 'mintocr_workbench/main.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'GTK3-first CLI entrypoint with --toolkit, --analyze-pdf, --download-tessdata-best, --init-dictionaries, --check-dictionary, and --check-system',
    content: pkgMainPy,
  },
  {
    path: 'mintocr_workbench/__main__.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Module launcher for python3 -m mintocr_workbench',
    content: pkgDunderMainPy,
  },
  {
    path: 'tests/test_core.py',
    category: 'Core & Installer',
    language: 'python',
    description: 'Deterministic unittest suite covering presets, flag conflicts, and Wayland safety',
    content: testCorePy,
  },
  {
    path: 'pyproject.toml',
    category: 'Core & Installer',
    language: 'toml',
    description: 'PEP 621 project metadata with zero PyPI runtime dependencies',
    content: pyprojectToml,
  },
  {
    path: '.gitignore',
    category: 'Core & Installer',
    language: 'gitignore',
    description: 'Ignores build caches, Python bytecode, Debian artifacts, and secrets while keeping web preview intact',
    content: gitignoreRaw,
  },
  {
    path: '.gitattributes',
    category: 'Core & Installer',
    language: 'text',
    description: 'Uses export-ignore so GitHub release tarballs contain strictly the native Linux app',
    content: gitattributesRaw,
  },
  {
    path: 'mintocr_workbench/ui_gtk3.py',
    category: 'GTK3 UI (Primary)',
    language: 'python',
    description: 'Primary Wayland/X11 GTK3 desktop window inheriting active user desktop theme',
    content: pkgGtk3Py,
  },
  {
    path: 'data/io.github.mintocr.Workbench.desktop',
    category: 'GTK3 UI (Primary)',
    language: 'ini',
    description: 'Freedesktop launcher matching Wayland app_id with optional GTK4 action',
    content: desktopEntry,
  },
  {
    path: 'data/io.github.mintocr.Workbench.svg',
    category: 'GTK3 UI (Primary)',
    language: 'xml',
    description: 'Scalable Mint-Y inspired Freedesktop application icon',
    content: appIconSvg,
  },
  {
    path: 'mintocr_workbench/ui_gtk4.py',
    category: 'GTK4 / libadwaita (Optional)',
    language: 'python',
    description: 'Optional GTK4/libadwaita frontend synced to system theme via Adw.StyleManager',
    content: pkgGtk4Py,
  },
  {
    path: 'debian/control',
    category: 'Debian Packaging',
    language: 'debcontrol',
    description: 'Minimal stable GTK3 Depends with optional GTK4/libadwaita under Suggests',
    content: debianControl,
  },
  {
    path: 'debian/rules',
    category: 'Debian Packaging',
    language: 'makefile',
    description: 'Debhelper build rules executing unittest suite during .deb build',
    content: debianRules,
    executable: true,
  },
  {
    path: 'debian/changelog',
    category: 'Debian Packaging',
    language: 'text',
    description: 'Debian package changelog for v0.5.1-1',
    content: debianChangelog,
  },
  {
    path: 'debian/copyright',
    category: 'Debian Packaging',
    language: 'text',
    description: 'DEP-5 machine-readable MIT copyright declaration',
    content: debianCopyright,
  },
  {
    path: 'scripts/build-deb.sh',
    category: 'Debian Packaging',
    language: 'bash',
    description: 'Helper script invoking dpkg-buildpackage -us -uc -b',
    content: buildDebSh,
    executable: true,
  },
  {
    path: '.github/workflows/ci.yml',
    category: '.github CI/CD',
    language: 'yaml',
    description: 'Ubuntu 24.04 & Debian 12 matrix testing shellcheck, GTK3/GTK4 imports, and .deb',
    content: ghCiYml,
  },
  {
    path: '.github/workflows/release.yml',
    category: '.github CI/CD',
    language: 'yaml',
    description: 'SemVer tag-triggered release workflow attaching .deb and SHA256SUMS.txt',
    content: ghReleaseYml,
  },
  {
    path: '.github/dependabot.yml',
    category: '.github CI/CD',
    language: 'yaml',
    description: 'Monthly Dependabot maintenance for GitHub Actions',
    content: ghDependabotYml,
  },
  {
    path: '.github/ISSUE_TEMPLATE/bug_report.yml',
    category: '.github CI/CD',
    language: 'yaml',
    description: 'Structured bug report form capturing distro, GTK toolkit, and --check-system output',
    content: ghBugReportYml,
  },
  {
    path: '.github/ISSUE_TEMPLATE/feature_request.yml',
    category: '.github CI/CD',
    language: 'yaml',
    description: 'Feature proposal form enforcing stable Debian/Ubuntu & Wayland compatibility',
    content: ghFeatureReqYml,
  },
  {
    path: '.github/PULL_REQUEST_TEMPLATE.md',
    category: '.github CI/CD',
    language: 'markdown',
    description: 'Pull request checklist aligned with AGENTS.md directives',
    content: ghPrTemplateMd,
  },
  {
    path: '.github/SECURITY.md',
    category: '.github CI/CD',
    language: 'markdown',
    description: 'Security reporting policy and shell=False subprocess guarantees',
    content: ghSecurityMd,
  },
  {
    path: '.github/CODEOWNERS',
    category: '.github CI/CD',
    language: 'text',
    description: 'Repository ownership rules for CI, Debian packaging, and AGENTS.md',
    content: ghCodeowners,
  },
  {
    path: 'AGENTS.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Supreme engineering directive governing architecture, naming, LoB, and testing',
    content: agentsMd,
  },
  {
    path: 'README.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Primary English project overview, quick install, and preset summary',
    content: readmeMd,
  },
  {
    path: 'CHANGELOG.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Keep-a-Changelog + Semantic Versioning 2.0.0 history (v0.5.1)',
    content: changelogMd,
  },
  {
    path: 'CONTRIBUTING.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'English Conventional Commits, verification workflow, and dependency policy',
    content: contributingMd,
  },
  {
    path: 'LICENSE',
    category: 'Docs & Governance',
    language: 'text',
    description: 'MIT open-source license',
    content: licenseTxt,
  },
  {
    path: 'docs/INSTALLATION.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Detailed APT dependency matrix and install.sh guide for Mint, Debian, and Ubuntu',
    content: docInstallMd,
  },
  {
    path: 'docs/OPTIMIZATION_GUIDE.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Technical rationale for oversampling, deskew, Sauvola thresholding, and table masks',
    content: docOptimizationMd,
  },
  {
    path: 'docs/ARCHITECTURE.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Shared Python core, GTK3-first + GTK4/libadwaita layering, and Wayland guarantees',
    content: docArchMd,
  },
  {
    path: 'docs/PACKAGING_DEBIAN.md',
    category: 'Docs & Governance',
    language: 'markdown',
    description: 'Debian .deb build instructions, CI matrix, and SemVer release tagging guide',
    content: docPackagingMd,
  },
];

export const DOCUMENTATION_ENTRIES = REPOSITORY_FILES.filter(
  (file) => file.category === 'Docs & Governance',
);
