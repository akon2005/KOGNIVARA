import io
import stat
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy.orm import Session

from app.models.okf import KnowledgeBundle, KnowledgeConcept, KnowledgeImportJob
from app.okf.concepts import sync_concept_links_for_bundle, upsert_okf_concept
from app.okf.links import normalize_bundle_path
from app.okf.parser import parse_okf_markdown
from app.okf.validator import validate_okf_document
from app.security.rbac import CurrentUser

MAX_ZIP_FILES = 400
MAX_TOTAL_UNCOMPRESSED_BYTES = 30 * 1024 * 1024
MAX_ENTRY_BYTES = 5 * 1024 * 1024


@dataclass
class ImportEntryReport:
    path: str
    concept_id: Optional[str]
    kind: str  # okf_concept | special_non_okf | rejected
    concept_type: Optional[str] = None
    title: Optional[str] = None
    is_valid: bool = True
    spec_errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class ImportPreviewSummary:
    filename: str
    file_count: int
    okf_count: int
    special_count: int
    valid_count: int
    warning_count: int
    error_count: int
    entries: List[ImportEntryReport] = field(default_factory=list)
    special_files: Dict[str, str] = field(default_factory=dict)


def _strip_single_root_folder(paths: List[str]) -> Dict[str, str]:
    """If a zip has a single top-level directory (e.g. bundle-v1/...), strip that prefix safely."""
    non_empty = [p for p in paths if "/" in p]
    if not non_empty:
        return {p: p for p in paths}
    top_dirs = {p.split("/", 1)[0] for p in paths}
    if len(top_dirs) == 1 and all("/" in p for p in paths):
        prefix = next(iter(top_dirs)) + "/"
        return {p: p[len(prefix) :] for p in paths}
    return {p: p for p in paths}


def inspect_okf_zip(filename: str, zip_bytes: bytes) -> Tuple[ImportPreviewSummary, Dict[str, str]]:
    if not zip_bytes.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid ZIP signature: expected PK archive")

    entries: List[ImportEntryReport] = []
    raw_okf_texts: Dict[str, str] = {}
    special_files: Dict[str, str] = {}
    total_bytes = 0

    try:
        zf = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise ValueError("Corrupted OKF ZIP archive") from exc

    with zf:
        infos = [
            zi
            for zi in zf.infolist()
            if not zi.is_dir()
            and not zi.filename.startswith("__MACOSX/")
            and not zi.filename.rsplit("/", 1)[-1].startswith(".")
        ]
        if len(infos) > MAX_ZIP_FILES:
            raise ValueError(f"ZIP exceeds maximum allowed {MAX_ZIP_FILES} files")

        # Validate security constraints on every member first
        candidate_paths: List[str] = []
        valid_infos: Dict[str, zipfile.ZipInfo] = {}
        for zi in infos:
            mode = (zi.external_attr >> 16) & 0o170000
            if mode == stat.S_IFLNK:
                raise ValueError(f"Symlink entry '{zi.filename}' is forbidden in OKF import")
            if zi.file_size > MAX_ENTRY_BYTES:
                raise ValueError(f"Entry '{zi.filename}' exceeds {MAX_ENTRY_BYTES // (1024 * 1024)}MB size limit")
            total_bytes += zi.file_size
            if total_bytes > MAX_TOTAL_UNCOMPRESSED_BYTES:
                raise ValueError("Archive uncompressed size exceeds 30MB security limit")

            norm = normalize_bundle_path(zi.filename)
            candidate_paths.append(norm)
            valid_infos[norm] = zi

        rel_map = _strip_single_root_folder(candidate_paths)

        # Collect Markdown files & determine known concept IDs first for bundle-wide link resolution
        parsed_docs = []
        known_ids: Set[str] = set()
        for norm_orig, rel_path in rel_map.items():
            if not rel_path.lower().endswith((".md", ".markdown")):
                continue
            zi = valid_infos[norm_orig]
            raw_bytes = zf.read(zi.filename)
            if b"\x00" in raw_bytes[:4096]:
                entries.append(
                    ImportEntryReport(
                        path=rel_path,
                        concept_id=None,
                        kind="rejected",
                        is_valid=False,
                        spec_errors=["Binary null bytes detected in Markdown file"],
                    )
                )
                continue
            try:
                text = raw_bytes.decode("utf-8")
            except UnicodeDecodeError:
                entries.append(
                    ImportEntryReport(
                        path=rel_path,
                        concept_id=None,
                        kind="rejected",
                        is_valid=False,
                        spec_errors=["File must be valid UTF-8"],
                    )
                )
                continue

            parsed = parse_okf_markdown(text, rel_path=rel_path)
            parsed_docs.append((rel_path, text, parsed))
            if not parsed.is_special_non_okf and parsed.concept_type:
                known_ids.add(parsed.concept_id)
            elif parsed.is_special_non_okf:
                special_files[rel_path] = text

        for rel_path, text, parsed in parsed_docs:
            validation = validate_okf_document(parsed, known_concept_ids=known_ids)
            is_special = parsed.is_special_non_okf
            entries.append(
                ImportEntryReport(
                    path=rel_path,
                    concept_id=None if is_special else parsed.concept_id,
                    kind="special_non_okf" if is_special else ("okf_concept" if validation.is_valid else "rejected"),
                    concept_type=parsed.concept_type,
                    title=parsed.title,
                    is_valid=validation.is_valid,
                    spec_errors=validation.spec_errors,
                    warnings=validation.warnings,
                )
            )
            if not is_special and validation.is_valid:
                raw_okf_texts[parsed.concept_id] = text

    okf_entries = [e for e in entries if e.kind != "special_non_okf"]
    summary = ImportPreviewSummary(
        filename=filename,
        file_count=len(entries),
        okf_count=len(okf_entries),
        special_count=sum(1 for e in entries if e.kind == "special_non_okf"),
        valid_count=sum(1 for e in okf_entries if e.is_valid),
        warning_count=sum(len(e.warnings) for e in entries),
        error_count=sum(1 for e in entries if not e.is_valid),
        entries=entries,
        special_files=special_files,
    )
    return summary, raw_okf_texts


def preview_okf_zip_import(
    db: Session,
    actor_user: CurrentUser,
    filename: str,
    zip_bytes: bytes,
    bundle_id: Optional[str] = None,
) -> Tuple[ImportPreviewSummary, KnowledgeImportJob]:
    preview, _ = inspect_okf_zip(filename, zip_bytes)
    job = KnowledgeImportJob(
        organization_id=actor_user.organization_id,
        bundle_id=bundle_id,
        initiated_by=actor_user.id,
        filename=filename[:250],
        status="preview",
        file_count=preview.file_count,
        imported_count=0,
        warning_count=preview.warning_count,
        error_count=preview.error_count,
        summary_json={
            "okf_count": preview.okf_count,
            "special_count": preview.special_count,
            "valid_count": preview.valid_count,
            "special_paths": sorted(preview.special_files.keys()),
        },
    )
    db.add(job)
    db.commit()
    return preview, job


def commit_okf_zip_import(
    db: Session,
    actor_user: CurrentUser,
    bundle: KnowledgeBundle,
    filename: str,
    zip_bytes: bytes,
    visibility: Optional[str] = None,
    department_id: Optional[str] = None,
) -> Tuple[ImportPreviewSummary, KnowledgeImportJob, List[KnowledgeConcept]]:
    preview, raw_okf_texts = inspect_okf_zip(filename, zip_bytes)

    job = KnowledgeImportJob(
        organization_id=actor_user.organization_id,
        bundle_id=bundle.id,
        initiated_by=actor_user.id,
        filename=filename[:250],
        status="importing",
        file_count=preview.file_count,
        warning_count=preview.warning_count,
        error_count=preview.error_count,
    )
    db.add(job)
    db.flush()

    if preview.special_files:
        meta = dict(bundle.metadata_json or {})
        meta["special_non_okf_files"] = {
            k: v[:12000] for k, v in preview.special_files.items()
        }
        bundle.metadata_json = meta

    imported_concepts: List[KnowledgeConcept] = []
    for cid, raw_md in raw_okf_texts.items():
        concept, _ = upsert_okf_concept(
            db,
            bundle,
            actor_user,
            concept_id=cid,
            raw_markdown=raw_md,
            visibility=visibility or bundle.visibility,
            department_id=department_id if department_id is not None else bundle.department_id,
            change_summary=f"Imported from OKF bundle archive '{filename}'",
        )
        imported_concepts.append(concept)

    sync_concept_links_for_bundle(db, bundle.id)
    now = datetime.now(timezone.utc)
    job.status = "completed"
    job.imported_count = len(imported_concepts)
    job.completed_at = now
    job.summary_json = {
        "bundle_id": bundle.id,
        "imported_concept_ids": [c.concept_id for c in imported_concepts],
        "special_paths": sorted(preview.special_files.keys()),
        "error_count": preview.error_count,
        "warning_count": preview.warning_count,
    }
    db.commit()
    return preview, job, imported_concepts
