"""Time-slot generation, open-hours checks and conflict detection."""
from __future__ import annotations

import datetime as dt

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from ..errors import ValidationError
from ..models import BOOKING_ACTIVE_STATUSES, Booking, Room

TIME_FMT = "%H:%M"


def parse_time(value: str) -> dt.time:
    hour, minute = value.split(":")[:2]
    return dt.time(int(hour), int(minute))


def day_bounds(room: Room, day: dt.date) -> tuple[dt.datetime, dt.datetime]:
    start = dt.datetime.combine(day, parse_time(room.open_time))
    end = dt.datetime.combine(day, parse_time(room.close_time))
    if end <= start:
        end = start + dt.timedelta(hours=24)
    return start, end


def within_open_hours(room: Room, start: dt.datetime, end: dt.datetime) -> bool:
    open_start, open_end = day_bounds(room, start.date())
    close_start, close_end = day_bounds(room, end.date())
    return start >= open_start and end <= max(open_end, close_end)


def find_room_conflicts(
    db: Session,
    room_id: int,
    start: dt.datetime,
    end: dt.datetime,
    exclude_booking_id: int | None = None,
    for_update: bool = False,
) -> list[Booking]:
    """Overlap query: existing.start < new.end AND existing.end > new.start."""
    stmt = select(Booking).where(
        Booking.room_id == room_id,
        Booking.status.in_(BOOKING_ACTIVE_STATUSES),
        Booking.start_time < end,
        Booking.end_time > start,
    )
    if exclude_booking_id:
        stmt = stmt.where(Booking.id != exclude_booking_id)
    stmt = stmt.order_by(Booking.start_time)
    if for_update:
        stmt = stmt.with_for_update()
    return list(db.scalars(stmt).all())


def find_user_conflicts(
    db: Session,
    user_id: int,
    start: dt.datetime,
    end: dt.datetime,
    exclude_booking_id: int | None = None,
) -> list[Booking]:
    """Prevent the same person from being double-booked in two rooms."""
    stmt = select(Booking).where(
        Booking.user_id == user_id,
        Booking.status.in_(BOOKING_ACTIVE_STATUSES),
        Booking.start_time < end,
        Booking.end_time > start,
    )
    if exclude_booking_id:
        stmt = stmt.where(Booking.id != exclude_booking_id)
    return list(db.scalars(stmt.order_by(Booking.start_time)).all())


def room_day_bookings(db: Session, room_id: int, day: dt.date, ignore_booking_id: int | None = None) -> list[Booking]:
    day_start = dt.datetime.combine(day, dt.time.min)
    day_end = day_start + dt.timedelta(days=1)
    stmt = (
        select(Booking)
        .where(
            Booking.room_id == room_id,
            Booking.status.in_(BOOKING_ACTIVE_STATUSES),
            Booking.start_time < day_end,
            Booking.end_time > day_start,
        )
        .order_by(Booking.start_time)
    )
    if ignore_booking_id:
        stmt = stmt.where(Booking.id != ignore_booking_id)
    return list(db.scalars(stmt).all())


def build_slots(room: Room, day: dt.date, bookings: list[Booking]) -> list[dict]:
    """Slice the room open window into fixed slots and tag each one."""
    slot_minutes = room.slot_minutes or 30
    open_start, open_end = day_bounds(room, day)
    slots: list[dict] = []
    cursor = open_start
    step = dt.timedelta(minutes=slot_minutes)
    while cursor < open_end:
        slot_end = min(cursor + step, open_end)
        slot = {
            "start": cursor,
            "end": slot_end,
            "label": cursor.strftime(TIME_FMT) + "-" + slot_end.strftime(TIME_FMT),
            "available": True,
            "booking_id": None,
            "booking_title": None,
            "booker": None,
            "status": None,
        }
        for booking in bookings:
            if booking.start_time < slot_end and booking.end_time > cursor:
                slot.update(
                    available=False,
                    booking_id=booking.id,
                    booking_title=booking.title,
                    booker=(booking.user.full_name if booking.user else None),
                    status=booking.status,
                )
                break
        slots.append(slot)
        cursor = slot_end
    return slots


def validate_window(room: Room, start: dt.datetime, end: dt.datetime) -> None:
    if end <= start:
        raise ValidationError("结束时间必须晚于开始时间")
    if room.status != "available":
        raise ValidationError("该会议室当前不可用（状态：" + room.status + "）")
    if not within_open_hours(room, start, end):
        raise ValidationError(
            "预订时间需在会议室开放时段内（" + room.open_time + " - " + room.close_time + "）"
        )


def busy_now(db: Session, room_id: int, moment: dt.datetime | None = None) -> Booking | None:
    moment = moment or dt.datetime.now()
    stmt = select(Booking).where(
        Booking.room_id == room_id,
        Booking.status.in_(BOOKING_ACTIVE_STATUSES),
        Booking.start_time <= moment,
        Booking.end_time > moment,
    )
    return db.scalars(stmt.order_by(Booking.start_time)).first()


def next_booking(db: Session, room_id: int, moment: dt.datetime | None = None) -> Booking | None:
    moment = moment or dt.datetime.now()
    stmt = (
        select(Booking)
        .where(
            Booking.room_id == room_id,
            Booking.status.in_(BOOKING_ACTIVE_STATUSES),
            Booking.start_time > moment,
        )
        .order_by(Booking.start_time)
    )
    return db.scalars(stmt).first()
