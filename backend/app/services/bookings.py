"""Booking lifecycle: creation, conflict guarding, updates, cancellation, approval."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..errors import ConflictError, NotFoundError, PermissionDenied, ValidationError
from ..models import (
    BOOKING_APPROVED,
    BOOKING_CANCELLED,
    BOOKING_COMPLETED,
    BOOKING_PENDING,
    BOOKING_REJECTED,
    EQUIPMENT_NORMAL,
    ROLE_VISITOR,
    Booking,
    BookingEquipment,
    Equipment,
    Room,
    RoomEquipment,
    User,
)
from ..models import now as model_now
from ..schemas import BookingOut, EquipmentOut, RoomOut
from . import availability, notifications

TIME_FMT = "%Y-%m-%d %H:%M"


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def get_room(db: Session, room_id: int) -> Room:
    room = db.get(Room, room_id)
    if not room:
        raise NotFoundError("会议室不存在")
    return room


def get_booking(db: Session, booking_id: int) -> Booking:
    booking = db.get(Booking, booking_id)
    if not booking:
        raise NotFoundError("预订记录不存在")
    return booking


def generate_code(db: Session, when: dt.datetime | None = None) -> str:
    when = when or model_now()
    prefix = "BK" + when.strftime("%Y%m%d")
    total = db.scalar(select(func.count()).select_from(Booking).where(Booking.code.like(prefix + "%"))) or 0
    return prefix + "-" + str(total + 1).zfill(3)


def room_full_location(room: Room) -> str:
    parts = [room.building or "", room.floor or "", room.location_desc or ""]
    return " ".join([p for p in parts if p]).strip()


def serialize(db: Session, booking: Booking) -> BookingOut:
    payload = BookingOut.model_validate(booking)
    if booking.room:
        payload.room_name = booking.room.name
        payload.room_location = room_full_location(booking.room)
    if booking.user:
        payload.user_name = booking.user.full_name
        payload.user_department = booking.user.department
    payload.equipment = [
        EquipmentOut.model_validate(link.equipment)
        for link in booking.equipment_links
        if link.equipment is not None
    ]
    return payload


def serialize_room(room: Room) -> RoomOut:
    return RoomOut.model_validate(room)


def _load_equipment(db: Session, ids: list[int]) -> list[Equipment]:
    if not ids:
        return []
    unique_ids = list(dict.fromkeys(ids))
    items = list(db.scalars(select(Equipment).where(Equipment.id.in_(unique_ids))).all())
    missing = set(unique_ids) - {item.id for item in items}
    if missing:
        raise ValidationError("设备不存在：" + ", ".join(str(i) for i in sorted(missing)))
    blocked = [item.name for item in items if item.status not in (EQUIPMENT_NORMAL,)]
    if blocked:
        raise ValidationError("以下设备当前不可用：" + "、".join(blocked))
    return items


def _apply_equipment(db: Session, booking: Booking, equipment_ids: list[int]) -> None:
    items = _load_equipment(db, equipment_ids)
    booking.equipment_links.clear()
    for item in items:
        booking.equipment_links.append(BookingEquipment(equipment_id=item.id, quantity=1))


def _needs_approval(room: Room, user: User) -> bool:
    return bool(room.needs_approval) or user.role == ROLE_VISITOR


def _guard_conflicts(
    db: Session,
    *,
    room: Room,
    user: User,
    start: dt.datetime,
    end: dt.datetime,
    exclude_booking_id: int | None = None,
) -> None:
    availability.validate_window(room, start, end)
    if end > model_now() + dt.timedelta(days=365):
        raise ValidationError("预订时间不能超过一年以后")
    room_clashes = availability.find_room_conflicts(
        db, room.id, start, end, exclude_booking_id=exclude_booking_id, for_update=True
    )
    if room_clashes:
        first = room_clashes[0]
        raise ConflictError(
            "该时段已被预订：" + first.title + "（" + first.start_time.strftime(TIME_FMT)
            + " - " + first.end_time.strftime("%H:%M") + "）",
            detail={"conflicts": [{"id": b.id, "code": b.code, "title": b.title,
                                   "start_time": b.start_time.isoformat(), "end_time": b.end_time.isoformat()}
                                  for b in room_clashes]},
        )
    user_clashes = availability.find_user_conflicts(db, user.id, start, end, exclude_booking_id=exclude_booking_id)
    if user_clashes:
        other = user_clashes[0]
        raise ConflictError(
            "您在相同时段已有其它预订：" + other.title + "（" + other.start_time.strftime(TIME_FMT)
            + " - " + other.end_time.strftime("%H:%M") + "）",
            detail={"conflicts": [
                {"id": b.id, "code": b.code, "title": b.title,
                 "start_time": b.start_time.isoformat(), "end_time": b.end_time.isoformat()}
                for b in user_clashes
            ]},
        )


# --------------------------------------------------------------------------
# commands
# --------------------------------------------------------------------------
def create_booking(db: Session, user: User, payload) -> Booking:
    room = get_room(db, payload.room_id)
    if payload.attendees > room.capacity:
        raise ValidationError("参会人数（" + str(payload.attendees) + "）超过会议室容量（" + str(room.capacity) + "）")
    _guard_conflicts(db, room=room, user=user, start=payload.start_time, end=payload.end_time)

    pending = _needs_approval(room, user)
    booking = Booking(
        code=generate_code(db),
        room_id=room.id,
        user_id=user.id,
        title=payload.title,
        purpose=payload.purpose,
        attendees=payload.attendees,
        start_time=payload.start_time,
        end_time=payload.end_time,
        status=BOOKING_PENDING if pending else BOOKING_APPROVED,
        contact_phone=payload.contact_phone or user.phone,
        note=payload.note,
        reminder_minutes=payload.reminder_minutes,
        remind_channels=payload.remind_channels or ["inapp", "email"],
        approved_at=None if pending else model_now(),
        approved_by=None if pending else user.id,
    )
    db.add(booking)
    db.flush()
    _apply_equipment(db, booking, payload.equipment_ids)
    notifications.notify_booking_created(db, booking, payload.remind_channels)
    notifications.schedule_reminder(db, booking)
    db.commit()
    db.refresh(booking)
    return booking


def update_booking(db: Session, user: User, booking_id: int, payload, *, is_admin: bool = False) -> Booking:
    booking = get_booking(db, booking_id)
    if booking.user_id != user.id and not is_admin:
        raise PermissionDenied("只能修改本人的预订")
    if booking.status in (BOOKING_CANCELLED, BOOKING_REJECTED, BOOKING_COMPLETED):
        raise ValidationError("该预订状态为「" + booking.status + "」，无法修改")

    data = payload.model_dump(exclude_unset=True)
    if not data:
        raise ValidationError("没有需要更新的内容")

    changes: list[str] = []
    room = get_room(db, data.get("room_id", booking.room_id))
    start = data.get("start_time", booking.start_time)
    end = data.get("end_time", booking.end_time)
    time_or_room_changed = (start != booking.start_time) or (end != booking.end_time) or (room.id != booking.room_id)

    if time_or_room_changed:
        _guard_conflicts(db, room=room, user=booking.user, start=start, end=end, exclude_booking_id=booking.id)
    if "attendees" in data and data["attendees"] > room.capacity:
        raise ValidationError("参会人数超过会议室容量（" + str(room.capacity) + "）")

    if room.id != booking.room_id:
        booking.room_id = room.id
        changes.append("会议室改为 " + room.name)
    if start != booking.start_time or end != booking.end_time:
        changes.append(
            "时间改为 " + start.strftime(TIME_FMT) + " - " + end.strftime("%H:%M")
        )
        booking.start_time, booking.end_time = start, end

    for field, label in (
        ("title", "主题"),
        ("purpose", "用途"),
        ("attendees", "人数"),
        ("contact_phone", "联系电话"),
        ("note", "备注"),
        ("reminder_minutes", "提醒时间"),
    ):
        if field in data and data[field] != getattr(booking, field):
            setattr(booking, field, data[field])
            changes.append(label + "更新")

    if data.get("equipment_ids") is not None:
        _apply_equipment(db, booking, data["equipment_ids"])
        changes.append("设备需求更新")

    if time_or_room_changed and _needs_approval(room, booking.user):
        booking.status = BOOKING_PENDING
        booking.approved_at = None
        booking.approved_by = None
        changes.append("需重新审批")

    notifications.notify_booking_updated(db, booking, changes)
    notifications.schedule_reminder(db, booking)
    booking.reminder_sent_at = None
    db.commit()
    db.refresh(booking)
    return booking


def cancel_booking(db: Session, user: User, booking_id: int, reason: str = "", *, is_admin: bool = False) -> Booking:
    booking = get_booking(db, booking_id)
    if booking.user_id != user.id and not is_admin:
        raise PermissionDenied("只能取消本人的预订")
    if booking.status in (BOOKING_CANCELLED, BOOKING_REJECTED, BOOKING_COMPLETED):
        raise ValidationError("该预订状态为「" + booking.status + "」，无法取消")
    if not is_admin and booking.start_time <= model_now():
        raise ValidationError("会议已开始，如需取消请联系管理员")

    booking.status = BOOKING_CANCELLED
    booking.cancelled_by = user.id
    booking.cancelled_at = model_now()
    booking.cancel_reason = reason
    notifications.notify_booking_cancelled(db, booking, user.full_name, reason, by_admin=(booking.user_id != user.id))
    db.commit()
    db.refresh(booking)
    return booking


def decide_booking(db: Session, booking_id: int, approve: bool, note: str, admin: User) -> Booking:
    booking = get_booking(db, booking_id)
    if booking.status != BOOKING_PENDING:
        raise ValidationError("只有待审批的预订可以审批")
    if approve:
        _guard_conflicts(db, room=booking.room, user=booking.user, start=booking.start_time, end=booking.end_time, exclude_booking_id=booking.id)
        booking.status = BOOKING_APPROVED
        booking.approved_at = model_now()
        booking.approved_by = admin.id
    else:
        booking.status = BOOKING_REJECTED
        booking.approved_at = model_now()
        booking.approved_by = admin.id
    booking.decision_note = note
    notifications.notify_booking_decision(db, booking, approve, note)
    db.commit()
    db.refresh(booking)
    return booking


def auto_complete(db: Session, moment: dt.datetime | None = None) -> int:
    moment = moment or model_now()
    rows = db.scalars(
        select(Booking).where(Booking.status == BOOKING_APPROVED, Booking.end_time < moment)
    ).all()
    for booking in rows:
        booking.status = BOOKING_COMPLETED
    if rows:
        db.commit()
    return len(rows)


# --------------------------------------------------------------------------
# queries
# --------------------------------------------------------------------------
def query_bookings(
    db: Session,
    *,
    user_id: int | None = None,
    room_id: int | None = None,
    status: str | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    keyword: str | None = None,
    page: int = 1,
    size: int = 20,
    order: str = "desc",
) -> tuple[list[Booking], int]:
    stmt = select(Booking).options(
        selectinload(Booking.room), selectinload(Booking.user), selectinload(Booking.equipment_links).selectinload(BookingEquipment.equipment)
    )
    if user_id:
        stmt = stmt.where(Booking.user_id == user_id)
    if room_id:
        stmt = stmt.where(Booking.room_id == room_id)
    if status:
        stmt = stmt.where(Booking.status == status)
    if date_from:
        stmt = stmt.where(Booking.end_time >= dt.datetime.combine(date_from, dt.time.min))
    if date_to:
        stmt = stmt.where(Booking.start_time < dt.datetime.combine(date_to, dt.time.min) + dt.timedelta(days=1))
    if keyword:
        like = "%" + keyword + "%"
        stmt = stmt.where(or_(Booking.title.like(like), Booking.code.like(like), Booking.purpose.like(like)))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order_col = Booking.start_time.desc() if order == "desc" else Booking.start_time.asc()
    stmt = stmt.order_by(order_col).offset((page - 1) * size).limit(size)
    return list(db.scalars(stmt).all()), int(total)


def room_availability(db: Session, room_id: int, day: dt.date) -> dict:
    room = get_room(db, room_id)
    bookings = availability.room_day_bookings(db, room_id, day)
    slots = availability.build_slots(room, day, bookings)
    free = sum(1 for slot in slots if slot["available"])
    return {
        "room_id": room.id,
        "room_name": room.name,
        "date": day,
        "open_time": room.open_time,
        "close_time": room.close_time,
        "slot_minutes": room.slot_minutes,
        "free_slots": free,
        "total_slots": len(slots),
        "slots": slots,
    }


def room_status_now(db: Session, room: Room, moment: dt.datetime | None = None) -> dict:
    moment = moment or model_now()
    current = availability.busy_now(db, room.id, moment)
    upcoming = availability.next_booking(db, room.id, moment)
    return {
        "room_id": room.id,
        "room_name": room.name,
        "status": room.status,
        "busy": current is not None,
        "current_booking": (
            {
                "id": current.id,
                "title": current.title,
                "start_time": current.start_time.isoformat(),
                "end_time": current.end_time.isoformat(),
                "booker": current.user.full_name if current.user else "",
            }
            if current
            else None
        ),
        "next_booking": (
            {
                "id": upcoming.id,
                "title": upcoming.title,
                "start_time": upcoming.start_time.isoformat(),
                "end_time": upcoming.end_time.isoformat(),
                "booker": upcoming.user.full_name if upcoming.user else "",
            }
            if upcoming
            else None
        ),
    }


def room_equipment_names(db: Session, room_id: int) -> list[str]:
    rows = db.scalars(
        select(RoomEquipment).where(RoomEquipment.room_id == room_id)
    ).all()
    return [row.equipment.name for row in rows if row.equipment]
