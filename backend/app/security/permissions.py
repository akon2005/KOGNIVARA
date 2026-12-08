from typing import Optional

from sqlalchemy import ColumnElement, and_, exists, or_, select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentPermission
from app.models.okf import KnowledgeBundle, KnowledgeConcept, KnowledgeSource
from app.security.rbac import CurrentUser


def authorized_document_predicate(
    current_user: CurrentUser,
    department_id: Optional[str] = None,
) -> ColumnElement[bool]:
    """
    Build the mandatory pre-retrieval SQL authorization predicate.
    Unauthorized documents are filtered out in SQL before any vector, BM25,
    graph, comparison, or report operation sees them.
    """
    base_conditions: list[ColumnElement[bool]] = [
        Document.organization_id == current_user.organization_id,
        Document.deleted_at.is_(None),
        Document.is_archived.is_(False),
    ]

    if department_id:
        base_conditions.append(Document.department_id == department_id)

    if current_user.is_super_admin:
        return and_(*base_conditions)

    explicit_grant_conditions: list[ColumnElement[bool]] = [
        DocumentPermission.user_id == current_user.id,
    ]
    if current_user.department_ids:
        explicit_grant_conditions.append(
            DocumentPermission.department_id.in_(current_user.department_ids)
        )

    explicit_grant_exists = exists(
        select(DocumentPermission.id).where(
            DocumentPermission.document_id == Document.id,
            or_(*explicit_grant_conditions),
        )
    )

    visibility_rules: list[ColumnElement[bool]] = [
        Document.visibility == "organization",
        Document.uploaded_by == current_user.id,
        explicit_grant_exists,
    ]

    if current_user.department_ids:
        visibility_rules.append(
            and_(
                Document.visibility == "department",
                Document.department_id.in_(current_user.department_ids),
            )
        )

    return and_(*base_conditions, or_(*visibility_rules))


def get_authorized_document_ids(
    db: Session,
    current_user: CurrentUser,
    department_id: Optional[str] = None,
    only_indexed: bool = False,
) -> list[str]:
    stmt = select(Document.id).where(authorized_document_predicate(current_user, department_id))
    if only_indexed:
        stmt = stmt.where(Document.processing_status == "indexed")
    return list(db.scalars(stmt).all())


def can_read_document(db: Session, current_user: CurrentUser, document: Document) -> bool:
    if document.organization_id != current_user.organization_id or document.deleted_at is not None:
        return False
    if current_user.is_super_admin:
        return True
    if document.visibility == "organization":
        return True
    if document.uploaded_by == current_user.id:
        return True
    if document.visibility == "department" and document.department_id in current_user.department_ids:
        return True

    grant_conditions = [DocumentPermission.user_id == current_user.id]
    if current_user.department_ids:
        grant_conditions.append(DocumentPermission.department_id.in_(current_user.department_ids))

    stmt = select(DocumentPermission.id).where(
        DocumentPermission.document_id == document.id,
        or_(*grant_conditions),
    )
    return db.scalar(stmt) is not None


def can_manage_document(db: Session, current_user: CurrentUser, document: Document) -> bool:
    if document.organization_id != current_user.organization_id or document.deleted_at is not None:
        return False
    if current_user.is_super_admin:
        return True
    if current_user.is_department_admin:
        if document.department_id in current_user.admin_department_ids:
            return True
        if document.department_id in current_user.department_ids and document.uploaded_by == current_user.id:
            return True
        return False
    # Check explicit write/admin grant or uploader ownership of restricted doc
    stmt = select(DocumentPermission.id).where(
        DocumentPermission.document_id == document.id,
        DocumentPermission.user_id == current_user.id,
        DocumentPermission.access_level.in_(["write", "admin"]),
    )
    return db.scalar(stmt) is not None


def _document_visibility_clause(current_user: CurrentUser) -> ColumnElement[bool]:
    explicit_grant_conditions: list[ColumnElement[bool]] = [
        DocumentPermission.user_id == current_user.id,
    ]
    if current_user.department_ids:
        explicit_grant_conditions.append(
            DocumentPermission.department_id.in_(current_user.department_ids)
        )

    explicit_grant_exists = exists(
        select(DocumentPermission.id).where(
            DocumentPermission.document_id == Document.id,
            or_(*explicit_grant_conditions),
        )
    )

    visibility_rules: list[ColumnElement[bool]] = [
        Document.visibility == "organization",
        Document.uploaded_by == current_user.id,
        explicit_grant_exists,
    ]
    if current_user.department_ids:
        visibility_rules.append(
            and_(
                Document.visibility == "department",
                Document.department_id.in_(current_user.department_ids),
            )
        )
    return or_(*visibility_rules)


def authorized_bundle_predicate(
    current_user: CurrentUser,
    department_id: Optional[str] = None,
) -> ColumnElement[bool]:
    base_conditions: list[ColumnElement[bool]] = [
        KnowledgeBundle.organization_id == current_user.organization_id,
        KnowledgeBundle.deleted_at.is_(None),
    ]
    if department_id:
        base_conditions.append(KnowledgeBundle.department_id == department_id)
    if current_user.is_super_admin:
        return and_(*base_conditions)

    vis_rules: list[ColumnElement[bool]] = [
        KnowledgeBundle.visibility == "organization",
        KnowledgeBundle.created_by == current_user.id,
    ]
    if current_user.department_ids:
        vis_rules.append(
            and_(
                KnowledgeBundle.visibility == "department",
                KnowledgeBundle.department_id.in_(current_user.department_ids),
            )
        )
    return and_(*base_conditions, or_(*vis_rules))


def authorized_concept_predicate(
    current_user: CurrentUser,
    department_id: Optional[str] = None,
    include_archived: bool = False,
) -> ColumnElement[bool]:
    base_conditions: list[ColumnElement[bool]] = [
        KnowledgeConcept.organization_id == current_user.organization_id,
        KnowledgeConcept.deleted_at.is_(None),
    ]
    if not include_archived:
        base_conditions.append(KnowledgeConcept.status != "archived")
    if department_id:
        base_conditions.append(KnowledgeConcept.department_id == department_id)
    if current_user.is_super_admin:
        return and_(*base_conditions)

    vis_rules: list[ColumnElement[bool]] = [
        KnowledgeConcept.visibility == "organization",
        KnowledgeConcept.created_by == current_user.id,
    ]
    if current_user.department_ids:
        vis_rules.append(
            and_(
                KnowledgeConcept.visibility == "department",
                KnowledgeConcept.department_id.in_(current_user.department_ids),
            )
        )

    # Prevent any concept backed by an unauthorized source document from surfacing
    unauthorized_source_exists = exists(
        select(KnowledgeSource.id)
        .join(Document, KnowledgeSource.document_id == Document.id)
        .where(
            KnowledgeSource.concept_pk_id == KnowledgeConcept.id,
            Document.organization_id == current_user.organization_id,
            Document.deleted_at.is_(None),
            ~_document_visibility_clause(current_user),
        )
    )
    return and_(*base_conditions, or_(*vis_rules), ~unauthorized_source_exists)


def can_read_concept(db: Session, current_user: CurrentUser, concept: KnowledgeConcept) -> bool:
    if concept.organization_id != current_user.organization_id or concept.deleted_at is not None:
        return False
    if current_user.is_super_admin:
        return True
    allowed_vis = (
        concept.visibility == "organization"
        or concept.created_by == current_user.id
        or (concept.visibility == "department" and concept.department_id in current_user.department_ids)
    )
    if not allowed_vis:
        return False

    linked_doc_ids = list(
        db.scalars(
            select(KnowledgeSource.document_id).where(
                KnowledgeSource.concept_pk_id == concept.id,
                KnowledgeSource.document_id.is_not(None),
            )
        ).all()
    )
    for doc_id in linked_doc_ids:
        doc = db.get(Document, doc_id)
        if doc is not None and doc.deleted_at is None and not can_read_document(db, current_user, doc):
            return False
    return True


def can_manage_concept(db: Session, current_user: CurrentUser, concept: KnowledgeConcept) -> bool:
    if concept.organization_id != current_user.organization_id or concept.deleted_at is not None:
        return False
    if current_user.is_super_admin:
        return True
    if current_user.is_department_admin:
        if concept.department_id and concept.department_id in current_user.admin_department_ids:
            return True
        if concept.created_by == current_user.id:
            return True
    return concept.created_by == current_user.id and can_read_concept(db, current_user, concept)
