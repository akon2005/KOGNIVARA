import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { ChevronDown, ExternalLink } from 'lucide-react';
import { AnimatePresence, motion } from 'motion/react';
import type { CitationItem } from '../../types/api';
import { EASE_OUT } from '../../components/motion';

export const CitationCard: React.FC<{
  citation: CitationItem;
  index: number;
  onInspect: (citation: CitationItem) => void;
}> = ({ citation, index, onInspect }) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 p-3 text-xs transition-colors hover:border-[var(--line-strong)]">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5 font-medium text-[var(--ink)]">
            <span className="inline-flex h-4.5 min-w-5 items-center justify-center rounded border border-[var(--line)] bg-[var(--surface-1)] px-1 font-mono text-[10px] font-semibold text-[var(--ink-2)]">
              [{index + 1}]
            </span>
            <span className="truncate">{citation.document_title}</span>
          </div>
          <div className="mt-1 text-[11px] text-[var(--ink-3)]">
            {citation.page_number ? `Page ${citation.page_number}` : 'Section'} ·{' '}
            {citation.section_heading || 'General'} · Score{' '}
            <span className="mono">{citation.relevance_score.toFixed(2)}</span>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={() => onInspect(citation)}
            className="btn btn-sm"
            title="Inspect cited passage in source document"
          >
            Inspect
          </button>
          <Link
            to={`/documents/${citation.document_id}`}
            className="icon-btn icon-btn-sm"
            title="Open full document"
            aria-label={`Open ${citation.document_title}`}
          >
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="icon-btn icon-btn-sm"
            aria-label={expanded ? 'Collapse excerpt' : 'Expand excerpt'}
            aria-expanded={expanded}
          >
            <ChevronDown className={`h-3.5 w-3.5 transition-transform ${expanded ? 'rotate-180' : ''}`} />
          </button>
        </div>
      </div>

      <AnimatePresence initial={false}>
        {expanded && (
          <motion.div
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.16, ease: EASE_OUT }}
            className="overflow-hidden"
          >
            <div className="mt-2.5 border-t border-[var(--line)] pt-2.5 whitespace-pre-wrap text-[12px] leading-relaxed text-[var(--ink-2)]">
              “{citation.excerpt}”
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
