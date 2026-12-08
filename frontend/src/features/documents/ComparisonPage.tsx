import React, { useEffect, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { FileDiff } from 'lucide-react';
import { api } from '../../services/api';
import type { DocumentCompareResponse } from '../../types/api';
import {
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Notice,
  PageHeader,
  Panel,
  Select,
  StatusBadge,
  Tabs,
} from '../../components/ui';

export const ComparisonPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const { data: documents = [] } = useQuery({
    queryKey: ['documents-for-compare'],
    queryFn: () => api.listDocuments(),
  });

  const [sourceId, setSourceId] = useState(searchParams.get('source') || '');
  const [targetId, setTargetId] = useState(searchParams.get('target') || '');
  const [sourceVersion, setSourceVersion] = useState<string>('');
  const [targetVersion, setTargetVersion] = useState<string>('');
  const [result, setResult] = useState<DocumentCompareResponse | null>(null);
  const [viewTab, setViewTab] = useState('semantic');

  useEffect(() => {
    const src = searchParams.get('source');
    if (src) setSourceId(src);
  }, [searchParams]);

  const { data: sourceDetail } = useQuery({
    queryKey: ['compare-doc-detail', sourceId],
    queryFn: () => api.getDocument(sourceId),
    enabled: Boolean(sourceId),
  });

  const { data: targetDetail } = useQuery({
    queryKey: ['compare-doc-detail', targetId],
    queryFn: () => api.getDocument(targetId),
    enabled: Boolean(targetId),
  });

  const compareMutation = useMutation({
    mutationFn: () =>
      api.compareDocuments({
        source_document_id: sourceId,
        target_document_id: targetId,
        source_version: sourceVersion ? Number(sourceVersion) : undefined,
        target_version: targetVersion ? Number(targetVersion) : undefined,
      }),
    onSuccess: (res) => setResult(res),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Intelligence"
        title="Compare Documents"
        description="Analyze two documents or two versions of the same document to surface semantic changes and exact diffs."
      />

      <Panel>
        <div className="space-y-4">
          <div className="grid gap-4 md:grid-cols-2">
            <div className="space-y-2.5">
              <Field label="Original document">
                <Select
                  value={sourceId}
                  onChange={(e) => {
                    setSourceId(e.target.value);
                    setSourceVersion('');
                  }}
                >
                  <option value="">Choose original document…</option>
                  {documents.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title} (v{d.current_version_number})
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Version">
                <Select
                  disabled={!sourceDetail?.versions.length}
                  value={sourceVersion}
                  onChange={(e) => setSourceVersion(e.target.value)}
                >
                  <option value="">Latest version</option>
                  {(sourceDetail?.versions || []).map((v) => (
                    <option key={v.id} value={String(v.version_number)}>
                      v{v.version_number} — {v.original_filename}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>

            <div className="space-y-2.5">
              <Field label="Updated / target document">
                <Select
                  value={targetId}
                  onChange={(e) => {
                    setTargetId(e.target.value);
                    setTargetVersion('');
                  }}
                >
                  <option value="">Choose target document…</option>
                  {documents.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title} (v{d.current_version_number})
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label="Version">
                <Select
                  disabled={!targetDetail?.versions.length}
                  value={targetVersion}
                  onChange={(e) => setTargetVersion(e.target.value)}
                >
                  <option value="">Latest version</option>
                  {(targetDetail?.versions || []).map((v) => (
                    <option key={v.id} value={String(v.version_number)}>
                      v{v.version_number} — {v.original_filename}
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          </div>

          <div className="flex justify-end">
            <Button
              variant="primary"
              disabled={!sourceId || !targetId}
              loading={compareMutation.isPending}
              onClick={() => compareMutation.mutate()}
            >
              <FileDiff className="h-3.5 w-3.5" />
              Compare documents
            </Button>
          </div>
        </div>
      </Panel>

      {compareMutation.isError && <ErrorBanner message={(compareMutation.error as Error).message} />}

      {result && (
        <div className="space-y-5">
          <Panel
            title={`${result.source_title} (v${result.source_version}) vs ${result.target_title} (v${result.target_version})`}
            actions={
              <div className="flex flex-wrap gap-1.5">
                <span className="badge badge-success">+{result.exact_diff_summary.added_lines} added</span>
                <span className="badge badge-danger">-{result.exact_diff_summary.removed_lines} removed</span>
                <span className="badge badge-warning">~{result.exact_diff_summary.modified_lines} modified</span>
              </div>
            }
          >
            <p className="text-xs leading-relaxed text-[var(--ink-2)]">{result.ai_explanation}</p>
            <Notice tone="info" className="mt-3">
              {result.disclaimer}
            </Notice>
          </Panel>

          <Panel
            title="Detected changes"
            actions={
              <Tabs
                value={viewTab}
                onChange={setViewTab}
                tabs={[
                  { value: 'semantic', label: 'Semantic changes', count: result.semantic_changes.length },
                  { value: 'diff', label: 'Line-by-line diff', count: result.diff_hunks.length },
                ]}
              />
            }
          >
            {viewTab === 'semantic' ? (
              result.semantic_changes.length === 0 ? (
                <EmptyState
                  title="No substantive semantic differences"
                  description="Only minor phrasing or formatting differences were found between the two documents."
                />
              ) : (
                <div className="space-y-3">
                  {result.semantic_changes.map((sc, idx) => (
                    <div key={idx} className="panel-flat p-4 space-y-2.5 text-xs">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="badge badge-intel capitalize">{sc.category}</span>
                        <StatusBadge status={sc.severity} />
                        <span className="font-semibold text-[var(--ink)]">{sc.summary}</span>
                      </div>
                      <div className="grid gap-3 md:grid-cols-2">
                        <div className="rounded-md border border-[rgb(var(--danger-rgb)/0.28)] bg-[rgb(var(--danger-rgb)/0.06)] p-3">
                          <div className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--danger)]">
                            Original
                          </div>
                          <div className={sc.source_excerpt ? 'text-[var(--ink-2)]' : 'italic text-[var(--ink-3)]'}>
                            {sc.source_excerpt || 'Not present in original'}
                          </div>
                        </div>
                        <div className="rounded-md border border-[rgb(var(--success-rgb)/0.28)] bg-[rgb(var(--success-rgb)/0.06)] p-3">
                          <div className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--success)]">
                            Updated
                          </div>
                          <div className={sc.target_excerpt ? 'text-[var(--ink-2)]' : 'italic text-[var(--ink-3)]'}>
                            {sc.target_excerpt || 'Removed in updated version'}
                          </div>
                        </div>
                      </div>
                      <div className="text-[11px] text-[var(--ink-3)]">Rationale: {sc.rationale}</div>
                    </div>
                  ))}
                </div>
              )
            ) : result.diff_hunks.length === 0 ? (
              <EmptyState title="No line differences" description="The extracted text matches line by line." />
            ) : (
              <div className="max-h-[60vh] space-y-2 overflow-y-auto text-xs">
                {result.diff_hunks.map((h, i) => (
                  <div key={i} className="grid gap-2 rounded-md border border-[var(--line)] p-2.5 md:grid-cols-2">
                    <div className="rounded border border-[rgb(var(--danger-rgb)/0.25)] bg-[rgb(var(--danger-rgb)/0.06)] p-2.5">
                      <div className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--danger)]">
                        Original
                      </div>
                      <div className="mono whitespace-pre-wrap text-[var(--ink-2)]">
                        {h.source_lines.length ? h.source_lines.map((l) => `- ${l}`).join('\n') : '—'}
                      </div>
                    </div>
                    <div className="rounded border border-[rgb(var(--success-rgb)/0.25)] bg-[rgb(var(--success-rgb)/0.06)] p-2.5">
                      <div className="mb-1 text-[10.5px] font-semibold uppercase tracking-wide text-[var(--success)]">
                        Updated
                      </div>
                      <div className="mono whitespace-pre-wrap text-[var(--ink-2)]">
                        {h.target_lines.length ? h.target_lines.map((l) => `+ ${l}`).join('\n') : '—'}
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Panel>
        </div>
      )}
    </div>
  );
};
