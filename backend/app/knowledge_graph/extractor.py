import re
from typing import List, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk
from app.models.evaluation import RelationshipSource
from app.models.intelligence import KnowledgeEntity, KnowledgeRelationship
from app.models.organization import Department

# Curated patterns for deterministic, provenance-preserving organizational KG extraction
ENTITY_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("Policy", re.compile(r"\b([A-Z][A-Za-z0-9 &/-]{2,60}\s+(?:Policy|Standard|Charter|Guideline|Framework))\b")),
    ("Process", re.compile(r"\b([A-Z][A-Za-z0-9 &/-]{2,60}\s+(?:Procedure|Workflow|Process|Protocol|Playbook))\b")),
    ("Regulation", re.compile(r"\b(ISO\s*27001|GDPR|SOC\s*2|HIPAA|NIST\s*[A-Z0-9-]*|PCI-DSS)\b")),
    ("Organizational_Role", re.compile(r"\b(CISO|CTO|CEO|HR\s+Manager|Department\s+Admin(?:istrator)?|Super\s+Admin(?:istrator)?|Security\s+Officer|Incident\s+Commander|Data\s+Protection\s+Officer|Line\s+Manager)\b")),
    ("System", re.compile(r"\b(KOGNIVARA|SIEM|IAM|VPN|ERP|HRMS|SSO|MFA|Active\s+Directory)\b")),
    ("Risk", re.compile(r"\b([A-Za-z0-9 /-]{3,40}\s+(?:Risk|Breach|Outage|Vulnerability|Non-Compliance|Leakage))\b", re.IGNORECASE)),
]


def _normalize_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _get_or_create_entity(
    db: Session,
    *,
    organization_id: str,
    department_id: str | None,
    source_document_id: str,
    name: str,
    entity_type: str,
    confidence: float,
) -> KnowledgeEntity:
    clean_name = re.sub(r"\s+", " ", name.strip())[:190]
    norm = _normalize_name(clean_name)
    existing = db.scalar(
        select(KnowledgeEntity).where(
            KnowledgeEntity.organization_id == organization_id,
            KnowledgeEntity.normalized_name == norm,
            KnowledgeEntity.entity_type == entity_type,
        )
    )
    if existing:
        return existing

    entity = KnowledgeEntity(
        organization_id=organization_id,
        department_id=department_id,
        source_document_id=source_document_id,
        name=clean_name,
        normalized_name=norm,
        entity_type=entity_type,
        confidence=confidence,
        validation_status="unverified",
    )
    db.add(entity)
    db.flush()
    return entity


def _infer_relation_type(sentence: str) -> str:
    s = sentence.lower()
    if any(k in s for k in ("supersede", "replaces", "previous version")):
        return "SUPERSEDES"
    if any(k in s for k in ("conflict", "contradict", "incompatible")):
        return "CONFLICTS_WITH"
    if any(k in s for k in ("depend", "requires", "prerequisite")):
        return "DEPENDS_ON"
    if any(k in s for k in ("implement", "enforce", "comply", "compliance")):
        return "IMPLEMENTS"
    if any(k in s for k in ("define", "establish", "specif", "govern")):
        return "DEFINES"
    if any(k in s for k in ("belong", "owned by", "managed by", "department")):
        return "BELONGS_TO"
    if any(k in s for k in ("refer", "cite", "see section")):
        return "REFERENCES"
    return "MENTIONS"


def extract_graph_for_document(db: Session, document: Document, chunks: List[DocumentChunk]) -> int:
    """
    Extract entities and provenance-backed relationships for a document's chunks.
    Replaces previous unverified auto-extracted edges from the same document on reprocess,
    while preserving human-verified edges.
    """
    # Clear old unverified relationships for this document so re-ingestion stays idempotent
    old_rels = db.scalars(
        select(KnowledgeRelationship).where(
            KnowledgeRelationship.source_document_id == document.id,
            KnowledgeRelationship.validation_status == "unverified",
        )
    ).all()
    for rel in old_rels:
        db.delete(rel)
    db.flush()

    # Ensure Document node & Department node exist
    doc_entity = _get_or_create_entity(
        db,
        organization_id=document.organization_id,
        department_id=document.department_id,
        source_document_id=document.id,
        name=document.title,
        entity_type="Document",
        confidence=0.98,
    )

    if document.department_id:
        dept = db.get(Department, document.department_id)
        if dept:
            dept_entity = _get_or_create_entity(
                db,
                organization_id=document.organization_id,
                department_id=document.department_id,
                source_document_id=document.id,
                name=dept.name,
                entity_type="Department",
                confidence=0.99,
            )
            db.add(
                KnowledgeRelationship(
                    organization_id=document.organization_id,
                    source_entity_id=doc_entity.id,
                    target_entity_id=dept_entity.id,
                    relationship_type="BELONGS_TO",
                    source_document_id=document.id,
                    source_chunk_id=chunks[0].id if chunks else None,
                    page_number=1,
                    section_heading="Document Metadata",
                    evidence_excerpt=f"Document '{document.title}' is assigned to department '{dept.name}'.",
                    confidence=0.98,
                    validation_status="verified",
                )
            )

    created_count = 0
    seen_edges: set[tuple[str, str, str]] = set()

    for chunk in chunks[:30]:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", chunk.content)
        for sent in sentences:
            s_clean = sent.strip()
            if len(s_clean) < 20:
                continue

            found_entities: List[KnowledgeEntity] = []
            for etype, pattern in ENTITY_PATTERNS:
                for match in pattern.findall(s_clean):
                    val = match if isinstance(match, str) else match[0]
                    val = val.strip(" .,:;")
                    if len(val) < 3 or _normalize_name(val) == _normalize_name(document.title):
                        continue
                    ent = _get_or_create_entity(
                        db,
                        organization_id=document.organization_id,
                        department_id=document.department_id,
                        source_document_id=document.id,
                        name=val,
                        entity_type=etype,
                        confidence=0.76,
                    )
                    if ent.id not in {e.id for e in found_entities}:
                        found_entities.append(ent)

            if not found_entities:
                continue

            rel_type = _infer_relation_type(s_clean)

            # Link Document -> extracted entity
            for target_ent in found_entities[:3]:
                edge_key = (doc_entity.id, target_ent.id, rel_type)
                if edge_key not in seen_edges:
                    seen_edges.add(edge_key)
                    rel_obj = KnowledgeRelationship(
                        organization_id=document.organization_id,
                        source_entity_id=doc_entity.id,
                        target_entity_id=target_ent.id,
                        relationship_type=rel_type,
                        source_document_id=document.id,
                        source_chunk_id=chunk.id,
                        page_number=chunk.page_number,
                        section_heading=chunk.section_heading,
                        evidence_excerpt=s_clean[:420],
                        confidence=0.74,
                        validation_status="unverified",
                    )
                    db.add(rel_obj)
                    db.flush()
                    db.add(
                        RelationshipSource(
                            relationship_id=rel_obj.id,
                            document_id=document.id,
                            chunk_id=chunk.id,
                            page_number=chunk.page_number,
                            evidence_excerpt=s_clean[:420],
                            confidence=0.74,
                        )
                    )
                    created_count += 1

            # Link co-occurring entities in the same sentence
            if len(found_entities) >= 2:
                e1, e2 = found_entities[0], found_entities[1]
                edge_key2 = (e1.id, e2.id, rel_type)
                if e1.id != e2.id and edge_key2 not in seen_edges:
                    seen_edges.add(edge_key2)
                    rel_obj2 = KnowledgeRelationship(
                        organization_id=document.organization_id,
                        source_entity_id=e1.id,
                        target_entity_id=e2.id,
                        relationship_type=rel_type,
                        source_document_id=document.id,
                        source_chunk_id=chunk.id,
                        page_number=chunk.page_number,
                        section_heading=chunk.section_heading,
                        evidence_excerpt=s_clean[:420],
                        confidence=0.68,
                        validation_status="unverified",
                    )
                    db.add(rel_obj2)
                    db.flush()
                    db.add(
                        RelationshipSource(
                            relationship_id=rel_obj2.id,
                            document_id=document.id,
                            chunk_id=chunk.id,
                            page_number=chunk.page_number,
                            evidence_excerpt=s_clean[:420],
                            confidence=0.68,
                        )
                    )
                    created_count += 1

    db.flush()
    return created_count
