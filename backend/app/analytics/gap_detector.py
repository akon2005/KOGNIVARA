import logging
from collections import Counter
from typing import List

import numpy as np
from sklearn.cluster import AgglomerativeClustering
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.assistant import Conversation, Message
from app.models.intelligence import KnowledgeGap
from app.rag.embeddings import get_embedding_service
from app.rag.query_understanding import extract_key_terms

logger = logging.getLogger(__name__)


def analyze_knowledge_gaps(db: Session, organization_id: str) -> List[KnowledgeGap]:
    """
    Detect recurring knowledge gaps from low-evidence / abstained user queries
    using semantic clustering (AgglomerativeClustering on cosine distance).
    Privacy note: Queries are aggregated at organization/department topic level
    without linking individual employees or scoring employee activity.
    """
    ast_stmt = (
        select(Message.conversation_id, Message.evidence_status, Message.abstained, Message.created_at)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Conversation.organization_id == organization_id,
            Message.role == "assistant",
            Message.evidence_status.in_(["insufficient", "partial", "conflicting"]),
        )
    )
    low_ast = db.execute(ast_stmt).all()
    if not low_ast:
        return []

    # Pair each low-evidence assistant response with its immediately preceding user prompt
    conv_ids = list({row[0] for row in low_ast})
    low_questions: List[tuple[str, str | None, str]] = []
    for cid in conv_ids:
        conv = db.get(Conversation, cid)
        msgs = db.scalars(
            select(Message).where(Message.conversation_id == cid).order_by(Message.created_at)
        ).all()
        for idx, m in enumerate(msgs):
            if m.role == "assistant" and (m.abstained or m.evidence_status in ("insufficient", "conflicting")):
                # Find preceding user message
                for prev in reversed(msgs[:idx]):
                    if prev.role == "user":
                        low_questions.append(
                            (prev.content, conv.department_filter_id if conv else None, m.evidence_status or "insufficient")
                        )
                        break

    if not low_questions:
        return []

    texts = [q[0] for q in low_questions]
    embed_svc = get_embedding_service()
    vecs = np.array(embed_svc.embed_texts(texts), dtype=np.float32)

    if len(texts) == 1:
        labels = np.array([0])
    else:
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms = np.where(norms > 1e-12, norms, 1.0)
        norm_vecs = vecs / norms
        sim_mat = np.clip(norm_vecs @ norm_vecs.T, -1.0, 1.0)
        dist_mat = np.maximum(0.0, 1.0 - sim_mat)
        clustering = AgglomerativeClustering(
            n_clusters=None,
            metric="precomputed",
            linkage="average",
            distance_threshold=0.45,
        )
        labels = clustering.fit_predict(dist_mat)

    clusters: dict[int, List[tuple[str, str | None, str]]] = {}
    for item, lbl in zip(low_questions, labels, strict=True):
        clusters.setdefault(int(lbl), []).append(item)

    created_or_updated: List[KnowledgeGap] = []
    existing_gaps = db.scalars(
        select(KnowledgeGap).where(KnowledgeGap.organization_id == organization_id)
    ).all()

    for items in clusters.values():
        questions = list(dict.fromkeys(it[0] for it in items))
        term_counts: Counter[str] = Counter()
        for q in questions:
            term_counts.update(extract_key_terms(q))
        top_terms = [t for t, _ in term_counts.most_common(6)]
        if not top_terms:
            continue

        topic_label = " ".join(top_terms[:3]).title()
        has_conflict = any(it[2] == "conflicting" for it in items)
        dept_counts = Counter(it[1] for it in items if it[1])
        primary_dept = dept_counts.most_common(1)[0][0] if dept_counts else None

        title = (
            f"Conflicting or Incomplete Guidance: {topic_label}"
            if has_conflict
            else f"Potential Knowledge Gap: {topic_label}"
        )

        # Match existing gap by keyword overlap to avoid duplicates
        matched_gap = None
        for g in existing_gaps:
            overlap = set(g.topic_keywords) & set(top_terms)
            if len(overlap) >= 2 or g.title.lower() == title.lower():
                matched_gap = g
                break

        confidence = min(0.95, round(0.55 + 0.1 * len(items), 2))
        evidence_summary = (
            f"Detected across {len(items)} low-evidence or conflicting query event(s). "
            f"Note: Absence from indexed documents indicates the knowledge base may be incomplete, "
            f"not necessarily that the organization lacks an offline policy."
        )

        if matched_gap:
            merged_qs = list(dict.fromkeys(list(matched_gap.related_questions) + questions))[:10]
            matched_gap.related_questions = merged_qs
            matched_gap.query_count = max(matched_gap.query_count, len(items))
            matched_gap.confidence = max(matched_gap.confidence, confidence)
            matched_gap.evidence_summary = evidence_summary
            created_or_updated.append(matched_gap)
        else:
            gap = KnowledgeGap(
                organization_id=organization_id,
                department_id=primary_dept,
                title=title[:235],
                description=(
                    f"Employees queried topics related to ({', '.join(top_terms[:5])}), "
                    "for which retrieved indexed documents had insufficient coverage or conflicting statements."
                ),
                topic_keywords=top_terms,
                related_questions=questions[:10],
                evidence_summary=evidence_summary,
                query_count=len(items),
                confidence=confidence,
                status="open",
                suggested_action=(
                    f"Review existing department documentation covering '{topic_label}' and upload or update an authoritative policy/procedure."
                ),
            )
            db.add(gap)
            created_or_updated.append(gap)

    db.flush()
    return created_or_updated
