from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.intelligence import KnowledgeEntity, KnowledgeRelationship
from app.models.okf import KnowledgeConcept, KnowledgeLink
from app.security.permissions import authorized_concept_predicate, get_authorized_document_ids
from app.security.rbac import CurrentUser


@dataclass
class GraphExplorationResult:
    seed_entities: List[Dict[str, Any]] = field(default_factory=list)
    entities: List[Dict[str, Any]] = field(default_factory=list)
    relationships: List[Dict[str, Any]] = field(default_factory=list)
    okf_links: List[Dict[str, Any]] = field(default_factory=list)
    shortest_path: List[str] = field(default_factory=list)
    connected_components: int = 0
    top_hubs: List[Dict[str, Any]] = field(default_factory=list)
    related_document_ids: List[str] = field(default_factory=list)


def explore_knowledge_graph(
    db: Session,
    current_user: CurrentUser,
    *,
    query: Optional[str] = None,
    seed_entity_id: Optional[str] = None,
    target_entity_id: Optional[str] = None,
    max_hops: int = 2,
    max_nodes: int = 40,
    department_id: Optional[str] = None,
) -> GraphExplorationResult:
    """
    Bounded permission-filtered knowledge graph exploration (1-2 hop BFS, shortest path,
    connected components, and OKF cross-links) using authorized documents and concepts only.
    """
    bounded_hops = max(1, min(max_hops, 2))
    auth_doc_ids = set(
        get_authorized_document_ids(db, current_user, department_id=department_id, only_indexed=False)
    )
    if not auth_doc_ids:
        return GraphExplorationResult()

    rels = list(
        db.scalars(
            select(KnowledgeRelationship)
            .options(
                selectinload(KnowledgeRelationship.source_entity),
                selectinload(KnowledgeRelationship.target_entity),
            )
            .where(
                KnowledgeRelationship.organization_id == current_user.organization_id,
                KnowledgeRelationship.source_document_id.in_(auth_doc_ids),
                KnowledgeRelationship.validation_status != "rejected",
            )
            .order_by(KnowledgeRelationship.confidence.desc())
            .limit(400)
        ).all()
    )

    graph = nx.Graph()
    entity_lookup: Dict[str, KnowledgeEntity] = {}
    edge_records: Dict[Tuple[str, str], List[KnowledgeRelationship]] = {}

    for r in rels:
        src = r.source_entity
        tgt = r.target_entity
        entity_lookup[src.id] = src
        entity_lookup[tgt.id] = tgt
        graph.add_node(src.id, name=src.name, entity_type=src.entity_type, confidence=src.confidence)
        graph.add_node(tgt.id, name=tgt.name, entity_type=tgt.entity_type, confidence=tgt.confidence)
        graph.add_edge(src.id, tgt.id, relationship_type=r.relationship_type, weight=r.confidence)
        pair = tuple(sorted((src.id, tgt.id)))
        edge_records.setdefault(pair, []).append(r)

    # Determine seed node IDs via explicit ID or text query terms
    seeds: List[str] = []
    if seed_entity_id and seed_entity_id in graph:
        seeds.append(seed_entity_id)

    if query and query.strip():
        q_tokens = [t.lower() for t in query.strip().split() if len(t) >= 2]
        scored: List[Tuple[float, str]] = []
        for eid, ent in entity_lookup.items():
            ename = ent.name.lower()
            hits = sum(1 for tok in q_tokens if tok in ename)
            if hits > 0:
                scored.append((hits + ent.confidence * 0.25, eid))
        scored.sort(key=lambda x: x[0], reverse=True)
        for _, eid in scored[:5]:
            if eid not in seeds:
                seeds.append(eid)

    # Fallback: pick top-degree hubs if no query match
    if not seeds and graph.number_of_nodes() > 0:
        hubs = sorted(graph.degree, key=lambda pair: pair[1], reverse=True)
        seeds = [eid for eid, _ in hubs[:3]]

    # Bounded BFS up to max_hops
    visited: Set[str] = set()
    queue: deque[Tuple[str, int]] = deque((sid, 0) for sid in seeds)
    for sid in seeds:
        visited.add(sid)

    while queue and len(visited) < max_nodes:
        curr, depth = queue.popleft()
        if depth >= bounded_hops:
            continue
        neighbors = sorted(
            graph.neighbors(curr),
            key=lambda nb: graph.degree(nb),
            reverse=True,
        )
        for nb in neighbors:
            if nb not in visited:
                visited.add(nb)
                queue.append((nb, depth + 1))
                if len(visited) >= max_nodes:
                    break

    # Shortest path if both seed and target exist
    shortest: List[str] = []
    if seeds and target_entity_id and target_entity_id in graph:
        try:
            path_ids = nx.shortest_path(graph, source=seeds[0], target=target_entity_id)
            visited.update(path_ids)
            shortest = [entity_lookup[nid].name for nid in path_ids if nid in entity_lookup]
        except nx.NetworkXNoPath:
            shortest = []

    sub_rels: List[KnowledgeRelationship] = []
    seen_rel_ids: Set[str] = set()
    related_doc_ids: List[str] = []
    for r in rels:
        if r.source_entity_id in visited and r.target_entity_id in visited:
            if r.id not in seen_rel_ids:
                seen_rel_ids.add(r.id)
                sub_rels.append(r)
                if r.source_document_id not in related_doc_ids:
                    related_doc_ids.append(r.source_document_id)

    # Pull authorized OKF links connected to matching concepts
    auth_concept_ids = list(
        db.scalars(
            select(KnowledgeConcept.id).where(
                authorized_concept_predicate(current_user, department_id=department_id)
            )
        ).all()
    )
    okf_links_out: List[Dict[str, Any]] = []
    if auth_concept_ids:
        auth_set = set(auth_concept_ids)
        concept_titles = dict(
            db.execute(
                select(KnowledgeConcept.id, KnowledgeConcept.title).where(
                    KnowledgeConcept.id.in_(auth_set)
                )
            ).all()
        )
        links = list(
            db.scalars(
                select(KnowledgeLink)
                .where(
                    KnowledgeLink.organization_id == current_user.organization_id,
                    KnowledgeLink.source_concept_pk_id.in_(auth_set),
                    KnowledgeLink.target_concept_pk_id.in_(auth_set),
                    KnowledgeLink.is_broken.is_(False),
                )
                .limit(50)
            ).all()
        )
        for ln in links:
            okf_links_out.append(
                {
                    "id": ln.id,
                    "source_concept_id": ln.source_concept_pk_id,
                    "source_title": concept_titles.get(ln.source_concept_pk_id, ""),
                    "target_concept_id": ln.target_concept_pk_id,
                    "target_title": concept_titles.get(ln.target_concept_pk_id, ln.resolved_concept_id or ""),
                    "link_type": ln.link_type,
                }
            )

    hub_list = [
        {
            "id": eid,
            "name": entity_lookup[eid].name,
            "entity_type": entity_lookup[eid].entity_type,
            "degree": int(deg),
        }
        for eid, deg in sorted(graph.degree, key=lambda x: x[1], reverse=True)[:8]
        if eid in entity_lookup
    ]

    return GraphExplorationResult(
        seed_entities=[
            {
                "id": eid,
                "name": entity_lookup[eid].name,
                "entity_type": entity_lookup[eid].entity_type,
            }
            for eid in seeds
            if eid in entity_lookup
        ],
        entities=[
            {
                "id": eid,
                "name": entity_lookup[eid].name,
                "entity_type": entity_lookup[eid].entity_type,
                "confidence": entity_lookup[eid].confidence,
                "validation_status": entity_lookup[eid].validation_status,
            }
            for eid in visited
            if eid in entity_lookup
        ],
        relationships=[
            {
                "id": r.id,
                "source_entity_id": r.source_entity_id,
                "source_entity_name": r.source_entity.name,
                "target_entity_id": r.target_entity_id,
                "target_entity_name": r.target_entity.name,
                "relationship_type": r.relationship_type,
                "source_document_id": r.source_document_id,
                "evidence_excerpt": r.evidence_excerpt,
                "confidence": r.confidence,
                "validation_status": r.validation_status,
            }
            for r in sub_rels[:120]
        ],
        okf_links=okf_links_out,
        shortest_path=shortest,
        connected_components=nx.number_connected_components(graph) if graph.number_of_nodes() else 0,
        top_hubs=hub_list,
        related_document_ids=related_doc_ids,
    )
