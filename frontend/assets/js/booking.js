/* Booking creation page with live availability and conflict feedback. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('booking', '在线预订', '按日期、时段、容量与设备需求预订会议室');
  var params = new URLSearchParams(window.location.search);
  var rooms = [];
  var equipment = [];

  var dateInput = document.getElementById('b-date');
  var startInput = document.getElementById('b-start');
  var endInput = document.getElementById('b-end');
  var roomSelect = document.getElementById('b-room');
  var alertHost = document.getElementById('booking-alert');
  var user = MRMS.state.user || {};

  dateInput.value = params.get('date') || MRMS.todayStr();
  if (params.get('start')) startInput.value = params.get('start');
  if (params.get('end')) endInput.value = params.get('end');
  if (user.phone) document.getElementById('b-phone').value = user.phone;

  function showAlert(message, kind) {
    alertHost.innerHTML = message ? '<div class="alert ' + (kind || 'error') + '">' + MRMS.escapeHtml(message) + '</div>' : '';
  }

  function renderRoomOptions(items, keepValue) {
    var current = keepValue || roomSelect.value;
    roomSelect.innerHTML = '<option value="">请选择会议室</option>' + items.map(function (room) {
      return '<option value="' + room.id + '">' + MRMS.escapeHtml(UI.roomOptionLabel(room)) +
        (room.needs_approval ? ' · 需审批' : '') + '</option>';
    }).join('');
    if (current) roomSelect.value = current;
  }

  function loadRooms() {
    MRMS.get('/rooms', { size: 100, status: 'available' }).then(function (page) {
      rooms = page.items;
      renderRoomOptions(rooms, params.get('room_id'));
      if (params.get('room_id')) onRoomChange();
    }).catch(function (err) { showAlert(err.message); });
  }

  function loadEquipment() {
    MRMS.get('/equipment', { size: 200 }).then(function (page) {
      equipment = page.items;
      document.getElementById('equipment-picker').innerHTML = equipment.map(function (item) {
        var disabled = item.status !== 'normal' ? ' disabled' : '';
        return '<label class="check"><input type="checkbox" value="' + item.id + '"' + disabled + '> ' +
          MRMS.escapeHtml(item.name) + (item.status !== 'normal' ? '（' + MRMS.statusLabel(item.status) + '）' : '') + '</label>';
      }).join('');
    }).catch(function () { /* ignore */ });
  }

  function selectedEquipmentIds() {
    return Array.prototype.filter.call(document.querySelectorAll('#equipment-picker input:checked'), function (input) { return true; })
      .map(function (input) { return Number(input.value); });
  }

  function onRoomChange() {
    var room = rooms.filter(function (item) { return String(item.id) === String(roomSelect.value); })[0];
    var preview = document.getElementById('room-preview');
    var panel = document.getElementById('availability-preview');
    if (!room) {
      preview.innerHTML = '';
      panel.innerHTML = '<div class="muted">选择会议室后显示当日时段占用情况。</div>';
      return;
    }
    preview.innerHTML = '<div class="alert info mb-0">' + MRMS.escapeHtml(room.name) + ' · ' + room.capacity + ' 人 · ' +
      MRMS.escapeHtml(room.building + room.floor + ' ' + room.location_desc) +
      (room.needs_approval ? ' · <strong>该会议室需要管理员审批</strong>' : '') + '</div>';
    panel.innerHTML = '<div class="loading">加载中...</div>';
    MRMS.get('/rooms/' + room.id + '/availability', { date: dateInput.value }).then(function (data) {
      panel.innerHTML = '<div class="muted mb-8">' + data.date + ' 空闲 ' + data.free_slots + '/' + data.total_slots + ' 个时段</div>' +
        '<div class="slot-grid">' + data.slots.map(function (slot) {
          var cls = slot.available ? 'free' : (slot.status === 'pending' ? 'pending' : 'busy');
          return '<div class="slot ' + cls + '" title="' + MRMS.escapeHtml(slot.booking_title || '') + '">' +
            '<div class="t">' + slot.label + '</div><div class="s">' + (slot.available ? '空闲' : (slot.booking_title || '占用')) + '</div></div>';
        }).join('') + '</div>';
    }).catch(function (err) { panel.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  }

  function findFree() {
    var host = document.getElementById('free-hint');
    host.textContent = '查询中...';
    MRMS.get('/rooms/free', {
      date: dateInput.value,
      start_time: startInput.value,
      end_time: endInput.value,
      capacity_min: document.getElementById('b-attendees').value || 1,
      equipment_ids: selectedEquipmentIds()
    }).then(function (items) {
      if (!items.length) {
        host.textContent = '该时段没有满足条件的会议室';
        showAlert('所选时段没有可用会议室，请调整时间或人数', 'warn');
        return;
      }
      rooms = items;
      renderRoomOptions(items);
      host.textContent = '找到 ' + items.length + ' 间可用会议室，已更新下拉列表';
      showAlert('', 'ok');
      if (!roomSelect.value) { roomSelect.value = items[0].id; onRoomChange(); }
    }).catch(function (err) {
      host.textContent = '';
      showAlert(err.message);
    });
  }

  document.getElementById('btn-find-free').addEventListener('click', findFree);
  roomSelect.addEventListener('change', onRoomChange);
  dateInput.addEventListener('change', onRoomChange);
  document.getElementById('b-reminder').addEventListener('change', function (event) {
    document.getElementById('hint-reminder').textContent = event.target.value;
  });

  document.getElementById('btn-reset').addEventListener('click', function () {
    showAlert('');
    document.getElementById('room-preview').innerHTML = '';
  });

  document.getElementById('booking-form').addEventListener('submit', function (event) {
    event.preventDefault();
    showAlert('');
    var roomId = Number(roomSelect.value);
    if (!roomId) { showAlert('请选择会议室'); return; }
    var channels = ['inapp'];
    if (document.getElementById('ch-email').checked) channels.push('email');
    if (document.getElementById('ch-sms').checked) channels.push('sms');
    var date = dateInput.value;
    var payload = {
      room_id: roomId,
      title: document.getElementById('b-title').value.trim(),
      purpose: document.getElementById('b-purpose').value.trim(),
      attendees: Number(document.getElementById('b-attendees').value || 1),
      start_time: date + 'T' + startInput.value,
      end_time: date + 'T' + endInput.value,
      contact_phone: document.getElementById('b-phone').value.trim() || null,
      note: document.getElementById('b-note').value.trim(),
      reminder_minutes: Number(document.getElementById('b-reminder').value),
      equipment_ids: selectedEquipmentIds(),
      remind_channels: channels
    };
    if (payload.end_time <= payload.start_time) { showAlert('结束时间必须晚于开始时间'); return; }

    var button = document.getElementById('btn-submit');
    button.disabled = true;
    button.textContent = '提交中...';
    MRMS.post('/bookings', payload).then(function (booking) {
      MRMS.toast('预订已提交：' + booking.code + '（' + MRMS.statusLabel(booking.status) + '）', 'ok');
      var dialog = UI.modal({
        title: '预订结果',
        body: '<div class="alert ' + (booking.status === 'pending' ? 'warn' : 'ok') + '">' +
          (booking.status === 'pending' ? '预订已提交，等待管理员审批。' : '预订成功，会议室已为您锁定。') + '</div>' +
          '<table><tbody>' +
          '<tr><th>预订号</th><td class="mono">' + booking.code + '</td></tr>' +
          '<tr><th>会议室</th><td>' + MRMS.escapeHtml(booking.room_name) + '（' + MRMS.escapeHtml(booking.room_location || '') + '）</td></tr>' +
          '<tr><th>时间</th><td>' + MRMS.fmtRange(booking.start_time, booking.end_time) + '</td></tr>' +
          '<tr><th>主题</th><td>' + MRMS.escapeHtml(booking.title) + '</td></tr>' +
          '<tr><th>提醒</th><td>会前 ' + booking.reminder_minutes + ' 分钟（' + MRMS.escapeHtml(channels.join(' / ')) + '）</td></tr>' +
          '<tr><th>状态</th><td>' + MRMS.statusTag(booking.status) + '</td></tr>' +
          '</tbody></table>',
        buttons: [
          { label: '继续预订', onClick: function (ctx, close) { close(); } },
          { label: '查看我的预订', kind: 'primary', onClick: function () { window.location.href = 'my-bookings.html'; } }
        ]
      });
      void dialog;
      button.disabled = false;
      button.textContent = '提交预订';
      document.getElementById('b-title').value = '';
      document.getElementById('b-note').value = '';
      onRoomChange();
    }).catch(function (err) {
      showAlert(err.message);
      if (err.status === 409) {
        var extra = (err.payload && err.payload.extra) || {};
        var conflicts = extra.conflicts || [];
        if (conflicts.length) {
          showAlert(err.message + ' 冲突时段：' + conflicts.map(function (item) {
            return MRMS.fmtTime(item.start_time) + '-' + MRMS.fmtTime(item.end_time);
          }).join('、'), 'error');
        }
      }
      button.disabled = false;
      button.textContent = '提交预订';
    });
  });

  loadEquipment();
  loadRooms();
})();
