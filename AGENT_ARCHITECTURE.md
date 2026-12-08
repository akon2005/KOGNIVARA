# KOGNIVARA — Bounded AI Agent & Human-in-the-Loop Architecture

KOGNIVARA implements a **bounded, permission-enforced tool-calling AI agent** (`backend/app/agents/` & `/api/v1/agents/*`) designed for verifiable organizational research, multi-document comparison, knowledge gap investigation, and governed OKF authoring.

---

## 1. Core Components

| Module | Responsibility |
|---|---|
| `app/agents/registry.py` | Typed allowlisted tool registry (`TOOL_REGISTRY`) with Pydantic argument validation, `access_mode` (`read` vs `write`), `requires_approval` classification, and per-call ACL enforcement (`CurrentUser`). |
| `app/agents/router.py` | Deterministic task router classifying requests into workflows: `agentic_research`, `multi_document_comparison`, `gap_investigation`, `okf_proposal`, or `evidence_report`. |
| `app/agents/orchestrator.py` | Bounded state machine enforcing `max_steps` and `max_tool_calls`, recording `AgentStep`, `AgentToolCall`, `AgentEvent`, corrective retrieval retries, and pausing cleanly on `awaiting_approval` when write proposals are emitted. |
| `app/agents/approvals.py` | Human-in-the-loop decision engine (`approve_agent_proposal`, `reject_agent_proposal`) enforcing admin/reviewer privileges (forbidding employee self-approval) and executing approved changes with audit logging. |

---

## 2. Registered Tool Inventory (`TOOL_REGISTRY`)

### Read Tools (Immediate Execution Within ACLs)
- `search_knowledge` — Hybrid + OKF + Graph retrieval strictly filtered to authorized documents.
- `search_okf_concepts` — Permission-filtered lookup across OKF Knowledge Studio concepts.
- `read_document` — Reads authorized document sections/chunks (denies restricted docs).
- `inspect_source` — Inspects chunk/concept SHA-256 provenance and locators.
- `explore_knowledge_graph` — Bounded 1–2 hop BFS + hub topology traversal.
- `compare_documents` — Exact + semantic clause comparison between authorized documents.
- `investigate_knowledge_gaps` — Queries clustered knowledge gaps in user's permitted scope.
- `verify_claim` — Evaluates evidence sufficiency & contradictions for a claim.

### Write & Governed Tools
- `generate_report` — Compiles grounded PDF/JSON report strictly from authorized evidence.
- `create_okf_candidate` (**Approval Required**) — Queues an `AgentApproval(status="pending")` proposal instead of directly mutating Knowledge Studio.
- `propose_knowledge_update` (**Approval Required**) — Queues an OKF update/deprecation proposal for human review.
- `export_knowledge_bundle` (**Approval Required**) — Queues a bundle export approval item.

---

## 3. Governance & Safety Controls

1. **Zero Silent State Mutation:** Any `requires_approval=True` tool stops the agent in `status="awaiting_approval"` with an explicit `AgentApproval` record containing proposed payload, rationale, and requester ID.
2. **No Self-Approval Privilege Escalation:** Employees cannot approve write proposals (`403 Forbidden` enforced in `_assert_can_decide_approval`); an authorized `department_admin` (for that department) or `super_admin` must explicitly approve or reject.
3. **Bounded Loops:** Execution halts cleanly if `step_count >= max_steps` or `tool_call_count >= max_tool_calls`, or immediately upon user cancellation (`POST /api/v1/agents/runs/{id}/cancel`).
4. **Persisted Real-Time Event Log:** Every step transition, tool invocation, approval gate, and completion emits a numbered `AgentEvent` row streamed over SSE (`GET /api/v1/agents/runs/{id}/events`).
