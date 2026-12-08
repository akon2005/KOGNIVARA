import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Bookmark,
  Check,
  Copy,
  FileText,
  History,
  PanelLeftClose,
  PanelLeftOpen,
  PanelRightClose,
  PanelRightOpen,
  Plus,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { AssistantMessage, CitationItem, EvidenceEvaluationSummary } from '../../types/api';
import {
  Drawer,
  ErrorBanner,
  IconButton,
  Markdown,
  SearchInput,
  StatusBadge,
  useToast,
} from '../../components/ui';
import { CitationCard } from './CitationCard';

export const AssistantPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId } = useAuthStore();
  const { showToast } = useToast();
  const [searchParams] = useSearchParams();

  const [selectedConvId, setSelectedConvId] = useState<string | null>(null);
  const [convSearch, setConvSearch] = useState('');
  const [question, setQuestion] = useState('');
  const [retrievalMode, setRetrievalMode] = useState('hybrid_rerank');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [ratings, setRatings] = useState<Record<string, 1 | -1>>({});
  const [followups, setFollowups] = useState<string[]>([]);

  const [historyOpen, setHistoryOpen] = useState(true);
  const [mobileHistoryOpen, setMobileHistoryOpen] = useState(false);
  const [inspectorOpen, setInspectorOpen] = useState(true);
  const [mobileInspectorOpen, setMobileInspectorOpen] = useState(false);
  const [optionsOpen, setOptionsOpen] = useState(false);

  const [inspectedCitation, setInspectedCitation] = useState<CitationItem | null>(null);

  // Real SSE streaming state
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamPrompt, setStreamPrompt] = useState<string | null>(null);
  const [streamStage, setStreamStage] = useState<string | null>(null);
  const [streamBuffer, setStreamBuffer] = useState('');
  const [streamError, setStreamError] = useState<string | null>(null);
  const [latestEvaluation, setLatestEvaluation] = useState<EvidenceEvaluationSummary | null>(null);

  const threadEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (searchParams.get('new') === '1') {
      setSelectedConvId(null);
      setFollowups([]);
      setLatestEvaluation(null);
    }
  }, [searchParams]);

  const { data: conversations = [], isError: convListError } = useQuery({
    queryKey: ['conversations', convSearch],
    queryFn: () => api.listConversations(convSearch),
  });

  const { data: convDetail } = useQuery({
    queryKey: ['conversation', selectedConvId],
    queryFn: () => api.getConversation(selectedConvId!),
    enabled: Boolean(selectedConvId),
  });

  const { data: suggestionsData } = useQuery({
    queryKey: ['assistant-suggestions'],
    queryFn: api.getSuggestions,
  });

  const { data: previewDoc, isLoading: previewLoading } = useQuery({
    queryKey: ['assistant-doc-preview', inspectedCitation?.document_id],
    queryFn: () => api.getDocumentPreview(inspectedCitation!.document_id),
    enabled: Boolean(inspectedCitation?.document_id),
  });

  const messages = convDetail?.messages || [];

  useEffect(() => {
    threadEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages.length, streamBuffer]);

  const askQuestion = async (rawQuestion: string) => {
    const q = rawQuestion.trim();
    if (!q || isStreaming) return;
    setStreamError(null);
    setQuestion('');
    setIsStreaming(true);
    setStreamPrompt(q);
    setStreamStage('query_understanding');
    setStreamBuffer('');

    try {
      const res = await api.chatStream(
        {
          question: q,
          conversation_id: selectedConvId,
          department_id: activeDepartmentId,
          retrieval_mode: retrievalMode,
          top_k: 6,
        },
        {
          onStage: (st) => {
            if (st.stage) setStreamStage(st.stage);
          },
          onMeta: (meta) => {
            if (!selectedConvId && meta.conversation_id) {
              setSelectedConvId(meta.conversation_id);
            }
          },
          onToken: (delta) => {
            setStreamBuffer((prev) => prev + delta);
          },
        },
      );
      setSelectedConvId(res.conversation_id);
      setFollowups(res.suggested_followups);
      setLatestEvaluation(res.evidence_evaluation);
      await queryClient.invalidateQueries({ queryKey: ['conversations'] });
      await queryClient.invalidateQueries({ queryKey: ['conversation', res.conversation_id] });
      await queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
    } catch (err) {
      setStreamError(err instanceof Error ? err.message : 'Unable to complete retrieval');
    } finally {
      setIsStreaming(false);
      setStreamPrompt(null);
      setStreamStage(null);
      setStreamBuffer('');
    }
  };

  const deleteConvMutation = useMutation({
    mutationFn: (id: string) => api.deleteConversation(id),
    onSuccess: (_, id) => {
      if (selectedConvId === id) {
        setSelectedConvId(null);
        setFollowups([]);
        setLatestEvaluation(null);
      }
      queryClient.invalidateQueries({ queryKey: ['conversations'] });
      showToast('Conversation deleted', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const saveMsgMutation = useMutation({
    mutationFn: (id: string) => api.toggleSaveMessage(id),
    onSuccess: (res) => {
      if (selectedConvId) {
        queryClient.invalidateQueries({ queryKey: ['conversation', selectedConvId] });
      }
      showToast(res.is_saved ? 'Saved to bookmarks' : 'Removed bookmark', 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const feedbackMutation = useMutation({
    mutationFn: (payload: { message_id: string; rating: 1 | -1 }) => api.submitFeedback(payload),
    onSuccess: (_, vars) => {
      setRatings((prev) => ({ ...prev, [vars.message_id]: vars.rating }));
      queryClient.invalidateQueries({ queryKey: ['analytics-overview'] });
      showToast('Feedback saved', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const handleCopy = (msg: AssistantMessage) => {
    navigator.clipboard.writeText(msg.content);
    setCopiedId(msg.id);
    showToast('Answer copied', 'info');
    window.setTimeout(() => setCopiedId(null), 1800);
  };

  const startNewConversation = () => {
    setSelectedConvId(null);
    setFollowups([]);
    setLatestEvaluation(null);
    setMobileHistoryOpen(false);
  };

  const latestAssistantMsg = [...messages].reverse().find((m) => m.role === 'assistant');
  const activeCitations = latestAssistantMsg?.citations || [];

  const historyList = (
    <div className="flex h-full min-h-0 flex-col bg-[var(--surface-1)]">
      <div className="space-y-2 border-b border-[var(--line)] p-3">
        <button type="button" onClick={startNewConversation} className="btn btn-primary w-full">
          <Plus className="h-3.5 w-3.5" />
          New question
        </button>
        <SearchInput
          value={convSearch}
          onChange={setConvSearch}
          placeholder="Search conversations…"
          ariaLabel="Search conversation history"
        />
      </div>
      <div className="min-h-0 flex-1 space-y-0.5 overflow-y-auto p-2">
        {convListError ? (
          <div className="p-2 text-xs text-[var(--danger)]">Failed to load history.</div>
        ) : conversations.length === 0 ? (
          <div className="px-3 py-10 text-center text-xs text-[var(--ink-3)]">
            No conversations yet.
          </div>
        ) : (
          conversations.map((c) => {
            const active = selectedConvId === c.id;
            return (
              <div
                key={c.id}
                className={`group flex items-center gap-1 rounded-md px-2 py-1.5 text-xs transition-colors ${
                  active
                    ? 'bg-[var(--surface-2)] font-medium text-[var(--ink)]'
                    : 'text-[var(--ink-2)] hover:bg-[var(--surface-2)]/60'
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    setSelectedConvId(c.id);
                    setMobileHistoryOpen(false);
                  }}
                  className="min-w-0 flex-1 text-left"
                >
                  <div className="truncate">{c.title}</div>
                  <div className="text-[10.5px] text-[var(--ink-3)]">{c.message_count} messages</div>
                </button>
                <button
                  type="button"
                  onClick={() => deleteConvMutation.mutate(c.id)}
                  className="icon-btn icon-btn-sm opacity-60 transition-opacity group-hover:opacity-100 hover:text-[var(--danger)]"
                  aria-label={`Delete ${c.title}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  const inspectorBody = (
    <div className="space-y-4 text-xs">
      {latestEvaluation ? (
        <div className="panel-flat space-y-2.5 p-3.5">
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Evidence status</span>
            <StatusBadge status={latestEvaluation.status} />
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Term coverage</span>
            <span className="mono font-medium text-[var(--ink)]">
              {Math.round(latestEvaluation.coverage_ratio * 100)}%
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Top relevance</span>
            <span className="mono font-medium text-[var(--ink)]">{latestEvaluation.top_score.toFixed(3)}</span>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-[var(--ink-3)]">Authorized sources</span>
            <span className="mono font-medium text-[var(--ink)]">{latestEvaluation.source_count}</span>
          </div>
          {latestEvaluation.conflict_notes.length > 0 && (
            <div className="border-t border-[var(--line)] pt-2 text-[11px] text-[var(--warning)]">
              {latestEvaluation.conflict_notes[0]}
            </div>
          )}
        </div>
      ) : (
        <div className="panel-flat p-3.5 text-[11.5px] leading-relaxed text-[var(--ink-3)]">
          Ask a question to inspect retrieval confidence, coverage ratio, and cited passages.
        </div>
      )}

      <div className="space-y-2">
        <div className="mono-label">Cited sources ({activeCitations.length})</div>
        {activeCitations.length === 0 ? (
          <p className="text-[11px] text-[var(--ink-3)]">No citations in active response.</p>
        ) : (
          activeCitations.map((c, idx) => (
            <div
              key={c.chunk_id}
              className="rounded-md border border-[var(--line)] bg-[var(--surface-1)] p-3 space-y-1.5"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate font-medium text-[var(--ink)]">
                  [{idx + 1}] {c.document_title}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    setInspectedCitation(c);
                    setMobileInspectorOpen(false);
                  }}
                  className="shrink-0 text-[11px] font-medium text-[var(--accent-ink)] hover:underline"
                >
                  Inspect
                </button>
              </div>
              <div className="text-[10.5px] text-[var(--ink-3)]">
                {c.page_number ? `Page ${c.page_number}` : 'Section'} · {c.section_heading || 'General'}
              </div>
              <p className="line-clamp-3 text-[11px] leading-relaxed text-[var(--ink-2)]">{c.excerpt}</p>
            </div>
          ))
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 w-full overflow-hidden">
      {/* Desktop Conversation History */}
      {historyOpen && (
        <aside className="hidden w-[264px] shrink-0 border-r border-[var(--line)] md:block">
          {historyList}
        </aside>
      )}

      {/* Center Research Workspace */}
      <div className="flex min-w-0 flex-1 flex-col bg-[var(--app-bg)]">
        {/* Toolbar */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-[var(--line)] bg-[var(--surface-1)] px-4 py-2.5">
          <div className="flex items-center gap-2">
            <IconButton
              label="Open history"
              size="sm"
              onClick={() => setMobileHistoryOpen(true)}
              className="md:hidden"
            >
              <History className="h-4 w-4" />
            </IconButton>
            <IconButton
              label={historyOpen ? 'Hide history' : 'Show history'}
              size="sm"
              onClick={() => setHistoryOpen((v) => !v)}
              className="hidden md:inline-flex"
            >
              {historyOpen ? <PanelLeftClose className="h-4 w-4" /> : <PanelLeftOpen className="h-4 w-4" />}
            </IconButton>
            <h1 className="text-xs font-semibold text-[var(--ink)]">
              {convDetail?.title || 'Ask Knowledge'}
            </h1>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={() => setOptionsOpen((v) => !v)}
              aria-expanded={optionsOpen}
              className={`btn btn-sm ${optionsOpen ? 'btn-primary' : 'btn-quiet'}`}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Retrieval mode</span>
            </button>
            <IconButton
              label="Inspect sources"
              size="sm"
              onClick={() => setMobileInspectorOpen(true)}
              className="xl:hidden"
            >
              <FileText className="h-4 w-4" />
            </IconButton>
            <IconButton
              label={inspectorOpen ? 'Hide sources' : 'Show sources'}
              size="sm"
              onClick={() => setInspectorOpen((v) => !v)}
              className="hidden xl:inline-flex"
            >
              {inspectorOpen ? <PanelRightClose className="h-4 w-4" /> : <PanelRightOpen className="h-4 w-4" />}
            </IconButton>
          </div>
        </div>

        {optionsOpen && (
          <div className="shrink-0 border-b border-[var(--line)] bg-[var(--surface-2)]/70 px-4 py-2.5">
            <div className="flex flex-wrap items-center gap-3">
              <label htmlFor="retrieval-mode" className="text-[11.5px] font-medium text-[var(--ink-2)]">
                Strategy
              </label>
              <select
                id="retrieval-mode"
                value={retrievalMode}
                onChange={(e) => setRetrievalMode(e.target.value)}
                className="field h-8 w-auto py-0 text-xs"
              >
                <option value="hybrid_graph">Hybrid + OKF + Graph (recommended)</option>
                <option value="hybrid_okf">Hybrid + OKF Concepts</option>
                <option value="agentic_rag">Bounded Agentic RAG</option>
                <option value="hybrid_rerank">Hybrid + Rerank</option>
                <option value="hybrid">Hybrid (RRF fusion)</option>
                <option value="dense">Dense semantic</option>
                <option value="bm25">Keyword BM25</option>
              </select>
              <span className="text-[11px] text-[var(--ink-3)]">
                Only documents authorized for your role and selected department are searched.
              </span>
            </div>
          </div>
        )}

        {/* Thread Scroll Region */}
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-6 sm:px-6">
          <div className="mx-auto max-w-[740px] space-y-5">
            {messages.length === 0 && !isStreaming ? (
              <div className="py-10">
                <div className="mono-label mb-2">Knowledge Assistant</div>
                <h2 className="text-[1.4rem] font-semibold tracking-[-0.025em] text-[var(--ink)] sm:text-[1.6rem]">
                  Ask a question across your documents
                </h2>
                <p className="mt-2 max-w-xl text-[13px] leading-relaxed text-[var(--ink-2)]">
                  Responses are synthesized strictly from passages you are permitted to read, with clickable citations and transparent abstention when coverage is insufficient.
                </p>

                <div className="mt-6 grid gap-2.5 sm:grid-cols-2">
                  {(suggestionsData?.suggestions || []).map((s) => (
                    <button
                      key={s}
                      type="button"
                      onClick={() => askQuestion(s)}
                      className="panel flex items-start gap-2.5 p-3.5 text-left text-xs leading-relaxed text-[var(--ink-2)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--ink)]"
                    >
                      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-[var(--accent)]" />
                      <span>{s}</span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <>
                {messages.map((msg) => (
                  <div key={msg.id} className={msg.role === 'user' ? 'flex justify-end' : ''}>
                    {msg.role === 'user' ? (
                      <div className="max-w-xl rounded-xl rounded-br-sm border border-[var(--line)] bg-[var(--surface-2)] px-4 py-2.5 text-[13.5px] font-medium text-[var(--ink)]">
                        {msg.content}
                      </div>
                    ) : (
                      <article className="panel p-5 space-y-4">
                        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--line)] pb-3">
                          <div className="flex flex-wrap items-center gap-2">
                            {msg.evidence_status && <StatusBadge status={msg.evidence_status} />}
                            {msg.abstained && (
                              <span className="badge badge-danger">
                                <ShieldAlert className="h-3 w-3" /> Insufficient evidence
                              </span>
                            )}
                            {msg.latency_ms && (
                              <span className="mono text-[10.5px] text-[var(--ink-3)]">{msg.latency_ms} ms</span>
                            )}
                          </div>

                          <div className="flex items-center gap-0.5">
                            <IconButton label="Copy answer" size="sm" onClick={() => handleCopy(msg)}>
                              {copiedId === msg.id ? (
                                <Check className="h-3.5 w-3.5 text-[var(--success)]" />
                              ) : (
                                <Copy className="h-3.5 w-3.5" />
                              )}
                            </IconButton>
                            <IconButton
                              label={msg.is_saved ? 'Remove bookmark' : 'Bookmark answer'}
                              size="sm"
                              onClick={() => saveMsgMutation.mutate(msg.id)}
                              className={msg.is_saved ? 'text-[var(--accent-ink)]' : ''}
                            >
                              <Bookmark className="h-3.5 w-3.5" />
                            </IconButton>
                            <IconButton
                              label="Helpful"
                              size="sm"
                              onClick={() => feedbackMutation.mutate({ message_id: msg.id, rating: 1 })}
                              className={ratings[msg.id] === 1 ? 'text-[var(--success)] bg-[rgb(var(--success-rgb)/0.1)]' : ''}
                            >
                              <ThumbsUp className="h-3.5 w-3.5" />
                            </IconButton>
                            <IconButton
                              label="Needs improvement"
                              size="sm"
                              onClick={() => feedbackMutation.mutate({ message_id: msg.id, rating: -1 })}
                              className={ratings[msg.id] === -1 ? 'text-[var(--danger)] bg-[rgb(var(--danger-rgb)/0.1)]' : ''}
                            >
                              <ThumbsDown className="h-3.5 w-3.5" />
                            </IconButton>
                          </div>
                        </div>

                        <Markdown content={msg.content} />

                        {typeof msg.retrieval_metadata?.retrieval_run_id === 'string' && (
                          <div className="flex items-center justify-end text-[11px]">
                            <Link
                              to={`/rag-explorer?run=${msg.retrieval_metadata.retrieval_run_id}`}
                              className="text-[var(--accent)] hover:underline"
                            >
                              Inspect retrieval trace →
                            </Link>
                          </div>
                        )}

                        {msg.citations.length > 0 && (
                          <div className="space-y-2 border-t border-[var(--line)] pt-3">
                            <div className="mono-label">Sources ({msg.citations.length})</div>
                            <div className="grid grid-cols-1 gap-2">
                              {msg.citations.map((cit, idx) => (
                                <CitationCard
                                  key={`${msg.id}-${cit.chunk_id}`}
                                  citation={cit}
                                  index={idx}
                                  onInspect={(c) => setInspectedCitation(c)}
                                />
                              ))}
                            </div>
                          </div>
                        )}
                      </article>
                    )}
                  </div>
                ))}

                {isStreaming && (
                  <div className="space-y-4">
                    {streamPrompt && (
                      <div className="flex justify-end">
                        <div className="max-w-xl rounded-xl rounded-br-sm border border-[var(--line)] bg-[var(--surface-2)] px-4 py-2.5 text-[13.5px] font-medium text-[var(--ink)]">
                          {streamPrompt}
                        </div>
                      </div>
                    )}
                    <div className="panel p-5 space-y-3">
                      <div className="flex items-center gap-2.5 text-xs font-medium text-[var(--ink-2)]">
                        <span className="h-2 w-2 animate-pulse rounded-full bg-[var(--accent)]" />
                        {streamStage
                          ? `Executing stage: ${streamStage.replace(/_/g, ' ')}…`
                          : 'Searching authorized documents and verifying citations…'}
                      </div>
                      {streamBuffer && <Markdown content={streamBuffer} />}
                    </div>
                  </div>
                )}

                {streamError && <ErrorBanner message={streamError} />}
              </>
            )}
            <div ref={threadEndRef} />
          </div>
        </div>

        {/* Composer */}
        <div className="shrink-0 border-t border-[var(--line)] bg-[var(--surface-1)] px-4 py-3 sm:px-6">
          <div className="mx-auto max-w-[740px] space-y-2.5">
            {followups.length > 0 && !isStreaming && (
              <div className="flex flex-wrap gap-1.5">
                {followups.map((f) => (
                  <button
                    key={f}
                    type="button"
                    onClick={() => askQuestion(f)}
                    className="rounded-full border border-[var(--line)] bg-[var(--surface-2)]/70 px-3 py-1 text-[11px] text-[var(--ink-2)] transition-colors hover:border-[var(--line-strong)] hover:text-[var(--ink)]"
                  >
                    {f}
                  </button>
                ))}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                askQuestion(question);
              }}
              className="flex items-end gap-2 rounded-lg border border-[var(--line)] bg-[var(--surface-1)] p-1.5 shadow-[var(--shadow-soft)] focus-within:border-[var(--accent)]"
            >
              <textarea
                rows={1}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    askQuestion(question);
                  }
                }}
                placeholder="Ask a question across your documents… (Enter to send)"
                className="max-h-36 min-h-[36px] flex-1 resize-none bg-transparent px-2.5 py-1.5 text-sm outline-none placeholder:text-[var(--ink-3)]"
              />
              <button
                type="submit"
                disabled={isStreaming || !question.trim()}
                className="btn btn-primary"
              >
                <Send className="h-3.5 w-3.5" />
                <span>Ask</span>
              </button>
            </form>
          </div>
        </div>
      </div>

      {/* Desktop Sources Inspector */}
      {inspectorOpen && (
        <aside className="hidden w-[300px] shrink-0 flex-col border-l border-[var(--line)] bg-[var(--surface-1)] xl:flex">
          <div className="border-b border-[var(--line)] px-4 py-3">
            <div className="mono-label">Evidence inspector</div>
            <div className="mt-0.5 text-xs font-semibold text-[var(--ink)]">Source evaluation</div>
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto p-4">{inspectorBody}</div>
        </aside>
      )}

      {/* Mobile/Tablet Drawers for History & Inspector */}
      <Drawer
        open={mobileHistoryOpen}
        onClose={() => setMobileHistoryOpen(false)}
        title="Conversation history"
        width="max-w-xs"
      >
        <div className="-m-5 h-[calc(100%+2.5rem)]">{historyList}</div>
      </Drawer>

      <Drawer
        open={mobileInspectorOpen}
        onClose={() => setMobileInspectorOpen(false)}
        title="Evidence inspector"
        subtitle="Retrieval confidence & cited sources"
        width="max-w-sm"
      >
        {inspectorBody}
      </Drawer>

      {/* Source Passage & Document Preview Drawer */}
      <Drawer
        open={Boolean(inspectedCitation)}
        onClose={() => setInspectedCitation(null)}
        title={previewDoc?.title || inspectedCitation?.document_title || 'Source Preview'}
        subtitle={
          previewDoc
            ? `Version ${previewDoc.version_number} · ${previewDoc.file_type.toUpperCase()}`
            : undefined
        }
      >
        {previewLoading ? (
          <div className="py-8 text-center text-xs text-[var(--ink-3)]">Loading authorized document…</div>
        ) : previewDoc ? (
          <div className="space-y-4">
            {inspectedCitation && (
              <div className="rounded-md border border-[rgb(var(--accent-rgb)/0.3)] bg-[rgb(var(--accent-rgb)/0.08)] p-3.5 text-xs space-y-1">
                <div className="mono-label text-[var(--accent-ink)]">
                  Cited passage · {inspectedCitation.page_number ? `Page ${inspectedCitation.page_number}` : 'Section'}
                </div>
                <p className="leading-relaxed text-[var(--ink)] whitespace-pre-wrap">
                  “{inspectedCitation.excerpt}”
                </p>
              </div>
            )}
            <div className="flex items-center justify-between">
              <span className="badge badge-neutral">
                <FileText className="h-3 w-3" /> {previewDoc.chunks.length} chunks
              </span>
              <Link
                to={`/documents/${previewDoc.document_id}`}
                className="btn btn-sm btn-primary"
                onClick={() => setInspectedCitation(null)}
              >
                Open full document
              </Link>
            </div>
            <pre className="whitespace-pre-wrap rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 p-4 text-xs leading-relaxed text-[var(--ink-2)]">
              {previewDoc.extracted_text}
            </pre>
          </div>
        ) : (
          <ErrorBanner message="Unable to load document preview." />
        )}
      </Drawer>
    </div>
  );
};
