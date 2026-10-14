/* Dashboard: live room status, quick free-room search, today schedule. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('dashboard', '首页概览', '会议室实时状态与今日安排');
  var today = MRMS.todayStr();
  document.getElementById('free-date').value = today;
  document.getElementById('today-label').textContent = today;

  function renderKpis() {
    var host = document.getElementById('kpi-row');
    var user = MRMS.state.user || {};
    var tasks = [
      MRMS.get('/rooms', { size: 100 }),
      MRMS.get('/bookings', { scope: 'mine', size: 100, order: 'asc', date_from: today })
    ];
    if (user.role === 'admin') {
      tasks.push(MRMS.get('/stats/overview'));
      tasks.push(MRMS.get('/bookings/pending'));
    }
    Promise.all(tasks).then(function (results) {
      var rooms = results[0].items;
      var mine = results[1].items;
      var busy = rooms.filter(function (room) { return room.busy_now; }).length;
      var cards = [
        { label: '会议室总数', value: rooms.length, hint: '其中可用 ' + rooms.filter(function (r) { return r.status === 'available'; }).length + ' 间' },
        { label: '当前使用中', value: busy, hint: '实时统计 ' + MRMS.fmtTime(new Date()) },
        { label: '我的未来预订', value: mine.filter(function (b) { return b.status !== 'cancelled' && b.status !== 'rejected'; }).length, hint: '自 ' + today + ' 起' }
      ];
      if (user.role === 'admin' && results[2]) {
        var overview = results[2];
        cards[0] = { label: '今日预订场次', value: overview.bookings_today, hint: '待审批合计 ' + overview.bookings_pending_total + ' 条' };
        cards[1] = { label: '今日使用率', value: MRMS.fmtPercent(overview.utilization_today), hint: '已占用 ' + MRMS.fmtMinutes(overview.booked_minutes_today) };
        cards[2] = { label: '待我审批', value: (results[3] || []).length, hint: '会议室 ' + overview.rooms_total + ' 间' };
      }
      cards.push({ label: '我的待办通知', value: (window.__mrmsBadges && window.__mrmsBadges.unread) || 0, hint: '来自通知中心', accent: true });
      host.innerHTML = cards.map(function (card) {
        return '<div class="kpi ' + (card.accent ? 'accent' : '') + '"><div class="label">' + card.label +
          '</div><div class="value">' + card.value + '</div><div class="hint">' + MRMS.escapeHtml(card.hint) + '</div></div>';
      }).join('');
    }).catch(function (err) { MRMS.toast(err.message, 'error'); });
  }

  function renderRoomStatus() {
    MRMS.get('/rooms', { size: 100 }).then(function (page) {
      document.getElementById('room-status-time').textContent = '更新于 ' + MRMS.fmtTime(new Date());
      var host = document.getElementById('room-status-list');
      var rooms = page.items.slice().sort(function (a, b) {
        return (b.busy_now === true) - (a.busy_now === true);
      });
      if (!rooms.length) { host.innerHTML = UI.empty('暂无会议室'); return; }
      host.innerHTML = rooms.map(function (room) {
        var current = room.current_booking;
        var next = room.next_booking;
        var detail = current
          ? ('进行中：' + current.title + '（' + MRMS.fmtTime(current.start_time) + '-' + MRMS.fmtTime(current.end_time) + ' · ' + current.booker + '）')
          : (next ? ('空闲 · 下一场 ' + MRMS.fmtTime(next.start_time) + ' ' + next.title) : '空闲');
        return '<div class="row" style="padding:9px 6px;border-bottom:1px solid #f1f5f9">' +
          '<span class="tag ' + (room.busy_now ? 'red' : 'green') + '">' + (room.busy_now ? '使用中' : '空闲') + '</span>' +
          '<strong style="min-width:120px">' + MRMS.escapeHtml(room.name) + '</strong>' +
          '<span class="muted" style="flex:1;font-size:12.5px">' + MRMS.escapeHtml(detail) + '</span>' +
          '<a class="btn sm" href="room.html?id=' + room.id + '">详情</a>' +
          '<a class="btn sm primary" href="booking.html?room_id=' + room.id + '">预订</a>' +
          '</div>';
      }).join('');
    }).catch(function (err) {
      document.getElementById('room-status-list').innerHTML = UI.empty('加载失败', err.message);
    });
  }

  function renderToday() {
    MRMS.get('/bookings/calendar', { date: today }).then(function (data) {
      var host = document.getElementById('today-schedule');
      var rows = data.bookings.filter(function (b) { return b.status === 'approved' || b.status === 'pending' || b.status === 'completed'; });
      if (!rows.length) { host.innerHTML = UI.empty('今天暂无会议安排'); return; }
      host.innerHTML = '<div class="timeline">' + rows.map(function (item) {
        return '<div class="tl-item">' +
          '<div class="clock">' + MRMS.fmtTime(item.start_time) + '<br><small>' + MRMS.fmtTime(item.end_time) + '</small></div>' +
          '<div class="info"><div class="title">' + MRMS.escapeHtml(item.title) + ' ' + MRMS.statusTag(item.status) + '</div>' +
          '<div class="sub">' + MRMS.escapeHtml(item.room_name) + ' · ' + item.attendees + ' 人 · ' + MRMS.escapeHtml(item.booker) + '</div></div>' +
          '<a class="btn sm" href="room.html?id=' + item.room_id + '">会议室</a></div>';
      }).join('') + '</div>';
    }).catch(function (err) { document.getElementById('today-schedule').innerHTML = UI.empty('加载失败', err.message); });
  }

  function renderMine() {
    MRMS.get('/bookings', { scope: 'mine', size: 8, order: 'asc', date_from: today }).then(function (page) {
      var host = document.getElementById('my-upcoming');
      var items = page.items.filter(function (b) { return b.status === 'approved' || b.status === 'pending'; });
      if (!items.length) {
        host.innerHTML = UI.empty('暂无即将开始的会议', '点击右上角「在线预订」创建新预订');
        return;
      }
      host.innerHTML = '<div class="timeline">' + items.map(function (item) {
        return '<div class="tl-item"><div class="clock">' + MRMS.fmtDate(item.start_time) + '<br><small>' + MRMS.fmtTime(item.start_time) + '</small></div>' +
          '<div class="info"><div class="title">' + MRMS.escapeHtml(item.title) + ' ' + MRMS.statusTag(item.status) + '</div>' +
          '<div class="sub">' + MRMS.escapeHtml(item.room_name) + ' · ' + MRMS.escapeHtml(item.room_location || '') + ' · 会前 ' + item.reminder_minutes + ' 分钟提醒</div></div></div>';
      }).join('') + '</div>';
    }).catch(function (err) { document.getElementById('my-upcoming').innerHTML = UI.empty('加载失败', err.message); });
  }

  document.getElementById('btn-refresh-rooms').addEventListener('click', renderRoomStatus);
  document.getElementById('btn-free-search').addEventListener('click', function () {
    var host = document.getElementById('free-result');
    host.innerHTML = '<div class="loading">查询中...</div>';
    MRMS.get('/rooms/free', {
      date: document.getElementById('free-date').value || today,
      start_time: document.getElementById('free-start').value,
      end_time: document.getElementById('free-end').value,
      capacity_min: document.getElementById('free-capacity').value || 1
    }).then(function (rooms) {
      if (!rooms.length) { host.innerHTML = UI.empty('该时段没有可用会议室', '可以调整时间或容量后重试'); return; }
      host.innerHTML = rooms.map(function (room) {
        return '<div class="row" style="padding:8px 4px;border-bottom:1px solid #f1f5f9">' +
          '<strong>' + MRMS.escapeHtml(room.name) + '</strong>' +
          '<span class="muted">' + MRMS.escapeHtml(room.building + room.floor + ' ' + room.location_desc) + '</span>' +
          '<span class="tag">' + room.capacity + ' 人</span>' +
          '<span class="spacer"></span>' +
          '<a class="btn sm" href="room.html?id=' + room.id + '">详情</a>' +
          '<a class="btn sm primary" href="booking.html?room_id=' + room.id + '">预订</a></div>';
      }).join('');
    }).catch(function (err) { host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>'; });
  });

  setTimeout(function () { MRMS.refreshBadges(); renderKpis(); }, 300);
  renderRoomStatus();
  renderToday();
  renderMine();
  window.setInterval(renderRoomStatus, 60000);
})();
