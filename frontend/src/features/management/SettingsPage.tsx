import React, { useEffect, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Monitor, Moon, Sun } from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore, type ThemePreference } from '../../stores/authStore';
import {
  Button,
  Field,
  Input,
  Notice,
  PageHeader,
  Panel,
  Select,
  StatusBadge,
  Toggle,
  useToast,
} from '../../components/ui';

export const SettingsPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { user, theme, setTheme } = useAuthStore();
  const { showToast } = useToast();
  const isSuperAdmin = user?.role === 'super_admin';

  const { data: sysSettings } = useQuery({
    queryKey: ['system-settings'],
    queryFn: api.getSettings,
  });
  const { data: llmSettings } = useQuery({
    queryKey: ['llm-settings'],
    queryFn: api.getLlmSettings,
  });
  const { data: retrievalSettings } = useQuery({
    queryKey: ['retrieval-settings'],
    queryFn: api.getRetrievalSettings,
  });

  const [provider, setProvider] = useState('local_extractive');
  const [modelId, setModelId] = useState('gemini-2.5-flash');
  const [baseUrl, setBaseUrl] = useState('https://api.openai.com/v1');

  const [defaultStrategy, setDefaultStrategy] = useState('hybrid_okf');
  const [enableOkf, setEnableOkf] = useState(true);
  const [enableGraph, setEnableGraph] = useState(true);
  const [enableMmr, setEnableMmr] = useState(false);
  const [enableDecomp, setEnableDecomp] = useState(true);
  const [connResult, setConnResult] = useState<{ reachable: boolean; detail: string } | null>(null);

  const [chunkSize, setChunkSize] = useState(420);
  const [chunkOverlap, setChunkOverlap] = useState(64);
  const [rerankerEnabled, setRerankerEnabled] = useState(true);
  const [ocrEnabled, setOcrEnabled] = useState(true);
  const [retentionDays, setRetentionDays] = useState(365);

  useEffect(() => {
    if (llmSettings) {
      setProvider(String(llmSettings.active_provider || 'local_extractive'));
      setModelId(String(llmSettings.model_identifier || 'gemini-2.5-flash'));
      setBaseUrl(String(llmSettings.base_url || 'https://api.openai.com/v1'));
    }
  }, [llmSettings]);

  useEffect(() => {
    if (sysSettings) {
      setChunkSize(Number(sysSettings.chunk_size_tokens ?? 420));
      setChunkOverlap(Number(sysSettings.chunk_overlap_tokens ?? 64));
      setRerankerEnabled(Boolean(sysSettings.reranker_enabled ?? true));
      setOcrEnabled(Boolean(sysSettings.ocr_enabled ?? true));
      setRetentionDays(Number(sysSettings.retention_days ?? 365));
    }
  }, [sysSettings]);

  useEffect(() => {
    if (retrievalSettings) {
      setDefaultStrategy(String(retrievalSettings.default_strategy || 'hybrid_okf'));
      setEnableOkf(Boolean(retrievalSettings.enable_okf ?? true));
      setEnableGraph(Boolean(retrievalSettings.enable_graph ?? true));
      setEnableMmr(Boolean(retrievalSettings.enable_mmr ?? false));
      setEnableDecomp(Boolean(retrievalSettings.enable_query_decomposition ?? true));
    }
  }, [retrievalSettings]);

  const testConnMutation = useMutation({
    mutationFn: () =>
      api.testModelConnection({
        provider_name: provider,
        model_identifier: modelId,
        base_url: baseUrl,
      }),
    onSuccess: (res) => {
      setConnResult(res);
      showToast(res.detail, res.reachable ? 'success' : 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const saveRetrieval = useMutation({
    mutationFn: () =>
      api.updateRetrievalSettings({
        default_strategy: defaultStrategy,
        enable_okf: enableOkf,
        enable_graph: enableGraph,
        enable_mmr: enableMmr,
        enable_query_decomposition: enableDecomp,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['retrieval-settings'] });
      showToast('Advanced retrieval controls saved', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const saveLlm = useMutation({
    mutationFn: () =>
      api.updateLlmSettings({
        provider_name: provider,
        model_identifier: modelId,
        base_url: baseUrl,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['llm-settings'] });
      showToast('AI provider routing updated', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const saveSys = useMutation({
    mutationFn: () =>
      api.updateSettings({
        chunk_size_tokens: chunkSize,
        chunk_overlap_tokens: chunkOverlap,
        reranker_enabled: rerankerEnabled,
        ocr_enabled: ocrEnabled,
        retention_days: retentionDays,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['system-settings'] });
      showToast('Retrieval and retention settings saved', 'success');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const themeOptions: Array<{ value: ThemePreference; label: string; icon: React.ComponentType<{ className?: string }> }> = [
    { value: 'light', label: 'Light', icon: Sun },
    { value: 'dark', label: 'Dark', icon: Moon },
    { value: 'system', label: 'System default', icon: Monitor },
  ];

  return (
    <div className="max-w-3xl space-y-5">
      <PageHeader
        eyebrow="Management"
        title="Settings"
        description="Configure interface appearance, AI provider routing, chunking boundaries, and retention policy."
      />

      {/* Personal Workspace Appearance */}
      <Panel title="Appearance" subtitle="Choose your preferred workspace theme">
        <div className="grid gap-2.5 sm:grid-cols-3">
          {themeOptions.map((opt) => {
            const Icon = opt.icon;
            const active = theme === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setTheme(opt.value);
                  showToast(`Theme set to ${opt.label}`, 'info');
                }}
                className={`flex items-center gap-2.5 rounded-md border px-3.5 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-[var(--accent)] bg-[rgb(var(--accent-rgb)/0.08)] text-[var(--ink)]'
                    : 'border-[var(--line)] bg-[var(--surface-1)] text-[var(--ink-2)] hover:bg-[var(--surface-2)]'
                }`}
              >
                <Icon className={`h-4 w-4 ${active ? 'text-[var(--accent-ink)]' : 'text-[var(--ink-3)]'}`} />
                <span>{opt.label}</span>
              </button>
            );
          })}
        </div>
      </Panel>

      {!isSuperAdmin && (
        <Notice tone="info">
          System AI provider, indexing, and retention settings are read-only for your role. Contact a Super Administrator to change organization policies.
        </Notice>
      )}

      {/* LLM Provider Configuration */}
      <Panel
        title="AI provider configuration"
        subtitle="API credentials are read exclusively from backend environment variables"
      >
        <div className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-2">
            <div className="panel-flat flex items-center justify-between p-3">
              <span className="text-[var(--ink-2)]">Gemini API key (.env)</span>
              <StatusBadge
                status={llmSettings?.gemini_key_configured ? 'verified' : 'unverified'}
                label={llmSettings?.gemini_key_configured ? 'Configured' : 'Not set'}
              />
            </div>
            <div className="panel-flat flex items-center justify-between p-3">
              <span className="text-[var(--ink-2)]">OpenAI-compatible key (.env)</span>
              <StatusBadge
                status={llmSettings?.openai_key_configured ? 'verified' : 'unverified'}
                label={llmSettings?.openai_key_configured ? 'Configured' : 'Not set'}
              />
            </div>
          </div>

          {!llmSettings?.gemini_key_configured && !llmSettings?.openai_key_configured && (
            <Notice tone="info">
              No external LLM API key is set in the backend environment. KOGNIVARA runs honestly in{' '}
              <strong>Local Extractive Mode</strong> without simulating cloud generation.
            </Notice>
          )}

          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Active provider">
              <Select disabled={!isSuperAdmin} value={provider} onChange={(e) => setProvider(e.target.value)}>
                <option value="local_extractive">Local Extractive (Offline)</option>
                <option value="gemini">Google Gemini</option>
                <option value="openai_compatible">OpenAI-Compatible / vLLM</option>
              </Select>
            </Field>
            <Field label="Model identifier">
              <Input disabled={!isSuperAdmin} value={modelId} onChange={(e) => setModelId(e.target.value)} />
            </Field>
            <Field label="Base URL">
              <Input disabled={!isSuperAdmin} value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} />
            </Field>
          </div>

          {isSuperAdmin && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-[11px] text-[var(--ink-2)]">
                {connResult && (
                  <span className={connResult.reachable ? 'text-[var(--success)]' : 'text-[var(--warning)]'}>
                    {connResult.detail}
                  </span>
                )}
              </div>
              <div className="flex gap-2">
                <Button variant="secondary" loading={testConnMutation.isPending} onClick={() => testConnMutation.mutate()}>
                  Test Connection
                </Button>
                <Button variant="primary" loading={saveLlm.isPending} onClick={() => saveLlm.mutate()}>
                  Save provider routing
                </Button>
              </div>
            </div>
          )}
        </div>
      </Panel>

      {/* Ingestion & Retention */}
      <Panel title="Ingestion, retrieval & retention" subtitle="Pipeline parameters for document chunking and archival">
        <div className="space-y-4 text-xs">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Chunk size (tokens)">
              <Input
                disabled={!isSuperAdmin}
                type="number"
                min={100}
                max={2000}
                value={chunkSize}
                onChange={(e) => setChunkSize(Number(e.target.value))}
              />
            </Field>
            <Field label="Chunk overlap (tokens)">
              <Input
                disabled={!isSuperAdmin}
                type="number"
                min={0}
                max={400}
                value={chunkOverlap}
                onChange={(e) => setChunkOverlap(Number(e.target.value))}
              />
            </Field>
            <Field label="Retention policy (days)">
              <Input
                disabled={!isSuperAdmin}
                type="number"
                min={30}
                max={3650}
                value={retentionDays}
                onChange={(e) => setRetentionDays(Number(e.target.value))}
              />
            </Field>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <Toggle
              label="Cross-encoder reranking"
              description="Re-score retrieved candidates before synthesis"
              checked={rerankerEnabled}
              disabled={!isSuperAdmin}
              onChange={setRerankerEnabled}
            />
            <Toggle
              label="PDF OCR fallback"
              description="Extract scanned PDFs using RapidOCR when needed"
              checked={ocrEnabled}
              disabled={!isSuperAdmin}
              onChange={setOcrEnabled}
            />
          </div>

          <div className="panel-flat flex flex-wrap items-center justify-between gap-2 p-3 text-[11px] text-[var(--ink-2)]">
            <span>
              Embedding model:{' '}
              <code className="mono text-[var(--ink)]">{String(sysSettings?.embedding_model || 'all-MiniLM-L6-v2')}</code>
            </span>
            <span>
              Vector backend:{' '}
              <code className="mono text-[var(--ink)]">{String(sysSettings?.vector_backend || 'auto')}</code>
            </span>
          </div>

          {isSuperAdmin && (
            <div className="flex justify-end">
              <Button variant="primary" loading={saveSys.isPending} onClick={() => saveSys.mutate()}>
                Save system policy
              </Button>
            </div>
          )}
        </div>
      </Panel>

      {/* Hybrid RAG, OKF & Graph Pipeline Controls */}
      <Panel
        title="Hybrid RAG, OKF & Graph retrieval strategy"
        subtitle="Configure default retrieval stages, OKF enrichment, bounded 1–2 hop graph traversal, and MMR diversification"
      >
        <div className="space-y-4 text-xs">
          <Field label="Default retrieval strategy">
            <Select disabled={!isSuperAdmin} value={defaultStrategy} onChange={(e) => setDefaultStrategy(e.target.value)}>
              <option value="hybrid_graph">Hybrid + OKF + Graph (1–2 Hop)</option>
              <option value="hybrid_okf">Hybrid + OKF Enrichment</option>
              <option value="agentic_rag">Bounded Agentic RAG</option>
              <option value="hybrid_rerank">Hybrid + Rerank</option>
              <option value="hybrid">Hybrid RRF</option>
            </Select>
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Toggle
              label="OKF concept enrichment"
              description="Boost chunks linked to verified OKF concepts"
              checked={enableOkf}
              disabled={!isSuperAdmin}
              onChange={setEnableOkf}
            />
            <Toggle
              label="Graph 1–2 hop expansion"
              description="Surface cross-document related passages via KG edges"
              checked={enableGraph}
              disabled={!isSuperAdmin}
              onChange={setEnableGraph}
            />
            <Toggle
              label="MMR diversification"
              description="Reduce redundant multi-chunk overlap in top-k results"
              checked={enableMmr}
              disabled={!isSuperAdmin}
              onChange={setEnableMmr}
            />
            <Toggle
              label="Query decomposition"
              description="Split multi-clause comparison queries into sub-queries"
              checked={enableDecomp}
              disabled={!isSuperAdmin}
              onChange={setEnableDecomp}
            />
          </div>
          {isSuperAdmin && (
            <div className="flex justify-end">
              <Button variant="primary" loading={saveRetrieval.isPending} onClick={() => saveRetrieval.mutate()}>
                Save retrieval pipeline
              </Button>
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
};
