/* Публичный «Пульс»: чтение зашифрованных данных CRM и очереди заданий.
   Данные лежат в data/*.enc.json, ключ выводится из пароля в браузере.
   Сервер не нужен. Подключается в начало <body> при публикации. */
(function () {
  window.__PULSE_STATIC__ = true;
  window.__API_BASE__ = '';

  var decoder = new TextDecoder();
  var encoder = new TextEncoder();
  var crm = null;
  var tasks = null;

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

  async function deriveKey(password, salt, iterations) {
    var base = await crypto.subtle.importKey(
      'raw', encoder.encode(password), 'PBKDF2', false, ['deriveKey']
    );
    return crypto.subtle.deriveKey(
      { name: 'PBKDF2', salt: salt, iterations: iterations, hash: 'SHA-256' },
      base, { name: 'AES-GCM', length: 256 }, false, ['decrypt']
    );
  }

  async function decryptFile(path, key) {
    var file = await getJson(path);
    var plain = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: b64(file.iv) }, key, b64(file.ct));
    return JSON.parse(decoder.decode(plain));
  }

  async function unlock(password) {
    var meta = await getJson('data/kdf.json');
    if (meta.v !== 1 || meta.kdf !== 'PBKDF2-SHA256') throw new Error('Формат данных не поддерживается');
    var key = await deriveKey(password, b64(meta.salt), meta.iter);
    var nextCRM = await decryptFile('data/crm.enc.json', key);
    var nextTasks = await decryptFile('data/agent-tasks.enc.json', key);
    crm = nextCRM;
    tasks = nextTasks;
    if (crm && crm.asof) document.title = 'Digital Legacy · Пульс · ' + crm.asof;
  }

  function showLogin() {
    var login = document.getElementById('crmLogin');
    if (login) login.hidden = false;
    var wait = document.getElementById('crmWait');
    if (wait) wait.hidden = true;
    var asof = document.getElementById('crmAsof');
    if (asof) asof.textContent = 'вход по паролю';
  }

  var nativeFetch = window.fetch.bind(window);
  window.fetch = function (input, init) {
    var url = typeof input === 'string' ? input : (input && input.url) || '';
    var parsed = new URL(url, location.href);
    if (parsed.pathname.indexOf('/api/') !== 0) return nativeFetch(input, init);

    var endpoint = parsed.pathname.slice('/api/'.length);
    if (endpoint === 'login') {
      var password = '';
      try { password = String(JSON.parse((init && init.body) || '{}').password || ''); } catch (e) {}
      return unlock(password).then(
        function () { return json({ token: 'static' }); },
        function () { return json({ error: 'Неверный пароль' }, 401); }
      );
    }
    if (endpoint === 'logout') return Promise.resolve(json({}));
    if (endpoint === 'crm') {
      if (!crm) {
        setTimeout(showLogin, 0);
        return Promise.resolve(json({ error: 'Нужен вход' }, 401));
      }
      return Promise.resolve(json({ crm: crm, pending: [], warning: '' }));
    }
    if (endpoint === 'agent-tasks') {
      if (!tasks) return Promise.resolve(json({ error: 'Нужен вход' }, 401));
      return Promise.resolve(json(tasks));
    }
    return Promise.resolve(json({ error: 'Публичная версия доступна только для чтения' }, 403));
  };
})();
