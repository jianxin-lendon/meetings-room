"""Notification centre endpoints."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_permission
from ..errors import NotFoundError
from ..models import (
    CHANNEL_INAPP,
    NOTIFY_PENDING,
    NOTIFY_READ,
    NOTIFY_SENT,
    Notification,
    User,
)
from ..models import now as model_now
from ..permissions import PERM_NOTIFICATION_MANAGE
from ..schemas import NotificationOut, Page
from ..services import notifications as notification_service

router = APIRouter(tags=["通知"])


@router.get("/notifications", response_model=Page[NotificationOut], summary="我的通知")
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(50, ge=1, le=200),
    page: int = Query(1, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    notification_service.flush_pending(db)
    stmt = select(Notification).where(
        Notification.user_id == user.id,
        Notification.channel == CHANNEL_INAPP,
        Notification.status != NOTIFY_PENDING,
    )
    if unread_only:
        stmt = stmt.where(Notification.status != NOTIFY_READ)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).offset((page - 1) * limit).limit(limit)
    ).all()
    return Page[NotificationOut](
        items=[NotificationOut.model_validate(i) for i in items], total=int(total), page=page, size=limit
    )


@router.get("/notifications/unread-count", summary="未读通知数量")
def unread_count(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.flush_pending(db)
    count = db.scalar(
        select(func.count())
        .select_from(Notification)
        .where(
            Notification.user_id == user.id,
            Notification.channel == CHANNEL_INAPP,
            Notification.status == NOTIFY_SENT,
        )
    )
    return {"unread": int(count or 0)}


@router.post("/notifications/{notification_id}/read", summary="标记已读")
def mark_read(
    notification_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(Notification, notification_id)
    if not item or item.user_id != user.id:
        raise NotFoundError("通知不存在")
    if item.status != NOTIFY_READ:
        item.status = NOTIFY_READ
        item.read_at = model_now()
        db.commit()
    return {"ok": True}


@router.post("/notifications/read-all", summary="全部标记已读")
def mark_all_read(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Notification).where(
            Notification.user_id == user.id,
            Notification.channel == CHANNEL_INAPP,
            Notification.status == NOTIFY_SENT,
        )
    ).all()
    for item in rows:
        item.status = NOTIFY_READ
        item.read_at = model_now()
    db.commit()
    return {"updated": len(rows)}


@router.get("/notifications/outbox", response_model=Page[NotificationOut], summary="邮件/短信发送记录（管理员）")
def outbox(
    channel: str | None = Query(None, pattern=r"^(email|sms|inapp)$"),
    status: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    _: User = Depends(require_permission(PERM_NOTIFICATION_MANAGE)),
    db: Session = Depends(get_db),
):
    stmt = select(Notification).where(Notification.channel != CHANNEL_INAPP)
    if channel:
        stmt = stmt.where(Notification.channel == channel)
    if status:
        stmt = stmt.where(Notification.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Notification.created_at.desc()).offset((page - 1) * size).limit(size)
    ).all()
    return Page[NotificationOut](
        items=[NotificationOut.model_validate(i) for i in items], total=int(total), page=page, size=size
    )


@router.post("/notifications/flush", summary="立即发送队列中的通知（管理员）")
def flush(_: User = Depends(require_permission(PERM_NOTIFICATION_MANAGE)), db: Session = Depends(get_db)):
    sent = notification_service.flush_pending(db, limit=200)
    return {"sent": sent}


@router.post("/notifications/test", summary="给自己发送一条测试通知")
def send_test(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    notification_service.queue_notification(
        db,
        user=user,
        type_="system",
        title="测试通知",
        content="这是一条来自会议室管理系统的测试通知，" + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "。",
        channels=["inapp", "email"],
    )
    db.commit()
    sent = notification_service.flush_pending(db)
    return {"ok": True, "delivered": sent}
