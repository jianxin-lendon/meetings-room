"""Notification centre: templates, channel providers, outbox and reminders."""
from __future__ import annotations

import datetime as dt
import logging
import threading
from pathlib import Path

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import (
    CHANNEL_EMAIL,
    CHANNEL_INAPP,
    CHANNEL_SMS,
    NOTIFY_FAILED,
    NOTIFY_PENDING,
    NOTIFY_READ,
    NOTIFY_SENT,
    TYPE_BOOKING_APPROVED,
    TYPE_BOOKING_CANCELLED,
    TYPE_BOOKING_CREATED,
    TYPE_BOOKING_REJECTED,
    TYPE_BOOKING_UPDATED,
    TYPE_EQUIPMENT,
    TYPE_MEETING_REMINDER,
    TYPE_SYSTEM,
    Booking,
    Notification,
    User,
)
from ..models import now as model_now

logger = logging.getLogger("mrms.notify")
_write_lock = threading.Lock()

TIME_FMT = "%Y-%m-%d %H:%M"


# --------------------------------------------------------------------------
# providers
# --------------------------------------------------------------------------
def _append_outbox(kind: str, line: str) -> Path:
    settings = get_settings()
    folder = settings.outbox_path / kind
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (dt.datetime.now().strftime("%Y%m%d") + ".log")
    with _write_lock:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line.rstrip() + "\n")
    return path


def send_email(to_address: str, subject: str, body: str) -> str:
    settings = get_settings()
    if settings.email_provider == "smtp" and settings.smtp_host:
        import smtplib
        from email.header import Header
        from email.mime.text import MIMEText

        message = MIMEText(body, "plain", "utf-8")
        message["Subject"] = Header(subject, "utf-8")
        message["From"] = settings.smtp_from
        message["To"] = to_address
        if settings.smtp_use_ssl:
            server = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
            server.starttls()
        try:
            if settings.smtp_user:
                server.login(settings.smtp_user, settings.smtp_password)
            server.sendmail(settings.smtp_from, [to_address], message.as_string())
        finally:
            server.quit()
        return "smtp:" + settings.smtp_host
    path = _append_outbox(
        "email",
        "[" + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "] TO=" + to_address
        + " SUBJECT=" + subject + "\n" + body + "\n" + "-" * 60,
    )
    logger.info("EMAIL (console) -> %s | %s | %s", to_address, subject, path.name)
    return "console:" + path.name


def send_sms(phone: str, text: str) -> str:
    settings = get_settings()
    if settings.sms_provider == "http" and settings.sms_http_endpoint:
        import json
        import urllib.request

        payload = json.dumps({"phone": phone, "sign": settings.sms_sign_name, "content": text}).encode("utf-8")
        request = urllib.request.Request(
            settings.sms_http_endpoint,
            data=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer " + settings.sms_http_token},
        )
        with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - configured endpoint
            return "http:" + str(response.status)
    path = _append_outbox(
        "sms",
        "[" + dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S") + "] TO=" + phone + " " + text,
    )
    logger.info("SMS (console) -> %s | %s", phone, path.name)
    return "console:" + path.name


# --------------------------------------------------------------------------
# message templates
# --------------------------------------------------------------------------
def booking_when(booking: Booking) -> str:
    return booking.start_time.strftime(TIME_FMT) + " - " + booking.end_time.strftime("%H:%M")


def booking_where(booking: Booking) -> str:
    room = booking.room
    if not room:
        return "未知会议室"
    parts = [room.building or "", room.floor or "", room.location_desc or ""]
    detail = " ".join([p for p in parts if p]).strip()
    return room.name + ("（" + detail + "）" if detail else "")


def booking_summary(booking: Booking) -> str:
    lines = [
        "预订号：" + booking.code,
        "会议主题：" + booking.title,
        "会议室：" + booking_where(booking),
        "会议时间：" + booking_when(booking),
        "参会人数：" + str(booking.attendees),
    ]
    if booking.purpose:
        lines.append("会议用途：" + booking.purpose)
    equipment = [link.equipment.name for link in booking.equipment_links if link.equipment]
    if equipment:
        lines.append("所需设备：" + "、".join(equipment))
    lines.append("预订人：" + (booking.user.full_name if booking.user else ""))
    return "\n".join(lines)


STATUS_TEXT = {
    "pending": "待审批",
    "approved": "已确认",
    "rejected": "已拒绝",
    "cancelled": "已取消",
    "completed": "已完成",
}


# --------------------------------------------------------------------------
# queueing
# --------------------------------------------------------------------------
def queue_notification(
    db: Session,
    *,
    user: User,
    type_: str,
    title: str,
    content: str,
    channels: list[str] | None = None,
    booking_id: int | None = None,
    scheduled_at: dt.datetime | None = None,
) -> list[Notification]:
    channels = channels or [CHANNEL_INAPP]
    created: list[Notification] = []
    for channel in dict.fromkeys(channels):
        if channel == CHANNEL_EMAIL and not user.email:
            continue
        if channel == CHANNEL_SMS and not user.phone:
            continue
        item = Notification(
            user_id=user.id,
            booking_id=booking_id,
            type=type_,
            title=title,
            content=content,
            channel=channel,
            status=(NOTIFY_SENT if (channel == CHANNEL_INAPP and scheduled_at is None) else NOTIFY_PENDING),
            scheduled_at=scheduled_at,
            sent_at=model_now() if (channel == CHANNEL_INAPP and scheduled_at is None) else None,
        )
        db.add(item)
        created.append(item)
    return created


def notify_booking_created(db: Session, booking: Booking, channels: list[str] | None = None) -> None:
    status = STATUS_TEXT.get(booking.status, booking.status)
    title = "预订" + ("已提交（待审批）" if booking.status == "pending" else "已确认") + " - " + booking.title
    content = booking_summary(booking) + "\n状态：" + status
    queue_notification(
        db,
        user=booking.user,
        type_=TYPE_BOOKING_CREATED,
        title=title,
        content=content,
        channels=channels or booking.remind_channels or [CHANNEL_INAPP, CHANNEL_EMAIL],
        booking_id=booking.id,
    )
    if booking.status == "pending":
        notify_admins(
            db,
            title="待审批预订 - " + booking.title,
            content=booking_summary(booking) + "\n请管理员及时审批。",
            booking_id=booking.id,
        )


def notify_booking_updated(db: Session, booking: Booking, changes: list[str]) -> None:
    detail = "；".join(changes) if changes else "预订信息已更新"
    content = booking_summary(booking) + "\n变更内容：" + detail
    queue_notification(
        db,
        user=booking.user,
        type_=TYPE_BOOKING_UPDATED,
        title="预订已变更 - " + booking.title,
        content=content,
        channels=booking.remind_channels or [CHANNEL_INAPP, CHANNEL_EMAIL],
        booking_id=booking.id,
    )
    notify_admins(
        db,
        title="预订变更通知 - " + booking.title,
        content=booking_summary(booking) + "\n变更内容：" + detail,
        booking_id=booking.id,
    )


def notify_booking_cancelled(db: Session, booking: Booking, actor: str, reason: str, by_admin: bool = False) -> None:
    content = booking_summary(booking) + "\n取消人：" + actor + ("\n取消原因：" + (reason or "未填写"))
    if not by_admin:
        queue_notification(
            db,
            user=booking.user,
            type_=TYPE_BOOKING_CANCELLED,
            title="预订已取消 - " + booking.title,
            content=content,
            channels=booking.remind_channels or [CHANNEL_INAPP, CHANNEL_EMAIL],
            booking_id=booking.id,
        )
    notify_admins(
        db,
        title="预订取消通知 - " + booking.title,
        content=content,
        booking_id=booking.id,
    )


def notify_booking_decision(db: Session, booking: Booking, approved: bool, note: str) -> None:
    type_ = TYPE_BOOKING_APPROVED if approved else TYPE_BOOKING_REJECTED
    title = ("预订已通过审批 - " if approved else "预订被拒绝 - ") + booking.title
    content = booking_summary(booking) + "\n审批结果：" + ("通过" if approved else "拒绝")
    if note:
        content += "\n审批意见：" + note
    queue_notification(
        db,
        user=booking.user,
        type_=type_,
        title=title,
        content=content,
        channels=booking.remind_channels or [CHANNEL_INAPP, CHANNEL_EMAIL],
        booking_id=booking.id,
    )


def notify_admins(db: Session, *, title: str, content: str, booking_id: int | None = None) -> None:
    admins = db.scalars(select(User).where(User.role == "admin", User.is_active.is_(True))).all()
    for admin in admins:
        queue_notification(
            db,
            user=admin,
            type_=TYPE_SYSTEM,
            title=title,
            content=content,
            channels=[CHANNEL_INAPP, CHANNEL_EMAIL],
            booking_id=booking_id,
        )


def schedule_reminder(db: Session, booking: Booking, minutes: int | None = None) -> Notification | None:
    """Create (or refresh) the meeting-start reminder for a booking."""
    minutes = booking.reminder_minutes if minutes is None else minutes
    if minutes is None or minutes < 0:
        return None
    existing = db.scalars(
        select(Notification).where(
            Notification.booking_id == booking.id,
            Notification.type == TYPE_MEETING_REMINDER,
            Notification.channel == CHANNEL_INAPP,
        )
    ).first()
    fire_at = booking.start_time - dt.timedelta(minutes=minutes)
    content = booking_summary(booking) + "\n会议将在 " + str(minutes) + " 分钟后开始，请提前到场。"
    if existing:
        existing.scheduled_at = fire_at
        existing.content = content
        existing.status = NOTIFY_PENDING
        existing.sent_at = None
        existing.read_at = None
        return existing
    created = queue_notification(
        db,
        user=booking.user,
        type_=TYPE_MEETING_REMINDER,
        title="会议提醒 - " + booking.title,
        content=content,
        channels=[CHANNEL_INAPP],
        booking_id=booking.id,
        scheduled_at=fire_at,
    )
    return created[0] if created else None


def notify_equipment_maintenance(db: Session, equipment_name: str, content: str) -> None:
    type_ = TYPE_EQUIPMENT
    notify_admins(db, title="设备维护提醒 - " + equipment_name, content=content)


# --------------------------------------------------------------------------
# delivery
# --------------------------------------------------------------------------
def deliver(db: Session, item: Notification) -> bool:
    """Push one queued notification through its external channel."""
    if item.status == NOTIFY_SENT:
        return True
    if item.channel == CHANNEL_INAPP:
        item.status = NOTIFY_SENT
        item.sent_at = model_now()
        return True
    if item.channel == CHANNEL_EMAIL:
        try:
            detail = send_email(item.user.email, item.title, item.content)
        except Exception as exc:  # pragma: no cover - network dependent
            item.status = NOTIFY_FAILED
            item.error = str(exc)[:250]
            logger.warning("email delivery failed for notification %s: %s", item.id, exc)
            return False
        item.status = NOTIFY_SENT
        item.sent_at = model_now()
        item.error = detail[:250]
        return True
    if item.channel == CHANNEL_SMS:
        try:
            detail = send_sms(item.user.phone or "", item.title + " " + item.content)
        except Exception as exc:  # pragma: no cover - network dependent
            item.status = NOTIFY_FAILED
            item.error = str(exc)[:250]
            logger.warning("sms delivery failed for notification %s: %s", item.id, exc)
            return False
        item.status = NOTIFY_SENT
        item.sent_at = model_now()
        item.error = detail[:250]
        return True
    item.status = NOTIFY_FAILED
    item.error = "unknown channel"
    return False


def pending_statement(moment: dt.datetime, limit: int = 100):
    """Due-notification query, portable across MySQL and SQLite.

    注意：MySQL 不支持 ORDER BY ... NULLS FIRST（会报 1064），所以这里不用
    .nullsfirst()；MySQL 与 SQLite 在 ASC 排序时都把 NULL 排在最前，语义一致。
    """
    return (
        select(Notification)
        .where(
            Notification.status == NOTIFY_PENDING,
            or_(Notification.scheduled_at.is_(None), Notification.scheduled_at <= moment),
        )
        .order_by(Notification.scheduled_at.asc(), Notification.id.asc())
        .limit(limit)
    )


def flush_pending(db: Session, limit: int = 100, moment: dt.datetime | None = None) -> int:
    moment = moment or model_now()
    sent = 0
    for item in db.scalars(pending_statement(moment, limit)).all():
        if deliver(db, item):
            sent += 1
    if sent:
        db.commit()
    return sent
