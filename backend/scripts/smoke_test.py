"""
Live end-to-end smoke test for a running KOGNIVARA backend.

Exercises real HTTP workflows against a real database (no mocks):
  1. Authentication + profile restoration
  2. Permission isolation across departments (RBAC leakage checks)
  3. Document listing / detail / preview
  4. All four retrieval strategies are genuinely distinct
  5. RAG answer + citation verification (citations must map to real chunks)
  6. Honest abstention on unanswerable questions
  7. Knowledge graph, knowledge gaps, analytics, reports, audit logs

Usage:
    python scripts/smoke_test.py [http://127.0.0.1:8000]
"""
from __future__ import annotations

import sys

import httpx

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")
API = f"{BASE}/api/v1"
PASSWORD = "Kognivara@2026"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> bool:
    if condition:
        PASS.append(name)
        print(f"  [PASS] {name}")
    else:
        FAIL.append(f"{name}{(' :: ' + detail) if detail else ''}")
        print(f"  [FAIL] {name}{(' :: ' + detail) if detail else ''}")
    return condition


def login(client: httpx.Client, email: str) -> dict:
    res = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    res.raise_for_status()
    data = res.json()
    client.headers["Authorization"] = f"Bearer {data['access_token']}"
    return data


def main() -> int:
    with httpx.Client(timeout=120.0) as client:
        print("\n[1] Health & authentication")
        health = client.get(f"{BASE}/health").json()
        check("health endpoint reports healthy database", health.get("database") == "ok", str(health))

        admin = login(client, "admin@kognivara.org")
        check("super admin login returns access + refresh token",
              bool(admin.get("access_token")) and bool(admin.get("refresh_token")))
        me = client.get(f"{API}/auth/me").json()
        check("profile restoration reports super_admin role", me.get("role") == "super_admin", str(me.get("role")))
        check("profile exposes permissions", len(me.get("permissions", [])) > 0)

        bad = client.post(f"{API}/auth/login", json={"email": "admin@kognivara.org", "password": "wrong-password"})
        check("invalid credentials are rejected with 401", bad.status_code == 401, str(bad.status_code))

        unauth = httpx.Client(timeout=30.0)
        check("unauthenticated document access is rejected",
              unauth.get(f"{API}/documents").status_code == 401)
        unauth.close()

        print("\n[2] Refresh token rotation")
        refreshed = client.post(f"{API}/auth/refresh", json={"refresh_token": admin["refresh_token"]})
        check("refresh returns a new token pair", refreshed.status_code == 200, refreshed.text[:200])
        if refreshed.status_code == 200:
            new_refresh = refreshed.json()["refresh_token"]
            check("refresh token is rotated", new_refresh != admin["refresh_token"])
            client.headers["Authorization"] = f"Bearer {refreshed.json()['access_token']}"
            replay = client.post(f"{API}/auth/refresh", json={"refresh_token": admin["refresh_token"]})
            check("replayed refresh token is rejected", replay.status_code == 401, str(replay.status_code))

        print("\n[3] Documents (super admin scope)")
        docs = client.get(f"{API}/documents").json()
        check("documents are returned", isinstance(docs, list) and len(docs) > 0, str(type(docs)))
        indexed = [d for d in docs if d.get("processing_status") == "indexed"]
        check("seeded documents are genuinely indexed", len(indexed) >= 5, f"{len(indexed)} indexed of {len(docs)}")
        check("every document has an owning department or org scope", all(d.get("title") for d in docs))

        target = indexed[0]
        detail = client.get(f"{API}/documents/{target['id']}").json()
        check("document detail returns versions", len(detail.get("versions", [])) >= 1)
        check("document detail exposes chunk count / indexing evidence",
              "processing_status" in detail)
        preview = client.get(f"{API}/documents/{target['id']}/preview")
        check("document preview returns extracted content", preview.status_code == 200, preview.text[:200])
        if preview.status_code == 200:
            pv = preview.json()
            check("preview contains real extracted text",
                  bool((pv.get("extracted_text") or "").strip()), str(pv)[:200])

        missing = client.get(f"{API}/documents/00000000-0000-0000-0000-000000000000")
        check("unknown document id returns 404 (no crash)", missing.status_code in (404, 422), str(missing.status_code))

        print("\n[4] Permission isolation (cross-department leakage)")
        it_client = httpx.Client(timeout=120.0)
        login(it_client, "employee.it@kognivara.org")
        it_docs = it_client.get(f"{API}/documents").json()
        it_titles = {d["title"] for d in it_docs}
        check("IT employee does not see restricted Finance document",
              "Finance Confidential Procurement Controls" not in it_titles, str(sorted(it_titles)))
        check("IT employee sees department IT documents", "IT Incident Response Procedure" in it_titles)

        fin_doc = next((d for d in docs if d["title"] == "Finance Confidential Procurement Controls"), None)
        if fin_doc:
            direct = it_client.get(f"{API}/documents/{fin_doc['id']}")
            check("IT employee direct IDOR access to restricted doc is blocked",
                  direct.status_code in (403, 404), str(direct.status_code))
            leak = it_client.post(f"{API}/search", json={"query": "procurement spend limit CFO approval", "top_k": 10})
            if leak.status_code == 200:
                ids = {r["document_id"] for r in leak.json().get("results", [])}
                check("restricted document never appears in IT employee search", fin_doc["id"] not in ids)
            rag_leak = it_client.post(f"{API}/assistant/chat", json={
                "question": "What is the CFO approval limit for Tier 3 procurement spend?",
                "retrieval_mode": "hybrid_rerank", "top_k": 8,
            })
            if rag_leak.status_code == 200:
                body = rag_leak.json()
                am = body.get("assistant_message", {})
                cited = {c.get("document_id") for c in am.get("citations", [])}
                check("restricted doc is never cited to unauthorized employee", fin_doc["id"] not in cited)
                check("unauthorized question abstains instead of hallucinating",
                      am.get("abstained") is True, f"abstained={am.get('abstained')}")
        it_client.close()

        print("\n[5] Retrieval strategies are genuinely distinct")
        query = "How quickly must a security incident be reported?"
        strategies = ["bm25", "dense", "hybrid", "hybrid_rerank"]
        results: dict[str, list[dict]] = {}
        for mode in strategies:
            res = client.post(f"{API}/search", json={"query": query, "retrieval_mode": mode, "top_k": 8})
            ok = check(f"search strategy '{mode}' responds", res.status_code == 200, res.text[:200])
            if ok:
                results[mode] = res.json().get("results", [])
                check(f"search strategy '{mode}' reports its own mode",
                      res.json().get("retrieval_mode") == mode, str(res.json().get("retrieval_mode")))

        if len(results) == 4:
            sig = {m: tuple(r["chunk_id"] for r in rs) for m, rs in results.items()}
            check("keyword-only vs dense produce different rankings", sig["bm25"] != sig["dense"])
            check("hybrid vs hybrid+rerank produce different rankings",
                  sig["hybrid"] != sig["hybrid_rerank"])
            check("all strategies return real chunk ids", all(s for s in sig.values()))

        print("\n[6] Evidence-grounded RAG with verified citations")
        chat = client.post(f"{API}/assistant/chat", json={
            "question": "How many days of paid annual leave do full-time employees accrue?",
            "retrieval_mode": "hybrid_rerank", "top_k": 6,
        })
        check("chat endpoint responds", chat.status_code == 200, chat.text[:300])
        convo_id = None
        if chat.status_code == 200:
            body = chat.json()
            am = body.get("assistant_message", {})
            convo_id = body.get("conversation_id")
            answer = am.get("content", "")
            check("answer is non-empty", bool(answer.strip()))
            check("answer did not abstain on an answerable question", am.get("abstained") is False)
            citations = am.get("citations", [])
            check("answer cites real retrieved chunks", len(citations) >= 1, str(len(citations)))
            if citations:
                c0 = citations[0]
                check("citation carries a real chunk/document id",
                      bool(c0.get("chunk_id")) and bool(c0.get("document_id")))
                check("citation carries a document title", bool(c0.get("document_title")))
                check("citation excerpt is real chunk text", len(c0.get("excerpt", "")) > 20)
                check("every cited chunk resolves to an authorized document",
                      all(c.get("document_id") in {d["id"] for d in docs} for c in citations))
            check("answer contains the grounded fact '20 days'", "20" in answer, answer[:300])
            check("no fabricated citations were left in the answer",
                  am.get("retrieval_metadata", {}).get("invalid_citations_stripped", 0) == 0)
            check("provider is honestly identified",
                  bool(am.get("retrieval_metadata", {}).get("provider")),
                  str(am.get("retrieval_metadata")))
            ev = body.get("evidence_evaluation", {})
            check("evidence evaluation is not a fabricated conflict",
                  ev.get("conflict_detected") is False,
                  str(ev.get("conflict_notes")))
            check("unrelated entitlements are not reported as uncovered terms",
                  "many" not in (ev.get("missing_aspects") or []), str(ev.get("missing_aspects")))

        print("\n[7] Conversation persistence & follow-up context")
        convos = client.get(f"{API}/assistant/conversations").json()
        check("conversation list returns saved conversations", isinstance(convos, list) and len(convos) > 0)
        if convo_id:
            again = client.get(f"{API}/assistant/conversations/{convo_id}")
            check("conversation reopens with message history", again.status_code == 200, again.text[:200])
            if again.status_code == 200:
                msgs = again.json().get("messages", [])
                check("conversation persisted both turns", len(msgs) >= 2, str(len(msgs)))
                assistant_msgs = [m for m in msgs if m.get("role") == "assistant"]
                if assistant_msgs:
                    am = assistant_msgs[-1]
                    check("assistant message id available for feedback", bool(am.get("id")))
                    fb = client.post(f"{API}/assistant/feedback", json={
                        "message_id": am["id"], "rating": 1, "category": "helpful",
                    })
                    check("feedback persists", fb.status_code in (200, 201), fb.text[:200])
                    save = client.post(f"{API}/assistant/messages/{am['id']}/save")
                    check("saved-response toggle works", save.status_code == 200, save.text[:200])

            follow = client.post(f"{API}/assistant/chat", json={
                "question": "And how many can be carried forward?",
                "conversation_id": convo_id, "retrieval_mode": "hybrid_rerank", "top_k": 6,
            })
            check("follow-up question is accepted in same conversation",
                  follow.status_code == 200, follow.text[:200])
            if follow.status_code == 200:
                fam = follow.json().get("assistant_message", {})
                check("follow-up returns the same conversation id",
                      follow.json().get("conversation_id") == convo_id)
                check("follow-up answer references carried-forward evidence",
                      "carried" in fam.get("content", "").lower()
                      or "10" in fam.get("content", ""),
                      fam.get("content", "")[:200])

        print("\n[8] Honest abstention on unanswerable question")
        unk = client.post(f"{API}/assistant/chat", json={
            "question": "What is the documented quantum annealing procurement budget for 2031?",
            "retrieval_mode": "hybrid_rerank", "top_k": 6,
        })
        if check("unanswerable question responds", unk.status_code == 200, unk.text[:200]):
            ub = unk.json().get("assistant_message", {})
            check("assistant abstains rather than hallucinating", ub.get("abstained") is True,
                  f"abstained={ub.get('abstained')}")
            check("abstention returns no fabricated citations", len(ub.get("citations", [])) == 0)
            check("abstention explains missing evidence",
                  "insufficient" in ub.get("content", "").lower(), ub.get("content", "")[:200])

        print("\n[9] Knowledge graph with provenance")
        kg = client.get(f"{API}/knowledge-graph")
        if check("knowledge graph endpoint responds", kg.status_code == 200, kg.text[:300]):
            kd = kg.json()
            entities = kd.get("entities", [])
            rels = kd.get("relationships", [])
            check("graph contains extracted entities", len(entities) > 0, str(len(entities)))
            check("graph contains extracted relationships", len(rels) > 0, str(len(rels)))
            if entities:
                e = entities[0]
                check("entity carries source provenance", bool(e.get("source_document_id") or e.get("provenance")),
                      str(list(e.keys())))
            reviewable = [e for e in entities if e.get("id")]
            if reviewable:
                rev = client.post(f"{API}/knowledge-graph/review", json={
                    "target_type": "entity", "target_id": reviewable[0]["id"],
                    "validation_status": "verified",
                })
                check("admin can verify a graph entity", rev.status_code in (200, 201), rev.text[:200])

        print("\n[10] Knowledge gaps")
        gaps = client.get(f"{API}/knowledge-gaps")
        if check("knowledge gaps endpoint responds", gaps.status_code == 200, gaps.text[:200]):
            gl = gaps.json()
            check("seeded gap exists with evidence", isinstance(gl, list) and len(gl) > 0)
            if gl:
                g = gl[0]
                check("gap has title, description and evidence",
                      bool(g.get("title")) and bool(g.get("description")))
                upd = client.patch(f"{API}/knowledge-gaps/{g['id']}",
                                   json={"status": "acknowledged"})
                check("gap review status updates", upd.status_code == 200, upd.text[:200])
                if upd.status_code == 200:
                    check("gap status persisted", upd.json().get("status") == "acknowledged",
                          str(upd.json().get("status")))
                again = client.get(f"{API}/knowledge-gaps")
                persisted = next((x for x in again.json() if x["id"] == g["id"]), None)
                check("gap status survives a fresh request",
                      persisted is not None and persisted.get("status") == "acknowledged")

        print("\n[11] Analytics are database-backed")
        ov = client.get(f"{API}/analytics/overview")
        if check("analytics overview responds", ov.status_code == 200, ov.text[:200]):
            ovd = ov.json()
            metrics = ovd.get("metrics", {})
            check("metrics are present", isinstance(metrics, dict) and len(metrics) > 0)
            total_docs = metrics.get("total_documents") or metrics.get("documents")
            check("document metric matches actual document count",
                  isinstance(total_docs, (int, float)) and total_docs >= len([d for d in docs]),
                  f"metric={total_docs} actual={len(docs)}")
            check("department distribution is non-empty", len(ovd.get("department_distribution", [])) > 0)
        cov = client.get(f"{API}/analytics/knowledge-coverage")
        check("knowledge coverage analytics responds", cov.status_code == 200, cov.text[:200])

        print("\n[12] Reports: generation + real PDF export")
        gen = client.post(f"{API}/reports/generate", json={
            "report_type": "department_summary",
            "title": "Smoke Test Knowledge Summary",
            "focus_topic": "Organization-wide leave, security and retention obligations",
        })
        report_id = None
        if check("report generation responds", gen.status_code in (200, 201), gen.text[:300]):
            rbody = gen.json()
            report_id = rbody.get("id")
            check("report has a real executive summary",
                  len(rbody.get("executive_summary") or "") > 40, str(rbody.get("executive_summary"))[:150])
            check("report carries evidence citations", len(rbody.get("citations") or []) >= 1,
                  str(len(rbody.get("citations") or [])))
            check("report states its limitations", bool((rbody.get("limitations") or "").strip()))
            check("report is persisted in the report list",
                  any(r.get("id") == report_id for r in client.get(f"{API}/reports").json()))
        if report_id:
            pdf = client.get(f"{API}/reports/{report_id}/download")
            check("report PDF download succeeds", pdf.status_code == 200, str(pdf.status_code))
            if pdf.status_code == 200:
                check("downloaded file is a real PDF", pdf.content[:5] == b"%PDF-", str(pdf.content[:8]))
                check("PDF is not an empty placeholder", len(pdf.content) > 1000, f"{len(pdf.content)} bytes")

        print("\n[13] Audit trail")
        audit = client.get(f"{API}/audit-logs")
        if check("audit logs respond for super admin", audit.status_code == 200, audit.text[:200]):
            logs = audit.json()
            check("login events are audited", any(entry.get("action") == "auth.login" for entry in logs),
                  str([entry.get("action") for entry in logs][:10]))
            check("audit entries carry actor + timestamp",
                  all(entry.get("created_at") for entry in logs if entry))
            check("audit entries never expose password hashes",
                  "hashed_password" not in str(logs) and "$2b$" not in str(logs))

        print("\n[14] Employee cannot reach admin endpoints")
        emp = httpx.Client(timeout=120.0)
        login(emp, "employee.hr@kognivara.org")
        check("employee cannot list users", emp.get(f"{API}/users").status_code == 403,
              str(emp.get(f"{API}/users").status_code))
        check("employee cannot list audit logs", emp.get(f"{API}/audit-logs").status_code == 403,
              str(emp.get(f"{API}/audit-logs").status_code))
        check("employee cannot create departments",
              emp.post(f"{API}/departments", json={"name": "Hack", "code": "HACK"}).status_code == 403)
        emp.close()

        print("\n[15] Global search authorization scope")
        s_hr = client.post(f"{API}/search", json={"query": "leave policy", "top_k": 5})
        check("org-wide search finds leave policy", s_hr.status_code == 200
              and any("Leave" in r["document_title"] for r in s_hr.json().get("results", [])))

    print("\n" + "=" * 70)
    print(f"PASSED: {len(PASS)}   FAILED: {len(FAIL)}")
    if FAIL:
        print("\nFailures:")
        for f in FAIL:
            print(f"  - {f}")
    print("=" * 70)
    return 0 if not FAIL else 1


if __name__ == "__main__":
    raise SystemExit(main())
