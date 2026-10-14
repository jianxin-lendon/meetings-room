"""End-to-end smoke test: boots the API on a scratch SQLite database and
exercises the main user journeys over real HTTP.

Run with:  python scripts/smoke_test.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.environ.get("SMOKE_PORT", "8123"))
BASE = "http://127.0.0.1:" + str(PORT)
DB_PATH = ROOT / "var" / "smoke.db"

PASSED = []
FAILED = []


def check(name, condition, detail=""):
    if condition:
        PASSED.append(name)
        print("  [PASS] " + name)
    else:
        FAILED.append(name + ((" -> " + detail) if detail else ""))
        print("  [FAIL] " + name + ((" -> " + detail) if detail else ""))


def call(method, path, body=None, token=None, expect=None):
    request = urllib.request.Request(BASE + path, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", "Bearer " + token)
    data = json.dumps(body).encode("utf-8") if body is not None else None
    try:
        with urllib.request.urlopen(request, data=data, timeout=20) as response:
            status = response.status
            payload = json.loads(response.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as error:
        status = error.code
        raw = error.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except ValueError:
            payload = raw
    except Exception as error:  # pragma: no cover - connection failures
        return 0, {"detail": str(error)}
    if expect is not None:
        check(method + " " + path + " => " + str(expect), status == expect,
              "got " + str(status) + " " + str(payload)[:160])
    return status, payload


def login(username, password):
    status, payload = call("POST", "/api/auth/login", {"username": username, "password": password}, expect=200)
    if status != 200:
        raise SystemExit("login failed for " + username + ": " + str(payload))
    return payload["access_token"]


def wait_for_server(process, timeout=90.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(BASE + "/api/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main():
    if DB_PATH.exists():
        DB_PATH.unlink()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    env = dict(os.environ)
    env.update({
        "PYTHONPATH": str(ROOT / "backend"),
        "DATABASE_URL": "sqlite:///" + DB_PATH.as_posix(),
        "AUTO_CREATE_TABLES": "true",
        "SEED_DEMO_DATA": "true",
        "REMINDER_WORKER_ENABLED": "false",
        "EMAIL_PROVIDER": "console",
        "SMS_PROVIDER": "console",
        "OUTBOX_DIR": str(ROOT / "var" / "outbox"),
    })
    print("starting server on " + BASE + " ...")
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(PORT), "--log-level", "warning"],
        cwd=str(ROOT), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
    )
    try:
        if not wait_for_server(process):
            output = process.stdout.read().decode("utf-8", "ignore") if process.stdout else ""
            print("server failed to start:\n" + output[-4000:])
            return 1

        print("\n[1] health & public config")
        status, health = call("GET", "/api/health", expect=200)
        check("health reports ok", status == 200 and health.get("status") == "ok", str(health)[:120])
        call("GET", "/api/config", expect=200)

        print("\n[2] authentication & roles")
        admin = login("admin", "admin123")
        employee = login("zhangsan", "user123")
        visitor = login("visitor", "visitor123")
        call("POST", "/api/auth/login", {"username": "admin", "password": "wrong"}, expect=401)
        call("GET", "/api/auth/me", token=employee, expect=200)
        call("GET", "/api/auth/me", expect=401)

        print("\n[3] room catalogue")
        status, rooms = call("GET", "/api/rooms?size=50", token=employee, expect=200)
        check("demo rooms seeded (8)", rooms.get("total") == 8, "total=" + str(rooms.get("total")))
        first_room = rooms["items"][0]
        status, room_detail = call("GET", "/api/rooms/" + str(first_room["id"]), token=employee, expect=200)
        check("room detail returns configured equipment", len(room_detail.get("equipment", [])) > 0,
              "equipment=" + str(room_detail.get("equipment"))[:120])
        call("GET", "/api/rooms/meta", token=employee, expect=200)
        status, equipment = call("GET", "/api/equipment?size=50", token=employee, expect=200)
        check("equipment seeded", equipment.get("total", 0) >= 8, "total=" + str(equipment.get("total")))

        print("\n[4] availability & conflict detection")
        target_date = (dt.date.today() + dt.timedelta(days=7)).isoformat()
        status, availability = call(
            "GET", "/api/rooms/" + str(first_room["id"]) + "/availability?date=" + target_date,
            token=employee, expect=200)
        check("availability returns slots", len(availability.get("slots", [])) > 0, str(availability)[:120])

        simple_room = next(item for item in rooms["items"] if not item["needs_approval"]
                           and item["status"] == "available" and item["capacity"] >= 3)

        def free_slots(room_id, count=1, after=None):
            """First N consecutive slots that are free in the room AND free for the employee.

            Room availability alone is not enough: the same person cannot be
            double-booked, and the seeded demo data already contains meetings.
            """
            _status, data = call(
                "GET", "/api/rooms/" + str(room_id) + "/availability?date=" + target_date,
                token=employee, expect=200)
            _status, mine = call(
                "GET", "/api/bookings?scope=mine&date_from=" + target_date + "&date_to=" + target_date
                + "&size=100", token=employee, expect=200)
            busy = [(item["start_time"], item["end_time"]) for item in mine["items"]
                    if item["status"] in ("pending", "approved")]
            slots = data.get("slots", [])
            for index in range(len(slots) - count + 1):
                window = slots[index:index + count]
                if not all(slot["available"] for slot in window):
                    continue
                if after and window[0]["start"] <= after:
                    continue
                if any(window[0]["start"] < end and window[-1]["end"] > start for start, end in busy):
                    continue
                return window
            return []

        window = free_slots(simple_room["id"], 2)
        if not window:
            raise SystemExit("smoke test could not find two consecutive free slots in " + simple_room["name"])
        payload = {
            "room_id": simple_room["id"],
            "title": "冒烟测试会议",
            "purpose": "自动化测试",
            "attendees": 3,
            "start_time": window[0]["start"][:16],
            "end_time": window[0]["end"][:16],
            "reminder_minutes": 15,
            "remind_channels": ["inapp", "email"],
            "equipment_ids": [],
        }
        status, booking = call("POST", "/api/bookings", payload, token=employee, expect=201)
        check("booking auto approved for employee", booking.get("status") == "approved", str(booking)[:160])
        booking_id = booking.get("id")

        status, conflict = call("POST", "/api/bookings", payload, token=employee, expect=409)
        check("duplicate booking rejected with 409",
              status == 409 and conflict.get("code") == "booking_conflict", str(conflict)[:160])

        window_start = dt.datetime.fromisoformat(window[0]["start"])
        overlap = dict(payload)
        overlap["start_time"] = (window_start + dt.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M")
        overlap["end_time"] = (window_start + dt.timedelta(minutes=45)).strftime("%Y-%m-%dT%H:%M")
        overlap["title"] = "重叠会议"
        call("POST", "/api/bookings", overlap, token=employee, expect=409)

        adjacent = dict(payload)
        adjacent["start_time"] = window[1]["start"][:16]
        adjacent["end_time"] = window[1]["end"][:16]
        adjacent["title"] = "相邻会议"
        call("POST", "/api/bookings", adjacent, token=employee, expect=201)

        outside = dict(payload)
        outside["start_time"] = target_date + "T06:00"
        outside["end_time"] = target_date + "T07:00"
        call("POST", "/api/bookings", outside, token=employee, expect=422)

        print("\n[5] approval workflow")
        approval_room = None
        approval_window = []
        for candidate in [item for item in rooms["items"] if item["needs_approval"]]:
            approval_window = free_slots(candidate["id"], 1, after=window[1]["end"])
            if approval_window:
                approval_room = candidate
                break
        if approval_room is None:
            raise SystemExit("smoke test could not find an approval room with a free slot")
        pending = dict(payload)
        pending["room_id"] = approval_room["id"]
        pending["title"] = "需审批会议"
        pending["start_time"] = approval_window[0]["start"][:16]
        pending["end_time"] = approval_window[0]["end"][:16]
        status, created = call("POST", "/api/bookings", pending, token=employee, expect=201)
        if "id" not in created:
            raise SystemExit("approval-room booking was not created: " + str(created)[:300])
        check("approval room booking is pending", created.get("status") == "pending", str(created)[:160])
        call("POST", "/api/bookings/" + str(created["id"]) + "/decision",
             {"approve": True, "note": "同意"}, token=employee, expect=403)
        status, approved = call("POST", "/api/bookings/" + str(created["id"]) + "/decision",
                                {"approve": True, "note": "同意"}, token=admin, expect=200)
        check("admin approval moves booking to approved", approved.get("status") == "approved", str(approved)[:160])

        visitor_window = free_slots(simple_room["id"], 1, after=window[1]["end"])
        if not visitor_window:
            raise SystemExit("smoke test could not find a free slot for the visitor booking")
        visitor_booking = dict(payload)
        visitor_booking["room_id"] = simple_room["id"]
        visitor_booking["title"] = "访客会议"
        visitor_booking["start_time"] = visitor_window[0]["start"][:16]
        visitor_booking["end_time"] = visitor_window[0]["end"][:16]
        status, visitor_created = call("POST", "/api/bookings", visitor_booking, token=visitor, expect=201)
        check("visitor booking requires approval", visitor_created.get("status") == "pending", str(visitor_created)[:160])

        print("\n[6] update & cancel")
        status, updated = call("PATCH", "/api/bookings/" + str(booking_id),
                               {"title": "冒烟测试会议（已改）"}, token=employee, expect=200)
        check("booking updated", updated.get("title", "").endswith("（已改）"), str(updated)[:120])
        status, cancelled = call("POST", "/api/bookings/" + str(booking_id) + "/cancel",
                                 {"reason": "测试取消"}, token=employee, expect=200)
        check("booking cancelled", cancelled.get("status") == "cancelled", str(cancelled)[:120])

        print("\n[7] notifications & reminders")
        status, notifications = call("GET", "/api/notifications?limit=50", token=employee, expect=200)
        titles = [item["title"] for item in notifications.get("items", [])]
        check("booking confirmation notification queued", any("预订" in title for title in titles), str(titles)[:200])
        status, unread = call("GET", "/api/notifications/unread-count", token=employee, expect=200)
        check("unread counter works", "unread" in unread, str(unread))
        call("GET", "/api/notifications/outbox", token=admin, expect=200)
        call("GET", "/api/notifications/outbox", token=employee, expect=403)
        email_dir = ROOT / "var" / "outbox" / "email"
        email_files = list(email_dir.glob("*.log")) if email_dir.exists() else []
        check("email outbox written", len(email_files) > 0, str(email_files))

        print("\n[8] permissions")
        call("GET", "/api/users", token=employee, expect=403)
        call("GET", "/api/users", token=admin, expect=200)
        call("GET", "/api/stats/overview", token=employee, expect=403)
        call("GET", "/api/stats/overview", token=admin, expect=200)
        call("GET", "/api/permissions", token=admin, expect=200)
        status, matrix = call("PUT", "/api/permissions/visitor",
                              {"permissions": {"booking.create": False}}, token=admin, expect=200)
        check("permission matrix updated",
              matrix.get("permissions", {}).get("booking.create") is False, str(matrix)[:160])
        call("POST", "/api/bookings", visitor_booking, token=visitor, expect=403)
        call("PUT", "/api/permissions/visitor", {"permissions": {"booking.create": True}}, token=admin, expect=200)

        print("\n[9] administration")
        status, new_room = call("POST", "/api/rooms", {
            "code": "SMOKE-1", "name": "冒烟测试会议室", "building": "E栋", "floor": "1F",
            "capacity": 4, "room_type": "small", "open_time": "08:00", "close_time": "20:00",
        }, token=admin, expect=201)
        check("room created", new_room.get("code") == "SMOKE-1", str(new_room)[:160])
        call("PATCH", "/api/rooms/" + str(new_room["id"]), {"capacity": 6}, token=admin, expect=200)
        call("POST", "/api/rooms", {"code": "SMOKE-1", "name": "重复编号", "capacity": 4}, token=admin, expect=422)
        call("DELETE", "/api/rooms/" + str(new_room["id"]), token=admin, expect=200)

        status, new_equipment = call("POST", "/api/equipment", {
            "code": "EQ-SMOKE", "name": "冒烟测试设备", "category": "other", "status": "normal",
        }, token=admin, expect=201)
        call("POST", "/api/equipment/maintenance", {
            "equipment_id": new_equipment["id"], "record_type": "inspection",
            "description": "冒烟测试巡检", "performed_at": dt.date.today().isoformat(), "status": "done",
        }, token=admin, expect=201)
        call("PATCH", "/api/equipment/" + str(new_equipment["id"]), {"status": "broken"}, token=admin, expect=200)
        call("DELETE", "/api/equipment/" + str(new_equipment["id"]), token=admin, expect=200)

        print("\n[10] statistics")
        for path in ("/api/stats/overview", "/api/stats/rooms", "/api/stats/peak-hours",
                     "/api/stats/heatmap", "/api/stats/trends?granularity=day", "/api/stats/status",
                     "/api/stats/equipment", "/api/stats/departments", "/api/audit/logs"):
            call("GET", path, token=admin, expect=200)
        status, stats = call("GET", "/api/stats/rooms", token=admin, expect=200)
        check("utilisation computed", stats["items"][0]["utilization"] > 0, str(stats["items"][0])[:160])
        status, calendar = call("GET", "/api/bookings/calendar?date=" + target_date, token=employee, expect=200)
        check("calendar returns rooms and bookings", len(calendar.get("rooms", [])) == 8, str(calendar)[:120])
        call("GET", "/api/rooms/free?date=" + target_date + "&start_time=13:00&end_time=14:00&capacity_min=2",
             token=employee, expect=200)

        print("\n[11] static frontend")
        with urllib.request.urlopen(BASE + "/", timeout=10) as response:
            html = response.read().decode("utf-8", "ignore")
        check("index.html served", "会议室管理系统" in html, html[:120])
        with urllib.request.urlopen(BASE + "/login.html", timeout=10) as response:
            login_html = response.read().decode("utf-8", "ignore")
        check("login.html served", "登录" in login_html, login_html[:120])
    finally:
        process.terminate()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:  # pragma: no cover
            process.kill()

    print("\n" + "=" * 62)
    print("PASSED: " + str(len(PASSED)) + "    FAILED: " + str(len(FAILED)))
    if FAILED:
        for item in FAILED:
            print("  - " + item)
        return 1
    print("all smoke tests passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
