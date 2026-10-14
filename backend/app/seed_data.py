"""Demo data bootstrap (idempotent)."""
from __future__ import annotations

import datetime as dt
import logging
import random

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import (
    BOOKING_APPROVED,
    BOOKING_PENDING,
    Booking,
    BookingEquipment,
    Equipment,
    RolePermission,
    Room,
    RoomEquipment,
    User,
)
from .permissions import DEFAULT_MATRIX, invalidate_cache
from .security import hash_password

logger = logging.getLogger("mrms.seed")

DEMO_PASSWORD = "admin123"

ROOMS = [
    dict(code="A-101", name="A栋101 小型洽谈室", building="A栋", floor="1F", location_desc="东侧走廊尽头",
         map_x=18, map_y=30, capacity=6, room_type="small", hourly_rate=30, needs_approval=False,
         description="适合小组讨论与面试，配白板与 55 寸投屏。",
         amenities=["自然采光", "可开窗", "静音"],
         equipment=["投影仪", "白板"]),
    dict(code="A-201", name="A栋201 中型会议室", building="A栋", floor="2F", location_desc="电梯厅正对面",
         map_x=35, map_y=45, capacity=12, room_type="medium", hourly_rate=60, needs_approval=False,
         description="标准 12 人会议室，支持视频会议。",
         amenities=["视频会议", "空调独立控制"],
         equipment=["视频会议终端", "投影仪", "白板", "音响系统"]),
    dict(code="A-301", name="A栋301 大型会议室", building="A栋", floor="3F", location_desc="西侧会议室区",
         map_x=52, map_y=60, capacity=30, room_type="large", hourly_rate=120, needs_approval=True,
         description="30 人大型会议室，适合跨部门评审与客户接待。",
         amenities=["视频会议", "双投影", "茶水服务"],
         equipment=["视频会议终端", "投影仪", "音响系统", "无线麦克风", "白板"]),
    dict(code="B-102", name="B栋102 培训室", building="B栋", floor="1F", location_desc="大厅左侧",
         map_x=70, map_y=25, capacity=40, room_type="training", hourly_rate=100, needs_approval=True,
         description="阶梯式培训室，支持分组研讨。",
         amenities=["阶梯座位", "录播"],
         equipment=["投影仪", "音响系统", "无线麦克风", "白板"]),
    dict(code="B-201", name="B栋201 多功能厅", building="B栋", floor="2F", location_desc="中庭上方",
         map_x=80, map_y=40, capacity=80, room_type="hall", hourly_rate=260, needs_approval=True,
         description="多功能厅，适合全员大会与对外活动。",
         amenities=["舞台", "灯光控制", "录播", "茶水服务"],
         equipment=["投影仪", "音响系统", "无线麦克风"]),
    dict(code="C-105", name="C栋105 电话间", building="C栋", floor="1F", location_desc="工位区入口",
         map_x=25, map_y=75, capacity=2, room_type="booth", hourly_rate=0, needs_approval=False,
         description="隔音电话间，适合一对一通话与远程面试。",
         amenities=["隔音", "单人工位"],
         equipment=["电话会议设备"]),
    dict(code="C-203", name="C栋203 头脑风暴室", building="C栋", floor="2F", location_desc="茶水间旁",
         map_x=45, map_y=82, capacity=8, room_type="small", hourly_rate=40, needs_approval=False,
         description="可书写墙面，适合创意工作坊。",
         amenities=["可书写墙面", "移动家具"],
         equipment=["白板", "4K显示器"]),
    dict(code="D-401", name="D栋401 董事会议室", building="D栋", floor="4F", location_desc="高层办公区",
         map_x=65, map_y=18, capacity=16, room_type="board", hourly_rate=200, needs_approval=True,
         description="高管会议室，需管理员审批后使用。",
         amenities=["真皮座椅", "保密会议", "茶水服务"],
         equipment=["4K显示器", "视频会议终端", "无线麦克风", "音响系统"]),
]

EQUIPMENT = [
    dict(code="EQ-001", name="投影仪", category="display", brand="Epson", model="CB-L200F"),
    dict(code="EQ-002", name="4K显示器", category="display", brand="Samsung", model="QB65R"),
    dict(code="EQ-003", name="视频会议终端", category="conference", brand="Yealink", model="MeetingBar A30"),
    dict(code="EQ-004", name="音响系统", category="audio", brand="Bose", model="EdgeMax"),
    dict(code="EQ-005", name="无线麦克风", category="audio", brand="Shure", model="MXW1"),
    dict(code="EQ-006", name="白板", category="board", brand="Fellowes", model="WB-120"),
    dict(code="EQ-007", name="电话会议设备", category="conference", brand="Poly", model="Sync 40"),
    dict(code="EQ-008", name="激光翻页笔", category="other", brand="Logitech", model="R500"),
]

MEETING_TITLES = [
    "周例会", "需求评审", "项目复盘", "客户方案沟通", "技术分享", "季度述职",
    "产品设计讨论", "招聘面试", "跨部门协同", "预算沟通", "上线评审", "培训分享",
]

DEPARTMENTS = ["研发中心", "产品部", "市场部", "销售部", "人力资源部", "财务部", "客户成功部"]


def seed(db: Session, with_demo_bookings: bool = True) -> dict:
    created = {"users": 0, "rooms": 0, "equipment": 0, "bookings": 0, "permissions": 0}
    if (db.scalar(select(func.count()).select_from(User)) or 0) > 0:
        logger.info("database already seeded, skipping")
        return created

    users = [
        User(username="admin", email="admin@example.com", phone="13800000000", full_name="系统管理员",
             department="信息中心", role="admin", password_hash=hash_password("admin123")),
        User(username="manager", email="manager@example.com", phone="13800000001", full_name="王经理",
             department="研发中心", role="admin", password_hash=hash_password("manager123")),
        User(username="zhangsan", email="zhangsan@example.com", phone="13900000002", full_name="张三",
             department="研发中心", role="employee", password_hash=hash_password("user123")),
        User(username="lisi", email="lisi@example.com", phone="13900000003", full_name="李四",
             department="产品部", role="employee", password_hash=hash_password("user123")),
        User(username="wangwu", email="wangwu@example.com", phone="13900000004", full_name="王五",
             department="市场部", role="employee", password_hash=hash_password("user123")),
        User(username="visitor", email="visitor@example.com", phone="13700000005", full_name="访客-赵先生",
             department="外部访客", role="visitor", password_hash=hash_password("visitor123")),
    ]
    db.add_all(users)
    db.flush()
    created["users"] = len(users)

    equipment_map: dict[str, Equipment] = {}
    today = dt.datetime.now().date()
    for index, item in enumerate(EQUIPMENT):
        equipment = Equipment(
            **item,
            status="normal",
            purchase_date=today - dt.timedelta(days=400 - index * 20),
            last_maintenance=today - dt.timedelta(days=60 - index * 3),
            next_maintenance=today + dt.timedelta(days=30 + index * 5),
        )
        db.add(equipment)
        equipment_map[item["name"]] = equipment
    db.flush()
    created["equipment"] = len(EQUIPMENT)

    rooms: list[Room] = []
    for template in ROOMS:
        spec = dict(template)
        names = spec.pop("equipment")
        room = Room(**spec, photo_urls=[])
        db.add(room)
        db.flush()
        for name in names:
            equipment = equipment_map.get(name)
            if equipment:
                db.add(RoomEquipment(room_id=room.id, equipment_id=equipment.id, quantity=1))
        rooms.append(room)
    db.flush()
    created["rooms"] = len(rooms)

    # make one device need attention so the maintenance view has data
    broken = equipment_map.get("激光翻页笔")
    if broken:
        broken.status = "maintenance"
        broken.note = "电池仓接触不良，返厂维修中"

    for role, perms in DEFAULT_MATRIX.items():
        for code, allowed in {c: True for c in perms}.items():
            db.add(RolePermission(role=role, permission=code, allowed=allowed))
    invalidate_cache()
    created["permissions"] = sum(len(v) for v in DEFAULT_MATRIX.values())

    if with_demo_bookings:
        created["bookings"] = _seed_bookings(db, rooms, users[2:], equipment_map)
    db.commit()
    logger.info("demo data seeded: %s", created)
    return created


def _seed_bookings(db: Session, rooms: list[Room], employees: list[User], equipment_map: dict) -> int:
    rng = random.Random(20261013)
    today = dt.datetime.now().date()
    count = 0
    slots = [(9, 10), (10, 11), (11, 12), (13, 14), (14, 15), (15, 16), (16, 17), (17, 18)]
    equipment_ids = [item.id for item in equipment_map.values()]

    for offset in range(-30, 8):
        day = today + dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        daily = rng.randint(3, 7)
        used: dict[int, list[tuple[int, int]]] = {}
        for index in range(daily):
            room = rng.choice(rooms)
            slot = rng.choice(slots)
            booked = used.setdefault(room.id, [])
            if any(not (slot[1] <= b[0] or slot[0] >= b[1]) for b in booked):
                continue
            booked.append(slot)
            user = rng.choice(employees)
            start = dt.datetime.combine(day, dt.time(slot[0], 0))
            end = dt.datetime.combine(day, dt.time(slot[1], 0))
            if day < today:
                status = rng.choices([BOOKING_APPROVED, "cancelled", "completed"], weights=[2, 1, 5])[0]
            elif day == today:
                status = rng.choices([BOOKING_APPROVED, "cancelled"], weights=[6, 1])[0]
            else:
                status = rng.choices([BOOKING_APPROVED, BOOKING_PENDING], weights=[3, 1])[0]
            booking = Booking(
                code="BK" + day.strftime("%Y%m%d") + "-" + str(index + 1).zfill(3),
                room_id=room.id,
                user_id=user.id,
                title=rng.choice(MEETING_TITLES),
                purpose="日常工作安排",
                attendees=rng.randint(2, min(room.capacity, 20)),
                start_time=start,
                end_time=end,
                status=status,
                reminder_minutes=15,
                remind_channels=["inapp", "email"],
                note="",
            )
            db.add(booking)
            db.flush()
            if rng.random() < 0.5:
                db.add(BookingEquipment(booking_id=booking.id, equipment_id=rng.choice(equipment_ids), quantity=1))
            count += 1
    return count
