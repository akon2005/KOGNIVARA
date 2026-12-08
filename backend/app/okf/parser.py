import hashlib
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional

import yaml

from app.okf.links import ExtractedLink, extract_links_from_markdown, path_to_concept_id

SPECIAL_NON_OKF_FILENAMES = {"readme.md", "agents.md", "index.md", "log.md"}
_ORDERED_OKF_KEYS = [
    "type",
    "title",
    "description",
    "status",
    "tags",
    "sources",
    "verified",
    "generated",
    "stale_after",
    "superseded_by",
]


class DuplicateYAMLKeyError(yaml.constructor.ConstructorError):
    """Raised when duplicate keys appear inside OKF YAML frontmatter."""


class _UniqueSafeLoader(yaml.SafeLoader):
    pass


def _construct_mapping_no_duplicates(loader: _UniqueSafeLoader, node: yaml.nodes.MappingNode, deep: bool = False):
    mapping = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            hash(key)
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found unhashable key ({exc})",
                key_node.start_mark,
            ) from exc
        if key in mapping:
            raise DuplicateYAMLKeyError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate YAML key '{key}'",
                key_node.start_mark,
            )
        value = loader.construct_object(value_node, deep=deep)
        mapping[key] = value
    return mapping


_UniqueSafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_mapping_no_duplicates,
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _derive_heading_title(markdown_body: str, rel_path: Optional[str]) -> str:
    for line in markdown_body.splitlines():
        s = line.strip()
        if s.startswith("# "):
            return s[2:].strip()[:280]
    if rel_path:
        cid = path_to_concept_id(rel_path)
        return cid.rsplit("/", 1)[-1].replace("-", " ").replace("_", " ").title()[:280]
    return "Untitled Concept"


@dataclass
class ParsedOKFDocument:
    rel_path: Optional[str]
    concept_id: str
    is_special_non_okf: bool = False
    has_frontmatter: bool = False
    parse_error: Optional[str] = None
    concept_type: Optional[str] = None
    title: str = ""
    description: Optional[str] = None
    tags: List[str] = field(default_factory=list)
    sources: List[Any] = field(default_factory=list)
    verified: Any = None
    generated: bool = False
    stale_after: Optional[str] = None
    status: str = "draft"
    superseded_by: Optional[str] = None
    frontmatter: Dict[str, Any] = field(default_factory=dict)
    markdown_body: str = ""
    raw_markdown: str = ""
    content_hash: str = ""
    links: List[ExtractedLink] = field(default_factory=list)


def parse_okf_markdown(raw_text: str, rel_path: Optional[str] = None) -> ParsedOKFDocument:
    text = raw_text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    basename = rel_path.rsplit("/", 1)[-1].lower() if rel_path else ""
    is_special_name = basename in SPECIAL_NON_OKF_FILENAMES
    concept_id = path_to_concept_id(rel_path) if rel_path else "untitled-concept"

    frontmatter_raw: Optional[str] = None
    markdown_body = text
    has_fm = False

    lines = text.splitlines()
    if lines and lines[0].strip() == "---":
        end_idx = None
        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                end_idx = idx
                break
        if end_idx is None:
            return ParsedOKFDocument(
                rel_path=rel_path,
                concept_id=concept_id,
                has_frontmatter=True,
                parse_error="Unclosed YAML frontmatter delimiter '---'",
                markdown_body=text,
                raw_markdown=raw_text,
                content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        has_fm = True
        frontmatter_raw = "\n".join(lines[1:end_idx])
        markdown_body = "\n".join(lines[end_idx + 1 :]).lstrip("\n")

    if not has_fm:
        links = extract_links_from_markdown(markdown_body)
        return ParsedOKFDocument(
            rel_path=rel_path,
            concept_id=concept_id,
            is_special_non_okf=is_special_name,
            has_frontmatter=False,
            title=_derive_heading_title(markdown_body, rel_path),
            markdown_body=markdown_body,
            raw_markdown=raw_text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            links=links,
        )

    try:
        loaded = yaml.load(frontmatter_raw or "", Loader=_UniqueSafeLoader)
    except DuplicateYAMLKeyError as exc:
        return ParsedOKFDocument(
            rel_path=rel_path,
            concept_id=concept_id,
            has_frontmatter=True,
            parse_error=f"Duplicate key in YAML frontmatter: {exc.problem}",
            markdown_body=markdown_body,
            raw_markdown=raw_text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )
    except yaml.YAMLError as exc:
        return ParsedOKFDocument(
            rel_path=rel_path,
            concept_id=concept_id,
            has_frontmatter=True,
            parse_error=f"Malformed YAML frontmatter: {exc}",
            markdown_body=markdown_body,
            raw_markdown=raw_text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )

    if loaded is None:
        loaded = {}
    if not isinstance(loaded, dict):
        return ParsedOKFDocument(
            rel_path=rel_path,
            concept_id=concept_id,
            has_frontmatter=True,
            parse_error="YAML frontmatter must be a key-value mapping object",
            markdown_body=markdown_body,
            raw_markdown=raw_text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )

    fm = _json_safe(loaded)
    raw_type = fm.get("type")
    if is_special_name and raw_type is None:
        links = extract_links_from_markdown(markdown_body)
        return ParsedOKFDocument(
            rel_path=rel_path,
            concept_id=concept_id,
            is_special_non_okf=True,
            has_frontmatter=True,
            title=str(fm.get("title") or _derive_heading_title(markdown_body, rel_path)),
            frontmatter=fm,
            markdown_body=markdown_body,
            raw_markdown=raw_text,
            content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            links=links,
        )

    concept_type = raw_type.strip() if isinstance(raw_type, str) else None
    if concept_type == "":
        concept_type = None

    title_val = fm.get("title")
    title = str(title_val).strip() if title_val is not None and str(title_val).strip() else _derive_heading_title(markdown_body, rel_path)
    desc_val = fm.get("description")
    description = str(desc_val).strip() if desc_val is not None and str(desc_val).strip() else None

    raw_tags = fm.get("tags")
    if isinstance(raw_tags, list):
        tags = [str(t).strip() for t in raw_tags if str(t).strip()]
    elif isinstance(raw_tags, str):
        tags = [t.strip() for t in re.split(r"[,;]", raw_tags) if t.strip()]
    else:
        tags = []

    raw_sources = fm.get("sources")
    sources = raw_sources if isinstance(raw_sources, list) else ([raw_sources] if raw_sources is not None else [])

    generated = bool(fm.get("generated", False))
    stale_after = str(fm["stale_after"]).strip() if fm.get("stale_after") is not None else None
    status_val = str(fm.get("status", "draft")).strip() if fm.get("status") is not None else "draft"
    superseded_by = str(fm["superseded_by"]).strip() if fm.get("superseded_by") is not None else None

    links = extract_links_from_markdown(markdown_body)
    return ParsedOKFDocument(
        rel_path=rel_path,
        concept_id=concept_id,
        is_special_non_okf=False,
        has_frontmatter=True,
        concept_type=concept_type,
        title=title[:300],
        description=description,
        tags=tags,
        sources=sources,
        verified=fm.get("verified"),
        generated=generated,
        stale_after=stale_after,
        status=status_val,
        superseded_by=superseded_by,
        frontmatter=fm,
        markdown_body=markdown_body,
        raw_markdown=raw_text,
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        links=links,
    )


def serialize_okf_markdown(frontmatter: Dict[str, Any], markdown_body: str) -> str:
    """Serialize OKF frontmatter + Markdown cleanly while preserving unknown and x-* fields."""
    ordered: Dict[str, Any] = {}
    for key in _ORDERED_OKF_KEYS:
        if key in frontmatter and frontmatter[key] is not None:
            ordered[key] = frontmatter[key]
    for key, val in frontmatter.items():
        if key not in ordered and val is not None:
            ordered[key] = val

    yaml_text = yaml.safe_dump(
        ordered,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=1000,
    ).strip()
    body = (markdown_body or "").lstrip("\n").rstrip()
    if body:
        return f"---\n{yaml_text}\n---\n\n{body}\n"
    return f"---\n{yaml_text}\n---\n"
