"""Permission catalogue and role -> permission matrix (stored in role_permissions)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_VISITOR, RolePermission

PERM_ROOM_VIEW = "room.view"
PERM_ROOM_MANAGE = "room.manage"
PERM_EQUIPMENT_MANAGE = "equipment.manage"
PERM_BOOKING_CREATE = "booking.create"
PERM_BOOKING_UPDATE_OWN = "booking.update.own"
PERM_BOOKING_CANCEL_OWN = "booking.cancel.own"
PERM_BOOKING_CANCEL_ANY = "booking.cancel.any"
PERM_BOOKING_APPROVE = "booking.approve"
PERM_STATS_VIEW = "stats.view"
PERM_USER_MANAGE = "user.manage"
PERM_ROLE_MANAGE = "role.manage"
PERM_AUDIT_VIEW = "audit.view"
PERM_NOTIFICATION_MANAGE = "notification.manage"

PERMISSION_CATALOG: list[dict[str, str]] = [
    {"code": PERM_ROOM_VIEW, "name": "查看会议室", "group": "会议室"},
    {"code": PERM_ROOM_MANAGE, "name": "管理会议室（增删改）", "group": "会议室"},
    {"code": PERM_EQUIPMENT_MANAGE, "name": "管理设备与维护记录", "group": "设备"},
    {"code": PERM_BOOKING_CREATE, "name": "创建预订", "group": "预订"},
    {"code": PERM_BOOKING_UPDATE_OWN, "name": "修改本人预订", "group": "预订"},
    {"code": PERM_BOOKING_CANCEL_OWN, "name": "取消本人预订", "group": "预订"},
    {"code": PERM_BOOKING_CANCEL_ANY, "name": "取消任意预订", "group": "预订"},
    {"code": PERM_BOOKING_APPROVE, "name": "审批预订", "group": "预订"},
    {"code": PERM_STATS_VIEW, "name": "查看统计报表", "group": "统计"},
    {"code": PERM_USER_MANAGE, "name": "管理用户", "group": "权限"},
    {"code": PERM_ROLE_MANAGE, "name": "配置角色权限", "group": "权限"},
    {"code": PERM_AUDIT_VIEW, "name": "查看审计日志", "group": "权限"},
    {"code": PERM_NOTIFICATION_MANAGE, "name": "管理通知", "group": "通知"},
]

ALL_PERMISSIONS = [item["code"] for item in PERMISSION_CATALOG]

DEFAULT_MATRIX: dict[str, list[str]] = {
    ROLE_ADMIN: list(ALL_PERMISSIONS),
    ROLE_EMPLOYEE: [
        PERM_ROOM_VIEW,
        PERM_BOOKING_CREATE,
        PERM_BOOKING_UPDATE_OWN,
        PERM_BOOKING_CANCEL_OWN,
    ],
    ROLE_VISITOR: [
        PERM_ROOM_VIEW,
        PERM_BOOKING_CREATE,
        PERM_BOOKING_CANCEL_OWN,
    ],
}

_cache: dict[str, dict[str, bool]] = {}


def invalidate_cache() -> None:
    _cache.clear()


def load_matrix(db: Session) -> dict[str, dict[str, bool]]:
    """Materialise role -> {permission: allowed}, database rows win over defaults."""
    if _cache:
        return _cache
    matrix: dict[str, dict[str, bool]] = {
        role: {code: code in perms for code in ALL_PERMISSIONS} for role, perms in DEFAULT_MATRIX.items()
    }
    for row in db.scalars(select(RolePermission)).all():
        matrix.setdefault(row.role, {})[row.permission] = bool(row.allowed)
    _cache.update(matrix)
    return matrix


def role_permissions(db: Session, role: str) -> dict[str, bool]:
    matrix = load_matrix(db)
    return matrix.get(role, {})


def has_permission(db: Session, role: str, permission: str) -> bool:
    return bool(role_permissions(db, role).get(permission, False))
