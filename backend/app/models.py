"""ORM models for the Meeting Room Management System.

The schema is intentionally portable between MySQL 8 (production) and SQLite
(development fallback). Enum-like columns are stored as short strings so the
same DDL works on both engines; the authoritative MySQL DDL lives in
sql/schema.sql.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

# --------------------------------------------------------------------------
# Domain constants
# --------------------------------------------------------------------------
ROLE_ADMIN = "admin"
ROLE_EMPLOYEE = "employee"
ROLE_VISITOR = "visitor"
ROLES = (ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_VISITOR)

ROOM_AVAILABLE = "available"
ROOM_MAINTENANCE = "maintenance"
ROOM_DISABLED = "disabled"
ROOM_STATUSES = (ROOM_AVAILABLE, ROOM_MAINTENANCE, ROOM_DISABLED)

BOOKING_PENDING = "pending"
BOOKING_APPROVED = "approved"
BOOKING_REJECTED = "rejected"
BOOKING_CANCELLED = "cancelled"
BOOKING_COMPLETED = "completed"
BOOKING_STATUSES = (BOOKING_PENDING, BOOKING_APPROVED, BOOKING_REJECTED, BOOKING_CANCELLED, BOOKING_COMPLETED)
#: statuses that occupy a room for conflict detection
BOOKING_ACTIVE_STATUSES = (BOOKING_PENDING, BOOKING_APPROVED)

EQUIPMENT_NORMAL = "normal"
EQUIPMENT_MAINTENANCE = "maintenance"
EQUIPMENT_BROKEN = "broken"
EQUIPMENT_RETIRED = "retired"
EQUIPMENT_STATUSES = (EQUIPMENT_NORMAL, EQUIPMENT_MAINTENANCE, EQUIPMENT_BROKEN, EQUIPMENT_RETIRED)

NOTIFY_PENDING = "pending"
NOTIFY_SENT = "sent"
NOTIFY_FAILED = "failed"
NOTIFY_READ = "read"

CHANNEL_INAPP = "inapp"
CHANNEL_EMAIL = "email"
CHANNEL_SMS = "sms"

TYPE_BOOKING_CREATED = "booking_created"
TYPE_BOOKING_UPDATED = "booking_updated"
TYPE_BOOKING_CANCELLED = "booking_cancelled"
TYPE_BOOKING_APPROVED = "booking_approved"
TYPE_BOOKING_REJECTED = "booking_rejected"
TYPE_MEETING_REMINDER = "meeting_reminder"
TYPE_EQUIPMENT = "equipment_maintenance"
TYPE_SYSTEM = "system"


def now() -> dt.datetime:
    """Naive local timestamp used consistently across all tables."""
    return dt.datetime.now()


class TimestampMixin:
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, onupdate=now, nullable=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    phone: Mapped[str | None] = mapped_column(String(32))
    full_name: Mapped[str] = mapped_column(String(64), nullable=False)
    department: Mapped[str | None] = mapped_column(String(64))
    role: Mapped[str] = mapped_column(String(20), default=ROLE_EMPLOYEE, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime)

    bookings: Mapped[list["Booking"]] = relationship(back_populates="user", foreign_keys="Booking.user_id")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user")


class Room(Base, TimestampMixin):
    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    building: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    floor: Mapped[str] = mapped_column(String(16), default="", nullable=False)
    location_desc: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    map_x: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    map_y: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=10, nullable=False, index=True)
    room_type: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=ROOM_AVAILABLE, nullable=False, index=True)
    needs_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    open_time: Mapped[str] = mapped_column(String(5), default="08:00", nullable=False)
    close_time: Mapped[str] = mapped_column(String(5), default="20:00", nullable=False)
    slot_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    hourly_rate: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    photo_urls: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    amenities: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    equipment_links: Mapped[list["RoomEquipment"]] = relationship(
        back_populates="room", cascade="all, delete-orphan"
    )
    bookings: Mapped[list["Booking"]] = relationship(back_populates="room")


class Equipment(Base, TimestampMixin):
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    category: Mapped[str] = mapped_column(String(32), default="other", nullable=False)
    brand: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default=EQUIPMENT_NORMAL, nullable=False, index=True)
    purchase_date: Mapped[dt.date | None] = mapped_column(Date)
    last_maintenance: Mapped[dt.date | None] = mapped_column(Date)
    next_maintenance: Mapped[dt.date | None] = mapped_column(Date)
    note: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    room_links: Mapped[list["RoomEquipment"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )
    maintenance_records: Mapped[list["MaintenanceRecord"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )


class RoomEquipment(Base):
    __tablename__ = "room_equipment"
    __table_args__ = (UniqueConstraint("room_id", "equipment_id", name="uq_room_equipment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=EQUIPMENT_NORMAL, nullable=False)
    note: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    room: Mapped[Room] = relationship(back_populates="equipment_links")
    equipment: Mapped[Equipment] = relationship(back_populates="room_links")


class Booking(Base, TimestampMixin):
    __tablename__ = "bookings"
    __table_args__ = (
        Index("ix_bookings_room_time", "room_id", "start_time", "end_time"),
        Index("ix_bookings_status_time", "status", "start_time"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    purpose: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    attendees: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    start_time: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False, index=True)
    end_time: Mapped[dt.datetime] = mapped_column(DateTime, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default=BOOKING_PENDING, nullable=False, index=True)
    contact_phone: Mapped[str | None] = mapped_column(String(32))
    note: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    reminder_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    reminder_sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    remind_channels: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    approved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    decision_note: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    cancelled_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    cancelled_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    cancel_reason: Mapped[str] = mapped_column(String(255), default="", nullable=False)

    room: Mapped[Room] = relationship(back_populates="bookings")
    user: Mapped[User] = relationship(back_populates="bookings", foreign_keys=[user_id])
    equipment_links: Mapped[list["BookingEquipment"]] = relationship(
        back_populates="booking", cascade="all, delete-orphan"
    )
    notifications: Mapped[list["Notification"]] = relationship(back_populates="booking")


class BookingEquipment(Base):
    __tablename__ = "booking_equipment"
    __table_args__ = (UniqueConstraint("booking_id", "equipment_id", name="uq_booking_equipment"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), nullable=False, index=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id"), nullable=False, index=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    booking: Mapped[Booking] = relationship(back_populates="equipment_links")
    equipment: Mapped[Equipment] = relationship()


class RolePermission(Base, TimestampMixin):
    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("role", "permission", name="uq_role_permission"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    permission: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    allowed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_sched", "status", "scheduled_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    booking_id: Mapped[int | None] = mapped_column(ForeignKey("bookings.id", ondelete="SET NULL"))
    type: Mapped[str] = mapped_column(String(32), default=TYPE_SYSTEM, nullable=False)
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    content: Mapped[str] = mapped_column(Text, default="", nullable=False)
    channel: Mapped[str] = mapped_column(String(16), default=CHANNEL_INAPP, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(16), default=NOTIFY_PENDING, nullable=False, index=True)
    scheduled_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    read_at: Mapped[dt.datetime | None] = mapped_column(DateTime)
    error: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, nullable=False, index=True)

    user: Mapped[User] = relationship(back_populates="notifications")
    booking: Mapped[Booking | None] = relationship(back_populates="notifications")


class MaintenanceRecord(Base):
    __tablename__ = "maintenance_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    equipment_id: Mapped[int] = mapped_column(ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False, index=True)
    room_id: Mapped[int | None] = mapped_column(ForeignKey("rooms.id", ondelete="SET NULL"))
    record_type: Mapped[str] = mapped_column(String(20), default="maintenance", nullable=False)
    description: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    cost: Mapped[float] = mapped_column(Numeric(10, 2), default=0, nullable=False)
    performed_by: Mapped[str | None] = mapped_column(String(64))
    performed_at: Mapped[dt.date] = mapped_column(Date, nullable=False)
    next_date: Mapped[dt.date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="done", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, nullable=False)

    equipment: Mapped[Equipment] = relationship(back_populates="maintenance_records")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    username: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    entity: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    entity_id: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="", nullable=False)
    ip: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=now, nullable=False, index=True)
