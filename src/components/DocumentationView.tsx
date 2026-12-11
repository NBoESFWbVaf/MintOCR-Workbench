import { useMemo, useState, type ReactNode } from 'react';
import { BookOpen, Check, Copy, Search } from 'lucide-react';
import { DOCUMENTATION_ENTRIES } from '../repositoryFiles';

function renderInlineMarkdown(text: string): ReactNode[] {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g);
  return parts.map((segment, index) => {
    if (segment.startsWith('`') && segment.endsWith('`')) {
      return (
        <code
          key={index}
          className="rounded bg-[var(--surface-subtle)] px-1.5 py-0.5 font-mono text-[12px] text-[var(--ink)]"
        >
          {segment.slice(1, -1)}
        </code>
      );
    }
    if (segment.startsWith('**') && segment.endsWith('**')) {
      return (
        <strong key={index} className="font-semibold text-[var(--ink)]">
          {segment.slice(2, -2)}
        </strong>
      );
    }
    return <span key={index}>{segment}</span>;
  });
}

function SafeMarkdownRenderer({ content }: { content: string }) {
  const lines = content.split('\n');
  const nodes: ReactNode[] = [];
  let index = 0;

  while (index < lines.length) {
    const line = lines[index];

    if (line.startsWith('```')) {
      const codeLines: string[] = [];
      index += 1;
      while (index < lines.length && !lines[index].startsWith('```')) {
        codeLines.push(lines[index]);
        index += 1;
      }
      nodes.push(
        <pre
          key={`code-${index}`}
          className="my-3 overflow-x-auto rounded-md border border-[var(--border-subtle)] bg-[var(--canvas)] p-3 font-mono text-xs leading-relaxed text-[var(--ink)]"
        >
          {codeLines.join('\n')}
        </pre>,
      );
      index += 1;
      continue;
    }

    if (line.trim().startsWith('|') && index + 1 < lines.length && lines[index + 1].includes('---')) {
      const headers = line
        .split('|')
        .map((cell) => cell.trim())
        .filter(Boolean);
      index += 2;
      const bodyRows: string[][] = [];
      while (index < lines.length && lines[index].trim().startsWith('|')) {
        bodyRows.push(
          lines[index]
            .split('|')
            .map((cell) => cell.trim())
            .filter(Boolean),
        );
        index += 1;
      }
      nodes.push(
        <div key={`table-${index}`} className="my-4 overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-[var(--border-strong)] text-[var(--ink-muted)]">
                {headers.map((header, hIdx) => (
                  <th key={hIdx} className="py-2 pr-4 font-semibold">
                    {renderInlineMarkdown(header)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--border-subtle)]">
              {bodyRows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {row.map((cell, cIdx) => (
                    <td key={cIdx} className="py-2 pr-4 text-[var(--ink)]">
                      {renderInlineMarkdown(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    if (line.startsWith('# ')) {
      nodes.push(
        <h1 key={`h1-${index}`} className="mb-3 mt-1 text-xl font-bold text-[var(--ink)]">
          {renderInlineMarkdown(line.slice(2))}
        </h1>,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('## ')) {
      nodes.push(
        <h2
          key={`h2-${index}`}
          className="mb-2 mt-6 border-b border-[var(--border-subtle)] pb-1.5 text-base font-semibold text-[var(--ink)]"
        >
          {renderInlineMarkdown(line.slice(3))}
        </h2>,
      );
      index += 1;
      continue;
    }
    if (line.startsWith('### ')) {
      nodes.push(
        <h3 key={`h3-${index}`} className="mb-1.5 mt-4 text-sm font-semibold text-[var(--ink)]">
          {renderInlineMarkdown(line.slice(4))}
        </h3>,
      );
      index += 1;
      continue;
    }

    if (/^\s*[-*]\s+/.test(line)) {
      const items: string[] = [];
      while (index < lines.length && /^\s*[-*]\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*[-*]\s+/, ''));
        index += 1;
      }
      nodes.push(
        <ul key={`ul-${index}`} className="my-2 list-disc space-y-1.5 pl-5 text-sm text-[var(--ink)]">
          {items.map((item, i) => (
            <li key={i} className="leading-relaxed">
              {renderInlineMarkdown(item)}
            </li>
          ))}
        </ul>,
      );
      continue;
    }

    if (/^\s*\d+\.\s+/.test(line)) {
      const items: string[] = [];
      while (index < lines.length && /^\s*\d+\.\s+/.test(lines[index])) {
        items.push(lines[index].replace(/^\s*\d+\.\s+/, ''));
        index += 1;
      }
      nodes.push(
        <ol key={`ol-${index}`} className="my-2 list-decimal space-y-1.5 pl-5 text-sm text-[var(--ink)]">
          {items.map((item, i) => (
            <li key={i} className="leading-relaxed">
              {renderInlineMarkdown(item)}
            </li>
          ))}
        </ol>,
      );
      continue;
    }

    if (line.trim() === '') {
      index += 1;
      continue;
    }

    nodes.push(
      <p key={`p-${index}`} className="my-2 text-sm leading-relaxed text-[var(--ink)]">
        {renderInlineMarkdown(line)}
      </p>,
    );
    index += 1;
  }

  return <div className="max-w-3xl">{nodes}</div>;
}

export function DocumentationView() {
  const [selectedPath, setSelectedPath] = useState<string>('README.md');
  const [searchQuery, setSearchQuery] = useState<string>('');
  const [showRaw, setShowRaw] = useState<boolean>(false);
  const [copied, setCopied] = useState<boolean>(false);

  const filteredDocs = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    if (!query) return DOCUMENTATION_ENTRIES;
    return DOCUMENTATION_ENTRIES.filter(
      (doc) =>
        doc.path.toLowerCase().includes(query) ||
        doc.description.toLowerCase().includes(query) ||
        doc.content.toLowerCase().includes(query),
    );
  }, [searchQuery]);

  const activeDoc =
    DOCUMENTATION_ENTRIES.find((doc) => doc.path === selectedPath) ??
    filteredDocs[0] ??
    DOCUMENTATION_ENTRIES[0];

  const handleCopyMarkdown = async () => {
    if (!activeDoc) return;
    try {
      await navigator.clipboard.writeText(activeDoc.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // Ignore clipboard restriction
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--border-subtle)] pb-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-[var(--ink)]">
            Markdown Documentation &amp; Directives
          </h1>
          <p className="mt-1 text-sm text-[var(--ink-muted)]">
            Complete English Markdown documentation, SemVer v0.1.0 changelog, and binding AGENTS.md
            engineering rules.
          </p>
        </div>

        <div className="relative w-full sm:w-64">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[var(--ink-muted)]" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search documentation..."
            className="w-full rounded-md border border-[var(--border-subtle)] bg-[var(--surface)] py-1.5 pl-8 pr-3 text-xs text-[var(--ink)] placeholder:text-[var(--ink-muted)] focus-visible:outline-2 focus-visible:outline-[var(--mint-accent)]"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-3 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)] overflow-hidden self-start">
          {filteredDocs.length === 0 ? (
            <div className="p-4 text-xs text-[var(--ink-muted)]">
              No Markdown documents match &ldquo;{searchQuery}&rdquo;.
            </div>
          ) : (
            <ul className="divide-y divide-[var(--border-subtle)]">
              {filteredDocs.map((doc) => {
                const active = activeDoc?.path === doc.path;
                return (
                  <li key={doc.path}>
                    <button
                      type="button"
                      onClick={() => setSelectedPath(doc.path)}
                      className={`w-full px-3.5 py-3 text-left transition-colors ${
                        active
                          ? 'bg-[var(--mint-accent-soft)] text-[var(--ink)]'
                          : 'hover:bg-[var(--surface-subtle)]/60 text-[var(--ink)]'
                      }`}
                    >
                      <div className="flex items-center gap-2 font-mono text-xs font-semibold">
                        <BookOpen className="h-3.5 w-3.5 shrink-0 text-[var(--mint-accent)]" />
                        <span className="truncate">{doc.path}</span>
                      </div>
                      <p className="mt-1 text-[11px] text-[var(--ink-muted)]">{doc.description}</p>
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>

        <div className="lg:col-span-9 rounded-lg border border-[var(--border-subtle)] bg-[var(--surface)]">
          {activeDoc && (
            <>
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border-subtle)] px-5 py-3">
                <div className="font-mono text-xs font-semibold text-[var(--ink)]">
                  {activeDoc.path}
                </div>
                <div className="flex items-center gap-2">
                  <div className="flex items-center gap-1 rounded bg-[var(--surface-subtle)] p-0.5">
                    <button
                      type="button"
                      onClick={() => setShowRaw(false)}
                      className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                        !showRaw
                          ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                          : 'text-[var(--ink-muted)]'
                      }`}
                    >
                      Rendered
                    </button>
                    <button
                      type="button"
                      onClick={() => setShowRaw(true)}
                      className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                        showRaw
                          ? 'bg-[var(--surface)] text-[var(--ink)] shadow-xs'
                          : 'text-[var(--ink-muted)]'
                      }`}
                    >
                      Raw Markdown
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={handleCopyMarkdown}
                    className="inline-flex items-center gap-1.5 rounded border border-[var(--border-subtle)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--ink)] hover:bg-[var(--surface-subtle)] whitespace-nowrap"
                  >
                    {copied ? (
                      <Check className="h-3.5 w-3.5 text-[var(--status-ok)]" />
                    ) : (
                      <Copy className="h-3.5 w-3.5" />
                    )}
                    {copied ? 'Copied' : 'Copy MD'}
                  </button>
                </div>
              </div>

              <div className="p-6">
                {showRaw ? (
                  <pre className="overflow-x-auto rounded border border-[var(--border-subtle)] bg-[var(--canvas)] p-4 font-mono text-xs leading-relaxed text-[var(--ink)]">
                    {activeDoc.content}
                  </pre>
                ) : (
                  <SafeMarkdownRenderer content={activeDoc.content} />
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
