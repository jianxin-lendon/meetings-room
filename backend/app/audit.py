"""Audit trail helper."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import AuditLog, User


def log_action(
    db: Session,
    *,
    user: User | None,
    action: str,
    entity: str = "",
    entity_id: int | str = "",
    detail: str = "",
    ip: str = "",
    commit: bool = False,
) -> AuditLog:
    entry = AuditLog(
        user_id=user.id if user else None,
        username=user.username if user else "system",
        action=action,
        entity=entity,
        entity_id=str(entity_id),
        detail=detail[:2000],
        ip=ip,
    )
    db.add(entry)
    if commit:
        db.commit()
    return entry
