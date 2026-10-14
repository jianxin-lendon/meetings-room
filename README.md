# 会议室管理系统（Meeting Room Management System）

一套面向企业内部的一体化会议室管理平台：在线预订、实时空闲状态、会议室与设备台账、角色权限控制、使用统计与资源利用率分析、邮件/短信/站内通知与会前提醒。

- 后端：Python 3.12 + FastAPI + SQLAlchemy 2 + PyJWT + bcrypt
- 数据库：**MySQL 8.0**（PyMySQL 驱动），开发/测试可自动回退 SQLite
- 前端：原生 HTML5 + CSS3 + JavaScript（无框架、无构建、无外网 CDN 依赖）
- 运行环境：项目内 .venv 虚拟环境（python scripts/setup_venv.py 创建），不污染系统 Python
- 接口文档：启动后访问 /docs（Swagger UI）与 /redoc

---

## 1. 功能总览与需求对照

| 需求 | 实现要点 | 主要实现位置 |
| --- | --- | --- |
| 1.1 在线预订（日期/时间/规格/设备） | 预订表单支持日期、起止时间、参会人数、会议室类型、设备需求、提醒与通知渠道；可先按「时间+人数+设备」查询空闲会议室再预订 | frontend/booking.html、frontend/assets/js/booking.js、backend/app/routers/bookings.py |
| 1.2 实时预订状态、避免冲突与重复预订 | 时间段重叠检测（existing.start < new.end AND existing.end > new.start）+ 同一用户重复预订检测 + MySQL 行级锁；会议室列表/详情展示「空闲/使用中」与下一场会议；时段网格按 30 分钟粒度可视化 | backend/app/services/availability.py、bookings.py、frontend/rooms.html、room.html |
| 1.3 预订确认与提醒 | 预订成功后写入站内通知并发邮件/短信（可插拔 provider）；支持会前 5/10/15/30/60 分钟或 1 天提醒；后台 worker 按分钟级轮询触发 | backend/app/services/notifications.py、reminders.py、notifications 路由 |
| 2.1 会议室列表与详情 | 列表支持关键字/楼宇/类型/容量/设备/状态筛选，卡片显示实时状态；详情包含容量、位置、开放时段、设备清单、楼栋平面图定位、照片 | frontend/rooms.html、room.html、backend/app/routers/rooms.py |
| 2.2 设备管理 | 设备台账（编号/类别/品牌型号/状态/采购与维护日期）、会议室设备配置、维护与维修记录，逾期维护提醒 | backend/app/routers/rooms.py、frontend/assets/js/admin.js |
| 3.1 用户身份认证 | 用户名+密码（bcrypt 加盐哈希）登录，JWT Bearer 令牌，管理员/员工/访客三类角色，访客预订强制审批 | backend/app/security.py、deps.py、routers/auth.py |
| 3.2 权限设置 | 13 项权限码 + 角色权限矩阵持久化在 role_permissions 表，管理员可在界面勾选保存，实时生效 | backend/app/permissions.py、routers/auth.py、frontend/admin.html |
| 4.1 预订统计 | 预订场次、取消/拒绝数、占用时长、使用率、高峰时段（0-23 时分布）、最忙时段、星期×时段热力图、使用趋势（按日/周/月） | backend/app/services/stats.py、frontend/stats.html |
| 4.2 资源利用率分析 | 每间会议室使用率 = 占用时长 / 开放时长、座位利用率、平均参会人数、部门使用排名，用于优化会议室配置与布局 | backend/app/services/stats.py |
| 5.1 预订变更通知 | 修改/取消预订时自动通知预订人，并同步通知全部管理员；审批通过/拒绝通知申请人 | backend/app/services/notifications.py |
| 5.2 会议开始提醒 | 会前提醒包含会议主题、会议室名称与位置、起止时间、预订号、参会人数、所需设备 | backend/app/services/reminders.py、notifications.py |

### 界面一览

| 页面 | 文件 | 说明 |
| --- | --- | --- |
| 登录/注册 | frontend/login.html | 账号登录、自助注册（首个注册用户自动成为管理员）、演示账号一键填充 |
| 首页概览 | frontend/index.html | KPI、会议室实时状态、空闲快查、今日日程、我的近期预订 |
| 会议室列表 | frontend/rooms.html | 多条件筛选 + 实时状态卡片 |
| 会议室详情 | frontend/room.html | 详情、平面图、时段网格选时段直接预订、设备清单、近期预订 |
| 在线预订 | frontend/booking.html | 预订表单 + 时段占用预览 + 冲突即时反馈 |
| 我的预订 | frontend/my-bookings.html | 列表、详情、修改、取消（含取消原因） |
| 通知中心 | frontend/notifications.html | 站内通知、一键已读、测试通知 |
| 管理后台 | frontend/admin.html | 预订审批、会议室、设备、用户、角色权限、审计日志 |
| 统计与分析 | frontend/stats.html | 使用率、高峰时段、趋势、热力图、状态分布、设备与部门分析 |

---

## 2. 目录结构

    .
    ├── backend/
    │   ├── app/
    │   │   ├── main.py            # FastAPI 应用、异常处理、静态资源挂载、启动引导
    │   │   ├── config.py          # 基于 .env 的配置（pydantic-settings）
    │   │   ├── database.py        # MySQL 优先、SQLite 回退的引擎与会话管理
    │   │   ├── models.py          # ORM 模型（10 张表）
    │   │   ├── schemas.py         # Pydantic 请求/响应模型
    │   │   ├── security.py        # bcrypt 口令哈希 + JWT 签发/校验
    │   │   ├── permissions.py     # 权限码目录与角色矩阵
    │   │   ├── deps.py            # 认证/鉴权依赖
    │   │   ├── audit.py           # 审计日志写入
    │   │   ├── errors.py          # 业务异常 → HTTP 状态码映射
    │   │   ├── seed_data.py       # 演示数据（8 会议室 / 8 设备 / 6 用户 / 约 125 条预订）
    │   │   ├── routers/           # auth / rooms / bookings / notifications / stats
    │   │   └── services/          # availability / bookings / notifications / reminders / stats
    │   └── tests/test_rules.py    # 49 个业务规则单元测试
    ├── frontend/                  # 9 个页面 + 12 个脚本 + 1 个样式表（约 3.1k 行）
    ├── sql/
    │   ├── schema.sql             # MySQL 8 建库建表 DDL（权威结构定义）
    │   └── seed.sql               # MySQL 初始化演示数据（含 bcrypt 口令哈希）
    ├── scripts/
    │   ├── setup_venv.py          # 创建/修复 .venv 虚拟环境（离线可用，不污染全局）
    │   ├── init_db.py             # 建表 + 演示数据（支持 MySQL / SQLite）
    │   ├── run_dev.ps1            # 一键启动开发服务器（自动优先使用 .venv）
    │   ├── smoke_test.py          # 端到端 HTTP 冒烟测试（83 项断言）
    │   ├── demo.py                # 实机演示脚本（分 16 步跑通全部功能）
    │   └── check_frontend.py      # 前端静态资源与结构检查
    ├── docker/
    │   └── images/                # 离线部署用的镜像归档（docker save 产物）
    ├── Dockerfile                 # 多阶段构建；tzdata 取自 mysql 镜像，无需 apt
    ├── docker-compose.yml         # app + db + worker 三个服务
    └── docs/
        ├── architecture.md        # 架构、模块、关键流程、部署拓扑
        ├── database.md            # 数据模型、表结构与索引说明
        ├── api.md                 # REST 接口清单
        ├── deployment.md          # 容器化部署与生产调试指南
        └── user-manual.md         # 分角色操作手册

---

## 3. 快速开始

### 3.1 环境要求

| 组件 | 版本 | 说明 |
| --- | --- | --- |
| Python | 3.10+（实测 3.12.10） | 运行时 |
| MySQL | 8.0+ | 生产数据库；未安装时自动回退 SQLite 便于演示 |
| 浏览器 | 现代浏览器 | 前端为原生 HTML/CSS/JS |

### 3.2 创建虚拟环境并安装依赖（推荐，不污染全局 Python）

    python scripts/setup_venv.py

脚本会完成 4 件事：创建 .venv → 在其中准备好 pip → 安装 requirements.txt → 校验依赖可导入。所有依赖都装在项目内的 .venv 中，系统 Python 不会被改动。

依赖清单：fastapi、uvicorn、SQLAlchemy、PyMySQL、pydantic、pydantic-settings、PyJWT、bcrypt。

其他用法：

    python scripts/setup_venv.py --force              # 删除并重建 .venv
    python scripts/setup_venv.py --isolated           # 完全隔离（不使用系统 site-packages）
    python scripts/setup_venv.py --skip-install       # 只建环境，不访问包索引

两种环境形态（脚本会自动判断，并在结束时明确告知当前处于哪种）：

| 形态 | 适用场景 | 说明 |
| --- | --- | --- |
| 完全隔离 | 能访问 PyPI 或内网镜像 | 依赖全部装在 .venv 内，与系统 Python 完全无关 |
| 复用系统包 | 离线 / 受限网络 | .venv 拥有独立解释器与 pip，依赖暂时从系统已安装的包导入；**不会安装任何东西到系统 Python**，联网后执行 .venv/Scripts/python.exe -m pip install -r requirements.txt 即可转为完全隔离 |

手工等价命令：

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirements.txt

### 3.3 初始化 MySQL 数据库（推荐）

    mysql -u root -p < sql/schema.sql
    mysql -u root -p < sql/seed.sql

或使用脚本（同时支持 MySQL 与 SQLite）：

    python scripts/init_db.py --url "mysql+pymysql://root:你的密码@127.0.0.1:3306/meeting_room?charset=utf8mb4"
    python scripts/init_db.py --url "..." --reset      # 重建
    python scripts/init_db.py --url "..." --no-seed    # 仅建表

### 3.4 配置 .env

    copy .env.example .env

关键配置项：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| DATABASE_URL | mysql+pymysql://root:root@127.0.0.1:3306/meeting_room | 数据库连接串 |
| ALLOW_SQLITE_FALLBACK | true | MySQL 不可用时回退到 SQLite 文件，生产请设为 false |
| JWT_SECRET | change-me-in-production | JWT 签名密钥，**生产必须修改** |
| ACCESS_TOKEN_EXPIRE_MINUTES | 720 | 令牌有效期 |
| AUTO_CREATE_TABLES / SEED_DEMO_DATA | true | 启动时自动建表 / 灌入演示数据 |
| REMINDER_WORKER_ENABLED / REMINDER_POLL_SECONDS | true / 30 | 会前提醒后台任务 |
| EMAIL_PROVIDER | console | console 写文件；smtp 走真实邮件服务器 |
| SMS_PROVIDER | console | console 写文件；http 调用短信网关 |
| OUTBOX_DIR | var/outbox | 未配置真实通道时的发件箱目录 |

### 3.5 启动

    .\scripts\run_dev.ps1                 # http://127.0.0.1:8000 （自动优先使用 .venv）
    .\scripts\run_dev.ps1 -Port 8080 -Reload

手工等价命令（显式使用虚拟环境）：

    set PYTHONPATH=backend
    .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

访问入口：

- Web 界面：http://127.0.0.1:8000/
- Swagger 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/api/health

### 3.6 Docker 部署（生产推荐）

    copy .env.prod.example .env.prod          # 填入 MySQL 口令与 JWT_SECRET
    docker compose --env-file .env.prod up -d --build
    curl -s http://127.0.0.1:8000/api/health  # sqlite_fallback 必须为 false

三个容器：app（8000，API + 前端）、db（MySQL 8.0）、worker（单实例提醒服务）。
首次启动自动执行 sql/schema.sql 与 sql/seed.sql；离线部署用 docker/images/ 中的镜像归档。
完整步骤、生产调试清单与故障速查见 docs/deployment.md。

### 3.7 一键实机演示

打开两个终端（都在项目根目录）：

    # 终端 1：启动服务（自动使用 .venv）
    .\scripts\run_dev.ps1

    # 终端 2：跑完整演示
    .\.venv\Scripts\python.exe scripts\demo.py

demo.py 会分 16 步依次演示：健康检查 → 三角色认证 → 会议室目录与实时状态 → 时段可用性与空闲查询 → 在线预订 → 冲突检测（重复/重叠/相邻/超时段）→ 审批流程（需审批会议室与访客）→ 修改与取消 → 通知中心与邮件发件箱 → 会前提醒（真实调用后台任务）→ 权限控制（动态开关并立即生效）→ 资源与用户管理 → 统计与分析 → 审计日志 → 前端页面可达性 → 清理演示数据，并逐项打印 OK/FAIL 与真实数据。

可选参数：`--base-url http://127.0.0.1:8000`、`--keep`（保留演示产生的预订）。

### 3.8 演示账号

| 用户名 | 密码 | 角色 | 说明 |
| --- | --- | --- | --- |
| admin | admin123 | 管理员 | 全部权限 |
| manager | manager123 | 管理员 | 第二管理员，用于审批演示 |
| zhangsan | user123 | 员工 | 可预订、修改/取消本人预订 |
| lisi | user123 | 员工 | 产品部 |
| wangwu | user123 | 员工 | 市场部 |
| visitor | visitor123 | 访客 | 预订一律需要管理员审批 |

> sql/seed.sql 只初始化 4 个账号（admin、manager、zhangsan、visitor），完整演示数据请执行 python scripts/init_db.py。

---

## 4. 角色与权限

权限码共 13 项，默认矩阵如下（管理员可在「管理后台 → 角色权限」中调整并即时生效）：

| 权限码 | 管理员 | 员工 | 访客 |
| --- | --- | --- | --- |
| room.view 查看会议室 | ✅ | ✅ | ✅ |
| room.manage 管理会议室 | ✅ | — | — |
| equipment.manage 管理设备与维护记录 | ✅ | — | — |
| booking.create 创建预订 | ✅ | ✅ | ✅（需审批） |
| booking.update.own 修改本人预订 | ✅ | ✅ | — |
| booking.cancel.own 取消本人预订 | ✅ | ✅ | ✅ |
| booking.cancel.any 取消任意预订 | ✅ | — | — |
| booking.approve 审批预订 | ✅ | — | — |
| stats.view 查看统计报表 | ✅ | — | — |
| user.manage 管理用户 | ✅ | — | — |
| role.manage 配置角色权限 | ✅ | — | — |
| audit.view 查看审计日志 | ✅ | — | — |
| notification.manage 管理通知与发件箱 | ✅ | — | — |

---

## 5. 关键业务规则

1. **冲突检测**：同一会议室、状态属于「待审批/已确认」的预订，若满足 existing.start < new.end 且 existing.end > new.start 即判定冲突，返回 HTTP 409 并附带冲突明细；MySQL 下对冲突行加 FOR UPDATE 行锁，避免并发重复预订。
2. **相邻可用**：前一会议 10:00 结束、后一会议 10:00 开始不算冲突（半开区间）。
3. **同一用户防重**：同一账号在同一时段已有其它会议室预订时拒绝新建。
4. **开放时段**：预订必须落在会议室的 open_time - close_time 之内，最多提前一年、单次最长 12 小时。
5. **审批规则**：会议室标记 needs_approval，或预订人为访客角色时，预订进入「待审批」；管理员审批前不占用冲突判定中的有效资源（待审批同样占用，防止重复预订）。
6. **容量校验**：参会人数不能超过会议室容量。
7. **设备校验**：故障/维护中/已报废设备不能被预订引用。
8. **提醒**：后台 worker 每 30 秒扫描一次，命中 start_time - reminder_minutes <= now 且未发送的预订，生成提醒通知并投递。
9. **自动完成**：会议结束后预订状态自动流转为「已完成」。
10. **审计**：注册、登录、预订创建/修改/取消/审批、会议室与设备的增删改、权限调整均写入 audit_logs。

---

## 6. 通知与提醒

| 渠道 | provider=console（默认） | provider=smtp / http |
| --- | --- | --- |
| 邮件 | 写入 var/outbox/email/YYYYMMDD.log，可直接查看渲染后的邮件内容 | SMTP_SSL/SMTP 发送，支持登录认证 |
| 短信 | 写入 var/outbox/sms/YYYYMMDD.log | POST JSON 到短信网关，携带 Bearer Token |
| 站内 | 立即进入 notifications 表，顶栏铃铛显示未读数 | 同左 |

触发的通知类型：booking_created（预订确认）、booking_updated（变更）、booking_cancelled（取消）、booking_approved / booking_rejected（审批结果）、meeting_reminder（会前提醒）、equipment_maintenance（设备维护）、system（管理员相关通知）。

---

## 7. 测试与验证结果

    # 业务规则单元测试（SQLite 临时库，49 项）
    .\.venv\Scripts\python.exe -m unittest discover -s backend/tests -t .

    # 端到端冒烟测试（真实启动 uvicorn + HTTP 调用，83 项断言）
    .\.venv\Scripts\python.exe scripts/smoke_test.py

    # 前端资源与结构检查
    .\.venv\Scripts\python.exe scripts/check_frontend.py

最近一次本地执行结果：

| 测试 | 结果 |
| --- | --- |
| 单元测试 backend/tests/test_rules.py | 49 项通过（Ran 49 tests — OK） |
| 端到端冒烟 scripts/smoke_test.py | 83 项通过（PASSED: 83 FAILED: 0） |
| 前端资源检查 scripts/check_frontend.py | 9 个页面、12 个脚本引用全部解析，无缺失 |
| 前端脚本语法检查 | node --check 全部 12 个脚本通过 |
| 演示数据库初始化 | 6 用户 / 8 会议室 / 8 设备 / 125 条预订 / 20 条权限记录 |

冒烟测试覆盖：健康检查与配置、登录与令牌校验、房间目录与设备、时段可用性与冲突（重复/重叠/相邻/超时）、审批流与访客限制、修改与取消、通知队列与邮件发件箱、权限矩阵修改与实时生效、会议室与设备增删改、统计接口、静态页面服务。

---

## 8. 常见问题

**Q：会不会污染全局 Python 环境？**
不会。所有依赖安装在项目内的 .venv（用 python scripts/setup_venv.py 创建），启动脚本 .\scripts\run_dev.ps1 会自动优先使用 .venv 的解释器；.venv 与本地运行数据目录 var/ 均已写入 .gitignore。

**Q：离线环境下 setup_venv.py 装不上依赖怎么办？**
脚本会自动回退到「复用系统包」形态：.venv 有自己的解释器和 pip，依赖从系统已安装包导入，不会向系统 Python 写入任何东西。联网后执行 .\.venv\Scripts\python.exe -m pip install -r requirements.txt 即可转为完全隔离（或 python scripts/setup_venv.py --force --isolated 重建）。

**Q：没有 MySQL 能跑起来吗？**
可以。当 DATABASE_URL 指向的 MySQL 不可达且 ALLOW_SQLITE_FALLBACK=true 时，应用会自动回退到 var/meeting_room_dev.db（SQLite），并打印告警日志。生产环境请关闭该选项。

**Q：接口返回 401 / 403 的区别？**
401 表示未登录或令牌失效（前端会自动跳转登录页）；403 表示已登录但角色缺少对应权限码。

**Q：邮件/短信没有真正发出？**
默认 provider 为 console，内容写入 var/outbox 目录。配置 SMTP_HOST、EMAIL_PROVIDER=smtp 或 SMS_HTTP_ENDPOINT、SMS_PROVIDER=http 后即走真实通道。

**Q：忘记管理员密码？**
执行 python scripts/init_db.py 重新灌入演示数据，或直接调用 POST /api/users/{id}/reset-password?new_password=新密码（需管理员令牌）；也可用 sql/seed.sql 重新初始化。

**Q：如何修改时间粒度？**
会议室级配置 slot_minutes（15-120 分钟），在管理后台编辑会议室即可，时段网格会自动按新粒度渲染。

---

## 9. 关于技术选型的说明

需求要求后端使用 Java / C / Python 等主流语言之一。本项目选用 **Python + FastAPI**，原因是：

- 与 MySQL 8 生态结合成熟（SQLAlchemy 2 + PyMySQL），一次编写即可同时运行在 MySQL 与 SQLite 上，便于交付即演示；
- 依赖极少（8 个纯 Python 包），无需 Maven/Gradle 或编译工具链，部署只需 Python 运行时；
- 业务主要集中在**时间区间冲突检测、权限矩阵、通知调度、统计聚合**四类逻辑，Python 表达力最直接。

若后续必须切换为 Java（Spring Boot）或 C（CGI/嵌入服务），只需保持 HTTP 接口契约与 sql/schema.sql 不变：前端与数据库脚本可原样复用，业务规则可参照 docs/architecture.md 的流程说明逐条迁移。
