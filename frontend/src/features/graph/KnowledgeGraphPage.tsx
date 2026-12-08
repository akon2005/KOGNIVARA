import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import cytoscape, { type Core } from 'cytoscape';
import {
  CheckCircle2,
  ExternalLink,
  GitFork,
  Maximize2,
  Minimize2,
  RotateCcw,
  Scan,
  XCircle,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { api } from '../../services/api';
import { useAuthStore } from '../../stores/authStore';
import type { KnowledgeEntity, KnowledgeRelationship } from '../../types/api';
import {
  Badge,
  Button,
  DataTable,
  Drawer,
  EmptyState,
  ErrorBanner,
  IconButton,
  Input,
  LoadingState,
  PageHeader,
  Panel,
  SearchInput,
  Select,
  StatusBadge,
  useToast,
  type Column,
} from '../../components/ui';
import { ENTITY_META, relationshipLabel } from './graphConfig';

type LayoutMode = 'cose' | 'concentric' | 'breadthfirst';

export const KnowledgeGraphPage: React.FC = () => {
  const queryClient = useQueryClient();
  const { activeDepartmentId, user, theme } = useAuthStore();
  const { showToast } = useToast();

  const [entityType, setEntityType] = useState('');
  const [relTypeFilter, setRelTypeFilter] = useState('');
  const [validationStatus, setValidationStatus] = useState('');
  const [search, setSearch] = useState('');
  const [layoutMode, setLayoutMode] = useState<LayoutMode>('cose');
  const [fullscreen, setFullscreen] = useState(false);

  const [selectedNode, setSelectedNode] = useState<KnowledgeEntity | null>(null);
  const [selectedRelId, setSelectedRelId] = useState<string | null>(null);
  const [previewDocId, setPreviewDocId] = useState<string | null>(null);
  const [exploreQuery, setExploreQuery] = useState('');
  const [exploreResult, setExploreResult] = useState<{
    seed_entities: Array<{ id: string; name: string; entity_type: string }>;
    entities: Array<{ id: string; name: string; entity_type: string }>;
    relationships: Array<{ id: string; source_entity_name: string; target_entity_name: string; relationship_type: string }>;
    okf_links: Array<{ id: string; source_title: string; target_title: string; link_type: string }>;
    connected_components: number;
    top_hubs: Array<{ id: string; name: string; entity_type: string; degree: number }>;
  } | null>(null);

  const containerRef = useRef<HTMLDivElement>(null);
  const cyRef = useRef<Core | null>(null);

  const { data, isLoading, error } = useQuery({
    queryKey: ['knowledge-graph', activeDepartmentId, entityType, validationStatus, search],
    queryFn: () =>
      api.getKnowledgeGraph({
        department_id: activeDepartmentId,
        entity_type: entityType || undefined,
        validation_status: validationStatus || undefined,
        search: search || undefined,
      }),
  });

  const { data: previewDoc, isLoading: previewLoading } = useQuery({
    queryKey: ['kg-doc-preview', previewDocId],
    queryFn: () => api.getDocumentPreview(previewDocId!),
    enabled: Boolean(previewDocId),
  });

  const reviewMutation = useMutation({
    mutationFn: (payload: {
      target_type: 'entity' | 'relationship';
      target_id: string;
      validation_status: 'verified' | 'rejected' | 'unverified';
    }) => api.reviewKnowledgeGraph(payload),
    onSuccess: (_, vars) => {
      queryClient.invalidateQueries({ queryKey: ['knowledge-graph'] });
      showToast(
        `${vars.target_type === 'entity' ? 'Entity' : 'Relationship'} marked as ${vars.validation_status}`,
        'success',
      );
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const exploreMutation = useMutation({
    mutationFn: () =>
      api.exploreKnowledgeGraph({
        query: exploreQuery.trim() || undefined,
        seed_entity_id: selectedNode?.id,
        max_hops: 2,
        department_id: activeDepartmentId,
      }),
    onSuccess: (res) => {
      setExploreResult(res);
      showToast(`Explored ${res.entities.length} connected entities (1-2 hops)`, 'info');
    },
    onError: (err: Error) => showToast(err.message, 'error'),
  });

  const filteredRelationships = useMemo(() => {
    const rels = data?.relationships || [];
    if (!relTypeFilter) return rels;
    return rels.filter((r) => r.relationship_type === relTypeFilter);
  }, [data?.relationships, relTypeFilter]);

  const filteredEntities = useMemo(() => {
    const all = data?.entities || [];
    if (!relTypeFilter) return all;
    const ids = new Set<string>();
    filteredRelationships.forEach((r) => {
      ids.add(r.source_entity_id);
      ids.add(r.target_entity_id);
    });
    return all.filter((e) => ids.has(e.id));
  }, [data?.entities, filteredRelationships, relTypeFilter]);

  const availableRelTypes = useMemo(() => {
    const set = new Set<string>();
    (data?.relationships || []).forEach((r) => set.add(r.relationship_type));
    return Array.from(set).sort();
  }, [data?.relationships]);

  const nodeConnections = useMemo(() => {
    if (!selectedNode) return [];
    return filteredRelationships.filter(
      (r) => r.source_entity_id === selectedNode.id || r.target_entity_id === selectedNode.id,
    );
  }, [selectedNode, filteredRelationships]);

  const selectedRel = useMemo(() => {
    if (selectedRelId) {
      return filteredRelationships.find((r) => r.id === selectedRelId) || null;
    }
    return null;
  }, [filteredRelationships, selectedRelId]);

  const canReview = user?.role === 'super_admin' || user?.role === 'department_admin';
  const hasFilters = Boolean(entityType || relTypeFilter || validationStatus || search);

  const fitWithClamp = useCallback((cy: Core) => {
    cy.fit(undefined, 54);
    if (cy.zoom() > 1.1) {
      cy.zoom(1.1);
      cy.center();
    }
  }, []);

  const focusEdgeInGraph = useCallback((relId: string) => {
    setSelectedRelId(relId);
    setSelectedNode(null);
    const cy = cyRef.current;
    if (!cy) return;
    const edge = cy.getElementById(relId);
    if (!edge || edge.empty()) return;
    cy.elements().addClass('dimmed').removeClass('highlighted');
    edge.removeClass('dimmed').addClass('highlighted');
    edge.connectedNodes().removeClass('dimmed').addClass('highlighted');
    containerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !filteredEntities.length) {
      cyRef.current?.destroy();
      cyRef.current = null;
      return;
    }

    const isDark =
      theme === 'dark' ||
      (theme === 'system' && window.matchMedia('(prefers-color-scheme: dark)').matches);

    const labelColor = isDark ? '#F2F4F7' : '#111315';
    const labelBg = isDark ? 'rgba(19, 21, 26, 0.92)' : 'rgba(255, 255, 255, 0.94)';
    const edgeColor = isDark ? '#545B6B' : '#9CA3B2';
    const selectedColor = isDark ? '#4EBA90' : '#1C6E52';
    const verifiedColor = isDark ? '#3EAF72' : '#1D7A4B';
    const conflictColor = isDark ? '#E06C60' : '#C43E32';

    const elements = [
      ...filteredEntities.map((ent) => {
        const meta = ENTITY_META[ent.entity_type] || {
          color: '#596375',
          shape: 'ellipse',
          label: ent.entity_type,
        };
        return {
          data: {
            id: ent.id,
            label: ent.name.length > 30 ? `${ent.name.slice(0, 28)}…` : ent.name,
            fullName: ent.name,
            entityType: ent.entity_type,
            color: meta.color,
            shape: meta.shape,
            validationStatus: ent.validation_status,
          },
        };
      }),
      ...filteredRelationships.map((rel) => ({
        data: {
          id: rel.id,
          source: rel.source_entity_id,
          target: rel.target_entity_id,
          label: relationshipLabel(rel.relationship_type),
          relationshipType: rel.relationship_type,
          validationStatus: rel.validation_status,
          isConflict: rel.relationship_type === 'CONFLICTS_WITH',
        },
      })),
    ];

    let isDestroyed = false;

    const cy = cytoscape({
      container: el,
      elements,
      minZoom: 0.35,
      maxZoom: 2.5,
      wheelSensitivity: 0.25,
      style: [
        {
          selector: 'node',
          style: {
            'background-color': 'data(color)',
            shape: 'data(shape)' as any,
            width: 42,
            height: 42,
            label: 'data(label)',
            color: labelColor,
            'font-size': 12,
            'font-family': 'Inter, sans-serif',
            'font-weight': 500,
            'text-wrap': 'wrap',
            'text-max-width': '135px',
            'text-valign': 'bottom',
            'text-margin-y': 7,
            'text-background-color': labelBg,
            'text-background-opacity': 1,
            'text-background-padding': '3px',
            'text-background-shape': 'roundrectangle',
            'border-width': 2,
            'border-color': isDark ? '#13151A' : '#FFFFFF',
            'transition-property': 'opacity, border-width, border-color, width, height',
            'transition-duration': 160,
          },
        },
        {
          selector: 'node:selected, node.highlighted',
          style: {
            width: 48,
            height: 48,
            'border-width': 3,
            'border-color': selectedColor,
            'font-weight': 600,
            'z-index': 20,
          },
        },
        {
          selector: 'edge',
          style: {
            width: 1.75,
            'curve-style': 'bezier',
            'target-arrow-shape': 'triangle',
            'target-arrow-color': edgeColor,
            'line-color': edgeColor,
            'arrow-scale': 0.9,
            label: 'data(label)',
            'font-size': 10.5,
            'font-family': 'Inter, sans-serif',
            color: isDark ? '#A0A7B4' : '#525866',
            'text-rotation': 'autorotate',
            'text-background-color': labelBg,
            'text-background-opacity': 0.95,
            'text-background-padding': '3px',
            opacity: 0.9,
          },
        },
        {
          selector: 'edge[validationStatus = "verified"]',
          style: {
            'line-color': verifiedColor,
            'target-arrow-color': verifiedColor,
            width: 2.2,
          },
        },
        {
          selector: 'edge[validationStatus = "unverified"]',
          style: {
            'line-style': 'dashed',
          },
        },
        {
          selector: 'edge[?isConflict]',
          style: {
            'line-color': conflictColor,
            'target-arrow-color': conflictColor,
            width: 2.5,
          },
        },
        {
          selector: 'edge:selected, edge.highlighted',
          style: {
            'line-color': selectedColor,
            'target-arrow-color': selectedColor,
            width: 3,
            opacity: 1,
            'z-index': 25,
          },
        },
        {
          selector: '.dimmed',
          style: {
            opacity: 0.16,
          },
        },
      ],
    });

    const layout = cy.layout({
      name: layoutMode,
      animate: false,
      padding: 48,
      ...(layoutMode === 'cose'
        ? {
            nodeRepulsion: () => 24000,
            idealEdgeLength: () => 175,
            nodeOverlap: 44,
            componentSpacing: 120,
            gravity: 0.25,
          }
        : {}),
    } as any);

    cy.on('layoutstop', () => {
      if (!isDestroyed) {
        fitWithClamp(cy);
      }
    });

    layout.run();

    cy.on('tap', 'node', (evt) => {
      const node = evt.target;
      const entity = filteredEntities.find((e) => e.id === node.id()) || null;
      setSelectedNode(entity);

      const hood = node.closedNeighborhood();
      cy.elements().addClass('dimmed').removeClass('highlighted');
      hood.removeClass('dimmed').addClass('highlighted');

      const connectedEdge = node.connectedEdges().first();
      setSelectedRelId(connectedEdge?.id() || null);
    });

    cy.on('tap', 'edge', (evt) => {
      const edge = evt.target;
      setSelectedRelId(edge.id());
      setSelectedNode(null);
      cy.elements().addClass('dimmed').removeClass('highlighted');
      edge.removeClass('dimmed').addClass('highlighted');
      edge.connectedNodes().removeClass('dimmed').addClass('highlighted');
    });

    cy.on('tap', (evt) => {
      if (evt.target === cy) {
        setSelectedNode(null);
        setSelectedRelId(null);
        cy.elements().removeClass('dimmed highlighted');
      }
    });

    cyRef.current = cy;

    return () => {
      isDestroyed = true;
      layout.stop();
      cy.stop(true, false);
      cy.removeAllListeners();
      cy.destroy();
      cyRef.current = null;
    };
  }, [filteredEntities, filteredRelationships, layoutMode, theme, fitWithClamp]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      if (cyRef.current) {
        cyRef.current.resize();
        fitWithClamp(cyRef.current);
      }
    }, 60);
    return () => window.clearTimeout(timer);
  }, [fullscreen, fitWithClamp]);

  const handleZoom = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({
      level: cy.zoom() * factor,
      renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 },
    });
  };

  const handleFit = () => {
    if (cyRef.current) fitWithClamp(cyRef.current);
  };

  const handleResetHighlight = () => {
    setSelectedNode(null);
    setSelectedRelId(null);
    cyRef.current?.elements().removeClass('dimmed highlighted');
  };

  const clearFilters = () => {
    setSearch('');
    setEntityType('');
    setRelTypeFilter('');
    setValidationStatus('');
  };

  const columns: Column<KnowledgeRelationship>[] = [
    {
      key: 'source',
      header: 'Source entity',
      render: (r) => <span className="font-medium text-[var(--ink)]">{r.source_entity_name}</span>,
    },
    {
      key: 'rel',
      header: 'Relationship',
      render: (r) => (
        <span
          title={r.relationship_type}
          className="tag"
        >
          {relationshipLabel(r.relationship_type)}
        </span>
      ),
    },
    {
      key: 'target',
      header: 'Target entity',
      render: (r) => <span className="font-medium text-[var(--ink)]">{r.target_entity_name}</span>,
    },
    {
      key: 'doc',
      header: 'Source document',
      hideBelow: 'md',
      render: (r) => <span className="text-[var(--ink-3)]">{r.source_document_title}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.validation_status} />,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="Intelligence"
        title="Knowledge Graph"
        description="Inspect entities, policy dependencies, and verified provenance links extracted from authorized documents."
        actions={
          <div className="flex items-center gap-2 text-xs">
            <span className="badge badge-neutral">
              Entities <strong className="mono text-[var(--ink)]">{filteredEntities.length}</strong>
            </span>
            <span className="badge badge-neutral">
              Connections <strong className="mono text-[var(--ink)]">{filteredRelationships.length}</strong>
            </span>
          </div>
        }
      />

      {/* Filter Bar */}
      <Panel bodyClassName="p-3 sm:p-3.5">
        <div className="flex flex-wrap items-center gap-2.5">
          <SearchInput
            value={search}
            onChange={setSearch}
            placeholder="Filter entities, relations, or evidence…"
            className="min-w-[200px] flex-1"
          />
          <Select
            aria-label="Entity type filter"
            value={entityType}
            onChange={(e) => setEntityType(e.target.value)}
            className="w-40"
          >
            <option value="">All entity types</option>
            {Object.entries(ENTITY_META).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Relationship type filter"
            value={relTypeFilter}
            onChange={(e) => setRelTypeFilter(e.target.value)}
            className="w-40"
          >
            <option value="">All relationships</option>
            {availableRelTypes.map((rt) => (
              <option key={rt} value={rt}>
                {relationshipLabel(rt)}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Validation state filter"
            value={validationStatus}
            onChange={(e) => setValidationStatus(e.target.value)}
            className="w-36"
          >
            <option value="">All states</option>
            <option value="verified">Verified</option>
            <option value="unverified">Unverified</option>
            <option value="rejected">Rejected</option>
          </Select>
          <Select
            aria-label="Graph layout"
            value={layoutMode}
            onChange={(e) => setLayoutMode(e.target.value as LayoutMode)}
            className="w-36"
          >
            <option value="cose">Force-directed</option>
            <option value="concentric">Concentric rings</option>
            <option value="breadthfirst">Hierarchy tree</option>
          </Select>
          {hasFilters && (
            <Button size="sm" variant="quiet" onClick={clearFilters}>
              Clear
            </Button>
          )}
        </div>
      </Panel>

      {error && <ErrorBanner message="Failed to load authorized knowledge graph." />}

      {/* 1-2 Hop Graph Exploration & OKF Cross-Links */}
      <Panel
        bodyClassName="p-3.5"
        title="Bounded 1–2 Hop Neighborhood Explorer"
        subtitle="Traverse entity hubs, connected components, and OKF concept cross-links within your authorized scope"
      >
        <div className="space-y-3 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <Input
              value={exploreQuery}
              onChange={(e) => setExploreQuery(e.target.value)}
              placeholder="Seed concept or entity (e.g., CISO, MFA, Incident Response)…"
              className="flex-1 min-w-[220px]"
            />
            <Button
              size="sm"
              variant="primary"
              loading={exploreMutation.isPending}
              onClick={() => exploreMutation.mutate()}
            >
              Explore 2-Hop Neighborhood
            </Button>
          </div>
          {exploreResult && (
            <div className="grid gap-3 md:grid-cols-3 rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 p-3">
              <div>
                <div className="mono-label">Top Hub Entities</div>
                <div className="mt-1 flex flex-wrap gap-1">
                  {exploreResult.top_hubs.slice(0, 5).map((h) => (
                    <Badge key={h.id} tone="info">
                      {h.name} ({h.degree})
                    </Badge>
                  ))}
                </div>
              </div>
              <div>
                <div className="mono-label">Neighborhood Paths ({exploreResult.relationships.length})</div>
                <div className="mt-1 space-y-0.5 text-[11px] text-[var(--ink-2)]">
                  {exploreResult.relationships.slice(0, 4).map((r) => (
                    <div key={r.id} className="truncate">
                      {r.source_entity_name} → {r.target_entity_name}
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <div className="mono-label">
                  Components: {exploreResult.connected_components} · OKF Links: {exploreResult.okf_links.length}
                </div>
                <div className="mt-1 space-y-0.5 text-[11px] text-[var(--ink-2)]">
                  {exploreResult.okf_links.slice(0, 3).map((ln) => (
                    <div key={ln.id} className="truncate">
                      {ln.source_title} → {ln.target_title}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </Panel>

      {/* Interactive Canvas + Side Provenance Inspector */}
      <div
        className={
          fullscreen
            ? 'fixed inset-0 z-50 grid gap-4 bg-[var(--app-bg)] p-4 lg:grid-cols-12'
            : 'grid gap-5 lg:grid-cols-12'
        }
      >
        <Panel
          className={`flex flex-col ${fullscreen ? 'lg:col-span-8 h-full' : 'lg:col-span-8'}`}
          bodyClassName="relative flex-1 p-0"
          title={
            <span className="flex items-center gap-2">
              <GitFork className="h-4 w-4 text-[var(--ink-2)]" />
              Relationship topology
            </span>
          }
          actions={
            <div className="flex items-center gap-1">
              <IconButton label="Zoom in" size="sm" onClick={() => handleZoom(1.2)}>
                <ZoomIn className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton label="Zoom out" size="sm" onClick={() => handleZoom(0.82)}>
                <ZoomOut className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton label="Fit graph to view" size="sm" onClick={handleFit}>
                <Scan className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton label="Reset selection" size="sm" onClick={handleResetHighlight}>
                <RotateCcw className="h-3.5 w-3.5" />
              </IconButton>
              <IconButton
                label={fullscreen ? 'Exit fullscreen' : 'Fullscreen graph'}
                size="sm"
                onClick={() => setFullscreen((v) => !v)}
              >
                {fullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
              </IconButton>
            </div>
          }
        >
          {isLoading ? (
            <div className="p-6">
              <LoadingState label="Loading knowledge graph…" rows={4} />
            </div>
          ) : filteredEntities.length === 0 ? (
            <EmptyState
              icon={<GitFork className="h-5 w-5" />}
              title="No matching graph entities"
              description="Adjust your search or filters, or upload indexed documents to extract knowledge entities."
              action={
                hasFilters ? (
                  <Button size="sm" onClick={clearFilters}>
                    Reset filters
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <div className="flex h-full flex-col">
              <div
                ref={containerRef}
                className={`graph-canvas-bg w-full ${
                  fullscreen ? 'flex-1 min-h-[400px]' : 'h-[420px] lg:h-[520px]'
                }`}
              />
              <div className="flex flex-wrap items-center gap-3 border-t border-[var(--line)] bg-[var(--surface-1)] px-4 py-2.5 text-[11px] text-[var(--ink-2)]">
                {Object.entries(ENTITY_META).map(([key, meta]) => (
                  <span key={key} className="inline-flex items-center gap-1.5">
                    <span className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: meta.color }} />
                    {meta.label}
                  </span>
                ))}
                <span className="ml-auto text-[var(--ink-3)]">
                  Dashed lines denote unverified relationships
                </span>
              </div>
            </div>
          )}
        </Panel>

        {/* Provenance Inspector */}
        <Panel
          title={selectedNode ? selectedNode.name : 'Provenance inspector'}
          subtitle={
            selectedNode
              ? `${ENTITY_META[selectedNode.entity_type]?.label || selectedNode.entity_type} · ${Math.round(selectedNode.confidence * 100)}% confidence`
              : 'Select a node or edge to inspect supporting evidence'
          }
          className={fullscreen ? 'lg:col-span-4 h-full overflow-y-auto' : 'lg:col-span-4'}
        >
          {selectedNode && (
            <div className="mb-4 space-y-2.5 rounded-md border border-[var(--line)] bg-[var(--surface-2)]/50 p-3 text-xs">
              <div className="flex items-center justify-between gap-2">
                <span className="mono-label">Selected entity</span>
                <StatusBadge status={selectedNode.validation_status} />
              </div>
              {nodeConnections.length > 0 && (
                <div className="space-y-1 border-t border-[var(--line)] pt-2">
                  <div className="text-[11px] font-medium text-[var(--ink-2)]">
                    Connected relationships ({nodeConnections.length})
                  </div>
                  <div className="max-h-32 space-y-1 overflow-y-auto">
                    {nodeConnections.map((conn) => (
                      <button
                        key={conn.id}
                        type="button"
                        onClick={() => setSelectedRelId(conn.id)}
                        className={`flex w-full items-center justify-between rounded px-2 py-1 text-left text-[11px] transition-colors ${
                          selectedRel?.id === conn.id
                            ? 'bg-[var(--surface-1)] font-medium text-[var(--ink)] border border-[var(--line)]'
                            : 'text-[var(--ink-2)] hover:bg-[var(--surface-1)]'
                        }`}
                      >
                        <span className="truncate">
                          {relationshipLabel(conn.relationship_type)}{' '}
                          {conn.source_entity_id === selectedNode.id
                            ? conn.target_entity_name
                            : conn.source_entity_name}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {!selectedRel ? (
            <EmptyState
              title="Nothing selected"
              description="Click any node or edge in the canvas, or select a row in the table below, to inspect its source passage."
            />
          ) : (
            <div className="space-y-4 text-xs">
              <div className="panel-flat space-y-1.5 p-3.5">
                <div className="font-semibold text-[var(--ink)]">{selectedRel.source_entity_name}</div>
                <div className="text-[11px] font-medium text-[var(--accent-ink)]">
                  {relationshipLabel(selectedRel.relationship_type)}
                </div>
                <div className="font-semibold text-[var(--ink)]">{selectedRel.target_entity_name}</div>
                <div className="mono pt-0.5 text-[10.5px] text-[var(--ink-3)]">
                  {selectedRel.relationship_type}
                </div>
              </div>

              <div className="space-y-1">
                <div className="mono-label">Source document</div>
                <div className="font-medium text-[var(--ink)]">{selectedRel.source_document_title}</div>
                <div className="text-[11px] text-[var(--ink-3)]">
                  {selectedRel.page_number ? `Page ${selectedRel.page_number}` : 'Section'} ·{' '}
                  {selectedRel.section_heading || 'General'}
                </div>
                <div className="flex items-center gap-2 pt-1.5">
                  <Button size="sm" onClick={() => setPreviewDocId(selectedRel.source_document_id)}>
                    Preview source
                  </Button>
                  <Link to={`/documents/${selectedRel.source_document_id}`} className="btn btn-sm btn-quiet">
                    Open document <ExternalLink className="h-3 w-3" />
                  </Link>
                </div>
              </div>

              <div className="space-y-1">
                <div className="mono-label">Supporting passage</div>
                <blockquote className="rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 p-3 text-[11.5px] leading-relaxed text-[var(--ink-2)]">
                  “{selectedRel.evidence_excerpt}”
                </blockquote>
              </div>

              <div className="flex items-center justify-between border-t border-[var(--line)] pt-3">
                <span className="text-[var(--ink-3)]">
                  Confidence:{' '}
                  <strong className="mono text-[var(--ink)]">
                    {Math.round(selectedRel.confidence * 100)}%
                  </strong>
                </span>
                <StatusBadge status={selectedRel.validation_status} />
              </div>

              {canReview && (
                <div className="flex gap-2 pt-1">
                  <Button
                    variant="primary"
                    size="sm"
                    className="flex-1"
                    loading={reviewMutation.isPending}
                    onClick={() =>
                      reviewMutation.mutate({
                        target_type: 'relationship',
                        target_id: selectedRel.id,
                        validation_status: 'verified',
                      })
                    }
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" /> Verify
                  </Button>
                  <Button
                    variant="danger"
                    size="sm"
                    className="flex-1"
                    loading={reviewMutation.isPending}
                    onClick={() =>
                      reviewMutation.mutate({
                        target_type: 'relationship',
                        target_id: selectedRel.id,
                        validation_status: 'rejected',
                      })
                    }
                  >
                    <XCircle className="h-3.5 w-3.5" /> Reject
                  </Button>
                </div>
              )}
            </div>
          )}
        </Panel>
      </div>

      {/* Connections Table */}
      <Panel
        title="Extracted connections"
        subtitle="Click any row to highlight it in the graph and inspect its source evidence"
        bodyClassName="p-0"
      >
        <DataTable
          columns={columns}
          rows={filteredRelationships.slice(0, 60)}
          rowKey={(r) => r.id}
          onRowClick={(r) => focusEdgeInGraph(r.id)}
        />
      </Panel>

      {/* Source Document Preview Drawer */}
      <Drawer
        open={Boolean(previewDocId)}
        onClose={() => setPreviewDocId(null)}
        title={previewDoc?.title || 'Source Document Preview'}
        subtitle={
          previewDoc ? `Version ${previewDoc.version_number} · ${previewDoc.file_type.toUpperCase()}` : undefined
        }
      >
        {previewLoading ? (
          <LoadingState label="Loading document content…" rows={3} />
        ) : previewDoc ? (
          <pre className="whitespace-pre-wrap rounded-md border border-[var(--line)] bg-[var(--surface-2)]/70 p-4 text-xs leading-relaxed text-[var(--ink-2)]">
            {previewDoc.extracted_text}
          </pre>
        ) : (
          <ErrorBanner message="Unable to load document preview." />
        )}
      </Drawer>
    </div>
  );
};
