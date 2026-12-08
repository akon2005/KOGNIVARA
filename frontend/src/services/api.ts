import { useAuthStore } from '../stores/authStore';
import type {
  AgentApprovalItem,
  AgentRunDetail,
  AgentRunSummary,
  AgentToolDefinition,
  AuditLogItem,
  ChatResponse,
  ConversationDetail,
  ConversationSummary,
  Department,
  DocumentCompareResponse,
  DocumentDetail,
  DocumentPreview,
  DocumentSummary,
  EvaluationRunSummary,
  KnowledgeGap,
  KnowledgeGraphResponse,
  OKFBundle,
  OKFConceptDetail,
  OKFConceptSummary,
  OKFImportCommit,
  OKFImportPreview,
  OKFValidateResult,
  ReportItem,
  RetrievalRunDetail,
  RetrievalRunSummary,
  RetrievalStrategyInfo,
  TokenResponse,
  UserProfile,
} from '../types/api';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function refreshAccessToken(): Promise<string | null> {
  const { refreshToken, setSession, clearSession } = useAuthStore.getState();
  if (!refreshToken) return null;
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) {
      clearSession();
      return null;
    }
    const data: TokenResponse = await res.json();
    setSession(data.access_token, data.refresh_token, data.user);
    return data.access_token;
  } catch {
    clearSession();
    return null;
  }
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true,
): Promise<T> {
  const { accessToken } = useAuthStore.getState();
  const headers = new Headers(options.headers || {});
  if (accessToken) {
    headers.set('Authorization', `Bearer ${accessToken}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });

  if (res.status === 401 && retryOn401) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      return apiFetch<T>(path, options, false);
    }
  }

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody.detail === 'string') message = errBody.detail;
      else if (Array.isArray(errBody.detail)) {
        message = errBody.detail.map((d: { msg?: string }) => d.msg || 'Validation error').join('; ');
      }
    } catch {
      // ignore non-json
    }
    throw new ApiError(res.status, message);
  }

  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export const api = {
  // Auth
  login: (email: string, password: string) =>
    apiFetch<TokenResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }, false),
  logout: (refresh_token: string | null) =>
    apiFetch<{ status: string }>('/auth/logout', {
      method: 'POST',
      body: JSON.stringify({ refresh_token }),
    }),
  getMe: () => apiFetch<UserProfile>('/auth/me'),
  updateMe: (payload: Record<string, unknown>) =>
    apiFetch<UserProfile>('/auth/me', { method: 'PATCH', body: JSON.stringify(payload) }),

  // Departments & Users
  listDepartments: () => apiFetch<Department[]>('/departments'),
  createDepartment: (payload: { name: string; code: string; description?: string }) =>
    apiFetch<Department>('/departments', { method: 'POST', body: JSON.stringify(payload) }),
  updateDepartment: (id: string, payload: Record<string, unknown>) =>
    apiFetch<Department>(`/departments/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteDepartment: (id: string) =>
    apiFetch<{ status: string }>(`/departments/${id}`, { method: 'DELETE' }),

  listUsers: () => apiFetch<UserProfile[]>('/users'),
  createUser: (payload: Record<string, unknown>) =>
    apiFetch<UserProfile>('/users', { method: 'POST', body: JSON.stringify(payload) }),
  updateUser: (id: string, payload: Record<string, unknown>) =>
    apiFetch<UserProfile>(`/users/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deactivateUser: (id: string) =>
    apiFetch<{ status: string }>(`/users/${id}`, { method: 'DELETE' }),

  // Documents
  listDocuments: (params?: {
    department_id?: string | null;
    category?: string;
    status?: string;
    search?: string;
    include_archived?: boolean;
  }) => {
    const qs = new URLSearchParams();
    if (params?.department_id) qs.set('department_id', params.department_id);
    if (params?.category) qs.set('category', params.category);
    if (params?.status) qs.set('status', params.status);
    if (params?.search) qs.set('search', params.search);
    if (params?.include_archived) qs.set('include_archived', 'true');
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiFetch<DocumentSummary[]>(`/documents${suffix}`);
  },
  getDocument: (id: string) => apiFetch<DocumentDetail>(`/documents/${id}`),
  getDocumentPreview: (id: string, version?: number) =>
    apiFetch<DocumentPreview>(`/documents/${id}/preview${version ? `?version=${version}` : ''}`),
  uploadDocuments: (formData: FormData) =>
    apiFetch<DocumentSummary[]>('/documents/upload', { method: 'POST', body: formData }),
  uploadDocumentsWithProgress: (
    formData: FormData,
    onProgress?: (percent: number, stage: 'uploading' | 'indexing') => void,
  ): Promise<DocumentSummary[]> =>
    new Promise((resolve, reject) => {
      const execute = (retry = true) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', `${API_BASE}/documents/upload`);
        const { accessToken } = useAuthStore.getState();
        if (accessToken) {
          xhr.setRequestHeader('Authorization', `Bearer ${accessToken}`);
        }
        xhr.upload.onprogress = (event) => {
          if (event.lengthComputable && event.total > 0) {
            const pct = Math.min(90, Math.round((event.loaded / event.total) * 90));
            onProgress?.(pct, pct >= 90 ? 'indexing' : 'uploading');
          }
        };
        xhr.upload.onload = () => {
          onProgress?.(90, 'indexing');
        };
        xhr.onload = async () => {
          if (xhr.status === 401 && retry) {
            const refreshed = await refreshAccessToken();
            if (refreshed) {
              execute(false);
              return;
            }
          }
          if (xhr.status >= 200 && xhr.status < 300) {
            onProgress?.(100, 'indexing');
            try {
              resolve(JSON.parse(xhr.responseText) as DocumentSummary[]);
            } catch {
              reject(new ApiError(xhr.status, 'Invalid server response after upload'));
            }
            return;
          }
          let message = `Upload failed (${xhr.status})`;
          try {
            const body = JSON.parse(xhr.responseText);
            if (typeof body.detail === 'string') message = body.detail;
          } catch {
            // ignore non-json
          }
          reject(new ApiError(xhr.status, message));
        };
        xhr.onerror = () => reject(new ApiError(0, 'Network error during document upload'));
        xhr.send(formData);
      };
      execute(true);
    }),
  updateDocumentPermissions: (id: string, payload: Record<string, unknown>) =>
    apiFetch<DocumentDetail>(`/documents/${id}/permissions`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),
  reprocessDocument: (id: string) =>
    apiFetch(`/documents/${id}/reprocess`, { method: 'POST' }),
  deleteDocument: (id: string, archiveOnly = false) =>
    apiFetch<{ status: string }>(`/documents/${id}?archive_only=${archiveOnly}`, {
      method: 'DELETE',
    }),
  downloadDocument: async (id: string, filename: string, version?: number) => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(
      `${API_BASE}/documents/${id}/download${version ? `?version=${version}` : ''}`,
      {
        headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      },
    );
    if (!res.ok) throw new ApiError(res.status, 'Failed to download document');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || `document-${id}`;
    a.click();
    URL.revokeObjectURL(url);
  },
  compareDocuments: (payload: {
    source_document_id: string;
    target_document_id: string;
    source_version?: number;
    target_version?: number;
  }) => apiFetch<DocumentCompareResponse>('/documents/compare', { method: 'POST', body: JSON.stringify(payload) }),

  // Assistant & Search
  chat: (payload: {
    question: string;
    conversation_id?: string | null;
    department_id?: string | null;
    retrieval_mode?: string;
    top_k?: number;
  }) => apiFetch<ChatResponse>('/assistant/chat', { method: 'POST', body: JSON.stringify(payload) }),
  chatStream: async (
    payload: {
      question: string;
      conversation_id?: string | null;
      department_id?: string | null;
      retrieval_mode?: string;
      top_k?: number;
    },
    handlers: {
      onStage?: (stage: { stage: string; [key: string]: unknown }) => void;
      onMeta?: (meta: { conversation_id: string; conversation_title: string; retrieval_run_id?: string }) => void;
      onToken?: (delta: string) => void;
      onDone?: (res: ChatResponse) => void;
    },
  ): Promise<ChatResponse> => {
    const send = async (retry = true): Promise<Response> => {
      const { accessToken } = useAuthStore.getState();
      const res = await fetch(`${API_BASE}/assistant/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        },
        body: JSON.stringify(payload),
      });
      if (res.status === 401 && retry) {
        const refreshed = await refreshAccessToken();
        if (refreshed) return send(false);
      }
      return res;
    };

    const res = await send(true);
    if (!res.ok || !res.body) {
      throw new ApiError(res.status, `Stream request failed (${res.status})`);
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finalRes: ChatResponse | null = null;

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';
      for (const block of blocks) {
        let eventName = 'message';
        const dataLines: string[] = [];
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) eventName = line.slice(6).trim();
          else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim());
        }
        if (!dataLines.length) continue;
        const parsed = JSON.parse(dataLines.join('\n'));
        if (eventName === 'stage') handlers.onStage?.(parsed);
        else if (eventName === 'meta') handlers.onMeta?.(parsed);
        else if (eventName === 'token') handlers.onToken?.(parsed.delta || '');
        else if (eventName === 'done') {
          finalRes = parsed as ChatResponse;
          handlers.onDone?.(finalRes);
        }
      }
    }
    if (!finalRes) throw new ApiError(500, 'Stream ended before completion');
    return finalRes;
  },
  listConversations: (search?: string) =>
    apiFetch<ConversationSummary[]>(`/assistant/conversations${search ? `?search=${encodeURIComponent(search)}` : ''}`),
  getConversation: (id: string) => apiFetch<ConversationDetail>(`/assistant/conversations/${id}`),
  renameConversation: (id: string, title: string) =>
    apiFetch<ConversationSummary>(`/assistant/conversations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title }),
    }),
  deleteConversation: (id: string) =>
    apiFetch<{ status: string }>(`/assistant/conversations/${id}`, { method: 'DELETE' }),
  toggleSaveMessage: (id: string) =>
    apiFetch<{ is_saved: boolean }>(`/assistant/messages/${id}/save`, { method: 'POST' }),
  submitFeedback: (payload: { message_id: string; rating: 1 | -1; category?: string; comment?: string }) =>
    apiFetch('/assistant/feedback', { method: 'POST', body: JSON.stringify(payload) }),
  getSuggestions: () => apiFetch<{ suggestions: string[] }>('/assistant/suggestions'),
  searchKnowledge: (payload: Record<string, unknown>) =>
    apiFetch<{
      query: string;
      rewritten_query: string;
      retrieval_mode: string;
      total_hits: number;
      latency_ms: number;
      results: Array<{
        chunk_id: string;
        document_id: string;
        document_title: string;
        department_name?: string;
        page_number?: number | null;
        section_heading?: string | null;
        excerpt: string;
        rrf_score: number;
        rerank_score: number;
      }>;
    }>('/search', { method: 'POST', body: JSON.stringify(payload) }),

  // Knowledge Graph & Gaps
  getKnowledgeGraph: (params?: { entity_type?: string; validation_status?: string; search?: string; department_id?: string | null }) => {
    const qs = new URLSearchParams();
    if (params?.entity_type) qs.set('entity_type', params.entity_type);
    if (params?.validation_status) qs.set('validation_status', params.validation_status);
    if (params?.search) qs.set('search', params.search);
    if (params?.department_id) qs.set('department_id', params.department_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiFetch<KnowledgeGraphResponse>(`/knowledge-graph${suffix}`);
  },
  reviewKnowledgeGraph: (payload: { target_type: 'entity' | 'relationship'; target_id: string; validation_status: 'verified' | 'rejected' | 'unverified' }) =>
    apiFetch('/knowledge-graph/review', { method: 'POST', body: JSON.stringify(payload) }),
  listKnowledgeGaps: (params?: { status?: string; department_id?: string | null }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.department_id) qs.set('department_id', params.department_id);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiFetch<KnowledgeGap[]>(`/knowledge-gaps${suffix}`);
  },
  updateKnowledgeGap: (id: string, payload: { status: string; suggested_action?: string }) =>
    apiFetch<KnowledgeGap>(`/knowledge-gaps/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  analyzeKnowledgeGaps: () => apiFetch<KnowledgeGap[]>('/knowledge-gaps/analyze', { method: 'POST' }),

  // Reports, Analytics, Audit, Settings
  listReports: () => apiFetch<ReportItem[]>('/reports'),
  generateReport: (payload: Record<string, unknown>) =>
    apiFetch<ReportItem>('/reports/generate', { method: 'POST', body: JSON.stringify(payload) }),
  downloadReportPdf: async (id: string, title: string) => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(`${API_BASE}/reports/${id}/download`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, 'Failed to download PDF');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${title.replace(/[^a-z0-9]+/gi, '_')}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  },

  getAnalyticsOverview: (departmentId?: string | null) =>
    apiFetch<{
      metrics: Record<string, number | null>;
      department_distribution: Array<{ department: string; documents: number }>;
      recent_documents: Array<{
        id: string;
        title: string;
        category: string;
        department_name: string;
        processing_status: string;
        is_demo: boolean;
        created_at: string;
      }>;
      recent_activity: Array<{
        id: string;
        action: string;
        resource_type: string;
        outcome: string;
        created_at: string;
      }>;
    }>(`/analytics/overview${departmentId ? `?department_id=${departmentId}` : ''}`),
  getDepartmentAnalytics: () =>
    apiFetch<Array<{
      department_id: string;
      department_name: string;
      department_code: string;
      total_documents: number;
      indexed_documents: number;
      open_gaps: number;
    }>>('/analytics/departments'),
  getCoverageAnalytics: () =>
    apiFetch<{
      categories: Array<{ category: string; count: number }>;
      evidence_breakdown: Array<{ status: string; count: number }>;
      avg_query_latency_ms: number;
      total_evaluated_responses: number;
    }>('/analytics/knowledge-coverage'),

  listAuditLogs: (action?: string) =>
    apiFetch<AuditLogItem[]>(`/audit-logs${action ? `?action=${encodeURIComponent(action)}` : ''}`),
  getSettings: () => apiFetch<Record<string, unknown>>('/settings'),
  updateSettings: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>('/settings', { method: 'PATCH', body: JSON.stringify(payload) }),
  getLlmSettings: () => apiFetch<Record<string, unknown>>('/settings/llm'),
  updateLlmSettings: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>('/settings/llm', { method: 'PUT', body: JSON.stringify(payload) }),
  getRetrievalSettings: () => apiFetch<Record<string, unknown>>('/settings/retrieval'),
  updateRetrievalSettings: (payload: Record<string, unknown>) =>
    apiFetch<Record<string, unknown>>('/settings/retrieval', { method: 'PATCH', body: JSON.stringify(payload) }),
  listModels: () => apiFetch<Record<string, unknown>>('/models'),
  testModelConnection: (payload: { provider_name: string; model_identifier?: string; base_url?: string }) =>
    apiFetch<{ provider: string; reachable: boolean; status: string; detail: string }>('/models/test-connection', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  // Knowledge Graph Exploration
  exploreKnowledgeGraph: (payload: {
    query?: string;
    seed_entity_id?: string;
    target_entity_id?: string;
    max_hops?: number;
    department_id?: string | null;
  }) =>
    apiFetch<{
      seed_entities: Array<{ id: string; name: string; entity_type: string }>;
      entities: Array<{ id: string; name: string; entity_type: string; confidence: number; validation_status: string }>;
      relationships: Array<{
        id: string;
        source_entity_name: string;
        target_entity_name: string;
        relationship_type: string;
        evidence_excerpt: string;
        confidence: number;
      }>;
      okf_links: Array<{ id: string; source_title: string; target_title: string; link_type: string }>;
      shortest_path: string[];
      connected_components: number;
      top_hubs: Array<{ id: string; name: string; entity_type: string; degree: number }>;
      related_document_ids: string[];
    }>('/knowledge-graph/explore', { method: 'POST', body: JSON.stringify(payload) }),

  // Open Knowledge Format (OKF Studio)
  listOkfBundles: (departmentId?: string | null) =>
    apiFetch<OKFBundle[]>(`/okf/bundles${departmentId ? `?department_id=${departmentId}` : ''}`),
  createOkfBundle: (payload: {
    name: string;
    description?: string;
    department_id?: string | null;
    visibility: 'organization' | 'department' | 'restricted';
  }) => apiFetch<OKFBundle>('/okf/bundles', { method: 'POST', body: JSON.stringify(payload) }),
  listOkfConcepts: (params?: {
    bundle_id?: string;
    concept_type?: string;
    status?: string;
    verification_tier?: string;
    stale_only?: boolean;
    search?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.bundle_id) qs.set('bundle_id', params.bundle_id);
    if (params?.concept_type) qs.set('concept_type', params.concept_type);
    if (params?.status) qs.set('status', params.status);
    if (params?.verification_tier) qs.set('verification_tier', params.verification_tier);
    if (params?.stale_only) qs.set('stale_only', 'true');
    if (params?.search) qs.set('search', params.search);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return apiFetch<OKFConceptSummary[]>(`/okf/concepts${suffix}`);
  },
  getOkfReviewQueue: () => apiFetch<OKFConceptSummary[]>('/okf/review-queue'),
  getOkfConcept: (id: string) => apiFetch<OKFConceptDetail>(`/okf/concepts/${id}`),
  validateOkfDraft: (payload: { rel_path?: string; raw_markdown: string; bundle_id?: string }) =>
    apiFetch<OKFValidateResult>('/okf/concepts/validate', { method: 'POST', body: JSON.stringify(payload) }),
  createOkfConcept: (payload: Record<string, unknown>) =>
    apiFetch<OKFConceptDetail>('/okf/concepts', { method: 'POST', body: JSON.stringify(payload) }),
  updateOkfConcept: (id: string, payload: Record<string, unknown>) =>
    apiFetch<OKFConceptDetail>(`/okf/concepts/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  verifyOkfConcept: (id: string, payload: { decision: string; notes?: string; superseded_by?: string }) =>
    apiFetch<OKFConceptDetail>(`/okf/concepts/${id}/verify`, { method: 'POST', body: JSON.stringify(payload) }),
  compareOkfVersions: (id: string, fromVersion: number, toVersion: number) =>
    apiFetch<{ concept_id: string; unified_diff: string[] }>(
      `/okf/concepts/${id}/compare?from_version=${fromVersion}&to_version=${toVersion}`,
    ),
  deleteOkfConcept: (id: string) =>
    apiFetch<{ status: string }>(`/okf/concepts/${id}`, { method: 'DELETE' }),
  extractOkfFromDocument: (payload: { document_id: string; bundle_id?: string; max_concepts?: number }) =>
    apiFetch<OKFConceptSummary[]>('/okf/extract-from-document', { method: 'POST', body: JSON.stringify(payload) }),
  previewOkfZipImport: (file: File, bundleId?: string) => {
    const fd = new FormData();
    fd.append('file', file);
    if (bundleId) fd.append('bundle_id', bundleId);
    return apiFetch<OKFImportPreview>('/okf/import/preview', { method: 'POST', body: fd });
  },
  commitOkfZipImport: (params: {
    file: File;
    bundleId?: string;
    bundleName?: string;
    visibility: 'organization' | 'department' | 'restricted';
    departmentId?: string | null;
  }) => {
    const fd = new FormData();
    fd.append('file', params.file);
    if (params.bundleId) fd.append('bundle_id', params.bundleId);
    if (params.bundleName) fd.append('bundle_name', params.bundleName);
    fd.append('visibility', params.visibility);
    if (params.departmentId) fd.append('department_id', params.departmentId);
    return apiFetch<OKFImportCommit>('/okf/import/commit', { method: 'POST', body: fd });
  },
  downloadOkfBundleZip: async (bundleId: string, slug: string) => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(`${API_BASE}/okf/bundles/${bundleId}/export`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, 'Failed to export OKF bundle ZIP');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${slug || 'bundle'}-okf.zip`;
    a.click();
    URL.revokeObjectURL(url);
  },
  downloadOkfConceptMd: async (conceptPkId: string, conceptId: string) => {
    const { accessToken } = useAuthStore.getState();
    const res = await fetch(`${API_BASE}/okf/concepts/${conceptPkId}/export`, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
    });
    if (!res.ok) throw new ApiError(res.status, 'Failed to export OKF Markdown');
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${conceptId.split('/').pop() || 'concept'}.md`;
    a.click();
    URL.revokeObjectURL(url);
  },

  // AI Agent & Approvals
  listAgentTools: () => apiFetch<{ tools: AgentToolDefinition[] }>('/agents/tools'),
  createAgentRun: (payload: {
    task: string;
    mode?: string;
    department_id?: string | null;
    max_steps?: number;
    max_tool_calls?: number;
  }) => apiFetch<AgentRunDetail>('/agents/runs', { method: 'POST', body: JSON.stringify(payload) }),
  listAgentRuns: () => apiFetch<AgentRunSummary[]>('/agents/runs'),
  getAgentRun: (id: string) => apiFetch<AgentRunDetail>(`/agents/runs/${id}`),
  cancelAgentRun: (id: string) => apiFetch<{ id: string; status: string }>(`/agents/runs/${id}/cancel`, { method: 'POST' }),
  listAgentApprovals: (status?: string) =>
    apiFetch<AgentApprovalItem[]>(`/agents/approvals${status ? `?status=${encodeURIComponent(status)}` : ''}`),
  approveAgentProposal: (id: string, notes?: string) =>
    apiFetch<{ approval: AgentApprovalItem; execution_result: Record<string, unknown> }>(
      `/agents/approvals/${id}/approve`,
      { method: 'POST', body: JSON.stringify({ decision_notes: notes || null }) },
    ),
  rejectAgentProposal: (id: string, notes?: string) =>
    apiFetch<{ approval: AgentApprovalItem }>(`/agents/approvals/${id}/reject`, {
      method: 'POST',
      body: JSON.stringify({ decision_notes: notes || null }),
    }),

  // RAG Pipeline Explorer & Evaluation
  listRetrievalStrategies: () => apiFetch<{ strategies: RetrievalStrategyInfo[] }>('/retrieval/strategies'),
  runObservedRetrieval: (payload: {
    query: string;
    strategy: string;
    department_id?: string | null;
    top_k?: number;
    use_mmr?: boolean;
  }) => apiFetch<RetrievalRunDetail>('/retrieval/query', { method: 'POST', body: JSON.stringify(payload) }),
  listRetrievalRuns: () => apiFetch<RetrievalRunSummary[]>('/retrieval/runs'),
  getRetrievalRun: (id: string) => apiFetch<RetrievalRunDetail>(`/retrieval/runs/${id}`),

  listEvaluationRuns: () => apiFetch<EvaluationRunSummary[]>('/evaluation/runs'),
  triggerEvaluationRun: (payload?: { name?: string; strategies?: string[] }) =>
    apiFetch<{ evaluation_run_id: string }>('/evaluation/run', {
      method: 'POST',
      body: JSON.stringify(payload || {}),
    }),
  getOkfConformanceHealth: () =>
    apiFetch<{
      total_concepts: number;
      valid_count: number;
      warning_count: number;
      invalid_count: number;
      human_verified_count: number;
      stale_count: number;
      broken_links_count: number;
    }>('/evaluation/okf-conformance'),
};
