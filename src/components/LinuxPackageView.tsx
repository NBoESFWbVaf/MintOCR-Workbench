import { useMemo, useState } from 'react';
import { Check, Copy, Download, FileCode2, Terminal } from 'lucide-react';
import { AVAILABLE_LANGUAGES, SUPPORTED_DISTROS } from '../ocrEngine';
import { REPOSITORY_FILES, type RepositoryCategory } from '../repositoryFiles';

interface LinuxPackageViewProps {
  selectedLanguages: string[];
  onExportTarGz: () => void;
  exportingArchive: boolean;
}

const CATEGORIES: ('All' | RepositoryCategory)[] = [
  'All',
  'Core & Installer',
  'GTK3 UI (Primary)',
  'GTK4 / libadwaita (Optional)',
  'Debian Packaging',
  '.github CI/CD',
  'Docs & Governance',
];

export function LinuxPackageView({
  selectedLanguages,
  onExportTarGz,
  exportingArchive,
}: LinuxPackageViewProps) {
  const [activeCategory, setActiveCategory] = useState<'All' | RepositoryCategory>('All');
  const [selectedPath, setSelectedPath] = useState<string>('install.sh');
  const [includeGtk4, setIncludeGtk4] = useState<boolean>(false);
  const [includeTessdataBest, setIncludeTessdataBest] = useState<boolean>(true);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const filteredFiles = useMemo(
    () =>
      activeCategory === 'All'
        ? REPOSITORY_FILES
        : REPOSITORY_FILES.filter((file) => file.category === activeCategory),
    [activeCategory],
  );

  const activeFile = useMemo(
    () =>
      REPOSITORY_FILES.find((file) => file.path === selectedPath) ??
      filteredFiles[0] ??
      REPOSITORY_FILES[0],
    [selectedPath, filteredFiles],
  );

  const effectiveLangs = selectedLanguages.length > 0 ? selectedLanguages : ['deu', 'eng'];

  const installCommand = useMemo(() => {
    const parts = ['./install.sh'];
    if (includeTessdataBest) {
      parts.push('--with-tessdata-best');
    }
    if (includeGtk4) {
      parts.push('--with-gtk4');
    }
    const langString = effectiveLangs.join(' ');
    if (langString !== 'deu eng') {
      parts.push(`--langs "${langString}"`);
    }
    return parts.join(' ');
  }, [includeGtk4, includeTessdataBest, effectiveLangs]);

  const aptCommand = useMemo(() => {
    const packages = [
      'python3',
      'python3-gi',
      'python3-gi-cairo',
      'python3-pil',
      'gir1.2-gtk-3.0',
      'ocrmypdf',
      'tesseract-ocr',
      ...effectiveLangs.map((lang) => `tesseract-ocr-${lang}`),
      'unpaper',
      'wngerman',
      'wamerican',
    ];
    if (includeGtk4) {
      packages.push('gir1.2-gtk-4.0', 'gir1.2-adw-1');
    }
    return `sudo apt update && sudo apt install -y --no-install-recommends ${packages.join(' ')}`;
  }, [includeGtk4, effectiveLangs]);

  const conventionalCommitMessage =
    'fix(ocr): prevent 1-bit dithering, restore PSM 3 layout, and add fragmented-line fallback (v0.5.1)';

  const copyText = async (id: string, value: string) => {
    try {
      await navigator.clipboard.writeText(value);
      setCopiedId(id);
      setTimeout(() => setCopiedId((prev) => (prev === id ? null : prev)), 1800);
    } catch {
      // Ignore clipboard permission errors in restricted iframes
    }
  };

  const downloadSingleFile = (path: string, content: string) => {
    const blob = new Blob([content], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = path.split('/').pop() || 'file.txt';
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
            Linux Native Package &amp; GitHub Repository
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-muted)]">
            Live view of all {REPOSITORY_FILES.length} native Linux repository files ready for GitHub
            push. `.gitattributes` excludes web-preview files from GitHub release archives without
            affecting AI Studio preview.
          </p>
        </div>

        <button
          type="button"
          onClick={onExportTarGz}
          disabled={exportingArchive}
          className="inline-flex items-center gap-2 rounded-md bg-[var(--mint-accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--mint-accent-hover)] disabled:opacity-60 whitespace-nowrap shrink-0"
        >
          <Download className="h-3.5 w-3.5" />
          {exportingArchive ? 'Building Archive...' : 'Download .tar.gz (v0.5.1)'}
        </button>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-7 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-4 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Terminal className="h-4 w-4 text-[var(--mint-accent)]" />
              <h2 className="text-sm font-semibold text-[var(--ink)]">
                Turnkey Installer &amp; Minimal Stable APT Dependencies
              </h2>
            </div>
            <div className="flex flex-wrap items-center gap-4">
              <label className="flex items-center gap-2 text-xs text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeTessdataBest}
                  onChange={(e) => setIncludeTessdataBest(e.target.checked)}
                  className="accent-[var(--mint-accent)]"
                />
                <span>
                  Download <code className="font-mono text-[11px]">tessdata_best</code>
                </span>
              </label>
              <label className="flex items-center gap-2 text-xs text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeGtk4}
                  onChange={(e) => setIncludeGtk4(e.target.checked)}
                  className="accent-[var(--mint-accent)]"
                />
                <span>Include GTK4 (`--with-gtk4`)</span>
              </label>
            </div>
          </div>

          <div className="space-y-3">
            <div>
              <div className="mb-1 flex items-center justify-between text-xs text-[var(--ink-muted)]">
                <span>1. Turnkey installer after git clone (Debian / Ubuntu / Linux Mint 22.3)</span>
                <button
                  type="button"
                  onClick={() => copyText('install-sh', `bash ${installCommand.replace(/^\.\//, '')}`)}
                  className="inline-flex items-center gap-1 font-medium text-[var(--mint-accent)] hover:underline"
                >
                  {copiedId === 'install-sh' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedId === 'install-sh' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] px-3 py-2 font-mono text-xs text-[var(--ink)]">
                bash {installCommand.replace(/^\.\//, '')}
              </pre>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between text-xs text-[var(--ink-muted)]">
                <span>2. Equivalent stable APT dependency command (zero PyPI / zero PPAs)</span>
                <button
                  type="button"
                  onClick={() => copyText('apt-cmd', aptCommand)}
                  className="inline-flex items-center gap-1 font-medium text-[var(--mint-accent)] hover:underline"
                >
                  {copiedId === 'apt-cmd' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedId === 'apt-cmd' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] px-3 py-2 font-mono text-xs text-[var(--ink)]">
                {aptCommand}
              </pre>
            </div>

            <div>
              <div className="mb-1 flex items-center justify-between text-xs text-[var(--ink-muted)]">
                <span>3. Suggested English Conventional Commit for your GitHub push</span>
                <button
                  type="button"
                  onClick={() => copyText('commit-msg', conventionalCommitMessage)}
                  className="inline-flex items-center gap-1 font-medium text-[var(--mint-accent)] hover:underline"
                >
                  {copiedId === 'commit-msg' ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
                  {copiedId === 'commit-msg' ? 'Copied' : 'Copy'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] px-3 py-2 font-mono text-xs text-[var(--ink)]">
                {conventionalCommitMessage}
              </pre>
            </div>
          </div>
        </div>

        <div className="lg:col-span-5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-4">
          <h2 className="text-sm font-semibold text-[var(--ink)]">
            Stable Distribution Matrix (Wayland &amp; X11)
          </h2>
          <p className="mt-1 text-xs text-[var(--ink-muted)]">
            Verified stable repository versions · Active languages:{' '}
            <span className="font-mono text-[var(--ink)]">
              {effectiveLangs
                .map((code) => AVAILABLE_LANGUAGES.find((l) => l.code === code)?.code ?? code)
                .join('+')}
            </span>
          </p>

          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                  <th className="py-2 pr-3 font-medium">Distribution</th>
                  <th className="py-2 pr-3 font-medium">OCRmyPDF</th>
                  <th className="py-2 font-medium">GTK3 / Wayland</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--border-subtle)]">
                {SUPPORTED_DISTROS.map((distro) => (
                  <tr key={distro.id} className="hover:bg-[var(--surface-subtle)]/50">
                    <td className="py-2.5 pr-3">
                      <div className="font-medium text-[var(--ink)]">{distro.name}</div>
                      <div className="text-[11px] text-[var(--ink-muted)]">{distro.base}</div>
                    </td>
                    <td className="py-2.5 pr-3 font-mono tabular-nums text-[var(--ink)]">
                      {distro.ocrmypdfVersion}
                    </td>
                    <td className="py-2.5 text-[var(--ink-muted)]">
                      <div className="font-mono tabular-nums text-[var(--ink)]">
                        {distro.gtk3Version}
                      </div>
                      <div className="text-[11px]">Native Wayland + X11</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)]">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-4 py-3">
          <div className="flex flex-wrap items-center gap-1 rounded-md bg-[var(--surface-subtle)] p-1">
            {CATEGORIES.map((category) => (
              <button
                key={category}
                type="button"
                onClick={() => {
                  setActiveCategory(category);
                  const firstMatch =
                    category === 'All'
                      ? REPOSITORY_FILES[0]
                      : REPOSITORY_FILES.find((f) => f.category === category);
                  if (firstMatch) setSelectedPath(firstMatch.path);
                }}
                className={`rounded px-2.5 py-1 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                  activeCategory === category
                    ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                    : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                }`}
              >
                {category}
              </button>
            ))}
          </div>
          <span className="font-mono text-xs tabular-nums text-[var(--ink-muted)]">
            {filteredFiles.length} files
          </span>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-12">
          <div className="lg:col-span-4 max-h-[520px] overflow-y-auto border-b border-[var(--border-subtle)] lg:border-b-0 lg:border-r">
            <ul className="divide-y divide-[var(--border-subtle)]">
              {filteredFiles.map((file) => {
                const isSelected = activeFile?.path === file.path;
                return (
                  <li key={file.path}>
                    <button
                      type="button"
                      onClick={() => setSelectedPath(file.path)}
                      className={`w-full px-4 py-2.5 text-left transition-colors ${
                        isSelected
                          ? 'bg-[var(--mint-accent-soft)] text-[var(--ink)]'
                          : 'hover:bg-[var(--surface-subtle)]/60 text-[var(--ink)]'
                      }`}
                    >
                      <div className="flex items-center gap-2 font-mono text-xs font-medium">
                        <FileCode2 className="h-3.5 w-3.5 shrink-0 text-[var(--mint-accent)]" />
                        <span className="truncate">{file.path}</span>
                      </div>
                      <p className="mt-1 line-clamp-1 text-[11px] text-[var(--ink-muted)]">
                        {file.description}
                      </p>
                    </button>
                  </li>
                );
              })}
            </ul>
          </div>

          <div className="lg:col-span-8 flex flex-col">
            {activeFile && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] bg-[var(--surface-subtle)]/50 px-4 py-2.5">
                  <div>
                    <div className="font-mono text-xs font-semibold text-[var(--ink)]">
                      {activeFile.path}
                    </div>
                    <div className="text-[11px] text-[var(--ink-muted)]">
                      {activeFile.category} · {activeFile.content.split('\n').length} lines
                      {activeFile.executable ? ' · executable (0755)' : ''}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => copyText('active-file', activeFile.content)}
                      className="inline-flex items-center gap-1.5 rounded border border-[var(--border-subtle)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                    >
                      {copiedId === 'active-file' ? (
                        <Check className="h-3.5 w-3.5 text-[var(--status-ok)]" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                      {copiedId === 'active-file' ? 'Copied' : 'Copy'}
                    </button>
                    <button
                      type="button"
                      onClick={() => downloadSingleFile(activeFile.path, activeFile.content)}
                      className="inline-flex items-center gap-1.5 rounded border border-[var(--border-subtle)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                    >
                      <Download className="h-3.5 w-3.5" />
                      Save File
                    </button>
                  </div>
                </div>
                <pre className="max-h-[470px] overflow-auto bg-[var(--canvas)] p-4 font-mono text-xs leading-relaxed text-[var(--ink)]">
                  {activeFile.content}
                </pre>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
