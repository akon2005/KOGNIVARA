from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.intelligence import AuditLog


def record_audit_log(
    db: Session,
    *,
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    organization_id: Optional[str] = None,
    actor_user_id: Optional[str] = None,
    actor_email: Optional[str] = None,
    outcome: str = "success",
    ip_address: Optional[str] = None,
    metadata: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Persist an immutable audit log entry without storing secrets or raw document content."""
    safe_meta = metadata or {}
    # Strip any accidental sensitive keys
    redacted_keys = {"password", "hashed_password", "token", "api_key", "secret"}
    cleaned_meta = {
        k: ("[REDACTED]" if any(rk in k.lower() for rk in redacted_keys) else v)
        for k, v in safe_meta.items()
    }
    entry = AuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        outcome=outcome,
        ip_address=ip_address,
        metadata_json=cleaned_meta,
    )
    db.add(entry)
    db.flush()
    return entry
