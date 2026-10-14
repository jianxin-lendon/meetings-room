"""Statistics and analytics.

Aggregation is performed in Python over the rows of the requested window so
that the same code path works on MySQL and on the SQLite development
fallback. Windows are bounded by date filters and the documented deployment
target is an internal tool with modest data volumes.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    BOOKING_APPROVED,
    BOOKING_CANCELLED,
    BOOKING_COMPLETED,
    BOOKING_PENDING,
    BOOKING_REJECTED,
    Booking,
    BookingEquipment,
    Equipment,
    Room,
    RoomEquipment,
    User,
)
from ..models import now as model_now

OCCUPYING = (BOOKING_PENDING, BOOKING_APPROVED, BOOKING_COMPLETED)


def parse_range(date_from, date_to, default_days: int = 30):
    today = model_now().date()
    date_to = date_to or today
    date_from = date_from or (date_to - dt.timedelta(days=default_days - 1))
    if date_from > date_to:
        date_from, date_to = date_to, date_from
    return date_from, date_to


def _window(date_from: dt.date, date_to: dt.date):
    return dt.datetime.combine(date_from, dt.time.min), dt.datetime.combine(date_to, dt.time.min) + dt.timedelta(days=1)


def load_bookings(db: Session, date_from: dt.date, date_to: dt.date):
    start, end = _window(date_from, date_to)
    stmt = (
        select(Booking)
        .options(
            selectinload(Booking.room),
            selectinload(Booking.user),
            selectinload(Booking.equipment_links).selectinload(BookingEquipment.equipment),
        )
        .where(Booking.start_time < end, Booking.end_time > start)
        .order_by(Booking.start_time)
    )
    return list(db.scalars(stmt).all())


def _minutes(booking: Booking) -> float:
    return max(0.0, (booking.end_time - booking.start_time).total_seconds() / 60.0)


def room_open_minutes(room: Room) -> float:
    try:
        open_h, open_m = [int(x) for x in room.open_time.split(":")[:2]]
        close_h, close_m = [int(x) for x in room.close_time.split(":")[:2]]
        minutes = (close_h * 60 + close_m) - (open_h * 60 + open_m)
        return float(minutes if minutes > 0 else minutes + 24 * 60)
    except (ValueError, AttributeError):
        return 12 * 60.0


def overview(db: Session, day: dt.date | None = None) -> dict:
    day = day or model_now().date()
    rooms = list(db.scalars(select(Room)).all())
    bookings = load_bookings(db, day, day)
    today = [b for b in bookings if b.start_time.date() == day]
    active = [b for b in today if b.status in OCCUPYING]
    total_open = sum(room_open_minutes(r) for r in rooms if r.status == "available")
    booked = sum(_minutes(b) for b in active)
    pending_total = db.scalars(select(Booking).where(Booking.status == BOOKING_PENDING)).all()
    equipment_total = len(db.scalars(select(Equipment)).all())
    equipment_attention = len(db.scalars(select(Equipment).where(Equipment.status.in_(["broken", "maintenance"]))).all())
    users_total = len(db.scalars(select(User)).all())
    return {
        "date": day.isoformat(),
        "rooms_total": len(rooms),
        "rooms_available": sum(1 for r in rooms if r.status == "available"),
        "rooms_maintenance": sum(1 for r in rooms if r.status != "available"),
        "bookings_today": len(today),
        "bookings_today_active": len(active),
        "bookings_pending_total": len(pending_total),
        "booked_minutes_today": round(booked),
        "utilization_today": round(booked / total_open, 4) if total_open else 0.0,
        "equipment_total": equipment_total,
        "equipment_attention": equipment_attention,
        "users_total": users_total,
    }


def room_utilization(db: Session, date_from: dt.date, date_to: dt.date) -> list:
    days = (date_to - date_from).days + 1
    rooms = list(db.scalars(select(Room).order_by(Room.building, Room.name)).all())
    bookings = load_bookings(db, date_from, date_to)
    by_room = defaultdict(list)
    for booking in bookings:
        by_room[booking.room_id].append(booking)

    rows = []
    for room in rooms:
        items = by_room.get(room.id, [])
        active = [b for b in items if b.status in OCCUPYING]
        booked_minutes = sum(_minutes(b) for b in active)
        capacity_minutes = room_open_minutes(room) * days
        rows.append(
            {
                "room_id": room.id,
                "code": room.code,
                "name": room.name,
                "building": room.building,
                "floor": room.floor,
                "capacity": room.capacity,
                "room_type": room.room_type,
                "status": room.status,
                "bookings": len(items),
                "active_bookings": len(active),
                "cancelled": sum(1 for b in items if b.status == BOOKING_CANCELLED),
                "rejected": sum(1 for b in items if b.status == BOOKING_REJECTED),
                "booked_hours": round(booked_minutes / 60.0, 2),
                "capacity_hours": round(capacity_minutes / 60.0, 2),
                "utilization": round(booked_minutes / capacity_minutes, 4) if capacity_minutes else 0.0,
                "avg_attendees": round(sum(b.attendees for b in active) / len(active), 1) if active else 0.0,
                "seat_occupancy": round((sum(b.attendees for b in active) / len(active)) / room.capacity, 4) if active and room.capacity else 0.0,
            }
        )
    rows.sort(key=lambda item: item["utilization"], reverse=True)
    return rows


def peak_hours(db: Session, date_from: dt.date, date_to: dt.date) -> list:
    bookings = [b for b in load_bookings(db, date_from, date_to) if b.status in OCCUPYING]
    counts = Counter()
    minutes = Counter()
    for booking in bookings:
        counts[booking.start_time.hour] += 1
        cursor = booking.start_time
        while cursor < booking.end_time:
            minutes[cursor.hour] += 1
            cursor += dt.timedelta(hours=1)
    return [
        {"hour": hour, "label": str(hour).zfill(2) + ":00", "bookings": counts.get(hour, 0), "busy_hours": minutes.get(hour, 0)}
        for hour in range(24)
    ]


def weekday_heatmap(db: Session, date_from: dt.date, date_to: dt.date) -> dict:
    bookings = [b for b in load_bookings(db, date_from, date_to) if b.status in OCCUPYING]
    grid = [[0 for _ in range(24)] for _ in range(7)]
    for booking in bookings:
        weekday = booking.start_time.weekday()
        cursor = booking.start_time
        while cursor < booking.end_time:
            grid[weekday][cursor.hour] += 1
            cursor += dt.timedelta(hours=1)
    names = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
    return {"weekdays": names, "hours": [str(h).zfill(2) for h in range(24)], "grid": grid}


def trends(db: Session, date_from: dt.date, date_to: dt.date, granularity: str = "day") -> list:
    bookings = load_bookings(db, date_from, date_to)
    buckets = {}

    def key_of(moment: dt.datetime) -> str:
        if granularity == "month":
            return moment.strftime("%Y-%m")
        if granularity == "week":
            return (moment - dt.timedelta(days=moment.weekday())).strftime("%Y-%m-%d")
        return moment.strftime("%Y-%m-%d")

    cursor = dt.datetime.combine(date_from, dt.time.min)
    end = dt.datetime.combine(date_to, dt.time.min)
    while cursor <= end:
        buckets[key_of(cursor)] = {"period": key_of(cursor), "bookings": 0, "booked_hours": 0.0, "cancelled": 0}
        cursor += dt.timedelta(days=1)

    for booking in bookings:
        key = key_of(booking.start_time)
        bucket = buckets.setdefault(key, {"period": key, "bookings": 0, "booked_hours": 0.0, "cancelled": 0})
        bucket["bookings"] += 1
        if booking.status == BOOKING_CANCELLED:
            bucket["cancelled"] += 1
        elif booking.status in OCCUPYING:
            bucket["booked_hours"] += _minutes(booking) / 60.0

    result = []
    for key in sorted(buckets):
        bucket = buckets[key]
        bucket["booked_hours"] = round(bucket["booked_hours"], 2)
        result.append(bucket)
    return result


def status_distribution(db: Session, date_from: dt.date, date_to: dt.date) -> list:
    bookings = load_bookings(db, date_from, date_to)
    counter = Counter(b.status for b in bookings)
    labels = {
        BOOKING_PENDING: "待审批",
        BOOKING_APPROVED: "已确认",
        BOOKING_COMPLETED: "已完成",
        BOOKING_CANCELLED: "已取消",
        BOOKING_REJECTED: "已拒绝",
    }
    return [
        {"status": status, "name": labels.get(status, status), "count": counter.get(status, 0)}
        for status in (BOOKING_PENDING, BOOKING_APPROVED, BOOKING_COMPLETED, BOOKING_CANCELLED, BOOKING_REJECTED)
    ]


def equipment_usage(db: Session, date_from: dt.date, date_to: dt.date) -> list:
    start, end = _window(date_from, date_to)
    equipment_rows = list(db.scalars(select(Equipment).order_by(Equipment.category, Equipment.name)).all())
    installed = Counter()
    for link in db.scalars(select(RoomEquipment)).all():
        installed[link.equipment_id] += 1
    requested = Counter()
    stmt = (
        select(BookingEquipment)
        .join(Booking, Booking.id == BookingEquipment.booking_id)
        .where(Booking.start_time < end, Booking.end_time > start)
    )
    for link in db.scalars(stmt).all():
        requested[link.equipment_id] += 1
    return [
        {
            "equipment_id": item.id,
            "code": item.code,
            "name": item.name,
            "category": item.category,
            "status": item.status,
            "rooms_installed": installed.get(item.id, 0),
            "requests": requested.get(item.id, 0),
            "next_maintenance": item.next_maintenance.isoformat() if item.next_maintenance else None,
        }
        for item in equipment_rows
    ]


def department_usage(db: Session, date_from: dt.date, date_to: dt.date) -> list:
    bookings = [b for b in load_bookings(db, date_from, date_to) if b.status in OCCUPYING]
    counter = Counter()
    hours = Counter()
    for booking in bookings:
        dept = booking.user.department if booking.user and booking.user.department else "未分配"
        counter[dept] += 1
        hours[dept] += _minutes(booking) / 60.0
    return [
        {"department": dept, "bookings": counter[dept], "booked_hours": round(hours[dept], 2)}
        for dept in sorted(counter, key=lambda d: counter[d], reverse=True)
    ]
