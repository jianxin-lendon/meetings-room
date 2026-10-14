r"""Live demonstration of the Meeting Room Management System.

Drives a *running* instance through the main user journeys and prints a
readable transcript, so the whole feature set can be shown end to end.

Prerequisites (from the project root):

    python scripts/setup_venv.py                    # once: create .venv
    .\scripts\run_dev.ps1                           # terminal 1: start server
    .\.venv\Scripts\python.exe scripts\demo.py      # terminal 2: run this demo

Options:

    --base-url URL   target instance (default http://127.0.0.1:8000)
    --keep           keep the demo bookings (default: cancel them afterwards)
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STEP = {"n": 0}
FAILURES = []


def banner(title):
    print("")
    print("=" * 78)
    print(" " + title)
    print("=" * 78)


def section(title):
    STEP["n"] += 1
    print("")
    print("-" * 78)
    print("[%d] %s" % (STEP["n"], title))
    print("-" * 78)


def info(label, value):
    print("  %-20s %s" % (label + ":", value))


def expect(label, condition, detail=""):
    if not condition:
        FAILURES.append(label)
    print("  [%s] %-44s %s" % ("OK  " if condition else "FAIL", label, detail))


class Client:
    def __init__(self, base_url):
        self.base = base_url.rstrip("/")
        self.api = self.base + "/api"

    def call(self, method, path, body=None, token=None, raw=False):
        request = urllib.request.Request((self.base if raw else self.api) + path, method=method)
        request.add_header("Content-Type", "application/json")
        if token:
            request.add_header("Authorization", "Bearer " + token)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        try:
            with urllib.request.urlopen(request, data=data, timeout=25) as response:
                payload, status = response.read().decode("utf-8"), response.status
        except urllib.error.HTTPError as error:
            payload, status = error.read().decode("utf-8"), error.code
        except Exception as error:  # pragma: no cover - connection problems
            return 0, {"detail": str(error)}
        try:
            return status, json.loads(payload or "null")
        except ValueError:
            return status, payload

    def login(self, username, password):
        status, payload = self.call("POST", "/auth/login", {"username": username, "password": password})
        if status != 200:
            raise SystemExit("login failed for " + username + ": " + str(payload))
        return payload["access_token"], payload["user"]


def free_slots(client, token, room_id, day, count=2, after=None):
    _status, data = client.call("GET", "/rooms/%d/availability?date=%s" % (room_id, day), token=token)
    slots = data.get("slots", [])
    for index in range(len(slots) - count + 1):
        window = slots[index:index + count]
        if not all(slot["available"] for slot in window):
            continue
        if after and window[0]["start"] <= after:
            continue
        return window
    return []


def newest_email(limit=13):
    folder = ROOT / "var" / "outbox" / "email"
    files = sorted(folder.glob("*.log")) if folder.exists() else []
    if not files:
        return "(发件箱为空)"
    return "\n".join(files[-1].read_text(encoding="utf-8", errors="replace").strip().splitlines()[-limit:])


def main():
    parser = argparse.ArgumentParser(description="Demonstrate the running meeting room system")
    parser.add_argument("--base-url", default=os.environ.get("MRMS_BASE_URL", "http://127.0.0.1:8000"))
    parser.add_argument("--keep", action="store_true", help="keep the demo bookings after the run")
    args = parser.parse_args()

    client = Client(args.base_url)
    created = []
    today = dt.date.today()
    demo_day = today + dt.timedelta(days=9)

    banner("会议室管理系统 · 实机演示")
    print("  target : " + client.base + "      date : " + today.isoformat())

    # ---------------------------------------------------------------- 1
    section("运行环境与健康检查")
    status, health = client.call("GET", "/health")
    info("HTTP 状态", status)
    info("应用", str(health.get("app")) + " v" + str(health.get("version")))
    info("数据库", str(health.get("database")))
    info("SQLite 回退", str(health.get("sqlite_fallback")))
    info("服务器时间", str(health.get("time")))
    expect("健康检查返回 ok", status == 200 and health.get("status") == "ok")

    # ---------------------------------------------------------------- 2
    section("身份认证与角色")
    admin_token, admin = client.login("admin", "admin123")
    employee_token, employee = client.login("zhangsan", "user123")
    visitor_token, visitor = client.login("visitor", "visitor123")
    info("管理员", admin["full_name"] + " / " + admin["role"])
    info("员工", employee["full_name"] + " / " + str(employee["department"]) + " / " + employee["role"])
    info("访客", visitor["full_name"] + " / " + visitor["role"])
    status, _ = client.call("POST", "/auth/login", {"username": "admin", "password": "wrong"})
    expect("错误口令被拒绝", status == 401, "HTTP " + str(status))
    status, _ = client.call("GET", "/auth/me")
    expect("未携带令牌被拒绝", status == 401, "HTTP " + str(status))
    status, me = client.call("GET", "/auth/me", token=employee_token)
    expect("携带令牌返回当前用户", status == 200, str(me.get("username")))

    # ---------------------------------------------------------------- 3
    section("会议室目录与实时状态")
    status, rooms = client.call("GET", "/rooms?size=50", token=employee_token)
    info("会议室总数", str(rooms["total"]))
    for room in rooms["items"]:
        if room["current_booking"]:
            detail = "进行中：" + room["current_booking"]["title"]
        elif room["next_booking"]:
            detail = "空闲 · 下一场 " + room["next_booking"]["start_time"][11:16] + " " + room["next_booking"]["title"]
        else:
            detail = "空闲 · 今日无后续会议"
        print("      %-7s %-18s %3d人 %-4s %-5s %s" % (
            room["code"], room["name"], room["capacity"],
            "使用中" if room["busy_now"] else "空闲",
            "需审批" if room["needs_approval"] else "即时", detail))
    big = client.call("GET", "/rooms?capacity_min=30&size=50", token=employee_token)[1]
    info("容量>=30", str(big["total"]) + " 间：" + ", ".join(r["code"] for r in big["items"]))
    meta = client.call("GET", "/rooms/meta", token=employee_token)[1]
    info("楼宇 / 类型", "/".join(meta["buildings"]) + "  |  " + "/".join(meta["room_types"]))

    # ---------------------------------------------------------------- 4
    section("时段可用性与空闲会议室查询")
    simple = next(r for r in rooms["items"] if not r["needs_approval"] and r["capacity"] >= 3 and r["status"] == "available")
    status, availability = client.call("GET", "/rooms/%d/availability?date=%s" % (simple["id"], demo_day.isoformat()), token=employee_token)
    info("会议室", simple["name"] + "（" + simple["code"] + "）")
    info("日期 / 粒度", availability["date"] + " / " + str(availability["slot_minutes"]) + " 分钟")
    info("空闲时段", str(availability["free_slots"]) + " / " + str(availability["total_slots"]))
    print("      前 6 个时段：" + "  ".join(
        "[" + s["label"] + " " + ("空闲" if s["available"] else "占用") + "]" for s in availability["slots"][:6]))

    window = free_slots(client, employee_token, simple["id"], demo_day.isoformat())
    if not window:
        raise SystemExit("找不到连续空闲时段，演示中止")
    start, end = window[0]["start"][:16], window[0]["end"][:16]
    status, free = client.call("GET", "/rooms/free?date=%s&start_time=%s&end_time=%s&capacity_min=3" % (
        demo_day.isoformat(), start[11:], end[11:]), token=employee_token)
    expect("按时间/人数查询空闲会议室", status == 200, "该时段可用 " + str(len(free)) + " 间")

    # ---------------------------------------------------------------- 5
    section("在线预订（员工 → 即时确认）")
    payload = {
        "room_id": simple["id"], "title": "演示：季度规划会", "purpose": "系统演示",
        "attendees": 3, "start_time": start, "end_time": end,
        "reminder_minutes": 15, "remind_channels": ["inapp", "email"],
        "equipment_ids": [], "contact_phone": "13900000002",
    }
    status, booking = client.call("POST", "/bookings", payload, token=employee_token)
    created.append(booking.get("id"))
    info("预订号", booking.get("code"))
    info("会议室 / 时间", booking["room_name"] + " | " + booking["start_time"][11:16] + "-" + booking["end_time"][11:16])
    info("状态", booking["status"])
    expect("员工预订即时确认", status == 201 and booking["status"] == "approved", "HTTP " + str(status))

    # ---------------------------------------------------------------- 6
    section("冲突检测（防冲突、防重复预订）")
    status, conflict = client.call("POST", "/bookings", payload, token=employee_token)
    info("重复提交", "HTTP " + str(status) + " · " + str(conflict.get("detail")))
    expect("同一时段重复预订被拒绝", status == 409)
    overlap = dict(payload)
    overlap["start_time"] = (dt.datetime.fromisoformat(window[0]["start"]) + dt.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M")
    overlap["end_time"] = (dt.datetime.fromisoformat(window[0]["end"]) + dt.timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M")
    status, _ = client.call("POST", "/bookings", overlap, token=employee_token)
    expect("部分重叠被拒绝", status == 409, "HTTP " + str(status))
    adjacent = dict(payload)
    adjacent["start_time"] = window[1]["start"][:16]
    adjacent["end_time"] = window[1]["end"][:16]
    adjacent["title"] = "演示：相邻时段会议"
    status, second = client.call("POST", "/bookings", adjacent, token=employee_token)
    created.append(second.get("id"))
    expect("紧邻时段允许预订", status == 201, "HTTP " + str(status))
    outside = dict(payload)
    outside["start_time"] = demo_day.isoformat() + "T06:00"
    outside["end_time"] = demo_day.isoformat() + "T07:00"
    status, outside_result = client.call("POST", "/bookings", outside, token=employee_token)
    info("开放时段外提交", "HTTP " + str(status) + " · " + str(outside_result.get("detail")))
    expect("超出开放时段被拒绝", status == 422, "HTTP " + str(status))

    # ---------------------------------------------------------------- 7
    section("审批流程（需审批会议室 / 访客）")
    approval_room = next(r for r in rooms["items"] if r["needs_approval"])
    approval_window = free_slots(client, employee_token, approval_room["id"], demo_day.isoformat(),
                                 count=1, after=window[1]["end"])
    pending = dict(payload)
    pending.update(room_id=approval_room["id"], title="演示：客户方案沟通",
                   start_time=approval_window[0]["start"][:16], end_time=approval_window[0]["end"][:16])
    status, pending_booking = client.call("POST", "/bookings", pending, token=employee_token)
    created.append(pending_booking.get("id"))
    info("提交到 " + approval_room["code"], "状态 " + str(pending_booking.get("status")))
    expect("需审批会议室进入待审批", pending_booking.get("status") == "pending")
    status, pending_list = client.call("GET", "/bookings/pending", token=admin_token)
    expect("管理员可见待审批列表", status == 200, str(len(pending_list)) + " 条待审批")
    status, _ = client.call("POST", "/bookings/%d/decision" % pending_booking["id"], {"approve": True, "note": "同意"}, token=employee_token)
    expect("员工无权审批", status == 403, "HTTP " + str(status))
    status, decided = client.call("POST", "/bookings/%d/decision" % pending_booking["id"],
                                  {"approve": True, "note": "已确认，请准时使用"}, token=admin_token)
    expect("管理员审批通过", status == 200 and decided["status"] == "approved", "状态 " + str(decided.get("status")))

    visitor_window = free_slots(client, employee_token, simple["id"], demo_day.isoformat(),
                                count=1, after=window[1]["end"])
    visitor_booking = dict(payload)
    visitor_booking.update(title="演示：访客来访",
                           start_time=visitor_window[0]["start"][:16], end_time=visitor_window[0]["end"][:16])
    status, created_visitor = client.call("POST", "/bookings", visitor_booking, token=visitor_token)
    created.append(created_visitor.get("id"))
    expect("访客预订强制进入待审批", status == 201 and created_visitor["status"] == "pending",
           "状态 " + str(created_visitor.get("status")))

    # ---------------------------------------------------------------- 8
    section("修改与取消（自动通知预订人与管理员）")
    status, updated = client.call("PATCH", "/bookings/%d" % created[0], {"title": "演示：季度规划会（已调整）"}, token=employee_token)
    expect("修改预订", status == 200 and updated["title"].endswith("（已调整）"), "HTTP " + str(status))
    status, cancelled = client.call("POST", "/bookings/%d/cancel" % created[0], {"reason": "演示结束，释放时段"}, token=employee_token)
    expect("取消预订", status == 200 and cancelled["status"] == "cancelled", "状态 " + str(cancelled.get("status")))

    # ---------------------------------------------------------------- 9
    section("通知中心与发件箱")
    status, notifications = client.call("GET", "/notifications?limit=50", token=employee_token)
    info("员工站内通知", str(notifications["total"]) + " 条")
    for item in notifications["items"][:5]:
        print("      · [%-18s] %s" % (item["type"], item["title"]))
    status, unread = client.call("GET", "/notifications/unread-count", token=employee_token)
    info("未读数量", str(unread["unread"]))
    status, admin_notifications = client.call("GET", "/notifications?limit=50", token=admin_token)
    info("管理员通知", str(admin_notifications["total"]) + " 条（预订创建/变更/取消同步告知管理员）")
    status, outbox = client.call("GET", "/notifications/outbox?size=5", token=admin_token)
    info("外部通道记录", str(outbox["total"]) + " 条（邮件/短信）")
    print("      最近一封邮件：")
    for text in newest_email().splitlines():
        print("        | " + text)

    # --------------------------------------------------------------- 10
    section("会前提醒（后台任务触发）")
    moment = dt.datetime.now() + dt.timedelta(minutes=10)
    reminder_payload = dict(payload)
    reminder_payload.update(title="演示：会前提醒", reminder_minutes=15, remind_channels=["inapp"],
                            start_time=moment.strftime("%Y-%m-%dT%H:%M"),
                            end_time=(moment + dt.timedelta(minutes=30)).strftime("%Y-%m-%dT%H:%M"))
    if 8 <= moment.hour < 19:
        status, reminder_booking = client.call("POST", "/bookings", reminder_payload, token=employee_token)
        created.append(reminder_booking.get("id"))
        info("新建会议", reminder_booking.get("code") + "  开始于 " + moment.strftime("%H:%M"))
        env = dict(os.environ)
        env["PYTHONPATH"] = str(ROOT / "backend")
        result = subprocess.run([sys.executable, "-c", "from app.services import reminders; print(reminders.tick())"],
                                cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=120)
        info("reminders.tick()", (result.stdout or result.stderr).strip()[-150:])
        status, after = client.call("GET", "/notifications?limit=5", token=employee_token)
        reminder_items = [n for n in after["items"] if n["type"] == "meeting_reminder"]
        expect("会前提醒已生成并投递", bool(reminder_items), reminder_items[0]["title"] if reminder_items else "无")
        if reminder_items:
            print("      提醒内容：")
            for text in reminder_items[0]["content"].splitlines():
                print("        | " + text)
    else:
        info("会前提醒", "当前不在开放时段内，跳过手工触发（线上服务每 30 秒自动扫描）")

    # --------------------------------------------------------------- 11
    section("权限控制")
    status, _ = client.call("GET", "/users", token=employee_token)
    expect("员工无权查看用户列表", status == 403, "HTTP " + str(status))
    status, _ = client.call("GET", "/stats/overview", token=employee_token)
    expect("员工无权查看统计", status == 403, "HTTP " + str(status))
    status, _ = client.call("GET", "/notifications/outbox", token=employee_token)
    expect("员工无权查看发件箱", status == 403, "HTTP " + str(status))
    status, matrix = client.call("GET", "/permissions", token=admin_token)
    info("权限矩阵", str(len(matrix)) + " 个角色 × " + str(len(matrix[0]["items"])) + " 项权限")
    client.call("PUT", "/permissions/visitor", {"permissions": {"booking.create": False}}, token=admin_token)
    status, denied = client.call("POST", "/bookings", visitor_booking, token=visitor_token)
    expect("关闭权限后访客立即无法预订", status == 403, "HTTP " + str(status) + " · " + str(denied.get("detail")))
    client.call("PUT", "/permissions/visitor", {"permissions": {"booking.create": True}}, token=admin_token)
    status, _ = client.call("POST", "/bookings", visitor_booking, token=visitor_token)
    expect("恢复权限后访客可再次预订", status in (201, 409), "HTTP " + str(status))

    # --------------------------------------------------------------- 12
    section("资源与用户管理（管理员）")
    status, new_room = client.call("POST", "/rooms", {
        "code": "DEMO-1", "name": "演示临时会议室", "building": "E栋", "floor": "1F",
        "capacity": 5, "room_type": "small", "open_time": "08:00", "close_time": "20:00",
    }, token=admin_token)
    expect("新增会议室", status == 201, str(new_room.get("code")))
    status, new_equipment = client.call("POST", "/equipment", {
        "code": "EQ-DEMO", "name": "演示设备-便携投屏", "category": "display", "status": "normal",
    }, token=admin_token)
    expect("新增设备", status == 201, str(new_equipment.get("code")))
    client.call("PATCH", "/rooms/%d" % new_room["id"],
                {"equipment": [{"equipment_id": new_equipment["id"], "quantity": 1}]}, token=admin_token)
    status, room_detail = client.call("GET", "/rooms/%d" % new_room["id"], token=admin_token)
    expect("会议室配置设备", len(room_detail.get("equipment", [])) == 1,
           ", ".join(link["equipment"]["name"] for link in room_detail.get("equipment", [])))
    status, maintenance = client.call("POST", "/equipment/maintenance", {
        "equipment_id": new_equipment["id"], "record_type": "inspection", "description": "演示：例行巡检",
        "performed_at": today.isoformat(), "performed_by": admin["full_name"], "status": "done",
    }, token=admin_token)
    expect("登记维护记录", status == 201, "记录 #" + str(maintenance.get("id")))
    status, users = client.call("GET", "/users?size=50", token=admin_token)
    info("系统用户", str(users["total"]) + " 个：" + ", ".join(u["username"] + "(" + u["role"] + ")" for u in users["items"]))
    client.call("DELETE", "/rooms/%d" % new_room["id"], token=admin_token)
    client.call("DELETE", "/equipment/%d" % new_equipment["id"], token=admin_token)
    info("清理", "演示用会议室与设备已删除")

    # --------------------------------------------------------------- 13
    section("统计与分析")
    status, overview = client.call("GET", "/stats/overview", token=admin_token)
    info("今日预订", str(overview["bookings_today"]) + " 场 · 使用率 %.1f%%" % (overview["utilization_today"] * 100))
    info("会议室 / 待审批", str(overview["rooms_total"]) + " 间 / " + str(overview["bookings_pending_total"]) + " 条")
    month_from = (today - dt.timedelta(days=29)).isoformat()
    window_arg = "date_from=%s&date_to=%s" % (month_from, today.isoformat())
    status, util = client.call("GET", "/stats/rooms?" + window_arg, token=admin_token)
    info("近 30 天", str(util["summary"]["bookings"]) + " 场 · 平均使用率 %.1f%%" % (util["summary"]["avg_utilization"] * 100))
    print("      使用率 Top5：")
    for row in util["items"][:5]:
        print("        %-7s %-18s %3d场 %6.2f小时  使用率%6.2f%%  座位利用率%6.2f%%" % (
            row["code"], row["name"], row["bookings"], row["booked_hours"],
            row["utilization"] * 100, row["seat_occupancy"] * 100))
    status, peak = client.call("GET", "/stats/peak-hours?" + window_arg, token=admin_token)
    top = sorted(peak["items"], key=lambda item: item["bookings"], reverse=True)[:4]
    info("高峰时段", ", ".join(item["label"] + "(" + str(item["bookings"]) + "场)" for item in top))
    status, trends = client.call("GET", "/stats/trends?granularity=week&" + window_arg, token=admin_token)
    info("按周趋势", " | ".join(item["period"] + ": " + str(item["bookings"]) + "场" for item in trends["items"][-3:]))
    status, heat = client.call("GET", "/stats/heatmap?" + window_arg, token=admin_token)
    cells = sorted(((heat["grid"][d][h], heat["weekdays"][d], heat["hours"][h]) for d in range(7) for h in range(24)), reverse=True)[:3]
    info("热力图最忙格", ", ".join("%s %s时(%d场)" % (c[1], c[2], c[0]) for c in cells))
    status, equipment_stats = client.call("GET", "/stats/equipment?" + window_arg, token=admin_token)
    used = sorted(equipment_stats["items"], key=lambda item: item["requests"], reverse=True)[:3]
    info("设备引用 Top3", ", ".join(item["name"] + "(" + str(item["requests"]) + ")" for item in used))
    status, departments = client.call("GET", "/stats/departments?" + window_arg, token=admin_token)
    info("部门使用 Top3", ", ".join(item["department"] + "(" + str(item["bookings"]) + "场)" for item in departments["items"][:3]))

    # --------------------------------------------------------------- 14
    section("审计日志")
    status, audit = client.call("GET", "/audit/logs?size=6", token=admin_token)
    info("日志总数", str(audit["total"]))
    for item in audit["items"][:6]:
        print("      · %s  %-20s %-9s %s" % (item["created_at"][11:16], item["action"], item["username"], item["detail"][:42]))

    # --------------------------------------------------------------- 15
    section("前端页面与静态资源可达性")
    pages = ["/", "/login.html", "/rooms.html", "/room.html?id=1", "/booking.html", "/my-bookings.html",
             "/notifications.html", "/admin.html", "/stats.html", "/assets/css/styles.css",
             "/assets/js/api.js", "/docs"]
    for page in pages:
        status, body = client.call("GET", page, raw=True)
        expect("GET " + page, status == 200, (str(len(str(body))) + " bytes") if status == 200 else "HTTP " + str(status))

    # --------------------------------------------------------------- 16
    if not args.keep:
        section("清理本次演示产生的预订")
        for booking_id in created:
            if not booking_id:
                continue
            status, _ = client.call("POST", "/bookings/%d/cancel" % booking_id,
                                    {"reason": "演示结束自动清理"}, token=admin_token)
            note = "已取消，时段已释放" if status == 200 else ("此前已取消，跳过" if status == 422 else "HTTP " + str(status))
            print("  [%s] #%-4s %s" % ("OK  " if status == 200 else "----", booking_id, note))

    banner("演示完成")
    print("  访问地址 : " + client.base + "/        登录页 /login.html        接口文档 /docs")
    print("  演示账号 : admin/admin123 · zhangsan/user123 · visitor/visitor123")
    print("  断言失败 : " + (str(len(FAILURES)) if FAILURES else "0"))
    for item in FAILURES:
        print("    - " + item)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
