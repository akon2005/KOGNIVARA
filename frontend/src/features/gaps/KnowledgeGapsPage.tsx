import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { AlertTriangle, Pencil, RefreshCw } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { KnowledgeGap } from '../../types/api';
import {
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  IconButton,
  LoadingState,
  Modal,
  Notice,
  PageHeader,
  Panel,
  Select,
  StatusBadge,
  Textarea,
  useToast,
} from '../../components/ui';

const isConfirmedGap = (gap: KnowledgeGap) => gap.confidence >= 0.7 || gap.query_count >= 3;

export const KnowledgeGapsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId, user } = useAuthStore();
  const { showToast } = useToast();
  const [statusFilter, setStatusFilter] = useState('');
  const [editingGap, setEditingGap] = useState<KnowledgeGap | null>(null);
  const [actionDraft, setActionDraft] = useState('');
  const canReview = user?.role === 'super_admin' || user?.role === 'department_admin';

  const { data: gaps = [], isLoading, error } = useQuery({
    queryKey: ['knowledge-gaps', activeDepartmentId, statusFilter],
    queryFn: () =>
      api.listKnowledgeGaps({
        department_id: activeDepartmentId,
        status: statusFilter || undefined,
      }),
  });

  const confirmedCount = useMemo(() => gaps.filter(isConfirmedGap).length, [gaps]);
  const potentialCount = gaps.length - confirmedCount;

  const analyzeMutation = useMutation({
    mutationFn: api.analyzeKnowledgeGaps,
    onSuccess: (res) => {
      queryClient.invalidateQueries({ queryKey: ['knowledge-gaps'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      showToast(`Gap analysis complete · ${res.length} topic(s) tracked`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, status, suggested_action }: { id: string; status: string; suggested_action?: string }) =>
      api.updateKnowledgeGap(id, { status, suggested_action }),
    onSuccess: () => {
      setEditingGap(null);
      queryClient.invalidateQueries({ queryKey: ['knowledge-gaps'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      showToast('Knowledge gap updated', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Intelligence"
        title="Knowledge Gaps"
        description="Unanswered questions and low-coverage topics surfaced from assistant retrieval outcomes."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Select
              aria-label="Filter gap status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="w-40"
            >
              <option value="">All statuses</option>
              <option value="open">Open</option>
              <option value="acknowledged">Acknowledged</option>
              <option value="in_progress">In progress</option>
              <option value="resolved">Resolved</option>
              <option value="dismissed">Dismissed</option>
            </Select>
            {canReview && (
              <Button
                variant="primary"
                loading={analyzeMutation.isPending}
                onClick={() => analyzeMutation.mutate()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Run gap analysis
              </Button>
            )}
          </div>
        }
      />

      {error && <ErrorBanner message="Failed to load knowledge gaps." />}

      {isLoading ? (
        <LoadingState label="Checking knowledge coverage…" rows={3} />
      ) : gaps.length === 0 ? (
        <Panel>
          <EmptyState
            icon={<AlertTriangle className="h-5 w-5" />}
            title="No knowledge gaps match your filter"
            description="Topics appear here when questions receive insufficient or conflicting evidence."
            action={
              statusFilter ? (
                <Button size="sm" onClick={() => setStatusFilter('')}>
                  Clear filter
                </Button>
              ) : undefined
            }
          />
        </Panel>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs text-[var(--ink-3)]">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--warning)]" />
              Confirmed: <strong className="text-[var(--ink)]">{confirmedCount}</strong>
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-[var(--ink-3)]" />
              Potential: <strong className="text-[var(--ink)]">{potentialCount}</strong>
            </span>
            <span>Confirmed gaps reflect repeated weak queries or high detection confidence.</span>
          </div>

          <div className="grid gap-4">
            {gaps.map((gap) => {
              const confirmed = isConfirmedGap(gap);
              return (
                <Panel key={gap.id}>
                  <div className="space-y-3.5">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <h2 className="text-sm font-semibold text-[var(--ink)]">{gap.title}</h2>
                          <StatusBadge status={gap.status} />
                          <span className={`badge ${confirmed ? 'badge-warning' : 'badge-neutral'}`}>
                            {confirmed ? 'Confirmed gap' : 'Potential gap'}
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-[var(--ink-3)]">
                          Department:{' '}
                          <strong className="font-medium text-[var(--ink-2)]">
                            {gap.department_name || 'Organization-wide'}
                          </strong>{' '}
                          · Asked <span className="mono font-medium text-[var(--ink)]">{gap.query_count}</span> times ·{' '}
                          Confidence{' '}
                          <span className="mono font-medium text-[var(--ink)]">
                            {Math.round(gap.confidence * 100)}%
                          </span>
                        </div>
                      </div>

                      {canReview && (
                        <div className="flex items-center gap-1.5">
                          <IconButton
                            label="Edit remediation plan"
                            size="sm"
                            onClick={() => {
                              setEditingGap(gap);
                              setActionDraft(gap.suggested_action || '');
                            }}
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </IconButton>
                          <Select
                            aria-label={`Status for ${gap.title}`}
                            value={gap.status}
                            onChange={(e) => updateMutation.mutate({ id: gap.id, status: e.target.value })}
                            className="w-36"
                          >
                            <option value="open">Open</option>
                            <option value="acknowledged">Acknowledged</option>
                            <option value="in_progress">In progress</option>
                            <option value="resolved">Resolved</option>
                            <option value="dismissed">Dismissed</option>
                          </Select>
                        </div>
                      )}
                    </div>

                    <p className="text-xs leading-relaxed text-[var(--ink-2)]">{gap.description}</p>

                    {gap.topic_keywords.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {gap.topic_keywords.map((kw) => (
                          <span key={kw} className="tag mono">
                            #{kw}
                          </span>
                        ))}
                      </div>
                    )}

                    {gap.related_questions.length > 0 && (
                      <div className="panel-flat p-3.5 text-xs space-y-1.5">
                        <div className="mono-label">Unanswered questions</div>
                        <ul className="list-disc pl-4 space-y-1 text-[var(--ink-2)]">
                          {gap.related_questions.map((q) => (
                            <li key={q}>{q}</li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <Notice tone="info">
                      <div>
                        <strong>Evidence summary:</strong> {gap.evidence_summary}
                      </div>
                      {gap.suggested_action && (
                        <div className="mt-1 font-medium text-[var(--ink)]">
                          Recommended action: {gap.suggested_action}
                        </div>
                      )}
                    </Notice>
                  </div>
                </Panel>
              );
            })}
          </div>
        </>
      )}

      <Modal
        open={Boolean(editingGap)}
        onClose={() => setEditingGap(null)}
        title="Update remediation action"
        description={editingGap?.title}
        footer={
          <>
            <Button variant="quiet" onClick={() => setEditingGap(null)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={updateMutation.isPending}
              onClick={() =>
                editingGap &&
                updateMutation.mutate({
                  id: editingGap.id,
                  status: editingGap.status,
                  suggested_action: actionDraft.trim(),
                })
              }
            >
              Save action
            </Button>
          </>
        }
      >
        <Field label="Suggested documentation action">
          <Textarea
            rows={3}
            value={actionDraft}
            onChange={(e) => setActionDraft(e.target.value)}
            placeholder="Describe what policy or documentation should be created or updated…"
          />
        </Field>
      </Modal>
    </div>
  );
};
