-- =============================================================================
-- Meeting Room Management System - MySQL 8.0 schema
-- -----------------------------------------------------------------------------
-- This DDL is the authoritative production schema and mirrors the SQLAlchemy
-- models in backend/app/models.py. All timestamps are naive local datetimes
-- (server time zone, see settings.TIMEZONE).
-- =============================================================================

-- 强制会话字符集：MySQL 初始化时若客户端按 latin1 解析 UTF-8 脚本，
-- 中文会被双重编码（实测 “栋” 会存成 “æ  ‹”）。
SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS meeting_room
    DEFAULT CHARACTER SET utf8mb4
    DEFAULT COLLATE utf8mb4_unicode_ci;

USE meeting_room;

-- -----------------------------------------------------------------------------
-- users: employees, visitors and administrators
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    username        VARCHAR(64)  NOT NULL,
    email           VARCHAR(128) NOT NULL,
    phone           VARCHAR(32)  NULL,
    full_name       VARCHAR(64)  NOT NULL,
    department      VARCHAR(64)  NULL,
    role            VARCHAR(20)  NOT NULL DEFAULT 'employee',
    password_hash   VARCHAR(255) NOT NULL,
    is_active       TINYINT(1)   NOT NULL DEFAULT 1,
    last_login_at   DATETIME     NULL,
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_users_username (username),
    UNIQUE KEY uq_users_email (email),
    KEY ix_users_role (role)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '系统用户（员工/访客/管理员）';

-- -----------------------------------------------------------------------------
-- rooms: meeting room catalogue, location and booking policy
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rooms (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    code            VARCHAR(32)  NOT NULL COMMENT '会议室编号，如 A-301',
    name            VARCHAR(64)  NOT NULL,
    building        VARCHAR(64)  NOT NULL DEFAULT '',
    floor           VARCHAR(16)  NOT NULL DEFAULT '',
    location_desc   VARCHAR(255) NOT NULL DEFAULT '',
    map_x           INT          NOT NULL DEFAULT 50 COMMENT '平面图横坐标百分比 0-100',
    map_y           INT          NOT NULL DEFAULT 50 COMMENT '平面图纵坐标百分比 0-100',
    capacity        INT          NOT NULL DEFAULT 10,
    room_type       VARCHAR(32)  NOT NULL DEFAULT 'medium',
    status          VARCHAR(20)  NOT NULL DEFAULT 'available' COMMENT 'available/maintenance/disabled',
    needs_approval  TINYINT(1)   NOT NULL DEFAULT 0,
    open_time       VARCHAR(5)   NOT NULL DEFAULT '08:00',
    close_time      VARCHAR(5)   NOT NULL DEFAULT '20:00',
    slot_minutes    INT          NOT NULL DEFAULT 30,
    hourly_rate     DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    description     TEXT         NOT NULL,
    photo_urls      JSON         NULL COMMENT '会议室照片地址列表',
    amenities       JSON         NULL COMMENT '特色标签列表',
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_rooms_code (code),
    KEY ix_rooms_name (name),
    KEY ix_rooms_capacity (capacity),
    KEY ix_rooms_status (status)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '会议室信息';

-- -----------------------------------------------------------------------------
-- equipment:设备台账
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS equipment (
    id               INT AUTO_INCREMENT PRIMARY KEY,
    code             VARCHAR(32) NOT NULL,
    name             VARCHAR(64) NOT NULL,
    category         VARCHAR(32) NOT NULL DEFAULT 'other',
    brand            VARCHAR(64) NULL,
    model            VARCHAR(64) NULL,
    status           VARCHAR(20) NOT NULL DEFAULT 'normal' COMMENT 'normal/maintenance/broken/retired',
    purchase_date    DATE NULL,
    last_maintenance DATE NULL,
    next_maintenance DATE NULL,
    note             VARCHAR(255) NOT NULL DEFAULT '',
    created_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_equipment_code (code),
    KEY ix_equipment_name (name),
    KEY ix_equipment_status (status)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '设备设施台账';

-- -----------------------------------------------------------------------------
-- room_equipment: 会议室与设备的多对多关系
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS room_equipment (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    room_id      INT NOT NULL,
    equipment_id INT NOT NULL,
    quantity     INT NOT NULL DEFAULT 1,
    status       VARCHAR(20) NOT NULL DEFAULT 'normal',
    note         VARCHAR(255) NOT NULL DEFAULT '',
    UNIQUE KEY uq_room_equipment (room_id, equipment_id),
    KEY ix_room_equipment_equipment (equipment_id),
    CONSTRAINT fk_room_equipment_room FOREIGN KEY (room_id) REFERENCES rooms (id) ON DELETE CASCADE,
    CONSTRAINT fk_room_equipment_equipment FOREIGN KEY (equipment_id) REFERENCES equipment (id) ON DELETE CASCADE
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '会议室设备配置';

-- -----------------------------------------------------------------------------
-- bookings: 预订记录（冲突检测依据 room_id + start_time + end_time）
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS bookings (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    code              VARCHAR(32) NOT NULL COMMENT '预订编号 BKYYYYMMDD-001',
    room_id           INT NOT NULL,
    user_id           INT NOT NULL,
    title             VARCHAR(128) NOT NULL,
    purpose           VARCHAR(255) NOT NULL DEFAULT '',
    attendees         INT NOT NULL DEFAULT 1,
    start_time        DATETIME NOT NULL,
    end_time          DATETIME NOT NULL,
    status            VARCHAR(20) NOT NULL DEFAULT 'pending' COMMENT 'pending/approved/rejected/cancelled/completed',
    contact_phone     VARCHAR(32) NULL,
    note              VARCHAR(255) NOT NULL DEFAULT '',
    reminder_minutes  INT NOT NULL DEFAULT 15,
    reminder_sent_at  DATETIME NULL,
    remind_channels   JSON NULL COMMENT '提醒渠道 ["inapp","email","sms"]',
    approved_by       INT NULL,
    approved_at       DATETIME NULL,
    decision_note     VARCHAR(255) NOT NULL DEFAULT '',
    cancelled_by      INT NULL,
    cancelled_at      DATETIME NULL,
    cancel_reason     VARCHAR(255) NOT NULL DEFAULT '',
    created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_bookings_code (code),
    KEY ix_bookings_room_time (room_id, start_time, end_time),
    KEY ix_bookings_status_time (status, start_time),
    KEY ix_bookings_user (user_id),
    KEY ix_bookings_start (start_time),
    CONSTRAINT fk_bookings_room FOREIGN KEY (room_id) REFERENCES rooms (id),
    CONSTRAINT fk_bookings_user FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT fk_bookings_approved_by FOREIGN KEY (approved_by) REFERENCES users (id),
    CONSTRAINT fk_bookings_cancelled_by FOREIGN KEY (cancelled_by) REFERENCES users (id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '会议室预订记录';

-- -----------------------------------------------------------------------------
-- booking_equipment: 预订申请的设备需求
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS booking_equipment (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    booking_id   INT NOT NULL,
    equipment_id INT NOT NULL,
    quantity     INT NOT NULL DEFAULT 1,
    UNIQUE KEY uq_booking_equipment (booking_id, equipment_id),
    KEY ix_booking_equipment_equipment (equipment_id),
    CONSTRAINT fk_booking_equipment_booking FOREIGN KEY (booking_id) REFERENCES bookings (id) ON DELETE CASCADE,
    CONSTRAINT fk_booking_equipment_equipment FOREIGN KEY (equipment_id) REFERENCES equipment (id)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '预订设备需求';

-- -----------------------------------------------------------------------------
-- role_permissions: 管理员可配置的角色权限矩阵
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS role_permissions (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    role       VARCHAR(20) NOT NULL,
    permission VARCHAR(64) NOT NULL,
    allowed    TINYINT(1) NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    UNIQUE KEY uq_role_permission (role, permission),
    KEY ix_role_permissions_role (role),
    KEY ix_role_permissions_permission (permission)
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '角色权限配置';

-- -----------------------------------------------------------------------------
-- notifications: 站内通知 + 邮件/短信发件箱 + 会前提醒调度
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS notifications (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    user_id      INT NOT NULL,
    booking_id   INT NULL,
    type         VARCHAR(32) NOT NULL DEFAULT 'system' COMMENT 'booking_created/booking_updated/booking_cancelled/booking_approved/booking_rejected/meeting_reminder/equipment_maintenance/system',
    title        VARCHAR(128) NOT NULL,
    content      TEXT NOT NULL,
    channel      VARCHAR(16) NOT NULL DEFAULT 'inapp' COMMENT 'inapp/email/sms',
    status       VARCHAR(16) NOT NULL DEFAULT 'pending' COMMENT 'pending/sent/failed/read',
    scheduled_at DATETIME NULL COMMENT '提醒触发时间',
    sent_at      DATETIME NULL,
    read_at      DATETIME NULL,
    error        VARCHAR(255) NOT NULL DEFAULT '',
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY ix_notifications_user (user_id),
    KEY ix_notifications_status (status),
    KEY ix_notifications_channel (channel),
    KEY ix_notifications_sched (status, scheduled_at),
    KEY ix_notifications_created (created_at),
    CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users (id),
    CONSTRAINT fk_notifications_booking FOREIGN KEY (booking_id) REFERENCES bookings (id) ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '通知与提醒';

-- -----------------------------------------------------------------------------
-- maintenance_records: 设备维护/维修记录
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS maintenance_records (
    id           INT AUTO_INCREMENT PRIMARY KEY,
    equipment_id INT NOT NULL,
    room_id      INT NULL,
    record_type  VARCHAR(20) NOT NULL DEFAULT 'maintenance',
    description  VARCHAR(255) NOT NULL DEFAULT '',
    cost         DECIMAL(10,2) NOT NULL DEFAULT 0.00,
    performed_by VARCHAR(64) NULL,
    performed_at DATE NOT NULL,
    next_date    DATE NULL,
    status       VARCHAR(16) NOT NULL DEFAULT 'done',
    created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY ix_maintenance_equipment (equipment_id),
    CONSTRAINT fk_maintenance_equipment FOREIGN KEY (equipment_id) REFERENCES equipment (id) ON DELETE CASCADE,
    CONSTRAINT fk_maintenance_room FOREIGN KEY (room_id) REFERENCES rooms (id) ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '设备维护记录';

-- -----------------------------------------------------------------------------
-- audit_logs: 操作审计
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS audit_logs (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    user_id    INT NULL,
    username   VARCHAR(64) NOT NULL DEFAULT '',
    action     VARCHAR(64) NOT NULL,
    entity     VARCHAR(32) NOT NULL DEFAULT '',
    entity_id  VARCHAR(32) NOT NULL DEFAULT '',
    detail     TEXT NOT NULL,
    ip         VARCHAR(64) NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    KEY ix_audit_action (action),
    KEY ix_audit_created (created_at),
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE SET NULL
) ENGINE = InnoDB DEFAULT CHARSET = utf8mb4 COMMENT = '审计日志';

-- -----------------------------------------------------------------------------
-- Optional: least-privilege application account
-- -----------------------------------------------------------------------------
-- CREATE USER IF NOT EXISTS 'mrms_app'@'%' IDENTIFIED BY 'ChangeMe_2026';
-- GRANT SELECT, INSERT, UPDATE, DELETE ON meeting_room.* TO 'mrms_app'@'%';
-- FLUSH PRIVILEGES;
