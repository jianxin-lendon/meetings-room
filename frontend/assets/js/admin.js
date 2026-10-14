/* Admin console: approvals, rooms, equipment, users, permissions, audit. */
(function () {
  if (!MRMS.requireLogin()) return;
  if (!MRMS.isAdmin()) {
    document.getElementById('panel-host').innerHTML = '<div class="alert error">仅管理员可以访问管理后台</div>';
    UI.initShell('admin', '管理后台', '');
    return;
  }
  UI.initShell('admin', '管理后台', '资源、用户与权限配置');
  var host = document.getElementById('panel-host');
  var panels = { approvals: panelApprovals, rooms: panelRooms, equipment: panelEquipment, users: panelUsers, permissions: panelPermissions, audit: panelAudit };

  function activate(tab) {
    Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (button) {
      button.classList.toggle('active', button.getAttribute('data-tab') === tab);
    });
    host.innerHTML = '<div class="loading">加载中...</div>';
    (panels[tab] || panels.approvals)();
  }

  Array.prototype.forEach.call(document.querySelectorAll('.tabs button'), function (button) {
    button.addEventListener('click', function () { activate(button.getAttribute('data-tab')); });
  });

  /* ---------------- approvals ---------------- */
  function panelApprovals() {
    MRMS.get('/bookings/pending').then(function (items) {
      if (!items.length) { host.innerHTML = card('待审批预订', UI.empty('当前没有待审批的预订')); return; }
      host.innerHTML = card('待审批预订（' + items.length + '）',
        '<div class="table-wrap"><table><thead><tr><th>预订号</th><th>主题</th><th>会议室</th><th>申请人</th><th>时间</th><th>人数</th><th class="right">操作</th></tr></thead><tbody>' +
        items.map(function (item) {
          return '<tr><td class="mono">' + MRMS.escapeHtml(item.code) + '</td>' +
            '<td>' + MRMS.escapeHtml(item.title) + '<br><small class="muted">' + MRMS.escapeHtml(item.purpose || '') + '</small></td>' +
            '<td>' + MRMS.escapeHtml(item.room_name) + '</td>' +
            '<td>' + MRMS.escapeHtml(item.user_name) + '<br><small class="muted">' + MRMS.escapeHtml(item.contact_phone || '') + '</small></td>' +
            '<td class="nowrap">' + MRMS.fmtRange(item.start_time, item.end_time) + '</td>' +
            '<td>' + item.attendees + '</td>' +
            '<td class="right nowrap">' +
            '<button class="btn sm primary" data-approve="' + item.id + '" type="button">通过</button> ' +
            '<button class="btn sm danger" data-reject="' + item.id + '" type="button">拒绝</button>' +
            '</td></tr>';
        }).join('') + '</tbody></table></div>');

      Array.prototype.forEach.call(host.querySelectorAll('[data-approve]'), function (button) {
        button.addEventListener('click', function () { decide(button.getAttribute('data-approve'), true); });
      });
      Array.prototype.forEach.call(host.querySelectorAll('[data-reject]'), function (button) {
        button.addEventListener('click', function () { decide(button.getAttribute('data-reject'), false); });
      });
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function decide(id, approve) {
    UI.modal({
      title: approve ? '通过审批' : '拒绝审批',
      body: '<label class="field"><span>审批意见</span><textarea id="d-note" placeholder="将随通知发送给申请人"></textarea></label>',
      buttons: [
        { label: '取消', onClick: function (ctx, close) { close(); } },
        { label: approve ? '确认通过' : '确认拒绝', kind: approve ? 'primary' : 'danger', onClick: function (ctx, close) {
          ctx.setBusy(true);
          MRMS.post('/bookings/' + id + '/decision', { approve: approve, note: ctx.body.querySelector('#d-note').value.trim() })
            .then(function () {
              close();
              MRMS.toast(approve ? '已通过审批，通知已发送' : '已拒绝，通知已发送', 'ok');
              MRMS.refreshBadges();
              panelApprovals();
            }).catch(function (err) { ctx.setBusy(false); MRMS.toast(err.message, 'error'); });
        } }
      ]
    });
  }

  /* ---------------- rooms ---------------- */
  function panelRooms() {
    Promise.all([MRMS.get('/rooms', { size: 100 }), MRMS.get('/equipment', { size: 200 })]).then(function (results) {
      var rooms = results[0].items;
      var equipment = results[1].items;
      host.innerHTML = card('会议室（' + rooms.length + '）',
        '<div class="table-wrap"><table><thead><tr><th>编号</th><th>名称</th><th>位置</th><th>容量</th><th>类型</th><th>状态</th><th>审批</th><th>设备</th><th class="right">操作</th></tr></thead><tbody>' +
        rooms.map(function (room) {
          return '<tr><td class="mono">' + MRMS.escapeHtml(room.code) + '</td>' +
            '<td>' + MRMS.escapeHtml(room.name) + '</td>' +
            '<td>' + MRMS.escapeHtml(room.building + room.floor + ' ' + room.location_desc) + '</td>' +
            '<td>' + room.capacity + '</td><td>' + MRMS.roomTypeLabel(room.room_type) + '</td>' +
            '<td>' + MRMS.statusTag(room.status) + '</td>' +
            '<td>' + (room.needs_approval ? '<span class="tag amber">需审批</span>' : '<span class="tag green">即时</span>') + '</td>' +
            '<td><small class="muted">' + MRMS.escapeHtml((room.equipment_summary || []).join('、') || '--') + '</small></td>' +
            '<td class="right nowrap">' +
            '<button class="btn sm" data-edit-room="' + room.id + '" type="button">编辑</button> ' +
            '<button class="btn sm danger" data-del-room="' + room.id + '" type="button">删除</button></td></tr>';
        }).join('') + '</tbody></table></div>',
        '<button class="btn primary" id="btn-add-room" type="button">新增会议室</button>');

      document.getElementById('btn-add-room').addEventListener('click', function () { roomForm(null, equipment); });
      Array.prototype.forEach.call(host.querySelectorAll('[data-edit-room]'), function (button) {
        button.addEventListener('click', function () {
          var room = rooms.filter(function (item) { return String(item.id) === button.getAttribute('data-edit-room'); })[0];
          roomForm(room, equipment);
        });
      });
      Array.prototype.forEach.call(host.querySelectorAll('[data-del-room]'), function (button) {
        button.addEventListener('click', function () {
          var id = button.getAttribute('data-del-room');
          UI.confirmDialog('删除会议室', '确定删除该会议室吗？存在预订记录的会议室无法删除。', '删除').then(function (ok) {
            if (!ok) return;
            MRMS.del('/rooms/' + id).then(function () { MRMS.toast('会议室已删除', 'ok'); panelRooms(); })
              .catch(function (err) { MRMS.toast(err.message, 'error'); });
          });
        });
      });
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function roomForm(room, equipmentList) {
    var editing = !!room;
    var selected = {};
    if (editing) {
      MRMS.get('/rooms/' + room.id).then(function (detail) { openForm(detail); });
    } else {
      openForm(null);
    }

    function openForm(detail) {
      var data = detail || { code: '', name: '', building: '', floor: '', location_desc: '', map_x: 50, map_y: 50,
        capacity: 10, room_type: 'medium', status: 'available', needs_approval: false, open_time: '08:00',
        close_time: '20:00', slot_minutes: 30, hourly_rate: 0, description: '', amenities: [], equipment: [] };
      (data.equipment || []).forEach(function (link) { selected[link.equipment_id] = link.quantity; });
      var dialog = UI.modal({
        title: editing ? ('编辑会议室 ' + data.code) : '新增会议室',
        wide: true,
        body:
          '<div id="room-alert"></div>' +
          '<div class="grid cols-2">' +
          '<label class="field"><span>编号 <em>*</em></span><input id="r-code" value="' + MRMS.escapeHtml(data.code) + '"' + (editing ? ' disabled' : '') + '></label>' +
          '<label class="field"><span>名称 <em>*</em></span><input id="r-name" value="' + MRMS.escapeHtml(data.name) + '"></label>' +
          '<label class="field"><span>楼宇</span><input id="r-building" value="' + MRMS.escapeHtml(data.building) + '"></label>' +
          '<label class="field"><span>楼层</span><input id="r-floor" value="' + MRMS.escapeHtml(data.floor) + '"></label>' +
          '<label class="field"><span>位置描述</span><input id="r-location" value="' + MRMS.escapeHtml(data.location_desc) + '"></label>' +
          '<label class="field"><span>容量</span><input type="number" id="r-capacity" min="1" value="' + data.capacity + '"></label>' +
          '<label class="field"><span>类型</span><select id="r-type">' +
            UI.options([['small', '小型洽谈室'], ['medium', '中型会议室'], ['large', '大型会议室'], ['training', '培训室'], ['hall', '多功能厅'], ['booth', '电话间'], ['board', '董事会议室']].map(function (pair) { return { v: pair[0], t: pair[1] }; }), data.room_type, 'v', 't') +
          '</select></label>' +
          '<label class="field"><span>状态</span><select id="r-status">' +
            UI.options([{ v: 'available', t: '可预订' }, { v: 'maintenance', t: '维护中' }, { v: 'disabled', t: '已停用' }], data.status, 'v', 't') +
          '</select></label>' +
          '<label class="field"><span>开放时间</span><input type="time" id="r-open" value="' + data.open_time + '"></label>' +
          '<label class="field"><span>关闭时间</span><input type="time" id="r-close" value="' + data.close_time + '"></label>' +
          '<label class="field"><span>时段粒度（分钟）</span><input type="number" id="r-slot" min="15" max="120" step="15" value="' + data.slot_minutes + '"></label>' +
          '<label class="field"><span>单价（元/小时）</span><input type="number" id="r-rate" min="0" step="10" value="' + data.hourly_rate + '"></label>' +
          '<label class="field"><span>平面图横坐标 %</span><input type="number" id="r-mx" min="0" max="100" value="' + data.map_x + '"></label>' +
          '<label class="field"><span>平面图纵坐标 %</span><input type="number" id="r-my" min="0" max="100" value="' + data.map_y + '"></label>' +
          '</div>' +
          '<label class="check"><input type="checkbox" id="r-approval"' + (data.needs_approval ? ' checked' : '') + '> 该会议室预订需要管理员审批</label>' +
          '<label class="field mt-8"><span>描述</span><textarea id="r-desc">' + MRMS.escapeHtml(data.description) + '</textarea></label>' +
          '<label class="field"><span>特色标签（逗号分隔）</span><input id="r-amenities" value="' + MRMS.escapeHtml((data.amenities || []).join(',')) + '"></label>' +
          '<label class="field"><span>照片地址（逗号分隔，可选）</span><input id="r-photos" value="' + MRMS.escapeHtml((data.photo_urls || []).join(',')) + '"></label>' +
          '<fieldset><legend>配置设备</legend><div class="grid cols-3">' +
          equipmentList.map(function (item) {
            var checked = selected[item.id] ? ' checked' : '';
            return '<label class="check"><input type="checkbox" data-equipment="' + item.id + '"' + checked + '> ' + MRMS.escapeHtml(item.name) + '</label>';
          }).join('') + '</div></fieldset>',
        buttons: [
          { label: '取消', onClick: function (ctx, close) { close(); } },
          { label: editing ? '保存' : '创建', kind: 'primary', onClick: function (ctx, close) {
            var body = ctx.body;
            var payload = {
              name: body.querySelector('#r-name').value.trim(),
              building: body.querySelector('#r-building').value.trim(),
              floor: body.querySelector('#r-floor').value.trim(),
              location_desc: body.querySelector('#r-location').value.trim(),
              capacity: Number(body.querySelector('#r-capacity').value || 1),
              room_type: body.querySelector('#r-type').value,
              status: body.querySelector('#r-status').value,
              needs_approval: body.querySelector('#r-approval').checked,
              open_time: body.querySelector('#r-open').value,
              close_time: body.querySelector('#r-close').value,
              slot_minutes: Number(body.querySelector('#r-slot').value || 30),
              hourly_rate: Number(body.querySelector('#r-rate').value || 0),
              map_x: Number(body.querySelector('#r-mx').value || 50),
              map_y: Number(body.querySelector('#r-my').value || 50),
              description: body.querySelector('#r-desc').value.trim(),
              amenities: body.querySelector('#r-amenities').value.split(',').map(function (s) { return s.trim(); }).filter(Boolean),
              photo_urls: body.querySelector('#r-photos').value.split(',').map(function (s) { return s.trim(); }).filter(Boolean),
              equipment: Array.prototype.filter.call(body.querySelectorAll('[data-equipment]'), function (input) { return input.checked; })
                .map(function (input) { return { equipment_id: Number(input.getAttribute('data-equipment')), quantity: 1 }; })
            };
            if (!editing) payload.code = body.querySelector('#r-code').value.trim();
            if (!payload.name) { body.querySelector('#room-alert').innerHTML = '<div class="alert error">请填写会议室名称</div>'; return; }
            ctx.setBusy(true);
            var action = editing ? MRMS.patch('/rooms/' + data.id, payload) : MRMS.post('/rooms', payload);
            action.then(function () {
              close();
              MRMS.toast(editing ? '会议室已更新' : '会议室已创建', 'ok');
              panelRooms();
            }).catch(function (err) {
              ctx.setBusy(false);
              body.querySelector('#room-alert').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
            });
          } }
        ]
      });
      void dialog;
    }
  }

  /* ---------------- equipment ---------------- */
  function panelEquipment() {
    Promise.all([MRMS.get('/equipment', { size: 200 }), MRMS.get('/equipment/maintenance', { limit: 20 })]).then(function (results) {
      var items = results[0].items;
      var records = results[1];
      host.innerHTML = card('设备台账（' + items.length + '）',
        '<div class="table-wrap"><table><thead><tr><th>编号</th><th>名称</th><th>类别</th><th>品牌型号</th><th>状态</th><th>上次维护</th><th>下次维护</th><th class="right">操作</th></tr></thead><tbody>' +
        items.map(function (item) {
          return '<tr><td class="mono">' + MRMS.escapeHtml(item.code) + '</td><td>' + MRMS.escapeHtml(item.name) + '</td>' +
            '<td>' + MRMS.escapeHtml(item.category) + '</td>' +
            '<td>' + MRMS.escapeHtml((item.brand || '') + ' ' + (item.model || '')) + '</td>' +
            '<td>' + MRMS.statusTag(item.status) + '</td>' +
            '<td>' + (item.last_maintenance || '--') + '</td>' +
            '<td' + (item.next_maintenance && new Date(item.next_maintenance) < new Date() ? ' class="tag red"' : '') + '>' + (item.next_maintenance || '--') + '</td>' +
            '<td class="right nowrap"><button class="btn sm" data-edit-eq="' + item.id + '" type="button">编辑</button> ' +
            '<button class="btn sm" data-maint="' + item.id + '" type="button">维护登记</button> ' +
            '<button class="btn sm danger" data-del-eq="' + item.id + '" type="button">删除</button></td></tr>';
        }).join('') + '</tbody></table></div>' +
        '<h3 class="mt-24">最近维护记录</h3>' +
        '<div class="table-wrap"><table><thead><tr><th>设备</th><th>类型</th><th>说明</th><th>费用</th><th>执行人</th><th>日期</th><th>下次</th></tr></thead><tbody>' +
        (records.length ? records.map(function (record) {
          var equipment = items.filter(function (item) { return item.id === record.equipment_id; })[0];
          return '<tr><td>' + MRMS.escapeHtml(equipment ? equipment.name : ('#' + record.equipment_id)) + '</td>' +
            '<td>' + MRMS.escapeHtml(record.record_type) + '</td><td>' + MRMS.escapeHtml(record.description) + '</td>' +
            '<td>' + record.cost + '</td><td>' + MRMS.escapeHtml(record.performed_by || '--') + '</td>' +
            '<td>' + record.performed_at + '</td><td>' + (record.next_date || '--') + '</td></tr>';
        }).join('') : '<tr><td colspan="7" class="muted center">暂无维护记录</td></tr>') + '</tbody></table></div>',
        '<button class="btn primary" id="btn-add-eq" type="button">新增设备</button>');

      document.getElementById('btn-add-eq').addEventListener('click', function () { equipmentForm(null); });
      Array.prototype.forEach.call(host.querySelectorAll('[data-edit-eq]'), function (button) {
        button.addEventListener('click', function () {
          var item = items.filter(function (x) { return String(x.id) === button.getAttribute('data-edit-eq'); })[0];
          equipmentForm(item);
        });
      });
      Array.prototype.forEach.call(host.querySelectorAll('[data-maint]'), function (button) {
        button.addEventListener('click', function () { maintenanceForm(button.getAttribute('data-maint')); });
      });
      Array.prototype.forEach.call(host.querySelectorAll('[data-del-eq]'), function (button) {
        button.addEventListener('click', function () {
          UI.confirmDialog('删除设备', '删除后将从所有会议室配置中移除，确定继续？', '删除').then(function (ok) {
            if (!ok) return;
            MRMS.del('/equipment/' + button.getAttribute('data-del-eq'))
              .then(function () { MRMS.toast('设备已删除', 'ok'); panelEquipment(); })
              .catch(function (err) { MRMS.toast(err.message, 'error'); });
          });
        });
      });
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function equipmentForm(item) {
    var data = item || { code: '', name: '', category: 'other', brand: '', model: '', status: 'normal', note: '' };
    UI.modal({
      title: item ? ('编辑设备 ' + data.name) : '新增设备',
      body:
        '<div id="eq-alert"></div>' +
        '<div class="grid cols-2">' +
        '<label class="field"><span>编号 <em>*</em></span><input id="e-code" value="' + MRMS.escapeHtml(data.code) + '"' + (item ? ' disabled' : '') + '></label>' +
        '<label class="field"><span>名称 <em>*</em></span><input id="e-name" value="' + MRMS.escapeHtml(data.name) + '"></label>' +
        '<label class="field"><span>类别</span><input id="e-category" value="' + MRMS.escapeHtml(data.category) + '" placeholder="display / audio / conference ..."></label>' +
        '<label class="field"><span>状态</span><select id="e-status">' +
          UI.options([{ v: 'normal', t: '正常' }, { v: 'maintenance', t: '维护中' }, { v: 'broken', t: '故障' }, { v: 'retired', t: '已报废' }], data.status, 'v', 't') +
        '</select></label>' +
        '<label class="field"><span>品牌</span><input id="e-brand" value="' + MRMS.escapeHtml(data.brand || '') + '"></label>' +
        '<label class="field"><span>型号</span><input id="e-model" value="' + MRMS.escapeHtml(data.model || '') + '"></label>' +
        '<label class="field"><span>采购日期</span><input type="date" id="e-purchase" value="' + (data.purchase_date || '') + '"></label>' +
        '<label class="field"><span>下次维护日期</span><input type="date" id="e-next" value="' + (data.next_maintenance || '') + '"></label>' +
        '</div>' +
        '<label class="field"><span>备注</span><input id="e-note" value="' + MRMS.escapeHtml(data.note || '') + '"></label>',
      buttons: [
        { label: '取消', onClick: function (ctx, close) { close(); } },
        { label: '保存', kind: 'primary', onClick: function (ctx, close) {
          var body = ctx.body;
          var payload = {
            name: body.querySelector('#e-name').value.trim(),
            category: body.querySelector('#e-category').value.trim() || 'other',
            status: body.querySelector('#e-status').value,
            brand: body.querySelector('#e-brand').value.trim() || null,
            model: body.querySelector('#e-model').value.trim() || null,
            note: body.querySelector('#e-note').value.trim(),
            purchase_date: body.querySelector('#e-purchase').value || null,
            next_maintenance: body.querySelector('#e-next').value || null
          };
          var action;
          if (item) action = MRMS.patch('/equipment/' + item.id, payload);
          else {
            payload.code = body.querySelector('#e-code').value.trim();
            action = MRMS.post('/equipment', payload);
          }
          ctx.setBusy(true);
          action.then(function () { close(); MRMS.toast('设备已保存', 'ok'); panelEquipment(); })
            .catch(function (err) {
              ctx.setBusy(false);
              body.querySelector('#eq-alert').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
            });
        } }
      ]
    });
  }

  function maintenanceForm(equipmentId) {
    var today = MRMS.todayStr();
    UI.modal({
      title: '维护 / 维修登记',
      body:
        '<div id="m-alert"></div>' +
        '<div class="grid cols-2">' +
        '<label class="field"><span>记录类型</span><select id="m-type">' +
          UI.options([{ v: 'maintenance', t: '例行维护' }, { v: 'repair', t: '故障维修' }, { v: 'inspection', t: '巡检' }], 'maintenance', 'v', 't') +
        '</select></label>' +
        '<label class="field"><span>执行日期</span><input type="date" id="m-date" value="' + today + '"></label>' +
        '<label class="field"><span>执行人</span><input id="m-by" value="' + MRMS.escapeHtml((MRMS.state.user && MRMS.state.user.full_name) || '') + '"></label>' +
        '<label class="field"><span>费用</span><input type="number" id="m-cost" min="0" step="0.01" value="0"></label>' +
        '<label class="field"><span>下次维护日期</span><input type="date" id="m-next"></label>' +
        '<label class="field"><span>处理状态</span><select id="m-status">' +
          UI.options([{ v: 'done', t: '已完成' }, { v: 'open', t: '处理中' }], 'done', 'v', 't') +
        '</select></label>' +
        '</div>' +
        '<label class="field"><span>处理说明</span><textarea id="m-desc" placeholder="如：更换投影仪灯泡并清洁滤网"></textarea></label>' +
        '<div class="alert info">登记为「处理中」的维修记录会把设备状态置为维护中，暂停被预订引用。</div>',
      buttons: [
        { label: '取消', onClick: function (ctx, close) { close(); } },
        { label: '保存记录', kind: 'primary', onClick: function (ctx, close) {
          var body = ctx.body;
          var payload = {
            equipment_id: Number(equipmentId),
            record_type: body.querySelector('#m-type').value,
            performed_at: body.querySelector('#m-date').value,
            performed_by: body.querySelector('#m-by').value.trim() || null,
            cost: Number(body.querySelector('#m-cost').value || 0),
            next_date: body.querySelector('#m-next').value || null,
            status: body.querySelector('#m-status').value,
            description: body.querySelector('#m-desc').value.trim()
          };
          ctx.setBusy(true);
          MRMS.post('/equipment/maintenance', payload).then(function () {
            close();
            MRMS.toast('维护记录已保存', 'ok');
            panelEquipment();
          }).catch(function (err) {
            ctx.setBusy(false);
            body.querySelector('#m-alert').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
          });
        } }
      ]
    });
  }

  /* ---------------- users ---------------- */
  function panelUsers() {
    MRMS.get('/users', { size: 200 }).then(function (page) {
      host.innerHTML = card('用户（' + page.total + '）',
        '<div class="table-wrap"><table><thead><tr><th>ID</th><th>用户名</th><th>姓名</th><th>邮箱</th><th>手机</th><th>部门</th><th>角色</th><th>状态</th><th>最近登录</th><th class="right">操作</th></tr></thead><tbody>' +
        page.items.map(function (user) {
          return '<tr><td>' + user.id + '</td><td class="mono">' + MRMS.escapeHtml(user.username) + '</td>' +
            '<td>' + MRMS.escapeHtml(user.full_name) + '</td><td>' + MRMS.escapeHtml(user.email) + '</td>' +
            '<td>' + MRMS.escapeHtml(user.phone || '--') + '</td><td>' + MRMS.escapeHtml(user.department || '--') + '</td>' +
            '<td>' + UI.roleLabel(user.role) + '</td>' +
            '<td>' + (user.is_active ? '<span class="tag green">启用</span>' : '<span class="tag grey">停用</span>') + '</td>' +
            '<td>' + (user.last_login_at ? MRMS.fmtDateTime(user.last_login_at) : '--') + '</td>' +
            '<td class="right nowrap"><button class="btn sm" data-edit-user="' + user.id + '" type="button">编辑</button> ' +
            '<button class="btn sm" data-reset="' + user.id + '" type="button">重置密码</button></td></tr>';
        }).join('') + '</tbody></table></div>',
        '<button class="btn primary" id="btn-add-user" type="button">新增用户</button>');

      document.getElementById('btn-add-user').addEventListener('click', function () { userForm(null); });
      Array.prototype.forEach.call(host.querySelectorAll('[data-edit-user]'), function (button) {
        button.addEventListener('click', function () {
          var user = page.items.filter(function (x) { return String(x.id) === button.getAttribute('data-edit-user'); })[0];
          userForm(user);
        });
      });
      Array.prototype.forEach.call(host.querySelectorAll('[data-reset]'), function (button) {
        button.addEventListener('click', function () {
          UI.modal({
            title: '重置密码',
            body: '<label class="field"><span>新密码</span><input id="p-new" type="password" placeholder="至少 6 位"></label>',
            buttons: [
              { label: '取消', onClick: function (ctx, close) { close(); } },
              { label: '重置', kind: 'primary', onClick: function (ctx, close) {
                var value = ctx.body.querySelector('#p-new').value;
                if (value.length < 6) { MRMS.toast('密码至少 6 位', 'error'); return; }
                MRMS.post('/users/' + button.getAttribute('data-reset') + '/reset-password?new_password=' + encodeURIComponent(value))
                  .then(function () { close(); MRMS.toast('密码已重置', 'ok'); })
                  .catch(function (err) { MRMS.toast(err.message, 'error'); });
              } }
            ]
          });
        });
      });
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function userForm(user) {
    var data = user || { username: '', full_name: '', email: '', phone: '', department: '', role: 'employee', is_active: true };
    UI.modal({
      title: user ? ('编辑用户 ' + data.username) : '新增用户',
      body:
        '<div id="u-alert"></div>' +
        '<div class="grid cols-2">' +
        '<label class="field"><span>用户名 <em>*</em></span><input id="u-username" value="' + MRMS.escapeHtml(data.username) + '"' + (user ? ' disabled' : '') + '></label>' +
        '<label class="field"><span>姓名 <em>*</em></span><input id="u-fullname" value="' + MRMS.escapeHtml(data.full_name) + '"></label>' +
        '<label class="field"><span>邮箱 <em>*</em></span><input id="u-email" type="email" value="' + MRMS.escapeHtml(data.email) + '"></label>' +
        '<label class="field"><span>手机号</span><input id="u-phone" value="' + MRMS.escapeHtml(data.phone || '') + '"></label>' +
        '<label class="field"><span>部门</span><input id="u-department" value="' + MRMS.escapeHtml(data.department || '') + '"></label>' +
        '<label class="field"><span>角色</span><select id="u-role">' +
          UI.options([{ v: 'admin', t: '管理员' }, { v: 'employee', t: '员工' }, { v: 'visitor', t: '访客' }], data.role, 'v', 't') +
        '</select></label>' +
        (user ? '' : '<label class="field"><span>初始密码 <em>*</em></span><input id="u-password" type="password" placeholder="至少 6 位"></label>') +
        '</div>' +
        '<label class="check"><input type="checkbox" id="u-active"' + (data.is_active ? ' checked' : '') + '> 账号启用</label>',
      buttons: [
        { label: '取消', onClick: function (ctx, close) { close(); } },
        { label: '保存', kind: 'primary', onClick: function (ctx, close) {
          var body = ctx.body;
          var payload = {
            full_name: body.querySelector('#u-fullname').value.trim(),
            email: body.querySelector('#u-email').value.trim(),
            phone: body.querySelector('#u-phone').value.trim() || null,
            department: body.querySelector('#u-department').value.trim() || null,
            role: body.querySelector('#u-role').value,
            is_active: body.querySelector('#u-active').checked
          };
          var action;
          if (user) action = MRMS.patch('/users/' + user.id, payload);
          else {
            payload.username = body.querySelector('#u-username').value.trim();
            payload.password = body.querySelector('#u-password').value;
            action = MRMS.post('/users', payload);
          }
          ctx.setBusy(true);
          action.then(function () { close(); MRMS.toast('用户已保存', 'ok'); panelUsers(); })
            .catch(function (err) {
              ctx.setBusy(false);
              body.querySelector('#u-alert').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
            });
        } }
      ]
    });
  }

  /* ---------------- permissions ---------------- */
  function panelPermissions() {
    MRMS.get('/permissions').then(function (rows) {
      var items = (rows[0] && rows[0].items) || [];
      var groups = {};
      items.forEach(function (item) {
        groups[item.group] = groups[item.group] || [];
        groups[item.group].push(item);
      });
      var html = '<div class="table-wrap"><table><thead><tr><th>权限</th>' +
        rows.map(function (row) { return '<th class="center">' + UI.roleLabel(row.role) + '</th>'; }).join('') + '</tr></thead><tbody>';
      Object.keys(groups).forEach(function (group) {
        html += '<tr><td colspan="' + (rows.length + 1) + '" style="background:#f8fafc;font-weight:600">' + MRMS.escapeHtml(group) + '</td></tr>';
        groups[group].forEach(function (item) {
          html += '<tr><td>' + MRMS.escapeHtml(item.name) + ' <small class="mono muted">' + MRMS.escapeHtml(item.code) + '</small></td>' +
            rows.map(function (row) {
              return '<td class="center"><input type="checkbox" data-role="' + row.role + '" data-perm="' + item.code + '"' +
                (row.permissions[item.code] ? ' checked' : '') + ' style="width:auto"></td>';
            }).join('') + '</tr>';
        });
      });
      html += '</tbody></table></div>';
      host.innerHTML = card('角色权限矩阵', html,
        '<button class="btn primary" id="btn-save-perm" type="button">保存权限</button>');

      document.getElementById('btn-save-perm').addEventListener('click', function () {
        var payloads = {};
        Array.prototype.forEach.call(host.querySelectorAll('[data-perm]'), function (input) {
          var role = input.getAttribute('data-role');
          payloads[role] = payloads[role] || {};
          payloads[role][input.getAttribute('data-perm')] = input.checked;
        });
        var tasks = Object.keys(payloads).map(function (role) {
          return MRMS.put('/permissions/' + role, { permissions: payloads[role] });
        });
        Promise.all(tasks).then(function () {
          MRMS.toast('权限配置已保存', 'ok');
          panelPermissions();
        }).catch(function (err) { MRMS.toast(err.message, 'error'); });
      });
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  /* ---------------- audit ---------------- */
  function panelAudit() {
    MRMS.get('/audit/logs', { size: 60 }).then(function (page) {
      host.innerHTML = card('审计日志（' + page.total + '）',
        '<div class="table-wrap"><table><thead><tr><th>时间</th><th>操作人</th><th>动作</th><th>对象</th><th>ID</th><th>详情</th><th>IP</th></tr></thead><tbody>' +
        (page.items.length ? page.items.map(function (item) {
          return '<tr><td class="nowrap">' + MRMS.fmtDateTime(item.created_at) + '</td>' +
            '<td>' + MRMS.escapeHtml(item.username) + '</td>' +
            '<td><span class="tag blue">' + MRMS.escapeHtml(item.action) + '</span></td>' +
            '<td>' + MRMS.escapeHtml(item.entity) + '</td><td>' + MRMS.escapeHtml(item.entity_id) + '</td>' +
            '<td><small>' + MRMS.escapeHtml(item.detail) + '</small></td>' +
            '<td><small class="muted">' + MRMS.escapeHtml(item.ip) + '</small></td></tr>';
        }).join('') : '<tr><td colspan="7" class="muted center">暂无日志</td></tr>') + '</tbody></table></div>');
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function card(title, body, actions) {
    return '<div class="card"><div class="card-head"><h3>' + MRMS.escapeHtml(title) + '</h3><span class="spacer"></span>' +
      (actions || '') + '</div><div class="card-body' + (body.indexOf('<div class="table-wrap"') === 0 ? ' tight' : '') + '">' + body + '</div></div>';
  }

  var initial = (window.location.hash || '#approvals').replace('#', '');
  activate(panels[initial] ? initial : 'approvals');
})();
