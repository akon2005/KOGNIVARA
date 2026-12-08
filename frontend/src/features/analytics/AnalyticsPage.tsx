import React from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Play } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import { useCountUp } from '../../hooks/useCountUp';
import { Badge, Button, ErrorBanner, LoadingState, PageHeader, Panel, formatDateTime, formatNumber, useToast } from '../../components/ui';

const CATEGORY_COLORS = ['#3B6FD8', '#1C6E52', '#B87A1E', '#7D4E9D', '#257C99', '#596375'];

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="panel-elevated px-3 py-2 text-[11px]">
      {label && <div className="font-semibold text-[var(--ink)]">{label}</div>}
      {payload.map((entry: any, idx: number) => (
        <div key={idx} className="mt-0.5 flex items-center gap-2 text-[var(--ink-2)]">
          <span
            className="h-2 w-2 rounded-full"
            style={{ background: entry.color || entry.fill || 'var(--intel)' }}
          />
          <span>{entry.name}</span>
          <span className="ml-auto font-mono font-semibold text-[var(--ink)]">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

export const AnalyticsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user } = useAuthStore();
  const { showToast } = useToast();
  const isAdmin = user?.role === 'super_admin' || user?.role === 'department_admin';

  const {
    data: deptRows = [],
    isLoading: deptLoading,
    error: deptError,
  } = useQuery({
    queryKey: ['analytics-departments'],
    queryFn: api.getDepartmentAnalytics,
  });

  const {
    data: coverage,
    isLoading: covLoading,
    error: covError,
  } = useQuery({
    queryKey: ['analytics-coverage'],
    queryFn: api.getCoverageAnalytics,
  });

  const { data: okfHealth } = useQuery({
    queryKey: ['okf-conformance'],
    queryFn: api.getOkfConformanceHealth,
  });

  const { data: evalRuns = [] } = useQuery({
    queryKey: ['evaluation-runs'],
    queryFn: api.listEvaluationRuns,
  });

  const runEvalMutation = useMutation({
    mutationFn: () => api.triggerEvaluationRun({ name: 'Multi-Strategy RAG & OKF Benchmark' }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['evaluation-runs'] });
      showToast('Reproducible benchmark completed across all strategies', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const latestEval = evalRuns[0];

  const evaluatedCount = useCountUp(coverage?.total_evaluated_responses ?? 0);
  const latencyMs = useCountUp(Math.round(coverage?.avg_query_latency_ms ?? 0));
  const categoryCount = useCountUp(coverage?.categories.length ?? 0);

  if (deptLoading || covLoading) {
    return <LoadingState label="Loading organizational analytics…" rows={4} />;
  }

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Intelligence"
        title="Analytics"
        description="Departmental document coverage, taxonomy distribution, and retrieval evidence quality metrics."
      />

      {(deptError || covError) && (
        <ErrorBanner message="Some analytics datasets failed to load. Please refresh or check backend logs." />
      )}

      <div className="grid gap-4 sm:grid-cols-3">
        <Panel>
          <div className="mono-label">Evaluated responses</div>
          <div className="metric-value mt-2.5 text-[1.55rem] font-semibold text-[var(--ink)]">
            {formatNumber(evaluatedCount)}
          </div>
          <div className="mt-1 text-[11px] text-[var(--ink-3)]">Assistant answers with evidence evaluation</div>
        </Panel>
        <Panel>
          <div className="mono-label">Mean retrieval latency</div>
          <div className="metric-value mt-2.5 text-[1.55rem] font-semibold text-[var(--ink)]">
            {formatNumber(latencyMs)} ms
          </div>
          <div className="mt-1 text-[11px] text-[var(--ink-3)]">Hybrid retrieval + reranking + verification</div>
        </Panel>
        <Panel>
          <div className="mono-label">Indexed categories</div>
          <div className="metric-value mt-2.5 text-[1.55rem] font-semibold text-[var(--ink)]">
            {formatNumber(categoryCount)}
          </div>
          <div className="mt-1 text-[11px] text-[var(--ink-3)]">Distinct authorized document categories</div>
        </Panel>
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel
          title="Department coverage vs open gaps"
          subtitle="Indexed documents compared against unresolved gap clusters"
        >
          {deptRows.length === 0 ? (
            <div className="flex h-64 items-center justify-center text-xs text-[var(--ink-3)]">
              No department analytics available yet.
            </div>
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={deptRows} barCategoryGap="24%">
                  <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--line)" />
                  <XAxis dataKey="department_code" tick={{ fontSize: 11, fill: 'var(--ink-3)' }} tickLine={false} axisLine={false} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: 'var(--ink-3)' }} tickLine={false} axisLine={false} width={28} />
                  <Tooltip content={<ChartTooltip />} cursor={{ fill: 'var(--surface-2)' }} />
                  <Bar dataKey="indexed_documents" name="Indexed docs" fill="var(--intel)" radius={[4, 4, 0, 0]} maxBarSize={34} />
                  <Bar dataKey="open_gaps" name="Open gaps" fill="var(--warning)" radius={[4, 4, 0, 0]} maxBarSize={34} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>

        <Panel
          title="Document category distribution"
          subtitle="Authorized documents grouped by classification"
        >
          {!coverage?.categories?.length ? (
            <div className="flex h-64 items-center justify-center text-xs text-[var(--ink-3)]">
              No categorized documents found.
            </div>
          ) : (
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={coverage.categories}
                    dataKey="count"
                    nameKey="category"
                    cx="50%"
                    cy="50%"
                    innerRadius={56}
                    outerRadius={92}
                    paddingAngle={2}
                    label={({ name, value }) => `${name} (${value})`}
                  >
                    {coverage.categories.map((_, idx) => (
                      <Cell key={idx} fill={CATEGORY_COLORS[idx % CATEGORY_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip content={<ChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}
        </Panel>
      </div>

      <Panel
        title="Assistant evidence outcomes"
        subtitle="Breakdown of sufficient, partial, conflicting, and insufficient retrieval states"
      >
        <div className="h-56">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={coverage?.evidence_breakdown || []} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" horizontal={false} stroke="var(--line)" />
              <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: 'var(--ink-3)' }} tickLine={false} axisLine={false} />
              <YAxis type="category" dataKey="status" tick={{ fontSize: 11, fill: 'var(--ink-2)' }} tickLine={false} axisLine={false} width={90} />
              <Tooltip content={<ChartTooltip />} cursor={{ fill: 'var(--surface-2)' }} />
              <Bar dataKey="count" name="Responses" fill="var(--accent)" radius={[0, 4, 4, 0]} maxBarSize={26} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      {/* OKF Knowledge Conformance & Research Benchmark */}
      {okfHealth && (
        <Panel
          title="OKF v0.3 Knowledge Integrity & Freshness"
          subtitle="Live validation status, human verification coverage, and link integrity across accessible OKF concepts"
        >
          <div className="grid gap-3 sm:grid-cols-5 text-xs">
            <div className="rounded-md border border-[var(--line)] p-3">
              <div className="mono-label">Concepts</div>
              <div className="mt-1 text-lg font-semibold text-[var(--ink)]">{okfHealth.total_concepts}</div>
            </div>
            <div className="rounded-md border border-[var(--line)] p-3">
              <div className="mono-label">Spec Valid</div>
              <div className="mt-1 text-lg font-semibold text-[var(--success)]">{okfHealth.valid_count}</div>
            </div>
            <div className="rounded-md border border-[var(--line)] p-3">
              <div className="mono-label">Human Verified</div>
              <div className="mt-1 text-lg font-semibold text-[var(--ink)]">{okfHealth.human_verified_count}</div>
            </div>
            <div className="rounded-md border border-[var(--line)] p-3">
              <div className="mono-label">Stale Concepts</div>
              <div className="mt-1 text-lg font-semibold text-[var(--warning)]">{okfHealth.stale_count}</div>
            </div>
            <div className="rounded-md border border-[var(--line)] p-3">
              <div className="mono-label">Broken Links</div>
              <div className="mt-1 text-lg font-semibold text-[var(--danger)]">{okfHealth.broken_links_count}</div>
            </div>
          </div>
        </Panel>
      )}

      <Panel
        title="Reproducible Retrieval & Agentic Benchmark"
        subtitle={
          latestEval
            ? `${latestEval.name} (${latestEval.dataset_size} queries · ${formatDateTime(latestEval.created_at)})`
            : 'Run real database evaluation comparing BM25, Dense, Hybrid RRF, Hybrid+Rerank, Hybrid+OKF, Hybrid+Graph, and Agentic RAG'
        }
        actions={
          isAdmin && (
            <Button
              size="sm"
              variant="primary"
              loading={runEvalMutation.isPending}
              onClick={() => runEvalMutation.mutate()}
            >
              <Play className="h-3.5 w-3.5" /> Run Live Benchmark
            </Button>
          )
        }
      >
        {!latestEval ? (
          <div className="py-6 text-center text-xs text-[var(--ink-3)]">
            No benchmark run persisted yet. {isAdmin ? 'Click "Run Live Benchmark" to measure real observed metrics.' : 'Ask an administrator to execute a benchmark run.'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[var(--line)] text-[10.5px] font-semibold uppercase tracking-wide text-[var(--ink-3)]">
                  <th className="py-2 pr-3">Strategy</th>
                  <th className="py-2 pr-3 text-right">Recall@5</th>
                  <th className="py-2 pr-3 text-right">MRR@5</th>
                  <th className="py-2 pr-3 text-right">nDCG@5</th>
                  <th className="py-2 pr-3 text-right">Keyword Cov</th>
                  <th className="py-2 pr-3 text-right">Citation Valid</th>
                  <th className="py-2 pr-3 text-right">Abstention Acc</th>
                  <th className="py-2 text-right">Mean Latency</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--line)]">
                {Object.entries(latestEval.summary_metrics).map(([strategy, m]) => (
                  <tr key={strategy}>
                    <td className="py-2.5 pr-3">
                      <Badge tone={strategy.includes('graph') || strategy.includes('agentic') ? 'success' : 'neutral'}>
                        {strategy}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-right mono">{(m.recall_at_5 * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-3 text-right mono">{m.mrr_at_5.toFixed(3)}</td>
                    <td className="py-2.5 pr-3 text-right mono">{m.ndcg_at_5.toFixed(3)}</td>
                    <td className="py-2.5 pr-3 text-right mono">{(m.answer_keyword_coverage * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-3 text-right mono">{(m.citation_validity_rate * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-3 text-right mono">{(m.abstention_accuracy * 100).toFixed(1)}%</td>
                    <td className="py-2.5 text-right mono">{m.mean_latency_ms.toFixed(1)} ms</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </div>
  );
};
