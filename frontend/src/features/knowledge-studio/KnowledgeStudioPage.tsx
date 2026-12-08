import React, { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  BookOpen,
  CheckCircle2,
  Code2,
  Download,
  ExternalLink,
  FileCode2,
  FolderKanban,
  History,
  Layers,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { OKFBundle, OKFConceptSummary, OKFImportPreview, OKFValidateResult } from '../../types/api';
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Field,
  Input,
  LoadingState,
  Markdown,
  Modal,
  PageHeader,
  Panel,
  SearchInput,
  Select,
  StatusBadge,
  Tabs,
  Textarea,
  formatDateTime,
  useToast,
} from '../../components/ui';

export const KnowledgeStudioPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId, user } = useAuthStore();
  const { showToast } = useToast();

  const [activeTab, setActiveTab] = useState('concepts');
  const [selectedBundleId, setSelectedBundleId] = useState<string>('');
  const [typeFilter, setTypeFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [tierFilter, setTierFilter] = useState('');
  const [staleOnly, setStaleOnly] = useState(false);
  const [search, setSearch] = useState('');
  const [selectedConceptId, setSelectedConceptId] = useState<string | null>(null);

  // Concept Editor Modal
  const [editorOpen, setEditorOpen] = useState(false);
  const [editingPkId, setEditingPkId] = useState<string | null>(null);
  const [editorMode, setEditorMode] = useState<'form' | 'yaml'>('form');
  const [cPath, setCPath] = useState('policies/new-standard');
  const [cType, setCType] = useState('policy');
  const [cTitle, setCTitle] = useState('');
  const [cDesc, setCDesc] = useState('');
  const [cTags, setCTags] = useState('');
  const [cStatus, setCStatus] = useState<'draft' | 'stable' | 'deprecated' | 'archived'>('draft');
  const [cVisibility, setCVisibility] = useState<'organization' | 'department' | 'restricted'>('department');
  const [cSupersededBy, setCSupersededBy] = useState('');
  const [cBody, setCBody] = useState('# Concept Overview\n\nEnter verified knowledge content here.');
  const [cRawYaml, setCRawYaml] = useState('');
  const [validationResult, setValidationResult] = useState<OKFValidateResult | null>(null);

  // Bundle Creation Modal
  const [bundleModalOpen, setBundleModalOpen] = useState(false);
  const [bName, setBName] = useState('');
  const [bDesc, setBDesc] = useState('');
  const [bVisibility, setBVisibility] = useState<'organization' | 'department' | 'restricted'>('department');

  // Revision Compare Modal
  const [compareOpen, setCompareOpen] = useState(false);
  const [diffLines, setDiffLines] = useState<string[]>([]);

  // ZIP Import State
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [importPreview, setImportPreview] = useState<OKFImportPreview | null>(null);
  const [importBundleName, setImportBundleName] = useState('');
  const [importVis, setImportVis] = useState<'organization' | 'department' | 'restricted'>('department');

  const isAdmin = user?.role === 'super_admin' || user?.role === 'department_admin';

  const { data: bundles = [], isLoading: bundlesLoading } = useQuery({
    queryKey: ['okf-bundles', activeDepartmentId],
    queryFn: () => api.listOkfBundles(activeDepartmentId),
  });

  const { data: concepts = [], isLoading: conceptsLoading, error: conceptsError } = useQuery({
    queryKey: ['okf-concepts', selectedBundleId, typeFilter, statusFilter, tierFilter, staleOnly, search],
    queryFn: () =>
      api.listOkfConcepts({
        bundle_id: selectedBundleId || undefined,
        concept_type: typeFilter || undefined,
        status: statusFilter || undefined,
        verification_tier: tierFilter || undefined,
        stale_only: staleOnly || undefined,
        search: search || undefined,
      }),
  });

  const { data: reviewQueue = [] } = useQuery({
    queryKey: ['okf-review-queue'],
    queryFn: api.getOkfReviewQueue,
  });

  const activeConceptId = useMemo(() => {
    if (selectedConceptId && concepts.some((c) => c.id === selectedConceptId)) {
      return selectedConceptId;
    }
    return concepts[0]?.id || null;
  }, [concepts, selectedConceptId]);

  const { data: conceptDetail, isLoading: detailLoading } = useQuery({
    queryKey: ['okf-concept-detail', activeConceptId],
    queryFn: () => api.getOkfConcept(activeConceptId!),
    enabled: Boolean(activeConceptId),
  });

  const invalidateAllOkf = () => {
    queryClient.invalidateQueries({ queryKey: ['okf-bundles'] });
    queryClient.invalidateQueries({ queryKey: ['okf-concepts'] });
    queryClient.invalidateQueries({ queryKey: ['okf-concept-detail'] });
    queryClient.invalidateQueries({ queryKey: ['okf-review-queue'] });
    queryClient.invalidateQueries({ queryKey: ['okf-conformance'] });
  };

  const openCreateModal = () => {
    setEditingPkId(null);
    setEditorMode('form');
    setCPath('policies/untitled-rule');
    setCType('policy');
    setCTitle('');
    setCDesc('');
    setCTags('');
    setCStatus('draft');
    setCVisibility('department');
    setCSupersededBy('');
    setCBody('# Rule Overview\n\nDocument the authoritative policy or procedure here.');
    setCRawYaml('---\ntype: policy\ntitle: New Organizational Standard\nstatus: draft\ntags:\n  - governance\n---\n\n# Rule Overview\n\nDocument the authoritative policy or procedure here.\n');
    setValidationResult(null);
    setEditorOpen(true);
  };

  const openEditModal = () => {
    if (!conceptDetail) return;
    setEditingPkId(conceptDetail.id);
    setEditorMode('form');
    setCPath(conceptDetail.concept_id);
    setCType(conceptDetail.concept_type);
    setCTitle(conceptDetail.title);
    setCDesc(conceptDetail.description || '');
    setCTags((conceptDetail.tags || []).join(', '));
    setCStatus(conceptDetail.status);
    setCVisibility(conceptDetail.visibility);
    setCSupersededBy(conceptDetail.superseded_by_ref || '');
    setCBody(conceptDetail.markdown_body);
    setCRawYaml(conceptDetail.raw_markdown);
    setValidationResult(null);
    setEditorOpen(true);
  };

  const validateMutation = useMutation({
    mutationFn: () => {
      const md =
        editorMode === 'yaml'
          ? cRawYaml
          : `---\ntype: ${cType}\ntitle: ${cTitle || 'Untitled Concept'}\nstatus: ${cStatus}\n${cDesc ? `description: ${cDesc}\n` : ''}${cSupersededBy ? `superseded_by: ${cSupersededBy}\n` : ''}---\n\n${cBody}`;
      return api.validateOkfDraft({
        rel_path: `${cPath}.md`,
        raw_markdown: md,
        bundle_id: selectedBundleId || undefined,
      });
    },
    onSuccess: (res) => setValidationResult(res),
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const saveConceptMutation = useMutation({
    mutationFn: () => {
      const payload =
        editorMode === 'yaml'
          ? {
              bundle_id: selectedBundleId || undefined,
              concept_id: cPath,
              raw_markdown: cRawYaml,
              visibility: cVisibility,
              department_id: activeDepartmentId,
              change_summary: editingPkId ? 'Edited via OKF YAML editor' : 'Created via OKF YAML editor',
            }
          : {
              bundle_id: selectedBundleId || undefined,
              concept_id: cPath,
              concept_type: cType,
              title: cTitle,
              description: cDesc || undefined,
              tags: cTags
                .split(',')
                .map((s) => s.trim())
                .filter(Boolean),
              status: cStatus,
              superseded_by: cSupersededBy || undefined,
              visibility: cVisibility,
              department_id: activeDepartmentId,
              markdown_body: cBody,
              change_summary: editingPkId ? 'Updated in Knowledge Studio' : 'Created in Knowledge Studio',
            };
      return editingPkId
        ? api.updateOkfConcept(editingPkId, payload)
        : api.createOkfConcept(payload);
    },
    onSuccess: (saved) => {
      invalidateAllOkf();
      setSelectedConceptId(saved.id);
      setEditorOpen(false);
      showToast(`OKF concept '${saved.concept_id}' saved cleanly`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const verifyMutation = useMutation({
    mutationFn: (vars: { id: string; decision: string; notes?: string }) =>
      api.verifyOkfConcept(vars.id, { decision: vars.decision, notes: vars.notes }),
    onSuccess: (res) => {
      invalidateAllOkf();
      showToast(`Concept marked as ${res.verification_tier.replace('_', ' ')}`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => api.deleteOkfConcept(id),
    onSuccess: () => {
      setSelectedConceptId(null);
      invalidateAllOkf();
      showToast('Concept archived and removed from directory', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const createBundleMutation = useMutation({
    mutationFn: () =>
      api.createOkfBundle({
        name: bName.trim(),
        description: bDesc.trim() || undefined,
        department_id: activeDepartmentId,
        visibility: bVisibility,
      }),
    onSuccess: (b: OKFBundle) => {
      invalidateAllOkf();
      setSelectedBundleId(b.id);
      setBundleModalOpen(false);
      setBName('');
      setBDesc('');
      showToast(`Bundle '${b.name}' created`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const previewImportMutation = useMutation({
    mutationFn: () => api.previewOkfZipImport(zipFile!, selectedBundleId || undefined),
    onSuccess: (res) => setImportPreview(res),
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const commitImportMutation = useMutation({
    mutationFn: () =>
      api.commitOkfZipImport({
        file: zipFile!,
        bundleId: selectedBundleId || undefined,
        bundleName: importBundleName || undefined,
        visibility: importVis,
        departmentId: activeDepartmentId,
      }),
    onSuccess: (res) => {
      invalidateAllOkf();
      setSelectedBundleId(res.bundle_id);
      setActiveTab('concepts');
      setImportPreview(null);
      setZipFile(null);
      showToast(`Imported ${res.imported_count} OKF concept(s) safely`, 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const handleCompareLatest = async () => {
    if (!conceptDetail || conceptDetail.versions.length < 2) return;
    const latest = conceptDetail.versions[0].version_number;
    const prev = conceptDetail.versions[1].version_number;
    try {
      const res = await api.compareOkfVersions(conceptDetail.id, prev, latest);
      setDiffLines(res.unified_diff);
      setCompareOpen(true);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Unable to diff versions', 'error');
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Open Knowledge Format (OKF v0.3)"
        title="Knowledge Studio"
        description="Author, verify, browse, and safely exchange Markdown + YAML knowledge bundles synced with organizational provenance."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="secondary" onClick={() => setBundleModalOpen(true)}>
              <FolderKanban className="h-3.5 w-3.5" />
              New bundle
            </Button>
            <Button variant="primary" onClick={openCreateModal}>
              <Plus className="h-3.5 w-3.5" />
              New concept
            </Button>
          </div>
        }
      />

      <Tabs
        value={activeTab}
        onChange={setActiveTab}
        tabs={[
          { value: 'concepts', label: 'Concepts directory', count: concepts.length },
          { value: 'bundles', label: 'Knowledge bundles', count: bundles.length },
          { value: 'review', label: 'Review queue', count: reviewQueue.length },
          { value: 'exchange', label: 'Import / Export' },
        ]}
      />

      {conceptsError && <ErrorBanner message="Failed to load authorized OKF concepts." />}

      {activeTab === 'concepts' && (
        <div className="space-y-4">
          {/* Filter Bar */}
          <Panel bodyClassName="p-3.5">
            <div className="flex flex-wrap items-center gap-2.5">
              <div className="min-w-[210px] flex-1">
                <SearchInput
                  value={search}
                  onChange={setSearch}
                  placeholder="Search OKF concept ID, title, or content…"
                  ariaLabel="Search OKF concepts"
                />
              </div>
              <Select
                value={selectedBundleId}
                onChange={(e) => setSelectedBundleId(e.target.value)}
                className="w-48"
              >
                <option value="">All bundles</option>
                {bundles.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name} ({b.concept_count})
                  </option>
                ))}
              </Select>
              <Select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="w-32">
                <option value="">All types</option>
                <option value="policy">policy</option>
                <option value="procedure">procedure</option>
                <option value="control">control</option>
                <option value="decision">decision</option>
                <option value="definition">definition</option>
              </Select>
              <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="w-32">
                <option value="">All status</option>
                <option value="stable">stable</option>
                <option value="draft">draft</option>
                <option value="deprecated">deprecated</option>
              </Select>
              <Select value={tierFilter} onChange={(e) => setTierFilter(e.target.value)} className="w-40">
                <option value="">All verification</option>
                <option value="human_verified">Human verified</option>
                <option value="machine_extracted">Machine extracted</option>
                <option value="unverified">Unverified</option>
                <option value="disputed">Disputed</option>
              </Select>
              <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-[var(--line)] bg-[var(--surface-1)] px-2.5 py-1.5 text-xs text-[var(--ink-2)]">
                <input
                  type="checkbox"
                  checked={staleOnly}
                  onChange={(e) => setStaleOnly(e.target.checked)}
                />
                Stale only
              </label>
            </div>
          </Panel>

          {/* Master-Detail View */}
          <div className="grid gap-5 lg:grid-cols-12">
            <Panel
              className="lg:col-span-5"
              title="Structured concepts"
              subtitle={`${concepts.length} accessible knowledge unit(s)`}
            >
              {conceptsLoading ? (
                <LoadingState label="Loading OKF concepts…" rows={4} />
              ) : concepts.length === 0 ? (
                <EmptyState
                  icon={<BookOpen className="h-5 w-5" />}
                  title="No matching OKF concepts"
                  description="Create a concept directly, extract candidates from a document, or import an OKF ZIP bundle."
                />
              ) : (
                <div className="divide-y divide-[var(--line)] max-h-[600px] overflow-y-auto -mx-2">
                  {concepts.map((c: OKFConceptSummary) => {
                    const active = c.id === activeConceptId;
                    return (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => setSelectedConceptId(c.id)}
                        className={`w-full px-3 py-3 text-left transition-colors rounded-md ${
                          active ? 'bg-[var(--surface-2)]' : 'hover:bg-[var(--surface-2)]/50'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-[13px] font-semibold text-[var(--ink)]">{c.title}</div>
                            <div className="mono truncate text-[11px] text-[var(--ink-3)]">{c.concept_id}.md</div>
                          </div>
                          <Badge tone="neutral">{c.concept_type}</Badge>
                        </div>
                        <div className="mt-2 flex flex-wrap items-center gap-1.5">
                          <StatusBadge status={c.status} />
                          <Badge
                            tone={
                              c.verification_tier === 'human_verified'
                                ? 'success'
                                : c.verification_tier === 'disputed'
                                  ? 'danger'
                                  : 'warning'
                            }
                          >
                            {c.verification_tier.replace('_', ' ')}
                          </Badge>
                          {c.is_stale && <Badge tone="warning">Stale</Badge>}
                          {c.broken_link_count > 0 && (
                            <Badge tone="danger">{c.broken_link_count} broken link</Badge>
                          )}
                        </div>
                      </button>
                    );
                  })}
                </div>
              )}
            </Panel>

            <Panel
              className="lg:col-span-7"
              title={conceptDetail ? conceptDetail.title : 'Concept inspector'}
              subtitle={conceptDetail ? `${conceptDetail.concept_id}.md · v${conceptDetail.current_version_number}` : 'Select a concept from the left directory'}
              actions={
                conceptDetail && (
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => api.downloadOkfConceptMd(conceptDetail.id, conceptDetail.concept_id)}
                    >
                      <Download className="h-3.5 w-3.5" />
                      .md
                    </Button>
                    {conceptDetail.versions.length >= 2 && (
                      <Button size="sm" variant="secondary" onClick={handleCompareLatest}>
                        <History className="h-3.5 w-3.5" />
                        Diff
                      </Button>
                    )}
                    <Button size="sm" variant="secondary" onClick={openEditModal}>
                      Edit
                    </Button>
                    {isAdmin && (
                      <Button
                        size="sm"
                        variant="primary"
                        loading={verifyMutation.isPending}
                        onClick={() =>
                          verifyMutation.mutate({
                            id: conceptDetail.id,
                            decision: 'verified',
                            notes: 'Verified via Knowledge Studio',
                          })
                        }
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Verify
                      </Button>
                    )}
                  </div>
                )
              }
            >
              {detailLoading ? (
                <LoadingState label="Loading concept detail…" rows={4} />
              ) : !conceptDetail ? (
                <EmptyState
                  icon={<FileCode2 className="h-5 w-5" />}
                  title="Select an OKF concept"
                  description="Inspect Markdown content, YAML frontmatter, source provenance, outgoing links, and revision history."
                />
              ) : (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <StatusBadge status={conceptDetail.status} />
                    <Badge tone="info">{conceptDetail.visibility}</Badge>
                    {conceptDetail.verified_by && (
                      <span className="text-[var(--ink-3)]">
                        Verified by <code className="mono text-[var(--ink-2)]">{conceptDetail.verified_by}</code>
                      </span>
                    )}
                    {conceptDetail.stale_after && (
                      <span className="text-[var(--ink-3)]">
                        Stale rule: <code className="mono text-[var(--ink-2)]">{conceptDetail.stale_after}</code>
                      </span>
                    )}
                  </div>

                  {conceptDetail.validation_warnings.length > 0 && (
                    <div className="rounded-md border border-[rgb(var(--warning-rgb)/0.35)] bg-[rgb(var(--warning-rgb)/0.08)] p-3 text-xs space-y-1">
                      <div className="font-semibold text-[var(--warning)]">OKF Validation Warnings</div>
                      {conceptDetail.validation_warnings.map((w, idx) => (
                        <div key={idx} className="text-[var(--ink-2)]">• {w}</div>
                      ))}
                    </div>
                  )}

                  <div className="rounded-lg border border-[var(--line)] bg-[var(--surface-1)] p-4">
                    <Markdown content={conceptDetail.markdown_body} />
                  </div>

                  {/* Provenance Sources */}
                  <div className="space-y-2 border-t border-[var(--line)] pt-3">
                    <div className="mono-label">Source provenance ({conceptDetail.source_records.length})</div>
                    {conceptDetail.source_records.length === 0 ? (
                      <p className="text-xs text-[var(--ink-3)]">No linked repository documents.</p>
                    ) : (
                      <div className="space-y-1.5">
                        {conceptDetail.source_records.map((s) => (
                          <div
                            key={s.id}
                            className="flex items-center justify-between rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 px-3 py-2 text-xs"
                          >
                            <div className="min-w-0">
                              <div className="font-medium text-[var(--ink)]">{s.source_title || 'External URI'}</div>
                              {s.locator && <div className="mono text-[10.5px] text-[var(--ink-3)]">{s.locator}</div>}
                            </div>
                            <div className="flex items-center gap-2">
                              {s.is_stale && <Badge tone="warning">Source updated</Badge>}
                              {s.document_id && (
                                <Link
                                  to={`/documents/${s.document_id}`}
                                  className="inline-flex items-center gap-1 text-[var(--accent)] hover:underline"
                                >
                                  Open <ExternalLink className="h-3 w-3" />
                                </Link>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Outgoing OKF Links */}
                  {conceptDetail.outgoing_links.length > 0 && (
                    <div className="space-y-2 border-t border-[var(--line)] pt-3">
                      <div className="mono-label">Concept graph links ({conceptDetail.outgoing_links.length})</div>
                      <div className="flex flex-wrap gap-2">
                        {conceptDetail.outgoing_links.map((ln) => (
                          <span
                            key={ln.id}
                            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] ${
                              ln.is_broken
                                ? 'border-[rgb(var(--danger-rgb)/0.35)] bg-[rgb(var(--danger-rgb)/0.07)] text-[var(--danger)]'
                                : 'border-[var(--line)] bg-[var(--surface-2)] text-[var(--ink-2)]'
                            }`}
                          >
                            <span className="mono">{ln.link_type}:</span> {ln.resolved_concept_id || ln.raw_target}
                            {ln.is_broken && ' (broken)'}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Lifecycle Quick Controls */}
                  {isAdmin && (
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--line)] pt-3">
                      <div className="flex flex-wrap gap-2">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => verifyMutation.mutate({ id: conceptDetail.id, decision: 'disputed' })}
                        >
                          Mark disputed
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => verifyMutation.mutate({ id: conceptDetail.id, decision: 'flagged_stale' })}
                        >
                          Flag stale
                        </Button>
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => verifyMutation.mutate({ id: conceptDetail.id, decision: 'deprecated' })}
                        >
                          Deprecate
                        </Button>
                      </div>
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => deleteMutation.mutate(conceptDetail.id)}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Archive
                      </Button>
                    </div>
                  )}
                </div>
              )}
            </Panel>
          </div>
        </div>
      )}

      {activeTab === 'bundles' && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {bundlesLoading ? (
            <LoadingState label="Loading OKF bundles…" rows={3} />
          ) : bundles.length === 0 ? (
            <EmptyState
              icon={<Layers className="h-5 w-5" />}
              title="No OKF bundles yet"
              description="Create a bundle or extract candidates from your Document Library."
            />
          ) : (
            bundles.map((b) => (
              <Panel
                key={b.id}
                title={b.name}
                subtitle={`Format v${b.format_version} · ${b.slug}`}
              >
                <div className="space-y-3 text-xs">
                  <p className="text-[var(--ink-2)]">{b.description || 'Managed OKF knowledge bundle.'}</p>
                  <div className="flex items-center justify-between">
                    <Badge tone="neutral">{b.visibility}</Badge>
                    <span className="mono font-medium text-[var(--ink)]">{b.concept_count} concepts</span>
                  </div>
                  <div className="flex items-center gap-2 pt-2 border-t border-[var(--line)]">
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setSelectedBundleId(b.id);
                        setActiveTab('concepts');
                      }}
                    >
                      Open concepts
                    </Button>
                    <Button
                      size="sm"
                      variant="primary"
                      onClick={() => api.downloadOkfBundleZip(b.id, b.slug)}
                    >
                      <Download className="h-3.5 w-3.5" />
                      Export ZIP
                    </Button>
                  </div>
                </div>
              </Panel>
            ))
          )}
        </div>
      )}

      {activeTab === 'review' && (
        <Panel
          title="Knowledge Lifecycle Review Queue"
          subtitle="Concepts flagged as machine-extracted, stale, disputed, or containing broken OKF links"
        >
          {reviewQueue.length === 0 ? (
            <EmptyState
              icon={<CheckCircle2 className="h-5 w-5" />}
              title="Review queue is clear"
              description="All accessible OKF concepts are validated, fresh, and verified."
            />
          ) : (
            <div className="divide-y divide-[var(--line)]">
              {reviewQueue.map((c) => (
                <div key={c.id} className="flex flex-wrap items-center justify-between gap-3 py-3 text-xs">
                  <div>
                    <div className="font-semibold text-[var(--ink)]">{c.title}</div>
                    <div className="mono text-[11px] text-[var(--ink-3)]">
                      {c.concept_id}.md · updated {formatDateTime(c.updated_at)}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="warning">{c.verification_tier.replace('_', ' ')}</Badge>
                    {c.is_stale && <Badge tone="danger">Stale</Badge>}
                    {c.broken_link_count > 0 && <Badge tone="danger">{c.broken_link_count} broken links</Badge>}
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() => {
                        setSelectedConceptId(c.id);
                        setActiveTab('concepts');
                      }}
                    >
                      Inspect
                    </Button>
                    {isAdmin && (
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => verifyMutation.mutate({ id: c.id, decision: 'verified' })}
                      >
                        Approve
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </Panel>
      )}

      {activeTab === 'exchange' && (
        <div className="grid gap-5 lg:grid-cols-2">
          <Panel
            title="Import OKF Bundle (.zip)"
            subtitle="Pre-validates YAML v1.2 uniqueness, path safety, symlink rejection, and bundle links before committing"
          >
            <div className="space-y-4 text-xs">
              <input
                type="file"
                accept=".zip"
                onChange={(e) => {
                  setZipFile(e.target.files?.[0] || null);
                  setImportPreview(null);
                }}
                className="block w-full text-xs"
              />
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Target bundle name (if new)">
                  <Input
                    value={importBundleName}
                    onChange={(e) => setImportBundleName(e.target.value)}
                    placeholder="e.g., Security Runbooks OKF"
                  />
                </Field>
                <Field label="Bundle visibility">
                  <Select
                    value={importVis}
                    onChange={(e) => setImportVis(e.target.value as 'organization' | 'department' | 'restricted')}
                  >
                    <option value="department">Department only</option>
                    {isAdmin && <option value="organization">Organization-wide</option>}
                    <option value="restricted">Restricted</option>
                  </Select>
                </Field>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  disabled={!zipFile}
                  loading={previewImportMutation.isPending}
                  onClick={() => previewImportMutation.mutate()}
                >
                  <Sparkles className="h-3.5 w-3.5" />
                  Validate & Preview ZIP
                </Button>
                <Button
                  variant="primary"
                  disabled={!zipFile || !importPreview || importPreview.valid_count === 0}
                  loading={commitImportMutation.isPending}
                  onClick={() => commitImportMutation.mutate()}
                >
                  <Upload className="h-3.5 w-3.5" />
                  Commit Valid Concepts
                </Button>
              </div>

              {importPreview && (
                <div className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/60 p-3 space-y-2">
                  <div className="flex flex-wrap gap-2 font-medium text-[var(--ink)]">
                    <span>Valid OKF: {importPreview.valid_count}</span>
                    <span>· Special (.md): {importPreview.special_count}</span>
                    <span>· Warnings: {importPreview.warning_count}</span>
                    <span className={importPreview.error_count > 0 ? 'text-[var(--danger)]' : ''}>
                      · Errors: {importPreview.error_count}
                    </span>
                  </div>
                  <div className="max-h-52 overflow-y-auto space-y-1">
                    {importPreview.entries.map((ent, idx) => (
                      <div key={idx} className="flex items-start justify-between gap-2 text-[11px] py-1 border-b border-[var(--line)]/60">
                        <span className="mono text-[var(--ink)]">{ent.path}</span>
                        <span className={ent.is_valid ? 'text-[var(--success)]' : 'text-[var(--danger)]'}>
                          {ent.is_valid ? ent.kind : ent.spec_errors.join('; ')}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </Panel>

          <Panel
            title="Permission-Filtered Export"
            subtitle="Exports only OKF concepts the current user is authorized to read—restricted items are automatically stripped"
          >
            <div className="space-y-3 text-xs">
              {bundles.map((b) => (
                <div
                  key={b.id}
                  className="flex items-center justify-between rounded-md border border-[var(--line)] p-3"
                >
                  <div>
                    <div className="font-semibold text-[var(--ink)]">{b.name}</div>
                    <div className="text-[var(--ink-3)]">{b.concept_count} permitted concept(s)</div>
                  </div>
                  <Button size="sm" variant="secondary" onClick={() => api.downloadOkfBundleZip(b.id, b.slug)}>
                    <Download className="h-3.5 w-3.5" />
                    Download ZIP
                  </Button>
                </div>
              ))}
            </div>
          </Panel>
        </div>
      )}

      {/* Create / Edit OKF Concept Modal */}
      <Modal
        open={editorOpen}
        onClose={() => setEditorOpen(false)}
        title={editingPkId ? `Edit OKF Concept: ${cPath}` : 'Author OKF Concept'}
        description="Structured form automatically produces valid OKF v0.3 YAML frontmatter + Markdown"
        width="max-w-2xl"
      >
        <div className="space-y-4 text-xs">
          <div className="flex items-center justify-between">
            <div className="inline-flex rounded-md border border-[var(--line)] p-0.5">
              <button
                type="button"
                onClick={() => setEditorMode('form')}
                className={`rounded px-3 py-1 font-medium ${
                  editorMode === 'form' ? 'bg-[var(--surface-2)] text-[var(--ink)]' : 'text-[var(--ink-3)]'
                }`}
              >
                Guided Form
              </button>
              <button
                type="button"
                onClick={() => setEditorMode('yaml')}
                className={`inline-flex items-center gap-1 rounded px-3 py-1 font-medium ${
                  editorMode === 'yaml' ? 'bg-[var(--surface-2)] text-[var(--ink)]' : 'text-[var(--ink-3)]'
                }`}
              >
                <Code2 className="h-3.5 w-3.5" /> Raw YAML + Markdown
              </button>
            </div>
            <Button
              size="sm"
              variant="secondary"
              loading={validateMutation.isPending}
              onClick={() => validateMutation.mutate()}
            >
              Validate OKF v0.3
            </Button>
          </div>

          {validationResult && (
            <div
              className={`rounded-md border p-3 ${
                validationResult.is_valid
                  ? 'border-[rgb(var(--success-rgb)/0.35)] bg-[rgb(var(--success-rgb)/0.07)]'
                  : 'border-[rgb(var(--danger-rgb)/0.35)] bg-[rgb(var(--danger-rgb)/0.07)]'
              }`}
            >
              <div className="font-semibold">
                {validationResult.is_valid ? 'Valid OKF v0.3 Document' : 'Spec Validation Errors'}
              </div>
              {validationResult.spec_errors.map((e, i) => (
                <div key={i} className="text-[var(--danger)]">• {e}</div>
              ))}
              {validationResult.warnings.map((w, i) => (
                <div key={i} className="text-[var(--warning)]">• Warning: {w}</div>
              ))}
            </div>
          )}

          {editorMode === 'form' ? (
            <div className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Bundle path / concept ID">
                  <Input
                    disabled={Boolean(editingPkId)}
                    value={cPath}
                    onChange={(e) => setCPath(e.target.value)}
                    placeholder="policies/access-control"
                  />
                </Field>
                <Field label="OKF type (required)">
                  <Input
                    value={cType}
                    onChange={(e) => setCType(e.target.value)}
                    placeholder="policy | procedure | control | decision"
                  />
                </Field>
              </div>
              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Title">
                  <Input value={cTitle} onChange={(e) => setCTitle(e.target.value)} placeholder="Concise concept title" />
                </Field>
                <Field label="Status">
                  <Select
                    value={cStatus}
                    onChange={(e) => setCStatus(e.target.value as 'draft' | 'stable' | 'deprecated' | 'archived')}
                  >
                    <option value="draft">draft</option>
                    <option value="stable">stable</option>
                    <option value="deprecated">deprecated</option>
                    <option value="archived">archived</option>
                  </Select>
                </Field>
                <Field label="Visibility">
                  <Select
                    value={cVisibility}
                    onChange={(e) => setCVisibility(e.target.value as 'organization' | 'department' | 'restricted')}
                  >
                    <option value="department">Department</option>
                    {isAdmin && <option value="organization">Organization</option>}
                    <option value="restricted">Restricted</option>
                  </Select>
                </Field>
              </div>
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Description">
                  <Input value={cDesc} onChange={(e) => setCDesc(e.target.value)} placeholder="Short plain-English summary" />
                </Field>
                <Field label="Tags (comma-separated)">
                  <Input value={cTags} onChange={(e) => setCTags(e.target.value)} placeholder="security, iam, compliance" />
                </Field>
              </div>
              {cStatus === 'deprecated' && (
                <Field label="Superseded by concept path">
                  <Input
                    value={cSupersededBy}
                    onChange={(e) => setCSupersededBy(e.target.value)}
                    placeholder="/procedures/new-procedure.md"
                  />
                </Field>
              )}
              <Field label="Markdown content">
                <Textarea rows={8} value={cBody} onChange={(e) => setCBody(e.target.value)} className="font-mono text-xs" />
              </Field>
            </div>
          ) : (
            <div className="space-y-3">
              <Field label="Concept path / ID">
                <Input disabled={Boolean(editingPkId)} value={cPath} onChange={(e) => setCPath(e.target.value)} />
              </Field>
              <Field label="Raw OKF YAML + Markdown">
                <Textarea rows={14} value={cRawYaml} onChange={(e) => setCRawYaml(e.target.value)} className="font-mono text-xs" />
              </Field>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setEditorOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              loading={saveConceptMutation.isPending}
              onClick={() => saveConceptMutation.mutate()}
            >
              {editingPkId ? 'Save Revision' : 'Create Concept'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* New Bundle Modal */}
      <Modal
        open={bundleModalOpen}
        onClose={() => setBundleModalOpen(false)}
        title="Create OKF Knowledge Bundle"
        description="Group structured organizational policies, runbooks, and domain concepts"
      >
        <div className="space-y-3 text-xs">
          <Field label="Bundle name">
            <Input value={bName} onChange={(e) => setBName(e.target.value)} placeholder="e.g., Security Compliance Core" />
          </Field>
          <Field label="Description">
            <Textarea rows={3} value={bDesc} onChange={(e) => setBDesc(e.target.value)} placeholder="Scope and ownership details" />
          </Field>
          <Field label="Visibility">
            <Select
              value={bVisibility}
              onChange={(e) => setBVisibility(e.target.value as 'organization' | 'department' | 'restricted')}
            >
              <option value="department">Department only</option>
              {isAdmin && <option value="organization">Organization-wide</option>}
              <option value="restricted">Restricted</option>
            </Select>
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setBundleModalOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!bName.trim()}
              loading={createBundleMutation.isPending}
              onClick={() => createBundleMutation.mutate()}
            >
              Create Bundle
            </Button>
          </div>
        </div>
      </Modal>

      {/* Revision Diff Modal */}
      <Modal
        open={compareOpen}
        onClose={() => setCompareOpen(false)}
        title="Concept Revision Comparison"
        description="Line-by-line unified diff between latest and previous OKF versions"
        width="max-w-2xl"
      >
        <pre className="max-h-96 overflow-auto rounded-md border border-[var(--line)] bg-[var(--surface-2)] p-3 font-mono text-[11px] leading-relaxed">
          {diffLines.length > 0 ? diffLines.join('\n') : 'No textual changes detected between revisions.'}
        </pre>
      </Modal>
    </div>
  );
};
