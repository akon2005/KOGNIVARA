import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import List, Optional, Set

from app.okf.links import ResolvedLink, normalize_bundle_path, resolve_okf_link
from app.okf.parser import ParsedOKFDocument

KNOWN_OKF_TYPES = {
    "policy",
    "procedure",
    "decision",
    "definition",
    "control",
    "entity",
    "person",
    "system",
    "runbook",
    "guideline",
    "standard",
    "faq",
    "reference",
    "architecture",
    "note",
}
VALID_OKF_STATUSES = {"draft", "stable", "deprecated", "archived"}
_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<years>\d+)Y)?(?:(?P<months>\d+)M)?(?:(?P<weeks>\d+)W)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def parse_iso_timestamp_or_duration(
    raw_value: str,
    reference_dt: Optional[datetime] = None,
) -> Optional[datetime]:
    """Parse ISO-8601 date, datetime, or duration (e.g. P90D, P1Y) into UTC datetime."""
    val = (raw_value or "").strip()
    if not val:
        return None
    ref = reference_dt or datetime.now(timezone.utc)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    m = _ISO_DURATION_RE.match(val)
    if m and any(m.groupdict().values()):
        years = int(m.group("years") or 0)
        months = int(m.group("months") or 0)
        weeks = int(m.group("weeks") or 0)
        days = int(m.group("days") or 0) + years * 365 + months * 30 + weeks * 7
        hours = int(m.group("hours") or 0)
        minutes = int(m.group("minutes") or 0)
        seconds = int(m.group("seconds") or 0)
        return ref + timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)

    candidate = val[:-1] + "+00:00" if val.endswith("Z") else val
    try:
        dt = datetime.fromisoformat(candidate)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


@dataclass
class OKFValidationResult:
    concept_id: str
    is_valid: bool
    is_special_non_okf: bool = False
    spec_errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    resolved_links: List[ResolvedLink] = field(default_factory=list)


def validate_okf_document(
    parsed: ParsedOKFDocument,
    known_concept_ids: Optional[Set[str]] = None,
) -> OKFValidationResult:
    """
    Validate a parsed OKF document cleanly distinguishing:
    - OKF v0.3 spec conformance errors (fatal)
    - KOGNIVARA quality/link warnings (non-fatal)
    """
    spec_errors: List[str] = []
    warnings: List[str] = []
    resolved_links: List[ResolvedLink] = []

    if parsed.rel_path:
        try:
            normalize_bundle_path(parsed.rel_path)
        except ValueError as exc:
            spec_errors.append(str(exc))

    if parsed.is_special_non_okf:
        for link in parsed.links:
            rl = resolve_okf_link(
                parsed.concept_id,
                link.raw_target,
                known_concept_ids=known_concept_ids,
                link_type=link.link_type,
            )
            resolved_links.append(rl)
            if rl.is_escaped and rl.warning_message:
                spec_errors.append(rl.warning_message)
            elif rl.is_broken and rl.warning_message:
                warnings.append(rl.warning_message)
        return OKFValidationResult(
            concept_id=parsed.concept_id,
            is_valid=len(spec_errors) == 0,
            is_special_non_okf=True,
            spec_errors=spec_errors,
            warnings=warnings,
            resolved_links=resolved_links,
        )

    if parsed.parse_error:
        spec_errors.append(parsed.parse_error)

    if not parsed.has_frontmatter:
        spec_errors.append("OKF document must begin with YAML frontmatter delimited by '---'")
    else:
        raw_type = parsed.frontmatter.get("type")
        if raw_type is None or not isinstance(raw_type, str) or not raw_type.strip():
            spec_errors.append("OKF required frontmatter field 'type' must be a non-empty string")
        elif raw_type.strip().lower() not in KNOWN_OKF_TYPES:
            warnings.append(
                f"Custom concept type '{raw_type.strip()}' is not in default vocabulary (preserved per OKF extensibility)"
            )

        raw_status = parsed.frontmatter.get("status")
        if raw_status is not None:
            if not isinstance(raw_status, str) or raw_status.strip().lower() not in VALID_OKF_STATUSES:
                spec_errors.append(
                    f"Invalid OKF 'status' value '{raw_status}'; allowed values: draft, stable, deprecated, archived"
                )
            elif raw_status.strip().lower() == "deprecated" and not parsed.superseded_by:
                warnings.append("Deprecated concept should specify 'superseded_by' target reference")

        if parsed.stale_after:
            if parse_iso_timestamp_or_duration(parsed.stale_after) is None:
                spec_errors.append(
                    f"Invalid OKF 'stale_after' value '{parsed.stale_after}'; expected ISO-8601 timestamp or duration (e.g. 2026-12-31T00:00:00Z or P90D)"
                )

        if parsed.verified is not None:
            if isinstance(parsed.verified, dict):
                at_val = parsed.verified.get("at")
                if at_val is not None and parse_iso_timestamp_or_duration(str(at_val)) is None:
                    spec_errors.append(f"Invalid verified.at ISO timestamp '{at_val}'")
            elif not isinstance(parsed.verified, str):
                spec_errors.append("OKF 'verified' field must be an object ({by, at}) or actor string")

        if parsed.generated and parsed.verified is None:
            warnings.append("Machine-generated concept ('generated: true') has not been human-verified yet")

        if not parsed.frontmatter.get("title"):
            warnings.append("Recommended OKF field 'title' missing; derived title from Markdown/path")

        if not parsed.markdown_body.strip():
            warnings.append("Concept Markdown body is empty")

    for link in parsed.links:
        rl = resolve_okf_link(
            parsed.concept_id,
            link.raw_target,
            known_concept_ids=known_concept_ids,
            link_type=link.link_type,
        )
        resolved_links.append(rl)
        if rl.is_escaped and rl.warning_message:
            spec_errors.append(rl.warning_message)
        elif rl.is_broken and rl.warning_message:
            warnings.append(rl.warning_message)

    return OKFValidationResult(
        concept_id=parsed.concept_id,
        is_valid=len(spec_errors) == 0,
        is_special_non_okf=False,
        spec_errors=spec_errors,
        warnings=warnings,
        resolved_links=resolved_links,
    )
