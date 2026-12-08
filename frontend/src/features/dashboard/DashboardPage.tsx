import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  FileText,
  MessageSquare,
  ThumbsUp,
  Upload,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import { useCountUp } from '../../hooks/useCountUp';
import {
  ErrorBanner,
  Panel,
  Skeleton,
  StatusBadge,
  formatDateTime,
  formatNumber,
  relativeTime,
} from '../../components/ui';
import { StaggerGroup, StaggerItem } from '../../components/motion';

function MetricBlock({
  label,
  value,
  suffix = '',
  sublabel,
  icon: Icon,
  tone = 'neutral',
}: {
  label: string;
  value: number;
  suffix?: string;
  sublabel: string;
  icon: React.ComponentType<{ className?: string }>;
  tone?: 'neutral' | 'accent' | 'success' | 'warning' | 'info';
}) {
  const animated = useCountUp(value);
  const iconTone = {
    neutral: 'text-[var(--ink-2)] bg-[var(--surface-2)]',
    accent: 'text-[var(--accent-ink)] bg-[rgb(var(--accent-rgb)/0.1)]',
    success: 'text-[var(--success)] bg-[rgb(var(--success-rgb)/0.1)]',
    warning: 'text-[var(--warning)] bg-[rgb(var(--warning-rgb)/0.1)]',
    info: 'text-[var(--intel)] bg-[rgb(var(--intel-rgb)/0.1)]',
  }[tone];

  return (
    <div className="panel p-4 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-medium text-[var(--ink-2)]">{label}</span>
        <span className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-md ${iconTone}`}>
          <Icon className="h-3.5 w-3.5" />
        </span>
      </div>
      <div className="metric-value mt-3 text-[1.55rem] font-semibold text-[var(--ink)]">
        {formatNumber(animated)}
        {suffix}
      </div>
      <div className="mt-1.5 truncate text-[11px] text-[var(--ink-3)]">{sublabel}</div>
    </div>
  );
}

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="panel-elevated px-3 py-2 text-[11px]">
      <div className="font-semibold text-[var(--ink)]">{label}</div>
      {payload.map((entry: any) => (
        <div key={entry.dataKey} className="mt-1 flex items-center gap-2 text-[var(--ink-2)]">
          <span className="h-2 w-2 rounded-full" style={{ background: entry.fill }} />
          <span>{entry.name}</span>
          <span className="ml-auto font-mono font-semibold text-[var(--ink)]">{entry.value}</span>
        </div>
      ))}
    </div>
  );
}

export const DashboardPage: React.FC = () => {
  const { activeDepartmentId, user } = useAuthStore();

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['analytics-overview', activeDepartmentId],
    queryFn: () => api.getAnalyticsOverview(activeDepartmentId),
  });

  const { data: openGaps = [] } = useQuery({
    queryKey: ['dashboard-open-gaps', activeDepartmentId],
    queryFn: () => api.listKnowledgeGaps({ status: 'open', department_id: activeDepartmentId }),
  });

  if (isLoading) {
    return (
      <div className="space-y-5">
        <div className="space-y-2 border-b border-[var(--line)] pb-4">
          <Skeleton className="h-6 w-60" />
          <Skeleton className="h-3.5 w-80" />
        </div>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
          <Skeleton className="h-28" />
        </div>
        <div className="grid gap-5 lg:grid-cols-12">
          <Skeleton className="h-80 lg:col-span-8" />
          <Skeleton className="h-80 lg:col-span-4" />
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <ErrorBanner
        message="Unable to load workspace overview. Verify your connection to the backend service."
        onRetry={() => refetch()}
      />
    );
  }

  const m = data.metrics;
  const totalDocs = m.total_documents ?? 0;
  const indexedDocs = m.indexed_documents ?? 0;
  const pendingDocs = m.pending_documents ?? 0;
  const failedDocs = m.failed_documents ?? 0;
  const openGapsCount = m.knowledge_gaps_open ?? 0;
  const indexedPct = totalDocs > 0 ? Math.round((indexedDocs / totalDocs) * 100) : 0;

  const positive = m.positive_feedback ?? 0;
  const negative = m.negative_feedback ?? 0;
  const feedbackTotal = positive + negative;
  const helpfulPct = feedbackTotal > 0 ? Math.round((positive / feedbackTotal) * 100) : null;

  const nameParts = (user?.full_name || '').trim().split(/\s+/).filter(Boolean);
  const honorifics = new Set(['dr.', 'dr', 'mr.', 'mr', 'ms.', 'ms', 'mrs.', 'mrs', 'prof.', 'prof']);
  const displayName =
    nameParts.length > 1 && honorifics.has(nameParts[0].toLowerCase())
      ? nameParts[1]
      : nameParts[0];
  const deptCount = data.department_distribution.length;
  const hasAttention = failedDocs > 0 || pendingDocs > 0 || openGapsCount > 0;

  return (
    <StaggerGroup className="space-y-5">
      {/* Header */}
      <StaggerItem>
        <header className="flex flex-wrap items-end justify-between gap-4 border-b border-[var(--line)] pb-4">
          <div className="min-w-0">
            <h1 className="text-[1.4rem] font-semibold leading-[1.2] tracking-[-0.025em] text-[var(--ink)] sm:text-[1.55rem]">
              {displayName ? `Welcome back, ${displayName}` : 'Workspace overview'}
            </h1>
            <p className="mt-1 text-[13px] text-[var(--ink-2)]">
              Authorized knowledge base status for {user?.organization_name || 'your organization'}
              {activeDepartmentId ? ' (filtered by department)' : ''}.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/documents?upload=1" className="btn">
              <Upload className="h-3.5 w-3.5" />
              Upload document
            </Link>
            <Link to="/assistant" className="btn btn-primary">
              <Bot className="h-3.5 w-3.5" />
              Ask Knowledge
            </Link>
          </div>
        </header>
      </StaggerItem>

      {/* Conditional Actionable Attention Bar */}
      {hasAttention && (
        <StaggerItem>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-[var(--line)] bg-[var(--surface-1)] px-4 py-2.5 text-xs">
            <span className="font-medium text-[var(--ink)]">Attention required</span>
            {failedDocs > 0 && (
              <Link to="/documents" className="inline-flex items-center gap-1.5 text-[var(--danger)] hover:underline">
                <AlertTriangle className="h-3.5 w-3.5" />
                {failedDocs} failed ingestion job{failedDocs === 1 ? '' : 's'}
              </Link>
            )}
            {pendingDocs > 0 && (
              <Link to="/documents" className="inline-flex items-center gap-1.5 text-[var(--warning)] hover:underline">
                <Clock className="h-3.5 w-3.5" />
                {pendingDocs} document{pendingDocs === 1 ? '' : 's'} processing
              </Link>
            )}
            {openGapsCount > 0 && (
              <Link to="/knowledge-gaps" className="inline-flex items-center gap-1.5 text-[var(--ink-2)] hover:text-[var(--ink)] hover:underline">
                <AlertTriangle className="h-3.5 w-3.5 text-[var(--warning)]" />
                {openGapsCount} open knowledge gap{openGapsCount === 1 ? '' : 's'}
              </Link>
            )}
            {(m.demo_documents_count ?? 0) > 0 && (
              <span className="ml-auto badge badge-neutral">
                {m.demo_documents_count} sample demo doc{m.demo_documents_count === 1 ? '' : 's'}
              </span>
            )}
          </div>
        </StaggerItem>
      )}

      {/* 4 High-Value Metrics */}
      <StaggerItem>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <MetricBlock
            label="Total documents"
            value={totalDocs}
            icon={FileText}
            tone="info"
            sublabel={`Across ${deptCount} department scope${deptCount === 1 ? '' : 's'}`}
          />
          <MetricBlock
            label="Indexed coverage"
            value={indexedPct}
            suffix="%"
            icon={CheckCircle2}
            tone="success"
            sublabel={`${formatNumber(indexedDocs)} of ${formatNumber(totalDocs)} searchable`}
          />
          <MetricBlock
            label="Questions asked"
            value={m.questions_asked ?? 0}
            icon={MessageSquare}
            tone="accent"
            sublabel="Total organization queries"
          />
          <MetricBlock
            label="Open knowledge gaps"
            value={openGapsCount}
            icon={AlertTriangle}
            tone={openGapsCount > 0 ? 'warning' : 'neutral'}
            sublabel="Topics needing documentation"
          />
        </div>
      </StaggerItem>

      {/* Main Content Grid */}
      <StaggerItem>
        <div className="grid gap-5 lg:grid-cols-12">
          {/* Left 8 Columns: Department Coverage Chart + Recent Documents */}
          <div className="space-y-5 lg:col-span-8">
            <Panel
              title="Documents by department"
              subtitle="Distribution of authorized documents in your current scope"
              actions={
                <Link to="/analytics" className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-ink)] hover:underline">
                  Full analytics <ArrowRight className="h-3 w-3" />
                </Link>
              }
            >
              {data.department_distribution.length === 0 ? (
                <div className="flex h-60 flex-col items-center justify-center text-center text-xs text-[var(--ink-3)]">
                  <p>No documents found in this scope.</p>
                  <Link to="/documents?upload=1" className="mt-2 font-medium text-[var(--accent-ink)] hover:underline">
                    Upload your first document
                  </Link>
                </div>
              ) : (
                <div className="h-[260px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.department_distribution} barCategoryGap="28%">
                      <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="var(--line)" />
                      <XAxis
                        dataKey="department"
                        tick={{ fontSize: 11, fill: 'var(--ink-3)' }}
                        tickLine={false}
                        axisLine={false}
                        interval={0}
                      />
                      <YAxis
                        allowDecimals={false}
                        tick={{ fontSize: 11, fill: 'var(--ink-3)' }}
                        tickLine={false}
                        axisLine={false}
                        width={28}
                      />
                      <Tooltip content={<ChartTooltip />} cursor={{ fill: 'var(--surface-2)' }} />
                      <Bar
                        dataKey="documents"
                        name="Documents"
                        fill="var(--intel)"
                        radius={[4, 4, 0, 0]}
                        maxBarSize={48}
                        animationDuration={400}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              )}
            </Panel>

            <Panel
              title="Recently added documents"
              subtitle="Latest uploads and their indexing status"
              bodyClassName="p-0"
              actions={
                <Link to="/documents" className="inline-flex items-center gap-1 text-xs font-medium text-[var(--accent-ink)] hover:underline">
                  View all <ArrowRight className="h-3 w-3" />
                </Link>
              }
            >
              {data.recent_documents.length === 0 ? (
                <div className="px-5 py-10 text-center text-xs text-[var(--ink-3)]">
                  No documents available yet.{' '}
                  <Link to="/documents?upload=1" className="font-medium text-[var(--accent-ink)] hover:underline">
                    Upload a document
                  </Link>{' '}
                  to begin indexing.
                </div>
              ) : (
                <div className="divide-y divide-[var(--line)]">
                  {data.recent_documents.map((doc) => (
                    <Link
                      key={doc.id}
                      to={`/documents/${doc.id}`}
                      className="flex items-center justify-between gap-3 px-5 py-3 transition-colors hover:bg-[var(--surface-2)]/60"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="truncate text-[13px] font-medium text-[var(--ink)]">{doc.title}</span>
                          {doc.is_demo && <span className="badge badge-neutral">Demo</span>}
                        </div>
                        <div className="mt-0.5 truncate text-[11px] text-[var(--ink-3)]">
                          {doc.department_name} · {doc.category} · {relativeTime(doc.created_at)}
                        </div>
                      </div>
                      <StatusBadge status={doc.processing_status} />
                    </Link>
                  ))}
                </div>
              )}
            </Panel>
          </div>

          {/* Right 4 Columns: Processing & Answer Quality + Open Gaps / Recent Activity */}
          <div className="space-y-5 lg:col-span-4">
            <Panel title="Pipeline & answer quality" subtitle="Ingestion reliability and user ratings">
              <div className="space-y-4">
                {/* Ingestion status breakdown */}
                <div className="space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[var(--ink-2)]">Indexed & searchable</span>
                    <span className="mono font-medium text-[var(--ink)]">{indexedDocs}</span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-[var(--surface-2)]">
                    <div
                      className="h-full rounded-full bg-[var(--success)] transition-[width] duration-300"
                      style={{ width: `${indexedPct}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between pt-1 text-[11px] text-[var(--ink-3)]">
                    <span>Avg indexing latency</span>
                    <span className="mono text-[var(--ink-2)]">
                      {formatNumber(Math.round(m.avg_ingestion_duration_ms ?? 0))} ms
                    </span>
                  </div>
                </div>

                <div className="h-px bg-[var(--line)]" />

                {/* Assistant feedback */}
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-[var(--ink)]">Assistant helpfulness</span>
                    <span className="mono text-[11px] text-[var(--ink-2)]">
                      {helpfulPct !== null ? `${helpfulPct}%` : 'No ratings yet'}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <div className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 px-3 py-2">
                      <div className="flex items-center gap-1.5 text-[11px] text-[var(--ink-3)]">
                        <ThumbsUp className="h-3 w-3 text-[var(--success)]" /> Helpful
                      </div>
                      <div className="metric-value mt-1 text-base font-semibold text-[var(--ink)]">
                        {formatNumber(positive)}
                      </div>
                    </div>
                    <div className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 px-3 py-2">
                      <div className="flex items-center gap-1.5 text-[11px] text-[var(--ink-3)]">
                        <AlertTriangle className="h-3 w-3 text-[var(--warning)]" /> Flagged
                      </div>
                      <div className="metric-value mt-1 text-base font-semibold text-[var(--ink)]">
                        {formatNumber(negative)}
                      </div>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between border-t border-[var(--line)] pt-3 text-xs">
                  <span className="text-[var(--ink-3)]">Workspace members</span>
                  <span className="font-medium text-[var(--ink)]">
                    {m.total_users === null ? 'Department scoped' : formatNumber(m.total_users)}
                  </span>
                </div>
              </div>
            </Panel>

            <Panel
              title="Open knowledge gaps"
              subtitle="Questions with weak or missing source coverage"
              bodyClassName="p-0"
              actions={
                <Link to="/knowledge-gaps" className="text-xs font-medium text-[var(--accent-ink)] hover:underline">
                  Review
                </Link>
              }
            >
              {openGaps.length === 0 ? (
                <div className="px-5 py-8 text-center text-xs text-[var(--ink-3)]">
                  No open knowledge gaps detected in this scope.
                </div>
              ) : (
                <div className="divide-y divide-[var(--line)]">
                  {openGaps.slice(0, 4).map((gap) => (
                    <Link
                      key={gap.id}
                      to="/knowledge-gaps"
                      className="block px-5 py-3 transition-colors hover:bg-[var(--surface-2)]/60"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-medium text-[var(--ink)]">{gap.title}</span>
                        <span className="mono shrink-0 text-[10.5px] text-[var(--ink-3)]">
                          {gap.query_count}x
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-[var(--ink-3)]">
                        {gap.department_name || 'Organization-wide'}
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </Panel>

            {data.recent_activity.length > 0 && (
              <Panel
                title="Recent audit activity"
                bodyClassName="p-0"
                actions={
                  <Link to="/audit" className="text-xs font-medium text-[var(--accent-ink)] hover:underline">
                    Log
                  </Link>
                }
              >
                <div className="divide-y divide-[var(--line)]">
                  {data.recent_activity.slice(0, 5).map((act) => (
                    <div key={act.id} className="flex items-center justify-between gap-3 px-5 py-2.5">
                      <div className="min-w-0">
                        <div className="mono truncate text-[11px] font-medium text-[var(--ink)]">
                          {act.action}
                        </div>
                        <div className="text-[10.5px] text-[var(--ink-3)]">{act.resource_type}</div>
                      </div>
                      <span className="shrink-0 text-[10.5px] tabular-nums text-[var(--ink-3)]">
                        {formatDateTime(act.created_at)}
                      </span>
                    </div>
                  ))}
                </div>
              </Panel>
            )}
          </div>
        </div>
      </StaggerItem>
    </StaggerGroup>
  );
};
