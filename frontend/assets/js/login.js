/* Login / registration page. */
(function () {
  var tabLogin = document.getElementById('tab-login');
  var tabRegister = document.getElementById('tab-register');
  var formLogin = document.getElementById('form-login');
  var formRegister = document.getElementById('form-register');
  var alertHost = document.getElementById('alert-host');

  function showAlert(message, kind) {
    alertHost.innerHTML = '<div class="alert ' + (kind || 'error') + '">' + MRMS.escapeHtml(message) + '</div>';
  }

  function switchTab(register) {
    tabLogin.classList.toggle('active', !register);
    tabRegister.classList.toggle('active', register);
    formLogin.style.display = register ? 'none' : 'block';
    formRegister.style.display = register ? 'block' : 'none';
    alertHost.innerHTML = '';
  }

  tabLogin.addEventListener('click', function () { switchTab(false); });
  tabRegister.addEventListener('click', function () { switchTab(true); });

  var params = new URLSearchParams(window.location.search);
  if (params.get('expired')) showAlert('登录状态已过期，请重新登录', 'warn');
  if (params.get('registered')) showAlert('注册成功，请登录', 'ok');

  if (MRMS.state.token) {
    window.location.href = 'index.html';
  }

  formLogin.addEventListener('submit', function (event) {
    event.preventDefault();
    var button = document.getElementById('btn-login');
    button.disabled = true;
    MRMS.post('/auth/login', {
      username: document.getElementById('login-username').value.trim(),
      password: document.getElementById('login-password').value
    }).then(function (data) {
      MRMS.setSession(data.access_token, data.user);
      MRMS.toast('欢迎回来，' + data.user.full_name, 'ok');
      window.location.href = 'index.html';
    }).catch(function (err) {
      showAlert(err.message);
      button.disabled = false;
    });
  });

  formRegister.addEventListener('submit', function (event) {
    event.preventDefault();
    var button = document.getElementById('btn-register');
    button.disabled = true;
    MRMS.post('/auth/register', {
      username: document.getElementById('reg-username').value.trim(),
      full_name: document.getElementById('reg-fullname').value.trim(),
      email: document.getElementById('reg-email').value.trim(),
      phone: document.getElementById('reg-phone').value.trim() || null,
      department: document.getElementById('reg-department').value.trim() || null,
      role: document.getElementById('reg-role').value,
      password: document.getElementById('reg-password').value
    }).then(function (data) {
      MRMS.setSession(data.access_token, data.user);
      MRMS.toast('注册成功', 'ok');
      window.location.href = 'index.html';
    }).catch(function (err) {
      showAlert(err.message);
      button.disabled = false;
    });
  });

  MRMS.get('/config').then(function (config) {
    MRMS.state.config = config;
    var accounts = config.demo_accounts || [];
    if (!accounts.length) return;
    document.getElementById('demo-accounts').innerHTML = '演示账号：' + accounts.map(function (item) {
      return '<button class="btn sm ghost" data-user="' + MRMS.escapeHtml(item.username) +
        '" data-pass="' + MRMS.escapeHtml(item.password) + '" type="button">' + MRMS.escapeHtml(item.username) +
        ' / ' + MRMS.escapeHtml(item.password) + '</button>';
    }).join(' ');
    Array.prototype.forEach.call(document.querySelectorAll('#demo-accounts button'), function (button) {
      button.addEventListener('click', function () {
        document.getElementById('login-username').value = button.getAttribute('data-user');
        document.getElementById('login-password').value = button.getAttribute('data-pass');
      });
    });
  }).catch(function () { /* offline */ });
})();
