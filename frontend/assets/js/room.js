/* Room detail: information, equipment, floor plan and availability grid. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('rooms', '会议室详情', '');
  var params = new URLSearchParams(window.location.search);
  var roomId = Number(params.get('id'));
  var state = { room: null, date: params.get('date') || MRMS.todayStr(), selection: null };

  if (!roomId) {
    document.getElementById('room-detail').innerHTML = '<div class="alert error">缺少会议室参数</div>';
    return;
  }

  function render() {
    var room = state.room;
    var host = document.getElementById('room-detail');
    var photos = (room.photo_urls || []).filter(Boolean);
    var cover = photos.length
      ? '<div class="cover" style="height:200px;background-image:url(' + MRMS.escapeHtml(photos[0]) + ');background-size:cover;background-position:center;position:relative"></div>'
      : '<div class="cover" style="height:200px;background:linear-gradient(135deg,#1e3a8a,#0ea5e9);color:#fff;display:flex;align-items:center;justify-content:center;font-size:34px;font-weight:700">' + MRMS.escapeHtml(room.code) + '</div>';

    host.innerHTML =
      '<div class="row mb-16"><a class="btn sm" href="rooms.html">返回列表</a>' +
      '<span class="spacer"></span>' +
      '<a class="btn sm" href="booking.html?room_id=' + room.id + '">立即预订</a></div>' +
      '<div class="split">' +
      '<div>' +
        '<div class="card">' + cover +
          '<div class="card-body">' +
            '<div class="row mb-8"><h1 class="mb-0">' + MRMS.escapeHtml(room.name) + '</h1>' + MRMS.statusTag(room.status) +
            (room.needs_approval ? '<span class="tag amber">需管理员审批</span>' : '<span class="tag green">预订即时确认</span>') + '</div>' +
            '<p class="muted">' + MRMS.escapeHtml(room.description || '暂无描述') + '</p>' +
            '<div class="grid cols-3">' +
              '<div><small>容纳人数</small><div><strong>' + room.capacity + '</strong> 人</div></div>' +
              '<div><small>位置</small><div><strong>' + MRMS.escapeHtml(room.building + ' ' + room.floor) + '</strong><br><small>' + MRMS.escapeHtml(room.location_desc || '') + '</small></div></div>' +
              '<div><small>开放时段</small><div><strong>' + room.open_time + ' - ' + room.close_time + '</strong><br><small>时段粒度 ' + room.slot_minutes + ' 分钟 · ' + room.hourly_rate + ' 元/小时</small></div></div>' +
            '</div>' +
            (room.amenities && room.amenities.length
              ? '<div class="mt-16">' + room.amenities.map(function (item) { return '<span class="tag cyan" style="margin-right:6px">' + MRMS.escapeHtml(item) + '</span>'; }).join('') + '</div>'
              : '') +
          '</div>' +
        '</div>' +

        '<div class="card">' +
          '<div class="card-head"><h3>预订状态</h3><span class="spacer"></span>' +
          '<input type="date" id="avail-date" value="' + state.date + '" style="width:160px">' +
          '<button class="btn sm" id="btn-date-prev" type="button">前一天</button>' +
          '<button class="btn sm" id="btn-date-next" type="button">后一天</button></div>' +
          '<div class="card-body">' +
            '<div id="avail-summary" class="muted mb-8"></div>' +
            '<div class="slot-grid" id="slot-grid"></div>' +
            '<div class="row mt-16">' +
              '<label class="field mb-0 grow"><span>联系方式（用于确认通知）</span><input id="quick-phone" value="' + MRMS.escapeHtml((MRMS.state.user && MRMS.state.user.phone) || '') + '"></label>' +
              '<button class="btn primary" id="btn-book-selected" type="button" disabled>预订所选时段</button>' +
            '</div>' +
            '<small class="muted">点击空闲时段选择开始时间，再点击后续时段确定结束时间。</small>' +
          '</div>' +
        '</div>' +

        '<div class="card">' +
          '<div class="card-head"><h3>设备设施</h3></div>' +
          '<div class="card-body tight"><div class="table-wrap"><table><thead><tr><th>设备</th><th>类别</th><th>品牌型号</th><th>数量</th><th>状态</th><th>下次维护</th><th>备注</th></tr></thead><tbody>' +
          (room.equipment.length ? room.equipment.map(function (link) {
            var item = link.equipment;
            return '<tr><td>' + MRMS.escapeHtml(item.name) + ' <small class="mono">' + MRMS.escapeHtml(item.code) + '</small></td>' +
              '<td>' + MRMS.escapeHtml(item.category) + '</td>' +
              '<td>' + MRMS.escapeHtml((item.brand || '') + ' ' + (item.model || '')) + '</td>' +
              '<td>' + link.quantity + '</td>' +
              '<td>' + MRMS.statusTag(item.status) + '</td>' +
              '<td>' + (item.next_maintenance || '--') + '</td>' +
              '<td>' + MRMS.escapeHtml(item.note || '') + '</td></tr>';
          }).join('') : '<tr><td colspan="7" class="muted center">暂无设备记录</td></tr>') +
          '</tbody></table></div></div>' +
        '</div>' +
      '</div>' +

      '<div>' +
        '<div class="card">' +
          '<div class="card-head"><h3>位置地图</h3></div>' +
          '<div class="card-body"><div class="floorplan" id="floorplan"></div>' +
          '<small class="muted">红色为当前会议室，其余为该楼栋其他会议室位置示意。</small></div>' +
        '</div>' +
        '<div class="card">' +
          '<div class="card-head"><h3>该会议室近期预订</h3></div>' +
          '<div class="card-body" id="room-bookings"><div class="loading">加载中...</div></div>' +
        '</div>' +
        (photos.length > 1 ? '<div class="card"><div class="card-head"><h3>更多照片</h3></div><div class="card-body"><div class="grid cols-2">' +
          photos.slice(1).map(function (url) { return '<img src="' + MRMS.escapeHtml(url) + '" style="width:100%;border-radius:10px" alt="会议室照片">'; }).join('') +
          '</div></div></div>' : '') +
      '</div>' +
      '</div>';

    document.getElementById('avail-date').addEventListener('change', function (event) {
      state.date = event.target.value;
      state.selection = null;
      loadAvailability();
    });
    document.getElementById('btn-date-prev').addEventListener('click', function () { shiftDate(-1); });
    document.getElementById('btn-date-next').addEventListener('click', function () { shiftDate(1); });
    document.getElementById('btn-book-selected').addEventListener('click', function () {
      if (!state.selection) return;
      var query = 'room_id=' + room.id + '&date=' + state.date +
        '&start=' + MRMS.fmtTime(state.selection.start) + '&end=' + MRMS.fmtTime(state.selection.end);
      window.location.href = 'booking.html?' + query;
    });

    loadAvailability();
    renderFloorPlan();
    loadRoomBookings();
  }

  function shiftDate(days) {
    var date = new Date(state.date + 'T00:00:00');
    date.setDate(date.getDate() + days);
    state.date = MRMS.fmtDate(date);
    document.getElementById('avail-date').value = state.date;
    state.selection = null;
    loadAvailability();
  }

  function renderFloorPlan() {
    var host = document.getElementById('floorplan');
    if (!host) return;
    MRMS.get('/rooms', { size: 100 }).then(function (page) {
      var sameFloor = page.items.filter(function (room) {
        return room.building === state.room.building;
      });
      host.innerHTML = sameFloor.map(function (room) {
        var self = room.id === state.room.id;
        return '<div class="room-dot' + (self ? ' self' : '') + '" style="left:' + room.map_x + '%;top:' + room.map_y + '%">' +
          MRMS.escapeHtml(room.code) + '</div>';
      }).join('') || '<div class="empty">暂无同楼栋会议室</div>';
    }).catch(function () { host.innerHTML = ''; });
  }

  function loadAvailability() {
    var grid = document.getElementById('slot-grid');
    grid.innerHTML = '<div class="loading">加载中...</div>';
    MRMS.get('/rooms/' + roomId + '/availability', { date: state.date }).then(function (data) {
      document.getElementById('avail-summary').textContent =
        state.date + ' · 开放 ' + data.open_time + '-' + data.close_time + ' · 空闲 ' + data.free_slots + '/' + data.total_slots + ' 个时段';
      grid.innerHTML = data.slots.map(function (slot, index) {
        var cls = slot.available ? 'free' : (slot.status === 'pending' ? 'pending' : 'busy');
        return '<div class="slot ' + cls + '" data-index="' + index + '" data-start="' + slot.start + '" data-end="' + slot.end + '">' +
          '<div class="t">' + slot.label + '</div>' +
          '<div class="s">' + (slot.available ? '可预订' : (slot.booking_title || '已占用')) + '</div></div>';
      }).join('');
      Array.prototype.forEach.call(grid.querySelectorAll('.slot.free'), function (node) {
        node.addEventListener('click', function () {
          selectSlot(node.getAttribute('data-start'), node.getAttribute('data-end'), node);
        });
      });
    }).catch(function (err) {
      grid.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
    });
  }

  function selectSlot(start, end, node) {
    if (!state.selection) {
      state.selection = { start: start, end: end };
    } else if (new Date(start) >= new Date(state.selection.start)) {
      state.selection.end = end;
    } else {
      state.selection = { start: start, end: end };
    }
    Array.prototype.forEach.call(document.querySelectorAll('#slot-grid .slot'), function (item) {
      item.classList.remove('taken');
    });
    var startTime = new Date(state.selection.start).getTime();
    var endTime = new Date(state.selection.end).getTime();
    Array.prototype.forEach.call(document.querySelectorAll('#slot-grid .slot'), function (item) {
      var s = new Date(item.getAttribute('data-start')).getTime();
      var e = new Date(item.getAttribute('data-end')).getTime();
      if (s >= startTime && e <= endTime) item.classList.add('taken');
    });
    var button = document.getElementById('btn-book-selected');
    button.disabled = false;
    button.textContent = '预订 ' + MRMS.fmtTime(state.selection.start) + ' - ' + MRMS.fmtTime(state.selection.end);
  }

  function loadRoomBookings() {
    var host = document.getElementById('room-bookings');
    MRMS.get('/bookings', { scope: 'all', room_id: roomId, size: 8, order: 'desc' }).then(function (page) {
      if (!page.items.length) { host.innerHTML = UI.empty('暂无预订记录'); return; }
      host.innerHTML = '<div class="timeline">' + page.items.map(function (item) {
        return '<div class="tl-item"><div class="clock">' + MRMS.fmtDate(item.start_time) + '<br><small>' + MRMS.fmtTime(item.start_time) + '</small></div>' +
          '<div class="info"><div class="title">' + MRMS.escapeHtml(item.title) + ' ' + MRMS.statusTag(item.status) + '</div>' +
          '<div class="sub">' + MRMS.escapeHtml(item.user_name) + ' · ' + item.attendees + ' 人</div></div></div>';
      }).join('') + '</div>';
    }).catch(function () {
      host.innerHTML = UI.empty('暂无可展示的预订');
    });
  }

  MRMS.get('/rooms/' + roomId).then(function (room) {
    state.room = room;
    document.querySelector('.topbar .page-title').textContent = room.name;
    render();
  }).catch(function (err) {
    document.getElementById('room-detail').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
  });
})();
