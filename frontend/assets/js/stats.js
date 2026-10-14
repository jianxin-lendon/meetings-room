/* Statistics and analytics page. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('stats', '统计与分析', '预订统计、使用率、高峰时段与资源优化');
  if (!MRMS.isAdmin()) {
    document.querySelector('.content').innerHTML = '<div class="alert error">统计报表仅管理员可查看</div>';
    return;
  }

  var today = new Date();
  var from = new Date(today.getTime() - 29 * 86400000);
  document.getElementById('f-from').value = MRMS.fmtDate(from);
  document.getElementById('f-to').value = MRMS.fmtDate(today);

  function range() {
    return { date_from: document.getElementById('f-from').value, date_to: document.getElementById('f-to').value };
  }

  function loadAll() {
    var params = range();
    var granularity = document.getElementById('f-granularity').value;
    MRMS.get('/stats/overview').then(renderKpis).catch(function (err) { MRMS.toast(err.message, 'error'); });
    MRMS.get('/stats/rooms', params).then(renderRooms).catch(function () {});
    MRMS.get('/stats/peak-hours', params).then(renderPeak).catch(function () {});
    MRMS.get('/stats/trends', Object.assign({ granularity: granularity }, params)).then(renderTrend).catch(function () {});
    MRMS.get('/stats/status', params).then(renderStatus).catch(function () {});
    MRMS.get('/stats/heatmap', params).then(function (data) { Charts.heatmap(document.getElementById('heatmap'), data); }).catch(function () {});
    MRMS.get('/stats/equipment', params).then(renderEquipment).catch(function () {});
    MRMS.get('/stats/departments', params).then(renderDepartments).catch(function () {});
  }

  function renderKpis(data) {
    var cards = [
      { label: '会议室总数', value: data.rooms_total, hint: '可用 ' + data.rooms_available + ' · 非可用 ' + data.rooms_maintenance },
      { label: '今日预订', value: data.bookings_today, hint: '有效 ' + data.bookings_today_active + ' 场 · 待审批 ' + data.bookings_pending_total },
      { label: '今日使用率', value: MRMS.fmtPercent(data.utilization_today), hint: '占用 ' + MRMS.fmtMinutes(data.booked_minutes_today) },
      { label: '设备需关注', value: data.equipment_attention, hint: '设备总数 ' + data.equipment_total + ' · 用户 ' + data.users_total, accent: true }
    ];
    document.getElementById('kpi-row').innerHTML = cards.map(function (card) {
      return '<div class="kpi ' + (card.accent ? 'accent' : '') + '"><div class="label">' + card.label +
        '</div><div class="value">' + card.value + '</div><div class="hint">' + MRMS.escapeHtml(card.hint) + '</div></div>';
    }).join('');
  }

  function renderRooms(data) {
    document.getElementById('room-summary').textContent =
      '合计 ' + data.summary.bookings + ' 场 · 平均使用率 ' + MRMS.fmtPercent(data.summary.avg_utilization);
    Charts.bar(document.getElementById('chart-rooms'), data.items.map(function (item) {
      return { label: item.code, value: Math.round(item.utilization * 1000) / 10, color: '#2563eb', color2: '#7dd3fc' };
    }), { maxBarWidth: 34, showValue: true });

    document.getElementById('room-table').innerHTML = '<table><thead><tr><th>会议室</th><th>位置</th><th>容量</th><th>预订数</th><th>取消</th><th>占用时长</th><th>使用率</th><th>平均人数</th><th>座位利用率</th></tr></thead><tbody>' +
      data.items.map(function (item) {
        return '<tr><td>' + MRMS.escapeHtml(item.name) + ' <small class="mono muted">' + MRMS.escapeHtml(item.code) + '</small></td>' +
          '<td>' + MRMS.escapeHtml(item.building + item.floor) + '</td><td>' + item.capacity + '</td>' +
          '<td>' + item.bookings + '</td><td>' + item.cancelled + '</td><td>' + item.booked_hours + ' h</td>' +
          '<td style="min-width:120px">' + MRMS.fmtPercent(item.utilization) +
            '<div class="bar-track mt-8"><div class="bar-fill" style="width:' + Math.min(100, item.utilization * 100) + '%"></div></div></td>' +
          '<td>' + item.avg_attendees + '</td><td>' + MRMS.fmtPercent(item.seat_occupancy) + '</td></tr>';
      }).join('') + '</tbody></table>';
  }

  function renderPeak(data) {
    var busiest = data.busiest || { label: '--', bookings: 0 };
    document.getElementById('peak-summary').textContent = '最忙时段 ' + busiest.label + '（' + busiest.bookings + ' 场）';
    Charts.bar(document.getElementById('chart-peak'), data.items.map(function (item) {
      return { label: item.label.slice(0, 2), value: item.bookings, color: '#0891b2', color2: '#67e8f9' };
    }), { maxBarWidth: 18 });
  }

  function renderTrend(data) {
    var labels = data.items.map(function (item) { return item.period; });
    Charts.line(document.getElementById('chart-trend'), labels, [
      { name: '预订场次', color: '#2563eb', values: data.items.map(function (item) { return item.bookings; }) },
      { name: '占用小时', color: '#f59e0b', values: data.items.map(function (item) { return item.booked_hours; }) }
    ]);
  }

  var STATUS_COLORS = { pending: '#f59e0b', approved: '#16a34a', completed: '#2563eb', cancelled: '#94a3b8', rejected: '#dc2626' };

  function renderStatus(data) {
    Charts.donut(document.getElementById('chart-status'), data.items.map(function (item) {
      return { label: item.name, value: item.count, color: STATUS_COLORS[item.status] || '#94a3b8' };
    }));
    document.getElementById('status-legend').innerHTML = data.items.map(function (item) {
      return '<span class="tag" style="border-left:3px solid ' + (STATUS_COLORS[item.status] || '#94a3b8') + '">' +
        MRMS.escapeHtml(item.name) + ' ' + item.count + '</span>';
    }).join(' ');
  }

  function renderEquipment(data) {
    document.getElementById('equipment-table').innerHTML = '<table><thead><tr><th>设备</th><th>类别</th><th>状态</th><th>安装会议室</th><th>预订引用</th><th>下次维护</th></tr></thead><tbody>' +
      data.items.map(function (item) {
        return '<tr><td>' + MRMS.escapeHtml(item.name) + '</td><td>' + MRMS.escapeHtml(item.category) + '</td>' +
          '<td>' + MRMS.statusTag(item.status) + '</td><td>' + item.rooms_installed + '</td>' +
          '<td>' + item.requests + '</td><td>' + (item.next_maintenance || '--') + '</td></tr>';
      }).join('') + '</tbody></table>';
  }

  function renderDepartments(data) {
    var top = data.items.slice(0, 10);
    Charts.bar(document.getElementById('chart-dept'), top.map(function (item) {
      return { label: item.department, value: item.bookings, color: '#7c3aed', color2: '#c4b5fd' };
    }), { maxBarWidth: 26, showValue: true });
    document.getElementById('dept-table').innerHTML = '<table><thead><tr><th>部门</th><th>预订场次</th><th>占用小时</th></tr></thead><tbody>' +
      data.items.map(function (item) {
        return '<tr><td>' + MRMS.escapeHtml(item.department) + '</td><td>' + item.bookings + '</td><td>' + item.booked_hours + '</td></tr>';
      }).join('') + '</tbody></table>';
  }

  document.getElementById('btn-refresh').addEventListener('click', loadAll);
  document.getElementById('f-granularity').addEventListener('change', loadAll);
  Array.prototype.forEach.call(document.querySelectorAll('[data-range]'), function (button) {
    button.addEventListener('click', function () {
      var days = Number(button.getAttribute('data-range'));
      document.getElementById('f-to').value = MRMS.fmtDate(new Date());
      document.getElementById('f-from').value = MRMS.fmtDate(new Date(Date.now() - (days - 1) * 86400000));
      loadAll();
    });
  });
  window.addEventListener('resize', function () {
    window.clearTimeout(window.__mrmsChartTimer);
    window.__mrmsChartTimer = window.setTimeout(loadAll, 250);
  });

  loadAll();
})();
