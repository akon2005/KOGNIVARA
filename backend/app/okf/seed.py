from datetime import datetime, timezone
from typing import Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document, DocumentChunk
from app.models.okf import KnowledgeConcept
from app.models.organization import Department, Organization, Role, User
from app.okf.concepts import ensure_default_bundle, upsert_okf_concept
from app.security.rbac import ROLE_SUPER_ADMIN, CurrentUser


def seed_demo_okf_knowledge(db: Session) -> Dict[str, int]:
    """
    Idempotently seed structured Open Knowledge Format (OKF v0.3) bundles & concepts
    grounded directly in existing indexed demo documents.
    """
    org = db.scalar(select(Organization).where(Organization.is_active.is_(True)).limit(1))
    if org is None:
        return {"bundles": 0, "concepts": 0}

    super_role = db.scalar(select(Role).where(Role.name == ROLE_SUPER_ADMIN))
    admin_user = None
    if super_role:
        admin_user = db.scalar(
            select(User).where(
                User.organization_id == org.id,
                User.role_id == super_role.id,
                User.deleted_at.is_(None),
            )
        )
    if admin_user is None:
        admin_user = db.scalar(select(User).where(User.organization_id == org.id, User.deleted_at.is_(None)))
    if admin_user is None:
        return {"bundles": 0, "concepts": 0}

    actor = CurrentUser(
        user=admin_user,
        role_name=ROLE_SUPER_ADMIN,
        organization_id=org.id,
        department_ids=[],
        admin_department_ids=[],
        permissions=set(),
    )

    depts = {d.code: d for d in db.scalars(select(Department).where(Department.organization_id == org.id)).all()}
    docs = {
        d.title: d
        for d in db.scalars(
            select(Document).where(Document.organization_id == org.id, Document.deleted_at.is_(None))
        ).all()
    }

    existing_count = len(
        list(db.scalars(select(KnowledgeConcept.id).where(KnowledgeConcept.organization_id == org.id)).all())
    )
    if existing_count >= 5:
        return {"bundles": 0, "concepts": 0}

    org_bundle = ensure_default_bundle(
        db,
        organization_id=org.id,
        created_by=admin_user.id,
        name="Enterprise Governance & Policy Core",
        visibility="organization",
    )
    it_dept = depts.get("IT")
    fin_dept = depts.get("FIN")

    it_bundle = (
        ensure_default_bundle(
            db,
            organization_id=org.id,
            created_by=admin_user.id,
            department_id=it_dept.id,
            name="IT Security & Incident Operations",
            visibility="department",
        )
        if it_dept
        else org_bundle
    )
    fin_bundle = (
        ensure_default_bundle(
            db,
            organization_id=org.id,
            created_by=admin_user.id,
            department_id=fin_dept.id,
            name="Finance & Procurement Controls",
            visibility="department",
        )
        if fin_dept
        else org_bundle
    )

    def _first_chunk_for(doc: Document | None) -> DocumentChunk | None:
        if doc is None:
            return None
        return db.scalar(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == doc.id, DocumentChunk.version_number == doc.current_version_number)
            .order_by(DocumentChunk.chunk_index)
        )

    now_iso = datetime.now(timezone.utc).isoformat()
    created = 0

    specs = [
        (
            org_bundle,
            "organization",
            None,
            "policies/employee-leave-entitlement",
            "Employee Leave Policy",
            "policy",
            "Annual, carry-forward, sick, and parental leave rules across the organization.",
            "---\n"
            "type: policy\n"
            "title: Employee Leave Entitlement Standard\n"
            "description: Official paid annual leave, carry-forward limit, and medical leave approval rules.\n"
            "status: stable\n"
            "tags:\n"
            "  - hr\n"
            "  - leave\n"
            "  - compliance\n"
            f"verified:\n  by: human:{admin_user.email}\n  at: {now_iso}\n"
            "stale_after: P180D\n"
            "---\n\n"
            "# Employee Leave Entitlement Standard\n\n"
            "Full-time employees accrue **20 days** of paid annual leave per year (max **10 days** carry-forward into Q1).\n"
            "Leave exceeding 3 consecutive days requires submission in HRMS at least **5 business days** in advance.\n\n"
            "Related controls: [Information Security Baseline](/controls/information-security-baseline.md).\n",
        ),
        (
            org_bundle,
            "organization",
            None,
            "controls/information-security-baseline",
            "Information Security Policy",
            "control",
            "Mandatory MFA, endpoint encryption, access review, and password security controls.",
            "---\n"
            "type: control\n"
            "title: Information Security Access & Encryption Baseline\n"
            "description: Enterprise authentication, encryption-at-rest, and quarterly RBAC review rules.\n"
            "status: stable\n"
            "tags:\n"
            "  - security\n"
            "  - iam\n"
            "  - encryption\n"
            f"verified:\n  by: human:{admin_user.email}\n  at: {now_iso}\n"
            "stale_after: P90D\n"
            "---\n\n"
            "# Information Security Access & Encryption Baseline\n\n"
            "All corporate accounts require phishing-resistant **MFA** and quarterly access recertification.\n"
            "Production datastores enforce AES-256 encryption at rest and TLS 1.3 in transit.\n\n"
            "Applies across all staff covered by [Employee Leave Entitlement Standard](/policies/employee-leave-entitlement.md).\n",
        ),
        (
            it_bundle,
            "department",
            it_dept.id if it_dept else None,
            "procedures/incident-reporting-sla",
            "IT Incident Response Procedure",
            "procedure",
            "Critical security incident reporting SLA (4-hour escalation) and containment workflow.",
            "---\n"
            "type: procedure\n"
            "title: IT Critical Incident Response & 4-Hour Escalation SLA\n"
            "description: Mandatory triage, CISO notification, and containment timeline for severity-1 IT incidents.\n"
            "status: stable\n"
            "tags:\n"
            "  - incident-response\n"
            "  - sla\n"
            "  - security\n"
            "generated: true\n"
            f"verified:\n  by: human:{admin_user.email}\n  at: {now_iso}\n"
            "stale_after: P90D\n"
            "x-sla-hours: 4\n"
            "---\n\n"
            "# IT Critical Incident Response & 4-Hour Escalation SLA\n\n"
            "Critical security incidents must be escalated to the IT Security Officer and CISO within **4 hours** of detection.\n"
            "Previous 24-hour notification policy is superseded.\n\n"
            "Replaces [Legacy 24-Hour Incident Notification Rule](/procedures/legacy-incident-sla-24h.md).\n",
        ),
        (
            it_bundle,
            "department",
            it_dept.id if it_dept else None,
            "procedures/legacy-incident-sla-24h",
            "IT Incident Response Procedure",
            "procedure",
            "Legacy 24-hour incident notification policy superseded by the 4-hour SLA.",
            "---\n"
            "type: procedure\n"
            "title: Legacy 24-Hour Incident Notification Rule\n"
            "status: deprecated\n"
            "superseded_by: /procedures/incident-reporting-sla.md\n"
            "tags:\n"
            "  - incident-response\n"
            "  - deprecated\n"
            "---\n\n"
            "# Legacy 24-Hour Incident Notification Rule\n\n"
            "Historical v1 procedure allowing 24 hours for critical incident escalation. Do not use.\n",
        ),
        (
            fin_bundle,
            "department",
            fin_dept.id if fin_dept else None,
            "policies/finance-procurement-approval",
            "Finance Confidential Procurement Controls",
            "decision",
            "Departmental procurement threshold approval rules and dual-signoff limits.",
            "---\n"
            "type: decision\n"
            "title: Finance Procurement Approval Thresholds\n"
            "description: Expenditure signoff hierarchy and vendor onboarding audit controls.\n"
            "status: draft\n"
            "tags:\n"
            "  - finance\n"
            "  - procurement\n"
            "generated: true\n"
            "verified:\n  by: agent:kognivara-candidate-extractor\n"
            "stale_after: P90D\n"
            "---\n\n"
            "# Finance Procurement Approval Thresholds\n\n"
            "Departmental expenditure exceeding audit thresholds requires Finance Controller signoff and vendor due diligence.\n",
        ),
    ]

    for bundle, vis, dept_id, cid, doc_title, _ctype, _desc, raw_md in specs:
        doc = docs.get(doc_title)
        chunk = _first_chunk_for(doc)
        src_links = (
            [
                {
                    "document_id": doc.id,
                    "document_version_id": chunk.version_id if chunk else None,
                    "chunk_id": chunk.id if chunk else None,
                    "source_title": doc.title,
                    "excerpt": chunk.content[:350] if chunk else (doc.description or ""),
                    "locator": f"v{doc.current_version_number}",
                    "confidence": 0.94,
                }
            ]
            if doc
            else []
        )
        upsert_okf_concept(
            db,
            bundle,
            actor,
            concept_id=cid,
            raw_markdown=raw_md,
            visibility=vis,
            department_id=dept_id,
            source_links=src_links,
            change_summary="Seeded realistic OKF v0.3 concept",
        )
        created += 1

    db.commit()
    return {"bundles": 3, "concepts": created}
