import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Activity } from 'lucide-react';
import { api } from '../../services/api';
import type { AuditLogItem } from '../../types/api';
import {
  DataTable,
  Drawer,
  EmptyState,
  ErrorBanner,
  LoadingState,
  PageHeader,
  Panel,
  SearchInput,
  Select,
  StatusBadge,
  Toolbar,
  formatDateTime,
  type Column,
} from '../../components/ui';

export const AuditLogsPage: React.FC = () => {
  const [actionFilter, setActionFilter] = useState('');
  const [outcomeFilter, setOutcomeFilter] = useState('');
  const [selectedLog, setSelectedLog] = useState<AuditLogItem | null>(null);

  const { data: logs = [], isLoading, error } = useQuery({
    queryKey: ['audit-logs', actionFilter],
    queryFn: () => api.listAuditLogs(actionFilter || undefined),
  });

  const filteredLogs = useMemo(() => {
    if (!outcomeFilter) return logs;
    return logs.filter((l) => l.outcome === outcomeFilter);
  }, [logs, outcomeFilter]);

  const columns: Column<AuditLogItem>[] = [
    {
      key: 'time',
      header: 'Timestamp',
      render: (l) => <span className="mono text-[11px] text-[var(--ink-3)]">{formatDateTime(l.created_at)}</span>,
    },
    {
      key: 'actor',
      header: 'Actor',
      render: (l) => <span className="font-medium text-[var(--ink)]">{l.actor_email || 'System'}</span>,
    },
    {
      key: 'action',
      header: 'Action',
      render: (l) => <span className="tag mono">{l.action}</span>,
    },
    {
      key: 'resource',
      header: 'Resource',
      hideBelow: 'sm',
      render: (l) => <span>{l.resource_type}</span>,
    },
    {
      key: 'outcome',
      header: 'Outcome',
      render: (l) => (
        <StatusBadge
          status={l.outcome === 'success' ? 'verified' : 'failed'}
          label={l.outcome}
        />
      ),
    },
    {
      key: 'meta',
      header: 'Metadata',
      hideBelow: 'lg',
      render: (l) => (
        <span className="mono block max-w-xs truncate text-[11px] text-[var(--ink-3)]">
          {JSON.stringify(l.metadata_json)}
        </span>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Management"
        title="Activity & Audit Log"
        description="Immutable log of authentication, document governance, permissions, and configuration events."
      />

      {error && <ErrorBanner message="Unable to load audit logs." />}

      <Panel bodyClassName="p-0">
        <Toolbar>
          <SearchInput
            value={actionFilter}
            onChange={setActionFilter}
            placeholder="Filter by action (e.g., auth.login, document.)…"
            className="min-w-[220px] flex-1 max-w-sm"
          />
          <Select
            aria-label="Filter by outcome"
            value={outcomeFilter}
            onChange={(e) => setOutcomeFilter(e.target.value)}
            className="w-36"
          >
            <option value="">All outcomes</option>
            <option value="success">Success</option>
            <option value="denied">Denied</option>
            <option value="failure">Failure</option>
          </Select>
        </Toolbar>
        {isLoading ? (
          <div className="p-5">
            <LoadingState label="Loading audit records…" rows={4} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={filteredLogs}
            rowKey={(l) => l.id}
            onRowClick={(l) => setSelectedLog(l)}
            empty={
              <EmptyState
                icon={<Activity className="h-5 w-5" />}
                title="No matching audit events"
                description="No system events matched your current filters."
              />
            }
          />
        )}
      </Panel>

      <Drawer
        open={Boolean(selectedLog)}
        onClose={() => setSelectedLog(null)}
        title={selectedLog?.action || 'Event details'}
        subtitle={selectedLog ? formatDateTime(selectedLog.created_at) : undefined}
        width="max-w-md"
      >
        {selectedLog && (
          <div className="space-y-4 text-xs">
            <div className="panel-flat space-y-2 p-3.5">
              <div className="flex justify-between">
                <span className="text-[var(--ink-3)]">Actor</span>
                <span className="font-medium text-[var(--ink)]">{selectedLog.actor_email || 'System'}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-3)]">Resource</span>
                <span className="text-[var(--ink)]">{selectedLog.resource_type}</span>
              </div>
              {selectedLog.resource_id && (
                <div className="flex justify-between gap-3">
                  <span className="text-[var(--ink-3)]">Resource ID</span>
                  <span className="mono truncate text-[var(--ink)]">{selectedLog.resource_id}</span>
                </div>
              )}
              <div className="flex justify-between">
                <span className="text-[var(--ink-3)]">Outcome</span>
                <StatusBadge
                  status={selectedLog.outcome === 'success' ? 'verified' : 'failed'}
                  label={selectedLog.outcome}
                />
              </div>
              {selectedLog.ip_address && (
                <div className="flex justify-between">
                  <span className="text-[var(--ink-3)]">IP address</span>
                  <span className="mono text-[var(--ink)]">{selectedLog.ip_address}</span>
                </div>
              )}
            </div>

            <div className="space-y-1.5">
              <div className="mono-label">Event metadata</div>
              <pre className="overflow-x-auto rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 p-3 text-[11px] leading-relaxed text-[var(--ink-2)]">
                {JSON.stringify(selectedLog.metadata_json, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
};
