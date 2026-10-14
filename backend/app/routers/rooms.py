"""Meeting room catalogue, availability and equipment management."""
from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..audit import log_action
from ..database import get_db
from ..deps import get_client_ip, get_current_user, require_permission
from ..errors import ConflictError, NotFoundError, ValidationError
from ..models import (
    BOOKING_ACTIVE_STATUSES,
    EQUIPMENT_MAINTENANCE,
    Equipment,
    MaintenanceRecord,
    Room,
    RoomEquipment,
    User,
)
from ..models import now as model_now
from ..permissions import PERM_EQUIPMENT_MANAGE, PERM_ROOM_MANAGE, PERM_ROOM_VIEW
from ..schemas import (
    AvailabilityOut,
    EquipmentCreate,
    EquipmentOut,
    EquipmentUpdate,
    MaintenanceCreate,
    MaintenanceOut,
    Page,
    RoomCreate,
    RoomListItem,
    RoomOut,
    RoomStatusNow,
    RoomUpdate,
)
from ..services import availability as availability_service
from ..services import bookings as booking_service

router = APIRouter(tags=["会议室与设备"])


def _load_room(db: Session, room_id: int) -> Room:
    room = db.scalar(
        select(Room)
        .options(selectinload(Room.equipment_links).selectinload(RoomEquipment.equipment))
        .where(Room.id == room_id)
    )
    if not room:
        raise NotFoundError("会议室不存在")
    return room


def _sync_room_equipment(db: Session, room: Room, items) -> None:
    from ..schemas import RoomEquipmentIn  # local import keeps module import graph flat

    payload = [item if isinstance(item, RoomEquipmentIn) else RoomEquipmentIn(**item) for item in items]
    for item in payload:
        equipment = db.get(Equipment, item.equipment_id)
        if not equipment:
            raise ValidationError("设备不存在：" + str(item.equipment_id))
    room.equipment_links.clear()
    db.flush()
    for item in payload:
        room.equipment_links.append(
            RoomEquipment(equipment_id=item.equipment_id, quantity=item.quantity, note=item.note)
        )


def _busy_maps(db: Session, room_ids: list[int]) -> tuple[dict, dict]:
    if not room_ids:
        return {}, {}
    moment = model_now()
    from ..models import Booking

    current = db.scalars(
        select(Booking)
        .options(selectinload(Booking.user))
        .where(
            Booking.room_id.in_(room_ids),
            Booking.status.in_(BOOKING_ACTIVE_STATUSES),
            Booking.start_time <= moment,
            Booking.end_time > moment,
        )
    ).all()
    upcoming = db.scalars(
        select(Booking)
        .options(selectinload(Booking.user))
        .where(
            Booking.room_id.in_(room_ids),
            Booking.status.in_(BOOKING_ACTIVE_STATUSES),
            Booking.start_time > moment,
        )
        .order_by(Booking.start_time)
    ).all()
    busy_map: dict[int, dict] = {}
    for booking in current:
        busy_map[booking.room_id] = {
            "id": booking.id,
            "title": booking.title,
            "start_time": booking.start_time.isoformat(),
            "end_time": booking.end_time.isoformat(),
            "booker": booking.user.full_name if booking.user else "",
        }
    next_map: dict[int, dict] = {}
    for booking in upcoming:
        next_map.setdefault(
            booking.room_id,
            {
                "id": booking.id,
                "title": booking.title,
                "start_time": booking.start_time.isoformat(),
                "end_time": booking.end_time.isoformat(),
                "booker": booking.user.full_name if booking.user else "",
            },
        )
    return busy_map, next_map


def _equipment_summary(db: Session, room_ids: list[int]) -> dict[int, list[str]]:
    if not room_ids:
        return {}
    rows = db.scalars(
        select(RoomEquipment)
        .options(selectinload(RoomEquipment.equipment))
        .where(RoomEquipment.room_id.in_(room_ids))
    ).all()
    result: dict[int, list[str]] = {}
    for row in rows:
        if row.equipment:
            label = row.equipment.name if row.quantity <= 1 else row.equipment.name + " x" + str(row.quantity)
            result.setdefault(row.room_id, []).append(label)
    return result


def _to_list_item(room: Room, busy: dict, next_map: dict, equipment_names: list[str]) -> RoomListItem:
    item = RoomListItem.model_validate(room)
    item.equipment_summary = equipment_names
    item.busy_now = room.id in busy
    item.current_booking = busy.get(room.id)
    item.next_booking = next_map.get(room.id)
    return item


@router.get("/rooms/meta", summary="筛选元数据（楼宇/类型/设备标签）")
def rooms_meta(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    buildings = [row[0] for row in db.execute(select(Room.building).distinct().order_by(Room.building)).all() if row[0]]
    types = [row[0] for row in db.execute(select(Room.room_type).distinct().order_by(Room.room_type)).all() if row[0]]
    categories = [
        row[0] for row in db.execute(select(Equipment.category).distinct().order_by(Equipment.category)).all() if row[0]
    ]
    return {"buildings": buildings, "room_types": types, "equipment_categories": categories}


@router.get("/rooms", response_model=Page[RoomListItem], summary="会议室列表")
def list_rooms(
    keyword: str | None = None,
    building: str | None = None,
    room_type: str | None = None,
    status: str | None = None,
    capacity_min: int | None = Query(None, ge=1),
    capacity_max: int | None = Query(None, ge=1),
    equipment_ids: list[int] | None = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    _: User = Depends(require_permission(PERM_ROOM_VIEW)),
    db: Session = Depends(get_db),
):
    stmt = select(Room)
    if keyword:
        like = "%" + keyword + "%"
        stmt = stmt.where(or_(Room.name.like(like), Room.code.like(like), Room.location_desc.like(like)))
    if building:
        stmt = stmt.where(Room.building == building)
    if room_type:
        stmt = stmt.where(Room.room_type == room_type)
    if status:
        stmt = stmt.where(Room.status == status)
    if capacity_min:
        stmt = stmt.where(Room.capacity >= capacity_min)
    if capacity_max:
        stmt = stmt.where(Room.capacity <= capacity_max)
    if equipment_ids:
        sub = select(RoomEquipment.room_id).where(RoomEquipment.equipment_id.in_(equipment_ids))
        stmt = stmt.where(Room.id.in_(sub))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rooms = list(
        db.scalars(stmt.order_by(Room.building, Room.floor, Room.name).offset((page - 1) * size).limit(size)).all()
    )
    ids = [room.id for room in rooms]
    busy, upcoming = _busy_maps(db, ids)
    summaries = _equipment_summary(db, ids)
    items = [_to_list_item(room, busy, upcoming, summaries.get(room.id, [])) for room in rooms]
    return Page[RoomListItem](items=items, total=int(total), page=page, size=size)


@router.get("/rooms/free", response_model=list[RoomListItem], summary="按时间段查询空闲会议室")
def free_rooms(
    date: dt.date,
    start_time: str = Query(..., description="HH:MM"),
    end_time: str = Query(..., description="HH:MM"),
    capacity_min: int | None = Query(None, ge=1),
    building: str | None = None,
    equipment_ids: list[int] | None = Query(None),
    _: User = Depends(require_permission(PERM_ROOM_VIEW)),
    db: Session = Depends(get_db),
):
    try:
        start = dt.datetime.combine(date, availability_service.parse_time(start_time))
        end = dt.datetime.combine(date, availability_service.parse_time(end_time))
    except (ValueError, IndexError) as exc:
        raise ValidationError("时间格式应为 HH:MM") from exc
    if end <= start:
        raise ValidationError("结束时间必须晚于开始时间")

    stmt = select(Room).where(Room.status == "available")
    if capacity_min:
        stmt = stmt.where(Room.capacity >= capacity_min)
    if building:
        stmt = stmt.where(Room.building == building)
    if equipment_ids:
        sub = select(RoomEquipment.room_id).where(RoomEquipment.equipment_id.in_(equipment_ids))
        stmt = stmt.where(Room.id.in_(sub))
    rooms = list(db.scalars(stmt.order_by(Room.capacity, Room.name)).all())

    from ..models import Booking

    clashes = db.scalars(
        select(Booking.room_id).where(
            Booking.status.in_(BOOKING_ACTIVE_STATUSES),
            Booking.start_time < end,
            Booking.end_time > start,
        )
    ).all()
    busy_ids = set(clashes)
    available = [room for room in rooms if room.id not in busy_ids]
    ids = [room.id for room in available]
    summaries = _equipment_summary(db, ids)
    return [_to_list_item(room, {}, {}, summaries.get(room.id, [])) for room in available]


@router.get("/rooms/{room_id}", response_model=RoomOut, summary="会议室详情")
def get_room(
    room_id: int,
    _: User = Depends(require_permission(PERM_ROOM_VIEW)),
    db: Session = Depends(get_db),
):
    return RoomOut.model_validate(_load_room(db, room_id))


@router.get("/rooms/{room_id}/availability", response_model=AvailabilityOut, summary="会议室某日时段状态")
def room_availability(
    room_id: int,
    date: dt.date | None = None,
    _: User = Depends(require_permission(PERM_ROOM_VIEW)),
    db: Session = Depends(get_db),
):
    day = date or model_now().date()
    return AvailabilityOut(**booking_service.room_availability(db, room_id, day))


@router.get("/rooms/{room_id}/status", response_model=RoomStatusNow, summary="会议室实时状态")
def room_status(
    room_id: int,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    room = _load_room(db, room_id)
    return RoomStatusNow(**booking_service.room_status_now(db, room))


@router.post("/rooms", response_model=RoomOut, status_code=201, summary="新增会议室")
def create_room(
    payload: RoomCreate,
    request: Request,
    admin: User = Depends(require_permission(PERM_ROOM_MANAGE)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Room).where(Room.code == payload.code)):
        raise ValidationError("会议室编号已存在")
    data = payload.model_dump(exclude={"equipment"})
    room = Room(**data)
    db.add(room)
    db.flush()
    _sync_room_equipment(db, room, payload.equipment)
    log_action(db, user=admin, action="room.create", entity="room", entity_id=room.id, detail=payload.name, ip=get_client_ip(request))
    db.commit()
    return RoomOut.model_validate(_load_room(db, room.id))


@router.patch("/rooms/{room_id}", response_model=RoomOut, summary="修改会议室")
def update_room(
    room_id: int,
    payload: RoomUpdate,
    request: Request,
    admin: User = Depends(require_permission(PERM_ROOM_MANAGE)),
    db: Session = Depends(get_db),
):
    room = _load_room(db, room_id)
    data = payload.model_dump(exclude_unset=True)
    equipment = data.pop("equipment", None)
    for field, value in data.items():
        setattr(room, field, value)
    if equipment is not None:
        _sync_room_equipment(db, room, equipment)
    log_action(db, user=admin, action="room.update", entity="room", entity_id=room.id, detail=str(data), ip=get_client_ip(request))
    db.commit()
    return RoomOut.model_validate(_load_room(db, room.id))


@router.delete("/rooms/{room_id}", summary="删除会议室")
def delete_room(
    room_id: int,
    request: Request,
    admin: User = Depends(require_permission(PERM_ROOM_MANAGE)),
    db: Session = Depends(get_db),
):
    room = _load_room(db, room_id)
    from ..models import Booking

    count = db.scalar(select(func.count()).select_from(Booking).where(Booking.room_id == room_id)) or 0
    if count:
        raise ConflictError("该会议室已有 " + str(count) + " 条预订记录，建议改为「停用」而不是删除")
    db.delete(room)
    log_action(db, user=admin, action="room.delete", entity="room", entity_id=room_id, detail=room.name, ip=get_client_ip(request))
    db.commit()
    return {"ok": True}


# --------------------------------------------------------------------------
# equipment
# --------------------------------------------------------------------------
@router.get("/equipment", response_model=Page[EquipmentOut], summary="设备列表")
def list_equipment(
    keyword: str | None = None,
    category: str | None = None,
    status: str | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Equipment)
    if keyword:
        like = "%" + keyword + "%"
        stmt = stmt.where(or_(Equipment.name.like(like), Equipment.code.like(like), Equipment.brand.like(like)))
    if category:
        stmt = stmt.where(Equipment.category == category)
    if status:
        stmt = stmt.where(Equipment.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(Equipment.category, Equipment.name).offset((page - 1) * size).limit(size)).all()
    return Page[EquipmentOut](items=[EquipmentOut.model_validate(i) for i in items], total=int(total), page=page, size=size)


@router.post("/equipment", response_model=EquipmentOut, status_code=201, summary="新增设备")
def create_equipment(
    payload: EquipmentCreate,
    request: Request,
    admin: User = Depends(require_permission(PERM_EQUIPMENT_MANAGE)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(Equipment).where(Equipment.code == payload.code)):
        raise ValidationError("设备编号已存在")
    item = Equipment(**payload.model_dump())
    db.add(item)
    db.flush()
    log_action(db, user=admin, action="equipment.create", entity="equipment", entity_id=item.id, detail=payload.name, ip=get_client_ip(request))
    db.commit()
    db.refresh(item)
    return EquipmentOut.model_validate(item)


@router.patch("/equipment/{equipment_id}", response_model=EquipmentOut, summary="修改设备")
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    request: Request,
    admin: User = Depends(require_permission(PERM_EQUIPMENT_MANAGE)),
    db: Session = Depends(get_db),
):
    item = db.get(Equipment, equipment_id)
    if not item:
        raise NotFoundError("设备不存在")
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        setattr(item, field, value)
    log_action(db, user=admin, action="equipment.update", entity="equipment", entity_id=item.id, detail=str(data), ip=get_client_ip(request))
    db.commit()
    db.refresh(item)
    return EquipmentOut.model_validate(item)


@router.delete("/equipment/{equipment_id}", summary="删除设备")
def delete_equipment(
    equipment_id: int,
    request: Request,
    admin: User = Depends(require_permission(PERM_EQUIPMENT_MANAGE)),
    db: Session = Depends(get_db),
):
    item = db.get(Equipment, equipment_id)
    if not item:
        raise NotFoundError("设备不存在")
    db.delete(item)
    log_action(db, user=admin, action="equipment.delete", entity="equipment", entity_id=equipment_id, detail=item.name, ip=get_client_ip(request))
    db.commit()
    return {"ok": True}


@router.get("/equipment/maintenance", response_model=list[MaintenanceOut], summary="维护记录")
def list_maintenance(
    equipment_id: int | None = None,
    limit: int = Query(50, ge=1, le=200),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(MaintenanceRecord)
    if equipment_id:
        stmt = stmt.where(MaintenanceRecord.equipment_id == equipment_id)
    rows = db.scalars(stmt.order_by(MaintenanceRecord.performed_at.desc()).limit(limit)).all()
    return [MaintenanceOut.model_validate(row) for row in rows]


@router.post("/equipment/maintenance", response_model=MaintenanceOut, status_code=201, summary="登记维护/维修")
def create_maintenance(
    payload: MaintenanceCreate,
    request: Request,
    admin: User = Depends(require_permission(PERM_EQUIPMENT_MANAGE)),
    db: Session = Depends(get_db),
):
    equipment = db.get(Equipment, payload.equipment_id)
    if not equipment:
        raise NotFoundError("设备不存在")
    record = MaintenanceRecord(**payload.model_dump())
    db.add(record)
    equipment.last_maintenance = payload.performed_at
    if payload.next_date:
        equipment.next_maintenance = payload.next_date
    if payload.record_type in ("repair", "maintenance") and payload.status != "done":
        equipment.status = EQUIPMENT_MAINTENANCE
    db.flush()
    log_action(db, user=admin, action="equipment.maintenance", entity="equipment", entity_id=equipment.id, detail=payload.description, ip=get_client_ip(request))
    db.commit()
    db.refresh(record)
    return MaintenanceOut.model_validate(record)
