# 数据库设计说明

权威 DDL 位于 sql/schema.sql（MySQL 8.0），演示数据位于 sql/seed.sql。ORM 模型位于 backend/app/models.py，二者字段一一对应。

## 1. 实体关系

    users ──1:N── bookings ──N:M── equipment      （通过 booking_equipment，记录本次预订的设备需求）
    rooms ──1:N── bookings
    rooms ──N:M── equipment                        （通过 room_equipment，记录会议室常驻设备配置）
    equipment ──1:N── maintenance_records
    users ──1:N── notifications ──N:1── bookings
    users ──1:N── audit_logs
    role_permissions                               （角色 × 权限码 的配置矩阵，独立字典表）

## 2. 表结构

### 2.1 users 系统用户

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK | 自增主键 |
| username | VARCHAR(64) UNIQUE | 登录名 |
| email | VARCHAR(128) UNIQUE | 邮箱（邮件通知目标） |
| phone | VARCHAR(32) | 手机号（短信通知目标） |
| full_name | VARCHAR(64) | 姓名 |
| department | VARCHAR(64) | 部门（用于部门使用统计） |
| role | VARCHAR(20) INDEX | admin / employee / visitor |
| password_hash | VARCHAR(255) | bcrypt 哈希（cost 12） |
| is_active | TINYINT(1) | 是否启用 |
| last_login_at | DATETIME | 最近登录时间 |
| created_at / updated_at | DATETIME | 时间戳 |

### 2.2 rooms 会议室

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK | 主键 |
| code | VARCHAR(32) UNIQUE | 编号，如 A-301 |
| name | VARCHAR(64) INDEX | 名称 |
| building / floor | VARCHAR(64/16) | 楼宇 / 楼层 |
| location_desc | VARCHAR(255) | 位置描述 |
| map_x / map_y | INT | 楼栋平面图坐标（百分比 0-100） |
| capacity | INT INDEX | 容纳人数 |
| room_type | VARCHAR(32) | small/medium/large/training/hall/booth/board |
| status | VARCHAR(20) INDEX | available / maintenance / disabled |
| needs_approval | TINYINT(1) | 预订是否需要管理员审批 |
| open_time / close_time | VARCHAR(5) | 开放时段，如 08:00 / 20:00 |
| slot_minutes | INT | 时段粒度（15-120 分钟） |
| hourly_rate | DECIMAL(10,2) | 单价（元/小时） |
| description | TEXT | 描述 |
| photo_urls | JSON | 照片地址数组 |
| amenities | JSON | 特色标签数组 |

### 2.3 equipment 设备台账 / room_equipment 会议室设备配置

equipment：id、code(UNIQUE)、name、category、brand、model、status(normal/maintenance/broken/retired)、purchase_date、last_maintenance、next_maintenance、note、时间戳。

room_equipment：id、room_id(FK CASCADE)、equipment_id(FK CASCADE)、quantity、status、note，唯一键 (room_id, equipment_id)。

### 2.4 bookings 预订（核心表）

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| id | INT PK | 主键 |
| code | VARCHAR(32) UNIQUE | 预订编号，格式 BKYYYYMMDD-NNN |
| room_id | INT FK | 会议室 |
| user_id | INT FK INDEX | 预订人 |
| title / purpose | VARCHAR | 会议主题 / 用途 |
| attendees | INT | 参会人数 |
| start_time / end_time | DATETIME INDEX | 起止时间（本地时间，半开区间语义） |
| status | VARCHAR(20) INDEX | pending/approved/rejected/cancelled/completed |
| contact_phone | VARCHAR(32) | 联系电话 |
| note | VARCHAR(255) | 备注 |
| reminder_minutes | INT | 会前提醒分钟数（0=不提醒） |
| reminder_sent_at | DATETIME | 提醒已发送时间（幂等标记） |
| remind_channels | JSON | 通知渠道 ["inapp","email","sms"] |
| approved_by / approved_at / decision_note | — | 审批信息 |
| cancelled_by / cancelled_at / cancel_reason | — | 取消信息 |
| created_at / updated_at | DATETIME | 时间戳 |

索引设计要点：

- ix_bookings_room_time (room_id, start_time, end_time)：冲突检测与日历视图的主查询路径；
- ix_bookings_status_time (status, start_time)：待审批列表、高峰时段与统计；
- ix_bookings_user (user_id)：我的预订；
- ix_bookings_start (start_time)：时间范围统计。

### 2.5 booking_equipment 预订设备需求

id、booking_id(FK CASCADE)、equipment_id(FK)、quantity，唯一键 (booking_id, equipment_id)。用于「设备使用统计」中统计被预订引用的次数。

### 2.6 role_permissions 角色权限

id、role、permission、allowed、时间戳，唯一键 (role, permission)。管理员在界面上的勾选结果保存在此表；表中无记录时使用代码内置的默认矩阵（backend/app/permissions.py）。

### 2.7 notifications 通知与提醒

id、user_id(FK)、booking_id(FK SET NULL)、type、title、content、channel(inapp/email/sms)、status(pending/sent/failed/read)、scheduled_at（提醒触发时间）、sent_at、read_at、error、created_at。

索引 ix_notifications_sched (status, scheduled_at) 支撑「到期投递」扫描，ix_notifications_channel 支撑发件箱查询。

### 2.8 maintenance_records 维护记录

id、equipment_id(FK CASCADE)、room_id(FK SET NULL)、record_type(maintenance/repair/inspection)、description、cost、performed_by、performed_at、next_date、status、created_at。

### 2.9 audit_logs 审计日志

id、user_id(FK SET NULL)、username、action、entity、entity_id、detail、ip、created_at。记录注册、登录、预订创建/修改/取消/审批、会议室与设备增删改、权限变更等。

## 3. 关键 SQL

冲突检测（判定条件，等价于 ORM 中的 find_room_conflicts）：

    SELECT * FROM bookings
     WHERE room_id = :room_id
       AND status IN ('pending', 'approved')
       AND start_time < :new_end
       AND end_time   > :new_start
     ORDER BY start_time
     FOR UPDATE;              -- MySQL：阻止并发重复预订

当日时段占用（用于渲染时段网格）：

    SELECT * FROM bookings
     WHERE room_id = :room_id
       AND status IN ('pending', 'approved')
       AND start_time < :day_end
       AND end_time   > :day_start
     ORDER BY start_time;

会议室使用率（时间为 Python 侧聚合，保证 MySQL/SQLite 行为一致）：

    使用率 = Σ(有效预订时长) / (每日开放时长 × 统计天数)
    有效预订 = status ∈ {pending, approved, completed}

## 4. 数据初始化

MySQL：

    mysql -u root -p < sql/schema.sql
    mysql -u root -p < sql/seed.sql

脚本方式（MySQL 或 SQLite 均可）：

    python scripts/init_db.py --url "mysql+pymysql://root:pwd@127.0.0.1:3306/meeting_room?charset=utf8mb4"
    python scripts/init_db.py --url "sqlite:///./var/dev.db"

sql/seed.sql 中的账号口令均为 bcrypt 哈希，对应明文：admin/admin123、manager/manager123、zhangsan/user123、visitor/visitor123。

## 5. 备份与维护

    # 逻辑备份
    mysqldump -u root -p --single-transaction --routines meeting_room > backup_$(date +%F).sql
    # 清理 90 天前的审计日志与已投递通知（示例）
    DELETE FROM audit_logs WHERE created_at < DATE_SUB(NOW(), INTERVAL 90 DAY);
    DELETE FROM notifications WHERE status IN ('sent','read') AND created_at < DATE_SUB(NOW(), INTERVAL 90 DAY);

统计类查询按天/周聚合在应用侧完成，若要支撑更大数据量，建议将 backend/app/services/stats.py 的聚合下沉为 SQL 并建立按日汇总表。
