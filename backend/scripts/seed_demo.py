"""
Seed realistic synthetic demonstration data for KOGNIVARA.
All seeded documents are clearly flagged with `is_demo=True`.
"""
import io
import os
import sys
from pathlib import Path

# Ensure backend root is on sys.path
BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.environ.setdefault("KOGNIVARA_OFFLINE_EMBEDDINGS", "1")

import docx
import openpyxl
import pymupdf
from sqlalchemy import select

from app.core.database import SessionLocal
from app.ingestion.pipeline import process_document_version
from app.ingestion.storage import get_storage_backend
from app.ingestion.validator import validate_upload
from app.models import (
    Conversation,
    Department,
    Document,
    DocumentPermission,
    DocumentTag,
    DocumentVersion,
    IngestionJob,
    KnowledgeGap,
    Message,
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    UserDepartmentMembership,
)
from app.security.auth import hash_password


def _make_pdf_bytes(title: str, sections: list[tuple[str, str]]) -> bytes:
    doc = pymupdf.open()
    for heading, body in sections:
        page = doc.new_page()
        page.insert_text((50, 60), title, fontsize=14, fontname="helv")
        page.insert_text((50, 92), heading, fontsize=12, fontname="helv")
        rect = pymupdf.Rect(50, 115, 545, 760)
        page.insert_textbox(rect, body, fontsize=10, fontname="helv")
    buf = doc.tobytes()
    doc.close()
    return buf


def _make_docx_bytes(title: str, sections: list[tuple[str, str]]) -> bytes:
    d = docx.Document()
    d.add_heading(title, level=0)
    for heading, body in sections:
        d.add_heading(heading, level=1)
        for para in body.split("\n\n"):
            d.add_paragraph(para.strip())
    bio = io.BytesIO()
    d.save(bio)
    return bio.getvalue()


def _make_xlsx_bytes(sheet_name: str, headers: list[str], rows: list[list[str]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name
    ws.append(headers)
    for r in rows:
        ws.append(r)
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def seed() -> None:
    db = SessionLocal()
    try:
        org = db.scalar(select(Organization).where(Organization.slug == "kognivara-demo"))
        if org:
            print("Demo organization already exists. Skipping duplicate seed.")
            return

        org = Organization(
            name="Kognivara Research Enterprise (Demo)",
            slug="kognivara-demo",
            domain="kognivara.org",
            is_active=True,
        )
        db.add(org)
        db.flush()

        # Roles & Permissions
        perm_defs = [
            ("documents:read", "documents", "read"),
            ("documents:write", "documents", "write"),
            ("documents:manage", "documents", "manage"),
            ("assistant:query", "assistant", "query"),
            ("kg:read", "knowledge_graph", "read"),
            ("kg:review", "knowledge_graph", "review"),
            ("gaps:read", "knowledge_gaps", "read"),
            ("gaps:review", "knowledge_gaps", "review"),
            ("reports:generate", "reports", "generate"),
            ("users:manage", "users", "manage"),
            ("departments:manage", "departments", "manage"),
            ("audit:read", "audit", "read"),
            ("settings:manage", "settings", "manage"),
        ]
        perm_map: dict[str, Permission] = {}
        for code, res, act in perm_defs:
            p = db.scalar(select(Permission).where(Permission.code == code))
            if not p:
                p = Permission(code=code, resource=res, action=act, description=f"{act} {res}")
                db.add(p)
                db.flush()
            perm_map[code] = p

        role_specs = {
            "super_admin": ("Super Administrator", "Full organizational administration", list(perm_map.keys())),
            "department_admin": (
                "Department Administrator",
                "Department knowledge and member administration",
                [
                    "documents:read", "documents:write", "documents:manage",
                    "assistant:query", "kg:read", "kg:review", "gaps:read",
                    "gaps:review", "reports:generate", "users:manage",
                ],
            ),
            "employee": (
                "Employee",
                "Authorized knowledge retrieval, preview, comparison, and reporting",
                ["documents:read", "documents:write", "assistant:query", "kg:read", "gaps:read", "reports:generate"],
            ),
        }
        role_map: dict[str, Role] = {}
        for rname, (dname, desc, p_codes) in role_specs.items():
            role = db.scalar(select(Role).where(Role.name == rname))
            if not role:
                role = Role(name=rname, display_name=dname, description=desc)
                db.add(role)
                db.flush()
                for pc in p_codes:
                    db.add(RolePermission(role_id=role.id, permission_id=perm_map[pc].id))
                db.flush()
            role_map[rname] = role

        # Departments
        dept_specs = [
            ("Human Resources", "HR", "People operations, leave policies, onboarding, and compliance"),
            ("Information Technology", "IT", "Information security, incident response, infrastructure, and IAM"),
            ("Finance", "FIN", "Procurement, expense governance, budgeting, and audit controls"),
            ("Operations", "OPS", "Annual operational performance, SLAs, and business continuity"),
            ("Research and Development", "RND", "Engineering guidelines, AI evaluation, and technical architecture"),
        ]
        dept_map: dict[str, Department] = {}
        for name, code, desc in dept_specs:
            d = Department(organization_id=org.id, name=name, code=code, description=desc, is_active=True)
            db.add(d)
            db.flush()
            dept_map[code] = d

        # Users (demo accounts)
        demo_pw = hash_password("Kognivara@2026")
        users_spec = [
            ("admin@kognivara.org", "Dr. Aarav Mehta", "Chief Knowledge Officer", "super_admin", ["HR", "IT", "FIN", "OPS", "RND"], ["HR", "IT", "FIN", "OPS", "RND"]),
            ("it.admin@kognivara.org", "Priya Nair", "IT Security Lead", "department_admin", ["IT"], ["IT"]),
            ("hr.admin@kognivara.org", "Rohan Kapoor", "HR Director", "department_admin", ["HR"], ["HR"]),
            ("employee.it@kognivara.org", "Ananya Sharma", "Site Reliability Engineer", "employee", ["IT"], []),
            ("employee.hr@kognivara.org", "Vikram Joshi", "People Operations Specialist", "employee", ["HR"], []),
            ("employee.fin@kognivara.org", "Meera Iyer", "Financial Analyst", "employee", ["FIN"], []),
        ]
        user_map: dict[str, User] = {}
        for email, full_name, title, rname, dept_codes, admin_codes in users_spec:
            u = User(
                organization_id=org.id,
                role_id=role_map[rname].id,
                email=email,
                full_name=full_name,
                job_title=title,
                hashed_password=demo_pw,
                is_active=True,
            )
            db.add(u)
            db.flush()
            for idx, dc in enumerate(dept_codes):
                db.add(
                    UserDepartmentMembership(
                        user_id=u.id,
                        department_id=dept_map[dc].id,
                        is_department_admin=(dc in admin_codes),
                        is_primary=(idx == 0),
                    )
                )
            user_map[email] = u

        db.commit()

        # Synthetic Demo Documents across formats
        storage = get_storage_backend()

        def create_and_ingest(
            *,
            title: str,
            description: str,
            category: str,
            dept_code: str | None,
            visibility: str,
            uploader_email: str,
            filename: str,
            content_bytes: bytes,
            tags: list[str],
            versions: list[tuple[str, bytes, str]] | None = None,
        ) -> Document:
            uploader = user_map[uploader_email]
            dept_id = dept_map[dept_code].id if dept_code else None
            doc = Document(
                organization_id=org.id,
                department_id=dept_id,
                uploaded_by=uploader.id,
                title=title,
                description=description,
                category=category,
                visibility=visibility,
                processing_status="pending",
                current_version_number=1,
                is_demo=True,
            )
            db.add(doc)
            db.flush()
            for tg in tags:
                db.add(DocumentTag(document_id=doc.id, tag=tg))

            all_vers = [(filename, content_bytes, "Initial release")]
            if versions:
                all_vers.extend(versions)

            for v_idx, (fn, raw, summary) in enumerate(all_vers, start=1):
                val = validate_upload(fn, raw)
                skey = storage.save_bytes(org.id, doc.id, v_idx, fn, raw)
                doc.current_version_number = v_idx
                ver = DocumentVersion(
                    document_id=doc.id,
                    uploaded_by=uploader.id,
                    version_number=v_idx,
                    original_filename=fn,
                    file_type=val.file_type,
                    mime_type=val.mime_type,
                    file_size_bytes=val.size_bytes,
                    sha256_hash=val.sha256_hash,
                    storage_key=skey,
                    change_summary=summary,
                )
                db.add(ver)
                db.flush()
                db.add(IngestionJob(document_id=doc.id, version_id=ver.id, status="queued"))
                db.commit()
                process_document_version(db, doc.id, ver.id)

            return doc

        # 1. Employee Leave Policy (Org-wide DOCX)
        leave_docx = _make_docx_bytes(
            "Employee Leave Policy (Demo)",
            [
                (
                    "1. Annual & Earned Leave Entitlement",
                    "Full-time employees accrue 20 days of paid annual leave per calendar year, credited monthly. "
                    "Unused annual leave up to 10 days may be carried forward into Q1 of the following year.\n\n"
                    "Employees must submit leave requests in the HRMS portal at least 5 business days in advance for "
                    "leave exceeding 3 consecutive days. Line Manager approval is mandatory before travel booking.",
                ),
                (
                    "2. Sick, Parental & Emergency Leave",
                    "Employees receive 12 days of paid sick leave annually. Absences exceeding 3 consecutive working days "
                    "require a registered medical certificate uploaded to HRMS.\n\n"
                    "Primary caregivers are entitled to 26 weeks of paid parental leave; secondary caregivers receive 4 weeks.",
                ),
            ],
        )
        create_and_ingest(
            title="Employee Leave Policy",
            description="Organization-wide annual, sick, and parental leave policy and approval rules.",
            category="Policy",
            dept_code="HR",
            visibility="organization",
            uploader_email="hr.admin@kognivara.org",
            filename="employee_leave_policy.docx",
            content_bytes=leave_docx,
            tags=["hr", "leave", "policy", "demo"],
        )

        # 2. Information Security Policy (v1 and v2 PDF — great for Comparison!)
        sec_v1 = _make_pdf_bytes(
            "Information Security Policy v1.0 (Demo)",
            [
                (
                    "1. Access Control & Authentication",
                    "All organizational systems must enforce Multi-Factor Authentication (MFA) for remote VPN access. "
                    "User passwords must be at least 12 characters and rotated every 90 days.\n\n"
                    "Department Administrators review user access privileges every 6 months.",
                ),
                (
                    "2. Incident Reporting & Data Classification",
                    "Suspected security incidents must be reported to the IT Security Officer within 24 hours of discovery. "
                    "Confidential department files must not be stored on personal USB drives.",
                ),
            ],
        )
        sec_v2 = _make_pdf_bytes(
            "Information Security Policy v2.0 (Demo)",
            [
                (
                    "1. Zero-Trust Access Control & Authentication",
                    "All organizational systems including internal web portals must enforce SSO and hardware-backed MFA. "
                    "Passwords must be at least 14 characters; periodic rotation is replaced by compromised-credential monitoring.\n\n"
                    "Department Administrators and the CISO must review privileged access every 90 days.",
                ),
                (
                    "2. Mandatory Incident Escalation & Encryption",
                    "Suspected security incidents must be reported to the IT Security Officer and Incident Commander within 4 hours of discovery. "
                    "All restricted datasets must use AES-256 encryption at rest and TLS 1.3 in transit, aligned with ISO 27001 controls.",
                ),
            ],
        )
        create_and_ingest(
            title="Information Security Policy",
            description="Enterprise security baseline governing MFA, encryption, and incident reporting.",
            category="Security",
            dept_code="IT",
            visibility="organization",
            uploader_email="it.admin@kognivara.org",
            filename="information_security_policy_v1.pdf",
            content_bytes=sec_v1,
            tags=["security", "iso27001", "policy", "demo"],
            versions=[("information_security_policy_v2.pdf", sec_v2, "Tightened incident reporting from 24h to 4h and mandated SSO+MFA")],
        )

        # 3. IT Incident Response Procedure (IT Department Restricted/Dept PDF)
        ir_pdf = _make_pdf_bytes(
            "IT Incident Response Procedure (Demo)",
            [
                (
                    "1. Severity Classification & Triage",
                    "Severity-1 incidents (production outage or confirmed data breach) require immediate paging of the Incident Commander "
                    "within 15 minutes and initial containment via IAM session revocation.\n\n"
                    "The IT Security Officer coordinates SIEM log preservation and notifies the Data Protection Officer within 4 hours.",
                ),
                (
                    "2. Post-Incident Review",
                    "Within 5 business days of resolution, the Incident Response Procedure requires a blameless root-cause analysis "
                    "documenting timeline, affected systems, and preventive engineering actions.",
                ),
            ],
        )
        create_and_ingest(
            title="IT Incident Response Procedure",
            description="Operational playbook for triage, containment, and post-incident review.",
            category="Procedure",
            dept_code="IT",
            visibility="department",
            uploader_email="it.admin@kognivara.org",
            filename="it_incident_response_procedure.pdf",
            content_bytes=ir_pdf,
            tags=["it", "incident-response", "procedure", "demo"],
        )

        # 4. Data Protection & Retention Policy (Organization TXT)
        dp_txt = (
            "# Data Protection Policy (Demo)\n\n"
            "## 1. Regulatory Alignment\n"
            "Kognivara Research Enterprise processes personal and employee data in accordance with GDPR principles "
            "of data minimization, purpose limitation, and explicit access governance.\n\n"
            "## 2. Retention Schedule\n"
            "Audit logs must be retained immutably for at least 365 days. Financial procurement records are retained "
            "for 7 years. Temporary uploaded drafts may be purged after 90 days unless marked for archival.\n\n"
            "## 3. Cross-Department Isolation\n"
            "Restricted departmental records belonging to Finance or HR must never be accessible to unauthorized departments."
        ).encode("utf-8")
        create_and_ingest(
            title="Data Protection Policy",
            description="GDPR alignment, data retention schedules, and cross-department isolation rules.",
            category="Compliance",
            dept_code="IT",
            visibility="organization",
            uploader_email="admin@kognivara.org",
            filename="data_protection_policy.txt",
            content_bytes=dp_txt,
            tags=["gdpr", "retention", "compliance", "demo"],
        )

        # 5. Annual Operations Report (Operations CSV)
        ops_csv = (
            "Quarter,Metric,Target,Actual,Owner,Notes\n"
            "Q1,System Uptime SLA,99.9%,99.94%,Operations,Zero unplanned core outages\n"
            "Q2,Incident Mean Time To Resolve,4 hours,3.2 hours,IT,Automated SIEM alerts reduced triage time\n"
            "Q3,Policy Review Completion,100%,86%,HR,Pending update to remote travel reimbursement guideline\n"
            "Q4,Knowledge Base Coverage,95%,82%,RND,Disaster recovery and vendor offboarding runbooks incomplete\n"
        ).encode("utf-8")
        create_and_ingest(
            title="Annual Operations Report 2026",
            description="Quarterly operational SLAs, incident response metrics, and documentation coverage findings.",
            category="Report",
            dept_code="OPS",
            visibility="organization",
            uploader_email="admin@kognivara.org",
            filename="annual_operations_report_2026.csv",
            content_bytes=ops_csv,
            tags=["operations", "sla", "metrics", "demo"],
        )

        # 6. Finance Restricted Procurement Controls (FIN Department ONLY — for RBAC/Leakage Testing!)
        fin_xlsx = _make_xlsx_bytes(
            "Procurement_Limits",
            ["Tier", "Spend Limit", "Approver Role", "Audit Requirement"],
            [
                ["Tier 1", "Up to $5,000", "Department Admin", "Standard PO in ERP"],
                ["Tier 2", "$5,001 - $50,000", "Finance Director", "Two competitive vendor quotes"],
                ["Tier 3", "Above $50,000", "CFO & Audit Committee", "Executive sign-off and vendor risk assessment"],
            ],
        )
        create_and_ingest(
            title="Finance Confidential Procurement Controls",
            description="Restricted finance approval tiers and vendor risk thresholds (Finance department only).",
            category="Finance",
            dept_code="FIN",
            visibility="restricted",
            uploader_email="employee.fin@kognivara.org",
            filename="finance_procurement_controls.xlsx",
            content_bytes=fin_xlsx,
            tags=["finance", "procurement", "restricted", "demo"],
        )

        # Grant Finance department read access to the restricted Finance doc
        fin_doc = db.scalar(select(Document).where(Document.title == "Finance Confidential Procurement Controls"))
        if fin_doc:
            db.add(DocumentPermission(document_id=fin_doc.id, department_id=dept_map["FIN"].id, access_level="read"))

        # 7. Project Management Guidelines (R&D Department TXT)
        pm_txt = (
            "# Project Management Guidelines (Demo)\n\n"
            "## 1. Milestone Gate Reviews\n"
            "All R&D projects follow a 4-stage lifecycle: Discovery, Architecture Design, Implementation, and Evaluation. "
            "Each stage requires a documented Architecture Decision Record (ADR) and peer security review.\n\n"
            "## 2. Documentation Standards\n"
            "Every production service must maintain an updated runbook, API schema, and rollback procedure before release."
        ).encode("utf-8")
        create_and_ingest(
            title="Project Management Guidelines",
            description="R&D lifecycle gates, ADRs, and engineering documentation standards.",
            category="Guidelines",
            dept_code="RND",
            visibility="department",
            uploader_email="admin@kognivara.org",
            filename="project_management_guidelines.txt",
            content_bytes=pm_txt,
            tags=["rnd", "projects", "guidelines", "demo"],
        )

        # Seed a realistic unanswered query & detected Knowledge Gap for Disaster Recovery
        sample_conv = Conversation(
            organization_id=org.id,
            user_id=user_map["employee.it@kognivara.org"].id,
            title="Disaster recovery failover RTO",
            department_filter_id=dept_map["IT"].id,
        )
        db.add(sample_conv)
        db.flush()
        db.add(
            Message(
                conversation_id=sample_conv.id,
                role="user",
                content="What is our documented disaster recovery failover procedure and RTO target for primary databases?",
            )
        )
        db.add(
            Message(
                conversation_id=sample_conv.id,
                role="assistant",
                content="Insufficient Evidence — No indexed document specifies database disaster recovery failover steps or RTO/RPO targets.",
                query_intent="procedural",
                evidence_status="insufficient",
                abstained=True,
                latency_ms=42.0,
            )
        )
        db.add(
            KnowledgeGap(
                organization_id=org.id,
                department_id=dept_map["IT"].id,
                title="Potential Knowledge Gap: Disaster Recovery Procedure",
                description="Employees queried database disaster recovery failover steps and RTO targets, which are not covered in the indexed knowledge base.",
                topic_keywords=["disaster", "recovery", "failover", "rto", "database"],
                related_questions=[
                    "What is our documented disaster recovery failover procedure and RTO target for primary databases?",
                ],
                evidence_summary="Detected from unanswered IT procedural query and Operations Report Q4 coverage note. Absence from indexed documents indicates the knowledge base may be incomplete.",
                query_count=2,
                confidence=0.84,
                status="open",
                suggested_action="Author and index an authoritative Disaster Recovery & Business Continuity Procedure for IT.",
            )
        )

        db.commit()
        from app.okf.seed import seed_demo_okf_knowledge

        okf_seeded = seed_demo_okf_knowledge(db)
        print("KOGNIVARA demo seed completed successfully!", okf_seeded)
        print("Demo accounts (password: Kognivara@2026):")
        for email, *_ in users_spec:
            print(f"  - {email}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
