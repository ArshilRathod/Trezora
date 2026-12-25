"""Append-only Audit Trail Service for TREZORA AI."""
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from app.models.entities import AuditLog


def record_audit(
    db: Session,
    actor: str,
    event_type: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    actor_role: Optional[str] = None,
    investigation_id: Optional[str] = None,
    previous_state: Optional[Dict[str, Any]] = None,
    new_state: Optional[Dict[str, Any]] = None,
    details: Optional[str] = None,
    calculation_snapshot: Optional[Dict[str, Any]] = None,
) -> AuditLog:
    entry = AuditLog(
        actor=actor,
        actor_role=actor_role,
        event_type=event_type,
        resource_type=resource_type,
        resource_id=resource_id,
        investigation_id=investigation_id,
        previous_state=previous_state,
        new_state=new_state,
        details=details,
        calculation_snapshot=calculation_snapshot,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
