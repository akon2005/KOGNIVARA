import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bot,
  CheckCircle2,
  Clock,
  Lock,
  Play,
  ShieldAlert,
  ShieldCheck,
  Terminal,
  Wrench,
  XCircle,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import {
  Badge,
  Button,
  Collapsible,
  EmptyState,
  ErrorBanner,
  LoadingState,
  Markdown,
  PageHeader,
  Panel,
  StatusBadge,
  Textarea,
  formatDateTime,
  useToast,
} from '../../components/ui';

const QUICK_TASKS = [
  'Summarize incident response SLA timelines and verify MFA controls across authorized policies.',
  'Investigate open organizational knowledge gaps and recommend coverage priorities.',
  'Compare key obligations between Employee Leave Policy and Information Security Policy.',
  'Propose OKF concept summarizing IT incident escalation procedures for human review.',
];

export const AgentWorkspacePage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId, user } = useAuthStore();
  const { showToast } = useToast();

  const [taskInput, setTaskInput] = useState('');
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [approvalNotes, setApprovalNotes] = useState<Record<string, string>>({});

  const isReviewer = user?.role === 'super_admin' || user?.role === 'department_admin';

  const { data: toolsData } = useQuery({
    queryKey: ['agent-tools'],
    queryFn: api.listAgentTools,
  });

  const { data: runs = [], isLoading: runsLoading, error: runsError } = useQuery({
    queryKey: ['agent-runs'],
    queryFn: api.listAgentRuns,
  });

  const { data: pendingApprovals = [] } = useQuery({
    queryKey: ['agent-approvals', 'pending'],
    queryFn: () => api.listAgentApprovals('pending'),
  });

  const activeRunId = useMemo(() => {
    if (selectedRunId && runs.some((r) => r.id === selectedRunId)) return selectedRunId;
    return runs[0]?.id || null;
  }, [runs, selectedRunId]);

  const { data: runDetail, isLoading: detailLoading } = useQuery({
    queryKey: ['agent-run-detail', activeRunId],
    queryFn: () => api.getAgentRun(activeRunId!),
    enabled: Boolean(activeRunId),
  });

  const refreshAgentQueries = () => {
    queryClient.invalidateQueries({ queryKey: ['agent-runs'] });
    queryClient.invalidateQueries({ queryKey: ['agent-run-detail'] });
    queryClient.invalidateQueries({ queryKey: ['agent-approvals'] });
    queryClient.invalidateQueries({ queryKey: ['okf-concepts'] });
  };

  const runMutation = useMutation({
    mutationFn: (taskText: string) =>
      api.createAgentRun({
        task: taskText.trim(),
        mode: 'bounded_agentic',
        department_id: activeDepartmentId,
      }),
    onSuccess: (created) => {
      setTaskInput('');
      setSelectedRunId(created.id);
      refreshAgentQueries();
      showToast(
        created.status === 'awaiting_approval'
          ? 'Agent paused at Human Approval gate'
          : 'Agent run completed cleanly',
        created.status === 'awaiting_approval' ? 'info' : 'success',
      );
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const cancelMutation = useMutation({
    mutationFn: (id: string) => api.cancelAgentRun(id),
    onSuccess: () => {
      refreshAgentQueries();
      showToast('Agent run cancelled', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const approveMutation = useMutation({
    mutationFn: (vars: { id: string; notes?: string }) =>
      api.approveAgentProposal(vars.id, vars.notes),
    onSuccess: () => {
      refreshAgentQueries();
      showToast('Proposal approved and executed safely', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const rejectMutation = useMutation({
    mutationFn: (vars: { id: string; notes?: string }) =>
      api.rejectAgentProposal(vars.id, vars.notes),
    onSuccess: () => {
      refreshAgentQueries();
      showToast('Proposal rejected — zero repository mutations applied', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Bounded Orchestration"
        title="AI Agent Workspace"
        description="Execute bounded tool-calling research, comparison, OKF drafting, and evidence tasks with strict RBAC and human approval gates."
      />

      {runsError && <ErrorBanner message="Unable to load AI agent runs." />}

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left: Task Runner, Pending Approvals & History */}
        <div className="space-y-5 lg:col-span-5">
          <Panel
            title="Start bounded agent task"
            subtitle="Read tools execute immediately within permissions; write proposals pause for human approval"
          >
            <div className="space-y-3 text-xs">
              <Textarea
                rows={3}
                value={taskInput}
                onChange={(e) => setTaskInput(e.target.value)}
                placeholder="Describe an organizational research, verification, gap analysis, or OKF authoring task…"
              />
              <div className="flex flex-wrap gap-1.5">
                {QUICK_TASKS.map((qt, i) => (
                  <button
                    key={i}
                    type="button"
                    onClick={() => setTaskInput(qt)}
                    className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 px-2.5 py-1 text-left text-[11px] text-[var(--ink-2)] hover:border-[var(--line-strong)] hover:text-[var(--ink)]"
                  >
                    {qt.slice(0, 56)}…
                  </button>
                ))}
              </div>
              <div className="flex justify-end">
                <Button
                  variant="primary"
                  disabled={!taskInput.trim()}
                  loading={runMutation.isPending}
                  onClick={() => runMutation.mutate(taskInput)}
                >
                  <Play className="h-3.5 w-3.5" />
                  Run Bounded Agent
                </Button>
              </div>
            </div>
          </Panel>

          {pendingApprovals.length > 0 && (
            <Panel
              title="Pending Human Approvals"
              subtitle={`${pendingApprovals.length} write proposal(s) awaiting decision`}
            >
              <div className="space-y-3 text-xs">
                {pendingApprovals.map((ap) => (
                  <div
                    key={ap.id}
                    className="rounded-md border border-[rgb(var(--warning-rgb)/0.4)] bg-[rgb(var(--warning-rgb)/0.07)] p-3 space-y-2"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-[var(--ink)]">{ap.title}</div>
                        <div className="mt-0.5 text-[var(--ink-2)]">{ap.summary}</div>
                      </div>
                      <Badge tone="warning">{ap.action_type}</Badge>
                    </div>
                    {isReviewer ? (
                      <div className="space-y-2 pt-1">
                        <input
                          type="text"
                          value={approvalNotes[ap.id] || ''}
                          onChange={(e) =>
                            setApprovalNotes((prev) => ({ ...prev, [ap.id]: e.target.value }))
                          }
                          placeholder="Optional review notes…"
                          className="field h-8 w-full px-2.5 text-xs"
                        />
                        <div className="flex gap-2">
                          <Button
                            size="sm"
                            variant="primary"
                            loading={approveMutation.isPending}
                            onClick={() =>
                              approveMutation.mutate({ id: ap.id, notes: approvalNotes[ap.id] })
                            }
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Approve & Execute
                          </Button>
                          <Button
                            size="sm"
                            variant="secondary"
                            loading={rejectMutation.isPending}
                            onClick={() =>
                              rejectMutation.mutate({ id: ap.id, notes: approvalNotes[ap.id] })
                            }
                          >
                            <XCircle className="h-3.5 w-3.5" /> Reject
                          </Button>
                        </div>
                      </div>
                    ) : (
                      <div className="inline-flex items-center gap-1.5 text-[11px] text-[var(--ink-3)]">
                        <Lock className="h-3 w-3" /> Administrator or Department Admin approval required.
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </Panel>
          )}

          <Panel title="Registered agent tools" subtitle={`${toolsData?.tools.length ?? 0} typed allowlisted tools`}>
            <Collapsible title="Inspect tool permissions & schemas">
              <div className="space-y-2 text-xs">
                {(toolsData?.tools || []).map((t) => (
                  <div key={t.name} className="rounded-md border border-[var(--line)] p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="mono font-semibold text-[var(--ink)]">{t.name}</span>
                      <div className="flex gap-1">
                        <Badge tone={t.access_mode === 'read' ? 'neutral' : 'info'}>{t.access_mode}</Badge>
                        {t.requires_approval && <Badge tone="warning">approval gate</Badge>}
                      </div>
                    </div>
                    <p className="mt-1 text-[11px] text-[var(--ink-2)]">{t.description}</p>
                  </div>
                ))}
              </div>
            </Collapsible>
          </Panel>

          <Panel title="Run history" subtitle={`${runs.length} recent agent execution(s)`}>
            {runsLoading ? (
              <LoadingState label="Loading agent runs…" rows={3} />
            ) : runs.length === 0 ? (
              <EmptyState
                icon={<Bot className="h-5 w-5" />}
                title="No agent runs yet"
                description="Run a task above to trace real tool execution, retrieval steps, and citations."
              />
            ) : (
              <div className="divide-y divide-[var(--line)] max-h-80 overflow-y-auto -mx-2">
                {runs.map((r) => {
                  const active = r.id === activeRunId;
                  return (
                    <button
                      key={r.id}
                      type="button"
                      onClick={() => setSelectedRunId(r.id)}
                      className={`w-full rounded-md px-3 py-2.5 text-left transition-colors ${
                        active ? 'bg-[var(--surface-2)]' : 'hover:bg-[var(--surface-2)]/50'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="line-clamp-2 text-xs font-medium text-[var(--ink)]">{r.task}</div>
                        <StatusBadge status={r.status} />
                      </div>
                      <div className="mt-1 flex items-center gap-3 text-[10.5px] text-[var(--ink-3)]">
                        <span>{r.step_count} steps</span>
                        <span>{r.tool_call_count} tool calls</span>
                        <span>{formatDateTime(r.created_at)}</span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </Panel>
        </div>

        {/* Right: Run Execution Timeline, Tool Calls, Evidence & Approvals */}
        <div className="lg:col-span-7">
          <Panel
            title={runDetail ? 'Agent execution trace' : 'Select or run an agent task'}
            subtitle={
              runDetail
                ? `Run ${runDetail.id.slice(0, 8)} · ${runDetail.step_count}/${runDetail.max_steps} steps · ${runDetail.tool_call_count}/${runDetail.max_tool_calls} tool calls`
                : 'Inspect step-by-step tool calls, verified evidence, and approval decisions'
            }
            actions={
              runDetail && (
                <div className="flex items-center gap-2">
                  <StatusBadge status={runDetail.status} />
                  {(runDetail.status === 'running' || runDetail.status === 'awaiting_approval') && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => cancelMutation.mutate(runDetail.id)}
                    >
                      Cancel run
                    </Button>
                  )}
                </div>
              )
            }
          >
            {detailLoading ? (
              <LoadingState label="Loading agent trace…" rows={5} />
            ) : !runDetail ? (
              <EmptyState
                icon={<Terminal className="h-5 w-5" />}
                title="No agent run selected"
                description="Choose a run from history or start a new bounded task on the left."
              />
            ) : (
              <div className="space-y-5 text-xs">
                {/* Inline Approval Card if this run has pending approval */}
                {runDetail.approvals.map((ap) => (
                  <div
                    key={ap.id}
                    className="rounded-lg border border-[var(--line-strong)] bg-[var(--surface-2)]/60 p-3.5 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1.5 font-semibold text-[var(--ink)]">
                        {ap.status === 'pending' ? (
                          <ShieldAlert className="h-4 w-4 text-[var(--warning)]" />
                        ) : (
                          <ShieldCheck className="h-4 w-4 text-[var(--success)]" />
                        )}
                        {ap.title}
                      </span>
                      <StatusBadge status={ap.status} />
                    </div>
                    <p className="text-[var(--ink-2)]">{ap.summary}</p>
                    {ap.status === 'pending' && isReviewer && (
                      <div className="flex flex-wrap items-center gap-2 pt-1">
                        <Button
                          size="sm"
                          variant="primary"
                          loading={approveMutation.isPending}
                          onClick={() => approveMutation.mutate({ id: ap.id, notes: 'Approved in run detail' })}
                        >
                          Approve & Execute
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          loading={rejectMutation.isPending}
                          onClick={() => rejectMutation.mutate({ id: ap.id, notes: 'Rejected in run detail' })}
                        >
                          Reject
                        </Button>
                      </div>
                    )}
                  </div>
                ))}

                {/* Step Timeline */}
                <div className="space-y-2">
                  <div className="mono-label">Execution steps</div>
                  <div className="space-y-2">
                    {runDetail.steps.map((st) => (
                      <div
                        key={st.id}
                        className="flex items-start justify-between gap-3 rounded-md border border-[var(--line)] bg-[var(--surface-1)] p-3"
                      >
                        <div className="min-w-0">
                          <div className="flex items-center gap-2">
                            <span className="mono rounded bg-[var(--surface-2)] px-1.5 py-0.5 text-[10.5px] font-semibold">
                              #{st.step_index} {st.phase}
                            </span>
                            <span className="font-semibold text-[var(--ink)]">{st.title}</span>
                          </div>
                          {st.thought_summary && (
                            <p className="mt-1 text-[11px] text-[var(--ink-2)]">{st.thought_summary}</p>
                          )}
                        </div>
                        <div className="flex shrink-0 items-center gap-2">
                          {st.latency_ms !== null && st.latency_ms !== undefined && (
                            <span className="mono inline-flex items-center gap-1 text-[10.5px] text-[var(--ink-3)]">
                              <Clock className="h-3 w-3" /> {st.latency_ms} ms
                            </span>
                          )}
                          <StatusBadge status={st.status} />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Tool Calls */}
                <div className="space-y-2">
                  <div className="mono-label">Executed tool calls ({runDetail.tool_calls.length})</div>
                  <div className="space-y-2">
                    {runDetail.tool_calls.map((tc) => (
                      <div key={tc.id} className="rounded-md border border-[var(--line)] p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="inline-flex items-center gap-1.5 mono font-semibold text-[var(--ink)]">
                            <Wrench className="h-3.5 w-3.5 text-[var(--ink-2)]" /> {tc.tool_name}
                          </span>
                          <div className="flex items-center gap-2">
                            <Badge tone={tc.access_mode === 'read' ? 'neutral' : 'info'}>{tc.access_mode}</Badge>
                            {tc.duration_ms !== null && tc.duration_ms !== undefined && (
                              <span className="mono text-[10.5px] text-[var(--ink-3)]">{tc.duration_ms} ms</span>
                            )}
                            <StatusBadge status={tc.status} />
                          </div>
                        </div>
                        <div className="mono rounded bg-[var(--surface-2)]/70 p-2 text-[10.5px] text-[var(--ink-2)] overflow-x-auto">
                          Args: {JSON.stringify(tc.arguments)}
                        </div>
                        {tc.error_message ? (
                          <div className="text-[11px] text-[var(--danger)]">{tc.error_message}</div>
                        ) : (
                          <div className="mono text-[10.5px] text-[var(--ink-3)] overflow-x-auto">
                            Summary: {JSON.stringify(tc.result_summary)}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                {/* Grounded Answer */}
                {runDetail.final_answer && (
                  <div className="space-y-2 border-t border-[var(--line)] pt-4">
                    <div className="flex items-center justify-between">
                      <span className="mono-label">Synthesized grounded output</span>
                      {runDetail.evidence_status && <StatusBadge status={runDetail.evidence_status} />}
                    </div>
                    <div className="rounded-lg border border-[var(--line)] bg-[var(--surface-1)] p-4">
                      <Markdown content={runDetail.final_answer} />
                    </div>
                  </div>
                )}

                {/* Persisted Event Stream Log */}
                {runDetail.events.length > 0 && (
                  <Collapsible title={`Persisted SSE Event Log (${runDetail.events.length} events)`}>
                    <div className="space-y-1 max-h-56 overflow-y-auto font-mono text-[10.5px]">
                      {runDetail.events.map((ev) => (
                        <div key={ev.id} className="flex gap-2 border-b border-[var(--line)]/50 py-1">
                          <span className="text-[var(--ink-3)]">#{ev.sequence_no}</span>
                          <span className="font-semibold text-[var(--accent)]">{ev.event_type}</span>
                          <span className="truncate text-[var(--ink-2)]">{JSON.stringify(ev.payload)}</span>
                        </div>
                      ))}
                    </div>
                  </Collapsible>
                )}
              </div>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
};
