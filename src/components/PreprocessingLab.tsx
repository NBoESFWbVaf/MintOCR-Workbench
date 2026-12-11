import { useEffect, useRef, useState } from 'react';
import { SlidersHorizontal, RotateCcw } from 'lucide-react';
import type { OcrPipelineConfig } from '../ocrEngine';

interface PreprocessingLabProps {
  config: OcrPipelineConfig;
  onUpdateConfig: (patch: Partial<OcrPipelineConfig>) => void;
}

type SampleScenario = 'skewed-scan' | 'shadow-photo' | 'invoice-table';

const SCENARIOS: { id: SampleScenario; title: string; subtitle: string }[] = [
  {
    id: 'skewed-scan',
    title: 'Skewed 150-DPI Scan',
    subtitle: '2.8° page tilt · dust speckles · faded serif body',
  },
  {
    id: 'shadow-photo',
    title: 'Shadowed Phone Capture',
    subtitle: 'Diagonal lighting gradient · warm paper cast · low contrast',
  },
  {
    id: 'invoice-table',
    title: 'Structured Invoice Table',
    subtitle: 'Thin cell gridlines · small 8pt figures · punch-hole edge',
  },
];

function drawSyntheticDocument(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  scenario: SampleScenario,
  processed: boolean,
  config: OcrPipelineConfig,
): void {
  ctx.save();

  if (!processed) {
    ctx.fillStyle = scenario === 'shadow-photo' ? '#e7e2d5' : '#f1f0eb';
  } else if (config.tesseractThresholding === 'sauvola' || config.removeBackground) {
    ctx.fillStyle = '#ffffff';
  } else if (config.tesseractThresholding === 'adaptive-otsu') {
    ctx.fillStyle = '#fcfcfd';
  } else {
    ctx.fillStyle = '#f8f8f7';
  }
  ctx.fillRect(0, 0, width, height);

  if (scenario === 'shadow-photo') {
    const shadowStrength = !processed
      ? 0.38
      : config.tesseractThresholding === 'sauvola'
        ? 0.02
        : config.tesseractThresholding === 'adaptive-otsu'
          ? 0.1
          : 0.24;
    if (shadowStrength > 0.03) {
      const grad = ctx.createLinearGradient(0, 0, width, height);
      grad.addColorStop(0, `rgba(28, 30, 34, ${shadowStrength})`);
      grad.addColorStop(0.55, `rgba(28, 30, 34, ${shadowStrength * 0.35})`);
      grad.addColorStop(1, 'rgba(28, 30, 34, 0)');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);
    }
  }

  const tiltDeg =
    scenario === 'skewed-scan' ? 2.8 : scenario === 'shadow-photo' ? -1.9 : 1.3;
  const appliedTilt = processed && config.deskew ? 0 : tiltDeg;
  ctx.translate(width / 2, height / 2);
  ctx.rotate((appliedTilt * Math.PI) / 180);
  ctx.translate(-width / 2, -height / 2);

  const inkContrast = !processed
    ? scenario === 'shadow-photo'
      ? '#4b4e52'
      : '#56595e'
    : config.oversampleDpi >= 350 || config.tesseractThresholding === 'sauvola'
      ? '#0d1014'
      : '#1f242b';

  const mutedInk = !processed ? '#777b80' : '#2f3640';

  if (!processed && scenario === 'skewed-scan') {
    ctx.filter = 'blur(0.7px)';
  } else if (processed && config.oversampleDpi > 0 && config.oversampleDpi < 250) {
    ctx.filter = 'blur(0.35px)';
  } else {
    ctx.filter = 'none';
  }

  ctx.fillStyle = inkContrast;
  ctx.font = '700 20px "Public Sans", sans-serif';
  if (scenario === 'invoice-table') {
    ctx.fillText('INVOICE SUMMARY — Q4 ARCHIVE', 48, 66);
  } else if (scenario === 'shadow-photo') {
    ctx.fillText('EQUIPMENT HANDOVER PROTOCOL', 48, 66);
  } else {
    ctx.fillText('MUNICIPAL ARCHIVE RECORD 2026-0418', 48, 66);
  }

  ctx.fillStyle = mutedInk;
  ctx.font = '500 12px "JetBrains Mono", monospace';
  ctx.fillText('REF: DE-MINT-22.3  |  DATE: 2026-12-10  |  LANG: deu+eng', 48, 90);

  ctx.strokeStyle = processed ? '#1f242b' : '#9ca1a6';
  ctx.lineWidth = processed ? 1.5 : 1;
  ctx.beginPath();
  ctx.moveTo(48, 104);
  ctx.lineTo(width - 48, 104);
  ctx.stroke();

  if (scenario === 'invoice-table') {
    const gridSafe =
      !processed ||
      !config.clean ||
      config.unpaperArgs.includes('--no-border-scan') ||
      config.unpaperArgs.includes('--no-wipe');

    const rows = [
      ['Item Code', 'Description', 'Qty', 'Net EUR'],
      ['OCR-300', 'Archival Duplex Scan Batch', '142', '284.00'],
      ['PDF-A2B', 'ISO PDF/A-2 Verification', '142', '142.00'],
      ['TSR-DEU', 'German + English LSTM Pass', '284', '198.80'],
      ['JB2-OPT', 'Lossless JBIG2 Optimization', '142', '71.00'],
    ];

    const startY = 128;
    const rowH = 38;
    const cols = [48, 165, 420, 495, width - 48];

    rows.forEach((cells, rowIdx) => {
      const y = startY + rowIdx * rowH;
      if (gridSafe) {
        ctx.strokeStyle = processed ? '#262b31' : '#8d9298';
        ctx.lineWidth = 1;
        ctx.strokeRect(cols[0], y, cols[4] - cols[0], rowH);
        for (let c = 1; c < 4; c += 1) {
          ctx.beginPath();
          ctx.moveTo(cols[c], y);
          ctx.lineTo(cols[c], y + rowH);
          ctx.stroke();
        }
      }
      ctx.fillStyle = rowIdx === 0 ? inkContrast : mutedInk;
      ctx.font =
        rowIdx === 0
          ? '600 12px "Public Sans", sans-serif'
          : '400 12px "JetBrains Mono", monospace';
      cells.forEach((cell, colIdx) => {
        ctx.fillText(cell, cols[colIdx] + 10, y + 24);
      });
    });

    ctx.fillStyle = inkContrast;
    ctx.font = '500 12px "Public Sans", sans-serif';
    ctx.fillText(
      gridSafe
        ? 'Gridlines preserved for column alignment (PSM 4 / grid-safe unpaper).'
        : 'Warning: Default unpaper border-scan may clip thin outer table borders.',
      48,
      352,
    );
  } else {
    const paragraphs = [
      '1. Recognition accuracy depends on glyph x-height (30-33 px for Tesseract 5 LSTM).',
      '   Low-resolution 150 DPI scans lose diacritics (ä, ö, ü, ß) and thin serifs.',
      '2. Applying --oversample 300..400 upscales raster pages prior to binarization',
      '   so compact 8pt legal clauses and numerical indices remain cleanly separable.',
      '3. Local adaptive Sauvola thresholding separates ink from uneven lighting',
      '   shadows and yellowed paper backgrounds without eroding character strokes.',
      '4. Automatic page rotation and deskew straighten crooked feeder scans before',
      '   line segmentation begins, reducing dropped lines and word splits.',
    ];
    ctx.fillStyle = inkContrast;
    ctx.font = '400 13.5px "Public Sans", sans-serif';
    paragraphs.forEach((line, idx) => {
      ctx.fillText(line, 48, 138 + idx * 27);
    });
  }

  ctx.filter = 'none';

  const showSpeckles = !processed || !config.clean;
  if (showSpeckles) {
    ctx.fillStyle = processed ? 'rgba(60, 64, 70, 0.35)' : 'rgba(55, 58, 62, 0.55)';
    for (let i = 0; i < 65; i += 1) {
      const sx = ((i * 97 + 31) % (width - 40)) + 20;
      const sy = ((i * 53 + 17) % (height - 40)) + 20;
      const radius = (i % 3) * 0.7 + 0.6;
      ctx.beginPath();
      ctx.arc(sx, sy, radius, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = 'rgba(40, 44, 48, 0.25)';
    ctx.beginPath();
    ctx.arc(18, 125, 8, 0, Math.PI * 2);
    ctx.arc(18, 275, 8, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.restore();
}

export function PreprocessingLab({ config, onUpdateConfig }: PreprocessingLabProps) {
  const [scenario, setScenario] = useState<SampleScenario>('skewed-scan');
  const [splitPercent, setSplitPercent] = useState<number>(50);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const width = canvas.width;
    const height = canvas.height;
    const splitX = Math.round((splitPercent / 100) * width);

    ctx.clearRect(0, 0, width, height);

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, splitX, height);
    ctx.clip();
    drawSyntheticDocument(ctx, width, height, scenario, false, config);
    ctx.restore();

    ctx.save();
    ctx.beginPath();
    ctx.rect(splitX, 0, width - splitX, height);
    ctx.clip();
    drawSyntheticDocument(ctx, width, height, scenario, true, config);
    ctx.restore();

    ctx.strokeStyle = '#558b42';
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(splitX, 0);
    ctx.lineTo(splitX, height);
    ctx.stroke();
  }, [scenario, splitPercent, config]);

  const activeFlagsSummary = [
    config.oversampleDpi > 0 ? `--oversample ${config.oversampleDpi}` : 'no oversample',
    config.deskew ? '--deskew' : 'no deskew',
    config.clean ? (config.cleanFinal ? '--clean --clean-final' : '--clean') : 'unpaper off',
    `--tesseract-thresholding ${config.tesseractThresholding}`,
  ].join(' · ');

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
            Preprocessing Visual Lab
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-muted)]">
            Compare raw scan defects against your active OCRmyPDF preprocessing chain in real time.
          </p>
        </div>

        <div className="flex items-center gap-1 rounded-md border border-[var(--border-subtle)] bg-[var(--surface-subtle)] p-1">
          {SCENARIOS.map((item) => (
            <button
              key={item.id}
              type="button"
              onClick={() => setScenario(item.id)}
              className={`rounded px-3 py-1.5 text-xs font-medium whitespace-nowrap shrink-0 transition-colors ${
                scenario === item.id
                  ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                  : 'text-[var(--ink-muted)] hover:text-[var(--ink)]'
              }`}
            >
              {item.title}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-8 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-4">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--ink-muted)]">
            <span>Left: Original Input ({SCENARIOS.find((s) => s.id === scenario)?.subtitle})</span>
            <span className="font-mono text-[var(--mint-accent-ink)] dark:text-[var(--mint-accent)]">
              Right: Preprocessed OCR Input
            </span>
          </div>

          <div className="relative overflow-hidden rounded border border-[var(--border-subtle)] bg-white">
            <canvas
              ref={canvasRef}
              width={660}
              height={400}
              className="block h-auto w-full"
              aria-label="Before and after OCRmyPDF image preprocessing preview"
            />
          </div>

          <div className="mt-4 flex items-center gap-4">
            <label
              htmlFor="lab-split-slider"
              className="text-xs font-medium text-[var(--ink-muted)] whitespace-nowrap"
            >
              Split Comparison
            </label>
            <input
              id="lab-split-slider"
              type="range"
              min={5}
              max={95}
              value={splitPercent}
              onChange={(e) => setSplitPercent(Number(e.target.value))}
              className="w-full accent-[var(--mint-accent)]"
            />
            <span className="w-12 text-right font-mono text-xs tabular-nums text-[var(--ink)]">
              {splitPercent}%
            </span>
          </div>

          <div className="mt-3 border-t border-[var(--border-subtle)] pt-3 font-mono text-xs text-[var(--ink-muted)]">
            {activeFlagsSummary}
          </div>
        </div>

        <div className="lg:col-span-4 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] p-4 space-y-5">
          <div className="flex items-center justify-between border-b border-[var(--border-subtle)] pb-3">
            <div className="flex items-center gap-2">
              <SlidersHorizontal className="h-4 w-4 text-[var(--mint-accent)]" />
              <h2 className="text-sm font-semibold text-[var(--ink)]">Live Stage Toggles</h2>
            </div>
            <button
              type="button"
              onClick={() =>
                onUpdateConfig({
                  oversampleDpi: 400,
                  deskew: true,
                  clean: true,
                  tesseractThresholding: 'sauvola',
                  removeBackground: false,
                })
              }
              className="inline-flex items-center gap-1 text-xs font-medium text-[var(--mint-accent)] hover:underline whitespace-nowrap"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Max Accuracy
            </button>
          </div>

          <div className="space-y-4">
            <div>
              <div className="flex items-center justify-between text-xs">
                <label htmlFor="lab-oversample" className="font-medium text-[var(--ink)]">
                  Oversample Target DPI
                </label>
                <span className="font-mono tabular-nums text-[var(--ink-muted)]">
                  {config.oversampleDpi === 0 ? 'Disabled' : `${config.oversampleDpi} DPI`}
                </span>
              </div>
              <input
                id="lab-oversample"
                type="range"
                min={0}
                max={600}
                step={50}
                value={config.oversampleDpi}
                onChange={(e) => onUpdateConfig({ oversampleDpi: Number(e.target.value) })}
                className="mt-2 w-full accent-[var(--mint-accent)]"
              />
              <p className="mt-1 text-xs text-[var(--ink-muted)]">
                300–400 DPI gives Tesseract 5 LSTM optimal 30–33 px capital letter height.
              </p>
            </div>

            <div>
              <label htmlFor="lab-threshold" className="block text-xs font-medium text-[var(--ink)]">
                Tesseract 5 Thresholding
              </label>
              <select
                id="lab-threshold"
                value={config.tesseractThresholding}
                onChange={(e) =>
                  onUpdateConfig({
                    tesseractThresholding: e.target.value as OcrPipelineConfig['tesseractThresholding'],
                  })
                }
                className="mt-1.5 w-full rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] px-3 py-2 text-xs text-[var(--ink)] focus-visible:outline-2 focus-visible:outline-[var(--mint-accent)]"
              >
                <option value="auto">auto (Tesseract default)</option>
                <option value="otsu">otsu (Global high-contrast forms)</option>
                <option value="adaptive-otsu">adaptive-otsu (Balanced scans)</option>
                <option value="sauvola">sauvola (Best for shadows & poor scans)</option>
              </select>
            </div>

            <div className="space-y-2.5 pt-1">
              <label className="flex items-start gap-2.5 text-xs text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.deskew}
                  onChange={(e) => onUpdateConfig({ deskew: e.target.checked })}
                  className="mt-0.5 accent-[var(--mint-accent)]"
                />
                <span>
                  <strong className="font-medium">Deskew pages</strong>
                  <span className="block text-[var(--ink-muted)]">
                    Straightens feeder tilt prior to line segmentation.
                  </span>
                </span>
              </label>

              <label className="flex items-start gap-2.5 text-xs text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.clean}
                  onChange={(e) =>
                    onUpdateConfig({
                      clean: e.target.checked,
                      cleanFinal: e.target.checked ? config.cleanFinal : false,
                    })
                  }
                  className="mt-0.5 accent-[var(--mint-accent)]"
                />
                <span>
                  <strong className="font-medium">Clean artifacts via unpaper</strong>
                  <span className="block text-[var(--ink-muted)]">
                    Strips dust speckles and binder punch holes for OCR.
                  </span>
                </span>
              </label>

              <label className="flex items-start gap-2.5 text-xs text-[var(--ink)] cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.unpaperArgs.includes('--no-border-scan')}
                  onChange={(e) =>
                    onUpdateConfig({
                      clean: true,
                      unpaperArgs: e.target.checked
                        ? '--no-mask-scan --no-border-scan --no-wipe'
                        : '',
                    })
                  }
                  className="mt-0.5 accent-[var(--mint-accent)]"
                />
                <span>
                  <strong className="font-medium">Grid-safe table preservation</strong>
                  <span className="block text-[var(--ink-muted)]">
                    Prevents unpaper from clipping thin outer table borders.
                  </span>
                </span>
              </label>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
