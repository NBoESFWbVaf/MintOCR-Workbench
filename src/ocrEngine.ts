/**
 * Client-side OCRmyPDF optimization engine, local PDF byte inspector,
 * conflict validator, shell script generator, and POSIX .tar.gz builder.
 * Mirrors mintocr_workbench/core.py so web preview and native Linux app stay aligned.
 */

export type ThresholdingMode = 'auto' | 'otsu' | 'adaptive-otsu' | 'sauvola';
export type TextLayerStrategy = 'default' | 'skip-text' | 'redo-ocr' | 'force-ocr';
export type OutputFormat = 'pdfa-2' | 'pdfa' | 'pdfa-1' | 'pdfa-3' | 'pdf';
export type TargetDistro = 'mint-22.3' | 'ubuntu-24.04' | 'debian-12' | 'debian-13';
export type DocumentTextState = 'image-only' | 'has-text' | 'mixed';
export type QueueStatus = 'queued' | 'running' | 'completed' | 'error';

export interface OcrPipelineConfig {
  presetId: string;
  languages: string[];
  useTessdataBest: boolean;
  useTesseractConfig: boolean;
  pluginEnhanceContrast: boolean;
  pluginSuppressHighlighter: boolean;
  pluginFlattenBackground: boolean;
  pluginThickenStrokes: boolean;
  autoDetectPerPage: boolean;
  enableQualityFallback: boolean;
  oversampleDpi: number;
  deskew: boolean;
  rotatePages: boolean;
  rotatePagesThreshold: number;
  clean: boolean;
  cleanFinal: boolean;
  removeBackground: boolean;
  unpaperArgs: string;
  tesseractOem: number;
  tesseractPsm: number;
  tesseractThresholding: ThresholdingMode;
  downsampleLargeImages: boolean;
  outputType: OutputFormat;
  optimizeLevel: number;
  jbig2Lossy: boolean;
  fastWebView: boolean;
  textStrategy: TextLayerStrategy;
  jobs: number;
  writeSidecarText: boolean;
  outputSuffix: string;
  targetDistro: TargetDistro;
}

export interface OptimizationPreset {
  id: string;
  title: string;
  shortLabel: string;
  summary: string;
  recommendedFor: string;
  isCustom?: boolean;
  config: OcrPipelineConfig;
}

export interface ValidationIssue {
  severity: 'error' | 'warning';
  code: string;
  message: string;
  canAutoFix?: boolean;
}

export interface QueueDocument {
  id: string;
  filename: string;
  sizeBytes: number;
  pageCount: number;
  textState: DocumentTextState;
  detectedRisk: string;
  recommendedPresetId: string;
  assignedPresetId: string;
  status: QueueStatus;
  activeStage: string;
  progressPercent: number;
  logs: string[];
  isSample?: boolean;
}

export interface DistroProfile {
  id: TargetDistro;
  name: string;
  base: string;
  ocrmypdfVersion: string;
  gtk3Version: string;
  gtk4Version: string;
  supportsThresholding: boolean;
  waylandReady: boolean;
}

export const SUPPORTED_DISTROS: DistroProfile[] = [
  {
    id: 'mint-22.3',
    name: 'Linux Mint 22.3 (Cinnamon)',
    base: 'Ubuntu 24.04 LTS (noble)',
    ocrmypdfVersion: '15.2.0+dfsg1-1',
    gtk3Version: '3.24.41 (pre-installed)',
    gtk4Version: '4.14.2 + libadwaita 1.5 (Suggests)',
    supportsThresholding: true,
    waylandReady: true,
  },
  {
    id: 'ubuntu-24.04',
    name: 'Ubuntu 24.04 LTS (Noble)',
    base: 'Ubuntu 24.04 Stable',
    ocrmypdfVersion: '15.2.0+dfsg1-1',
    gtk3Version: '3.24.41',
    gtk4Version: '4.14.2 + libadwaita 1.5',
    supportsThresholding: true,
    waylandReady: true,
  },
  {
    id: 'debian-12',
    name: 'Debian 12 (Bookworm)',
    base: 'Debian Stable',
    ocrmypdfVersion: '14.0.1+dfsg1-1',
    gtk3Version: '3.24.38',
    gtk4Version: '4.8.3 + libadwaita 1.2',
    supportsThresholding: true,
    waylandReady: true,
  },
  {
    id: 'debian-13',
    name: 'Debian 13 (Trixie)',
    base: 'Debian Current Stable',
    ocrmypdfVersion: '16.x',
    gtk3Version: '3.24.43+',
    gtk4Version: '4.16+ + libadwaita 1.6',
    supportsThresholding: true,
    waylandReady: true,
  },
];

export const AVAILABLE_LANGUAGES: { code: string; label: string; aptPackage: string }[] = [
  { code: 'deu', label: 'German (deu)', aptPackage: 'tesseract-ocr-deu' },
  { code: 'eng', label: 'English (eng)', aptPackage: 'tesseract-ocr-eng' },
  { code: 'fra', label: 'French (fra)', aptPackage: 'tesseract-ocr-fra' },
  { code: 'spa', label: 'Spanish (spa)', aptPackage: 'tesseract-ocr-spa' },
  { code: 'ita', label: 'Italian (ita)', aptPackage: 'tesseract-ocr-ita' },
  { code: 'nld', label: 'Dutch (nld)', aptPackage: 'tesseract-ocr-nld' },
  { code: 'pol', label: 'Polish (pol)', aptPackage: 'tesseract-ocr-pol' },
];

export const BUILTIN_PRESETS: OptimizationPreset[] = [
  {
    id: 'auto-smart',
    title: 'Auto-Smart (Per-Page Auto-Detect)',
    shortLabel: 'Auto-Smart',
    summary:
      'Inspects EVERY page of mixed PDFs and routes each contiguous page range to Bank/Monospace, Photo Capture, Poor Scan, Tables, or Universal Adaptive.',
    recommendedFor: 'Any single or mixed multi-page PDF (default)',
    config: {
      presetId: 'auto-smart',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: true,
      enableQualityFallback: true,
      oversampleDpi: 300,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 10,
      clean: true,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'adaptive-otsu',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'default',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'bank-monospace',
    title: 'Bank Statements & Monospace',
    shortLabel: 'Bank / Monospace',
    summary:
      '350 DPI (LSTM optimal), full-page PSM 3, active DE/EN DAWGs with low non-dictionary penalty (0.05), decimal-safe (no unpaper wipe), safe zebra flattening, and IBAN Mod-97 checks.',
    recommendedFor: 'Kontoauszüge, Courier, Monotype, OCR-B, dot-matrix',
    config: {
      presetId: 'bank-monospace',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: true,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 350,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 10,
      clean: false,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'adaptive-otsu',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'default',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'universal',
    title: 'Universal Adaptive',
    shortLabel: 'Universal',
    summary:
      'Balanced 300 DPI oversampling, auto-rotation, deskew, unpaper cleaning, and adaptive Otsu binarization for everyday office PDFs.',
    recommendedFor: 'Mixed office scans & general documents',
    config: {
      presetId: 'universal',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 300,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 10,
      clean: true,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'adaptive-otsu',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'default',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'poor-scan',
    title: 'Poor Scans & Skewed Photocopies',
    shortLabel: 'Poor Scans',
    summary:
      'Maximum accuracy pipeline: 400 DPI oversampling, Sauvola local binarization, aggressive deskew, and clean-final noise removal.',
    recommendedFor: 'Low-DPI scans, faded copies, skewed pages',
    config: {
      presetId: 'poor-scan',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: true,
      pluginSuppressHighlighter: true,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 400,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 5,
      clean: true,
      cleanFinal: true,
      removeBackground: false,
      unpaperArgs: '--no-grayfilter --blurfilter-size 1,1',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'sauvola',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'force-ocr',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'photo-capture',
    title: 'Smartphone Photos & Uneven Shadows',
    shortLabel: 'Photos',
    summary:
      'Counteracts shadow gradients and camera noise with illumination flattening, Sauvola adaptive thresholding, 350 DPI scaling, and full-page PSM 3.',
    recommendedFor: 'Phone captures, book gutters, uneven lighting',
    config: {
      presetId: 'photo-capture',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: true,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 350,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 6,
      clean: true,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'sauvola',
      downsampleLargeImages: true,
      outputType: 'pdfa-2',
      optimizeLevel: 2,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'default',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'tables-forms',
    title: 'Structured Tables & Forms',
    shortLabel: 'Tables & Forms',
    summary:
      'Protects table rules and form borders via grid-safe unpaper masks, 400 DPI scaling, Otsu thresholding, and column-aware PSM 4.',
    recommendedFor: 'Invoices, financial tables, structured forms',
    config: {
      presetId: 'tables-forms',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 400,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 12,
      clean: true,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '--no-mask-scan --no-border-scan --no-wipe',
      tesseractOem: 1,
      tesseractPsm: 4,
      tesseractThresholding: 'otsu',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: false,
      textStrategy: 'default',
      jobs: 4,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'pdfa-archive',
    title: 'PDF/A Long-Term Archive',
    shortLabel: 'PDF/A Archive',
    summary:
      'ISO PDF/A-2 archival compliance with lossless image retention, level-2 compression, fast web view, and plain-text .txt sidecar.',
    recommendedFor: 'Legal, accounting, and long-term digital archives',
    config: {
      presetId: 'pdfa-archive',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 300,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 10,
      clean: true,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'auto',
      downsampleLargeImages: false,
      outputType: 'pdfa-2',
      optimizeLevel: 2,
      jbig2Lossy: false,
      fastWebView: true,
      textStrategy: 'skip-text',
      jobs: 4,
      writeSidecarText: true,
      outputSuffix: '_archive',
      targetDistro: 'mint-22.3',
    },
  },
  {
    id: 'fast-batch',
    title: 'High-Throughput Batch Folders',
    shortLabel: 'Fast Batch',
    summary:
      'Parallel multi-core throughput skipping pages that already contain searchable text while deskewing and oversampling raster pages.',
    recommendedFor: 'Bulk directories with hundreds of mixed PDFs',
    config: {
      presetId: 'fast-batch',
      languages: ['deu', 'eng'],
      useTessdataBest: false,
      useTesseractConfig: true,
      pluginEnhanceContrast: false,
      pluginSuppressHighlighter: false,
      pluginFlattenBackground: false,
      pluginThickenStrokes: false,
      autoDetectPerPage: false,
      enableQualityFallback: true,
      oversampleDpi: 300,
      deskew: true,
      rotatePages: true,
      rotatePagesThreshold: 12,
      clean: false,
      cleanFinal: false,
      removeBackground: false,
      unpaperArgs: '',
      tesseractOem: 1,
      tesseractPsm: 3,
      tesseractThresholding: 'auto',
      downsampleLargeImages: false,
      outputType: 'pdfa',
      optimizeLevel: 1,
      jbig2Lossy: false,
      fastWebView: true,
      textStrategy: 'skip-text',
      jobs: 8,
      writeSidecarText: false,
      outputSuffix: '_ocr',
      targetDistro: 'mint-22.3',
    },
  },
];

export const INITIAL_SAMPLE_QUEUE: QueueDocument[] = [
  {
    id: 'sample-1',
    filename: '2026_Steuerbescheid_Scan_150dpi.pdf',
    sizeBytes: 1_842_100,
    pageCount: 6,
    textState: 'image-only',
    detectedRisk: 'Low-DPI raster scan, estimated 2.4° skew',
    recommendedPresetId: 'poor-scan',
    assignedPresetId: 'poor-scan',
    status: 'queued',
    activeStage: 'Ready',
    progressPercent: 0,
    logs: [],
    isSample: true,
  },
  {
    id: 'sample-2',
    filename: 'Quarterly_Expense_Table_Form.pdf',
    sizeBytes: 942_600,
    pageCount: 4,
    textState: 'image-only',
    detectedRisk: 'Dense gridlines; standard unpaper may clip borders',
    recommendedPresetId: 'tables-forms',
    assignedPresetId: 'tables-forms',
    status: 'queued',
    activeStage: 'Ready',
    progressPercent: 0,
    logs: [],
    isSample: true,
  },
  {
    id: 'sample-3',
    filename: 'Handover_Protocol_Phone_Photo.pdf',
    sizeBytes: 4_215_800,
    pageCount: 3,
    textState: 'image-only',
    detectedRisk: 'Uneven lighting gradient; Sauvola binarization advised',
    recommendedPresetId: 'photo-capture',
    assignedPresetId: 'photo-capture',
    status: 'queued',
    activeStage: 'Ready',
    progressPercent: 0,
    logs: [],
    isSample: true,
  },
  {
    id: 'sample-4',
    filename: 'Board_Minutes_Archive_2025.pdf',
    sizeBytes: 3_110_400,
    pageCount: 28,
    textState: 'mixed',
    detectedRisk: 'Partial text layer detected; archival PDF/A-2 recommended',
    recommendedPresetId: 'pdfa-archive',
    assignedPresetId: 'pdfa-archive',
    status: 'queued',
    activeStage: 'Ready',
    progressPercent: 0,
    logs: [],
    isSample: true,
  },
];

export async function inspectLocalPdf(file: File): Promise<QueueDocument> {
  const sliceLimit = Math.min(file.size, 2 * 1024 * 1024);
  const buffer = await file.slice(0, sliceLimit).arrayBuffer();
  const decoded = new TextDecoder('latin1').decode(buffer);

  const pageMatches = decoded.match(/\/Type\s*\/Page\b/g);
  const pageCount = Math.max(1, pageMatches ? pageMatches.length : 1);

  const hasFontMarker = /\/Font\b/.test(decoded);
  const hasTextOperators = /\bBT\s[\s\S]{1,120}\bTj\b/.test(decoded);
  const hasImageMarker = /\/Subtype\s*\/Image\b/.test(decoded);

  let textState: DocumentTextState = 'image-only';
  if (hasFontMarker && hasTextOperators && hasImageMarker) {
    textState = 'mixed';
  } else if (hasFontMarker && hasTextOperators) {
    textState = 'has-text';
  }

  const bytesPerPage = file.size / pageCount;
  let recommendedPresetId = 'universal';
  let detectedRisk = 'Standard raster PDF; 300 DPI oversampling recommended';

  if (textState === 'has-text') {
    recommendedPresetId = 'pdfa-archive';
    detectedRisk = 'Existing text layer detected; use --skip-text for fast archival';
  } else if (textState === 'mixed') {
    recommendedPresetId = 'fast-batch';
    detectedRisk = 'Mixed text + image pages; skip-text preserves existing vectors';
  } else if (bytesPerPage > 900_000) {
    recommendedPresetId = 'photo-capture';
    detectedRisk = 'High-byte image pages (possible camera capture); Sauvola advised';
  } else if (bytesPerPage < 180_000) {
    recommendedPresetId = 'poor-scan';
    detectedRisk = 'Compact low-DPI scan detected; 400 DPI oversampling + Sauvola advised';
  }

  return {
    id: `doc-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    filename: file.name,
    sizeBytes: file.size,
    pageCount,
    textState,
    detectedRisk,
    recommendedPresetId,
    assignedPresetId: recommendedPresetId,
    status: 'queued',
    activeStage: 'Inspected locally',
    progressPercent: 0,
    logs: [],
  };
}

export function validatePipelineConfig(config: OcrPipelineConfig): ValidationIssue[] {
  const issues: ValidationIssue[] = [];

  if (config.languages.length === 0) {
    issues.push({
      severity: 'error',
      code: 'MISSING_LANGUAGE',
      message: 'Select at least one Tesseract OCR language (for example, deu or eng).',
      canAutoFix: true,
    });
  }

  if (config.cleanFinal && !config.clean) {
    issues.push({
      severity: 'error',
      code: 'CLEAN_FINAL_REQUIRES_CLEAN',
      message: '--clean-final requires --clean (unpaper) to be enabled.',
      canAutoFix: true,
    });
  }

  if (config.unpaperArgs.trim() && !config.clean) {
    issues.push({
      severity: 'warning',
      code: 'UNPAPER_ARGS_UNUSED',
      message: 'Custom --unpaper-args are ignored while --clean is disabled.',
      canAutoFix: true,
    });
  }

  if (
    config.textStrategy === 'redo-ocr' &&
    (config.deskew || config.clean || config.removeBackground)
  ) {
    issues.push({
      severity: 'error',
      code: 'REDO_OCR_INCOMPATIBLE_PREPROCESSING',
      message:
        '--redo-ocr cannot be combined with --deskew, --clean, or --remove-background. Switch to --force-ocr or disable image transforms.',
      canAutoFix: true,
    });
  }

  if (config.oversampleDpi !== 0 && (config.oversampleDpi < 72 || config.oversampleDpi > 600)) {
    issues.push({
      severity: 'error',
      code: 'INVALID_OVERSAMPLE_DPI',
      message: '--oversample must be 0 (disabled) or between 72 and 600 DPI.',
      canAutoFix: true,
    });
  }

  if (config.jbig2Lossy && config.optimizeLevel < 1) {
    issues.push({
      severity: 'warning',
      code: 'JBIG2_REQUIRES_OPTIMIZE',
      message: '--jbig2-lossy requires --optimize 1 or higher.',
      canAutoFix: true,
    });
  }

  if (config.removeBackground) {
    issues.push({
      severity: 'warning',
      code: 'REMOVE_BACKGROUND_COLOR_LOSS',
      message:
        '--remove-background can degrade color diagrams and photos. Prefer Sauvola thresholding unless pages are monochrome.',
      canAutoFix: false,
    });
  }

  return issues;
}

export function autoFixPipelineConfig(config: OcrPipelineConfig): OcrPipelineConfig {
  const fixed = { ...config };
  if (fixed.languages.length === 0) {
    fixed.languages = ['deu', 'eng'];
  }
  if (fixed.cleanFinal && !fixed.clean) {
    fixed.clean = true;
  }
  if (fixed.unpaperArgs.trim() && !fixed.clean) {
    fixed.unpaperArgs = '';
  }
  if (
    fixed.textStrategy === 'redo-ocr' &&
    (fixed.deskew || fixed.clean || fixed.removeBackground)
  ) {
    fixed.textStrategy = 'force-ocr';
  }
  if (fixed.oversampleDpi !== 0) {
    fixed.oversampleDpi = Math.max(72, Math.min(600, fixed.oversampleDpi));
  }
  if (fixed.jbig2Lossy && fixed.optimizeLevel < 1) {
    fixed.optimizeLevel = 2;
  }
  return fixed;
}

function shellQuote(value: string): string {
  if (/^[A-Za-z0-9_./+:-]+$/.test(value)) {
    return value;
  }
  return `'${value.replace(/'/g, `'\\''`)}'`;
}

export function buildOcrmypdfArgs(
  inputFilename: string,
  config: OcrPipelineConfig,
): string[] {
  const stem = inputFilename.replace(/\.pdf$/i, '');
  const outputFilename = `${stem}${config.outputSuffix || '_ocr'}.pdf`;
  const args: string[] = ['ocrmypdf'];

  if (
    config.pluginEnhanceContrast ||
    config.pluginSuppressHighlighter ||
    config.pluginFlattenBackground ||
    config.pluginThickenStrokes
  ) {
    args.push(
      '--plugin',
      '/usr/local/lib/mintocr-workbench/mintocr_workbench/ocrmypdf_plugin.py',
    );
    if (config.pluginEnhanceContrast) {
      args.push('--mintocr-enhance-contrast');
    }
    if (config.pluginSuppressHighlighter) {
      args.push('--mintocr-suppress-highlighter');
    }
    if (config.pluginFlattenBackground) {
      args.push('--mintocr-flatten-background');
    }
    if (config.pluginThickenStrokes) {
      args.push('--mintocr-thicken-strokes');
    }
  }

  if (config.languages.length > 0) {
    args.push('-l', config.languages.join('+'));
  }

  if (config.oversampleDpi > 0) {
    args.push('--oversample', String(config.oversampleDpi));
  }

  if (config.rotatePages) {
    args.push('--rotate-pages', '--rotate-pages-threshold', String(config.rotatePagesThreshold));
  }

  if (config.textStrategy === 'skip-text') {
    args.push('--skip-text');
  } else if (config.textStrategy === 'force-ocr') {
    args.push('--force-ocr');
  } else if (config.textStrategy === 'redo-ocr') {
    args.push('--redo-ocr');
  }

  const allowImageTransforms = config.textStrategy !== 'redo-ocr';
  if (allowImageTransforms) {
    if (config.deskew) {
      args.push('--deskew');
    }
    if (config.removeBackground) {
      args.push('--remove-background');
    }
    if (config.clean) {
      args.push('--clean');
      if (config.cleanFinal) {
        args.push('--clean-final');
      }
      if (config.unpaperArgs.trim()) {
        args.push('--unpaper-args', config.unpaperArgs.trim());
      }
    }
  }

  args.push('--tesseract-oem', String(config.tesseractOem));
  args.push('--tesseract-pagesegmode', String(config.tesseractPsm));

  if (config.useTesseractConfig) {
    const safePreset = /^[A-Za-z0-9_-]{1,48}$/.test(config.presetId)
      ? config.presetId
      : 'custom';
    args.push(
      '--tesseract-config',
      `~/.config/mintocr-workbench/tesseract-configs/${safePreset}.cfg`,
    );
  }

  if (config.tesseractThresholding !== 'auto') {
    args.push('--tesseract-thresholding', config.tesseractThresholding);
  }

  if (config.downsampleLargeImages) {
    args.push('--tesseract-downsample-large-images');
  }

  args.push('--output-type', config.outputType);
  args.push('--optimize', String(config.optimizeLevel));

  if (config.jbig2Lossy && config.optimizeLevel >= 1) {
    args.push('--jbig2-lossy');
  }

  if (config.fastWebView) {
    args.push('--fast-web-view', '1');
  }

  args.push('--jobs', String(Math.max(1, config.jobs)));

  if (config.writeSidecarText) {
    args.push('--sidecar', `${stem}${config.outputSuffix || '_ocr'}.txt`);
  }

  args.push(inputFilename, outputFilename);
  return args;
}

export function formatOcrmypdfCommand(
  inputFilename: string,
  config: OcrPipelineConfig,
): string {
  const baseCommand = buildOcrmypdfArgs(inputFilename, config).map(shellQuote).join(' ');
  if (config.useTessdataBest) {
    return `TESSDATA_PREFIX="$HOME/.local/share/mintocr-workbench/tessdata_best" ${baseCommand}`;
  }
  return baseCommand;
}

export function generateBatchBashScript(
  documents: QueueDocument[],
  config: OcrPipelineConfig,
): string {
  const flagsOnly = buildOcrmypdfArgs('__IN__', config)
    .slice(1, -2)
    .map(shellQuote)
    .join(' ');
  const suffix = config.outputSuffix || '_ocr';
  const tessdataExport = config.useTessdataBest
    ? `\nexport TESSDATA_PREFIX="\${XDG_DATA_HOME:-\$HOME/.local/share}/mintocr-workbench/tessdata_best"\n`
    : '\n';

  return `#!/usr/bin/env bash
# Generated by MintOCR Workbench v0.5.1
# Safe batch OCRmyPDF runner for Linux Mint, Debian, and Ubuntu
set -euo pipefail
${tessdataExport}INPUT_DIR="\${1:-.}"
OUTPUT_DIR="\${2:-\${INPUT_DIR}/ocr_output}"
mkdir -p "\${OUTPUT_DIR}"

# Queue snapshot (${documents.length} files configured)
shopt -s nullglob
for pdf in "\${INPUT_DIR}"/*.pdf; do
  base="$(basename "\${pdf}" .pdf)"
  out="\${OUTPUT_DIR}/\${base}${suffix}.pdf"
  echo "[MintOCR] Processing: \${pdf} -> \${out}"
  ocrmypdf ${flagsOnly} "\${pdf}" "\${out}"
done
echo "[MintOCR] Batch complete."
`;
}

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export async function buildTarGzBlob(
  entries: { path: string; content: string; executable?: boolean }[],
  rootFolder: string,
): Promise<Blob> {
  const encoder = new TextEncoder();
  const blocks: Uint8Array[] = [];

  for (const entry of entries) {
    const fullPath = `${rootFolder}/${entry.path}`;
    const data = encoder.encode(entry.content);
    const header = new Uint8Array(512);

    const writeAscii = (offset: number, text: string, maxLen: number) => {
      const encoded = encoder.encode(text);
      header.set(encoded.subarray(0, maxLen), offset);
    };

    const writeOctal = (offset: number, value: number, width: number) => {
      const octal = value.toString(8).padStart(width - 1, '0') + '\0';
      writeAscii(offset, octal, width);
    };

    if (fullPath.length <= 100) {
      writeAscii(0, fullPath, 100);
    } else {
      const splitIdx = fullPath.lastIndexOf('/');
      writeAscii(345, fullPath.slice(0, splitIdx), 155);
      writeAscii(0, fullPath.slice(splitIdx + 1), 100);
    }

    writeOctal(100, entry.executable ? 0o755 : 0o644, 8);
    writeOctal(108, 0, 8);
    writeOctal(116, 0, 8);
    writeOctal(124, data.length, 12);
    writeOctal(136, Math.floor(Date.now() / 1000), 12);

    header.fill(0x20, 148, 156);
    header[156] = 0x30;
    writeAscii(257, 'ustar\0', 6);
    writeAscii(263, '00', 2);

    let checksum = 0;
    for (let i = 0; i < 512; i += 1) {
      checksum += header[i];
    }
    writeAscii(148, checksum.toString(8).padStart(6, '0') + '\0 ', 8);

    blocks.push(header);
    blocks.push(data);

    const remainder = data.length % 512;
    if (remainder !== 0) {
      blocks.push(new Uint8Array(512 - remainder));
    }
  }

  blocks.push(new Uint8Array(1024));

  const totalLength = blocks.reduce((acc, chunk) => acc + chunk.length, 0);
  const tarBuffer = new Uint8Array(totalLength);
  let cursor = 0;
  for (const chunk of blocks) {
    tarBuffer.set(chunk, cursor);
    cursor += chunk.length;
  }

  if (typeof CompressionStream === 'undefined') {
    return new Blob([tarBuffer], { type: 'application/x-tar' });
  }

  const stream = new Blob([tarBuffer]).stream().pipeThrough(new CompressionStream('gzip'));
  return new Response(stream).blob();
}
