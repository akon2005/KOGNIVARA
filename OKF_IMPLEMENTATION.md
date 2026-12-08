# KOGNIVARA — Open Knowledge Format (OKF v0.3) Implementation

KOGNIVARA implements **Open Knowledge Format (OKF v0.3)** interoperability as a core first-class knowledge subsystem (`backend/app/okf/` & `/api/v1/okf/*`), enabling portable Markdown + YAML knowledge bundles that coexist cleanly with enterprise RBAC, document provenance, and Hybrid RAG.

---

## 1. Conformance & Core Rules

Implemented in `backend/app/okf/parser.py`, `backend/app/okf/links.py`, and `backend/app/okf/validator.py`:

1. **Frontmatter Contract:**
   - Every OKF concept file begins with YAML 1.2 frontmatter (`---` delimiters) containing a required non-empty string field `type`.
   - File path relative to the bundle root minus `.md` / `.markdown` defines the canonical `concept_id` (for example, `procedures/incident-reporting-sla.md` -> `procedures/incident-reporting-sla`).
   - Preserves unknown/custom `type` values and arbitrary extension keys (`x-*` and custom YAML keys) verbatim across parse -> store -> edit -> export round-trips (`frontmatter_json` + `serialize_okf_markdown`).
2. **Safety & Strict YAML Parsing:**
   - Uses a strict `_UniqueSafeLoader(yaml.SafeLoader)` that rejects duplicate YAML keys and blocks unsafe YAML object constructors.
   - Treats all Markdown/YAML inputs strictly as data—zero script execution and zero automatic fetching of external URLs (`http://`, `https://`, `mailto:`).
3. **Special Non-OKF Markdown Files:**
   - Files named `README.md`, `AGENTS.md`, `index.md`, or `log.md` (case-insensitive) lacking OKF `type` frontmatter are classified cleanly as `is_special_non_okf=True` rather than failing OKF validation.
4. **Link Resolution & Security:**
   - Extracts `[label](target)` Markdown links and `[[target]]` / `[[target|alias]]` wikilinks outside fenced code blocks.
   - `/` links resolve relative to the bundle root; relative links resolve relative to the concept's directory without permitting `..` path escapes above the bundle root.
   - Distinguishes fatal **Spec Errors** (path traversal, symlink ZIP member, missing `type`, duplicate YAML keys, invalid ISO-8601 `stale_after`) from non-fatal **Warnings** (broken internal links, custom extension types, deprecated concepts missing `superseded_by`).

---

## 2. Database Model (`backend/app/models/okf.py`)

| Table | Purpose |
|---|---|
| `knowledge_bundles` | Bundle metadata, slug, OKF format version (`0.3`), visibility (`organization`, `department`, `restricted`), source type |
| `knowledge_concepts` | Parsed concept fields, `frontmatter_json`, `markdown_body`, canonical `raw_markdown`, SHA-256 `content_hash`, 384-d `embedding`, `verification_tier`, `stale_after` / `stale_at`, `status` |
| `knowledge_concept_versions` | Immutable per-revision snapshots (`version_number`, `raw_markdown`, `content_hash`, `change_summary`, `edited_by`) |
| `knowledge_sources` | Provenance links from concepts to source `documents`, `document_versions`, and `document_chunks` with `is_stale` freshness tracking |
| `knowledge_links` | Resolved internal links (`markdown_link`, `wikilink`, `supersedes`) with `is_broken` detection |
| `knowledge_verifications` | Lifecycle and verification audit trail (`human_verified`, `machine_extracted`, `unverified`, `disputed`) |
| `knowledge_import_jobs` | ZIP import preview & commit audit records |
| `knowledge_export_jobs` | Permission-filtered ZIP/Markdown export records tracking `concept_count` and `excluded_count` |

---

## 3. Security, Freshness & Lifecycle

- **Pre-Retrieval & Export Permission Filtering (`backend/app/security/permissions.py`):**
  - `authorized_concept_predicate` and `can_read_concept` enforce organization + department + creator visibility AND verify the user is permitted to read every linked non-deleted source `Document` referenced via `KnowledgeSource`.
  - Permission-filtered ZIP export (`export_bundle_zip`) omits unauthorized concepts completely and generates an access-safe `index.md` containing only permitted entries.
  - ZIP import (`inspect_okf_zip`) enforces file-count caps (`400`), uncompressed size bounds (`30 MB` total, `5 MB` per entry), rejects UNIX symlink entries (`stat.S_IFLNK`), and blocks `..`/backslash/absolute paths.
- **Document Sync:** Updating/re-ingesting a document marks older `KnowledgeSource` links `is_stale=True`. Tightening document visibility propagates to dependent `KnowledgeConcept` visibility so restricted sources cannot leak via OKF concepts.
- **Verification & Lifecycle (`backend/app/okf/lifecycle.py`):**
  - Distinguishes `human_verified`, `machine_extracted` (`generated: true`), `unverified`, and `disputed`.
  - Supports `draft` -> `stable` -> `deprecated` (`superseded_by`) -> `archived`, plus ISO-8601 date/duration (`P90D`, `P180D`, `2026-12-31T00:00:00Z`) staleness evaluation.
