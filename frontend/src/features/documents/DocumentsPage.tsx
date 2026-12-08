import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { AnimatePresence, motion } from 'motion/react';
import {
  Archive,
  FileText,
  RefreshCw,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { DocumentSummary } from '../../types/api';
import {
  Button,
  ConfirmDialog,
  DataTable,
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
  Toolbar,
  formatBytes,
  useToast,
  type Column,
} from '../../components/ui';
import { EASE_OUT } from '../../components/motion';

export const DocumentsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { activeDepartmentId, user } = useAuthStore();
  const { showToast } = useToast();
  const [searchParams, setSearchParams] = useSearchParams();

  const [searchTerm, setSearchTerm] = useState(searchParams.get('search') || '');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [showUpload, setShowUpload] = useState(searchParams.get('upload') === '1');

  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [category, setCategory] = useState('Policy');
  const [visibility, setVisibility] = useState<'department' | 'organization' | 'restricted'>('department');
  const [departmentId, setDepartmentId] = useState(
    activeDepartmentId || user?.departments?.[0]?.department_id || '',
  );
  const [tags, setTags] = useState('');
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadStage, setUploadStage] = useState<'uploading' | 'indexing'>('uploading');
  const [confirmDelete, setConfirmDelete] = useState<DocumentSummary | null>(null);

  useEffect(() => {
    if (searchParams.get('upload') === '1') {
      setShowUpload(true);
      searchParams.delete('upload');
      setSearchParams(searchParams, { replace: true });
    }
  }, [searchParams, setSearchParams]);

  useEffect(() => {
    if (activeDepartmentId) {
      setDepartmentId(activeDepartmentId);
    }
  }, [activeDepartmentId]);

  const includeArchived = statusFilter === 'archived' && user?.role === 'super_admin';

  const { data: documents = [], isLoading, error } = useQuery({
    queryKey: ['documents', activeDepartmentId, categoryFilter, statusFilter, searchTerm],
    queryFn: () =>
      api.listDocuments({
        department_id: activeDepartmentId,
        category: categoryFilter || undefined,
        status: statusFilter || undefined,
        search: searchTerm || undefined,
        include_archived: includeArchived,
      }),
  });

  const { data: departments = [] } = useQuery({
    queryKey: ['departments'],
    queryFn: api.listDepartments,
  });

  const uploadMutation = useMutation({
    mutationFn: async () => {
      setUploadProgress(5);
      setUploadStage('uploading');
      const fd = new FormData();
      selectedFiles.forEach((f) => fd.append('files', f));
      if (title.trim() && selectedFiles.length === 1) fd.append('title', title.trim());
      if (description.trim()) fd.append('description', description.trim());
      fd.append('category', category);
      fd.append('visibility', visibility);
      if (departmentId) fd.append('department_id', departmentId);
      if (tags.trim()) fd.append('tags', tags);
      fd.append('process_sync', 'true');
      return api.uploadDocumentsWithProgress(fd, (pct, stage) => {
        setUploadProgress(pct);
        setUploadStage(stage);
      });
    },
    onSuccess: (created) => {
      setShowUpload(false);
      setSelectedFiles([]);
      setTitle('');
      setDescription('');
      setTags('');
      setUploadError(null);
      setUploadProgress(0);
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      queryClient.invalidateQueries({ queryKey: ['knowledge-graph'] });
      showToast(`Indexed ${created.length} document(s) successfully`, 'success');
    },
    onError: (err: Error) => {
      setUploadProgress(0);
      setUploadError(err.message);
    },
  });

  const reprocessMutation = useMutation({
    mutationFn: (id: string) => api.reprocessDocument(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      showToast('Document re-indexed', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const deleteMutation = useMutation({
    mutationFn: ({ id, archive }: { id: string; archive: boolean }) => api.deleteDocument(id, archive),
    onSuccess: (_, vars) => {
      setConfirmDelete(null);
      queryClient.invalidateQueries({ queryKey: ['documents'] });
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      showToast(vars.archive ? 'Document archived' : 'Document deleted', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const dropped = Array.from(e.dataTransfer.files);
    if (dropped.length > 0) setSelectedFiles(dropped);
  };

  const hasFilters = Boolean(searchTerm || categoryFilter || statusFilter);

  const columns: Column<DocumentSummary>[] = [
    {
      key: 'title',
      header: 'Document',
      render: (doc) => (
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <Link
              to={`/documents/${doc.id}`}
              onClick={(e) => e.stopPropagation()}
              className="truncate font-medium text-[var(--ink)] hover:text-[var(--accent-ink)]"
            >
              {doc.title}
            </Link>
            {doc.is_demo && <span className="badge badge-neutral">Demo</span>}
          </div>
          <div className="mt-0.5 text-[11px] text-[var(--ink-3)]">{doc.category}</div>
        </div>
      ),
    },
    {
      key: 'dept',
      header: 'Department',
      hideBelow: 'sm',
      render: (doc) => <span>{doc.department_name || 'Organization'}</span>,
    },
    {
      key: 'scope',
      header: 'Access scope',
      hideBelow: 'md',
      render: (doc) => <StatusBadge status={doc.visibility} />,
    },
    {
      key: 'version',
      header: 'Version',
      render: (doc) => <span className="mono">v{doc.current_version_number}</span>,
    },
    {
      key: 'chunks',
      header: 'Chunks',
      hideBelow: 'md',
      render: (doc) => <span className="mono">{doc.chunk_count}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (doc) => <StatusBadge status={doc.processing_status} />,
    },
    {
      key: 'actions',
      header: '',
      headerClassName: 'text-right',
      className: 'text-right',
      render: (doc) => (
        <div className="inline-flex items-center gap-0.5" onClick={(e) => e.stopPropagation()}>
          <IconButton
            label="Reprocess ingestion"
            size="sm"
            onClick={() => reprocessMutation.mutate(doc.id)}
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </IconButton>
          <IconButton
            label="Archive document"
            size="sm"
            onClick={() => deleteMutation.mutate({ id: doc.id, archive: true })}
          >
            <Archive className="h-3.5 w-3.5" />
          </IconButton>
          <IconButton
            label="Delete document"
            size="sm"
            onClick={() => setConfirmDelete(doc)}
            className="hover:text-[var(--danger)]"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </IconButton>
        </div>
      ),
    },
  ];

  const statusTabs = [
    { value: '', label: 'All' },
    { value: 'indexed', label: 'Indexed' },
    { value: 'pending', label: 'Pending' },
    { value: 'failed', label: 'Failed' },
    ...(user?.role === 'super_admin' ? [{ value: 'archived', label: 'Archived' }] : []),
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Workspace"
        title="Documents"
        description="Upload, classify, version, and manage organizational documents across permitted access scopes."
        actions={
          <Button
            variant={showUpload ? 'secondary' : 'primary'}
            onClick={() => setShowUpload((v) => !v)}
          >
            <Upload className="h-3.5 w-3.5" />
            {showUpload ? 'Close upload' : 'Upload document'}
          </Button>
        }
      />

      {/* Upload Drawer Panel */}
      <AnimatePresence initial={false}>
        {showUpload && (
          <motion.div
            initial={{ opacity: 0, y: -6 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -6 }}
            transition={{ duration: 0.16, ease: EASE_OUT }}
          >
            <Panel
              title="Upload documents"
              subtitle="Supports PDF (with OCR fallback), DOCX, MD (Markdown / OKF), TXT, CSV, and XLSX up to 25 MB"
            >
              <div className="space-y-4">
                {uploadError && <ErrorBanner message={uploadError} />}

                <div
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={onDrop}
                  className="rounded-lg border border-dashed border-[var(--line-strong)] bg-[var(--surface-2)]/50 p-6 text-center transition-colors hover:border-[var(--accent)]"
                >
                  <Upload className="mx-auto h-5 w-5 text-[var(--ink-2)]" />
                  <p className="mt-2 text-xs text-[var(--ink-2)]">
                    Drag and drop files here, or browse from your computer
                  </p>
                  <input
                    type="file"
                    multiple
                    accept=".pdf,.docx,.txt,.md,.markdown,.csv,.xlsx"
                    onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
                    className="mt-3 text-xs"
                  />
                  {selectedFiles.length > 0 && (
                    <div className="mt-3 flex flex-wrap justify-center gap-1.5">
                      {selectedFiles.map((f, idx) => (
                        <span
                          key={`${f.name}-${idx}`}
                          className="inline-flex items-center gap-1.5 rounded-md border border-[var(--line)] bg-[var(--surface-1)] px-2.5 py-1 text-xs text-[var(--ink)]"
                        >
                          <span>{f.name}</span>
                          <span className="mono text-[10px] text-[var(--ink-3)]">{formatBytes(f.size)}</span>
                          <button
                            type="button"
                            onClick={() => setSelectedFiles((cur) => cur.filter((_, i) => i !== idx))}
                            aria-label={`Remove ${f.name}`}
                            className="text-[var(--ink-3)] hover:text-[var(--danger)]"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                {uploadMutation.isPending && (
                  <div className="space-y-1.5">
                    <div className="flex justify-between text-[11px] text-[var(--ink-2)]">
                      <span>
                        {uploadStage === 'uploading'
                          ? 'Transferring file payload…'
                          : 'Extracting structure, generating embeddings & knowledge graph…'}
                      </span>
                      <span className="mono">{uploadProgress}%</span>
                    </div>
                    <div className="h-1.5 overflow-hidden rounded-full bg-[var(--surface-2)]">
                      <div
                        className="h-full rounded-full bg-[var(--accent)] transition-[width] duration-200"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                  </div>
                )}

                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <Field label="Title (optional for single file)">
                    <Input
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      placeholder="e.g., Remote Work Policy"
                    />
                  </Field>
                  <Field label="Category">
                    <Select value={category} onChange={(e) => setCategory(e.target.value)}>
                      <option value="Policy">Policy</option>
                      <option value="Procedure">Procedure</option>
                      <option value="Security">Security</option>
                      <option value="Report">Report</option>
                      <option value="Guidelines">Guidelines</option>
                      <option value="Compliance">Compliance</option>
                      <option value="Finance">Finance</option>
                      <option value="General">General</option>
                    </Select>
                  </Field>
                  <Field label="Department">
                    <Select value={departmentId} onChange={(e) => setDepartmentId(e.target.value)}>
                      <option value="">Select department</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Access scope">
                    <Select
                      value={visibility}
                      onChange={(e) =>
                        setVisibility(e.target.value as 'department' | 'organization' | 'restricted')
                      }
                    >
                      <option value="department">Department scope</option>
                      <option value="restricted">Restricted (explicit grants)</option>
                      {user?.role !== 'employee' && <option value="organization">Organization-wide</option>}
                    </Select>
                  </Field>
                </div>

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Description">
                    <Input
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="Brief scope summary…"
                    />
                  </Field>
                  <Field label="Tags">
                    <Input
                      value={tags}
                      onChange={(e) => setTags(e.target.value)}
                      placeholder="security, iso27001, policy"
                    />
                  </Field>
                </div>

                <div className="flex justify-end gap-2">
                  <Button variant="quiet" onClick={() => setShowUpload(false)}>
                    Cancel
                  </Button>
                  <Button
                    variant="primary"
                    disabled={selectedFiles.length === 0}
                    loading={uploadMutation.isPending}
                    onClick={() => uploadMutation.mutate()}
                  >
                    Start ingestion
                  </Button>
                </div>
              </div>
            </Panel>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Filter Toolbar & Library Table */}
      <Panel bodyClassName="p-0">
        <Toolbar className="justify-between">
          <div className="flex flex-1 flex-wrap items-center gap-2.5">
            <SearchInput
              value={searchTerm}
              onChange={setSearchTerm}
              placeholder="Filter by title or description…"
              className="min-w-[200px] flex-1 max-w-sm"
            />
            <Select
              aria-label="Category filter"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="w-40"
            >
              <option value="">All categories</option>
              <option value="Policy">Policy</option>
              <option value="Procedure">Procedure</option>
              <option value="Security">Security</option>
              <option value="Report">Report</option>
              <option value="Guidelines">Guidelines</option>
              <option value="Compliance">Compliance</option>
              <option value="Finance">Finance</option>
            </Select>
          </div>
          <Tabs value={statusFilter} onChange={setStatusFilter} tabs={statusTabs} />
        </Toolbar>

        {error && (
          <div className="p-4">
            <ErrorBanner message="Unable to load authorized documents." />
          </div>
        )}

        {isLoading ? (
          <div className="p-5">
            <LoadingState label="Loading authorized documents…" rows={4} />
          </div>
        ) : (
          <DataTable
            columns={columns}
            rows={documents}
            rowKey={(d) => d.id}
            onRowClick={(d) => navigate(`/documents/${d.id}`)}
            empty={
              <EmptyState
                icon={<FileText className="h-5 w-5" />}
                title="No matching documents"
                description="Upload a document or adjust your category and status filters."
                action={
                  hasFilters ? (
                    <Button
                      size="sm"
                      onClick={() => {
                        setSearchTerm('');
                        setCategoryFilter('');
                        setStatusFilter('');
                      }}
                    >
                      Clear filters
                    </Button>
                  ) : undefined
                }
              />
            }
          />
        )}
      </Panel>

      <ConfirmDialog
        open={Boolean(confirmDelete)}
        onClose={() => setConfirmDelete(null)}
        onConfirm={() => confirmDelete && deleteMutation.mutate({ id: confirmDelete.id, archive: false })}
        title="Delete document?"
        description={`Remove "${confirmDelete?.title}" from active retrieval and search indices?`}
        confirmLabel="Delete"
        destructive
        loading={deleteMutation.isPending}
      />
    </div>
  );
};
