import io

import docx
import openpyxl
import pymupdf


def _login(client, email: str, password: str = "TestPass@123") -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200
    return res.json()["access_token"]


def test_file_validation_rejects_disguised_executable(test_env):
    client, seed = test_env
    tok = _login(client, "admin@test.org")

    # Disguised MZ executable renamed as .pdf
    res = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {tok}"},
        data={"title": "Fake PDF", "department_id": seed["dept_it_id"], "visibility": "department"},
        files=[("files", ("malware.pdf", b"MZ\x90\x00\x03\x00fake-pe-payload", "application/pdf"))],
    )
    assert res.status_code == 400


def test_multi_format_ingestion_comparison_gaps_and_report_pdf(test_env):
    client, seed = test_env
    tok = _login(client, "admin@test.org")

    # 1. PDF upload
    pdf_doc = pymupdf.open()
    page = pdf_doc.new_page()
    page.insert_text((50, 60), "Incident Policy v1", fontsize=14)
    page.insert_text((50, 95), "Critical security incidents must be reported within 24 hours to the IT Security Officer.", fontsize=10)
    pdf_bytes = pdf_doc.tobytes()
    pdf_doc.close()

    r1 = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {tok}"},
        data={"title": "Incident Policy", "department_id": seed["dept_it_id"], "visibility": "organization", "process_sync": "true"},
        files=[("files", ("incident_v1.pdf", pdf_bytes, "application/pdf"))],
    )
    assert r1.status_code == 201
    doc_id = r1.json()[0]["id"]

    # 2. Upload v2 via DOCX
    d = docx.Document()
    d.add_heading("Incident Policy v2", level=1)
    d.add_paragraph("Critical security incidents must be reported within 4 hours to the IT Security Officer and CISO.")
    bio = io.BytesIO()
    d.save(bio)

    r2 = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {tok}"},
        data={"document_id": doc_id, "change_summary": "Tightened SLA from 24 hours to 4 hours", "process_sync": "true"},
        files=[("files", ("incident_v2.docx", bio.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))],
    )
    assert r2.status_code == 201
    assert r2.json()[0]["current_version_number"] == 2

    # 3. Upload XLSX
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["System", "Owner", "SLA"])
    ws.append(["IAM Portal", "Priya Nair", "99.95%"])
    xlsx_io = io.BytesIO()
    wb.save(xlsx_io)

    r3 = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {tok}"},
        data={"title": "System Ownership Matrix", "department_id": seed["dept_it_id"], "visibility": "organization", "process_sync": "true"},
        files=[("files", ("systems.xlsx", xlsx_io.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))],
    )
    assert r3.status_code == 201

    # 4. Compare v1 vs v2
    cmp_res = client.post(
        "/api/v1/documents/compare",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "source_document_id": doc_id,
            "target_document_id": doc_id,
            "source_version": 1,
            "target_version": 2,
        },
    )
    assert cmp_res.status_code == 200
    cmp_json = cmp_res.json()
    assert cmp_json["exact_diff_summary"]["modified_lines"] >= 1
    assert any(sc["category"] == "deadline" for sc in cmp_json["semantic_changes"])

    # 5. Ask grounded question & verify citation
    chat_res = client.post(
        "/api/v1/assistant/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"question": "Within how many hours must critical security incidents be reported?"},
    )
    assert chat_res.status_code == 200
    ast = chat_res.json()["assistant_message"]
    assert ast["abstained"] is False
    assert "4 hours" in ast["content"]
    assert len(ast["citations"]) >= 1
    assert ast["citations"][0]["document_id"] == doc_id

    # 6. Trigger abstention -> verify Knowledge Gap detection
    miss_res = client.post(
        "/api/v1/assistant/chat",
        headers={"Authorization": f"Bearer {tok}"},
        json={"question": "What is the nuclear submarine refueling protocol?"},
    )
    assert miss_res.status_code == 200
    assert miss_res.json()["assistant_message"]["abstained"] is True

    gaps_res = client.get("/api/v1/knowledge-gaps", headers={"Authorization": f"Bearer {tok}"})
    assert gaps_res.status_code == 200
    assert len(gaps_res.json()) >= 1

    # 7. Generate Report & Export PDF
    rep_res = client.post(
        "/api/v1/reports/generate",
        headers={"Authorization": f"Bearer {tok}"},
        json={
            "report_type": "policy_analysis",
            "title": "Security Incident Reporting Review",
            "focus_topic": "Incident reporting deadlines and IT Security Officer responsibilities",
        },
    )
    assert rep_res.status_code == 201
    rep_id = rep_res.json()["id"]
    pdf_dl = client.get(f"/api/v1/reports/{rep_id}/download", headers={"Authorization": f"Bearer {tok}"})
    assert pdf_dl.status_code == 200
    assert pdf_dl.content.startswith(b"%PDF-")
