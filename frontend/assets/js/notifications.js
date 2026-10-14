/* Notification centre page. */
(function () {
  if (!MRMS.requireLogin()) return;
  UI.initShell('notifications', '通知中心', '预订确认、变更通知与会前提醒');
  var state = { page: 1, size: 15 };

  var TYPE_LABEL = {
    booking_created: '预订创建', booking_updated: '预订变更', booking_cancelled: '预订取消',
    booking_approved: '审批通过', booking_rejected: '审批拒绝', meeting_reminder: '会议提醒',
    equipment_maintenance: '设备维护', system: '系统通知'
  };

  function load(page) {
    state.page = page || 1;
    var host = document.getElementById('notif-list');
    host.innerHTML = '<div class="loading">加载中...</div>';
    MRMS.get('/notifications', {
      unread_only: document.getElementById('f-unread').checked || null,
      page: state.page,
      limit: state.size
    }).then(function (result) {
      if (!result.items.length) {
        host.innerHTML = UI.empty('暂无通知', '预订确认、变更与会前提醒都会出现在这里');
        document.getElementById('notif-pager').innerHTML = '';
        return;
      }
      host.innerHTML = result.items.map(function (item) {
        return '<div class="row" style="padding:12px 8px;border-bottom:1px solid #f1f5f9;align-items:flex-start">' +
          '<span class="tag ' + (item.status === 'read' ? 'grey' : 'blue') + '">' + MRMS.escapeHtml(TYPE_LABEL[item.type] || item.type) + '</span>' +
          '<div style="flex:1;min-width:0">' +
            '<div style="font-weight:600">' + MRMS.escapeHtml(item.title) + '</div>' +
            '<div class="muted" style="white-space:pre-wrap;font-size:12.5px">' + MRMS.escapeHtml(item.content) + '</div>' +
            '<div class="muted" style="font-size:11.5px">' + MRMS.fmtDateTime(item.created_at) + ' · ' + MRMS.fromNow(item.created_at) + '</div>' +
          '</div>' +
          (item.status === 'read' ? '' : '<button class="btn sm" data-read="' + item.id + '" type="button">标记已读</button>') +
          (item.booking_id ? '<a class="btn sm" href="my-bookings.html" type="button">查看预订</a>' : '') +
        '</div>';
      }).join('');
      UI.renderPager(document.getElementById('notif-pager'), result.page, result.size, result.total, load);
      Array.prototype.forEach.call(host.querySelectorAll('[data-read]'), function (button) {
        button.addEventListener('click', function () {
          MRMS.post('/notifications/' + button.getAttribute('data-read') + '/read').then(function () {
            MRMS.refreshBadges();
            load(state.page);
          });
        });
      });
      MRMS.refreshBadges();
    }).catch(function (err) {
      host.innerHTML = '<div class="alert error">' + MRMS.escapeHtml(err.message) + '</div>';
    });
  }

  document.getElementById('f-unread').addEventListener('change', function () { load(1); });
  document.getElementById('btn-readall').addEventListener('click', function () {
    MRMS.post('/notifications/read-all').then(function (result) {
      MRMS.toast('已标记 ' + result.updated + ' 条通知为已读', 'ok');
      MRMS.refreshBadges();
      load(1);
    });
  });
  document.getElementById('btn-test').addEventListener('click', function () {
    MRMS.post('/notifications/test').then(function (result) {
      MRMS.toast('测试通知已发送（外部通道投递 ' + result.delivered + ' 条）', 'ok');
      load(1);
    }).catch(function (err) { MRMS.toast(err.message, 'error'); });
  });

  load(1);
})();
