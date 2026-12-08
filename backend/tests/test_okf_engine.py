import io
import stat
import zipfile

from app.okf.parser import parse_okf_markdown, serialize_okf_markdown
from app.okf.validator import validate_okf_document


def _login(client, email: str, password: str = "TestPass@123") -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_okf_parser_and_validator_v03_conformance():
    # 1. Valid custom type + x-* fields preserved verbatim
    raw = (
        "---\n"
        "type: x-custom-control\n"
        "title: Zero Trust Gateway Rule\n"
        "tags:\n"
        "  - security\n"
        "  - network\n"
        "x-owner-team: Platform Sec\n"
        "custom_extension: 42\n"
        "stale_after: P90D\n"
        "status: stable\n"
        "---\n\n"
        "# Zero Trust Gateway Rule\n\n"
        "All traffic must route through [IAM Policy](/policies/iam-policy.md) and [[access-review]].\n"
        "External ref: [NIST](https://example.org/spec).\n"
    )
    parsed = parse_okf_markdown(raw, rel_path="controls/zero-trust.md")
    assert parsed.concept_id == "controls/zero-trust"
    assert parsed.concept_type == "x-custom-control"
    assert parsed.frontmatter["x-owner-team"] == "Platform Sec"
    assert parsed.frontmatter["custom_extension"] == 42

    res = validate_okf_document(parsed, known_concept_ids={"policies/iam-policy"})
    assert res.is_valid is True
    assert len(res.spec_errors) == 0
    assert any("x-custom-control" in w for w in res.warnings)
    assert any("access-review" in w for w in res.warnings)

    roundtrip = serialize_okf_markdown(parsed.frontmatter, parsed.markdown_body)
    reparsed = parse_okf_markdown(roundtrip, rel_path="controls/zero-trust.md")
    assert reparsed.frontmatter["custom_extension"] == 42

    # 2. Missing type or duplicate YAML key must fail spec validation
    dup_yaml = "---\ntype: policy\ntype: decision\n---\nBody\n"
    dup_parsed = parse_okf_markdown(dup_yaml, rel_path="policies/dup.md")
    dup_res = validate_okf_document(dup_parsed)
    assert dup_res.is_valid is False
    assert any("Duplicate" in e for e in dup_res.spec_errors)

    # 3. Relative link escaping bundle root must fail
    escape_md = "---\ntype: policy\ntitle: Escape Test\n---\nBad link: [secret](../../etc/passwd.md)\n"
    esc_parsed = parse_okf_markdown(escape_md, rel_path="policies/escape.md")
    esc_res = validate_okf_document(esc_parsed)
    assert esc_res.is_valid is False
    assert any("escapes bundle root" in e for e in esc_res.spec_errors)

    # 4. Special non-OKF files (README.md, AGENTS.md, index.md, log.md) valid without type
    readme_parsed = parse_okf_markdown("# Knowledge Bundle\nOverview text", rel_path="README.md")
    readme_res = validate_okf_document(readme_parsed)
    assert readme_res.is_special_non_okf is True
    assert readme_res.is_valid is True


def test_okf_security_import_export_lifecycle_and_markdown_upload(test_env):
    client, seed = test_env
    admin_tok = _login(client, "admin@test.org")
    it_tok = _login(client, "it@test.org")
    fin_tok = _login(client, "fin@test.org")

    # 1. Markdown document upload & download verification
    md_bytes = (
        b"---\n"
        b"type: procedure\n"
        b"title: Endpoint Hardening Checklist\n"
        b"---\n\n"
        b"# Endpoint Hardening Checklist\n\n"
        b"All workstations require full-disk encryption and EDR agent verification.\n"
    )
    up = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {admin_tok}"},
        data={
            "title": "Endpoint Hardening Checklist",
            "category": "Procedure",
            "department_id": seed["dept_it_id"],
            "visibility": "department",
            "process_sync": "true",
        },
        files=[("files", ("hardening.md", md_bytes, "text/markdown"))],
    )
    assert up.status_code == 201, up.text
    doc_id = up.json()[0]["id"]

    dl_it = client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {it_tok}"})
    assert dl_it.status_code == 200
    assert b"Endpoint Hardening Checklist" in dl_it.content

    dl_fin = client.get(f"/api/v1/documents/{doc_id}/download", headers={"Authorization": f"Bearer {fin_tok}"})
    assert dl_fin.status_code == 404

    # 2. Extract OKF concept candidates from authorized document
    ext_res = client.post(
        "/api/v1/okf/extract-from-document",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"document_id": doc_id, "max_concepts": 3},
    )
    assert ext_res.status_code == 200, ext_res.text
    concepts = ext_res.json()
    assert len(concepts) >= 1
    first_cid = concepts[0]["id"]

    # 3. Verify concept & inspect revision history
    ver_res = client.post(
        f"/api/v1/okf/concepts/{first_cid}/verify",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"decision": "verified", "notes": "Reviewed against IT baseline"},
    )
    assert ver_res.status_code == 200
    assert ver_res.json()["verification_tier"] == "human_verified"
    assert ver_res.json()["status"] == "stable"
    assert len(ver_res.json()["versions"]) >= 2

    # 4. Create an organization bundle + import a ZIP containing valid OKF concepts
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("README.md", "# Shared Security OKF Bundle\n")
        zf.writestr(
            "policies/access-control.md",
            "---\ntype: policy\ntitle: Shared Access Control\nstatus: stable\n---\nSee [Key Rotation](./key-rotation.md).\n",
        )
        zf.writestr(
            "policies/key-rotation.md",
            "---\ntype: procedure\ntitle: Key Rotation\nstatus: draft\n---\nRotate keys every 90 days.\n",
        )

    imp_prev = client.post(
        "/api/v1/okf/import/preview",
        headers={"Authorization": f"Bearer {admin_tok}"},
        files={"file": ("shared_bundle.zip", zip_buf.getvalue(), "application/zip")},
    )
    assert imp_prev.status_code == 200, imp_prev.text
    assert imp_prev.json()["valid_count"] == 2
    assert imp_prev.json()["special_count"] == 1

    imp_commit = client.post(
        "/api/v1/okf/import/commit",
        headers={"Authorization": f"Bearer {admin_tok}"},
        data={"bundle_name": "Shared Security OKF", "visibility": "organization"},
        files={"file": ("shared_bundle.zip", zip_buf.getvalue(), "application/zip")},
    )
    assert imp_commit.status_code == 200, imp_commit.text
    bundle_id = imp_commit.json()["bundle_id"]

    # 5. Add a Finance-restricted secret concept inside the same bundle -> must be excluded from IT user's ZIP export!
    secret_concept = client.post(
        "/api/v1/okf/concepts",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={
            "bundle_id": bundle_id,
            "concept_id": "finance/mna-secret",
            "concept_type": "decision",
            "title": "Confidential M&A Reserve",
            "markdown_body": "Secret merger budget USD 50M.",
            "visibility": "department",
            "department_id": seed["dept_fin_id"],
            "status": "stable",
        },
    )
    assert secret_concept.status_code == 201, secret_concept.text
    secret_pk = secret_concept.json()["id"]

    # IT employee cannot read secret concept directly (404)
    assert client.get(f"/api/v1/okf/concepts/{secret_pk}", headers={"Authorization": f"Bearer {it_tok}"}).status_code == 404

    # IT employee exporting bundle ZIP receives org concepts ONLY and zero restricted concepts
    exp_it = client.get(f"/api/v1/okf/bundles/{bundle_id}/export", headers={"Authorization": f"Bearer {it_tok}"})
    assert exp_it.status_code == 200
    with zipfile.ZipFile(io.BytesIO(exp_it.content)) as exported_zf:
        names = set(exported_zf.namelist())
        assert "policies/access-control.md" in names
        assert "finance/mna-secret.md" not in names

    # 6. Symlink attack inside ZIP import must be rejected cleanly
    evil_buf = io.BytesIO()
    with zipfile.ZipFile(evil_buf, "w") as zf:
        zi = zipfile.ZipInfo("policies/symlink.md")
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")
    evil_res = client.post(
        "/api/v1/okf/import/preview",
        headers={"Authorization": f"Bearer {admin_tok}"},
        files={"file": ("evil.zip", evil_buf.getvalue(), "application/zip")},
    )
    assert evil_res.status_code == 400
    assert "Symlink" in evil_res.json()["detail"]
