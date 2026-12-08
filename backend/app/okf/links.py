import posixpath
import re
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import List, Optional, Set

_EXTERNAL_SCHEMES = ("http://", "https://", "mailto:", "tel:", "data:")
_FENCED_BLOCK_RE = re.compile(r"```.*?```|~~~.*?~~~", re.DOTALL)
_MD_LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\s]+(?:\s+\"[^\"]*\")?)\)")
_WIKI_LINK_RE = re.compile(r"\[\[([^\]]+)\]\]")


@dataclass
class ExtractedLink:
    raw_target: str
    link_type: str  # markdown_link | wikilink
    label: Optional[str] = None
    anchor: Optional[str] = None


@dataclass
class ResolvedLink:
    raw_target: str
    link_type: str
    kind: str  # internal | external | invalid
    resolved_concept_id: Optional[str] = None
    anchor: Optional[str] = None
    is_broken: bool = False
    is_escaped: bool = False
    warning_message: Optional[str] = None


def normalize_bundle_path(raw_path: str) -> str:
    """
    Normalize a bundle-relative POSIX path cleanly and reject path traversal or unsafe inputs.
    """
    if not raw_path or "\x00" in raw_path:
        raise ValueError("Empty or invalid path containing null bytes")
    if "\\" in raw_path:
        raise ValueError("Backslashes are not allowed in OKF bundle paths")
    cleaned = raw_path.strip()
    if re.match(r"^[A-Za-z]:", cleaned) or cleaned.startswith("//"):
        raise ValueError("Absolute filesystem or UNC paths are forbidden")

    cleaned = cleaned.lstrip("/")
    if not cleaned:
        raise ValueError("Path cannot be empty")

    parts = [p for p in cleaned.split("/") if p not in ("", ".")]
    stack: List[str] = []
    for part in parts:
        if part == "..":
            if not stack:
                raise ValueError(f"Path '{raw_path}' attempts to escape bundle root")
            stack.pop()
        else:
            stack.append(part)

    if not stack:
        raise ValueError(f"Path '{raw_path}' resolves outside bundle content")
    return "/".join(stack)


def path_to_concept_id(rel_path: str) -> str:
    norm = normalize_bundle_path(rel_path)
    if norm.lower().endswith(".markdown"):
        return norm[:-9]
    if norm.lower().endswith(".md"):
        return norm[:-3]
    return norm


def _strip_anchor_and_title(raw_target: str) -> tuple[str, Optional[str]]:
    target = raw_target.strip()
    # Remove optional markdown link title: path "title"
    if " " in target and (target.endswith('"') or target.endswith("'")):
        target = target.split(" ", 1)[0].strip()
    if target.startswith("<") and target.endswith(">"):
        target = target[1:-1].strip()
    anchor = None
    if "#" in target:
        base, anchor = target.split("#", 1)
        target = base
        anchor = anchor.strip() or None
    if "?" in target:
        target = target.split("?", 1)[0]
    return target.strip(), anchor


def extract_links_from_markdown(markdown_body: str) -> List[ExtractedLink]:
    if not markdown_body:
        return []
    stripped_body = _FENCED_BLOCK_RE.sub("", markdown_body)
    links: List[ExtractedLink] = []
    seen: set[tuple[str, str]] = set()

    for match in _MD_LINK_RE.finditer(stripped_body):
        label = match.group(1).strip() or None
        raw = match.group(2).strip()
        target_clean, anchor = _strip_anchor_and_title(raw)
        if not target_clean and not anchor:
            continue
        key = (raw, "markdown_link")
        if key not in seen:
            seen.add(key)
            links.append(
                ExtractedLink(raw_target=raw, link_type="markdown_link", label=label, anchor=anchor)
            )

    for match in _WIKI_LINK_RE.finditer(stripped_body):
        inner = match.group(1).strip()
        if not inner:
            continue
        label = None
        target_part = inner
        if "|" in inner:
            target_part, label = inner.split("|", 1)
            label = label.strip() or None
        target_clean, anchor = _strip_anchor_and_title(target_part)
        if not target_clean and not anchor:
            continue
        key = (target_part.strip(), "wikilink")
        if key not in seen:
            seen.add(key)
            links.append(
                ExtractedLink(
                    raw_target=target_part.strip(),
                    link_type="wikilink",
                    label=label,
                    anchor=anchor,
                )
            )
    return links


def resolve_okf_link(
    source_concept_id: str,
    raw_target: str,
    known_concept_ids: Optional[Set[str]] = None,
    link_type: str = "markdown_link",
) -> ResolvedLink:
    target_path, anchor = _strip_anchor_and_title(raw_target)
    lower = target_path.lower()

    if any(lower.startswith(scheme) for scheme in _EXTERNAL_SCHEMES):
        return ResolvedLink(
            raw_target=raw_target,
            link_type=link_type,
            kind="external",
            anchor=anchor,
            is_broken=False,
        )

    # Same-document anchor link (#section)
    if not target_path and anchor:
        return ResolvedLink(
            raw_target=raw_target,
            link_type=link_type,
            kind="internal",
            resolved_concept_id=source_concept_id,
            anchor=anchor,
            is_broken=False,
        )

    if "\\" in target_path or "\x00" in target_path or re.match(r"^[A-Za-z]:", target_path):
        return ResolvedLink(
            raw_target=raw_target,
            link_type=link_type,
            kind="invalid",
            anchor=anchor,
            is_broken=True,
            is_escaped=True,
            warning_message=f"Unsafe path syntax in link '{raw_target}'",
        )

    try:
        if target_path.startswith("/"):
            resolved_path = normalize_bundle_path(target_path)
        else:
            parent_dir = str(PurePosixPath(source_concept_id).parent)
            combined = target_path if parent_dir in ("", ".") else posixpath.join(parent_dir, target_path)
            # Detect upward escapes cleanly before normpath swallows them
            depth_parts: List[str] = []
            for seg in combined.split("/"):
                if seg in ("", "."):
                    continue
                if seg == "..":
                    if not depth_parts:
                        return ResolvedLink(
                            raw_target=raw_target,
                            link_type=link_type,
                            kind="invalid",
                            anchor=anchor,
                            is_broken=True,
                            is_escaped=True,
                            warning_message=f"Relative link '{raw_target}' escapes bundle root",
                        )
                    depth_parts.pop()
                else:
                    depth_parts.append(seg)
            if not depth_parts:
                return ResolvedLink(
                    raw_target=raw_target,
                    link_type=link_type,
                    kind="invalid",
                    anchor=anchor,
                    is_broken=True,
                    is_escaped=True,
                    warning_message=f"Relative link '{raw_target}' escapes bundle root",
                )
            resolved_path = "/".join(depth_parts)
        resolved_id = path_to_concept_id(resolved_path)
    except ValueError as exc:
        return ResolvedLink(
            raw_target=raw_target,
            link_type=link_type,
            kind="invalid",
            anchor=anchor,
            is_broken=True,
            is_escaped=True,
            warning_message=str(exc),
        )

    is_broken = False
    warn = None
    if known_concept_ids is not None:
        # Also allow index match if wikilink omits folder prefix when unique
        if resolved_id in known_concept_ids:
            is_broken = False
        elif link_type == "wikilink" and "/" not in target_path:
            matches = [cid for cid in known_concept_ids if cid.rsplit("/", 1)[-1] == resolved_id]
            if len(matches) == 1:
                resolved_id = matches[0]
                is_broken = False
            else:
                is_broken = True
                warn = f"Target concept '{resolved_id}' not found in bundle"
        else:
            is_broken = True
            warn = f"Target concept '{resolved_id}' not found in bundle"

    return ResolvedLink(
        raw_target=raw_target,
        link_type=link_type,
        kind="internal",
        resolved_concept_id=resolved_id,
        anchor=anchor,
        is_broken=is_broken,
        is_escaped=False,
        warning_message=warn,
    )
