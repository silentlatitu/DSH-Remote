/* DSH Remote — minimal mobile web client (iOS Safari).
 *
 * Served by the local bridge and reachable only through the HTTPS tunnel.
 * Hard rule: unless location.protocol === 'https:', this script never reads
 * a token from the URL or localStorage, never calls the API and never sends
 * a credential. There is deliberately no local / LAN exception.
 */
(function () {
  'use strict';

  var TOKEN_KEY = 'dshRemote.webToken';
  var LANG_KEY = 'dshRemote.lang';

  var S = {
    lang: 'zh',
    token: '',
    tab: 'token',
    busyLogin: false,
    sessions: [],
    loadingSessions: false,
    sessionsError: '',
    current: null,
    messages: [],
    hasMore: false,
    loadSeq: 0,
    chatGen: 0,
    historyLoading: false,
    historyError: '',
    chatNotice: null,
    streamAbort: null,
    streamMode: 'offline',
    streamLive: false,
    streamGen: 0,
    streamSeq: 0,
    reconnectTimer: null,
    streamText: '',
    streamReason: '',
    streamTools: 0,
    turnActive: false,
    streamEls: null,
    running: false,
    reloadTimer: null,
    sending: false
  };

  var I18N = {
    zh: {
      appTitle: 'DSH Remote · 网页客户端',
      insecureTitle: '必须通过 HTTPS 访问',
      insecureShort: '仅经 HTTPS 隧道访问',
      insecureBody: '本客户端仅经 HTTPS 隧道访问。当前连接是明文 HTTP，已禁止读取或发送访问令牌、密码和验证码，也不会连接桥接服务。请改用 cloudflared 提供的 HTTPS 地址重新打开本页。',
      insecureHint: 'HTTPS 地址示例：https://<你的隧道域名>/m?t=<访问令牌>',
      insecureFoot: '本客户端不提供局域网明文浏览器访问。',
      tagline: '通过 HTTPS 隧道访问你的 DSH 会话',
      loginSubtitle: '登录后即可查看会话并发送消息。',
      tabToken: '访问令牌',
      tabPassword: '密码登录',
      tabCode: '验证码',
      tokenLabel: '访问令牌（X-Bridge-Token）',
      tokenPh: '粘贴访问令牌',
      tokenHelp: '也可以直接打开 https://…/m?t=<令牌> 自动登录。令牌只保存在本机浏览器。',
      tokenBtn: '使用令牌登录',
      userLabel: '用户名',
      userPh: '用户名',
      passLabel: '密码',
      passPh: '密码（至少 8 位）',
      passwordBtn: '登录',
      codeTargetLabel: '邮箱 / 手机号',
      codeTargetPh: '服务端已配置的邮箱或手机号',
      codeChannelLabel: '发送方式',
      channelEmail: '邮箱',
      channelSms: '短信',
      sendCodeBtn: '发送验证码',
      codeLabel: '验证码',
      codePh: '输入收到的验证码',
      codeBtn: '验证码登录',
      codeHelp: '验证码只会发送到服务端已配置的接收地址；未配置时不可用。',
      footerNote: '仅经 HTTPS 隧道访问 · 令牌只保存在本机浏览器',
      headerSessions: '会话',
      refresh: '刷新',
      logout: '清除本机凭据并退出',
      back: '返回',
      loading: '加载中…',
      sessionsEmpty: '暂无会话',
      sessionsCount: '{n} 个会话 · 按最近更新排序',
      retry: '重试',
      running: '运行中',
      pinned: '置顶',
      justNow: '刚刚',
      minsAgo: '{n} 分钟前',
      hoursAgo: '{n} 小时前',
      daysAgo: '{n} 天前',
      chatNoMessages: '这个会话还没有消息，发送第一条消息吧。',
      chatLoading: '正在加载消息…',
      chatLoadFail: '加载消息失败',
      chatMoreNote: '仅显示最近 60 条消息',
      roleUser: '你',
      roleAssistant: 'DSH',
      roleSystem: '系统',
      roleTool: '工具',
      roleOther: '事件',
      reasoning: '思考过程',
      thinking: '正在生成…',
      toolCalls: '工具调用 ×{n}',
      composerPh: '输入消息，发送到当前会话…',
      sendBtn: '发送',
      sendBtnBusy: '发送中…',
      msgEmpty: '消息不能为空',
      msgTooLong: '消息太长（最多 64KB）',
      msgSendFail: '发送失败',
      streamLive: '实时连接',
      streamConnecting: '连接中…',
      streamReconnecting: '已断开，正在重连…',
      streamOffline: '消息流未连接',
      streamError: '消息流出错：{s}',
      netError: '网络错误，请检查 HTTPS 隧道是否可达',
      requestFailed: '请求失败',
      unauthorized: '登录已失效，请重新登录',
      lockedNote: '已退出，本机保存的令牌已清除。',
      forbidden: '没有权限执行此操作',
      readOnly: '该令牌为只读，不能发送消息',
      dshBusy: 'DSH 正忙或暂未响应，请稍后重试',
      sessionNotFound: '会话不存在或已失效',
      msgTokenRequired: '请输入访问令牌',
      loginWorking: '正在验证…',
      msgBadToken: '令牌无效或已过期，请检查后重试',
      msgUserRequired: '请输入用户名',
      msgPassRequired: '请输入密码',
      msgCredentialsInvalid: '用户名、密码或验证码不正确',
      msgRateLimited: '尝试过于频繁，请稍后再试',
      msgTargetNotAllowed: '该邮箱/手机号不是服务端配置的接收地址',
      msgCodeTooFrequent: '验证码发送过于频繁，请稍后再试',
      msgDeliveryFailed: '验证码发送失败，请检查服务端配置',
      msgCodeSent: '验证码已发送，请查收（5 分钟内有效）',
      msgCodeTargetRequired: '请先填写邮箱或手机号',
      msgCodeRequired: '请填写邮箱/手机号与验证码',
      insecureBlocked: '明文连接，已禁止发送凭据',
      badResponse: '服务端返回了无法识别的响应'
    },
    en: {
      appTitle: 'DSH Remote · Web client',
      insecureTitle: 'HTTPS is required',
      insecureShort: 'HTTPS tunnel access only',
      insecureBody: 'This client works only through an HTTPS tunnel. This connection is plain HTTP, so the page will not read or send your token, password or verification code, and will not contact the bridge. Reopen it with the HTTPS address provided by cloudflared.',
      insecureHint: 'Example: https://<your-tunnel-host>/m?t=<access-token>',
      insecureFoot: 'Plain-HTTP browser access over the LAN is not supported.',
      tagline: 'Reach your DSH sessions through the HTTPS tunnel',
      loginSubtitle: 'Sign in to view sessions and send messages.',
      tabToken: 'Token',
      tabPassword: 'Password',
      tabCode: 'Code',
      tokenLabel: 'Access token (X-Bridge-Token)',
      tokenPh: 'Paste access token',
      tokenHelp: 'You can also open https://…/m?t=<token> to sign in automatically. The token is stored only in this browser.',
      tokenBtn: 'Sign in with token',
      userLabel: 'Username',
      userPh: 'Username',
      passLabel: 'Password',
      passPh: 'Password (8+ characters)',
      passwordBtn: 'Sign in',
      codeTargetLabel: 'Email / phone',
      codeTargetPh: 'Email or phone configured on the server',
      codeChannelLabel: 'Delivery channel',
      channelEmail: 'Email',
      channelSms: 'SMS',
      sendCodeBtn: 'Send code',
      codeLabel: 'Verification code',
      codePh: 'Enter the code you received',
      codeBtn: 'Sign in with code',
      codeHelp: 'Codes are sent only to the owner address configured on the server.',
      footerNote: 'HTTPS tunnel only · token stays in this browser',
      headerSessions: 'Sessions',
      refresh: 'Refresh',
      logout: 'Forget this browser credential',
      back: 'Back',
      loading: 'Loading…',
      sessionsEmpty: 'No sessions yet',
      sessionsCount: '{n} sessions · most recently updated first',
      retry: 'Retry',
      running: 'Running',
      pinned: 'Pinned',
      justNow: 'just now',
      minsAgo: '{n} min ago',
      hoursAgo: '{n} h ago',
      daysAgo: '{n} d ago',
      chatNoMessages: 'No messages yet. Send the first one.',
      chatLoading: 'Loading messages…',
      chatLoadFail: 'Could not load messages',
      chatMoreNote: 'Showing the latest 60 messages only',
      roleUser: 'You',
      roleAssistant: 'DSH',
      roleSystem: 'System',
      roleTool: 'Tool',
      roleOther: 'Event',
      reasoning: 'Reasoning',
      thinking: 'Generating…',
      toolCalls: 'Tool calls ×{n}',
      composerPh: 'Message this session…',
      sendBtn: 'Send',
      sendBtnBusy: 'Sending…',
      msgEmpty: 'Message is empty',
      msgTooLong: 'Message is too long (64KB max)',
      msgSendFail: 'Send failed',
      streamLive: 'Live',
      streamConnecting: 'Connecting…',
      streamReconnecting: 'Disconnected, reconnecting…',
      streamOffline: 'Stream offline',
      streamError: 'Stream error: {s}',
      netError: 'Network error — is the HTTPS tunnel reachable?',
      requestFailed: 'Request failed',
      unauthorized: 'Session expired. Please sign in again.',
      lockedNote: 'Signed out. The token stored in this browser was removed.',
      forbidden: 'You do not have permission to do that',
      readOnly: 'This token is read-only and cannot send messages',
      dshBusy: 'DSH is busy or not responding. Try again shortly.',
      sessionNotFound: 'Session not found or no longer available',
      msgTokenRequired: 'Enter an access token',
      loginWorking: 'Checking…',
      msgBadToken: 'Invalid or expired token. Check it and try again.',
      msgUserRequired: 'Enter your username',
      msgPassRequired: 'Enter your password',
      msgCredentialsInvalid: 'Incorrect username, password or verification code',
      msgRateLimited: 'Too many attempts. Try again later.',
      msgTargetNotAllowed: 'That email/phone is not the owner address configured on the server',
      msgCodeTooFrequent: 'Codes requested too often. Try again later.',
      msgDeliveryFailed: 'Could not send the code. Check the server configuration.',
      msgCodeSent: 'Code sent. It is valid for 5 minutes.',
      msgCodeTargetRequired: 'Enter the email or phone number first',
      msgCodeRequired: 'Enter the email/phone and the verification code',
      insecureBlocked: 'Plain HTTP — credentials are blocked',
      badResponse: 'Unexpected response from the server'
    }
  };

  /* ------------------------------------------------------------------ */
  /* helpers                                                             */
  /* ------------------------------------------------------------------ */

  function $(id) { return document.getElementById(id); }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  function T(key, vars) {
    var dict = I18N[S.lang] || I18N.zh;
    var text = Object.prototype.hasOwnProperty.call(dict, key) ? dict[key] : (I18N.zh[key] !== undefined ? I18N.zh[key] : key);
    if (vars) {
      for (var name in vars) {
        if (Object.prototype.hasOwnProperty.call(vars, name)) text = text.split('{' + name + '}').join(String(vars[name]));
      }
    }
    return text;
  }

  function storeGet(key) {
    try { return localStorage.getItem(key) || ''; } catch (err) { return ''; }
  }

  function storeSet(key, value) {
    try {
      if (value) localStorage.setItem(key, value);
      else localStorage.removeItem(key);
    } catch (err) { /* private browsing / storage disabled — keep everything in memory */ }
  }

  function httpsOk() { return location.protocol === 'https:'; }

  function deviceName() {
    var platform = '';
    try { platform = navigator.platform || ''; } catch (err) { platform = ''; }
    return ('Web ' + (platform || 'browser')).slice(0, 100);
  }

  function newRequestId() {
    try {
      if (window.crypto && typeof window.crypto.randomUUID === 'function') return 'web-' + window.crypto.randomUUID();
    } catch (err) { /* fall through */ }
    var raw = 'web-' + Date.now().toString(36) + '-' + Math.random().toString(36).slice(2, 12) + '-' + Math.random().toString(36).slice(2, 12);
    return raw.replace(/[^0-9A-Za-z_.-]/g, '').slice(0, 100);
  }

  /* ------------------------------------------------------------------ */
  /* i18n + chrome                                                       */
  /* ------------------------------------------------------------------ */

  function applyI18n() {
    document.documentElement.lang = S.lang === 'zh' ? 'zh-CN' : 'en';
    document.title = T('appTitle');
    var nodes = document.querySelectorAll('[data-i18n]');
    for (var i = 0; i < nodes.length; i++) nodes[i].textContent = T(nodes[i].getAttribute('data-i18n'));
    nodes = document.querySelectorAll('[data-i18n-ph]');
    for (var j = 0; j < nodes.length; j++) nodes[j].setAttribute('placeholder', T(nodes[j].getAttribute('data-i18n-ph')));
    nodes = document.querySelectorAll('[data-i18n-aria]');
    for (var k = 0; k < nodes.length; k++) nodes[k].setAttribute('aria-label', T(nodes[k].getAttribute('data-i18n-aria')));
    nodes = document.querySelectorAll('.lang-toggle');
    for (var l = 0; l < nodes.length; l++) nodes[l].textContent = S.lang === 'zh' ? 'EN' : '中文';
  }

  function toggleLang() {
    S.lang = S.lang === 'zh' ? 'en' : 'zh';
    storeSet(LANG_KEY, S.lang);
    applyI18n();
    updateComposer();
    updateChrome();
    if (!$('app').hidden) {
      renderSessions();
      if (S.current) renderMessages(false);
      updateChatStatus();
    }
  }

  function updateComposer() {
    var btn = $('sendBtn');
    btn.disabled = S.sending;
    btn.textContent = S.sending ? T('sendBtnBusy') : T('sendBtn');
  }

  function updateChrome() {
    if (S.current) {
      $('headerTitle').textContent = S.current.title || S.current.id;
      document.title = (S.current.title || 'DSH Remote') + ' · DSH Remote';
    } else {
      $('headerTitle').textContent = T('headerSessions');
      document.title = T('appTitle');
    }
    $('backBtn').hidden = !S.current;
    $('composer').hidden = !S.current;
    updateStreamPill();
  }

  function showScreen(name) {
    var ids = ['insecure', 'login', 'app'];
    for (var i = 0; i < ids.length; i++) $(ids[i]).hidden = ids[i] !== name;
  }

  function showLoginMsg(text, isError) {
    var node = $('loginMsg');
    node.textContent = text || '';
    node.className = 'notice' + (isError ? ' error' : '');
  }

  function selectTab(name) {
    if (name !== 'token' && name !== 'password' && name !== 'code') name = 'token';
    S.tab = name;
    var tabs = document.querySelectorAll('.tab');
    for (var i = 0; i < tabs.length; i++) {
      var on = tabs[i].getAttribute('data-tab') === name;
      tabs[i].classList.toggle('active', on);
      tabs[i].setAttribute('aria-selected', on ? 'true' : 'false');
    }
    var panels = document.querySelectorAll('.panel[data-panel]');
    for (var k = 0; k < panels.length; k++) panels[k].hidden = panels[k].getAttribute('data-panel') !== name;
    showLoginMsg('', false);
  }

  function showLogin(message, isError) {
    showScreen('login');
    selectTab(S.tab || 'token');
    $('loginPassword').value = '';
    $('codeInput').value = '';
    showLoginMsg(message || '', !!isError);
  }

  /* ------------------------------------------------------------------ */
  /* API                                                                 */
  /* ------------------------------------------------------------------ */

  async function api(path, options) {
    options = options || {};
    if (!httpsOk()) throw { status: 0, code: 'insecure_context', message: 'HTTPS required' };
    var headers = { 'X-Bridge-Token': S.token };
    var request = { method: options.method || 'GET', headers: headers, cache: 'no-store', credentials: 'omit' };
    if (options.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      request.body = JSON.stringify(options.body);
    }
    var response;
    try {
      response = await fetch(path, request);
    } catch (err) {
      throw { status: 0, code: 'network_error', message: String(err && err.message ? err.message : err) };
    }
    var data = null;
    try { data = await response.json(); } catch (err) { data = null; }
    if (!response.ok || (data && data.ok === false)) {
      var code = data ? String(data.error || data.message || '') : '';
      throw { status: response.status, code: code || ('http_' + response.status), message: (data && data.message) ? String(data.message) : ('HTTP ' + response.status) };
    }
    if (data === null || typeof data !== 'object') throw { status: response.status, code: 'bad_response', message: 'bad response' };
    return data;
  }

  function errorText(err) {
    if (!err) return T('requestFailed');
    var code = err.code || '';
    if (code === 'insecure_context') return T('insecureBlocked');
    if (err.status === 0 || code === 'network_error') return T('netError');
    var mapped = {
      invalid_credentials: 'msgCredentialsInvalid',
      rate_limited: 'msgRateLimited',
      target_not_allowed: 'msgTargetNotAllowed',
      code_too_frequent: 'msgCodeTooFrequent',
      delivery_failed: 'msgDeliveryFailed',
      unauthorized: 'unauthorized',
      read_only: 'readOnly',
      forbidden: 'forbidden',
      admin_required: 'forbidden',
      dsh_busy: 'dshBusy',
      not_found: 'sessionNotFound',
      bad_response: 'badResponse'
    };
    if (Object.prototype.hasOwnProperty.call(mapped, code)) return T(mapped[code]);
    if (code) return T('requestFailed') + ': ' + code;
    return T('requestFailed') + ': HTTP ' + (err.status || '?');
  }

  /* ------------------------------------------------------------------ */
  /* login                                                               */
  /* ------------------------------------------------------------------ */

  async function tokenLogin() {
    if (S.busyLogin || !httpsOk()) return;
    var candidate = $('tokenInput').value.trim();
    if (!candidate) { showLoginMsg(T('msgTokenRequired'), true); return; }
    S.busyLogin = true;
    showLoginMsg(T('loginWorking'), false);
    var previous = S.token;
    S.token = candidate;
    try {
      await api('/api/ping');
      storeSet(TOKEN_KEY, S.token);
      $('tokenInput').value = '';
      showLoginMsg('', false);
      enterApp();
    } catch (err) {
      S.token = previous;
      showLoginMsg(err && err.status === 401 ? T('msgBadToken') : errorText(err), true);
    } finally {
      S.busyLogin = false;
    }
  }

  function finishLogin(data) {
    if (!data || !data.token) throw { status: 200, code: 'no_token', message: 'no token in login response' };
    S.token = String(data.token);
    storeSet(TOKEN_KEY, S.token);
    $('loginPassword').value = '';
    $('codeInput').value = '';
    showLoginMsg('', false);
    enterApp();
  }

  async function passwordLogin() {
    if (S.busyLogin || !httpsOk()) return;
    var username = $('loginUser').value.trim();
    var password = $('loginPassword').value;
    if (!username) { showLoginMsg(T('msgUserRequired'), true); return; }
    if (!password) { showLoginMsg(T('msgPassRequired'), true); return; }
    S.busyLogin = true;
    showLoginMsg(T('loginWorking'), false);
    try {
      finishLogin(await api('/api/auth/login', { method: 'POST', body: { username: username, password: password, name: deviceName() } }));
    } catch (err) {
      showLoginMsg(errorText(err), true);
    } finally {
      S.busyLogin = false;
    }
  }

  async function sendCode() {
    if (S.busyLogin || !httpsOk()) return;
    var target = $('codeTarget').value.trim();
    if (!target) { showLoginMsg(T('msgCodeTargetRequired'), true); return; }
    S.busyLogin = true;
    showLoginMsg(T('loginWorking'), false);
    try {
      await api('/api/auth/code', { method: 'POST', body: { channel: $('codeChannel').value, target: target } });
      showLoginMsg(T('msgCodeSent'), false);
      try { $('codeInput').focus(); } catch (err) { /* ignore */ }
    } catch (err) {
      showLoginMsg(errorText(err), true);
    } finally {
      S.busyLogin = false;
    }
  }

  async function codeLogin() {
    if (S.busyLogin || !httpsOk()) return;
    var target = $('codeTarget').value.trim();
    var code = $('codeInput').value.trim();
    if (!target || !code) { showLoginMsg(T('msgCodeRequired'), true); return; }
    S.busyLogin = true;
    showLoginMsg(T('loginWorking'), false);
    try {
      finishLogin(await api('/api/auth/login', { method: 'POST', body: { target: target, code: code, name: deviceName() } }));
    } catch (err) {
      showLoginMsg(errorText(err), true);
    } finally {
      S.busyLogin = false;
    }
  }

  function lockOut(noteKey, isError) {
    stopStream();
    stopReconnectTimer();
    if (S.reloadTimer) { clearTimeout(S.reloadTimer); S.reloadTimer = null; }
    S.token = '';
    storeSet(TOKEN_KEY, '');
    S.sessions = [];
    S.sessionsError = '';
    S.loadingSessions = false;
    S.current = null;
    S.messages = [];
    S.hasMore = false;
    S.loadSeq++;
    S.chatGen++;
    S.streamSeq++;
    S.streamText = '';
    S.streamReason = '';
    S.streamTools = 0;
    S.turnActive = false;
    S.streamEls = null;
    S.historyLoading = false;
    S.historyError = '';
    S.chatNotice = null;
    S.streamMode = 'offline';
    clear($('messages'));
    clear($('sessionList'));
    try { history.replaceState(null, '', location.pathname); } catch (err) { /* ignore */ }
    showLogin(noteKey ? T(noteKey) : '', !!isError);
  }

  /* ------------------------------------------------------------------ */
  /* sessions                                                            */
  /* ------------------------------------------------------------------ */

  async function enterApp() {
    showScreen('app');
    S.current = null;
    S.messages = [];
    S.hasMore = false;
    S.chatNotice = null;
    S.historyLoading = false;
    S.historyError = '';
    clear($('messages'));
    $('chatView').hidden = true;
    $('sessionsView').hidden = false;
    $('composer').hidden = true;
    updateChrome();
    await loadSessions();
    if (!S.token || !httpsOk()) return;
    routeFromLocation();
  }

  async function loadSessions() {
    if (S.loadingSessions || !httpsOk()) return;
    S.loadingSessions = true;
    S.sessionsError = '';
    renderSessions();
    try {
      var data = await api('/api/dsh/sessions?limit=60&archived=exclude');
      S.sessions = Array.isArray(data.sessions) ? data.sessions : [];
    } catch (err) {
      S.loadingSessions = false;
      if (err && err.status === 401) { lockOut('unauthorized', true); return; }
      S.sessionsError = errorText(err);
      renderSessions();
      return;
    }
    S.loadingSessions = false;
    renderSessions();
  }

  function badge(text, cls) {
    var span = document.createElement('span');
    span.className = 'badge' + (cls ? ' ' + cls : '');
    span.textContent = text;
    return span;
  }

  function relTime(value) {
    if (value === null || value === undefined || value === '') return '';
    var n = Number(value);
    if (!isFinite(n)) {
      var parsed = Date.parse(String(value));
      if (isFinite(parsed)) n = parsed;
      else return '';
    }
    if (!isFinite(n) || n <= 0) return '';
    if (n < 1e11) n = n * 1000;
    else if (n > 1e17) n = n / 1e6;
    else if (n > 1e15) n = n / 1e3;
    var diff = Date.now() - n;
    if (diff < 0) diff = 0;
    if (diff < 60000) return T('justNow');
    if (diff < 3600000) return T('minsAgo', { n: Math.floor(diff / 60000) });
    if (diff < 86400000) return T('hoursAgo', { n: Math.floor(diff / 3600000) });
    return T('daysAgo', { n: Math.floor(diff / 86400000) });
  }

  function sessionItem(session) {
    if (!session || !session.id) return null;
    var li = document.createElement('li');
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'session';
    var top = document.createElement('div');
    top.className = 's-top';
    var title = document.createElement('span');
    title.className = 's-title';
    title.textContent = session.title || session.id;
    top.appendChild(title);
    if (session.running) top.appendChild(badge(T('running'), 'run'));
    if (session.pinned) top.appendChild(badge(T('pinned')));
    btn.appendChild(top);
    var bits = [];
    if (session.model) bits.push(String(session.model));
    var when = relTime(session.updatedAt);
    if (when) bits.push(when);
    if (bits.length) {
      var meta = document.createElement('div');
      meta.className = 's-meta';
      meta.textContent = bits.join(' · ');
      btn.appendChild(meta);
    }
    if (session.cwd) {
      var cwd = document.createElement('div');
      cwd.className = 's-cwd';
      cwd.textContent = String(session.cwd);
      btn.appendChild(cwd);
    }
    btn.addEventListener('click', function () { openSession(session, {}); });
    li.appendChild(btn);
    return li;
  }

  function renderSessions() {
    var list = $('sessionList');
    clear(list);
    var frag = document.createDocumentFragment();
    for (var i = 0; i < S.sessions.length; i++) {
      var item = sessionItem(S.sessions[i]);
      if (item) frag.appendChild(item);
    }
    list.appendChild(frag);
    var msg = $('sessionsMsg');
    var retry = $('retrySessions');
    var empty = $('sessionsEmpty');
    if (S.loadingSessions) {
      msg.textContent = T('loading');
      msg.className = 'hint';
      retry.hidden = true;
      empty.hidden = true;
    } else if (S.sessionsError) {
      msg.textContent = S.sessionsError;
      msg.className = 'hint error';
      retry.hidden = false;
      empty.hidden = true;
    } else {
      msg.textContent = S.sessions.length ? T('sessionsCount', { n: S.sessions.length }) : '';
      msg.className = 'hint';
      retry.hidden = true;
      empty.hidden = S.sessions.length > 0;
    }
  }

  function routeSid() {
    var match = /^#s=(.+)$/.exec(location.hash || '');
    if (!match) return '';
    try { return decodeURIComponent(match[1]); } catch (err) { return ''; }
  }

  function routeFromLocation() {
    var sid = routeSid();
    if (!sid) { closeChatView(); return; }
    var found = null;
    for (var i = 0; i < S.sessions.length; i++) {
      if (String(S.sessions[i].id) === sid) { found = S.sessions[i]; break; }
    }
    openSession(found || { id: sid, title: sid }, { fromHistory: true });
  }

  /* ------------------------------------------------------------------ */
  /* chat + history                                                      */
  /* ------------------------------------------------------------------ */

  async function openSession(session, opts) {
    opts = opts || {};
    if (!session || !session.id) return;
    var sid = String(session.id);
    stopStream();
    if (S.reloadTimer) { clearTimeout(S.reloadTimer); S.reloadTimer = null; }
    S.current = { id: sid, title: session.title || sid, cwd: session.cwd || '', model: session.model || '' };
    S.running = !!session.running;
    S.messages = [];
    S.hasMore = false;
    S.loadSeq++;
    S.chatGen++;
    S.streamSeq++;
    S.historyLoading = false;
    S.historyError = '';
    S.chatNotice = null;
    S.streamText = '';
    S.streamReason = '';
    S.streamTools = 0;
    S.turnActive = false;
    S.streamEls = null;
    S.streamMode = 'connecting';
    if (!opts.fromHistory) {
      try { history.pushState({ sid: sid }, '', '#s=' + encodeURIComponent(sid)); } catch (err) { /* ignore */ }
    }
    $('sessionsView').hidden = true;
    $('chatView').hidden = false;
    $('chatTitle').textContent = S.current.title;
    $('chatMeta').textContent = [S.current.model, S.current.cwd].filter(Boolean).join(' · ');
    clear($('messages'));
    $('chatMore').hidden = true;
    $('chatEmpty').hidden = true;
    $('main').scrollTop = 0;
    updateChrome();
    await loadHistory(sid);
    if (S.current && S.current.id === sid && S.token && httpsOk()) startStream(sid);
  }

  function closeChatView() {
    stopStream();
    stopReconnectTimer();
    if (S.reloadTimer) { clearTimeout(S.reloadTimer); S.reloadTimer = null; }
    S.current = null;
    S.messages = [];
    S.hasMore = false;
    S.loadSeq++;
    S.chatGen++;
    S.streamSeq++;
    S.streamText = '';
    S.streamReason = '';
    S.streamTools = 0;
    S.turnActive = false;
    S.streamEls = null;
    S.streamMode = 'offline';
    S.historyLoading = false;
    S.historyError = '';
    S.chatNotice = null;
    clear($('messages'));
    $('chatView').hidden = true;
    $('sessionsView').hidden = false;
    $('main').scrollTop = 0;
    updateChrome();
    renderSessions();
  }

  async function loadHistory(sid) {
    // Generation snapshot: the response is only allowed to touch the view if
    // the same chat is still open, no newer loadHistory() was issued, and no
    // newer SSE stream generation replaced the one this request belongs to.
    var chatGen = S.chatGen;
    var streamGen = S.streamGen;
    var streamSeq = S.streamSeq;
    var seq = ++S.loadSeq;
    S.historyLoading = true;
    S.historyError = '';
    S.chatNotice = null;
    updateChatStatus();
    var data;
    try {
      data = await api('/api/dsh/history?sid=' + encodeURIComponent(sid) + '&limit=60');
    } catch (err) {
      if (err && err.status === 401) { lockOut('unauthorized', true); return false; }
      if (seq !== S.loadSeq || chatGen !== S.chatGen || !S.current || S.current.id !== sid) return false;
      S.historyLoading = false;
      S.historyError = T('chatLoadFail') + ': ' + errorText(err);
      renderMessages(false);
      return false;
    }
    if (seq !== S.loadSeq || chatGen !== S.chatGen || !S.current || S.current.id !== sid) return false;
    if (S.streamGen !== streamGen) {
      // Refresh/reconnect started a new stream generation while this history
      // request was in flight.  That generation owns the view (and fires its
      // own loadHistory); drop this stale response instead of clobbering it.
      S.historyLoading = false;
      return false;
    }
    S.messages = Array.isArray(data.messages) ? data.messages : [];
    S.hasMore = !!data.hasMore;
    S.historyLoading = false;
    S.historyError = '';
    // Only discard the live SSE buffer when no frame arrived and no turn is
    // active since this history request began.  Otherwise the response may
    // predate the newest deltas; keep the buffer and let SSE win.
    if (S.streamSeq === streamSeq && !S.turnActive) {
      S.streamText = '';
      S.streamReason = '';
      S.streamTools = 0;
    }
    renderMessages(true);
    return true;
  }

  function updateChatStatus() {
    var node = $('chatMsg');
    var text = '';
    var isError = false;
    if (S.chatNotice && S.chatNotice.text) {
      text = S.chatNotice.text;
      isError = !!S.chatNotice.error;
    } else if (S.historyError) {
      text = S.historyError;
      isError = true;
    } else if (S.historyLoading && !S.messages.length) {
      text = T('chatLoading');
    }
    node.textContent = text;
    node.className = 'notice' + (isError ? ' error' : '');
    var showEmpty = !!(S.current && !S.historyLoading && !S.historyError && !S.messages.length && !hasStreamContent());
    $('chatEmpty').hidden = !showEmpty;
  }

  function setChatNotice(text, isError) {
    S.chatNotice = text ? { text: text, error: !!isError } : null;
    updateChatStatus();
  }

  function renderMessages(scrollToBottom) {
    var box = $('messages');
    var stick = isNearBottom();
    clear(box);
    S.streamEls = null;
    $('chatMore').hidden = !S.hasMore;
    var frag = document.createDocumentFragment();
    for (var i = 0; i < S.messages.length; i++) {
      var node = messageNode(S.messages[i]);
      if (node) frag.appendChild(node);
    }
    box.appendChild(frag);
    if (hasStreamContent()) updateStreamBubble();
    updateChatStatus();
    if (scrollToBottom || stick) scrollToBottomNow();
  }

  function addExtras(parent, images, files, tools) {
    var chips = [];
    if (images.length) chips.push('🖼 ×' + images.length);
    for (var i = 0; i < files.length; i++) {
      var file = files[i];
      var name = 'file';
      if (file && typeof file === 'object') name = String(file.name || file.fileName || file.id || file.attachmentId || name);
      else if (typeof file === 'string' && file) name = file;
      chips.push('📎 ' + name);
    }
    if (tools.length) chips.push(T('toolCalls', { n: tools.length }));
    if (!chips.length) return;
    var box = document.createElement('div');
    box.className = 'chips';
    for (var k = 0; k < chips.length; k++) {
      var chip = document.createElement('span');
      chip.className = 'chip';
      chip.textContent = chips[k];
      box.appendChild(chip);
    }
    parent.appendChild(box);
  }

  function messageNode(message) {
    if (!message || typeof message !== 'object') return null;
    var role = String(message.role || (message.requestId ? 'user' : 'assistant'));
    var text = message.text === null || message.text === undefined ? '' : String(message.text);
    var reasoning = message.reasoning ? String(message.reasoning) : '';
    var files = Array.isArray(message.files) ? message.files : [];
    var images = Array.isArray(message.images) ? message.images : [];
    var tools = Array.isArray(message.tools) ? message.tools : [];
    if (!text && !reasoning && !files.length && !images.length && !tools.length) return null;

    if (role !== 'user' && role !== 'assistant') {
      var details = document.createElement('details');
      details.className = 'bubble system';
      var summary = document.createElement('summary');
      summary.textContent = role === 'system' ? T('roleSystem') : role === 'tool' ? T('roleTool') : T('roleOther');
      details.appendChild(summary);
      if (text) {
        var sysBody = document.createElement('div');
        sysBody.className = 'body';
        sysBody.textContent = text;
        details.appendChild(sysBody);
      }
      if (reasoning) {
        var sysReason = document.createElement('div');
        sysReason.className = 'body';
        sysReason.textContent = reasoning;
        details.appendChild(sysReason);
      }
      addExtras(details, images, files, tools);
      return details;
    }

    var article = document.createElement('article');
    article.className = 'bubble ' + (role === 'user' ? 'me' : 'them');
    var who = document.createElement('div');
    who.className = 'who';
    who.textContent = role === 'user' ? T('roleUser') : T('roleAssistant');
    article.appendChild(who);
    if (reasoning) {
      var reason = document.createElement('details');
      reason.className = 'reason';
      var reasonSummary = document.createElement('summary');
      reasonSummary.textContent = T('reasoning');
      reason.appendChild(reasonSummary);
      var reasonBody = document.createElement('div');
      reasonBody.className = 'body';
      reasonBody.textContent = reasoning;
      reason.appendChild(reasonBody);
      article.appendChild(reason);
    }
    if (text) {
      var body = document.createElement('div');
      body.className = 'body';
      body.textContent = text;
      article.appendChild(body);
    }
    addExtras(article, images, files, tools);
    return article;
  }

  function isNearBottom() {
    var el = $('main');
    return (el.scrollHeight - el.scrollTop - el.clientHeight) < 140;
  }

  function scrollToBottomNow() {
    var el = $('main');
    el.scrollTop = el.scrollHeight;
  }

  function maybeScroll() {
    if (isNearBottom()) scrollToBottomNow();
  }

  function autoGrow() {
    var ta = $('input');
    ta.style.height = 'auto';
    var max = Math.max(44, Math.round(window.innerHeight * 0.38));
    ta.style.height = Math.min(ta.scrollHeight, max) + 'px';
  }

  async function sendMessage() {
    if (S.sending || !S.current || !httpsOk()) return;
    var input = $('input');
    var text = input.value;
    if (!text.trim()) { setChatNotice(T('msgEmpty'), true); return; }
    var bytes = 0;
    try { bytes = new Blob([text]).size; } catch (err) { bytes = text.length * 3; }
    if (bytes > 65536) { setChatNotice(T('msgTooLong'), true); return; }
    var sid = S.current.id;
    S.sending = true;
    updateComposer();
    setChatNotice('', false);
    try {
      await api('/api/dsh/send', { method: 'POST', body: { sid: sid, text: text, requestId: newRequestId(), mode: 'auto' } });
      if (S.current && S.current.id === sid) {
        input.value = '';
        autoGrow();
        await loadHistory(sid);
      }
    } catch (err) {
      if (err && err.status === 401) { lockOut('unauthorized', true); return; }
      if (S.current && S.current.id === sid) setChatNotice(T('msgSendFail') + ': ' + errorText(err), true);
    } finally {
      S.sending = false;
      updateComposer();
    }
  }

  /* ------------------------------------------------------------------ */
  /* SSE (fetch + ReadableStream, because EventSource cannot send headers) */
  /* ------------------------------------------------------------------ */

  function hasStreamContent() {
    return !!(S.streamText || S.streamReason || S.streamTools > 0 || S.turnActive);
  }

  function removeStreamBubble() {
    if (S.streamEls && S.streamEls.art && S.streamEls.art.parentNode) S.streamEls.art.parentNode.removeChild(S.streamEls.art);
    S.streamEls = null;
  }

  function ensureStreamBubble() {
    var box = $('messages');
    if (S.streamEls && S.streamEls.art && S.streamEls.art.parentNode === box) return;
    S.streamEls = null;
    var art = document.createElement('article');
    art.id = 'streamBubble';
    art.className = 'bubble them';
    var who = document.createElement('div');
    who.className = 'who';
    who.textContent = T('roleAssistant');
    art.appendChild(who);
    var body = document.createElement('div');
    body.className = 'body typing';
    body.textContent = T('thinking');
    art.appendChild(body);
    box.appendChild(art);
    S.streamEls = { art: art, who: who, body: body, reason: null, reasonBody: null, toolBox: null };
    $('chatEmpty').hidden = true;
  }

  function updateStreamBubble() {
    if (!hasStreamContent()) { removeStreamBubble(); return; }
    ensureStreamBubble();
    var e = S.streamEls;
    if (!e) return;
    if (S.streamReason) {
      if (!e.reason) {
        e.reason = document.createElement('details');
        e.reason.className = 'reason';
        var summary = document.createElement('summary');
        summary.textContent = T('reasoning');
        e.reason.appendChild(summary);
        e.reasonBody = document.createElement('div');
        e.reasonBody.className = 'body';
        e.reason.appendChild(e.reasonBody);
        e.art.insertBefore(e.reason, e.body);
      }
      e.reasonBody.textContent = S.streamReason;
    }
    if (S.streamText) {
      e.body.textContent = S.streamText;
      e.body.className = 'body';
    } else {
      e.body.textContent = T('thinking');
      e.body.className = 'body typing';
    }
    if (S.streamTools > 0) {
      if (!e.toolBox) {
        e.toolBox = document.createElement('div');
        e.toolBox.className = 'chips';
        e.art.appendChild(e.toolBox);
      }
      e.toolBox.textContent = T('toolCalls', { n: S.streamTools });
    }
    maybeScroll();
  }

  function updateStreamPill() {
    var pill = $('streamPill');
    if (!S.current) { pill.hidden = true; return; }
    pill.hidden = false;
    var mode = S.streamMode || 'connecting';
    var text = mode === 'live' ? T('streamLive') : mode === 'reconnecting' ? T('streamReconnecting') : mode === 'offline' ? T('streamOffline') : T('streamConnecting');
    if (mode === 'live' && S.running) text += ' · ' + T('running');
    pill.textContent = text;
    pill.className = 'pill ' + mode;
  }

  function setStreamPill(mode) {
    S.streamMode = mode;
    updateStreamPill();
  }

  function stopReconnectTimer() {
    if (S.reconnectTimer) { clearTimeout(S.reconnectTimer); S.reconnectTimer = null; }
  }

  function stopStream() {
    stopReconnectTimer();
    // Invalidate every in-flight SSE generation: late frames from an old
    // connection must never be applied after stopStream()/startStream().
    S.streamGen++;
    if (S.streamAbort) {
      try { S.streamAbort.abort(); } catch (err) { /* ignore */ }
      S.streamAbort = null;
    }
    S.streamLive = false;
  }

  function scheduleReconnect(sid) {
    S.streamAbort = null;
    S.streamLive = false;
    if (!S.current || S.current.id !== sid || !httpsOk()) return;
    stopReconnectTimer();
    setStreamPill('reconnecting');
    S.reconnectTimer = setTimeout(function () {
      S.reconnectTimer = null;
      if (S.current && S.current.id === sid && httpsOk() && S.token) {
        // Backfill whatever was missed while disconnected; loadHistory()
        // captures the new stream generation and bails out if it changes.
        startStream(sid);
        loadHistory(sid);
      }
    }, 2500);
  }

  function scheduleHistoryReload(sid) {
    if (S.reloadTimer) clearTimeout(S.reloadTimer);
    S.reloadTimer = setTimeout(function () {
      S.reloadTimer = null;
      if (S.current && S.current.id === sid && httpsOk()) loadHistory(sid);
    }, 700);
  }

  function restartStreamWithHistory(sid) {
    if (!S.current || S.current.id !== sid || !httpsOk() || !S.token) return;
    // Explicit refresh / foreground / online: clear the old partial buffer up
    // front, then start a fresh stream generation and reload history for it.
    // loadHistory() snapshots the new streamGen and streamSeq, so if SSE
    // deltas win the race the history response can no longer wipe them.
    stopStream();
    S.streamSeq++;
    S.streamText = '';
    S.streamReason = '';
    S.streamTools = 0;
    S.turnActive = false;
    removeStreamBubble();
    startStream(sid);
    loadHistory(sid);
  }

  function handleFrame(frame, sid) {
    var type = String(frame.type || '');
    if (type === 'turn/start' || type === 'delta' || type === 'reasoning' ||
        type === 'tool/call' || type === 'tool/result' || type === 'turn/end') {
      S.streamSeq++;
    }
    if (type === 'turn/start') {
      S.turnActive = true;
      S.streamText = '';
      S.streamReason = '';
      S.streamTools = 0;
      removeStreamBubble();
      updateStreamBubble();
    } else if (type === 'delta') {
      S.turnActive = true;
      S.streamText += String(frame.text || '');
      updateStreamBubble();
    } else if (type === 'reasoning') {
      S.turnActive = true;
      S.streamReason += String(frame.text || '');
      updateStreamBubble();
    } else if (type === 'tool/call' || type === 'tool/result') {
      S.turnActive = true;
      S.streamTools += 1;
      updateStreamBubble();
    } else if (type === 'turn/end') {
      S.turnActive = false;
      S.running = false;
      updateStreamPill();
      scheduleHistoryReload(sid);
    } else if (type === 'state') {
      var state = frame.state && typeof frame.state === 'object' ? frame.state : {};
      if (typeof state.running === 'boolean') {
        S.running = state.running;
        updateStreamPill();
      }
    } else if (type === 'error') {
      setChatNotice(T('streamError', { s: String(frame.error || '') }), true);
    }
  }

  function dispatchSseBlock(block, sid, gen) {
    if (gen !== S.streamGen) return;
    if (!block) return;
    var lines = block.split(/\r?\n/);
    var parts = [];
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i];
      if (line.indexOf('data:') === 0) parts.push(line.slice(5).replace(/^ /, ''));
    }
    if (!parts.length) return;
    var payload = parts.join('\n');
    if (!payload || payload === '[DONE]') return;
    var frame;
    try { frame = JSON.parse(payload); } catch (err) { return; }
    if (!frame || typeof frame !== 'object') return;
    if (S.current && S.current.id === sid) handleFrame(frame, sid);
  }

  async function startStream(sid) {
    stopStream();
    if (!httpsOk() || !S.token) return;
    var gen = S.streamGen;
    var ctrl = new AbortController();
    S.streamAbort = ctrl;
    setStreamPill('connecting');
    var res;
    try {
      res = await fetch('/api/dsh/stream?sid=' + encodeURIComponent(sid), {
        method: 'GET',
        headers: { 'X-Bridge-Token': S.token, 'Accept': 'text/event-stream' },
        cache: 'no-store',
        credentials: 'omit',
        signal: ctrl.signal
      });
    } catch (err) {
      if (ctrl.signal.aborted || S.streamAbort !== ctrl) return;
      scheduleReconnect(sid);
      return;
    }
    if (ctrl.signal.aborted || S.streamAbort !== ctrl) return;
    if (res.status === 401) {
      ctrl.abort();
      S.streamAbort = null;
      lockOut('unauthorized', true);
      return;
    }
    if (!res.ok || !res.body || typeof res.body.getReader !== 'function') {
      scheduleReconnect(sid);
      return;
    }
    S.streamLive = true;
    setStreamPill('live');
    var reader = res.body.getReader();
    var decoder = new TextDecoder('utf-8');
    var buffer = '';
    try {
      while (true) {
        var chunk = await reader.read();
        if (chunk.done) break;
        buffer += decoder.decode(chunk.value, { stream: true });
        var match;
        while ((match = /\r?\n\r?\n/.exec(buffer))) {
          var block = buffer.slice(0, match.index);
          buffer = buffer.slice(match.index + match[0].length);
          dispatchSseBlock(block, sid, gen);
          if (ctrl.signal.aborted) break;
        }
        if (buffer.length > 2000000) buffer = '';
      }
    } catch (err) {
      if (ctrl.signal.aborted) return;
    }
    if (ctrl.signal.aborted || S.streamAbort !== ctrl) return;
    scheduleReconnect(sid);
  }

  /* ------------------------------------------------------------------ */
  /* events + boot                                                       */
  /* ------------------------------------------------------------------ */

  function bindEvents() {
    document.querySelectorAll('.lang-toggle').forEach(function (btn) { btn.addEventListener('click', toggleLang); });
    document.querySelectorAll('.tab').forEach(function (btn) {
      btn.addEventListener('click', function () { selectTab(btn.getAttribute('data-tab')); });
    });
    $('tokenForm').addEventListener('submit', function (event) { event.preventDefault(); tokenLogin(); });
    $('passwordForm').addEventListener('submit', function (event) { event.preventDefault(); passwordLogin(); });
    $('codeForm').addEventListener('submit', function (event) { event.preventDefault(); codeLogin(); });
    $('sendCodeBtn').addEventListener('click', sendCode);
    $('composer').addEventListener('submit', function (event) { event.preventDefault(); sendMessage(); });
    $('input').addEventListener('input', autoGrow);
    $('input').addEventListener('keydown', function (event) {
      if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') { event.preventDefault(); sendMessage(); }
    });
    $('backBtn').addEventListener('click', function () {
      if (routeSid()) { try { history.back(); } catch (err) { closeChatView(); } } else { closeChatView(); }
    });
    $('refreshBtn').addEventListener('click', function () {
      if (S.current) {
        restartStreamWithHistory(S.current.id);
      } else if (S.token && httpsOk()) {
        loadSessions();
      }
    });
    $('logoutBtn').addEventListener('click', function () { lockOut('lockedNote', false); });
    $('retrySessions').addEventListener('click', function () { loadSessions(); });
    window.addEventListener('popstate', function () { if (!$('app').hidden) routeFromLocation(); });
    document.addEventListener('visibilitychange', function () {
      if (!S.token || !S.current || !httpsOk()) return;
      if (document.hidden) {
        stopStream();
        setStreamPill('offline');
      } else {
        restartStreamWithHistory(S.current.id);
      }
    });
    window.addEventListener('online', function () {
      if (S.token && S.current && httpsOk() && !S.streamLive) restartStreamWithHistory(S.current.id);
    });
  }

  function init() {
    bindEvents();
    S.lang = storeGet(LANG_KEY) === 'en' ? 'en' : 'zh';
    applyI18n();
    updateComposer();

    /* HTTPS-only gate. Plain HTTP (including local dev hosts / LAN) shows a warning
     * and returns here: the token is not read from ?t= or localStorage, and no
     * request is made. There is intentionally no local exception. */
    if (location.protocol !== 'https:') {
      showScreen('insecure');
      return;
    }

    var token = '';
    try {
      var url = new URL(location.href);
      token = (url.searchParams.get('t') || '').trim();
      if (token) {
        url.searchParams.delete('t');
        try {
          history.replaceState(history.state, '', url.pathname + (url.searchParams.toString() ? '?' + url.searchParams.toString() : '') + url.hash);
        } catch (err) { /* ignore */ }
      }
    } catch (err) { token = ''; }
    if (!token) token = storeGet(TOKEN_KEY);
    S.token = token;
    if (S.token) {
      storeSet(TOKEN_KEY, S.token);
      enterApp();
    } else {
      showLogin('', false);
    }
  }

  init();
})();
