/* Layout shell, modal dialogs, pagination and small DOM helpers. */
var UI = (function () {
  var NAV = [
    { group: '工作台', items: [
      { key: 'dashboard', href: 'index.html', label: '首页概览', icon: '\u25A6' },
      { key: 'rooms', href: 'rooms.html', label: '会议室列表', icon: '\u25A4' },
      { key: 'booking', href: 'booking.html', label: '在线预订', icon: '\u002B' },
      { key: 'my', href: 'my-bookings.html', label: '我的预订', icon: '\u2261' },
      { key: 'notifications', href: 'notifications.html', label: '通知中心', icon: '\u2637', badge: true }
    ] },
    { group: '管理', adminOnly: true, items: [
      { key: 'approvals', href: 'admin.html#approvals', label: '预订审批', icon: '\u2714', badge: 'pending' },
      { key: 'admin', href: 'admin.html', label: '资源与用户管理', icon: '\u2699' },
      { key: 'stats', href: 'stats.html', label: '统计与分析', icon: '\u2197' }
    ] }
  ];

  function el(html) {
    var template = document.createElement('template');
    template.innerHTML = String(html).trim();
    return template.content.firstElementChild;
  }

  function badgeState() {
    return window.__mrmsBadges || {};
  }

  function renderSidebar(active) {
    var host = document.getElementById('sidebar');
    if (!host) return;
    var user = MRMS.state.user || { role: 'visitor', full_name: '未登录' };
    var html = '<div class="brand"><div class="logo">MR</div><div class="brand-text">会议室管理<span>Meeting Room System</span></div></div>';
    var badges = badgeState();
    NAV.forEach(function (section) {
      if (section.adminOnly && user.role !== 'admin') return;
      html += '<div class="nav-group">' + section.group + '</div>';
      section.items.forEach(function (item) {
        var cls = 'nav-item' + (item.key === active ? ' active' : '');
        html += '<a class="' + cls + '" href="' + item.href + '">' +
          '<span class="ico">' + item.icon + '</span><span>' + item.label + '</span>';
        var count = item.badge ? (item.badge === true ? badges.unread : badges.pending) : 0;
        if (count) html += '<span class="badge-count" data-badge="' + item.key + '">' + count + '</span>';
        html += '</a>';
      });
    });
    html += '<div class="sidebar-foot">v' + ((MRMS.state.config && MRMS.state.config.version) || '1.0.0') +
      '<br>' + MRMS.escapeHtml(user.full_name || '') + ' · ' + roleLabel(user.role) + '</div>';
    host.innerHTML = html;
  }

  function roleLabel(role) {
    return role === 'admin' ? '管理员' : (role === 'employee' ? '员工' : (role === 'visitor' ? '访客' : role || '--'));
  }

  function renderTopbar(title, subtitle) {
    var host = document.getElementById('topbar');
    if (!host) return;
    var user = MRMS.state.user || { full_name: '未登录', role: 'visitor' };
    host.innerHTML =
      '<div><div class="page-title">' + MRMS.escapeHtml(title) + '</div>' +
      (subtitle ? '<div class="muted" style="font-size:12px">' + MRMS.escapeHtml(subtitle) + '</div>' : '') + '</div>' +
      '<div class="spacer"></div>' +
      '<div class="bell"><button class="btn sm" id="btn-bell" type="button">\u2637 通知 <span class="dot" id="bell-count" style="display:none">0</span></button></div>' +
      '<span class="tag blue">' + MRMS.escapeHtml(roleLabel(user.role)) + '</span>' +
      '<span class="muted">' + MRMS.escapeHtml(user.full_name || '') + '</span>' +
      '<a class="btn sm" href="index.html">首页</a>' +
      '<button class="btn sm" id="btn-logout" type="button">退出</button>';

    var logout = document.getElementById('btn-logout');
    if (logout) {
      logout.addEventListener('click', function () {
        MRMS.clearSession();
        window.location.href = 'login.html';
      });
    }
    var bell = document.getElementById('btn-bell');
    if (bell) bell.addEventListener('click', toggleNotifications);
    refreshBadges();
  }

  function refreshBadges() {
    if (!MRMS.state.token) return;
    MRMS.get('/notifications/unread-count').then(function (data) {
      setBadge('unread', data.unread || 0);
    }).catch(function () { /* silent */ });
    if (MRMS.isAdmin()) {
      MRMS.get('/bookings/pending').then(function (items) {
        setBadge('pending', items.length || 0);
      }).catch(function () { /* silent */ });
    }
  }

  function setBadge(key, value) {
    window.__mrmsBadges = window.__mrmsBadges || {};
    window.__mrmsBadges[key] = value;
    var dot = document.getElementById('bell-count');
    if (key === 'unread' && dot) {
      dot.textContent = value;
      dot.style.display = value ? 'inline-block' : 'none';
    }
    var node = document.querySelector('[data-badge="' + (key === 'pending' ? 'approvals' : 'notifications') + '"]');
    if (key === 'unread' && node) { node.textContent = value; node.style.display = value ? 'inline-block' : 'none'; }
  }

  var notifPanel = null;
  function toggleNotifications() {
    if (notifPanel) { closeNotifications(); return; }
    notifPanel = el('<div class="notif-panel"><div class="notif-head"><strong>通知中心</strong>' +
      '<span class="spacer" style="flex:1"></span>' +
      '<button class="btn sm ghost" id="notif-readall" type="button">全部已读</button></div>' +
      '<div class="notif-list" id="notif-list"><div class="loading">加载中...</div></div>' +
      '<div class="notif-head" style="border-top:1px solid var(--line);border-bottom:0">' +
      '<a href="notifications.html">查看全部通知</a></div></div>');
    document.querySelector('.bell').appendChild(notifPanel);
    loadNotifications();
    document.getElementById('notif-readall').addEventListener('click', function () {
      MRMS.post('/notifications/read-all').then(function () {
        MRMS.toast('已全部标记为已读', 'ok');
        refreshBadges();
        closeNotifications();
      });
    });
  }

  function closeNotifications() {
    if (notifPanel && notifPanel.parentNode) notifPanel.parentNode.removeChild(notifPanel);
    notifPanel = null;
  }

  function loadNotifications() {
    var list = document.getElementById('notif-list');
    if (!list) return;
    MRMS.get('/notifications', { limit: 12 }).then(function (page) {
      if (!page.items.length) {
        list.innerHTML = '<div class="empty">暂无通知</div>';
        return;
      }
      list.innerHTML = page.items.map(function (item) {
        return '<div class="notif-item ' + (item.status === 'read' ? '' : 'unread') + '" data-id="' + item.id + '">' +
          '<div class="nt">' + MRMS.escapeHtml(item.title) + '</div>' +
          '<div class="nc">' + MRMS.escapeHtml(item.content).slice(0, 160) + '</div>' +
          '<div class="nd">' + MRMS.fromNow(item.created_at) + ' · ' + MRMS.fmtDateTime(item.created_at) + '</div></div>';
      }).join('');
      Array.prototype.forEach.call(list.querySelectorAll('.notif-item'), function (node) {
        node.addEventListener('click', function () {
          MRMS.post('/notifications/' + node.getAttribute('data-id') + '/read').then(function () {
            refreshBadges();
            node.classList.remove('unread');
          });
        });
      });
    }).catch(function (err) {
      list.innerHTML = '<div class="empty">' + MRMS.escapeHtml(err.message) + '</div>';
    });
  }

  function initShell(active, title, subtitle) {
    renderSidebar(active);
    renderTopbar(title, subtitle);
    document.addEventListener('click', function (event) {
      if (notifPanel && !notifPanel.contains(event.target) && event.target.id !== 'btn-bell') closeNotifications();
    });
  }

  /* ---------- modal ---------- */
  function modal(options) {
    var mask = el('<div class="modal-mask"><div class="modal ' + (options.wide ? 'wide' : '') + '">' +
      '<div class="modal-head"><h3>' + MRMS.escapeHtml(options.title || '') + '</h3>' +
      '<button class="btn sm ghost" data-close="1" type="button">\u2715</button></div>' +
      '<div class="modal-body"></div>' +
      '<div class="modal-foot"></div></div></div>');
    var body = mask.querySelector('.modal-body');
    var foot = mask.querySelector('.modal-foot');
    if (typeof options.body === 'string') body.innerHTML = options.body;
    else if (options.body) body.appendChild(options.body);

    (options.buttons || []).forEach(function (spec) {
      var button = el('<button class="btn ' + (spec.kind || '') + '" type="button">' + MRMS.escapeHtml(spec.label) + '</button>');
      button.addEventListener('click', function () {
        if (spec.onClick) spec.onClick(api(), function () { close(); });
        else close();
      });
      foot.appendChild(button);
    });
    if (!(options.buttons || []).length) foot.style.display = 'none';

    function close() {
      if (mask.parentNode) mask.parentNode.removeChild(mask);
      document.removeEventListener('keydown', onKey);
    }
    function onKey(event) { if (event.key === 'Escape') close(); }

    mask.addEventListener('click', function (event) {
      if (event.target === mask && options.dismissable !== false) close();
    });
    Array.prototype.forEach.call(mask.querySelectorAll('[data-close]'), function (node) {
      node.addEventListener('click', close);
    });
    document.addEventListener('keydown', onKey);
    document.body.appendChild(mask);

    function api() {
      return {
        root: mask,
        body: body,
        foot: foot,
        close: close,
        setBusy: function (busy) {
          Array.prototype.forEach.call(foot.querySelectorAll('.btn'), function (b) { b.disabled = busy; });
        }
      };
    }
    return api();
  }

  function confirmDialog(title, message, confirmLabel) {
    return new Promise(function (resolve) {
      var dialog = modal({
        title: title,
        body: '<p>' + MRMS.escapeHtml(message) + '</p>',
        buttons: [
          { label: '取消', onClick: function (ctx, close) { close(); resolve(false); } },
          { label: confirmLabel || '确定', kind: 'danger', onClick: function (ctx, close) { close(); resolve(true); } }
        ]
      });
      dialog.root.addEventListener('click', function (event) {
        if (event.target === dialog.root) resolve(false);
      });
    });
  }

  function renderPager(host, page, size, total, onPage) {
    if (!host) return;
    var pages = Math.max(1, Math.ceil(total / size));
    host.innerHTML = '<span class="muted">共 ' + total + ' 条，第 ' + page + '/' + pages + ' 页</span>' +
      '<button class="btn sm" data-page="prev" ' + (page <= 1 ? 'disabled' : '') + ' type="button">上一页</button>' +
      '<button class="btn sm" data-page="next" ' + (page >= pages ? 'disabled' : '') + ' type="button">下一页</button>';
    Array.prototype.forEach.call(host.querySelectorAll('button'), function (button) {
      button.addEventListener('click', function () {
        var target = button.getAttribute('data-page') === 'prev' ? page - 1 : page + 1;
        if (target < 1 || target > pages) return;
        onPage(target);
      });
    });
  }

  function options(list, selected, valueKey, labelKey) {
    return list.map(function (item) {
      var value = valueKey ? item[valueKey] : item;
      var label = labelKey ? item[labelKey] : item;
      return '<option value="' + MRMS.escapeHtml(value) + '"' + (String(value) === String(selected) ? ' selected' : '') + '>' +
        MRMS.escapeHtml(label) + '</option>';
    }).join('');
  }

  function roomOptionLabel(room) {
    return room.name + '（' + (room.building || '') + (room.floor || '') + ' · ' + room.capacity + '人）';
  }

  function empty(text, hint) {
    return '<div class="empty"><div class="big">\u25A1</div><div>' + MRMS.escapeHtml(text) + '</div>' +
      (hint ? '<div class="muted mt-8">' + MRMS.escapeHtml(hint) + '</div>' : '') + '</div>';
  }

  return {
    initShell: initShell, modal: modal, confirmDialog: confirmDialog, renderPager: renderPager,
    el: el, options: options, roomOptionLabel: roomOptionLabel, empty: empty,
    refreshBadges: refreshBadges, roleLabel: roleLabel
  };
})();
