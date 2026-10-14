# 架构设计说明

## 1. 总体架构

    ┌──────────────────────────────────────────────────────────────┐
    │                        浏览器（原生 HTML/CSS/JS）              │
    │  登录  │  概览  │  会议室列表/详情  │  预订  │  我的预订        │
    │  通知中心  │  管理后台（审批/资源/用户/权限/审计）│  统计报表     │
    └───────────────────────────┬──────────────────────────────────┘
                                │  fetch + JWT Bearer（/api/**）
    ┌───────────────────────────▼──────────────────────────────────┐
    │                        FastAPI 应用层                          │
    │  路由 routers/   认证依赖 deps.py   业务异常 errors.py          │
    │  审计 audit.py   配置 config.py     静态资源 StaticFiles("/")   │
    ├──────────────────────────────────────────────────────────────┤
    │                        服务层 services/                        │
    │  availability 时段/冲突    bookings 预订生命周期                 │
    │  notifications 模板与投递  reminders 后台提醒    stats 统计聚合   │
    ├──────────────────────────────────────────────────────────────┤
    │               数据访问层 SQLAlchemy 2 ORM（models.py）          │
    └───────────────────────────┬──────────────────────────────────┘
                                │ PyMySQL / sqlite3
                    ┌───────────▼───────────┐   ┌──────────────────┐
                    │   MySQL 8.0（生产）     │   │  var/outbox（发件箱）│
                    │   SQLite（开发/测试）   │   │  邮件 / 短信日志    │
                    └───────────────────────┘   └──────────────────┘

分层约定：

- **路由层**只做参数接收、权限校验、审计记录与响应序列化，不写业务规则；
- **服务层**承载全部业务规则，可被路由、后台任务和测试直接调用（单元测试即针对服务层）；
- **模型层**使用 SQLAlchemy 2.0 声明式映射，同一份模型同时适配 MySQL 与 SQLite；
- 前端为纯静态资源，由 FastAPI 的 StaticFiles 直接托管，前后端同源，无跨域问题。

## 2. 模块职责

| 模块 | 职责 |
| --- | --- |
| backend/app/main.py | 应用工厂、生命周期（建表/播种/启动提醒 worker）、异常处理器、CORS、静态资源挂载 |
| backend/app/config.py | 读取 .env，集中管理数据库、JWT、通知、提醒等配置 |
| backend/app/database.py | 引擎构建与 MySQL→SQLite 回退、会话工厂、get_db 依赖 |
| backend/app/models.py | 10 张表的 ORM 定义与领域常量（状态机取值） |
| backend/app/schemas.py | 请求校验（时间格式、枚举、容量）与响应结构 |
| backend/app/security.py | bcrypt 哈希（截断 72 字节上限）与 JWT 签发/解码 |
| backend/app/permissions.py | 13 个权限码、默认角色矩阵、带缓存的权限查询 |
| backend/app/deps.py | Bearer 解析、当前用户、require_permission 依赖工厂 |
| backend/app/services/availability.py | 时段网格生成、开放时段校验、冲突查询、实时忙闲 |
| backend/app/services/bookings.py | 预订创建/修改/取消/审批/自动完成、序列化 |
| backend/app/services/notifications.py | 通知模板、渠道投递、发件箱、提醒调度 |
| backend/app/services/reminders.py | 后台轮询任务（提醒触发 + 已结束预订归档 + 队列投递） |
| backend/app/services/stats.py | 使用率、高峰时段、趋势、热力图、设备与部门聚合 |
| backend/app/routers/*.py | REST 接口 |

## 3. 关键业务流程

### 3.1 预订创建（含冲突防护）

    前端提交 → require_permission(booking.create)
      → 载入会议室（不存在 404）
      → 容量校验（超容量 422）
      → 开放时段校验（超时段 422 / 超一年 422）
      → 会议室冲突查询（status ∈ {pending, approved}，区间重叠，MySQL 下 FOR UPDATE）
           命中 → 409 + 冲突明细
      → 同一用户冲突查询 → 命中 → 409
      → 判定是否需要审批（会议室 needs_approval 或 角色为 visitor）
      → 写入 bookings + booking_equipment
      → 生成确认通知（站内立即、邮件/短信入队）＋ 待审批时通知全部管理员
      → 生成会前提醒调度记录
      → 返回预订详情（含会议室位置、设备列表）

### 3.2 通知投递

    业务事件 → queue_notification（每个渠道一行，站内立即 sent，邮件/短信 pending）
             → 请求内/后台 worker 调用 flush_pending
             → 到期（scheduled_at <= now）的记录按渠道投递
                console → 追加写 var/outbox/{email|sms}/YYYYMMDD.log
                smtp    → SMTP_SSL / STARTTLS
                http    → POST JSON 到短信网关
             → 成功置 sent 并记录 provider 详情，失败置 failed 并记录错误

### 3.3 会前提醒

    ReminderWorker（asyncio 任务，默认 30s 一次，实际工作在线程池执行）
      → auto_complete：把已结束的 approved 预订置为 completed
      → 扫描 status ∈ {pending, approved}、start_time - reminder_minutes <= now 且 reminder_sent_at 为空
      → schedule_reminder 生成/刷新提醒通知，标记 reminder_sent_at
      → flush_pending 投递到期通知

### 3.4 权限校验

    请求 → get_current_user（解析 JWT → 载入用户 → 校验 is_active）
         → require_permission(code)（读取 role_permissions 矩阵，缺失时回退默认矩阵）
         → 通过后进入路由；否则 403，响应体含 code=permission_denied

## 4. 状态机

预订状态：

    pending ──审批通过──▶ approved ──会议结束──▶ completed
       │                     │
       └──审批拒绝──▶ rejected│
       └────取消────▶ cancelled ◀──取消────┘

会议室状态：available（可预订）／maintenance（维护中）／disabled（停用）
设备状态：normal（正常）／maintenance（维护中）／broken（故障）／retired（已报废）
通知状态：pending（待投递）／sent（已投递）／failed（投递失败）／read（用户已读）

## 5. 部署建议

- **单机部署**：uvicorn + systemd/nssm 守护，前端静态资源与 API 同进程，Nginx 反代并开启 HTTPS。
- **多进程部署**：uvicorn --workers N 或 gunicorn -k uvicorn.workers.UvicornWorker；提醒 worker 会在每个进程启动，建议仅在其中一个进程启用（REMINDER_WORKER_ENABLED=false 关闭其余进程，或改造为独立进程运行 backend.app.services.reminders.tick 定时任务）。
- **数据库**：MySQL 8 建议 innodb_buffer_pool_size 合理配置，并对 bookings(status, start_time) 与 bookings(room_id, start_time, end_time) 索引保持可用。
- **安全**：更换 JWT_SECRET；生产关闭 ALLOW_SQLITE_FALLBACK 与 SEED_DEMO_DATA；使用最小权限数据库账号（见 sql/schema.sql 末尾注释）；SMTP/短信凭据通过环境变量注入而非写入仓库。

## 6. 可测试性设计

- 服务层不依赖 HTTP，单元测试直接调用（backend/tests/test_rules.py，45 项，SQLite 临时库）。
- 端到端测试用真实 uvicorn 进程 + 标准库 urllib 调用（scripts/smoke_test.py，79 项断言），不需要 pytest/httpx 等额外依赖。
- 数据库地址、通知 provider、发件箱目录均可通过环境变量覆盖，因此测试与演示互不干扰。
