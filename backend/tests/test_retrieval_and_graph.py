def _login(client, email: str, password: str = "TestPass@123") -> str:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_retrieval_modes_traces_graph_explore_and_settings(test_env):
    client, seed = test_env
    admin_tok = _login(client, "admin@test.org")
    it_tok = _login(client, "it@test.org")
    fin_tok = _login(client, "fin@test.org")

    # Seed an IT security document and a confidential Finance document
    it_md = (
        b"# Cloud Security Policy\n\n"
        b"The CISO and Security Officer enforce MFA and SIEM alerting across IAM infrastructure.\n"
        b"Critical vulnerability escalations require reporting within 4 hours.\n"
    )
    r_it = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {admin_tok}"},
        data={
            "title": "Cloud Security Policy",
            "category": "Security",
            "department_id": seed["dept_it_id"],
            "visibility": "department",
            "process_sync": "true",
        },
        files=[("files", ("cloud_security.md", it_md, "text/markdown"))],
    )
    assert r_it.status_code == 201

    fin_txt = (
        b"# Treasury Liquidity Protocol\n\n"
        b"CFO reserve minimum is USD 25,000,000 managed via ERP Treasury Vault.\n"
    )
    r_fin = client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {admin_tok}"},
        data={
            "title": "Treasury Liquidity Protocol",
            "category": "Finance",
            "department_id": seed["dept_fin_id"],
            "visibility": "department",
            "process_sync": "true",
        },
        files=[("files", ("treasury.txt", fin_txt, "text/plain"))],
    )
    assert r_fin.status_code == 201

    # Extract OKF concept from IT doc so OKF retrieval stage activates
    it_doc_id = r_it.json()[0]["id"]
    ext = client.post(
        "/api/v1/okf/extract-from-document",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"document_id": it_doc_id, "max_concepts": 2},
    )
    assert ext.status_code == 200
    assert len(ext.json()) >= 1

    # 1. Knowledge Graph Exploration respects department permissions
    kg_it = client.post(
        "/api/v1/knowledge-graph/explore",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={"query": "CISO MFA SIEM", "max_hops": 2},
    )
    assert kg_it.status_code == 200, kg_it.text
    kg_json = kg_it.json()
    assert len(kg_json["entities"]) >= 1
    assert all("Treasury" not in e["name"] and "CFO" not in e["name"] for e in kg_json["entities"])

    # 2. Retrieval trace across hybrid_graph and agentic_rag
    for strategy in ("bm25", "dense", "hybrid", "hybrid_rerank", "hybrid_okf", "hybrid_graph", "agentic_rag"):
        tr = client.post(
            "/api/v1/retrieval/query",
            headers={"Authorization": f"Bearer {it_tok}"},
            json={
                "query": "Compare MFA controls and how many hours are allowed for critical vulnerability escalation?",
                "strategy": strategy,
                "top_k": 5,
            },
        )
        assert tr.status_code == 200, tr.text
        body = tr.json()
        assert body["strategy"] == strategy
        assert len(body["results"]) >= 1
        assert all("Treasury" not in r["title"] for r in body["results"])

        run_fetch = client.get(f"/api/v1/retrieval/runs/{body['id']}", headers={"Authorization": f"Bearer {it_tok}"})
        assert run_fetch.status_code == 200

        # Finance employee must NOT inspect IT employee's retrieval trace (404)
        fin_fetch = client.get(f"/api/v1/retrieval/runs/{body['id']}", headers={"Authorization": f"Bearer {fin_tok}"})
        assert fin_fetch.status_code == 404

    # 3. Conversation streaming emits stage events + conversation rename works
    stream_res = client.post(
        "/api/v1/assistant/chat/stream",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={"question": "How fast must critical vulnerability escalations be reported?", "retrieval_mode": "hybrid_graph"},
    )
    assert stream_res.status_code == 200
    assert "event: stage" in stream_res.text
    assert "event: done" in stream_res.text

    convs = client.get("/api/v1/assistant/conversations", headers={"Authorization": f"Bearer {it_tok}"}).json()
    assert len(convs) >= 1
    conv_id = convs[0]["id"]
    rename_res = client.patch(
        f"/api/v1/assistant/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {it_tok}"},
        json={"title": "Vulnerability SLA Inquiry"},
    )
    assert rename_res.status_code == 200
    assert rename_res.json()["title"] == "Vulnerability SLA Inquiry"

    # 4. Retrieval settings & models endpoints
    ret_cfg = client.get("/api/v1/settings/retrieval", headers={"Authorization": f"Bearer {admin_tok}"})
    assert ret_cfg.status_code == 200
    upd_cfg = client.patch(
        "/api/v1/settings/retrieval",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"enable_mmr": True, "default_strategy": "hybrid_graph"},
    )
    assert upd_cfg.status_code == 200
    assert upd_cfg.json()["enable_mmr"] is True

    # Non-admin employee cannot change retrieval settings
    assert (
        client.patch(
            "/api/v1/settings/retrieval",
            headers={"Authorization": f"Bearer {it_tok}"},
            json={"enable_mmr": False},
        ).status_code
        == 403
    )

    models_res = client.get("/api/v1/models", headers={"Authorization": f"Bearer {admin_tok}"})
    assert models_res.status_code == 200
    assert any(p["id"] == "local_extractive" for p in models_res.json()["providers"])

    test_conn = client.post(
        "/api/v1/models/test-connection",
        headers={"Authorization": f"Bearer {admin_tok}"},
        json={"provider_name": "local_extractive"},
    )
    assert test_conn.status_code == 200
    assert test_conn.json()["reachable"] is True
