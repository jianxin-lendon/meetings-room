/* Shared API client, session store and formatting helpers. */
var MRMS = (function () {
  var API_BASE = (window.location.protocol === 'file:') ? 'http://127.0.0.1:8000/api' : '/api';
  var TOKEN_KEY = 'mrms_token';
  var USER_KEY = 'mrms_user';
  var state = { token: null, user: null, config: null };

  try {
    state.token = window.localStorage.getItem(TOKEN_KEY) || null;
    state.user = JSON.parse(window.localStorage.getItem(USER_KEY) || 'null');
  } catch (err) {
    state.token = null;
    state.user = null;
  }

  function setSession(token, user) {
    state.token = token;
    state.user = user;
    try {
      window.localStorage.setItem(TOKEN_KEY, token);
      window.localStorage.setItem(USER_KEY, JSON.stringify(user));
    } catch (err) { /* storage disabled */ }
  }

  function clearSession() {
    state.token = null;
    state.user = null;
    try {
      window.localStorage.removeItem(TOKEN_KEY);
      window.localStorage.removeItem(USER_KEY);
    } catch (err) { /* ignore */ }
  }

  function query(params) {
    if (!params) return '';
    var parts = [];
    Object.keys(params).forEach(function (key) {
      var value = params[key];
      if (value === null || value === undefined || value === '') return;
      if (Array.isArray(value)) {
        value.forEach(function (item) { parts.push(encodeURIComponent(key) + '=' + encodeURIComponent(item)); });
      } else {
        parts.push(encodeURIComponent(key) + '=' + encodeURIComponent(value));
      }
    });
    return parts.length ? '?' + parts.join('&') : '';
  }

  function request(method, path, body, params) {
    var options = { method: method, headers: {} };
    if (state.token) options.headers.Authorization = 'Bearer ' + state.token;
    if (body !== undefined && body !== null) {
      options.headers['Content-Type'] = 'application/json';
      options.body = JSON.stringify(body);
    }
    return window.fetch(API_BASE + path + query(params), options).then(function (res) {
      var contentType = res.headers.get('content-type') || '';
      var parse = contentType.indexOf('application/json') >= 0 ? res.json() : res.text();
      return parse.then(function (payload) {
        if (res.ok) return payload;
        if (res.status === 401) {
          clearSession();
          if (window.location.pathname.indexOf('login.html') < 0) {
            window.location.href = 'login.html?expired=1';
          }
        }
        var message = (payload && payload.detail) ? payload.detail : ('请求失败（' + res.status + '）');
        if (payload && payload.extra && payload.extra.conflicts) message += '（冲突 ' + payload.extra.conflicts.length + ' 项）';
        var error = new Error(message);
        error.status = res.status;
        error.code = payload && payload.code;
        error.payload = payload;
        throw error;
      });
    });
  }

  /* ---------- formatting ---------- */
  function pad(value) { return (value < 10 ? '0' : '') + value; }

  function toDate(input) {
    if (!input) return null;
    if (input instanceof Date) return input;
    var text = String(input);
    var parsed = new Date(text);
    if (isNaN(parsed.getTime())) {
      parsed = new Date(text.replace(' ', 'T'));
    }
    return isNaN(parsed.getTime()) ? null : parsed;
  }

  function fmtDate(input) {
    var d = toDate(input);
    if (!d) return '--';
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function fmtTime(input) {
    var d = toDate(input);
    if (!d) return '--';
    return pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  function fmtDateTime(input) {
    var d = toDate(input);
    if (!d) return '--';
    return fmtDate(d) + ' ' + fmtTime(d);
  }

  function fmtRange(start, end) {
    var s = toDate(start), e = toDate(end);
    if (!s || !e) return '--';
    if (fmtDate(s) === fmtDate(e)) return fmtDate(s) + ' ' + fmtTime(s) + ' - ' + fmtTime(e);
    return fmtDateTime(s) + ' - ' + fmtDateTime(e);
  }

  function fmtMinutes(total) {
    var minutes = Math.round(total || 0);
    var hours = Math.floor(minutes / 60);
    var rest = minutes % 60;
    if (hours && rest) return hours + ' 小时 ' + rest + ' 分';
    if (hours) return hours + ' 小时';
    return rest + ' 分钟';
  }

  function fmtPercent(value) {
    return (Math.round((value || 0) * 1000) / 10).toFixed(1) + '%';
  }

  function todayStr() { return fmtDate(new Date()); }

  function isoLocal(date) {
    var d = toDate(date);
    return fmtDate(d) + 'T' + fmtTime(d);
  }

  function fromNow(input) {
    var d = toDate(input);
    if (!d) return '';
    var diff = Math.round((d.getTime() - Date.now()) / 60000);
    var abs = Math.abs(diff);
    var text = abs < 60 ? (abs + ' 分钟') : (abs < 1440 ? (Math.round(abs / 60) + ' 小时') : (Math.round(abs / 1440) + ' 天'));
    return diff >= 0 ? (text + '后') : (text + '前');
  }

  function escapeHtml(text) {
    return String(text === null || text === undefined ? '' : text)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  var STATUS = {
    pending:   { label: '待审批', cls: 'amber' },
    approved:  { label: '已确认', cls: 'green' },
    rejected:  { label: '已拒绝', cls: 'red' },
    cancelled: { label: '已取消', cls: 'grey' },
    completed: { label: '已完成', cls: 'blue' },
    available: { label: '可预订', cls: 'green' },
    maintenance: { label: '维护中', cls: 'amber' },
    disabled:  { label: '已停用', cls: 'grey' },
    normal:    { label: '正常', cls: 'green' },
    broken:    { label: '故障', cls: 'red' },
    retired:   { label: '已报废', cls: 'grey' }
  };

  function statusLabel(code) { return (STATUS[code] && STATUS[code].label) || code || '--'; }
  function statusClass(code) { return (STATUS[code] && STATUS[code].cls) || 'grey'; }
  function statusTag(code) {
    return '<span class="tag ' + statusClass(code) + '">' + escapeHtml(statusLabel(code)) + '</span>';
  }

  var ROOM_TYPES = {
    small: '小型洽谈室', medium: '中型会议室', large: '大型会议室',
    training: '培训室', hall: '多功能厅', booth: '电话间', board: '董事会议室'
  };
  function roomTypeLabel(code) { return ROOM_TYPES[code] || code || '会议室'; }

  /* ---------- toast ---------- */
  var toastHost = null;
  function toast(message, kind, timeout) {
    if (!toastHost) {
      toastHost = document.createElement('div');
      toastHost.className = 'toast-host';
      document.body.appendChild(toastHost);
    }
    var node = document.createElement('div');
    node.className = 'toast ' + (kind || '');
    node.textContent = message;
    toastHost.appendChild(node);
    window.setTimeout(function () {
      node.style.opacity = '0';
      window.setTimeout(function () { if (node.parentNode) node.parentNode.removeChild(node); }, 220);
    }, timeout || (kind === 'error' ? 5200 : 3200));
  }

  function requireLogin() {
    if (!state.token) {
      window.location.href = 'login.html';
      return false;
    }
    return true;
  }

  function isAdmin() { return !!state.user && state.user.role === 'admin'; }
  function can(permission) {
    if (!state.user) return false;
    if (permission === 'room.manage') return state.user.role === 'admin';
    if (permission === 'stats.view') return state.user.role === 'admin';
    if (permission === 'user.manage') return state.user.role === 'admin';
    return true;
  }

  return {
    API_BASE: API_BASE,
    state: state,
    setSession: setSession,
    clearSession: clearSession,
    request: request,
    get: function (path, params) { return request('GET', path, null, params); },
    post: function (path, body, params) { return request('POST', path, body, params); },
    patch: function (path, body) { return request('PATCH', path, body); },
    put: function (path, body) { return request('PUT', path, body); },
    del: function (path) { return request('DELETE', path); },
    fmtDate: fmtDate, fmtTime: fmtTime, fmtDateTime: fmtDateTime, fmtRange: fmtRange,
    fmtMinutes: fmtMinutes, fmtPercent: fmtPercent, todayStr: todayStr, isoLocal: isoLocal,
    fromNow: fromNow, escapeHtml: escapeHtml, statusLabel: statusLabel, statusClass: statusClass,
    statusTag: statusTag, roomTypeLabel: roomTypeLabel, toast: toast, requireLogin: requireLogin,
    isAdmin: isAdmin, can: can, pad: pad
  };
})();
