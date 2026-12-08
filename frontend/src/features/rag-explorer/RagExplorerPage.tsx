import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { Activity, ArrowRight, CheckCircle2, Play, Workflow } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  LoadingState,
  PageHeader,
  Panel,
  Select,
  StatusBadge,
  Toggle,
  formatDateTime,
  useToast,
} from '../../components/ui';

export const RagExplorerPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId } = useAuthStore();
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();

  const initialRunParam = searchParams.get('run');
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initialRunParam);
  const [queryText, setQueryText] = useState('What is our critical incident reporting timeline and encryption policy?');
  const [strategy, setStrategy] = useState('hybrid_graph');
  const [useMmr, setUseMmr] = useState(false);

  const { data: strategiesData } = useQuery({
    queryKey: ['retrieval-strategies'],
    queryFn: api.listRetrievalStrategies,
  });

  const { data: recentRuns = [], isLoading: runsLoading } = useQuery({
    queryKey: ['retrieval-runs'],
    queryFn: api.listRetrievalRuns,
  });

  const activeRunId = useMemo(() => {
    if (selectedRunId) return selectedRunId;
    return recentRuns[0]?.id || null;
  }, [selectedRunId, recentRuns]);

  const { data: traceDetail, isLoading: traceLoading, error: traceError } = useQuery({
    queryKey: ['retrieval-run-detail', activeRunId],
    queryFn: () => api.getRetrievalRun(activeRunId!),
    enabled: Boolean(activeRunId),
  });

  const executeMutation = useMutation({
    mutationFn: () =>
      api.runObservedRetrieval({
        query: queryText.trim(),
        strategy,
        department_id: activeDepartmentId,
        top_k: 6,
        use_mmr: useMmr,
      }),
    onSuccess: (res) => {
      setSelectedRunId(res.id);
      queryClient.invalidateQueries({ queryKey: ['retrieval-runs'] });
      queryClient.invalidateQueries({ queryKey: ['retrieval-run-detail', res.id] });
      showToast(`Retrieval trace captured (${res.latency_ms} ms)`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const orderedStageKeys = [
    'query_understanding',
    'sql_prefilter',
    'dense_retrieval',
    'bm25_retrieval',
    'rrf_fusion',
    'okf_enrichment',
    'graph_expansion',
    'rerank',
    'evidence_evaluation',
    'citation_verification',
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Observability & Inspection"
        title="RAG Pipeline Explorer"
        description="Inspect persisted query decomposition, SQL ACL pre-filtering, Dense + BM25 + OKF + Graph fusion scores, and citation verification latencies."
      />

      <Panel title="Run live traced retrieval" subtitle="Executes real database retrieval under your active RBAC scope">
        <div className="grid gap-3 md:grid-cols-12 items-end text-xs">
          <div className="md:col-span-5">
            <Field label="Test query">
              <Input
                value={queryText}
                onChange={(e) => setQueryText(e.target.value)}
                placeholder="Enter query to trace across RAG stages…"
              />
            </Field>
          </div>
          <div className="md:col-span-4">
            <Field label="Strategy">
              <Select value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                {(strategiesData?.strategies || []).map((st) => (
                  <option key={st.id} value={st.id}>
                    {st.name}
                  </option>
                ))}
              </Select>
            </Field>
          </div>
          <div className="md:col-span-3 flex items-center justify-between gap-2">
            <Toggle label="MMR" checked={useMmr} onChange={setUseMmr} />
            <Button
              variant="primary"
              disabled={!queryText.trim()}
              loading={executeMutation.isPending}
              onClick={() => executeMutation.mutate()}
            >
              <Play className="h-3.5 w-3.5" /> Trace Query
            </Button>
          </div>
        </div>
      </Panel>

      {traceError && <ErrorBanner message="Failed to load selected retrieval run." />}

      <div className="grid gap-5 lg:grid-cols-12">
        <Panel
          className="lg:col-span-4"
          title="Recent retrieval traces"
          subtitle={`${recentRuns.length} logged pipeline run(s)`}
        >
          {runsLoading ? (
            <LoadingState label="Loading traces…" rows={4} />
          ) : recentRuns.length === 0 ? (
            <EmptyState
              icon={<Workflow className="h-5 w-5" />}
              title="No retrieval traces yet"
              description="Run a query above or ask a question in Ask Knowledge to record a trace."
            />
          ) : (
            <div className="divide-y divide-[var(--line)] max-h-[540px] overflow-y-auto -mx-2">
              {recentRuns.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => setSelectedRunId(r.id)}
                  className={`w-full rounded-md px-3 py-2.5 text-left text-xs transition-colors ${
                    r.id === activeRunId ? 'bg-[var(--surface-2)]' : 'hover:bg-[var(--surface-2)]/50'
                  }`}
                >
                  <div className="line-clamp-2 font-medium text-[var(--ink)]">{r.query}</div>
                  <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[10.5px] text-[var(--ink-3)]">
                    <Badge tone="neutral">{r.strategy}</Badge>
                    <span className="mono">{r.latency_ms} ms</span>
                    {r.evidence_status && <StatusBadge status={r.evidence_status} />}
                    <span>{formatDateTime(r.created_at)}</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </Panel>

        <div className="space-y-5 lg:col-span-8">
          {traceLoading ? (
            <LoadingState label="Loading stage timings…" rows={4} />
          ) : !traceDetail ? (
            <Panel title="Pipeline inspection">
              <EmptyState
                icon={<Activity className="h-5 w-5" />}
                title="Select a retrieval trace"
                description="Inspect real per-stage timings and score attribution."
              />
            </Panel>
          ) : (
            <>
              <Panel
                title="Stage-by-stage execution telemetry"
                subtitle={`Strategy: ${traceDetail.strategy} · Total latency: ${traceDetail.latency_ms} ms · Candidates: ${traceDetail.candidate_count} → Selected: ${traceDetail.selected_count}`}
              >
                <div className="space-y-4 text-xs">
                  {traceDetail.sub_queries.length > 1 && (
                    <div className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 p-3">
                      <div className="mono-label mb-1">Decomposed Sub-Queries ({traceDetail.sub_queries.length})</div>
                      <ul className="list-disc pl-4 space-y-0.5 text-[var(--ink-2)]">
                        {traceDetail.sub_queries.map((sq, i) => (
                          <li key={i}>{sq}</li>
                        ))}
                      </ul>
                    </div>
                  )}

                  <div className="flex flex-wrap items-stretch gap-2">
                    {orderedStageKeys.map((key, idx) => {
                      const info = traceDetail.stage_timings[key];
                      if (!info) return null;
                      const enabled = info.enabled !== false;
                      return (
                        <React.Fragment key={key}>
                          <div
                            className={`min-w-[140px] flex-1 rounded-md border p-2.5 ${
                              enabled
                                ? 'border-[var(--line-strong)] bg-[var(--surface-1)]'
                                : 'border-[var(--line)] bg-[var(--surface-2)]/40 opacity-60'
                            }`}
                          >
                            <div className="mono text-[10px] font-semibold uppercase tracking-wide text-[var(--ink-3)]">
                              {key.replace(/_/g, ' ')}
                            </div>
                            <div className="mt-1 flex items-center justify-between">
                              <span className="mono text-sm font-semibold text-[var(--ink)]">
                                {String(info.ms ?? 0)} ms
                              </span>
                              {enabled ? (
                                <CheckCircle2 className="h-3.5 w-3.5 text-[var(--success)]" />
                              ) : (
                                <Badge tone="neutral">skipped</Badge>
                              )}
                            </div>
                          </div>
                          {idx < orderedStageKeys.length - 1 && (
                            <ArrowRight className="hidden self-center h-3.5 w-3.5 text-[var(--ink-3)] xl:block" />
                          )}
                        </React.Fragment>
                      );
                    })}
                  </div>
                </div>
              </Panel>

              <Panel
                title="Candidate vs Selected Evidence Ranking"
                subtitle="Observed BM25, Dense Cosine, RRF, OKF Concept Boost, Graph Boost, and Rerank scores"
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[var(--line)] text-[10.5px] font-semibold uppercase tracking-wide text-[var(--ink-3)]">
                        <th className="py-2 pr-2">#</th>
                        <th className="py-2 pr-3">Document & Excerpt</th>
                        <th className="py-2 pr-2">Kind</th>
                        <th className="py-2 pr-2 text-right">BM25</th>
                        <th className="py-2 pr-2 text-right">Dense</th>
                        <th className="py-2 pr-2 text-right">OKF</th>
                        <th className="py-2 pr-2 text-right">Graph</th>
                        <th className="py-2 text-right">Final</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[var(--line)]">
                      {traceDetail.results.map((r) => (
                        <tr
                          key={r.id}
                          className={r.selected_for_context ? 'bg-[rgb(var(--success-rgb)/0.05)]' : ''}
                        >
                          <td className="py-2.5 pr-2 mono font-semibold">
                            {r.rank}
                            {r.selected_for_context && (
                              <span className="ml-1 inline-block h-1.5 w-1.5 rounded-full bg-[var(--success)]" title="Included in context" />
                            )}
                          </td>
                          <td className="py-2.5 pr-3 max-w-md">
                            <div className="font-semibold text-[var(--ink)]">{r.title}</div>
                            {r.section_heading && (
                              <div className="text-[10.5px] text-[var(--ink-3)]">
                                {r.section_heading} {r.page_number ? `· p.${r.page_number}` : ''}
                              </div>
                            )}
                            <p className="mt-1 line-clamp-2 text-[11px] text-[var(--ink-2)]">{r.excerpt}</p>
                          </td>
                          <td className="py-2.5 pr-2">
                            <Badge tone={r.source_kind === 'okf_concept' ? 'success' : r.source_kind === 'graph_expansion' ? 'info' : 'neutral'}>
                              {r.source_kind}
                            </Badge>
                          </td>
                          <td className="py-2.5 pr-2 text-right mono">{r.bm25_score.toFixed(2)}</td>
                          <td className="py-2.5 pr-2 text-right mono">{r.dense_score.toFixed(3)}</td>
                          <td className="py-2.5 pr-2 text-right mono">{r.okf_boost.toFixed(3)}</td>
                          <td className="py-2.5 pr-2 text-right mono">{r.graph_boost.toFixed(3)}</td>
                          <td className="py-2.5 text-right mono font-semibold text-[var(--ink)]">
                            {r.final_score.toFixed(4)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
