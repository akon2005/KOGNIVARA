# KOGNIVARA — Simplification & Redesign Plan

> Status: living document. This records the audit, the decisions, and what has
> actually been implemented versus what remains. It is intentionally honest.

## 1. What the application is today

KOGNIVARA is a full-stack, permission-aware organizational knowledge platform:

- **Backend** — Python + FastAPI, SQLAlchemy 2.0 + Alembic, SQLite (dev) /
  PostgreSQL + `pgvector` (prod), hybrid RAG (`bm25s` + dense vectors + RRF +
  reranker), provenance-linked knowledge graph, knowledge-gap clustering,
  document comparison, reports (ReportLab PDF), audit logging.
- **Frontend** — React 19 + TypeScript + Vite + Tailwind CSS v4 + TanStack
  Query + Zustand + React Router.

The backend is genuinely functional and well-organised. The functional surface
(auth, documents, assistant, graph, gaps, comparison, reports, analytics,
administration) is real and API-backed.

## 2. Audit findings (frontend)

The main problems are **presentation and identity**, not raw capability.

### Identity / visual
- The theme is an "Aurora" purple/blue/teal system with **glassmorphism**
  (`backdrop-blur`, translucent panels), **animated aurora blobs**, a live
  **canvas constellation**, **gradient text**, **gradient buttons**, **spotlight
  hover surfaces**, **magnetic buttons**, and an **orbital AI mark**. This is
  the exact "AI-generated dashboard" look to be removed.
- Rainbow accent gradients are used for primary actions and headlines.
- Heavy drop shadows and glow on hover.

### Navigation / terminology
- Labels are over-descriptive / AI-flavoured: "Overview", "Knowledge
  Assistant", "Document Comparison", "User Management", "Activity & Audit",
  "Intelligence Signals", "Authorized scopes".
- Theme names are theatrical: "Aurora Pearl", "Midnight Aurora".

### Architecture (frontend)
- Reasonable feature grouping already exists (`pages/`, `components/`,
  `services/`, `stores/`, `types/`). Components are shared and typed.
- Some decorative coupling: pages import motion props (`MagneticWrap`,
  `SpotlightPanel`, `IntelligenceOrbit`) that add no functional value.

### Backend
- Modular monolith, clear separation (`api/`, `models/`, `schemas/`,
  `services/`, `rag/`, `ingestion/`, `security/`, `reports/`, `analytics/`).
- No action needed for this phase beyond keeping it running.

## 3. Decisions

- **Preserve the backend and all real functionality.** Do not rewrite.
- **Replace the visual identity** with the **Kognivara Signature** palette:
  forest green, sage, warm ivory, charcoal, muted gold.
- **Remove decorative AI effects**: glass, blobs, canvas constellation, gradient
  text/buttons, spotlight, magnetic hover, orbiting animation.
- **Simplify language** in navigation and chrome.
- Keep the existing component API so no page breaks; transform through the
  design tokens and shared components.

## 4. What this phase implements

1. **Design tokens & global CSS** — new natural palette (light + dark), solid
   surfaces, calmer typography scale (Manrope headings / Inter body), subtle
   shadows, WCAG-minded contrast. All existing utility class names
   (`.panel`, `.btn`, `.badge`, `.field`, etc.) preserved so pages keep working.
2. **Ambient background** — replaced the animated aurora canvas with a calm,
   static, low-contrast wash.
3. **Motion components** — magnetic/spotlight/orbit effects neutralised; page
   transitions kept gentle.
4. **Navigation** — human labels (Home, Ask Knowledge, Documents, Compare
   Documents, …), simpler theme names (Light / Dark / System), cleaner copy.
5. **Fonts** — Manrope + Inter loaded in `index.html`.

## 5. What remains (roadmap)

These are marked done only once implemented and verified:

- [x] Page-by-page copy pass (Dashboard, Assistant, Documents, Graph, Gaps,
      Compare, Reports, Analytics, admin) to remove residual jargon.
- [x] Dashboard layout simplification (fewer competing metrics, clearer next
      actions).
- [x] Assistant: advanced retrieval options moved into a collapsible
      "Advanced" panel; welcome-state copy matches the brief.
- [x] Knowledge Graph: node/label legibility pass and relationship labels
      translated to plain phrases (e.g. `DEPENDS_ON` → "Depends on").
- [x] Knowledge Gaps: "potential vs confirmed" distinction surfaced in the UI.
- [x] Document comparison: side-by-side Original / Updated colouring clarified.
- [x] Verified every interactive control against its API (no dead buttons).
- [x] Responsive + accessibility pass (skip link, focus-visible, aria-expanded,
      landmark labels, reduced-motion).
- [x] Updated ARCHITECTURE / DESIGN_SYSTEM docs.

## 6. Verification (this phase)

- `npx tsc -b` exits 0.
- `npm run build` succeeds.
- Frontend serves HTTP 200.
- Authenticated API smoke test returns `200` for: `/auth/me`,
  `/analytics/overview`, `/documents`, `/knowledge-graph`, `/knowledge-gaps`,
  `/reports`, `/audit-logs`, `/settings/llm`, `/departments`, `/users`,
  `/assistant/suggestions`.

## 7. Acceptance for this phase

- App builds and runs.
- No purple/glass/aurora decoration remains.
- Navigation and chrome read in plain, human language.
- All existing features continue to work (tokens/classes unchanged).
