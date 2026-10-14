"""Unit tests for the core business rules (run with: python -m unittest discover -s backend/tests).

These tests run against a scratch SQLite database so they need no MySQL server;
the ORM models and services are identical to the ones used in production.

Each test gets a unique room, user set and calendar day so the tests stay
isolated even though they share one database file.
"""
from __future__ import annotations

import datetime as dt
import itertools
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
DB_PATH = ROOT / "var" / "test_rules.db"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
if DB_PATH.exists():
    DB_PATH.unlink()

os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH.as_posix()
os.environ["AUTO_CREATE_TABLES"] = "true"
os.environ["SEED_DEMO_DATA"] = "false"
os.environ["REMINDER_WORKER_ENABLED"] = "false"
os.environ["OUTBOX_DIR"] = str(ROOT / "var" / "outbox-test")

from app import models  # noqa: E402
from app.database import Base, SessionLocal, get_engine  # noqa: E402
from app.errors import ConflictError, PermissionDenied, ValidationError  # noqa: E402
from app.models import Booking, Equipment, Notification, Room, RoomEquipment, User  # noqa: E402
from app.permissions import (  # noqa: E402
    PERM_BOOKING_CREATE,
    PERM_ROOM_VIEW,
    PERM_STATS_VIEW,
    has_permission,
)
from app.schemas import BookingCreate, BookingUpdate, RoomOut  # noqa: E402
from app.security import hash_password, verify_password  # noqa: E402
from app.services import availability, notifications, reminders, stats  # noqa: E402
from app.services import bookings as booking_service  # noqa: E402

_SEQ = itertools.count(1)
TODAY = dt.date.today()


def uniq(prefix):
    return prefix + str(next(_SEQ)).zfill(4)


def make_room(db, code, **overrides):
    data = dict(
        code=code, name="测试会议室 " + code, building="T栋", floor="1F", location_desc="测试位置",
        capacity=8, room_type="medium", status="available", needs_approval=False,
        open_time="08:00", close_time="18:00", slot_minutes=30, hourly_rate=0,
        description="", photo_urls=[], amenities=[],
    )
    data.update(overrides)
    room = Room(**data)
    db.add(room)
    db.flush()
    return room


def make_user(db, username, role="employee", **overrides):
    data = dict(
        username=username, email=username + "@example.com", phone="13900000000",
        full_name=username, department="测试部", role=role,
        password_hash=hash_password("secret123"),
    )
    data.update(overrides)
    user = User(**data)
    db.add(user)
    db.flush()
    return user


class BaseCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        Base.metadata.create_all(bind=get_engine())

    def setUp(self):
        self.db = SessionLocal()
        self.day = TODAY + dt.timedelta(days=1 + next(_SEQ) % 300)
        self.employee = make_user(self.db, uniq("user"))
        self.admin = make_user(self.db, uniq("admin"), role="admin")
        self.visitor = make_user(self.db, uniq("visitor"), role="visitor")
        self.room = make_room(self.db, uniq("R-"))
        self.db.commit()

    def tearDown(self):
        self.db.rollback()
        self.db.close()

    def payload(self, **overrides):
        data = dict(
            room_id=self.room.id,
            title="单元测试会议",
            purpose="测试",
            attendees=4,
            start_time=dt.datetime.combine(self.day, dt.time(9, 0)),
            end_time=dt.datetime.combine(self.day, dt.time(10, 0)),
            reminder_minutes=15,
            remind_channels=["inapp"],
            equipment_ids=[],
        )
        data.update(overrides)
        return BookingCreate(**data)

    def at(self, hour, minute=0, day=None):
        return dt.datetime.combine(day or self.day, dt.time(hour, minute))


class ConflictTests(BaseCase):
    def test_duplicate_booking_is_rejected(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        with self.assertRaises(ConflictError):
            booking_service.create_booking(self.db, self.employee, self.payload(title="重复会议"))

    def test_partial_overlap_is_rejected(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        with self.assertRaises(ConflictError):
            booking_service.create_booking(
                self.db, self.employee,
                self.payload(start_time=self.at(9, 30), end_time=self.at(10, 30), title="重叠"),
            )

    def test_full_containment_is_rejected(self):
        booking_service.create_booking(self.db, self.employee, self.payload(start_time=self.at(9), end_time=self.at(12)))
        with self.assertRaises(ConflictError):
            booking_service.create_booking(
                self.db, self.employee,
                self.payload(start_time=self.at(10), end_time=self.at(11), title="包含在内"),
            )

    def test_adjacent_bookings_are_allowed(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        other = make_user(self.db, uniq("user"))
        booking = booking_service.create_booking(
            self.db, other,
            self.payload(start_time=self.at(10), end_time=self.at(11), title="相邻"),
        )
        self.assertEqual(booking.status, "approved")

    def test_same_user_double_booking_is_rejected(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        other_room = make_room(self.db, uniq("R-"))
        self.db.commit()
        with self.assertRaises(ConflictError):
            booking_service.create_booking(
                self.db, self.employee,
                self.payload(room_id=other_room.id, start_time=self.at(9, 30),
                             end_time=self.at(10, 30), title="同时段另一会议"),
            )

    def test_cancelled_booking_frees_the_slot(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        booking_service.cancel_booking(self.db, self.employee, booking.id, "取消")
        again = booking_service.create_booking(self.db, self.employee, self.payload(title="重新预订"))
        self.assertEqual(again.status, "approved")

    def test_rejected_booking_does_not_block(self):
        self.room.needs_approval = True
        self.db.commit()
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        booking_service.decide_booking(self.db, booking.id, False, "拒绝", self.admin)
        again = booking_service.create_booking(self.db, self.employee, self.payload(title="再次申请"))
        self.assertEqual(again.status, "pending")


class ValidationTests(BaseCase):
    def test_outside_open_hours(self):
        with self.assertRaises(ValidationError):
            booking_service.create_booking(
                self.db, self.employee,
                self.payload(start_time=self.at(6), end_time=self.at(7)),
            )

    def test_end_before_start_is_rejected_by_schema(self):
        with self.assertRaises(Exception):
            self.payload(end_time=dt.datetime.combine(self.day, dt.time(8, 0)))

    def test_capacity_limit(self):
        with self.assertRaises(ValidationError):
            booking_service.create_booking(self.db, self.employee, self.payload(attendees=99))

    def test_unavailable_room(self):
        self.room.status = "maintenance"
        self.db.commit()
        with self.assertRaises(ValidationError):
            booking_service.create_booking(self.db, self.employee, self.payload())

    def test_room_beyond_one_year_is_rejected(self):
        far = TODAY + dt.timedelta(days=400)
        with self.assertRaises(ValidationError):
            booking_service.create_booking(
                self.db, self.employee,
                self.payload(start_time=dt.datetime.combine(far, dt.time(9, 0)),
                             end_time=dt.datetime.combine(far, dt.time(10, 0))),
            )


class ApprovalTests(BaseCase):
    def test_room_requiring_approval(self):
        self.room.needs_approval = True
        self.db.commit()
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        self.assertEqual(booking.status, "pending")

    def test_visitor_needs_approval(self):
        booking = booking_service.create_booking(self.db, self.visitor, self.payload())
        self.assertEqual(booking.status, "pending")

    def test_employee_auto_approved(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        self.assertEqual(booking.status, "approved")

    def test_admin_can_approve(self):
        self.room.needs_approval = True
        self.db.commit()
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        decided = booking_service.decide_booking(self.db, booking.id, True, "同意", self.admin)
        self.assertEqual(decided.status, "approved")
        self.assertEqual(decided.approved_by, self.admin.id)

    def test_reject_sets_rejected(self):
        self.room.needs_approval = True
        self.db.commit()
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        decided = booking_service.decide_booking(self.db, booking.id, False, "冲突", self.admin)
        self.assertEqual(decided.status, "rejected")

    def test_only_pending_can_be_decided(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        with self.assertRaises(ValidationError):
            booking_service.decide_booking(self.db, booking.id, True, "", self.admin)

    def test_update_resets_to_pending_when_approval_required(self):
        self.room.needs_approval = True
        self.db.commit()
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        booking_service.decide_booking(self.db, booking.id, True, "", self.admin)
        updated = booking_service.update_booking(
            self.db, self.employee, booking.id,
            BookingUpdate(start_time=self.at(11), end_time=self.at(12)),
        )
        self.assertEqual(updated.status, "pending")

    def test_cannot_modify_other_users_booking(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        with self.assertRaises(PermissionDenied):
            booking_service.update_booking(self.db, self.visitor, booking.id, BookingUpdate(title="篡改"))

    def test_cannot_cancel_other_users_booking(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        with self.assertRaises(PermissionDenied):
            booking_service.cancel_booking(self.db, self.visitor, booking.id, "恶意取消")

    def test_admin_can_cancel_other_users_booking(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        cancelled = booking_service.cancel_booking(self.db, self.admin, booking.id, "临时调整", is_admin=True)
        self.assertEqual(cancelled.status, "cancelled")


class AvailabilityTests(BaseCase):
    def test_slots_cover_open_window(self):
        result = booking_service.room_availability(self.db, self.room.id, self.day)
        self.assertEqual(result["total_slots"], 20)  # 08:00-18:00 at 30 minutes
        self.assertEqual(result["free_slots"], 20)

    def test_booked_slot_is_marked(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        result = booking_service.room_availability(self.db, booking.room_id, self.day)
        occupied = [slot for slot in result["slots"] if not slot["available"]]
        self.assertEqual(len(occupied), 2)
        self.assertEqual(occupied[0]["booking_id"], booking.id)

    def test_conflict_query_boundaries(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        self.assertEqual(len(availability.find_room_conflicts(
            self.db, self.room.id, self.at(10), self.at(11))), 0)
        self.assertEqual(len(availability.find_room_conflicts(
            self.db, self.room.id, self.at(9, 59), self.at(11))), 1)
        self.assertEqual(len(availability.find_room_conflicts(
            self.db, self.room.id, self.at(8), self.at(9))), 0)

    def test_room_status_now(self):
        status = booking_service.room_status_now(self.db, self.room)
        self.assertFalse(status["busy"])
        self.assertEqual(status["status"], "available")


class PermissionTests(BaseCase):
    def test_default_matrix(self):
        self.assertTrue(has_permission(self.db, "admin", PERM_ROOM_VIEW))
        self.assertTrue(has_permission(self.db, "employee", PERM_BOOKING_CREATE))
        self.assertFalse(has_permission(self.db, "employee", PERM_STATS_VIEW))
        self.assertFalse(has_permission(self.db, "visitor", PERM_STATS_VIEW))

    def test_password_hashing(self):
        hashed = hash_password("secret123")
        self.assertTrue(verify_password("secret123", hashed))
        self.assertFalse(verify_password("wrong", hashed))


class EquipmentTests(BaseCase):
    def test_booking_with_equipment(self):
        equipment = Equipment(code=uniq("EQ-"), name="测试投影仪", category="display", status="normal")
        self.db.add(equipment)
        self.db.flush()
        booking = booking_service.create_booking(self.db, self.employee, self.payload(equipment_ids=[equipment.id]))
        self.assertEqual(len(booking.equipment_links), 1)

    def test_broken_equipment_is_rejected(self):
        equipment = Equipment(code=uniq("EQ-"), name="故障设备", category="display", status="broken")
        self.db.add(equipment)
        self.db.flush()
        with self.assertRaises(ValidationError):
            booking_service.create_booking(self.db, self.employee, self.payload(equipment_ids=[equipment.id]))

    def test_unknown_equipment_is_rejected(self):
        with self.assertRaises(ValidationError):
            booking_service.create_booking(self.db, self.employee, self.payload(equipment_ids=[999999]))


class NotificationTests(BaseCase):
    def test_booking_creates_notifications(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        notifications.flush_pending(self.db)
        rows = self.db.query(Notification).filter(Notification.user_id == self.employee.id).all()
        types = [row.type for row in rows]
        self.assertIn("booking_created", types)
        self.assertIn("meeting_reminder", types)

    def test_pending_booking_notifies_admins(self):
        self.room.needs_approval = True
        self.db.commit()
        booking_service.create_booking(self.db, self.employee, self.payload())
        admin_rows = self.db.query(Notification).filter(Notification.user_id == self.admin.id).all()
        self.assertTrue(admin_rows)

    def test_cancel_notifies_admins(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        booking_service.cancel_booking(self.db, self.employee, booking.id, "行程冲突")
        admin_rows = self.db.query(Notification).filter(
            Notification.user_id == self.admin.id,
            Notification.type == "system",
        ).all()
        self.assertTrue(any("取消" in row.title for row in admin_rows))

    def test_email_outbox_file_written(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        notifications.flush_pending(self.db)
        folder = Path(os.environ["OUTBOX_DIR"]) / "email"
        self.assertTrue(folder.exists())
        self.assertTrue(list(folder.glob("*.log")))

    def test_reminder_tick_sends_reminder(self):
        self.room.open_time = "00:00"
        self.room.close_time = "23:59"
        self.db.commit()
        soon = dt.datetime.now() + dt.timedelta(minutes=5)
        booking = booking_service.create_booking(
            self.db, self.employee,
            self.payload(start_time=soon, end_time=soon + dt.timedelta(minutes=30),
                         reminder_minutes=15, remind_channels=["inapp"]),
        )
        booking.reminder_sent_at = None
        self.db.commit()
        summary = reminders.tick()
        self.assertGreaterEqual(summary["reminders"], 1)
        self.db.expire_all()
        refreshed = self.db.get(Booking, booking.id)
        self.assertIsNotNone(refreshed.reminder_sent_at)
        reminder_rows = self.db.query(Notification).filter(
            Notification.booking_id == booking.id,
            Notification.type == "meeting_reminder",
        ).all()
        self.assertTrue(reminder_rows)
        self.assertTrue(all(row.status in ("sent", "read") for row in reminder_rows))

    def test_future_reminder_is_not_sent_early(self):
        booking = booking_service.create_booking(self.db, self.employee, self.payload())
        notifications.flush_pending(self.db)
        rows = self.db.query(Notification).filter(
            Notification.booking_id == booking.id,
            Notification.type == "meeting_reminder",
        ).all()
        self.assertTrue(rows)
        self.assertTrue(all(row.status == "pending" for row in rows))

    def test_auto_complete_past_bookings(self):
        self.room.open_time = "00:00"
        self.room.close_time = "23:59"
        self.db.commit()
        past = dt.datetime.now() - dt.timedelta(hours=3)
        booking = booking_service.create_booking(
            self.db, self.employee,
            self.payload(start_time=past, end_time=past + dt.timedelta(minutes=30)),
        )
        booking.status = "approved"
        self.db.commit()
        completed = booking_service.auto_complete(self.db)
        self.assertGreaterEqual(completed, 1)
        self.db.expire_all()
        self.assertEqual(self.db.get(Booking, booking.id).status, "completed")


class StatsTests(BaseCase):
    def test_room_utilization(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        rows = stats.room_utilization(self.db, self.day, self.day)
        row = next(item for item in rows if item["room_id"] == self.room.id)
        self.assertEqual(row["bookings"], 1)
        self.assertAlmostEqual(row["booked_hours"], 1.0, places=2)
        self.assertAlmostEqual(row["utilization"], 1 / 10, places=3)

    def test_peak_hours(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        rows = stats.peak_hours(self.db, self.day, self.day)
        self.assertEqual(rows[9]["bookings"], 1)
        self.assertEqual(rows[9]["busy_hours"], 1)
        self.assertEqual(rows[10]["bookings"], 0)

    def test_status_distribution(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        rows = stats.status_distribution(self.db, self.day, self.day)
        approved = next(item for item in rows if item["status"] == "approved")
        self.assertEqual(approved["count"], 1)

    def test_trends_by_day(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        rows = stats.trends(self.db, self.day, self.day, "day")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["bookings"], 1)

    def test_equipment_usage_counts_requests(self):
        equipment = Equipment(code=uniq("EQ-"), name="统计设备", category="audio", status="normal")
        self.db.add(equipment)
        self.db.flush()
        self.db.add(RoomEquipment(room_id=self.room.id, equipment_id=equipment.id, quantity=1))
        self.db.flush()
        booking_service.create_booking(self.db, self.employee, self.payload(equipment_ids=[equipment.id]))
        rows = stats.equipment_usage(self.db, self.day, self.day)
        row = next(item for item in rows if item["equipment_id"] == equipment.id)
        self.assertEqual(row["requests"], 1)
        self.assertEqual(row["rooms_installed"], 1)

    def test_weekday_heatmap(self):
        booking_service.create_booking(self.db, self.employee, self.payload())
        data = stats.weekday_heatmap(self.db, self.day, self.day)
        self.assertEqual(data["grid"][self.day.weekday()][9], 1)

    def test_overview_counts_rooms(self):
        data = stats.overview(self.db, self.day)
        self.assertGreaterEqual(data["rooms_total"], 1)
        self.assertIn("utilization_today", data)


class RoomSchemaTests(BaseCase):
    """Regression guard: room details must expose the configured equipment."""

    def test_room_detail_exposes_configured_equipment(self):
        equipment = Equipment(code=uniq("EQ-"), name="回归测试投影仪", category="display", status="normal")
        self.db.add(equipment)
        self.db.flush()
        self.db.add(RoomEquipment(room_id=self.room.id, equipment_id=equipment.id, quantity=2))
        self.db.commit()

        room = self.db.get(Room, self.room.id)
        payload = RoomOut.model_validate(room)
        self.assertEqual(len(payload.equipment), 1)
        self.assertEqual(payload.equipment[0].equipment.name, "回归测试投影仪")
        self.assertEqual(payload.equipment[0].quantity, 2)

    def test_room_detail_without_equipment(self):
        room = self.db.get(Room, self.room.id)
        payload = RoomOut.model_validate(room)
        self.assertEqual(payload.equipment, [])


class PortabilityTests(BaseCase):
    """MySQL vs SQLite 兼容性回归（这两类问题在 SQLite 下不暴露）。"""

    def test_notification_order_sql_is_mysql_compatible(self):
        """MySQL 不支持 NULLS FIRST，ORDER BY 必须保持可移植。"""
        from sqlalchemy.dialects import mysql

        from app.services.notifications import pending_statement

        statement = pending_statement(dt.datetime(2026, 1, 1, 0, 0), 10)
        sql = str(statement.compile(dialect=mysql.dialect()))
        self.assertNotIn("NULLS FIRST", sql.upper(), sql)
        self.assertIn("ORDER BY", sql.upper(), sql)

    def test_sql_scripts_force_utf8mb4_session(self):
        """初始化脚本必须显式 SET NAMES utf8mb4，否则中文会双重编码。"""
        for name in ("schema.sql", "seed.sql"):
            text = (ROOT / "sql" / name).read_text(encoding="utf-8")
            self.assertIn("SET NAMES utf8mb4", text, "缺少字符集设置: " + name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
