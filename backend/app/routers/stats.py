"""Statistics, analytics and audit endpoints."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_permission
from ..models import AuditLog, User
from ..permissions import PERM_AUDIT_VIEW, PERM_STATS_VIEW
from ..schemas import AuditOut, Page
from ..services import stats as stats_service

router = APIRouter(tags=["统计与分析"])


@router.get("/stats/overview", summary="总览指标")
def overview(
    day: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    return stats_service.overview(db, day)


@router.get("/stats/rooms", summary="会议室使用率")
def room_stats(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    rows = stats_service.room_utilization(db, start, end)
    return {
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "items": rows,
        "summary": {
            "rooms": len(rows),
            "bookings": sum(r["bookings"] for r in rows),
            "booked_hours": round(sum(r["booked_hours"] for r in rows), 2),
            "avg_utilization": round(sum(r["utilization"] for r in rows) / len(rows), 4) if rows else 0.0,
        },
    }


@router.get("/stats/peak-hours", summary="高峰时段")
def peak_hours(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    rows = stats_service.peak_hours(db, start, end)
    busiest = max(rows, key=lambda r: r["bookings"]) if rows else None
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "items": rows, "busiest": busiest}


@router.get("/stats/heatmap", summary="星期/时段热力图")
def heatmap(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    return stats_service.weekday_heatmap(db, start, end)


@router.get("/stats/trends", summary="使用趋势")
def trends(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    granularity: str = Query("day", pattern=r"^(day|week|month)$"),
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    return {
        "date_from": start.isoformat(),
        "date_to": end.isoformat(),
        "granularity": granularity,
        "items": stats_service.trends(db, start, end, granularity),
    }


@router.get("/stats/status", summary="预订状态分布")
def status_distribution(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    return {"items": stats_service.status_distribution(db, start, end)}


@router.get("/stats/equipment", summary="设备利用率")
def equipment_stats(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "items": stats_service.equipment_usage(db, start, end)}


@router.get("/stats/departments", summary="部门使用情况")
def department_stats(
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    _: User = Depends(require_permission(PERM_STATS_VIEW)),
    db: Session = Depends(get_db),
):
    start, end = stats_service.parse_range(date_from, date_to)
    return {"date_from": start.isoformat(), "date_to": end.isoformat(), "items": stats_service.department_usage(db, start, end)}


@router.get("/audit/logs", response_model=Page[AuditOut], summary="审计日志")
def audit_logs(
    keyword: str | None = None,
    action: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    _: User = Depends(require_permission(PERM_AUDIT_VIEW)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if keyword:
        like = "%" + keyword + "%"
        stmt = stmt.where(AuditLog.detail.like(like) | AuditLog.username.like(like) | AuditLog.entity.like(like))
    if action:
        stmt = stmt.where(AuditLog.action == action)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)).all()
    return Page[AuditOut](items=[AuditOut.model_validate(i) for i in items], total=int(total), page=page, size=size)
