-- =============================================================================
-- Meeting Room Management System - demo seed data (MySQL 8.0)
-- -----------------------------------------------------------------------------
-- Demo accounts (password hash = bcrypt cost 12):
--   admin    / admin123    (管理员)
--   manager  / manager123  (管理员)
--   zhangsan / user123     (员工)
--   lisi     / user123     (员工)  -- 完整演示数据请运行 scripts/init_db.py
--   visitor  / visitor123  (访客)
-- Run after sql/schema.sql. Safe to re-run: every insert is guarded.
-- =============================================================================

SET NAMES utf8mb4;   -- 防止中文被按 latin1 双重编码

USE meeting_room;

INSERT INTO users (username, email, phone, full_name, department, role, password_hash)
SELECT 'admin', 'admin@example.com', '13800000000', '系统管理员', '信息中心', 'admin', '$2b$12$goxMcgZqaZ1aUE2Tkoxx0.94bF1KbK8w6IldBcNuQqKamk28FYUyK'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = 'admin');

INSERT INTO users (username, email, phone, full_name, department, role, password_hash)
SELECT 'manager', 'manager@example.com', '13800000001', '王经理', '研发中心', 'admin', '$2b$12$Wh1xLQG3O2wjo5WIHzbR5.Ke3SI8TcNe2TnpQ/AtRNIALCk1yqDLG'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = 'manager');

INSERT INTO users (username, email, phone, full_name, department, role, password_hash)
SELECT 'zhangsan', 'zhangsan@example.com', '13900000002', '张三', '研发中心', 'employee', '$2b$12$B34Dj5Ne06oKkWOvb7VJa.iZjlfBi0W09Y0S9mpEDxRjNJJO1OyEa'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = 'zhangsan');

INSERT INTO users (username, email, phone, full_name, department, role, password_hash)
SELECT 'visitor', 'visitor@example.com', '13700000005', '访客-赵先生', '外部访客', 'visitor', '$2b$12$sIDuIugxEx7R4k.T68NR7OwlCP0tiSORDRPocgjIFHYt/TyXkGvn.'
WHERE NOT EXISTS (SELECT 1 FROM users WHERE username = 'visitor');

-- ---------------------------------------------------------------------------
-- equipment
-- ---------------------------------------------------------------------------
INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-001', '投影仪', 'display', 'Epson', 'CB-L200F', 'normal', DATE_ADD(CURDATE(), INTERVAL 30 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-001');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-002', '4K显示器', 'display', 'Samsung', 'QB65R', 'normal', DATE_ADD(CURDATE(), INTERVAL 45 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-002');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-003', '视频会议终端', 'conference', 'Yealink', 'MeetingBar A30', 'normal', DATE_ADD(CURDATE(), INTERVAL 60 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-003');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-004', '音响系统', 'audio', 'Bose', 'EdgeMax', 'normal', DATE_ADD(CURDATE(), INTERVAL 75 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-004');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-005', '无线麦克风', 'audio', 'Shure', 'MXW1', 'normal', DATE_ADD(CURDATE(), INTERVAL 30 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-005');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-006', '白板', 'board', 'Fellowes', 'WB-120', 'normal', DATE_ADD(CURDATE(), INTERVAL 90 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-006');

INSERT INTO equipment (code, name, category, brand, model, status, next_maintenance)
SELECT 'EQ-007', '电话会议设备', 'conference', 'Poly', 'Sync 40', 'normal', DATE_ADD(CURDATE(), INTERVAL 120 DAY)
WHERE NOT EXISTS (SELECT 1 FROM equipment WHERE code = 'EQ-007');

-- ---------------------------------------------------------------------------
-- rooms
-- ---------------------------------------------------------------------------
INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'A-101', 'A栋101 小型洽谈室', 'A栋', '1F', '东侧走廊尽头', 18, 30, 6, 'small', 'available', 0, '08:00', '20:00', 30, 30.00,
       '适合小组讨论与面试，配白板与 55 寸投屏。', JSON_ARRAY(), JSON_ARRAY('自然采光', '可开窗', '静音')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'A-101');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'A-201', 'A栋201 中型会议室', 'A栋', '2F', '电梯厅正对面', 35, 45, 12, 'medium', 'available', 0, '08:00', '20:00', 30, 60.00,
       '标准 12 人会议室，支持视频会议。', JSON_ARRAY(), JSON_ARRAY('视频会议', '空调独立控制')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'A-201');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'A-301', 'A栋301 大型会议室', 'A栋', '3F', '西侧会议室区', 52, 60, 30, 'large', 'available', 1, '08:00', '20:00', 30, 120.00,
       '30 人大型会议室，适合跨部门评审与客户接待。', JSON_ARRAY(), JSON_ARRAY('视频会议', '双投影', '茶水服务')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'A-301');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'B-102', 'B栋102 培训室', 'B栋', '1F', '大厅左侧', 70, 25, 40, 'training', 'available', 1, '08:30', '20:00', 60, 100.00,
       '阶梯式培训室，支持分组研讨。', JSON_ARRAY(), JSON_ARRAY('阶梯座位', '录播')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'B-102');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'B-201', 'B栋201 多功能厅', 'B栋', '2F', '中庭上方', 80, 40, 80, 'hall', 'available', 1, '08:00', '21:00', 60, 260.00,
       '多功能厅，适合全员大会与对外活动。', JSON_ARRAY(), JSON_ARRAY('舞台', '灯光控制', '录播', '茶水服务')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'B-201');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'C-105', 'C栋105 电话间', 'C栋', '1F', '工位区入口', 25, 75, 2, 'booth', 'available', 0, '08:00', '20:00', 15, 0.00,
       '隔音电话间，适合一对一通话与远程面试。', JSON_ARRAY(), JSON_ARRAY('隔音', '单人工位')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'C-105');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'C-203', 'C栋203 头脑风暴室', 'C栋', '2F', '茶水间旁', 45, 82, 8, 'small', 'available', 0, '08:00', '20:00', 30, 40.00,
       '可书写墙面，适合创意工作坊。', JSON_ARRAY(), JSON_ARRAY('可书写墙面', '移动家具')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'C-203');

INSERT INTO rooms (code, name, building, floor, location_desc, map_x, map_y, capacity, room_type, status, needs_approval, open_time, close_time, slot_minutes, hourly_rate, description, photo_urls, amenities)
SELECT 'D-401', 'D栋401 董事会议室', 'D栋', '4F', '高层办公区', 65, 18, 16, 'board', 'available', 1, '08:00', '20:00', 30, 200.00,
       '高管会议室，需管理员审批后使用。', JSON_ARRAY(), JSON_ARRAY('真皮座椅', '保密会议', '茶水服务')
WHERE NOT EXISTS (SELECT 1 FROM rooms WHERE code = 'D-401');

-- ---------------------------------------------------------------------------
-- room <-> equipment
-- ---------------------------------------------------------------------------
INSERT IGNORE INTO room_equipment (room_id, equipment_id, quantity)
SELECT r.id, e.id, 1 FROM rooms r JOIN equipment e ON e.code IN ('EQ-001', 'EQ-006')
WHERE r.code = 'A-101';

INSERT IGNORE INTO room_equipment (room_id, equipment_id, quantity)
SELECT r.id, e.id, 1 FROM rooms r JOIN equipment e ON e.code IN ('EQ-001', 'EQ-003', 'EQ-004', 'EQ-006')
WHERE r.code = 'A-201';

INSERT IGNORE INTO room_equipment (room_id, equipment_id, quantity)
SELECT r.id, e.id, 1 FROM rooms r JOIN equipment e ON e.code IN ('EQ-001', 'EQ-003', 'EQ-004', 'EQ-005', 'EQ-006')
WHERE r.code = 'A-301';

-- ---------------------------------------------------------------------------
-- role permission defaults
-- ---------------------------------------------------------------------------
INSERT IGNORE INTO role_permissions (role, permission, allowed) VALUES
    ('admin', 'room.view', 1), ('admin', 'room.manage', 1), ('admin', 'equipment.manage', 1),
    ('admin', 'booking.create', 1), ('admin', 'booking.update.own', 1), ('admin', 'booking.cancel.own', 1),
    ('admin', 'booking.cancel.any', 1), ('admin', 'booking.approve', 1), ('admin', 'stats.view', 1),
    ('admin', 'user.manage', 1), ('admin', 'role.manage', 1), ('admin', 'audit.view', 1),
    ('admin', 'notification.manage', 1),
    ('employee', 'room.view', 1), ('employee', 'booking.create', 1), ('employee', 'booking.update.own', 1),
    ('employee', 'booking.cancel.own', 1),
    ('visitor', 'room.view', 1), ('visitor', 'booking.create', 1), ('visitor', 'booking.cancel.own', 1);
