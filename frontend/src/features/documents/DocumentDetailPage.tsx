import React, { useEffect, useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, BookOpen, Download, FileDiff, Plus, RefreshCw, Shield, Trash2, Upload } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { DocumentPermissionEntry } from '../../types/api';
import {
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  IconButton,
  Input,
  LoadingState,
  PageHeader,
  Panel,
  SearchInput,
  Select,
  StatusBadge,
  Tabs,
  formatBytes,
  formatDateTime,
  useToast,
} from '../../components/ui';

export const DocumentDetailPage: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuthStore();
  const queryClient = useQueryClient();
  const { showToast } = useToast();

  const [selectedVersion, setSelectedVersion] = useState<number | undefined>(undefined);
  const [newVerFile, setNewVerFile] = useState<File | null>(null);
  const [changeSummary, setChangeSummary] = useState('');
  const [visibility, setVisibility] = useState<'organization' | 'department' | 'restricted'>('department');
  const [grants, setGrants] = useState<DocumentPermissionEntry[]>([]);
  const [grantDeptId, setGrantDeptId] = useState('');
  const [grantAccess, setGrantAccess] = useState<'read' | 'write' | 'admin'>('read');
  const [previewTab, setPreviewTab] = useState('text');
  const [chunkSearch, setChunkSearch] = useState('');

  const { data: doc, isLoading, error } = useQuery({
    queryKey: ['document', id],
    queryFn: () => api.getDocument(id!),
    enabled: Boolean(id),
  });

  const { data: departments = [] } = useQuery({
    queryKey: ['departments'],
    queryFn: api.listDepartments,
  });

  const { data: preview } = useQuery({
    queryKey: ['document-preview', id, selectedVersion],
    queryFn: () => api.getDocumentPreview(id!, selectedVersion),
    enabled: Boolean(id),
  });

  useEffect(() => {
    if (doc) {
      setVisibility(doc.visibility);
      setGrants(doc.permissions || []);
    }
  }, [doc]);

  const canManage = Boolean(
    doc &&
      user &&
      (user.role === 'super_admin' ||
        user.role === 'department_admin' ||
        doc.uploaded_by === user.id),
  );

  const filteredChunks = useMemo(() => {
    const all = preview?.chunks || [];
    const q = chunkSearch.trim().toLowerCase();
    if (!q) return all;
    return all.filter(
      (c) =>
        c.content.toLowerCase().includes(q) ||
        (c.section_heading || '').toLowerCase().includes(q),
    );
  }, [preview?.chunks, chunkSearch]);

  const extractOkfMutation = useMutation({
    mutationFn: () => api.extractOkfFromDocument({ document_id: id!, max_concepts: 4 }),
    onSuccess: (concepts) => {
      queryClient.invalidateQueries({ queryKey: ['okf-concepts'] });
      showToast(`Extracted ${concepts.length} OKF concept candidate(s) into Knowledge Studio`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const uploadVerMutation = useMutation({
    mutationFn: async () => {
      if (!newVerFile || !id) return;
      const fd = new FormData();
      fd.append('files', newVerFile);
      fd.append('document_id', id);
      if (changeSummary.trim()) fd.append('change_summary', changeSummary.trim());
      fd.append('process_sync', 'true');
      return api.uploadDocuments(fd);
    },
    onSuccess: () => {
      setNewVerFile(null);
      setChangeSummary('');
      queryClient.invalidateQueries({ queryKey: ['document', id] });
      queryClient.invalidateQueries({ queryKey: ['document-preview', id] });
      showToast('New document version indexed', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const permMutation = useMutation({
    mutationFn: (nextGrants: DocumentPermissionEntry[]) =>
      api.updateDocumentPermissions(id!, {
        visibility,
        permissions: nextGrants,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['document', id] });
      showToast('Access policy updated', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const reprocessMutation = useMutation({
    mutationFn: () => api.reprocessDocument(id!),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['document', id] });
      queryClient.invalidateQueries({ queryKey: ['document-preview', id] });
      showToast('Document reprocessed', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  if (isLoading) return <LoadingState label="Loading document…" rows={4} />;
  if (error || !doc) {
    return (
      <ErrorBanner message="Document not found or you do not have permission to view it." />
    );
  }

  const addDepartmentGrant = () => {
    if (!grantDeptId) return;
    if (grants.some((g) => g.department_id === grantDeptId)) return;
    setGrants([...grants, { department_id: grantDeptId, access_level: grantAccess }]);
    setGrantDeptId('');
  };

  return (
    <div className="space-y-5">
      <div>
        <Link
          to="/documents"
          className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--accent-ink)] hover:underline"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Documents
        </Link>
      </div>

      <PageHeader
        eyebrow={`${doc.department_name || 'Organization-Wide'} · ${doc.category}`}
        title={doc.title}
        description={
          <span className="flex flex-wrap items-center gap-2 pt-0.5">
            <StatusBadge status={doc.processing_status} />
            <StatusBadge status={doc.visibility} />
            <span className="mono text-[11px] text-[var(--ink-3)]">
              v{doc.current_version_number} · {doc.chunk_count} indexed chunks
            </span>
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              onClick={() =>
                api.downloadDocument(
                  doc.id,
                  doc.versions[0]?.original_filename || `${doc.title}.pdf`,
                  selectedVersion,
                )
              }
            >
              <Download className="h-3.5 w-3.5" />
              Download
            </Button>
            <Button
              variant="secondary"
              loading={extractOkfMutation.isPending}
              onClick={() => extractOkfMutation.mutate()}
            >
              <BookOpen className="h-3.5 w-3.5" />
              Extract OKF
            </Button>
            <Link to={`/compare?source=${doc.id}`} className="btn">
              <FileDiff className="h-3.5 w-3.5" />
              Compare
            </Link>
            {canManage && (
              <Button
                loading={reprocessMutation.isPending}
                onClick={() => reprocessMutation.mutate()}
              >
                <RefreshCw className="h-3.5 w-3.5" />
                Reprocess
              </Button>
            )}
          </div>
        }
      />

      <div className="grid gap-5 lg:grid-cols-12">
        {/* Left Metadata, Permissions & Version Timeline */}
        <div className="space-y-5 lg:col-span-4">
          <Panel title="Ingestion telemetry">
            <div className="space-y-2 text-xs">
              <div className="flex justify-between">
                <span className="text-[var(--ink-3)]">Status</span>
                <StatusBadge status={doc.processing_status} />
              </div>
              <div className="flex justify-between">
                <span className="text-[var(--ink-3)]">Indexed chunks</span>
                <span className="mono font-medium text-[var(--ink)]">{doc.chunk_count}</span>
              </div>
              {doc.latest_job && (
                <>
                  <div className="flex justify-between">
                    <span className="text-[var(--ink-3)]">Processing duration</span>
                    <span className="mono text-[var(--ink)]">{doc.latest_job.duration_ms ?? 0} ms</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--ink-3)]">Attempts</span>
                    <span className="mono text-[var(--ink)]">{doc.latest_job.attempt_count}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[var(--ink-3)]">OCR used</span>
                    <span className="text-[var(--ink)]">{doc.latest_job.ocr_used ? 'Yes (RapidOCR)' : 'No'}</span>
                  </div>
                  {doc.latest_job.stage && (
                    <div className="flex justify-between">
                      <span className="text-[var(--ink-3)]">Pipeline stage</span>
                      <span className="mono text-[var(--ink)]">{doc.latest_job.stage}</span>
                    </div>
                  )}
                </>
              )}
            </div>
          </Panel>

          <Panel
            title={
              <span className="flex items-center gap-2">
                <Shield className="h-3.5 w-3.5 text-[var(--ink-2)]" /> Access governance
              </span>
            }
          >
            <div className="space-y-3 text-xs">
              <Field label="Visibility scope">
                <Select
                  disabled={!canManage}
                  value={visibility}
                  onChange={(e) => setVisibility(e.target.value as 'organization' | 'department' | 'restricted')}
                >
                  <option value="organization">Organization-wide</option>
                  <option value="department">Department only</option>
                  <option value="restricted">Restricted (explicit grants)</option>
                </Select>
              </Field>

              <div className="space-y-1.5 border-t border-[var(--line)] pt-2.5">
                <div className="mono-label">Explicit grants</div>
                {grants.length === 0 ? (
                  <p className="text-[11px] text-[var(--ink-3)]">No explicit department grants configured.</p>
                ) : (
                  grants.map((g, idx) => {
                    const dName =
                      departments.find((d) => d.id === g.department_id)?.name ||
                      g.department_id ||
                      g.user_id ||
                      'Grant';
                    return (
                      <div
                        key={idx}
                        className="flex items-center justify-between rounded border border-[var(--line)] bg-[var(--surface-2)]/60 px-2.5 py-1.5"
                      >
                        <span className="truncate text-[var(--ink)]">
                          {dName} ({g.access_level})
                        </span>
                        {canManage && (
                          <IconButton
                            label="Remove grant"
                            size="sm"
                            onClick={() => setGrants((cur) => cur.filter((_, i) => i !== idx))}
                          >
                            <Trash2 className="h-3 w-3" />
                          </IconButton>
                        )}
                      </div>
                    );
                  })
                )}
                {canManage && (
                  <div className="flex gap-1.5 pt-1">
                    <Select
                      value={grantDeptId}
                      onChange={(e) => setGrantDeptId(e.target.value)}
                      className="flex-1"
                    >
                      <option value="">Add department…</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.code}
                        </option>
                      ))}
                    </Select>
                    <Select
                      value={grantAccess}
                      onChange={(e) => setGrantAccess(e.target.value as 'read' | 'write' | 'admin')}
                      className="w-24"
                    >
                      <option value="read">read</option>
                      <option value="write">write</option>
                      <option value="admin">admin</option>
                    </Select>
                    <IconButton label="Add grant" onClick={addDepartmentGrant}>
                      <Plus className="h-3.5 w-3.5" />
                    </IconButton>
                  </div>
                )}
              </div>

              {canManage ? (
                <Button
                  variant="primary"
                  className="w-full"
                  loading={permMutation.isPending}
                  onClick={() => permMutation.mutate(grants)}
                >
                  Save access policy
                </Button>
              ) : (
                <p className="text-[11px] text-[var(--ink-3)]">
                  Read-only access. Contact your department or organization administrator to modify permissions.
                </p>
              )}
            </div>
          </Panel>

          <Panel title="Version history">
            <div className="space-y-3 text-xs">
              <div className="space-y-2">
                {doc.versions.map((v) => {
                  const active = (selectedVersion || doc.current_version_number) === v.version_number;
                  return (
                    <button
                      key={v.id}
                      type="button"
                      onClick={() => setSelectedVersion(v.version_number)}
                      className={`w-full rounded-md border p-2.5 text-left transition-colors ${
                        active
                          ? 'border-[var(--accent)] bg-[rgb(var(--accent-rgb)/0.07)]'
                          : 'border-[var(--line)] hover:bg-[var(--surface-2)]'
                      }`}
                    >
                      <div className="flex items-center justify-between font-medium text-[var(--ink)]">
                        <span>
                          Version {v.version_number} · {v.file_type.toUpperCase()}
                        </span>
                        <span className="mono text-[10.5px] text-[var(--ink-3)]">
                          {formatBytes(v.file_size_bytes)}
                        </span>
                      </div>
                      <div className="mt-0.5 truncate text-[11px] text-[var(--ink-3)]">
                        {v.original_filename} · {formatDateTime(v.created_at)}
                      </div>
                      {v.change_summary && (
                        <div className="mt-1 text-[11px] text-[var(--ink-2)]">{v.change_summary}</div>
                      )}
                    </button>
                  );
                })}
              </div>

              {canManage && (
                <div className="space-y-2 border-t border-[var(--line)] pt-3">
                  <div className="font-medium text-[var(--ink)]">Upload new version</div>
                  <input
                    type="file"
                    accept=".pdf,.docx,.txt,.csv,.xlsx"
                    onChange={(e) => setNewVerFile(e.target.files?.[0] || null)}
                    className="w-full text-[11px]"
                  />
                  <Input
                    value={changeSummary}
                    onChange={(e) => setChangeSummary(e.target.value)}
                    placeholder="Change summary…"
                  />
                  <Button
                    variant="primary"
                    className="w-full"
                    disabled={!newVerFile}
                    loading={uploadVerMutation.isPending}
                    onClick={() => uploadVerMutation.mutate()}
                  >
                    <Upload className="h-3.5 w-3.5" />
                    Upload version
                  </Button>
                </div>
              )}
            </div>
          </Panel>
        </div>

        {/* Right Extracted Preview & Chunks */}
        <div className="lg:col-span-8">
          <Panel
            title={`Content inspector (v${preview?.version_number || doc.current_version_number})`}
            subtitle={preview?.page_count ? `${preview.page_count} page(s)` : undefined}
            actions={
              <Tabs
                value={previewTab}
                onChange={setPreviewTab}
                tabs={[
                  { value: 'text', label: 'Extracted text' },
                  { value: 'chunks', label: 'Chunks', count: preview?.chunks.length || 0 },
                ]}
              />
            }
          >
            {previewTab === 'text' ? (
              <pre className="max-h-[72vh] overflow-y-auto whitespace-pre-wrap rounded-md border border-[var(--line)] bg-[var(--surface-2)]/60 p-4 text-xs leading-relaxed text-[var(--ink-2)]">
                {preview?.extracted_text || 'No extracted preview available.'}
              </pre>
            ) : !preview?.chunks.length ? (
              <EmptyState title="No chunks indexed" description="Reprocess this document to index chunks." />
            ) : (
              <div className="space-y-3">
                <SearchInput
                  value={chunkSearch}
                  onChange={setChunkSearch}
                  placeholder="Filter chunks by keyword or section heading…"
                />
                <div className="max-h-[65vh] space-y-2.5 overflow-y-auto pr-1">
                  {filteredChunks.map((c) => (
                    <div
                      key={c.id}
                      className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/40 p-3.5 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between font-medium text-[var(--ink)]">
                        <span>
                          Chunk #{c.chunk_index + 1} · {c.section_heading || 'Section'}
                        </span>
                        {c.page_number && (
                          <span className="mono text-[10.5px] text-[var(--ink-3)]">Page {c.page_number}</span>
                        )}
                      </div>
                      <p className="whitespace-pre-wrap leading-relaxed text-[var(--ink-2)]">{c.content}</p>
                    </div>
                  ))}
                  {filteredChunks.length === 0 && (
                    <div className="py-8 text-center text-xs text-[var(--ink-3)]">
                      No chunks match &ldquo;{chunkSearch}&rdquo;.
                    </div>
                  )}
                </div>
              </div>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
};
