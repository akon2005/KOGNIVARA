import json
from datetime import datetime, timezone
from typing import Iterator, List

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.analytics.gap_detector import analyze_knowledge_gaps
from app.core.database import get_db
from app.models.assistant import Conversation, Feedback, Message, MessageCitation
from app.models.document import Document
from app.rag.pipeline import run_rag_pipeline
from app.schemas.assistant import (
    ChatRequest,
    ChatResponse,
    CitationItem,
    ConversationDetailResponse,
    ConversationSummaryResponse,
    ConversationUpdateRequest,
    EvidenceEvaluationSummary,
    FeedbackRequest,
    MessageResponse,
)
from app.security.rbac import CurrentUser, get_current_user

router = APIRouter(prefix="/assistant", tags=["Knowledge Assistant"])


def _serialize_message(msg: Message) -> MessageResponse:
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        rewritten_query=msg.rewritten_query,
        query_intent=msg.query_intent,
        evidence_status=msg.evidence_status,
        abstained=msg.abstained,
        is_saved=msg.is_saved,
        latency_ms=msg.latency_ms,
        retrieval_metadata=msg.retrieval_metadata or {},
        citations=[
            CitationItem(
                chunk_id=c.chunk_id,
                document_id=c.document_id,
                document_title=c.document_title,
                page_number=c.page_number,
                section_heading=c.section_heading,
                excerpt=c.excerpt,
                relevance_score=c.relevance_score,
                verified=c.verified,
            )
            for c in msg.citations
        ],
        created_at=msg.created_at,
    )


def _execute_chat(db: Session, current_user: CurrentUser, payload: ChatRequest) -> ChatResponse:
    if payload.conversation_id:
        conv = db.scalar(
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(
                Conversation.id == payload.conversation_id,
                Conversation.organization_id == current_user.organization_id,
                Conversation.user_id == current_user.id,
                Conversation.deleted_at.is_(None),
            )
        )
        if conv is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found or access denied",
            )
    else:
        conv = Conversation(
            organization_id=current_user.organization_id,
            user_id=current_user.id,
            title=payload.question.strip()[:80],
            department_filter_id=payload.department_id,
        )
        db.add(conv)
        db.flush()

    recent_turns = [m.content for m in getattr(conv, "messages", []) if m.role == "user"]

    user_msg = Message(
        conversation_id=conv.id,
        role="user",
        content=payload.question.strip(),
    )
    db.add(user_msg)
    db.flush()

    rag_res = run_rag_pipeline(
        db,
        current_user,
        payload.question,
        recent_user_turns=recent_turns,
        department_id=payload.department_id,
        category=payload.category,
        top_k=payload.top_k,
        retrieval_mode=payload.retrieval_mode,
        conversation_id=conv.id,
    )

    ast_msg = Message(
        conversation_id=conv.id,
        role="assistant",
        content=rag_res.answer,
        rewritten_query=rag_res.query_analysis.rewritten_query,
        query_intent=rag_res.query_analysis.intent,
        evidence_status=rag_res.evidence.status,
        abstained=rag_res.abstained,
        latency_ms=rag_res.latency_ms,
        retrieval_metadata={
            "provider": rag_res.provider_used,
            "model": rag_res.model_used,
            "retrieval_mode": payload.retrieval_mode,
            "retrieval_run_id": rag_res.retrieval_run_id,
            "sub_queries": rag_res.query_analysis.sub_queries or [],
            "stage_timings": rag_res.stage_timings,
            "corrective_pass_used": rag_res.corrective_pass_used,
            "retrieved_count": len(rag_res.retrieved_chunks),
            "invalid_citations_stripped": rag_res.invalid_citations_stripped,
            "follow_up_resolved": rag_res.query_analysis.follow_up_resolved,
        },
    )
    db.add(ast_msg)
    db.flush()

    for cit in rag_res.citations:
        db.add(
            MessageCitation(
                message_id=ast_msg.id,
                document_id=cit.document_id,
                chunk_id=cit.chunk_id,
                document_title=cit.document_title,
                page_number=cit.page_number,
                section_heading=cit.section_heading,
                excerpt=cit.excerpt,
                relevance_score=cit.relevance_score,
                verified=cit.verified,
            )
        )

    conv.updated_at = datetime.now(timezone.utc)
    db.flush()

    if rag_res.abstained or rag_res.evidence.status in ("insufficient", "conflicting"):
        try:
            analyze_knowledge_gaps(db, current_user.organization_id)
        except Exception:
            pass

    db.commit()

    # Reload messages with citations
    user_loaded = db.scalar(
        select(Message).options(selectinload(Message.citations)).where(Message.id == user_msg.id)
    )
    ast_loaded = db.scalar(
        select(Message).options(selectinload(Message.citations)).where(Message.id == ast_msg.id)
    )
    assert user_loaded is not None and ast_loaded is not None

    return ChatResponse(
        conversation_id=conv.id,
        conversation_title=conv.title,
        user_message=_serialize_message(user_loaded),
        assistant_message=_serialize_message(ast_loaded),
        evidence_evaluation=EvidenceEvaluationSummary(
            status=rag_res.evidence.status,
            top_score=rag_res.evidence.top_score,
            coverage_ratio=rag_res.evidence.coverage_ratio,
            conflict_detected=rag_res.evidence.conflict_detected,
            conflict_notes=rag_res.evidence.conflict_notes,
            missing_aspects=rag_res.evidence.missing_aspects,
            source_count=rag_res.evidence.source_count,
        ),
        suggested_followups=rag_res.suggested_followups,
    )


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    return _execute_chat(db, current_user, payload)


@router.post("/chat/stream")
def chat_stream(
    payload: ChatRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    result = _execute_chat(db, current_user, payload)

    def event_gen() -> Iterator[str]:
        rm = result.assistant_message.retrieval_metadata or {}
        stage_timings = rm.get("stage_timings") or {}
        for stage_key, stage_data in stage_timings.items():
            if isinstance(stage_data, dict):
                yield f"event: stage\ndata: {json.dumps({'stage': stage_key, **stage_data})}\n\n"

        meta = {
            "conversation_id": result.conversation_id,
            "conversation_title": result.conversation_title,
            "retrieval_run_id": rm.get("retrieval_run_id"),
            "evidence_evaluation": result.evidence_evaluation.model_dump(),
        }
        yield f"event: meta\ndata: {json.dumps(meta)}\n\n"

        # Stream grounded answer in readable word chunks
        text = result.assistant_message.content
        words = text.split(" ")
        step = 6
        for i in range(0, len(words), step):
            chunk = (" " if i > 0 else "") + " ".join(words[i : i + step])
            yield f"event: token\ndata: {json.dumps({'delta': chunk})}\n\n"

        yield f"event: done\ndata: {result.model_dump_json()}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.get("/conversations", response_model=List[ConversationSummaryResponse])
def list_conversations(
    search: str | None = Query(default=None),
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> List[ConversationSummaryResponse]:
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
            Conversation.deleted_at.is_(None),
        )
        .order_by(Conversation.updated_at.desc())
    )
    convs = db.scalars(stmt).all()
    if search:
        s = search.strip().lower()
        convs = [
            c
            for c in convs
            if s in c.title.lower() or any(s in m.content.lower() for m in c.messages)
        ]

    return [
        ConversationSummaryResponse(
            id=c.id,
            title=c.title,
            department_filter_id=c.department_filter_id,
            message_count=len(c.messages),
            created_at=c.created_at,
            updated_at=c.updated_at,
        )
        for c in convs
    ]


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages).selectinload(Message.citations))
        .where(
            Conversation.id == conversation_id,
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        department_filter_id=conv.department_filter_id,
        messages=[_serialize_message(m) for m in conv.messages],
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationSummaryResponse)
def rename_conversation(
    conversation_id: str,
    payload: ConversationUpdateRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationSummaryResponse:
    conv = db.scalar(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(
            Conversation.id == conversation_id,
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    conv.title = payload.title.strip()
    conv.updated_at = datetime.now(timezone.utc)
    db.commit()
    return ConversationSummaryResponse(
        id=conv.id,
        title=conv.title,
        department_filter_id=conv.department_filter_id,
        message_count=len(conv.messages),
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    conv = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
            Conversation.deleted_at.is_(None),
        )
    )
    if conv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    conv.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"status": "deleted"}


@router.post("/messages/{message_id}/save")
def toggle_save_message(
    message_id: str,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    msg = db.scalar(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Message.id == message_id,
            Conversation.user_id == current_user.id,
        )
    )
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    msg.is_saved = not msg.is_saved
    db.commit()
    return {"is_saved": msg.is_saved}


@router.post("/feedback")
def submit_feedback(
    payload: FeedbackRequest,
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    if payload.rating not in (-1, 1):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Rating must be 1 or -1")

    msg = db.scalar(
        select(Message)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(
            Message.id == payload.message_id,
            Conversation.organization_id == current_user.organization_id,
            Conversation.user_id == current_user.id,
        )
    )
    if msg is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")

    fb = Feedback(
        organization_id=current_user.organization_id,
        message_id=msg.id,
        user_id=current_user.id,
        rating=payload.rating,
        category=payload.category,
        comment=payload.comment,
    )
    db.add(fb)
    db.commit()
    return {"status": "recorded", "feedback_id": fb.id}


@router.get("/suggestions")
def suggested_questions(
    current_user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, List[str]]:
    # Generate suggestions from titles of documents the user is actually authorized to see
    from app.security.permissions import authorized_document_predicate

    docs = db.scalars(
        select(Document)
        .where(authorized_document_predicate(current_user), Document.processing_status == "indexed")
        .limit(6)
    ).all()
    prompts = [
        "What is the organization's leave policy and approval workflow?",
        "Which departments have documented procedures for incident management?",
        "Compare the latest and previous versions of our information security policy.",
        "Summarize the major operational risks and mitigation controls.",
    ]
    if docs:
        prompts.append(f"What are the key requirements stated in {docs[0].title}?")
    return {"suggestions": prompts[:5]}
