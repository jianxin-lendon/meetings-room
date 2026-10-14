"""Booking endpoints: create, list, search, update, cancel, approve."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..audit import log_action
from ..database import get_db
from ..deps import get_client_ip, get_current_user, require_permission
from ..errors import NotFoundError, PermissionDenied
from ..models import BOOKING_ACTIVE_STATUSES
from ..permissions import (
    PERM_BOOKING_APPROVE,
    PERM_BOOKING_CANCEL_ANY,
    PERM_BOOKING_CANCEL_OWN,
    PERM_BOOKING_CREATE,
    PERM_BOOKING_UPDATE_OWN,
    has_permission,
)
from ..schemas import BookingCancel, BookingCreate, BookingDecision, BookingOut, BookingUpdate, Page
from ..services import bookings as booking_service

router = APIRouter(tags=["预订"])


def _can_manage_all(db: Session, user) -> bool:
    return has_permission(db, user.role, PERM_BOOKING_APPROVE) or has_permission(db, user.role, PERM_BOOKING_CANCEL_ANY)


@router.post("/bookings", response_model=BookingOut, status_code=201, summary="创建预订")
def create_booking(
    payload: BookingCreate,
    request: Request,
    user=Depends(require_permission(PERM_BOOKING_CREATE)),
    db: Session = Depends(get_db),
):
    booking = booking_service.create_booking(db, user, payload)
    log_action(
        db,
        user=user,
        action="booking.create",
        entity="booking",
        entity_id=booking.id,
        detail=booking.code + " " + booking.title,
        ip=get_client_ip(request),
        commit=True,
    )
    return booking_service.serialize(db, booking)


@router.get("/bookings", response_model=Page[BookingOut], summary="预订列表")
def list_bookings(
    scope: str = Query("mine", pattern=r"^(mine|all)$"),
    room_id: int | None = None,
    status: str | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    order: str = Query("desc", pattern=r"^(asc|desc)$"),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    owner_id = None
    if scope == "all" and not _can_manage_all(db, user):
        scope = "mine"
    if scope == "mine":
        owner_id = user.id
    items, total = booking_service.query_bookings(
        db,
        user_id=owner_id,
        room_id=room_id,
        status=status,
        date_from=date_from,
        date_to=date_to,
        keyword=keyword,
        page=page,
        size=size,
        order=order,
    )
    return Page[BookingOut](
        items=[booking_service.serialize(db, item) for item in items], total=total, page=page, size=size
    )


@router.get("/bookings/calendar", summary="日历视图数据")
def booking_calendar(
    date: dt.date | None = None,
    room_id: int | None = None,
    building: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from ..models import Booking, Room

    day = date or dt.datetime.now().date()
    start = dt.datetime.combine(day, dt.time.min)
    end = start + dt.timedelta(days=1)
    stmt = (
        select(Booking)
        .options(selectinload(Booking.room), selectinload(Booking.user))
        .where(Booking.start_time < end, Booking.end_time > start)
        .order_by(Booking.start_time)
    )
    if room_id:
        stmt = stmt.where(Booking.room_id == room_id)
    if building:
        stmt = stmt.join(Room, Room.id == Booking.room_id).where(Room.building == building)
    rows = db.scalars(stmt).all()
    rooms = db.scalars(select(Room).order_by(Room.building, Room.name)).all()
    return {
        "date": day.isoformat(),
        "rooms": [
            {
                "id": room.id,
                "name": room.name,
                "building": room.building,
                "floor": room.floor,
                "capacity": room.capacity,
                "open_time": room.open_time,
                "close_time": room.close_time,
                "status": room.status,
            }
            for room in rooms
        ],
        "bookings": [
            {
                "id": row.id,
                "code": row.code,
                "room_id": row.room_id,
                "room_name": row.room.name if row.room else "",
                "title": row.title,
                "start_time": row.start_time.isoformat(),
                "end_time": row.end_time.isoformat(),
                "status": row.status,
                "booker": row.user.full_name if row.user else "",
                "attendees": row.attendees,
            }
            for row in rows
            if row.status in BOOKING_ACTIVE_STATUSES or row.status == "completed"
        ],
    }


@router.get("/bookings/pending", response_model=list[BookingOut], summary="待审批预订")
def pending_bookings(
    user=Depends(require_permission(PERM_BOOKING_APPROVE)),
    db: Session = Depends(get_db),
):
    items, _total = booking_service.query_bookings(db, status="pending", page=1, size=100, order="asc")
    return [booking_service.serialize(db, item) for item in items]


@router.get("/bookings/{booking_id}", response_model=BookingOut, summary="预订详情")
def get_booking(
    booking_id: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    booking = booking_service.get_booking(db, booking_id)
    if booking.user_id != user.id and not _can_manage_all(db, user):
        raise PermissionDenied("只能查看本人的预订")
    return booking_service.serialize(db, booking)


@router.patch("/bookings/{booking_id}", response_model=BookingOut, summary="修改预订")
def update_booking(
    booking_id: int,
    payload: BookingUpdate,
    request: Request,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    is_admin = _can_manage_all(db, user)
    if not is_admin and not has_permission(db, user.role, PERM_BOOKING_UPDATE_OWN):
        raise PermissionDenied("当前角色没有修改预订的权限")
    booking = booking_service.update_booking(db, user, booking_id, payload, is_admin=is_admin)
    log_action(
        db,
        user=user,
        action="booking.update",
        entity="booking",
        entity_id=booking.id,
        detail=str(payload.model_dump(exclude_unset=True)),
        ip=get_client_ip(request),
        commit=True,
    )
    return booking_service.serialize(db, booking)


@router.post("/bookings/{booking_id}/cancel", response_model=BookingOut, summary="取消预订")
def cancel_booking(
    booking_id: int,
    request: Request,
    payload: BookingCancel | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = booking_service.get_booking(db, booking_id)
    is_admin = False
    if existing.user_id == user.id:
        allowed = has_permission(db, user.role, PERM_BOOKING_CANCEL_OWN) or has_permission(
            db, user.role, PERM_BOOKING_CANCEL_ANY
        )
        if not allowed:
            raise PermissionDenied("当前角色没有取消预订的权限")
    else:
        if not has_permission(db, user.role, PERM_BOOKING_CANCEL_ANY):
            raise PermissionDenied("只能取消本人的预订")
        is_admin = True
    reason = payload.reason if payload else ""
    booking = booking_service.cancel_booking(db, user, booking_id, reason, is_admin=is_admin)
    log_action(
        db,
        user=user,
        action="booking.cancel",
        entity="booking",
        entity_id=booking.id,
        detail=reason,
        ip=get_client_ip(request),
        commit=True,
    )
    return booking_service.serialize(db, booking)


@router.post("/bookings/{booking_id}/decision", response_model=BookingOut, summary="审批预订")
def decide_booking(
    booking_id: int,
    payload: BookingDecision,
    request: Request,
    admin=Depends(require_permission(PERM_BOOKING_APPROVE)),
    db: Session = Depends(get_db),
):
    booking = booking_service.decide_booking(db, booking_id, payload.approve, payload.note, admin)
    log_action(
        db,
        user=admin,
        action="booking.decide",
        entity="booking",
        entity_id=booking.id,
        detail=("approve" if payload.approve else "reject") + " " + payload.note,
        ip=get_client_ip(request),
        commit=True,
    )
    return booking_service.serialize(db, booking)
