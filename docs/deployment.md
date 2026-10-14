# 容器化部署与生产调试指南

本项目提供完整的 Docker 部署方案：一个镜像同时承载 FastAPI 后端与静态前端，
配套 MySQL 8.0 与单实例提醒服务。

## 1. 组成

| 服务 | 镜像 | 端口 | 作用 |
| --- | --- | --- | --- |
| app | mrms:1.0.0（本地构建） | 8000:8000 | API + 前端静态资源，uvicorn 单进程 |
| db | mysql:8.0 | 127.0.0.1:3306 | 数据库，首次启动自动执行 sql/schema.sql、sql/seed.sql |
| worker | mrms:1.0.0 | 无 | 单实例提醒服务，每 30s 触发一次 tick |

数据持久化在两个命名卷：mysql-data（数据库）、var-data（发件箱/日志）。

## 2. 文件清单

| 文件 | 说明 |
| --- | --- |
| Dockerfile | 多阶段构建；tzdata 从 mysql 镜像拷贝，不依赖 apt |
| .dockerignore | 排除 .venv、var、docker/（镜像归档 281MB）、.env 等 |
| docker-compose.yml | 三个服务、健康检查、卷、端口 |
| .env.prod | 真实密钥（已 gitignore）；.env.prod.example 为模板 |
| scripts/worker.py | 单实例提醒循环 |
| docker/images/ | 离线部署用的镜像归档（docker save 产物） |

## 3. 首次部署

    # 1) 准备密钥文件
    copy .env.prod.example .env.prod
    #    填入 MYSQL_ROOT_PASSWORD / MYSQL_PASSWORD / JWT_SECRET（生产务必换掉）

    # 2) 构建并启动
    docker compose --env-file .env.prod up -d --build

    # 3) 确认
    docker compose --env-file .env.prod ps
    curl -s http://127.0.0.1:8000/api/health

health 返回中 sqlite_fallback 必须为 false —— 若为 true，说明没连上 MySQL，
服务正在写容器内 SQLite（生产事故，见下文第 6 节）。

生产环境若要干净起步：不要挂 seed.sql，改为启动后调用 POST /api/auth/register，
项目里第一个注册用户自动成为管理员，随后在管理后台配置会议室。

## 4. 本机实测踩到的坑（已修）

1) Debian apt 源在本网络返回 502，镜像构建不能用 apt-get install tzdata。
   解决：多阶段构建，从已拉取的 mysql:8.0 里 COPY /usr/share/zoneinfo，
   并 ln -sf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime。
   验证：容器内 date 输出 CST、python -c datetime.datetime.now() 与北京时间一致。

2) MySQL 不支持 ORDER BY ... NULLS FIRST，原 flush_pending 在 SQLite 下正常、
   在 MySQL 下报 1064，导致 GET /api/notifications 500、提醒永远发不出去。
   解决：去掉 .nullsfirst()（MySQL/SQLite 在 ASC 时都把 NULL 排最前，语义一致），
   并新增回归测试 backend/tests/test_rules.py::PortabilityTests。

3) 初始化脚本被按 latin1 解析，中文双重编码（“栋” 存成 “æ  ‹”）。
   解决：sql/schema.sql 与 sql/seed.sql 顶部加 SET NAMES utf8mb4;
   并新增回归测试；已经初始化过的库需 docker compose down -v 重建数据卷。

4) worker 容器继承镜像的 HTTP 健康检查却不开 8000 端口，状态永远 unhealthy。
   解决：docker-compose.yml 里给 worker 加 healthcheck: disable: true。

5) Docker Hub 域名 DNS 被污染（解析到 Facebook/Dropbox 网段），直连超时。
   解决：Docker Desktop 配置镜像加速（本机已验证可用）：
        https://docker.m.daocloud.io
        https://docker.1ms.run
        https://docker.xuanyuan.me
   ghcr.io 直连也可用，可作为备用来源。

## 5. 日常运维

    # 状态 / 日志
    docker compose --env-file .env.prod ps
    docker compose --env-file .env.prod logs -f --tail=200 app
    docker compose --env-file .env.prod logs --since=15m db
    docker compose --env-file .env.prod logs -f worker

    # 重启 / 停止（保留数据）
    docker compose --env-file .env.prod restart app
    docker compose --env-file .env.prod down

    # 重建（会丢弃数据库！仅用于重置演示环境）
    docker compose --env-file .env.prod down -v

    # 备份数据库
    docker compose --env-file .env.prod exec -T db mysqldump -uroot -p$MYSQL_ROOT_PASSWORD \
        --single-transaction meeting_room > backup_$(date +%F).sql

## 6. 生产调试清单（按顺序）

1. 容器状态：docker compose ps，看的是 STATUS 里的 (healthy) 而不是 Up。
2. 服务健康：curl -s http://127.0.0.1:8000/api/health
   - status=ok、sqlite_fallback=false 是正常；
   - sqlite_fallback=true 立即按事故处理。
3. 应用日志：docker compose logs -f app，异常堆栈会直接打印（已配置 stdout）。
4. 进容器排查：
       docker compose exec app bash
       python -c "from app.services import reminders; print(reminders.tick())"   # 手动跑一轮提醒
       python scripts/init_db.py --no-seed                                     # 补建表
       python scripts/demo.py --base-url http://127.0.0.1:8000                 # 16 步全链路自检
       tail -n 40 var/outbox/email/$(date +%F).log                             # 邮件发件箱
5. 数据库：
       docker compose exec db mysql -uroot -p"$MYSQL_ROOT_PASSWORD" meeting_room \
         -e "SELECT COUNT(*) FROM bookings; SHOW FULL PROCESSLIST;"
6. 时区：docker compose exec app date 必须是 CST；不是就检查 TZ 与 /etc/localtime。
7. 通知：docker compose exec app env | grep -E 'EMAIL|SMS|SMTP'，
   默认 console 只写 var/outbox，要真发需配 SMTP_* 并改 EMAIL_PROVIDER=smtp。
8. 审计：查 audit_logs 表可回溯谁在何时改了预订/会议室/权限。

## 7. 故障速查

| 现象 | 原因 | 处理 |
| --- | --- | --- |
| app 反复重启，日志 Primary database unavailable | db 未就绪或 ALLOW_SQLITE_FALLBACK 误开 | 确认 depends_on 健康检查；生产必须 ALLOW_SQLITE_FALLBACK=false |
| 表不存在 | 数据卷已存在，initdb 脚本不会重跑 | docker compose down -v 重建，或进容器跑 scripts/init_db.py --no-seed |
| 会议时间差 8 小时 | 容器时区是 UTC | 确认 TZ=Asia/Shanghai 且 /etc/localtime 指向上海 |
| 同一条提醒发多次 | uvicorn 开了 N 个 worker，各自启动提醒 | web 设 REMINDER_WORKER_ENABLED=false，提醒交给 worker 服务 |
| 中文乱码 | 初始化脚本未 SET NAMES utf8mb4 | 已修复；旧库需 down -v 重建 |
| 拉镜像超时 | Docker Hub DNS 被污染 | 配镜像加速或改用 ghcr.io |

## 8. 离线部署

在能联网的机器上：

    docker save -o docker/images/python-3.12-slim.tar python:3.12-slim
    docker save -o docker/images/mysql-8.0.tar mysql:8.0
    docker save -o docker/images/mrms-1.0.0.tar mrms:1.0.0

在生产机上：

    docker load -i docker/images/python-3.12-slim.tar
    docker load -i docker/images/mysql-8.0.tar
    docker load -i docker/images/mrms-1.0.0.tar
    docker compose --env-file .env.prod up -d --no-build

注意 --no-build：离线环境必须直接使用已导入的镜像。

## 9. 上线前建议

- 把 CORS_ORIGINS 从 * 收窄到实际域名；Swagger(/docs) 建议由反向代理只对内网放行。
- JWT_SECRET 用 48 字节以上随机串，定期轮换（轮换后旧令牌立即失效）。
- 多副本部署时只保留一个 worker 服务；app 可安全 --scale app=3。
- 建议加外部监控探活 /api/health，并对 sqlite_fallback 字段单独告警。
