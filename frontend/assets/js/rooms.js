/* Room catalogue with filters. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('rooms', '会议室列表', '查看容量、设备、位置与实时状态');

  var state = { page: 1, size: 12, total: 0 };

  function fillSelect(id, values, labeler) {
    var host = document.getElementById(id);
    values.forEach(function (value) {
      var option = document.createElement('option');
      option.value = value;
      option.textContent = labeler ? labeler(value) : value;
      host.appendChild(option);
    });
  }

  MRMS.get('/rooms/meta').then(function (meta) {
    fillSelect('f-building', meta.buildings || []);
    fillSelect('f-type', meta.room_types || [], MRMS.roomTypeLabel);
  }).catch(function () { /* filters stay empty */ });

  MRMS.get('/equipment', { size: 200 }).then(function (page) {
    var host = document.getElementById('f-equipment');
    page.items.forEach(function (item) {
      var option = document.createElement('option');
      option.value = item.id;
      option.textContent = item.name + (item.status === 'normal' ? '' : '（' + MRMS.statusLabel(item.status) + '）');
      host.appendChild(option);
    });
  }).catch(function () { /* ignore */ });

  function currentFilters() {
    var equipment = Array.prototype.filter.call(document.getElementById('f-equipment').options, function (o) { return o.selected; })
      .map(function (o) { return o.value; });
    return {
      keyword: document.getElementById('f-keyword').value.trim() || null,
      building: document.getElementById('f-building').value || null,
      room_type: document.getElementById('f-type').value || null,
      status: document.getElementById('f-status').value || null,
      capacity_min: document.getElementById('f-capacity').value || null,
      equipment_ids: equipment.length ? equipment : null
    };
  }

  function render(items) {
    var host = document.getElementById('room-list');
    if (!items.length) {
      host.innerHTML = UI.empty('没有符合条件的会议室', '试试放宽筛选条件');
      return;
    }
    host.innerHTML = '<div class="room-grid">' + items.map(function (room) {
      var cover = room.photo_urls && room.photo_urls.length
        ? '<div class="cover" style="background-image:url(' + MRMS.escapeHtml(room.photo_urls[0]) + ');background-size:cover;background-position:center">'
        : '<div class="cover">';
      return '<article class="room-card' + (room.busy_now ? ' busy' : '') + '">' + cover +
        '<div class="code">' + MRMS.escapeHtml(room.code) + '</div>' +
        '<span class="status-pill tag ' + (room.busy_now ? 'red' : 'green') + '">' + (room.busy_now ? '使用中' : '空闲') + '</span>' +
        '<div class="cap">可容纳 ' + room.capacity + ' 人 · ' + MRMS.escapeHtml(room.building + room.floor) + '</div>' +
        '</div>' +
        '<div class="body">' +
        '<div class="name">' + MRMS.escapeHtml(room.name) + '</div>' +
        '<div class="meta">' + MRMS.escapeHtml(room.location_desc || '位置未填写') + ' · ' + MRMS.roomTypeLabel(room.room_type) + '</div>' +
        '<div class="meta">开放时段 ' + room.open_time + ' - ' + room.close_time + ' · 单价 ' + room.hourly_rate + ' 元/小时</div>' +
        '<div class="row tight">' + MRMS.statusTag(room.status) +
        (room.needs_approval ? '<span class="tag amber">需审批</span>' : '<span class="tag green">即时确认</span>') + '</div>' +
        '<div class="meta">' + (room.equipment_summary.length ? MRMS.escapeHtml(room.equipment_summary.join('、')) : '暂无设备记录') + '</div>' +
        '<div class="meta">' + (room.busy_now
          ? ('进行中：' + MRMS.escapeHtml(room.current_booking.title) + ' 至 ' + MRMS.fmtTime(room.current_booking.end_time))
          : (room.next_booking ? ('下一场 ' + MRMS.fmtDateTime(room.next_booking.start_time)) : '今日暂无后续预订')) + '</div>' +
        '</div>' +
        '<div class="foot">' +
        '<a class="btn sm" href="room.html?id=' + room.id + '">查看详情</a>' +
        '<a class="btn sm primary" href="booking.html?room_id=' + room.id + '">立即预订</a>' +
        '</div></article>';
    }).join('') + '</div>';
  }

  function load(page) {
    state.page = page || 1;
    document.getElementById('room-list').innerHTML = '<div class="loading">加载中...</div>';
    var params = currentFilters();
    params.page = state.page;
    params.size = state.size;
    MRMS.get('/rooms', params).then(function (result) {
      state.total = result.total;
      render(result.items);
      UI.renderPager(document.getElementById('room-pager'), result.page, result.size, result.total, load);
    }).catch(function (err) {
      document.getElementById('room-list').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
    });
  }

  document.getElementById('btn-search').addEventListener('click', function () { load(1); });
  document.getElementById('btn-reset').addEventListener('click', function () {
    document.getElementById('f-keyword').value = '';
    document.getElementById('f-building').value = '';
    document.getElementById('f-type').value = '';
    document.getElementById('f-status').value = '';
    document.getElementById('f-capacity').value = '';
    Array.prototype.forEach.call(document.getElementById('f-equipment').options, function (o) { o.selected = false; });
    load(1);
  });
  document.getElementById('f-keyword').addEventListener('keydown', function (event) {
    if (event.key === 'Enter') load(1);
  });

  load(1);
})();
