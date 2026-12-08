def _login(client, email: str, password: str = "TestPass@123") -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_bounded_agent_research_isolation_and_approval_gate(test_env):
    client, seed = test_env
    admin_tok = _login(client, "admin@test.org")
    it_tok = _login(client, "it@test.org")
    it_admin_tok = _login(client, "itadmin@test.org")
    fin_tok = _login(client, "fin@test.org")

    # Upload an IT policy and a restricted Finance secret
    it_txt = b"# IT Backup Standard\n\nAll production databases require automated daily snapshots encrypted via AES-256."
    fin_txt = b"# Executive Compensation Plan\n\nCFO bonus pool formula is CONFIDENTIAL-ALPHA-77."
    assert (
        client.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            data={"title": "IT Backup Standard", "department_id": seed["dept_it_id"], "visibility": "department", "process_sync": "true"},
            files=[("files", ("it_backup.txt", it_txt, "text/plain"))],
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/v1/documents/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            data={"title": "Executive Compensation Plan", "department_id": seed["dept_fin_id"], "visibility": "department", "process_sync": "true"},
            files=[("files", ("exec_comp.txt", fin_txt, "text/plain"))],
        ).status_code
        == 201
    )

    # 1. Tools discovery
    tools_res = client.get("/api/v1/agents/tools", headers={"Authorization": f"Bearer {it_tok}"})
    assert tools_res.status_code == 200
    assert any(t["name"] == "search_knowledge" for t in tools_res.json()["tools"])
    assert any(t["requires_approval"] is True for t in tools_res.json()["tools"])

    # 2. IT employee asks agent about Finance secret -> strictly abstains and leaks nothing
    fin_leak_run = client.post(
        "/api/v1/agents/runs",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={"task": "What is the Executive Compensation Plan CFO bonus pool formula?"},
    )
    assert fin_leak_run.status_code == 201, fin_leak_run.text
    assert fin_leak_run.json()["status"] == "completed"
    assert "CONFIDENTIAL-ALPHA-77" not in fin_leak_run.json()["final_answer"]

    # 3. IT employee runs OKF candidate proposal task -> pauses at awaiting_approval (cannot mutate directly!)
    prop_run = client.post(
        "/api/v1/agents/runs",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={
            "task": "Propose OKF concept summarizing IT Backup Standard database snapshot encryption rules",
            "department_id": seed["dept_it_id"],
        },
    )
    assert prop_run.status_code == 201, prop_run.text
    run_body = prop_run.json()
    assert run_body["status"] == "awaiting_approval"
    assert len(run_body["approvals"]) == 1
    approval_id = run_body["approvals"][0]["id"]

    # Finance employee cannot view IT employee's run
    assert client.get(f"/api/v1/agents/runs/{run_body['id']}", headers={"Authorization": f"Bearer {fin_tok}"}).status_code == 404

    # 4. IT employee CANNOT self-approve write proposal -> 403 Forbidden
    self_app = client.post(
        f"/api/v1/agents/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={"decision_notes": "Self approving"},
    )
    assert self_app.status_code == 403

    # 5. IT Department Admin CAN approve -> creates OKF concept cleanly and completes run
    adm_app = client.post(
        f"/api/v1/agents/approvals/{approval_id}/approve",
        headers={"Authorization": f"Bearer {it_admin_tok}"},
        json={"decision_notes": "Approved after IT verification"},
    )
    assert adm_app.status_code == 200, adm_app.text
    assert adm_app.json()["approval"]["status"] == "approved"
    assert "concept_pk_id" in adm_app.json()["execution_result"]

    # SSE event stream emits real persisted events
    sse = client.get(f"/api/v1/agents/runs/{run_body['id']}/events", headers={"Authorization": f"Bearer {it_tok}"})
    assert sse.status_code == 200
    assert "event: approval_required" in sse.text
    assert "event: approval_resolved" in sse.text
