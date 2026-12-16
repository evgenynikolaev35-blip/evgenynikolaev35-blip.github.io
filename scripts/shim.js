/* Публичный «Пульс»: чтение зашифрованных данных CRM и очереди заданий.
   Данные лежат в data/*.enc.json, ключ выводится из пароля в браузере.
   Сервер не нужен. При каждом опросе отчёт заново читает файлы данных,
   поэтому открытая страница обновляется автоматически. */
(function () {
  window.__PULSE_STATIC__ = true;
  window.__API_BASE__ = '';

  var decoder = new TextDecoder();
  var encoder = new TextEncoder();
  var crm = null;
  var tasks = null;
  /* ВРЕМЕННО: вход без пароля. Пароль встроен в страницу по указанию владельца 16.12.2026. */
  var password = 'XeIoCaQYWboaonPVzZMXkhp0k6Y6';
  var key = null;
  var keyStamp = null;
  var refreshing = null;

  function b64(value) {
    var raw = atob(value);
    var out = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
    return out;
  }

  function json(body, status) {
    return new Response(JSON.stringify(body), {
      status: status || 200,
      headers: { 'Content-Type': 'application/json; charset=utf-8' }
    });
  }

  async function getJson(path) {
    var response = await fetch(path, { cache: 'no-store' });
    if (!response.ok) throw new Error('data ' + response.status);
    return response.json();
  }

  async function deriveKey(pass, salt, iterations) {
    var base = await crypto.subtle.importKey(
      'raw', encoder.encode(pass), 'PBKDF2', false, ['deriveKey']
    );
    return crypto.subtle.deriveKey(
      { name: 'PBKDF2', salt: salt, iterations: iterations, hash: 'SHA-256' },
      base, { name: 'AES-GCM', length: 256 }, false, ['decrypt']
    );
  }

  async function decryptObject(file, k) {
    var plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64(file.iv) }, k, b64(file.ct));
    return JSON.parse(decoder.decode(plain));
  }

  async function loadData() {
    if (!password) throw new Error('no password');
    var meta = await getJson('data/kdf.json');
    var salt = b64(meta.salt);
    var stamp = Array.prototype.join.call(salt, ',') + ':' + meta.iter;
    if (!key || keyStamp !== stamp) {
      key = await deriveKey(password, salt, meta.iter);
      keyStamp = stamp;
    }
    var ts = Date.now();
    var files = await Promise.all([
      getJson('data/crm.enc.json?ts=' + ts),
      getJson('data/agent-tasks.enc.json?ts=' + ts)
    ]);
    crm = await decryptObject(files[0], key);
    tasks = await decryptObject(files[1], key);
    if (crm && crm.asof) document.title = 'Digital Legacy · Пульс · ' + crm.asof;
  }

  function refresh() {
    if (!refreshing) {
      refreshing = loadData().finally(function () { refreshing = null; });
    }
    return refreshing;
  }

  async function unlock(pass) {
    password = pass;
    key = null;
    keyStamp = null;
    try {
      await loadData();
    } catch (error) {
      password = null;
      key = null;
      keyStamp = null;
      throw error;
    }
  }

  function showLogin() {
    var login = document.getElementById('crmLogin');
    if (login) login.hidden = false;
    var wait = document.getElementById('crmWait');
    if (wait) wait.hidden = true;
    var asof = document.getElementById('crmAsof');
    if (asof) asof.textContent = 'вход по паролю';
  }


  function needsLogin() {
    if (password) return false;
    var hash = (location.hash || '').replace(/^#/, '');
    return !hash || hash.indexOf('overview') === 0 || hash.indexOf('crm') === 0 || hash.indexOf('agent-tasks') === 0;
  }

  function openLogin() {
    if (!needsLogin()) return;
    var tab = document.querySelector('nav.tabs [data-v="crm"]');
    if (tab) tab.click();
    setTimeout(showLogin, 250);
  }

  var readySignaled = false;

  function signalReady() {
    if (window.__C && !readySignaled) {
      readySignaled = true;
      document.dispatchEvent(new CustomEvent('crm:ready'));
    }
  }

  window.addEventListener('load', function () {
    setTimeout(function () {
      openLogin();
      signalReady();
      var tries = 0;
      if (!readySignaled) {
        var timer = setInterval(function () {
          if (window.__C) {
            clearInterval(timer);
            signalReady();
          } else if (++tries > 50) {
            clearInterval(timer);
          }
        }, 300);
      }
    }, 300);
  });

  var nativeFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var parsed = new URL(url, location.href);
    if (parsed.pathname.indexOf('/api/') !== 0) return nativeFetch(input, init);

    var endpoint = parsed.pathname.slice('/api/'.length);
    if (endpoint === 'login') {
      var entered = '';
      try { entered = String(JSON.parse((init && init.body) || '{}').password || ''); } catch (e) {}
      return unlock(entered).then(
        function () { return json({ token: 'static' }); },
        function () { return json({ error: 'Неверный пароль' }, 401); }
      );
    }
    if (endpoint === 'logout') {
      password = null; key = null; keyStamp = null; crm = null; tasks = null;
      return Promise.resolve(json({}));
    }
    if (endpoint === 'crm') {
      if (!password) {
        setTimeout(showLogin, 0);
        return Promise.resolve(json({ error: 'Нужен вход' }, 401));
      }
      return refresh().then(
        function () { return json({ crm: crm, pending: [], warning: '' }); },
        function () {
          if (crm) return json({ crm: crm, pending: [], warning: 'Обновление недоступно, показан последний загруженный снимок.' });
          return json({ error: 'Данные временно недоступны' }, 503);
        }
      );
    }
    if (endpoint === 'agent-tasks') {
      if (!password) return Promise.resolve(json({ error: 'Нужен вход' }, 401));
      return refresh().then(
        function () { return json(tasks); },
        function () { return tasks ? json(tasks) : json({ error: 'Данные временно недоступны' }, 503); }
      );
    }
    return Promise.resolve(json({ error: 'Публичная версия доступна только для чтения' }, 403));
  };
})();
