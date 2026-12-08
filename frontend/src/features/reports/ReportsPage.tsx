import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Download, FileSpreadsheet, Plus } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import {
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  LoadingState,
  Markdown,
  Notice,
  PageHeader,
  Panel,
  Select,
  formatDate,
  useToast,
} from '../../components/ui';

export const ReportsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId } = useAuthStore();
  const { showToast } = useToast();

  const [title, setTitle] = useState('');
  const [focusTopic, setFocusTopic] = useState('');
  const [reportType, setReportType] = useState('policy_analysis');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  const { data: reports = [], isLoading, error } = useQuery({
    queryKey: ['reports'],
    queryFn: api.listReports,
  });

  const generateMutation = useMutation({
    mutationFn: () =>
      api.generateReport({
        report_type: reportType,
        title: title.trim(),
        focus_topic: focusTopic.trim(),
        department_id: activeDepartmentId,
      }),
    onSuccess: (created) => {
      setTitle('');
      setFocusTopic('');
      setSelectedId(created.id);
      queryClient.invalidateQueries({ queryKey: ['reports'] });
      showToast('Report generated and archived', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const handleDownload = async (id: string, reportTitle: string) => {
    setDownloadingId(id);
    try {
      await api.downloadReportPdf(id, reportTitle);
      showToast('PDF downloaded', 'success');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'PDF download failed', 'error');
    } finally {
      setDownloadingId(null);
    }
  };

  const activeReport = reports.find((r) => r.id === selectedId) || reports[0];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Intelligence"
        title="Reports"
        description="Generate structured decision-support reports synthesized strictly from authorized documents, with PDF export."
      />

      <Panel title="Generate report" subtitle="Synthesized reports cite authorized evidence and require human review">
        <div className="space-y-3.5">
          <div className="grid gap-3 md:grid-cols-3">
            <Field label="Report type">
              <Select value={reportType} onChange={(e) => setReportType(e.target.value)}>
                <option value="policy_analysis">Policy Analysis</option>
                <option value="department_summary">Department Knowledge Summary</option>
                <option value="risk_summary">Risk Summary</option>
                <option value="project_summary">Project Documentation Summary</option>
                <option value="multi_document_research">Multi-Document Research Report</option>
                <option value="knowledge_gap_report">Knowledge Gap Report</option>
                <option value="procedure_review">Organizational Procedure Review</option>
              </Select>
            </Field>
            <Field label="Title" className="md:col-span-2">
              <Input
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Q4 Incident Escalation & Security Readiness Review"
              />
            </Field>
          </div>

          <div className="flex flex-wrap items-end gap-3">
            <Field label="Focus topic or analytical question" className="flex-1 min-w-[240px]">
              <Input
                value={focusTopic}
                onChange={(e) => setFocusTopic(e.target.value)}
                placeholder="e.g., Incident escalation SLAs, MFA requirements, and operational risks"
              />
            </Field>
            <Button
              variant="primary"
              disabled={!title.trim() || !focusTopic.trim()}
              loading={generateMutation.isPending}
              onClick={() => generateMutation.mutate()}
            >
              <Plus className="h-3.5 w-3.5" />
              Generate report
            </Button>
          </div>

          {generateMutation.isError && (
            <ErrorBanner message={(generateMutation.error as Error).message} />
          )}
        </div>
      </Panel>

      {error && <ErrorBanner message="Failed to load generated reports." />}

      <div className="grid gap-5 lg:grid-cols-12">
        <Panel
          title={`Generated reports (${reports.length})`}
          className="lg:col-span-4"
          bodyClassName="p-2 space-y-1"
        >
          {isLoading ? (
            <LoadingState label="Loading reports…" rows={3} />
          ) : reports.length === 0 ? (
            <EmptyState
              icon={<FileSpreadsheet className="h-5 w-5" />}
              title="No reports yet"
              description="Generate a structured report above."
            />
          ) : (
            reports.map((r) => {
              const active = activeReport?.id === r.id;
              return (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => setSelectedId(r.id)}
                  className={`w-full rounded-md border px-3 py-2.5 text-left text-xs transition-colors ${
                    active
                      ? 'border-[var(--line-strong)] bg-[var(--surface-2)] font-medium text-[var(--ink)]'
                      : 'border-transparent text-[var(--ink-2)] hover:bg-[var(--surface-2)]/60'
                  }`}
                >
                  <div className="truncate font-medium">{r.title}</div>
                  <div className="mt-0.5 text-[11px] capitalize text-[var(--ink-3)]">
                    {r.report_type.replace(/_/g, ' ')} · {formatDate(r.created_at)}
                  </div>
                </button>
              );
            })
          )}
        </Panel>

        <Panel
          className="lg:col-span-8"
          title={activeReport?.title || 'Report reader'}
          subtitle={
            activeReport
              ? `${activeReport.report_type.replace(/_/g, ' ')} · ${activeReport.department_name || 'Organization-wide'} · Human review required`
              : 'Select or generate a report'
          }
          actions={
            activeReport?.has_pdf && (
              <Button
                size="sm"
                loading={downloadingId === activeReport.id}
                onClick={() => handleDownload(activeReport.id, activeReport.title)}
              >
                <Download className="h-3.5 w-3.5" />
                Export PDF
              </Button>
            )
          }
        >
          {!activeReport ? (
            <EmptyState
              icon={<FileSpreadsheet className="h-5 w-5" />}
              title="No report selected"
              description="Generate a report or pick an existing one from the list to inspect findings and export PDF."
            />
          ) : (
            <div className="space-y-5">
              <div className="space-y-2">
                <div className="mono-label">Executive summary</div>
                <Markdown content={activeReport.executive_summary} />
              </div>

              <div className="space-y-2 border-t border-[var(--line)] pt-4">
                <div className="mono-label">Key findings ({activeReport.findings.length})</div>
                <div className="space-y-2.5">
                  {activeReport.findings.map((f, idx) => (
                    <div key={idx} className="panel-flat p-3.5 text-xs space-y-1">
                      <div className="font-semibold text-[var(--ink)]">{f.heading}</div>
                      <p className="leading-relaxed text-[var(--ink-2)]">{f.summary}</p>
                    </div>
                  ))}
                </div>
              </div>

              {activeReport.suggested_next_steps.length > 0 && (
                <div className="space-y-2 border-t border-[var(--line)] pt-4 text-xs">
                  <div className="mono-label">Recommended next steps (human review)</div>
                  <ul className="list-disc pl-4 space-y-1 text-[var(--ink-2)]">
                    {activeReport.suggested_next_steps.map((step, i) => (
                      <li key={i}>{step}</li>
                    ))}
                  </ul>
                </div>
              )}

              <Notice tone="warning">
                <strong>Scope & limitations:</strong> {activeReport.limitations}
              </Notice>
            </div>
          )}
        </Panel>
      </div>
    </div>
  );
};
