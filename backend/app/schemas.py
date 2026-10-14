"""Pydantic request/response schemas."""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Generic, TypeVar

from pydantic import (
    AfterValidator,
    AliasChoices,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    model_validator,
)

T = TypeVar("T")

EMAIL_PATTERN = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


def _parse_datetime(value: Any) -> Any:
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1]
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
            try:
                return dt.datetime.strptime(text, fmt)
            except ValueError:
                continue
    return value


def _slim(value: str) -> str:
    return value.strip()


FlexibleDateTime = Annotated[dt.datetime, BeforeValidator(_parse_datetime)]
Email = Annotated[str, Field(max_length=128, pattern=EMAIL_PATTERN), AfterValidator(_slim)]
Phone = Annotated[str, Field(max_length=32, pattern=r"^[0-9+\-() ]{5,32}$")]


# --------------------------------------------------------------------------
# Auth / users
# --------------------------------------------------------------------------
class LoginRequest(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=4, max_length=128)


class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=1, max_length=64)
    email: Email
    phone: Phone | None = None
    department: str | None = Field(default=None, max_length=64)
    role: str = Field(default="employee", pattern=r"^(admin|employee|visitor)$")


class UserCreate(RegisterRequest):
    is_active: bool = True


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=64)
    email: Email | None = None
    phone: Phone | None = None
    department: str | None = Field(default=None, max_length=64)
    role: str | None = Field(default=None, pattern=r"^(admin|employee|visitor)$")
    is_active: bool | None = None


class UserOut(ORMModel):
    id: int
    username: str
    email: str
    phone: str | None = None
    full_name: str
    department: str | None = None
    role: str
    is_active: bool
    last_login_at: dt.datetime | None = None
    created_at: dt.datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class PasswordChange(BaseModel):
    old_password: str = Field(min_length=4, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


# --------------------------------------------------------------------------
# Equipment
# --------------------------------------------------------------------------
class EquipmentBase(BaseModel):
    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=64)
    category: str = Field(default="other", max_length=32)
    brand: str | None = Field(default=None, max_length=64)
    model: str | None = Field(default=None, max_length=64)
    status: str = Field(default="normal", pattern=r"^(normal|maintenance|broken|retired)$")
    purchase_date: dt.date | None = None
    last_maintenance: dt.date | None = None
    next_maintenance: dt.date | None = None
    note: str = Field(default="", max_length=255)


class EquipmentCreate(EquipmentBase):
    pass


class EquipmentUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    category: str | None = Field(default=None, max_length=32)
    brand: str | None = None
    model: str | None = None
    status: str | None = Field(default=None, pattern=r"^(normal|maintenance|broken|retired)$")
    purchase_date: dt.date | None = None
    last_maintenance: dt.date | None = None
    next_maintenance: dt.date | None = None
    note: str | None = Field(default=None, max_length=255)


class EquipmentOut(ORMModel):
    id: int
    code: str
    name: str
    category: str
    brand: str | None = None
    model: str | None = None
    status: str
    purchase_date: dt.date | None = None
    last_maintenance: dt.date | None = None
    next_maintenance: dt.date | None = None
    note: str = ""


class RoomEquipmentIn(BaseModel):
    equipment_id: int
    quantity: int = Field(default=1, ge=1, le=99)
    note: str = Field(default="", max_length=255)


class RoomEquipmentOut(ORMModel):
    id: int
    equipment_id: int
    quantity: int
    status: str
    note: str = ""
    equipment: EquipmentOut


class MaintenanceCreate(BaseModel):
    equipment_id: int
    room_id: int | None = None
    record_type: str = Field(default="maintenance", max_length=20)
    description: str = Field(default="", max_length=255)
    cost: float = Field(default=0, ge=0)
    performed_by: str | None = Field(default=None, max_length=64)
    performed_at: dt.date
    next_date: dt.date | None = None
    status: str = Field(default="done", max_length=16)


class MaintenanceOut(ORMModel):
    id: int
    equipment_id: int
    room_id: int | None = None
    record_type: str
    description: str
    cost: float
    performed_by: str | None = None
    performed_at: dt.date
    next_date: dt.date | None = None
    status: str
    created_at: dt.datetime


# --------------------------------------------------------------------------
# Rooms
# --------------------------------------------------------------------------
class RoomBase(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    building: str = Field(default="", max_length=64)
    floor: str = Field(default="", max_length=16)
    location_desc: str = Field(default="", max_length=255)
    map_x: int = Field(default=50, ge=0, le=100)
    map_y: int = Field(default=50, ge=0, le=100)
    capacity: int = Field(default=10, ge=1, le=500)
    room_type: str = Field(default="medium", max_length=32)
    status: str = Field(default="available", pattern=r"^(available|maintenance|disabled)$")
    needs_approval: bool = False
    open_time: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    close_time: str = Field(default="20:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    slot_minutes: int = Field(default=30, ge=15, le=120)
    hourly_rate: float = Field(default=0, ge=0)
    description: str = ""
    photo_urls: list[str] = Field(default_factory=list)
    amenities: list[str] = Field(default_factory=list)


class RoomCreate(RoomBase):
    code: str = Field(min_length=1, max_length=32)
    equipment: list[RoomEquipmentIn] = Field(default_factory=list)


class RoomUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    building: str | None = Field(default=None, max_length=64)
    floor: str | None = Field(default=None, max_length=16)
    location_desc: str | None = Field(default=None, max_length=255)
    map_x: int | None = Field(default=None, ge=0, le=100)
    map_y: int | None = Field(default=None, ge=0, le=100)
    capacity: int | None = Field(default=None, ge=1, le=500)
    room_type: str | None = Field(default=None, max_length=32)
    status: str | None = Field(default=None, pattern=r"^(available|maintenance|disabled)$")
    needs_approval: bool | None = None
    open_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    close_time: str | None = Field(default=None, pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    slot_minutes: int | None = Field(default=None, ge=15, le=120)
    hourly_rate: float | None = Field(default=None, ge=0)
    description: str | None = None
    photo_urls: list[str] | None = None
    amenities: list[str] | None = None
    equipment: list[RoomEquipmentIn] | None = None


class RoomOut(ORMModel):
    id: int
    code: str
    name: str
    building: str
    floor: str
    location_desc: str
    map_x: int
    map_y: int
    capacity: int
    room_type: str
    status: str
    needs_approval: bool
    open_time: str
    close_time: str
    slot_minutes: int
    hourly_rate: float
    description: str
    photo_urls: list[str] = Field(default_factory=list)
    amenities: list[str] = Field(default_factory=list)
    # ORM attribute is Room.equipment_links; the JSON field stays "equipment".
    equipment: list[RoomEquipmentOut] = Field(
        default_factory=list,
        validation_alias=AliasChoices("equipment_links", "equipment"),
    )


class RoomBrief(ORMModel):
    id: int
    code: str
    name: str
    building: str
    floor: str
    capacity: int
    room_type: str
    status: str
    needs_approval: bool
    photo_urls: list[str] = Field(default_factory=list)


class RoomListItem(RoomBrief):
    location_desc: str
    hourly_rate: float
    open_time: str
    close_time: str
    slot_minutes: int
    needs_approval: bool
    amenities: list[str] = Field(default_factory=list)
    equipment_summary: list[str] = Field(default_factory=list)
    busy_now: bool = False
    current_booking: dict[str, Any] | None = None
    next_booking: dict[str, Any] | None = None


class SlotOut(BaseModel):
    start: dt.datetime
    end: dt.datetime
    label: str
    available: bool
    booking_id: int | None = None
    booking_title: str | None = None
    booker: str | None = None
    status: str | None = None


class AvailabilityOut(BaseModel):
    room_id: int
    room_name: str
    date: dt.date
    open_time: str
    close_time: str
    slot_minutes: int
    free_slots: int
    total_slots: int
    slots: list[SlotOut]


class RoomStatusNow(BaseModel):
    room_id: int
    room_name: str
    status: str
    busy: bool
    current_booking: dict[str, Any] | None = None
    next_booking: dict[str, Any] | None = None


# --------------------------------------------------------------------------
# Bookings
# --------------------------------------------------------------------------
class BookingCreate(BaseModel):
    room_id: int
    title: str = Field(min_length=1, max_length=128)
    purpose: str = Field(default="", max_length=255)
    attendees: int = Field(default=1, ge=1, le=1000)
    start_time: FlexibleDateTime
    end_time: FlexibleDateTime
    contact_phone: str | None = Field(default=None, max_length=32)
    note: str = Field(default="", max_length=255)
    reminder_minutes: int = Field(default=15, ge=0, le=1440)
    equipment_ids: list[int] = Field(default_factory=list)
    remind_channels: list[str] = Field(default_factory=lambda: ["inapp", "email"])

    @model_validator(mode="after")
    def _check_window(self):
        if self.end_time <= self.start_time:
            raise ValueError("结束时间必须晚于开始时间")
        if (self.end_time - self.start_time) > dt.timedelta(hours=12):
            raise ValueError("单次预订时长不能超过 12 小时")
        return self


class BookingUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=128)
    purpose: str | None = Field(default=None, max_length=255)
    attendees: int | None = Field(default=None, ge=1, le=1000)
    start_time: FlexibleDateTime | None = None
    end_time: FlexibleDateTime | None = None
    room_id: int | None = None
    contact_phone: str | None = Field(default=None, max_length=32)
    note: str | None = Field(default=None, max_length=255)
    reminder_minutes: int | None = Field(default=None, ge=0, le=1440)
    equipment_ids: list[int] | None = None


class BookingDecision(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=255)


class BookingCancel(BaseModel):
    reason: str = Field(default="", max_length=255)


class BookingOut(ORMModel):
    id: int
    code: str
    room_id: int
    room_name: str = ""
    room_location: str = ""
    user_id: int
    user_name: str = ""
    user_department: str | None = None
    title: str
    purpose: str
    attendees: int
    start_time: dt.datetime
    end_time: dt.datetime
    status: str
    contact_phone: str | None = None
    note: str = ""
    reminder_minutes: int
    reminder_sent_at: dt.datetime | None = None
    decision_note: str = ""
    cancel_reason: str = ""
    created_at: dt.datetime
    updated_at: dt.datetime
    equipment: list[EquipmentOut] = Field(default_factory=list)


# --------------------------------------------------------------------------
# Notifications / audit
# --------------------------------------------------------------------------
class NotificationOut(ORMModel):
    id: int
    user_id: int
    booking_id: int | None = None
    type: str
    title: str
    content: str
    channel: str
    status: str
    scheduled_at: dt.datetime | None = None
    sent_at: dt.datetime | None = None
    read_at: dt.datetime | None = None
    created_at: dt.datetime


class AuditOut(ORMModel):
    id: int
    user_id: int | None = None
    username: str
    action: str
    entity: str
    entity_id: str
    detail: str
    ip: str
    created_at: dt.datetime


class PermissionItem(BaseModel):
    code: str
    name: str
    group: str


class RolePermissionOut(BaseModel):
    role: str
    permissions: dict[str, bool]
    items: list[PermissionItem]


class RolePermissionUpdate(BaseModel):
    permissions: dict[str, bool]
