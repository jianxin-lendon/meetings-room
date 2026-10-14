/* My bookings: list, detail, edit, cancel. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('my', '我的预订', '查看、修改与取消预订');
  var state = { page: 1, size: 10 };
  if (!MRMS.isAdmin()) {
    var scopeSelect = document.getElementById('f-scope');
    scopeSelect.options[1].disabled = true;
    scopeSelect.title = '仅管理员可查看全部预订';
  }

  function load(page) {
    state.page = page || 1;
    var host = document.getElementById('bookings-table');
    host.innerHTML = '<div class="loading">加载中...</div>';
    MRMS.get('/bookings', {
      scope: document.getElementById('f-scope').value,
      status: document.getElementById('f-status').value || null,
      date_from: document.getElementById('f-from').value || null,
      date_to: document.getElementById('f-to').value || null,
      keyword: document.getElementById('f-keyword').value.trim() || null,
      page: state.page,
      size: state.size,
      order: 'desc'
    }).then(function (result) {
      document.getElementById('list-summary').textContent = '共 ' + result.total + ' 条';
      if (!result.items.length) {
        host.innerHTML = UI.empty('没有找到预订记录');
        document.getElementById('booking-pager').innerHTML = '';
        return;
      }
      host.innerHTML = '<table><thead><tr><th>预订号</th><th>会议主题</th><th>会议室</th><th>时间</th><th>人数</th><th>状态</th><th>提醒</th><th class="right">操作</th></tr></thead><tbody>' +
        result.items.map(function (item) {
          return '<tr><td class="mono">' + MRMS.escapeHtml(item.code) + '</td>' +
            '<td>' + MRMS.escapeHtml(item.title) + (item.equipment.length ? '<br><small class="muted">设备：' + MRMS.escapeHtml(item.equipment.map(function (e) { return e.name; }).join('、')) + '</small>' : '') + '</td>' +
            '<td>' + MRMS.escapeHtml(item.room_name) + '<br><small class="muted">' + MRMS.escapeHtml(item.room_location || '') + '</small></td>' +
            '<td class="nowrap">' + MRMS.fmtRange(item.start_time, item.end_time) + '</td>' +
            '<td>' + item.attendees + '</td>' +
            '<td>' + MRMS.statusTag(item.status) + (item.decision_note ? '<br><small class="muted">' + MRMS.escapeHtml(item.decision_note) + '</small>' : '') + '</td>' +
            '<td>' + (item.reminder_minutes ? (item.reminder_minutes + ' 分钟前') : '不提醒') + (item.reminder_sent_at ? '<br><small class="muted">已发送</small>' : '') + '</td>' +
            '<td class="right nowrap">' +
              '<button class="btn sm" data-detail="' + item.id + '" type="button">详情</button> ' +
              ((item.status === 'pending' || item.status === 'approved') ? '<button class="btn sm" data-edit="' + item.id + '" type="button">修改</button> ' : '') +
              ((item.status === 'pending' || item.status === 'approved') ? '<button class="btn sm danger" data-cancel="' + item.id + '" type="button">取消</button>' : '') +
            '</td></tr>';
        }).join('') + '</tbody></table>';
      UI.renderPager(document.getElementById('booking-pager'), result.page, result.size, result.total, load);
      bindActions(result.items);
    }).catch(function (err) {
      host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
    });
  }

  function bindActions(items) {
    Array.prototype.forEach.call(document.querySelectorAll('[data-detail]'), function (button) {
      button.addEventListener('click', function () {
        var item = find(items, button.getAttribute('data-detail'));
        if (item) showDetail(item);
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-edit]'), function (button) {
      button.addEventListener('click', function () {
        var item = find(items, button.getAttribute('data-edit'));
        if (item) showEdit(item);
      });
    });
    Array.prototype.forEach.call(document.querySelectorAll('[data-cancel]'), function (button) {
      button.addEventListener('click', function () {
        var item = find(items, button.getAttribute('data-cancel'));
        if (item) showCancel(item);
      });
    });
  }

  function find(items, id) {
    return items.filter(function (item) { return String(item.id) === String(id); })[0];
  }

  function showDetail(item) {
    UI.modal({
      title: '预订详情 ' + item.code,
      body: '<table><tbody>' +
        '<tr><th>会议主题</th><td>' + MRMS.escapeHtml(item.title) + '</td></tr>' +
        '<tr><th>用途</th><td>' + MRMS.escapeHtml(item.purpose || '--') + '</td></tr>' +
        '<tr><th>会议室</th><td>' + MRMS.escapeHtml(item.room_name) + '（' + MRMS.escapeHtml(item.room_location || '') + '）</td></tr>' +
        '<tr><th>时间</th><td>' + MRMS.fmtRange(item.start_time, item.end_time) + '</td></tr>' +
        '<tr><th>人数</th><td>' + item.attendees + '</td></tr>' +
        '<tr><th>预订人</th><td>' + MRMS.escapeHtml(item.user_name) + (item.user_department ? '（' + MRMS.escapeHtml(item.user_department) + '）' : '') + '</td></tr>' +
        '<tr><th>联系电话</th><td>' + MRMS.escapeHtml(item.contact_phone || '--') + '</td></tr>' +
        '<tr><th>设备需求</th><td>' + (item.equipment.length ? MRMS.escapeHtml(item.equipment.map(function (e) { return e.name; }).join('、')) : '无') + '</td></tr>' +
        '<tr><th>提醒</th><td>' + (item.reminder_minutes ? ('会前 ' + item.reminder_minutes + ' 分钟') : '不提醒') + ' · ' + MRMS.escapeHtml((item.remind_channels || []).join(' / ')) + '</td></tr>' +
        '<tr><th>状态</th><td>' + MRMS.statusTag(item.status) + '</td></tr>' +
        '<tr><th>备注</th><td>' + MRMS.escapeHtml(item.note || '--') + '</td></tr>' +
        (item.cancel_reason ? '<tr><th>取消原因</th><td>' + MRMS.escapeHtml(item.cancel_reason) + '</td></tr>' : '') +
        '<tr><th>创建时间</th><td>' + MRMS.fmtDateTime(item.created_at) + '</td></tr>' +
        '</tbody></table>',
      buttons: [{ label: '关闭', kind: 'primary', onClick: function (ctx, close) { close(); } }]
    });
  }

  function showEdit(item) {
    var date = MRMS.fmtDate(item.start_time);
    var dialog = UI.modal({
      title: '修改预订 ' + item.code,
      body:
        '<div id="edit-alert"></div>' +
        '<label class="field"><span>会议主题</span><input id="e-title" value="' + MRMS.escapeHtml(item.title) + '"></label>' +
        '<div class="grid cols-2">' +
        '<label class="field"><span>日期</span><input type="date" id="e-date" value="' + date + '"></label>' +
        '<label class="field"><span>参会人数</span><input type="number" id="e-attendees" min="1" value="' + item.attendees + '"></label>' +
        '<label class="field"><span>开始时间</span><input type="time" id="e-start" value="' + MRMS.fmtTime(item.start_time) + '"></label>' +
        '<label class="field"><span>结束时间</span><input type="time" id="e-end" value="' + MRMS.fmtTime(item.end_time) + '"></label>' +
        '</div>' +
        '<label class="field"><span>会前提醒</span><select id="e-reminder">' +
        UI.options([{ v: 0, t: '不提醒' }, { v: 5, t: '提前 5 分钟' }, { v: 10, t: '提前 10 分钟' }, { v: 15, t: '提前 15 分钟' }, { v: 30, t: '提前 30 分钟' }, { v: 60, t: '提前 1 小时' }].map(function (o) { return { v: o.v, t: o.t }; }), item.reminder_minutes, 'v', 't') +
        '</select></label>' +
        '<label class="field"><span>备注</span><textarea id="e-note">' + MRMS.escapeHtml(item.note || '') + '</textarea></label>' +
        '<div class="alert info">修改时间后系统会重新检测冲突；需审批的会议室会回到待审批状态。</div>',
      buttons: [
        { label: '取消', onClick: function (ctx, close) { close(); } },
        { label: '保存修改', kind: 'primary', onClick: function (ctx, close) {
          var payload = {
            title: ctx.body.querySelector('#e-title').value.trim(),
            attendees: Number(ctx.body.querySelector('#e-attendees').value || 1),
            start_time: ctx.body.querySelector('#e-date').value + 'T' + ctx.body.querySelector('#e-start').value,
            end_time: ctx.body.querySelector('#e-date').value + 'T' + ctx.body.querySelector('#e-end').value,
            reminder_minutes: Number(ctx.body.querySelector('#e-reminder').value),
            note: ctx.body.querySelector('#e-note').value.trim()
          };
          ctx.setBusy(true);
          MRMS.patch('/bookings/' + item.id, payload).then(function () {
            close();
            MRMS.toast('预订已更新，变更通知已发送', 'ok');
            load(state.page);
          }).catch(function (err) {
            ctx.setBusy(false);
            ctx.body.querySelector('#edit-alert').innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
          });
        } }
      ]
    });
    void dialog;
  }

  function showCancel(item) {
    UI.modal({
      title: '取消预订',
      body: '<div class="alert warn">将取消「' + MRMS.escapeHtml(item.title) + '」（' + MRMS.fmtRange(item.start_time, item.end_time) + '）。</div>' +
        '<label class="field"><span>取消原因</span><textarea id="c-reason" placeholder="将同步通知预订人与管理员"></textarea></label>',
      buttons: [
        { label: '返回', onClick: function (ctx, close) { close(); } },
        { label: '确认取消', kind: 'danger', onClick: function (ctx, close) {
          var reason = ctx.body.querySelector('#c-reason').value.trim();
          ctx.setBusy(true);
          MRMS.post('/bookings/' + item.id + '/cancel', { reason: reason }).then(function () {
            close();
            MRMS.toast('预订已取消，通知已发送', 'ok');
            load(state.page);
          }).catch(function (err) {
            ctx.setBusy(false);
            MRMS.toast(err.message, 'error');
          });
        } }
      ]
    });
  }

  document.getElementById('btn-search').addEventListener('click', function () { load(1); });
  document.getElementById('f-keyword').addEventListener('keydown', function (event) {
    if (event.key === 'Enter') load(1);
  });
  load(1);
})();
