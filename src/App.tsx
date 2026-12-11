import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react';
import {
  AlertTriangle,
  BookOpen,
  Check,
  Copy,
  Download,
  FileText,
  FolderArchive,
  Layers,
  Monitor,
  Moon,
  Play,
  Plus,
  Save,
  SlidersHorizontal,
  Square,
  Sun,
  Terminal,
  Trash2,
  Upload,
  Wrench,
} from 'lucide-react';
import {
  AVAILABLE_LANGUAGES,
  BUILTIN_PRESETS,
  INITIAL_SAMPLE_QUEUE,
  SUPPORTED_DISTROS,
  autoFixPipelineConfig,
  buildTarGzBlob,
  formatBytes,
  formatOcrmypdfCommand,
  generateBatchBashScript,
  inspectLocalPdf,
  validatePipelineConfig,
  type OcrPipelineConfig,
  type OptimizationPreset,
  type OutputFormat,
  type QueueDocument,
  type QueueStatus,
  type TargetDistro,
  type TextLayerStrategy,
  type ThresholdingMode,
} from './ocrEngine';
import { REPOSITORY_FILES } from './repositoryFiles';
import { PreprocessingLab } from './components/PreprocessingLab';
import { LinuxPackageView } from './components/LinuxPackageView';
import { DocumentationView } from './components/DocumentationView';

type WorkspaceSection = 'workbench' | 'lab' | 'package' | 'docs';
type ThemePreference = 'system' | 'light' | 'dark';
type OutputTab = 'cli' | 'bash' | 'logs';

const CUSTOM_PRESETS_STORAGE_KEY = 'mintocr-custom-presets-v1';
const THEME_STORAGE_KEY = 'mintocr-theme-preference';

function loadStoredCustomPresets(): OptimizationPreset[] {
  try {
    const raw = localStorage.getItem(CUSTOM_PRESETS_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export default function App() {
  const [activeSection, setActiveSection] = useState<WorkspaceSection>('workbench');
  const [themePreference, setThemePreference] = useState<ThemePreference>(() => {
    try {
      const saved = localStorage.getItem(THEME_STORAGE_KEY);
      if (saved === 'light' || saved === 'dark' || saved === 'system') return saved;
    } catch {
      // Ignore restricted storage
    }
    return 'system';
  });
  const [systemPrefersDark, setSystemPrefersDark] = useState<boolean>(() =>
    typeof window !== 'undefined'
      ? window.matchMedia('(prefers-color-scheme: dark)').matches
      : false,
  );

  useEffect(() => {
    const mediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const handleChange = (event: MediaQueryListEvent) => {
      setSystemPrefersDark(event.matches);
    };
    setSystemPrefersDark(mediaQuery.matches);
    mediaQuery.addEventListener('change', handleChange);
    return () => mediaQuery.removeEventListener('change', handleChange);
  }, []);

  useEffect(() => {
    const isDark =
      themePreference === 'dark' || (themePreference === 'system' && systemPrefersDark);
    document.documentElement.classList.toggle('dark', isDark);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, themePreference);
    } catch {
      // Ignore restricted storage
    }
  }, [themePreference, systemPrefersDark]);

  const [customPresets, setCustomPresets] = useState<OptimizationPreset[]>(loadStoredCustomPresets);
  const allPresets = useMemo(() => [...BUILTIN_PRESETS, ...customPresets], [customPresets]);
  const [config, setConfig] = useState<OcrPipelineConfig>(BUILTIN_PRESETS[0].config);
  const [newPresetTitle, setNewPresetTitle] = useState<string>('');
  const [showPresetCreator, setShowPresetCreator] = useState<boolean>(false);

  const [queue, setQueue] = useState<QueueDocument[]>(INITIAL_SAMPLE_QUEUE);
  const [selectedDocId, setSelectedDocId] = useState<string | null>(INITIAL_SAMPLE_QUEUE[0].id);
  const [queueSearch, setQueueSearch] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<'all' | QueueStatus>('all');
  const [isDraggingFiles, setIsDraggingFiles] = useState<boolean>(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [isRunningBatch, setIsRunningBatch] = useState<boolean>(false);
  const cancelRunRef = useRef<boolean>(false);
  const [outputTab, setOutputTab] = useState<OutputTab>('cli');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);
  const [exportingArchive, setExportingArchive] = useState<boolean>(false);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const showToast = (message: string) => {
    setToastMessage(message);
    setTimeout(() => {
      setToastMessage((prev) => (prev === message ? null : prev));
    }, 3200);
  };

  const validationIssues = useMemo(() => validatePipelineConfig(config), [config]);
  const blockingErrors = useMemo(
    () => validationIssues.filter((issue) => issue.severity === 'error'),
    [validationIssues],
  );

  const selectedDoc = useMemo(
    () => queue.find((doc) => doc.id === selectedDocId) ?? queue[0] ?? null,
    [queue, selectedDocId],
  );

  const filteredQueue = useMemo(() => {
    const query = queueSearch.trim().toLowerCase();
    return queue.filter((doc) => {
      if (statusFilter !== 'all' && doc.status !== statusFilter) return false;
      if (!query) return true;
      return (
        doc.filename.toLowerCase().includes(query) ||
        doc.detectedRisk.toLowerCase().includes(query)
      );
    });
  }, [queue, queueSearch, statusFilter]);

  const cliCommandPreview = useMemo(
    () => formatOcrmypdfCommand(selectedDoc ? selectedDoc.filename : 'input.pdf', config),
    [selectedDoc, config],
  );

  const batchScriptPreview = useMemo(
    () => generateBatchBashScript(queue, config),
    [queue, config],
  );

  const updateConfig = (patch: Partial<OcrPipelineConfig>) => {
    setConfig((prev) => ({ ...prev, ...patch }));
  };

  const applyPreset = (presetId: string) => {
    const preset = allPresets.find((item) => item.id === presetId);
    if (!preset) return;
    setConfig({
      ...preset.config,
      languages: [...preset.config.languages],
      useTessdataBest: config.useTessdataBest,
      useTesseractConfig: config.useTesseractConfig,
      targetDistro: config.targetDistro,
    });
  };

  const handleSaveCustomPreset = () => {
    const trimmed = newPresetTitle.trim();
    if (!trimmed) return;
    const customId = `custom-${Date.now()}`;
    const created: OptimizationPreset = {
      id: customId,
      title: trimmed,
      shortLabel: trimmed.slice(0, 18),
      summary: `User preset (${config.oversampleDpi} DPI, ${config.tesseractThresholding}, ${config.outputType})`,
      recommendedFor: 'Custom workflow saved locally',
      isCustom: true,
      config: { ...config, presetId: customId, languages: [...config.languages] },
    };
    const next = [...customPresets, created];
    setCustomPresets(next);
    setConfig(created.config);
    setNewPresetTitle('');
    setShowPresetCreator(false);
    try {
      localStorage.setItem(CUSTOM_PRESETS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage error
    }
    showToast(`Saved custom preset "${trimmed}".`);
  };

  const handleDeleteCustomPreset = (presetId: string) => {
    const next = customPresets.filter((item) => item.id !== presetId);
    setCustomPresets(next);
    if (config.presetId === presetId) {
      applyPreset('auto-smart');
    }
    try {
      localStorage.setItem(CUSTOM_PRESETS_STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Ignore storage error
    }
  };

  const toggleLanguage = (langCode: string) => {
    setConfig((prev) => {
      const exists = prev.languages.includes(langCode);
      const nextLanguages = exists
        ? prev.languages.filter((code) => code !== langCode)
        : [...prev.languages, langCode];
      return { ...prev, languages: nextLanguages };
    });
  };

  const handleIngestFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const pdfFiles = Array.from(fileList).filter(
      (file) => file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf'),
    );
    if (pdfFiles.length === 0) {
      showToast('Only PDF files (.pdf) can be added to the OCR queue.');
      return;
    }

    const inspected = await Promise.all(pdfFiles.map((file) => inspectLocalPdf(file)));
    setQueue((prev) => [...inspected, ...prev]);
    setSelectedDocId(inspected[0].id);
    showToast(`Inspected ${inspected.length} PDF document(s) locally in browser.`);
  };

  const handleDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setIsDraggingFiles(false);
    void handleIngestFiles(event.dataTransfer.files);
  };

  const handleRemoveDocument = (docId: string) => {
    setQueue((prev) => prev.filter((item) => item.id !== docId));
    if (selectedDocId === docId) {
      setSelectedDocId(null);
    }
  };

  const handleAssignDocPreset = (docId: string, presetId: string) => {
    setQueue((prev) =>
      prev.map((item) =>
        item.id === docId ? { ...item, assignedPresetId: presetId } : item,
      ),
    );
    if (selectedDocId === docId) {
      applyPreset(presetId);
    }
  };

  const runDryRunQueue = async () => {
    if (queue.length === 0 || isRunningBatch) return;
    if (blockingErrors.length > 0) {
      showToast('Resolve blocking flag conflicts before running the OCR queue.');
      return;
    }

    cancelRunRef.current = false;
    setIsRunningBatch(true);
    setOutputTab('logs');

    const stages = [
      { label: 'Inspecting PDF streams', pct: 20 },
      {
        label: config.oversampleDpi > 0 ? `Oversampling (${config.oversampleDpi} DPI)` : 'Rasterizing',
        pct: 42,
      },
      {
        label: config.clean ? 'Deskew + unpaper cleaning' : 'Deskew & orientation check',
        pct: 66,
      },
      {
        label: `Tesseract 5 LSTM (${config.languages.join('+')}, ${config.tesseractThresholding})`,
        pct: 88,
      },
      { label: `Writing ${config.outputType.toUpperCase()} (optimize ${config.optimizeLevel})`, pct: 100 },
    ];

    for (const doc of queue) {
      if (cancelRunRef.current) break;
      const baseDocPreset =
        allPresets.find((p) => p.id === doc.assignedPresetId)?.config ?? config;
      const docPreset: OcrPipelineConfig = {
        ...baseDocPreset,
        useTessdataBest: config.useTessdataBest,
        useTesseractConfig: config.useTesseractConfig,
      };
      const docCommand = formatOcrmypdfCommand(doc.filename, docPreset);

      setSelectedDocId(doc.id);
      setQueue((prev) =>
        prev.map((item) =>
          item.id === doc.id
            ? {
                ...item,
                status: 'running',
                progressPercent: 5,
                activeStage: 'Starting OCRmyPDF',
                logs: [`$ ${docCommand}`, `[INFO] Target: ${config.targetDistro} · Pages: ${doc.pageCount}`],
              }
            : item,
        ),
      );

      for (const stage of stages) {
        if (cancelRunRef.current) break;
        await new Promise((resolve) => setTimeout(resolve, 260));
        setQueue((prev) =>
          prev.map((item) =>
            item.id === doc.id
              ? {
                  ...item,
                  progressPercent: stage.pct,
                  activeStage: stage.label,
                  logs: [...item.logs, `[STAGE ${stage.pct}%] ${stage.label}`],
                }
              : item,
          ),
        );
      }

      if (!cancelRunRef.current) {
        setQueue((prev) =>
          prev.map((item) =>
            item.id === doc.id
              ? {
                  ...item,
                  status: 'completed',
                  progressPercent: 100,
                  activeStage: 'Completed',
                  logs: [
                    ...item.logs,
                    `[OK] Output written: ${doc.filename.replace(/\.pdf$/i, '')}${docPreset.outputSuffix}.pdf`,
                  ],
                }
              : item,
          ),
        );
      }
    }

    if (cancelRunRef.current) {
      setQueue((prev) =>
        prev.map((item) =>
          item.status === 'running'
            ? { ...item, status: 'queued', activeStage: 'Cancelled', progressPercent: 0 }
            : item,
        ),
      );
      showToast('Batch dry-run cancelled.');
    } else {
      showToast('Batch dry-run finished. Copy CLI or export Linux package to run locally.');
    }
    setIsRunningBatch(false);
  };

  const handleExportTarGz = async () => {
    setExportingArchive(true);
    try {
      const blob = await buildTarGzBlob(
        REPOSITORY_FILES.map((file) => ({
          path: file.path,
          content: file.content,
          executable: file.executable,
        })),
        'mintocr-workbench-0.5.1',
      );
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'mintocr-workbench-0.5.1.tar.gz';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
      showToast('Exported mintocr-workbench-0.5.1.tar.gz (ready for Linux Mint / Debian).');
    } finally {
      setExportingArchive(false);
    }
  };

  const copyToClipboard = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey((prev) => (prev === key ? null : prev)), 1800);
    } catch {
      // Ignore clipboard restriction
    }
  };

  const sectionBreadcrumbs: Record<WorkspaceSection, string> = {
    workbench: 'MintOCR Workbench / OCR Queue & Optimizer',
    lab: 'MintOCR Workbench / Preprocessing Visual Lab',
    package: 'MintOCR Workbench / Linux Package & GitHub Repo',
    docs: 'MintOCR Workbench / Markdown Documentation',
  };

  const totalPages = queue.reduce((acc, item) => acc + item.pageCount, 0);
  const completedCount = queue.filter((item) => item.status === 'completed').length;

  return (
    <div className="min-h-screen bg-[var(--canvas)] text-[var(--ink)] flex flex-col lg:flex-row">
      <aside className="w-full lg:w-[252px] lg:shrink-0 border-b lg:border-b-0 lg:border-r border-[var(--border-subtle)] bg-[var(--surface)] flex flex-col">
        <div className="px-5 py-4 border-b border-[var(--border-subtle)]">
          <div className="flex items-center gap-2.5">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[var(--mint-accent)] text-white">
              <Layers className="h-4 w-4" />
            </div>
            <span className="text-[15px] font-bold tracking-tight text-[var(--ink)] whitespace-nowrap">
              MintOCR Workbench
            </span>
          </div>
          <p className="mt-1.5 text-xs text-[var(--ink-muted)] font-mono tabular-nums">
            v0.5.1 · GTK3-first · Wayland/X11
          </p>
        </div>

        <nav className="p-3 space-y-1" aria-label="Workspace sections">
          {(
            [
              { id: 'workbench', label: 'OCR Workbench', icon: FileText },
              { id: 'lab', label: 'Preprocessing Lab', icon: SlidersHorizontal },
              { id: 'package', label: 'Linux Package', icon: FolderArchive },
              { id: 'docs', label: 'Documentation', icon: BookOpen },
            ] as const
          ).map((item) => {
            const Icon = item.icon;
            const active = activeSection === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveSection(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-[var(--mint-accent-soft)] text-[var(--mint-accent-ink)] dark:text-[var(--mint-accent)]'
                    : 'text-[var(--ink-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]'
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="mt-2 border-t border-[var(--border-subtle)] px-4 py-3 flex-1 overflow-y-auto">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold text-[var(--ink-muted)]">
              Optimization Presets
            </span>
            <button
              type="button"
              onClick={() => {
                setActiveSection('workbench');
                setShowPresetCreator((prev) => !prev);
              }}
              title="Save current settings as custom preset"
              className="rounded p-1 text-[var(--ink-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--ink)]"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="space-y-1">
            {allPresets.map((preset) => {
              const isSelected = config.presetId === preset.id;
              return (
                <div
                  key={preset.id}
                  className={`group flex items-center justify-between rounded-md transition-colors ${
                    isSelected
                      ? 'bg-[var(--surface-subtle)] text-[var(--ink)]'
                      : 'text-[var(--ink-muted)] hover:bg-[var(--surface-subtle)]/60 hover:text-[var(--ink)]'
                  }`}
                >
                  <button
                    type="button"
                    onClick={() => applyPreset(preset.id)}
                    className="flex-1 truncate px-2.5 py-1.5 text-left text-xs font-medium"
                  >
                    {preset.shortLabel}
                  </button>
                  {preset.isCustom && (
                    <button
                      type="button"
                      onClick={() => handleDeleteCustomPreset(preset.id)}
                      aria-label={`Delete preset ${preset.title}`}
                      className="mr-1.5 rounded p-1 text-[var(--ink-muted)] opacity-0 hover:text-[var(--status-err)] group-hover:opacity-100"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="border-t border-[var(--border-subtle)] p-4 space-y-2">
          <div className="flex items-center justify-between text-xs text-[var(--ink-muted)]">
            <span>Desktop Theme</span>
            <span className="font-mono text-[11px]">
              {themePreference === 'system'
                ? systemPrefersDark
                  ? 'OS Dark'
                  : 'OS Light'
                : themePreference === 'dark'
                  ? 'Dark'
                  : 'Light'}
            </span>
          </div>
          <div className="grid grid-cols-3 gap-1 rounded-md bg-[var(--surface-subtle)] p-1">
            {(
              [
                { id: 'system', label: 'System', icon: Monitor },
                { id: 'light', label: 'Light', icon: Sun },
                { id: 'dark', label: 'Dark', icon: Moon },
              ] as const
            ).map((opt) => {
              const Icon = opt.icon;
              const active = themePreference === opt.id;
              return (
                <button
                  key={opt.id}
                  type="button"
                  onClick={() => setThemePreference(opt.id)}
                  className={`flex items-center justify-center gap-1 rounded py-1 text-[11px] font-medium transition-colors whitespace-nowrap ${
                    active
                      ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                      : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                  }`}
                >
                  <Icon className="h-3 w-3" />
                  <span>{opt.label}</span>
                </button>
              );
            })}
          </div>
        </div>
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-20 flex items-center justify-between gap-6 border-b border-[var(--border-subtle)] bg-[var(--surface)]/95 px-6 py-3.5 backdrop-blur-xs">
          <div className="min-w-0 truncate text-sm font-medium text-[var(--ink-muted)]">
            {sectionBreadcrumbs[activeSection]}
          </div>

          <button
            type="button"
            onClick={handleExportTarGz}
            disabled={exportingArchive}
            className="inline-flex items-center gap-2 rounded-md bg-[var(--mint-accent)] px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-[var(--mint-accent-hover)] disabled:opacity-60 whitespace-nowrap shrink-0"
          >
            <Download className="h-3.5 w-3.5" />
            {exportingArchive ? 'Exporting...' : 'Export Release Archive'}
          </button>
        </header>

        {toastMessage && (
          <div
            role="status"
            className="border-b border-[var(--border-subtle)] bg-[var(--mint-accent-soft)] px-6 py-2 text-xs font-medium text-[var(--mint-accent-ink)] dark:text-[var(--mint-accent)]"
          >
            {toastMessage}
          </div>
        )}

        <main className="flex-1 p-6 max-w-[1440px] w-full mx-auto">
          {activeSection === 'workbench' && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
                <div>
                  <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
                    OCRmyPDF Accuracy Workbench
                  </h1>
                  <p className="mt-1 text-sm text-[var(--ink-muted)]">
                    Inspect PDFs locally, tune preprocessing for maximum Tesseract 5 accuracy, and
                    generate verified commands for Linux Mint 22.3, Debian, and Ubuntu.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-4 text-xs text-[var(--ink-muted)] font-mono tabular-nums">
                  <span>{queue.length} queued files</span>
                  <span aria-hidden="true">·</span>
                  <span>{totalPages} total pages</span>
                  <span aria-hidden="true">·</span>
                  <span>{completedCount} completed</span>
                  <span aria-hidden="true">·</span>
                  <span>{config.languages.join('+') || 'no lang'}</span>
                </div>
              </div>

              {showPresetCreator && (
                <div className="flex flex-wrap items-center gap-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-4">
                  <input
                    type="text"
                    value={newPresetTitle}
                    onChange={(e) => setNewPresetTitle(e.target.value)}
                    placeholder="Custom preset name (e.g. Tax Receipts 400 DPI)"
                    className="flex-1 min-w-[220px] rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-3 py-1.5 text-xs text-[var(--ink)] focus-visible:outline-2 focus-visible:outline-[var(--mint-accent)]"
                  />
                  <button
                    type="button"
                    onClick={handleSaveCustomPreset}
                    className="inline-flex items-center gap-1.5 rounded-md bg-[var(--mint-accent)] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[var(--mint-accent-hover)] whitespace-nowrap"
                  >
                    <Save className="h-3.5 w-3.5" />
                    Save Preset
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowPresetCreator(false)}
                    className="rounded-md border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium text-[var(--ink-muted)] hover:text-[var(--ink)] whitespace-nowrap"
                  >
                    Cancel
                  </button>
                </div>
              )}

              <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
                <div className="xl:col-span-7 space-y-4">
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setIsDraggingFiles(true);
                    }}
                    onDragLeave={() => setIsDraggingFiles(false)}
                    onDrop={handleDrop}
                    className={`rounded-lg border border-dashed p-5 transition-colors ${
                      isDraggingFiles
                        ? 'border-[var(--mint-accent)] bg-[var(--mint-accent-soft)]/50'
                        : 'border-[var(--border-strong)] bg-[var(--surface)]'
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-4">
                      <div className="flex items-center gap-3">
                        <Upload className="h-5 w-5 text-[var(--mint-accent)] shrink-0" />
                        <div>
                          <div className="text-sm font-medium text-[var(--ink)]">
                            Drop PDF files here for instant local inspection
                          </div>
                          <div className="text-xs text-[var(--ink-muted)]">
                            Pages and existing text streams are parsed in-browser; files never leave
                            your device.
                          </div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <input
                          ref={fileInputRef}
                          type="file"
                          accept=".pdf,application/pdf"
                          multiple
                          className="hidden"
                          onChange={(e) => {
                            void handleIngestFiles(e.target.files);
                            e.target.value = '';
                          }}
                        />
                        <button
                          type="button"
                          onClick={() => fileInputRef.current?.click()}
                          className="rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-3.5 py-2 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                        >
                          Add PDFs
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)]">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-4 py-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          type="search"
                          value={queueSearch}
                          onChange={(e) => setQueueSearch(e.target.value)}
                          placeholder="Filter queue..."
                          className="w-44 rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 text-xs text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus-visible:outline-2 focus-visible:outline-[var(--mint-accent)]"
                        />
                        <div className="flex items-center gap-0.5 rounded-md bg-[var(--surface-subtle)] p-0.5">
                          {(['all', 'queued', 'completed'] as const).map((status) => (
                            <button
                              key={status}
                              type="button"
                              onClick={() => setStatusFilter(status)}
                              className={`rounded px-2.5 py-1 text-xs font-medium capitalize transition-colors whitespace-nowrap ${
                                statusFilter === status
                                  ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                                  : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                              }`}
                            >
                              {status}
                            </button>
                          ))}
                        </div>
                      </div>

                      <div className="flex items-center gap-2">
                        {isRunningBatch ? (
                          <button
                            type="button"
                            onClick={() => {
                              cancelRunRef.current = true;
                            }}
                            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--status-err)] px-3 py-1.5 text-xs font-medium text-[var(--status-err)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                          >
                            <Square className="h-3 w-3" />
                            Cancel Run
                          </button>
                        ) : (
                          <button
                            type="button"
                            onClick={() => void runDryRunQueue()}
                            disabled={queue.length === 0 || blockingErrors.length > 0}
                            className="inline-flex items-center gap-1.5 rounded-md bg-[var(--mint-accent)] px-3.5 py-1.5 text-xs font-medium text-white hover:bg-[var(--mint-accent-hover)] disabled:opacity-50 whitespace-nowrap"
                          >
                            <Play className="h-3.5 w-3.5" />
                            Run Queue Dry-Run
                          </button>
                        )}
                      </div>
                    </div>

                    {filteredQueue.length === 0 ? (
                      <div className="p-8 text-center">
                        <p className="text-sm font-medium text-[var(--ink)]">
                          No PDF documents in this view
                        </p>
                        <p className="mt-1 text-xs text-[var(--ink-muted)]">
                          Drop PDF files above or reload sample benchmark documents to test OCR
                          presets.
                        </p>
                        <button
                          type="button"
                          onClick={() => {
                            setQueue(INITIAL_SAMPLE_QUEUE);
                            setStatusFilter('all');
                            setQueueSearch('');
                            setSelectedDocId(INITIAL_SAMPLE_QUEUE[0].id);
                          }}
                          className="mt-4 rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-3.5 py-1.5 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)]"
                        >
                          Restore Sample Benchmark PDFs
                        </button>
                      </div>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs">
                          <thead>
                            <tr className="border-b border-[var(--border-subtle)] text-[var(--ink-muted)]">
                              <th className="px-4 py-2.5 font-medium">Document &amp; Analysis</th>
                              <th className="px-3 py-2.5 font-medium text-right">Pages / Size</th>
                              <th className="px-3 py-2.5 font-medium">Profile</th>
                              <th className="px-3 py-2.5 font-medium">Status</th>
                              <th className="px-3 py-2.5 text-right font-medium">Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[var(--border-subtle)]">
                            {filteredQueue.map((doc) => {
                              const isSelected = selectedDoc?.id === doc.id;
                              return (
                                <tr
                                  key={doc.id}
                                  onClick={() => setSelectedDocId(doc.id)}
                                  className={`cursor-pointer transition-colors ${
                                    isSelected
                                      ? 'bg-[var(--mint-accent-soft)]/50'
                                      : 'hover:bg-[var(--surface-subtle)]/50'
                                  }`}
                                >
                                  <td className="px-4 py-2.5">
                                    <div className="font-medium text-[var(--ink)]">
                                      {doc.filename}
                                    </div>
                                    <div className="mt-0.5 text-[11px] text-[var(--ink-muted)]">
                                      {doc.textState} · {doc.detectedRisk}
                                    </div>
                                  </td>
                                  <td className="px-3 py-2.5 text-right font-mono tabular-nums text-[var(--ink)] whitespace-nowrap">
                                    <div>{doc.pageCount} pp</div>
                                    <div className="text-[11px] text-[var(--ink-muted)]">
                                      {formatBytes(doc.sizeBytes)}
                                    </div>
                                  </td>
                                  <td
                                    className="px-3 py-2.5"
                                    onClick={(e) => e.stopPropagation()}
                                  >
                                    <select
                                      aria-label={`Optimization profile for ${doc.filename}`}
                                      value={doc.assignedPresetId}
                                      onChange={(e) =>
                                        handleAssignDocPreset(doc.id, e.target.value)
                                      }
                                      className="rounded border border-[var(--border-subtle)] bg-[var(--canvas)] px-2 py-1 text-xs text-[var(--ink)]"
                                    >
                                      {allPresets.map((preset) => (
                                        <option key={preset.id} value={preset.id}>
                                          {preset.shortLabel}
                                        </option>
                                      ))}
                                    </select>
                                  </td>
                                  <td className="px-3 py-2.5 whitespace-nowrap">
                                    <div
                                      className={`font-medium ${
                                        doc.status === 'completed'
                                          ? 'text-[var(--status-ok)]'
                                          : doc.status === 'running'
                                            ? 'text-[var(--mint-accent)]'
                                            : doc.status === 'error'
                                              ? 'text-[var(--status-err)]'
                                              : 'text-[var(--ink-muted)]'
                                      }`}
                                    >
                                      {doc.activeStage}
                                    </div>
                                    {doc.status === 'running' && (
                                      <div className="mt-1 h-1 w-24 overflow-hidden rounded bg-[var(--surface-subtle)]">
                                        <div
                                          className="h-full bg-[var(--mint-accent)] transition-all"
                                          style={{ width: `${doc.progressPercent}%` }}
                                        />
                                      </div>
                                    )}
                                  </td>
                                  <td
                                    className="px-3 py-2.5 text-right"
                                    onClick={(e) => e.stopPropagation()}
                                  >
                                    <button
                                      type="button"
                                      onClick={() => handleRemoveDocument(doc.id)}
                                      aria-label={`Remove ${doc.filename}`}
                                      className="rounded p-1 text-[var(--ink-muted)] hover:bg-[var(--surface-subtle)] hover:text-[var(--status-err)]"
                                    >
                                      <Trash2 className="h-3.5 w-3.5" />
                                    </button>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>

                  <div className="rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)]">
                    <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border-subtle)] px-4 py-2.5">
                      <div className="flex items-center gap-1 rounded-md bg-[var(--surface-subtle)] p-0.5">
                        {(
                          [
                            { id: 'cli', label: 'OCRmyPDF Command' },
                            { id: 'bash', label: 'Batch Bash Script' },
                            { id: 'logs', label: 'Execution Log' },
                          ] as const
                        ).map((tab) => (
                          <button
                            key={tab.id}
                            type="button"
                            onClick={() => setOutputTab(tab.id)}
                            className={`rounded px-2.5 py-1 text-xs font-medium transition-colors whitespace-nowrap ${
                              outputTab === tab.id
                                ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                                : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
                            }`}
                          >
                            {tab.label}
                          </button>
                        ))}
                      </div>

                      {outputTab !== 'logs' && (
                        <button
                          type="button"
                          onClick={() =>
                            void copyToClipboard(
                              outputTab,
                              outputTab === 'cli' ? cliCommandPreview : batchScriptPreview,
                            )
                          }
                          className="inline-flex items-center gap-1.5 rounded border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                        >
                          {copiedKey === outputTab ? (
                            <Check className="h-3.5 w-3.5 text-[var(--status-ok)]" />
                          ) : (
                            <Copy className="h-3.5 w-3.5" />
                          )}
                          {copiedKey === outputTab ? 'Copied' : 'Copy'}
                        </button>
                      )}
                    </div>

                    <div className="p-4">
                      {outputTab === 'cli' && (
                        <pre className="overflow-x-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] p-3 font-mono text-xs leading-relaxed text-[var(--ink)] whitespace-pre-wrap break-all">
                          {cliCommandPreview}
                        </pre>
                      )}
                      {outputTab === 'bash' && (
                        <pre className="max-h-56 overflow-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] p-3 font-mono text-xs leading-relaxed text-[var(--ink)]">
                          {batchScriptPreview}
                        </pre>
                      )}
                      {outputTab === 'logs' && (
                        <pre className="max-h-56 overflow-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] p-3 font-mono text-xs leading-relaxed text-[var(--ink)]">
                          {selectedDoc && selectedDoc.logs.length > 0
                            ? selectedDoc.logs.join('\n')
                            : 'Click "Run Queue Dry-Run" to inspect stage-by-stage OCRmyPDF pipeline execution.'}
                        </pre>
                      )}
                    </div>
                  </div>
                </div>

                <div className="xl:col-span-5 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-5 space-y-5 self-start">
                  <div className="flex items-start justify-between gap-3 border-b border-[var(--border-subtle)] pb-3">
                    <div>
                      <h2 className="text-sm font-semibold text-[var(--ink)]">
                        Accuracy Optimization Pipeline
                      </h2>
                      <p className="mt-0.5 text-xs text-[var(--ink-muted)]">
                        {allPresets.find((p) => p.id === config.presetId)?.summary}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setShowPresetCreator(true)}
                      className="rounded border border-[var(--border-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap shrink-0"
                    >
                      Save As...
                    </button>
                  </div>

                  {validationIssues.length > 0 ? (
                    <div className="rounded-md border border-[var(--border-strong)] bg-[var(--canvas)] p-3 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-[var(--status-warn)]">
                          <AlertTriangle className="h-3.5 w-3.5" />
                          <span>
                            {blockingErrors.length > 0
                              ? `${blockingErrors.length} Blocking Flag Conflict`
                              : `${validationIssues.length} Optimization Advisory`}
                          </span>
                        </div>
                        {validationIssues.some((issue) => issue.canAutoFix) && (
                          <button
                            type="button"
                            onClick={() => setConfig((prev) => autoFixPipelineConfig(prev))}
                            className="inline-flex items-center gap-1 text-xs font-medium text-[var(--mint-accent)] hover:underline whitespace-nowrap"
                          >
                            <Wrench className="h-3 w-3" />
                            Auto-Fix Flags
                          </button>
                        )}
                      </div>
                      <ul className="space-y-1 text-xs text-[var(--ink-muted)]">
                        {validationIssues.map((issue) => (
                          <li key={issue.code}>
                            <span
                              className={
                                issue.severity === 'error'
                                  ? 'font-semibold text-[var(--status-err)]'
                                  : 'font-semibold text-[var(--status-warn)]'
                              }
                            >
                              [{issue.severity.toUpperCase()}]
                            </span>{' '}
                            {issue.message}
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : (
                    <div className="flex items-center gap-2 text-xs text-[var(--status-ok)]">
                      <Check className="h-3.5 w-3.5 shrink-0" />
                      <span>All OCRmyPDF flags validated with zero conflicts.</span>
                    </div>
                  )}

                  <div className="space-y-3 border-b border-[var(--border-subtle)] pb-4">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="cfg-distro"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Target Distribution
                        </label>
                        <select
                          id="cfg-distro"
                          value={config.targetDistro}
                          onChange={(e) =>
                            updateConfig({ targetDistro: e.target.value as TargetDistro })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 text-xs text-[var(--ink)]"
                        >
                          {SUPPORTED_DISTROS.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.name}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="cfg-strategy"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Existing Text Strategy
                        </label>
                        <select
                          id="cfg-strategy"
                          value={config.textStrategy}
                          onChange={(e) =>
                            updateConfig({ textStrategy: e.target.value as TextLayerStrategy })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 text-xs text-[var(--ink)]"
                        >
                          <option value="default">default (OCR image pages)</option>
                          <option value="skip-text">--skip-text (keep existing text)</option>
                          <option value="force-ocr">--force-ocr (rasterize &amp; re-OCR)</option>
                          <option value="redo-ocr">--redo-ocr (text-only re-OCR)</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <span className="block text-xs font-medium text-[var(--ink)]">
                        Tesseract Languages (`-l` order matters)
                      </span>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {AVAILABLE_LANGUAGES.map((lang) => {
                          const active = config.languages.includes(lang.code);
                          return (
                            <button
                              key={lang.code}
                              type="button"
                              onClick={() => toggleLanguage(lang.code)}
                              className={`rounded border px-2.5 py-1 text-xs font-mono transition-colors whitespace-nowrap ${
                                active
                                  ? 'border-[var(--mint-accent)] bg-[var(--mint-accent-soft)] text-[var(--mint-accent-ink)] dark:text-[var(--mint-accent)]'
                                  : 'border-[var(--border-subtle)] bg-[var(--canvas)] text-[var(--ink-muted)] hover:text-[var(--ink)]'
                              }`}
                            >
                              {lang.code}
                            </button>
                          );
                        })}
                      </div>
                      <label className="mt-2.5 flex items-center gap-2 text-xs text-[var(--ink)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.useTessdataBest}
                          onChange={(e) => updateConfig({ useTessdataBest: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>
                          Use floating-point{' '}
                          <code className="font-mono text-[11px]">tessdata_best</code> via{' '}
                          <code className="font-mono text-[11px]">TESSDATA_PREFIX</code>
                        </span>
                      </label>
                      <label className="mt-1.5 flex items-center gap-2 text-xs text-[var(--ink)] cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.useTesseractConfig}
                          onChange={(e) => updateConfig({ useTesseractConfig: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>
                          Apply profile{' '}
                          <code className="font-mono text-[11px]">--tesseract-config</code> &amp;
                          DE/EN dictionaries (<code className="font-mono text-[11px]">wngerman</code>
                          /<code className="font-mono text-[11px]">wamerican</code> + user lists)
                        </span>
                      </label>
                    </div>
                  </div>

                  <div className="space-y-3 border-b border-[var(--border-subtle)] pb-4">
                    <div className="flex items-center justify-between text-xs">
                      <label htmlFor="cfg-dpi" className="font-medium text-[var(--ink)]">
                        Oversample DPI (`--oversample`)
                      </label>
                      <span className="font-mono tabular-nums text-[var(--ink)]">
                        {config.oversampleDpi === 0 ? 'Off' : `${config.oversampleDpi} DPI`}
                      </span>
                    </div>
                    <input
                      id="cfg-dpi"
                      type="range"
                      min={0}
                      max={600}
                      step={50}
                      value={config.oversampleDpi}
                      onChange={(e) => updateConfig({ oversampleDpi: Number(e.target.value) })}
                      className="w-full accent-[var(--mint-accent)]"
                    />

                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="cfg-threshold"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Binarization (`--tesseract-thresholding`)
                        </label>
                        <select
                          id="cfg-threshold"
                          value={config.tesseractThresholding}
                          onChange={(e) =>
                            updateConfig({
                              tesseractThresholding: e.target.value as ThresholdingMode,
                            })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 text-xs text-[var(--ink)]"
                        >
                          <option value="auto">auto</option>
                          <option value="otsu">otsu</option>
                          <option value="adaptive-otsu">adaptive-otsu</option>
                          <option value="sauvola">sauvola (shadows / poor scans)</option>
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="cfg-psm"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Page Segmentation (PSM)
                        </label>
                        <select
                          id="cfg-psm"
                          value={config.tesseractPsm}
                          onChange={(e) => updateConfig({ tesseractPsm: Number(e.target.value) })}
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 text-xs text-[var(--ink)]"
                        >
                          <option value={3}>3 — Fully automatic (default)</option>
                          <option value={4}>4 — Single column / tables</option>
                          <option value={6}>6 — Uniform block of text</option>
                          <option value={11}>11 — Sparse text / receipts</option>
                        </select>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2 pt-1 text-xs">
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.deskew}
                          onChange={(e) => updateConfig({ deskew: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>--deskew</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.rotatePages}
                          onChange={(e) => updateConfig({ rotatePages: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>--rotate-pages</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.clean}
                          onChange={(e) => updateConfig({ clean: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>--clean (unpaper)</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.cleanFinal}
                          onChange={(e) => updateConfig({ cleanFinal: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>--clean-final</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.removeBackground}
                          onChange={(e) => updateConfig({ removeBackground: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>--remove-background</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.downsampleLargeImages}
                          onChange={(e) =>
                            updateConfig({ downsampleLargeImages: e.target.checked })
                          }
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Downsample large imgs</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.pluginEnhanceContrast}
                          onChange={(e) =>
                            updateConfig({ pluginEnhanceContrast: e.target.checked })
                          }
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Pillow contrast/gamma</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.pluginSuppressHighlighter}
                          onChange={(e) =>
                            updateConfig({ pluginSuppressHighlighter: e.target.checked })
                          }
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Suppress highlighters</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.pluginFlattenBackground}
                          onChange={(e) =>
                            updateConfig({ pluginFlattenBackground: e.target.checked })
                          }
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Flatten zebra/shadows</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.pluginThickenStrokes}
                          onChange={(e) =>
                            updateConfig({ pluginThickenStrokes: e.target.checked })
                          }
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Reinforce monospace</span>
                      </label>
                    </div>
                    <label className="flex items-center gap-2 text-xs text-[var(--ink)] cursor-pointer">
                      <input
                        type="checkbox"
                        checked={config.enableQualityFallback}
                        onChange={(e) =>
                          updateConfig({ enableQualityFallback: e.target.checked })
                        }
                        className="accent-[var(--mint-accent)]"
                      />
                      <span>
                        Auto two-pass fallback (dict &lt; 75% or IBAN/numeric integrity errors)
                      </span>
                    </label>

                    <div>
                      <label
                        htmlFor="cfg-unpaper-args"
                        className="block text-xs font-medium text-[var(--ink)]"
                      >
                        Custom `--unpaper-args` (optional)
                      </label>
                      <input
                        id="cfg-unpaper-args"
                        type="text"
                        value={config.unpaperArgs}
                        onChange={(e) => updateConfig({ unpaperArgs: e.target.value })}
                        placeholder="--no-mask-scan --no-border-scan --no-wipe"
                        className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 font-mono text-xs text-[var(--ink)] placeholder:text-[var(--ink-muted)]"
                      />
                    </div>
                  </div>

                  <div className="space-y-3">
                    <div className="grid grid-cols-3 gap-3">
                      <div>
                        <label
                          htmlFor="cfg-out-type"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Output Format
                        </label>
                        <select
                          id="cfg-out-type"
                          value={config.outputType}
                          onChange={(e) =>
                            updateConfig({ outputType: e.target.value as OutputFormat })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2 py-1.5 text-xs text-[var(--ink)]"
                        >
                          <option value="pdfa-2">pdfa-2</option>
                          <option value="pdfa">pdfa</option>
                          <option value="pdfa-1">pdfa-1</option>
                          <option value="pdfa-3">pdfa-3</option>
                          <option value="pdf">pdf</option>
                        </select>
                      </div>

                      <div>
                        <label
                          htmlFor="cfg-opt"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          Optimize (0–3)
                        </label>
                        <input
                          id="cfg-opt"
                          type="number"
                          min={0}
                          max={3}
                          value={config.optimizeLevel}
                          onChange={(e) =>
                            updateConfig({
                              optimizeLevel: Math.max(0, Math.min(3, Number(e.target.value))),
                            })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 font-mono text-xs tabular-nums text-[var(--ink)]"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="cfg-jobs"
                          className="block text-xs font-medium text-[var(--ink)]"
                        >
                          CPU Jobs
                        </label>
                        <input
                          id="cfg-jobs"
                          type="number"
                          min={1}
                          max={16}
                          value={config.jobs}
                          onChange={(e) =>
                            updateConfig({
                              jobs: Math.max(1, Math.min(16, Number(e.target.value))),
                            })
                          }
                          className="mt-1 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-2.5 py-1.5 font-mono text-xs tabular-nums text-[var(--ink)]"
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.writeSidecarText}
                          onChange={(e) => updateConfig({ writeSidecarText: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Write `.txt` sidecar</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.fastWebView}
                          onChange={(e) => updateConfig({ fastWebView: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Fast web view</span>
                      </label>
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={config.jbig2Lossy}
                          onChange={(e) => updateConfig({ jbig2Lossy: e.target.checked })}
                          className="accent-[var(--mint-accent)]"
                        />
                        <span>Lossy JBIG2</span>
                      </label>
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activeSection === 'lab' && (
            <PreprocessingLab config={config} onUpdateConfig={updateConfig} />
          )}

          {activeSection === 'package' && (
            <LinuxPackageView
              selectedLanguages={config.languages}
              onExportTarGz={() => void handleExportTarGz()}
              exportingArchive={exportingArchive}
            />
          )}

          {activeSection === 'docs' && <DocumentationView />}
        </main>

        <footer className="border-t border-[var(--border-subtle)] px-6 py-3 text-xs text-[var(--ink-muted)] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Terminal className="h-3.5 w-3.5 text-[var(--mint-accent)]" />
            <span>
              MintOCR Workbench v0.5.0 · MIT License · Stable Debian / Ubuntu / Linux Mint 22.3
            </span>
          </div>
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={() => setActiveSection('package')}
              className="hover:text-[var(--ink)] hover:underline"
            >
              install.sh &amp; .deb
            </button>
            <button
              type="button"
              onClick={() => setActiveSection('docs')}
              className="hover:text-[var(--ink)] hover:underline"
            >
              AGENTS.md &amp; Docs
            </button>
          </div>
        </footer>
      </div>
    </div>
  );
}
