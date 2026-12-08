export type RoleName = 'super_admin' | 'department_admin' | 'employee';

export interface DepartmentMembership {
  department_id: string;
  department_name: string;
  department_code: string;
  is_department_admin: boolean;
  is_primary: boolean;
}

export interface UserProfile {
  id: string;
  organization_id: string;
  organization_name: string;
  email: string;
  full_name: string;
  job_title?: string | null;
  role: RoleName;
  role_display_name: string;
  is_active: boolean;
  permissions: string[];
  departments: DepartmentMembership[];
  last_login_at?: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in_seconds: number;
  user: UserProfile;
}

export interface Department {
  id: string;
  organization_id: string;
  name: string;
  code: string;
  description?: string | null;
  is_active: boolean;
  member_count: number;
  document_count: number;
  created_at: string;
}

export interface DocumentSummary {
  id: string;
  organization_id: string;
  department_id?: string | null;
  department_name?: string | null;
  uploaded_by: string;
  uploader_name?: string | null;
  title: string;
  description?: string | null;
  category: string;
  visibility: 'organization' | 'department' | 'restricted';
  processing_status: 'pending' | 'processing' | 'indexed' | 'failed' | 'archived';
  current_version_number: number;
  is_archived: boolean;
  is_demo: boolean;
  tags: string[];
  chunk_count: number;
  last_indexed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentVersion {
  id: string;
  version_number: number;
  original_filename: string;
  file_type: string;
  mime_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count?: number | null;
  ocr_used: boolean;
  change_summary?: string | null;
  created_at: string;
}

export interface IngestionJob {
  id: string;
  status: string;
  stage?: string | null;
  stage_detail?: string | null;
  attempt_count: number;
  ocr_used: boolean;
  chunk_count: number;
  duration_ms?: number | null;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface DocumentPermissionEntry {
  user_id?: string | null;
  department_id?: string | null;
  access_level: 'read' | 'write' | 'admin';
}

export interface DocumentDetail extends DocumentSummary {
  versions: DocumentVersion[];
  latest_job?: IngestionJob | null;
  permissions: DocumentPermissionEntry[];
}

export interface DocumentPreview {
  document_id: string;
  title: string;
  version_number: number;
  file_type: string;
  page_count?: number | null;
  ocr_used: boolean;
  extracted_text: string;
  chunks: Array<{
    id: string;
    chunk_index: number;
    page_number?: number | null;
    section_heading?: string | null;
    content: string;
  }>;
}

export interface CitationItem {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number?: number | null;
  section_heading?: string | null;
  excerpt: string;
  relevance_score: number;
  verified: boolean;
}

export interface EvidenceEvaluationSummary {
  status: 'sufficient' | 'partial' | 'insufficient' | 'conflicting';
  top_score: number;
  coverage_ratio: number;
  conflict_detected: boolean;
  conflict_notes: string[];
  missing_aspects: string[];
  source_count: number;
}

export interface AssistantMessage {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant';
  content: string;
  rewritten_query?: string | null;
  query_intent?: string | null;
  evidence_status?: 'sufficient' | 'partial' | 'insufficient' | 'conflicting' | null;
  abstained: boolean;
  is_saved: boolean;
  latency_ms?: number | null;
  retrieval_metadata: Record<string, unknown>;
  citations: CitationItem[];
  created_at: string;
}

export interface ChatResponse {
  conversation_id: string;
  conversation_title: string;
  user_message: AssistantMessage;
  assistant_message: AssistantMessage;
  evidence_evaluation: EvidenceEvaluationSummary;
  suggested_followups: string[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  department_filter_id?: string | null;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  department_filter_id?: string | null;
  messages: AssistantMessage[];
  created_at: string;
  updated_at: string;
}

export interface KnowledgeEntity {
  id: string;
  name: string;
  entity_type: string;
  description?: string | null;
  department_id?: string | null;
  source_document_id?: string | null;
  confidence: number;
  validation_status: 'unverified' | 'verified' | 'rejected';
}

export interface KnowledgeRelationship {
  id: string;
  source_entity_id: string;
  source_entity_name: string;
  source_entity_type: string;
  target_entity_id: string;
  target_entity_name: string;
  target_entity_type: string;
  relationship_type: string;
  source_document_id: string;
  source_document_title: string;
  source_chunk_id?: string | null;
  page_number?: number | null;
  section_heading?: string | null;
  evidence_excerpt: string;
  confidence: number;
  validation_status: 'unverified' | 'verified' | 'rejected';
  created_at: string;
}

export interface KnowledgeGraphResponse {
  entities: KnowledgeEntity[];
  relationships: KnowledgeRelationship[];
  stats: {
    entity_count: number;
    relationship_count: number;
    verified_relationships?: number;
    unverified_relationships?: number;
  };
}

export interface KnowledgeGap {
  id: string;
  department_id?: string | null;
  department_name?: string | null;
  title: string;
  description: string;
  topic_keywords: string[];
  related_questions: string[];
  evidence_summary: string;
  query_count: number;
  confidence: number;
  status: 'open' | 'acknowledged' | 'in_progress' | 'resolved' | 'dismissed';
  suggested_action?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentCompareResponse {
  source_document_id: string;
  source_title: string;
  source_version: number;
  target_document_id: string;
  target_title: string;
  target_version: number;
  exact_diff_summary: {
    similarity_ratio: number;
    added_lines: number;
    removed_lines: number;
    modified_lines: number;
    unchanged_lines: number;
  };
  diff_hunks: Array<{
    type: 'added' | 'removed' | 'modified';
    source_lines: string[];
    target_lines: string[];
  }>;
  semantic_changes: Array<{
    category: string;
    severity: 'low' | 'medium' | 'high';
    summary: string;
    source_excerpt?: string | null;
    target_excerpt?: string | null;
    rationale: string;
  }>;
  ai_explanation: string;
  disclaimer: string;
}

export interface ReportItem {
  id: string;
  report_type: string;
  title: string;
  department_id?: string | null;
  department_name?: string | null;
  executive_summary: string;
  findings: Array<{
    heading: string;
    summary: string;
    document_id?: string;
    page_number?: number | null;
    relevance_score?: number;
  }>;
  citations: CitationItem[];
  limitations: string;
  suggested_next_steps: string[];
  has_pdf: boolean;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id?: string | null;
  actor_email?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  outcome: string;
  ip_address?: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

// ---------------------------------------------------------------------------
// Open Knowledge Format (OKF v0.3)
// ---------------------------------------------------------------------------

export interface OKFBundle {
  id: string;
  organization_id: string;
  department_id?: string | null;
  department_name?: string | null;
  name: string;
  slug: string;
  description?: string | null;
  format_version: string;
  visibility: 'organization' | 'department' | 'restricted';
  source_type: string;
  concept_count: number;
  created_at: string;
  updated_at: string;
}

export interface OKFConceptSummary {
  id: string;
  bundle_id: string;
  bundle_name?: string | null;
  department_id?: string | null;
  department_name?: string | null;
  concept_id: string;
  concept_type: string;
  title: string;
  description?: string | null;
  tags: string[];
  status: 'draft' | 'stable' | 'deprecated' | 'archived';
  verification_tier: 'human_verified' | 'machine_extracted' | 'unverified' | 'disputed';
  verified_by?: string | null;
  verified_at?: string | null;
  generated: boolean;
  stale_after?: string | null;
  stale_at?: string | null;
  is_stale: boolean;
  superseded_by_ref?: string | null;
  visibility: 'organization' | 'department' | 'restricted';
  validation_status: 'valid' | 'warnings' | 'invalid';
  validation_warnings: string[];
  current_version_number: number;
  source_count: number;
  broken_link_count: number;
  created_at: string;
  updated_at: string;
}

export interface OKFConceptDetail extends OKFConceptSummary {
  markdown_body: string;
  raw_markdown: string;
  frontmatter_json: Record<string, unknown>;
  sources_json: unknown[];
  content_hash: string;
  source_records: Array<{
    id: string;
    document_id?: string | null;
    source_title?: string | null;
    excerpt?: string | null;
    locator?: string | null;
    confidence: number;
    is_stale: boolean;
  }>;
  outgoing_links: Array<{
    id: string;
    target_concept_pk_id?: string | null;
    raw_target: string;
    resolved_concept_id?: string | null;
    link_type: string;
    is_broken: boolean;
    warning_message?: string | null;
  }>;
  verifications: Array<{
    id: string;
    actor_identifier: string;
    decision: string;
    verification_tier: string;
    notes?: string | null;
    verified_at: string;
  }>;
  versions: Array<{
    id: string;
    version_number: number;
    concept_type: string;
    title: string;
    raw_markdown: string;
    status: string;
    change_summary?: string | null;
    created_at: string;
  }>;
}

export interface OKFValidateResult {
  concept_id: string;
  is_valid: boolean;
  is_special_non_okf: boolean;
  spec_errors: string[];
  warnings: string[];
  parsed_type?: string | null;
  parsed_title?: string | null;
  parsed_status: string;
  frontmatter: Record<string, unknown>;
}

export interface OKFImportPreview {
  job_id: string;
  filename: string;
  file_count: number;
  okf_count: number;
  special_count: number;
  valid_count: number;
  warning_count: number;
  error_count: number;
  entries: Array<{
    path: string;
    concept_id?: string | null;
    kind: string;
    concept_type?: string | null;
    title?: string | null;
    is_valid: boolean;
    spec_errors: string[];
    warnings: string[];
  }>;
  special_paths: string[];
}

export interface OKFImportCommit extends OKFImportPreview {
  bundle_id: string;
  imported_count: number;
  imported_concept_ids: string[];
}

// ---------------------------------------------------------------------------
// AI Agents & Human-in-the-Loop Approvals
// ---------------------------------------------------------------------------

export interface AgentToolDefinition {
  name: string;
  description: string;
  access_mode: 'read' | 'write';
  requires_approval: boolean;
}

export interface AgentApprovalItem {
  id: string;
  run_id: string;
  requested_by_user_id: string;
  action_type: string;
  title: string;
  summary: string;
  proposed_payload: Record<string, unknown>;
  status: 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled';
  decision_notes?: string | null;
  decided_at?: string | null;
  execution_result?: Record<string, unknown> | null;
  created_at: string;
}

export interface AgentRunSummary {
  id: string;
  task: string;
  mode: string;
  department_id?: string | null;
  status: 'queued' | 'running' | 'awaiting_approval' | 'completed' | 'failed' | 'cancelled';
  stop_reason?: string | null;
  max_steps: number;
  max_tool_calls: number;
  step_count: number;
  tool_call_count: number;
  final_answer?: string | null;
  evidence_status?: string | null;
  citations: CitationItem[];
  trace_summary: Record<string, unknown>;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface AgentRunDetail extends AgentRunSummary {
  steps: Array<{
    id: string;
    step_index: number;
    phase: string;
    title: string;
    thought_summary?: string | null;
    status: string;
    latency_ms?: number | null;
    metadata: Record<string, unknown>;
    created_at: string;
  }>;
  tool_calls: Array<{
    id: string;
    tool_name: string;
    access_mode: 'read' | 'write';
    requires_approval: boolean;
    arguments: Record<string, unknown>;
    result_summary: Record<string, unknown>;
    status: string;
    duration_ms?: number | null;
    error_message?: string | null;
    created_at: string;
  }>;
  approvals: AgentApprovalItem[];
  events: Array<{
    id: string;
    sequence_no: number;
    event_type: string;
    payload: Record<string, unknown>;
    created_at: string;
  }>;
}

// ---------------------------------------------------------------------------
// Retrieval Trace Explorer & Research Evaluation
// ---------------------------------------------------------------------------

export interface RetrievalStrategyInfo {
  id: string;
  name: string;
  stages: string[];
  description: string;
}

export interface RetrievalRunSummary {
  id: string;
  query: string;
  rewritten_query?: string | null;
  sub_queries: string[];
  strategy: string;
  top_k: number;
  candidate_count: number;
  selected_count: number;
  latency_ms: number;
  evidence_status?: string | null;
  stage_timings: Record<string, Record<string, unknown>>;
  created_at: string;
}

export interface RetrievalRunDetail extends RetrievalRunSummary {
  results: Array<{
    id: string;
    rank: number;
    source_kind: string;
    chunk_id?: string | null;
    document_id?: string | null;
    concept_pk_id?: string | null;
    title: string;
    section_heading?: string | null;
    page_number?: number | null;
    bm25_score: number;
    dense_score: number;
    rrf_score: number;
    rerank_score: number;
    okf_boost: number;
    graph_boost: number;
    final_score: number;
    selected_for_context: boolean;
    excerpt: string;
  }>;
  answer_preview?: string;
  abstained?: boolean;
  evidence_evaluation?: EvidenceEvaluationSummary;
}

export interface EvaluationRunSummary {
  id: string;
  name: string;
  dataset_name: string;
  dataset_size: number;
  strategies: string[];
  summary_metrics: Record<
    string,
    {
      recall_at_5: number;
      precision_at_5: number;
      mrr_at_5: number;
      ndcg_at_5: number;
      answer_keyword_coverage: number;
      citation_validity_rate: number;
      abstention_accuracy: number;
      mean_latency_ms: number;
    }
  >;
  duration_ms: number;
  created_at: string;
}
