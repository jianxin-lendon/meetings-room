# REST 接口说明

- 基础前缀：/api
- 认证方式：HTTP 头 Authorization: Bearer <JWT>
- 交互式文档：启动后访问 /docs（Swagger UI）或 /redoc
- 通用错误响应：

    { "detail": "错误说明", "code": "错误码", "extra": { "conflicts": [ ... ] } }

常用错误码：unauthorized(401)、permission_denied(403)、not_found(404)、booking_conflict(409)、validation_error(422)、internal_error(500)。

## 1. 系统

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | /api/health | 公开 | 健康检查，返回数据库连通信息 |
| GET | /api/config | 公开 | 前端初始化配置（时区、演示账号、权限目录） |

## 2. 认证与用户

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | /api/auth/register | 公开 | 注册（首个用户自动成为管理员；管理员角色需已在册的管理员创建） |
| POST | /api/auth/login | 公开 | 登录，返回 JWT 与用户信息 |
| GET | /api/auth/me | 登录 | 当前用户 |
| POST | /api/auth/password | 登录 | 修改本人密码 |
| GET | /api/users | user.manage | 用户列表（关键字/角色筛选、分页） |
| POST | /api/users | user.manage | 新增用户 |
| PATCH | /api/users/{id} | user.manage | 修改用户（姓名/邮箱/手机/部门/角色/启停） |
| POST | /api/users/{id}/reset-password?new_password= | user.manage | 重置密码 |
| GET | /api/permissions | role.manage | 三角色权限矩阵 + 权限码目录 |
| PUT | /api/permissions/{role} | role.manage | 保存角色权限（即时生效） |

登录示例：

    curl -X POST http://127.0.0.1:8000/api/auth/login \
      -H "Content-Type: application/json" \
      -d "{\"username\":\"admin\",\"password\":\"admin123\"}"

    {
      "access_token": "eyJhbGciOi...",
      "token_type": "bearer",
      "expires_in": 43200,
      "user": { "id": 1, "username": "admin", "role": "admin", "full_name": "系统管理员", ... }
    }

## 3. 会议室与设备

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | /api/rooms | room.view | 会议室列表；支持 keyword、building、room_type、status、capacity_min、capacity_max、equipment_ids、page、size，返回每间房的实时忙闲与设备摘要 |
| GET | /api/rooms/meta | 登录 | 筛选元数据（楼宇、类型、设备类别） |
| GET | /api/rooms/free | room.view | 指定日期与时段查询空闲会议室（date、start_time、end_time、capacity_min、building、equipment_ids） |
| GET | /api/rooms/{id} | room.view | 会议室详情（含设备清单、照片、平面图坐标） |
| GET | /api/rooms/{id}/availability?date=YYYY-MM-DD | room.view | 当日时段网格（free_slots/total_slots/slots） |
| GET | /api/rooms/{id}/status | 登录 | 实时状态（是否占用、当前与下一场会议） |
| POST | /api/rooms | room.manage | 新增会议室（可同时配置设备） |
| PATCH | /api/rooms/{id} | room.manage | 修改会议室（含状态、审批开关、开放时段、时段粒度） |
| DELETE | /api/rooms/{id} | room.manage | 删除会议室（存在预订记录时返回 409，建议改为停用） |
| GET | /api/equipment | 登录 | 设备列表（keyword/category/status/分页） |
| POST | /api/equipment | equipment.manage | 新增设备 |
| PATCH | /api/equipment/{id} | equipment.manage | 修改设备 |
| DELETE | /api/equipment/{id} | equipment.manage | 删除设备 |
| GET | /api/equipment/maintenance | 登录 | 维护记录列表 |
| POST | /api/equipment/maintenance | equipment.manage | 登记维护/维修，并联动设备状态与下次维护日期 |

时段查询示例：

    curl "http://127.0.0.1:8000/api/rooms/1/availability?date=2026-10-20" \
      -H "Authorization: Bearer $TOKEN"

    {
      "room_id": 1, "room_name": "A栋201 中型会议室", "date": "2026-10-20",
      "open_time": "08:00", "close_time": "20:00", "slot_minutes": 30,
      "free_slots": 18, "total_slots": 24,
      "slots": [ { "label": "08:00-08:30", "available": true, ... }, ... ]
    }

## 4. 预订

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| POST | /api/bookings | booking.create | 创建预订；冲突返回 409 并附冲突明细 |
| GET | /api/bookings | 登录 | 预订列表；scope=mine/all、room_id、status、date_from、date_to、keyword、order、分页。非管理员请求 scope=all 会被降级为 mine |
| GET | /api/bookings/calendar?date=&room_id=&building= | 登录 | 日历/看板数据（当日会议 + 会议室列表） |
| GET | /api/bookings/pending | booking.approve | 待审批列表 |
| GET | /api/bookings/{id} | 本人或管理员 | 预订详情 |
| PATCH | /api/bookings/{id} | booking.update.own / 管理员 | 修改预订（时间、会议室、人数、提醒、备注）；需审批的会议室回到待审批并重新检测冲突 |
| POST | /api/bookings/{id}/cancel | booking.cancel.own / booking.cancel.any | 取消预订（可带取消原因），自动通知预订人与管理员 |
| POST | /api/bookings/{id}/decision | booking.approve | 审批（approve=true/false 与审批意见） |

创建预订示例：

    curl -X POST http://127.0.0.1:8000/api/bookings \
      -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
      -d "{
            \"room_id\": 2,
            \"title\": \"Q4 产品规划评审\",
            \"purpose\": \"跨部门评审\",
            \"attendees\": 8,
            \"start_time\": \"2026-10-20T14:00\",
            \"end_time\": \"2026-10-20T15:30\",
            \"reminder_minutes\": 15,
            \"remind_channels\": [\"inapp\", \"email\"],
            \"equipment_ids\": [3, 4]
          }"

冲突响应：

    HTTP/1.1 409 Conflict
    {
      "detail": "该时段已被预订：周例会（2026-10-20 14:00 - 15:00）",
      "code": "booking_conflict",
      "extra": { "conflicts": [ { "id": 42, "code": "BK20261020-003", "title": "周例会",
                                  "start_time": "2026-10-20T14:00:00", "end_time": "2026-10-20T15:00:00" } ] }
    }

## 5. 通知

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | /api/notifications | 登录 | 我的站内通知（unread_only、分页）；调用前会投递到期通知 |
| GET | /api/notifications/unread-count | 登录 | 未读数量（顶栏铃铛） |
| POST | /api/notifications/{id}/read | 登录 | 标记单条已读 |
| POST | /api/notifications/read-all | 登录 | 全部标记已读 |
| GET | /api/notifications/outbox | notification.manage | 邮件/短信发件箱记录（channel、status 筛选） |
| POST | /api/notifications/flush | notification.manage | 立即投递队列中的通知 |
| POST | /api/notifications/test | 登录 | 给自己发送一条测试通知 |

## 6. 统计与审计

| 方法 | 路径 | 权限 | 说明 |
| --- | --- | --- | --- |
| GET | /api/stats/overview?day= | stats.view | 总览 KPI（会议室数、今日预订、今日使用率、待审批、设备关注） |
| GET | /api/stats/rooms?date_from=&date_to= | stats.view | 每间会议室预订数、取消数、占用时长、使用率、平均人数、座位利用率 |
| GET | /api/stats/peak-hours?date_from=&date_to= | stats.view | 0-23 时预订分布与最忙时段 |
| GET | /api/stats/heatmap?date_from=&date_to= | stats.view | 星期 × 时段热力矩阵 |
| GET | /api/stats/trends?date_from=&date_to=&granularity=day|week|month | stats.view | 使用趋势 |
| GET | /api/stats/status?date_from=&date_to= | stats.view | 预订状态分布 |
| GET | /api/stats/equipment?date_from=&date_to= | stats.view | 设备安装数、被预订引用次数、下次维护 |
| GET | /api/stats/departments?date_from=&date_to= | stats.view | 部门预订场次与占用小时 |
| GET | /api/audit/logs?keyword=&action= | audit.view | 审计日志（分页） |

## 7. 分页约定

列表接口统一返回：

    { "items": [ ... ], "total": 123, "page": 1, "size": 20 }

请求参数 page（默认 1）、size（默认 20，上限 100/200 视接口而定）。
