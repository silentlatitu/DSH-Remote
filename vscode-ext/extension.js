// DSH Remote —— VS Code 侧的调度窗口。走本地 bridge（明文 HTTP + token）。
const vscode = require('vscode');
const http = require('http');
const https = require('https');
const fs = require('fs');
const os = require('os');
const path = require('path');

let out = null;
let panel = null;
let consolePanel = null;
let currentSid = null;
let currentTitle = '';
let pollTimer = null;
let chatDraft = '';
let lastChatKey = '';
let consoleTimer = null;
let consoleGen = 0;
let consolePos = 0;
let consoleKind = 'cmd';
let consolePolling = false;

function readToken() {
  const c = vscode.workspace.getConfiguration('dshRemote');
  let token = (c.get('token') || '').trim();
  if (token) { return token; }
  // 设置里没填时，直接读本机 bridge 的 token 文件（扩展和 bridge 在同一台电脑）
  const candidates = [
    process.env.DSH_REMOTE_TOKEN_FILE,
    path.join(os.homedir(), 'dsh-remote', 'bridge', 'bridge-token.txt'),
  ].filter(Boolean);
  for (const p of candidates) {
    try { token = fs.readFileSync(p, 'utf8').trim(); if (token) { return token; } } catch (e) { /* 继续找 */ }
  }
  return '';
}

function cfg() {
  const c = vscode.workspace.getConfiguration('dshRemote');
  return {
    base: (c.get('baseUrl') || 'http://127.0.0.1:8770').replace(/\/+$/, ''),
    token: readToken(),
    pollMs: c.get('pollMs') === undefined ? 1500 : c.get('pollMs'),
    fileRoot: c.get('fileRoot') || '',
  };
}

function requestRaw(method, pathname, body, timeout) {
  const { base, token } = cfg();
  return new Promise((resolve, reject) => {
    let url;
    try { url = new URL(base + pathname); } catch (e) { return reject(new Error('baseUrl 非法：' + base)); }
    const mod = url.protocol === 'https:' ? https : http;
    const data = body === undefined ? null : Buffer.from(JSON.stringify(body), 'utf8');
    const req = mod.request({
      hostname: url.hostname,
      port: url.port || (url.protocol === 'https:' ? 443 : 80),
      path: url.pathname + url.search,
      method,
      headers: Object.assign({
        'X-Bridge-Token': token,
      }, data ? { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': data.length } : {}),
      timeout: timeout || 30000,
    }, (res) => {
      const chunks = [];
      res.on('data', (c) => chunks.push(c));
      res.on('end', () => {
        const buf = Buffer.concat(chunks);
        if (res.statusCode !== 200) {
          return reject(new Error('HTTP ' + res.statusCode + ' ' + buf.toString('utf8').slice(0, 200)));
        }
        resolve({ status: res.statusCode, headers: res.headers, body: buf });
      });
    });
    req.on('timeout', () => req.destroy(new Error('请求超时')));
    req.on('error', reject);
    if (data) { req.write(data); }
    req.end();
  });
}

async function request(method, pathname, body) {
  const r = await requestRaw(method, pathname, body);
  const text = r.body.toString('utf8');
  try { return JSON.parse(text); } catch (e) { throw new Error('返回不是 JSON：' + text.slice(0, 200)); }
}

function log(s) {
  if (!out) { out = vscode.window.createOutputChannel('DSH Remote'); }
  out.appendLine('[' + new Date().toLocaleTimeString() + '] ' + s);
}

function esc(s) {
  return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
}

async function pickSession() {
  const r = await request('GET', '/api/dsh/sessions?limit=60');
  const items = (r.sessions || []).map((s) => ({
    label: (s.pinned ? '[置顶] ' : '') + ((s.title && s.title.trim()) ? s.title : '(无标题)') + (s.archived ? '  [已归档]' : ''),
    description: (s.running ? '进行中 · ' : '') + (s.cwd || ''),
    sid: s.id,
    title: s.title || '',
    pinned: !!s.pinned,
    archived: !!s.archived,
  }));
  if (!items.length) { throw new Error('没有会话'); }
  const picked = await vscode.window.showQuickPick(items, { placeHolder: '选择 DSH 会话' });
  return picked || null;
}

const MEME_RE = /\[表情\s*[:：]\s*([^\]]+)\](?:\((https?:\/\/[^\s)]+)\))?/g;

function renderTextHtml(raw, base, token) {
  const text = String(raw || '');
  let html = '';
  let last = 0;
  let m;
  MEME_RE.lastIndex = 0;
  while ((m = MEME_RE.exec(text))) {
    html += esc(text.slice(last, m.start())).replace(/\n/g, '<br>');
    const desc = m[1].trim();
    const url = base + '/api/dsh/meme/image?desc=' + encodeURIComponent(desc) + '&t=' + encodeURIComponent(token);
    html += '<img class="meme" src="' + esc(url) + '" alt="' + esc(desc) + '"'
      + ' onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'inline\'">'
      + '<span class="muted" style="display:none">' + esc(desc) + '</span>';
    last = m.end();
  }
  html += esc(text.slice(last)).replace(/\n/g, '<br>');
  return html;
}

function renderChat(body) {
  if (!panel) { return; }
  const { base, token } = cfg();
  const msgs = (body && body.messages) || [];
  const key = JSON.stringify(msgs) + '|' + !!body.hasMore;
  if (key === lastChatKey) { return; }
  lastChatKey = key;
  const html = msgs.map((m) => {
    const role = m.role === 'user' ? '用户' : '助手';
    const cls = m.role === 'user' ? 'me' : 'ai';
    const tools = (m.tools || []).map((t) => t.name).join(' · ');
    const think = m.reasoning ? '<details class="think"><summary>思考</summary>' + esc(m.reasoning).replace(/\n/g, '<br>') + '</details>' : '';
    return '<div class="' + cls + '"><div class="r">' + role + '</div>'
      + renderTextHtml(m.text, base, token)
      + (tools ? '<div class="t">已调用：' + esc(tools) + '</div>' : '') + think + '</div>';
  }).join('');
  panel.webview.html = page(html, body && body.hasMore, base, token, chatDraft);
}

function page(inner, hasMore, base, token, draft) {
  return '<!doctype html><html><head><meta charset="utf-8"><style>'
    + 'body{font-family:var(--vscode-font-family);padding:10px;color:var(--vscode-foreground)}'
    + '.me{background:#2b3a67;color:#fff;border-radius:10px;padding:8px 10px;margin:8px 0 8px auto;max-width:78%;white-space:pre-wrap}'
    + '.ai{padding:8px 2px;line-height:1.6}'
    + '.r{font-size:11px;opacity:.55;margin-bottom:4px}'
    + '.t{font-size:11px;opacity:.6;margin-top:4px}'
    + '.muted{font-size:12px;opacity:.6}'
    + '.meme{max-width:180px;max-height:180px;border-radius:10px;display:block;margin:8px 0}'
    + '.think{font-size:12px;opacity:.7;margin-top:6px}'
    + '.bar{display:flex;gap:6px;margin-bottom:8px;flex-wrap:wrap}'
    + 'input{flex:1;min-width:160px;padding:6px 8px;background:var(--vscode-input-background);color:var(--vscode-input-foreground);border:1px solid var(--vscode-input-border);border-radius:6px}'
    + 'button{padding:6px 10px;border:0;border-radius:6px;background:var(--vscode-button-background);color:var(--vscode-button-foreground);cursor:pointer}'
    + 'button.alt{background:var(--vscode-button-secondaryBackground);color:var(--vscode-button-secondaryForeground)}'
    + '</style></head><body>'
    + '<div class="bar"><input id="m" placeholder="发消息…" value="' + esc(draft) + '"/><button id="s">发送</button>'
    + '<button id="c" class="alt">打断</button><button id="r" class="alt">刷新</button>'
    + '<button id="model" class="alt">模型</button><button id="perm" class="alt">权限</button><button id="mode" class="alt">模式</button></div>'
    + (hasMore ? '<div class="t">还有更早的消息</div>' : '')
    + '<div id="box">' + inner + '</div>'
    + '<script>const vscode=acquireVsCodeApi();'
    + 'const i=document.getElementById("m");'
    + 'i.addEventListener("input",()=>vscode.postMessage({cmd:"draft",text:i.value}));'
    + 'document.getElementById("s").onclick=()=>{if(!i.value.trim())return;vscode.postMessage({cmd:"send",text:i.value});i.value="";};'
    + 'document.getElementById("c").onclick=()=>vscode.postMessage({cmd:"cancel"});'
    + 'document.getElementById("r").onclick=()=>vscode.postMessage({cmd:"refresh"});'
    + 'document.getElementById("model").onclick=()=>vscode.postMessage({cmd:"model"});'
    + 'document.getElementById("perm").onclick=()=>vscode.postMessage({cmd:"permission"});'
    + 'document.getElementById("mode").onclick=()=>vscode.postMessage({cmd:"mode"});'
    + '</script></body></html>';
}

function openChatPanel(sid, title) {
  if (currentSid !== sid) { chatDraft = ''; lastChatKey = ''; }
  currentSid = sid;
  currentTitle = title || '';
  if (!panel) {
    panel = vscode.window.createWebviewPanel('dshChat', 'DSH: ' + (title || '会话'),
      vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
    panel.onDidDispose(() => { stopPoll(); panel = null; currentSid = null; lastChatKey = ''; });
    panel.webview.onDidReceiveMessage(async (msg) => {
      try {
        if (msg.cmd === 'draft') { chatDraft = String(msg.text || ''); return; }
        if (msg.cmd === 'refresh') { lastChatKey = ''; await refreshChat(); return; }
        if (msg.cmd === 'cancel') { await request('POST', '/api/dsh/cancel', { sid: currentSid }); log('已请求打断'); return; }
        if (msg.cmd === 'model') { await chooseModel(currentSid); return; }
        if (msg.cmd === 'permission') { await choosePermission(currentSid); return; }
        if (msg.cmd === 'mode') { await chooseMode(currentSid); return; }
        if (msg.cmd === 'send') {
          chatDraft = '';
          await request('POST', '/api/dsh/send', { sid: currentSid, text: msg.text });
          log('已发送：' + msg.text.slice(0, 60));
          lastChatKey = '';
          await refreshChat();
        }
      } catch (e) { log('失败：' + e.message); vscode.window.showErrorMessage('DSH: ' + e.message); }
    });
  } else {
    panel.title = 'DSH: ' + (title || '会话');
    panel.reveal(vscode.ViewColumn.Beside);
  }
  refreshChat();
  startPoll();
}

async function refreshChat() {
  if (!currentSid) { return; }
  try {
    const body = await request('GET', '/api/dsh/history?sid=' + encodeURIComponent(currentSid) + '&limit=80');
    if (!body.ok) { throw new Error(body.error || '读取失败'); }
    renderChat(body);
  } catch (e) { log('刷新失败：' + e.message); }
}

function startPoll() {
  stopPoll();
  const { pollMs } = cfg();
  if (!pollMs || pollMs <= 0) { return; }
  pollTimer = setInterval(() => { if (panel && currentSid) { refreshChat(); } }, pollMs);
}

function stopPoll() {
  if (pollTimer) { clearInterval(pollTimer); pollTimer = null; }
}

async function ensureSession() {
  if (currentSid) { return { sid: currentSid, title: currentTitle }; }
  const picked = await pickSession();
  if (!picked) { return null; }
  openChatPanel(picked.sid, picked.title);
  return { sid: picked.sid, title: picked.title };
}

async function chooseModel(sid) {
  if (!sid) { const s = await ensureSession(); if (!s) { return; } sid = s.sid; }
  const ctx = await request('GET', '/api/dsh/context?sid=' + encodeURIComponent(sid));
  const cat = (ctx.model && ctx.model.catalog) || {};
  const cur = (ctx.model && ctx.model.current) || {};
  const items = [];
  for (const g of (cat.groups || [])) {
    for (const m of (g.models || [])) {
      items.push({
        label: m.name || m.id,
        description: (g.name || g.id) + (cur.model === m.id && cur.provider === g.id ? '  · 当前' : ''),
        detail: m.description || m.id,
        provider: g.id,
        model: m,
      });
    }
  }
  if (!items.length) { throw new Error('没有可用模型'); }
  const picked = await vscode.window.showQuickPick(items, { placeHolder: '选择模型' });
  if (!picked) { return; }
  let effort = picked.model.reasoning && picked.model.reasoning.defaultEffort;
  const efforts = (picked.model.reasoning && picked.model.reasoning.efforts) || [];
  if (efforts.length) {
    const ePick = await vscode.window.showQuickPick(efforts.map((e) => ({
      label: e.name || e.id, description: e.id + (effort === e.id ? '  · 默认' : ''), detail: e.description || '', id: e.id,
    })), { placeHolder: '推理强度' });
    if (!ePick) { return; }
    effort = ePick.id;
  }
  await request('POST', '/api/dsh/model', { sid, provider: picked.provider, model: picked.model.id, reasoningEffort: effort });
  log('模型已切换：' + picked.label + ' / ' + (effort || '默认'));
  vscode.window.showInformationMessage('DSH: 模型已切换为 ' + picked.label);
}

const PERM_NAMES = {
  'read-only': '只读',
  'workspace-write': '工作区可写',
  'danger-full-access': '完全访问',
};

async function choosePermission(sid) {
  if (!sid) { const s = await ensureSession(); if (!s) { return; } sid = s.sid; }
  const ctx = await request('GET', '/api/dsh/context?sid=' + encodeURIComponent(sid));
  const cat = (ctx.permission && ctx.permission.catalog) || {};
  const cur = (ctx.permission && ctx.permission.current) || '';
  const opts = cat.options || [];
  if (!opts.length) { throw new Error('没有可用权限'); }
  const items = opts.map((o) => ({
    label: PERM_NAMES[o.value] || o.name || o.value,
    description: o.value + (cur === o.value ? '  · 当前' : ''),
    value: o.value,
  }));
  const picked = await vscode.window.showQuickPick(items, { placeHolder: '选择权限' });
  if (!picked) { return; }
  await request('POST', '/api/dsh/permission', { sid, preset: picked.value });
  log('权限已切换为 ' + picked.value);
  vscode.window.showInformationMessage('DSH: 权限已切换为 ' + picked.label);
}

const PRESET_NAMES = {
  standard: '标准',
  ptc: 'PTC',
  minimal: '极简',
  cordis: 'Cordis',
};

async function chooseMode(sid) {
  if (!sid) { const s = await ensureSession(); if (!s) { return; } sid = s.sid; }
  const ctx = await request('GET', '/api/dsh/context?sid=' + encodeURIComponent(sid));
  const r = await request('GET', '/api/dsh/presets');
  const presets = r.presets || [];
  const items = presets.map((p) => ({
    label: PRESET_NAMES[p.id] || p.id,
    description: p.id + (p.isDefault ? ' · 默认' : '') + (ctx.agentPreset === p.id ? ' · 当前' : ''),
    id: p.id,
  }));
  if (!items.length) { throw new Error('没有可用模式'); }
  const picked = await vscode.window.showQuickPick(items, { placeHolder: '选择会话模式（首轮之后不能改，只能新建）' });
  if (!picked) { return; }
  try {
    await request('POST', '/api/dsh/preset', { sid, preset: picked.id });
    log('模式已切换为 ' + picked.id);
    vscode.window.showInformationMessage('DSH: 模式已切换为 ' + picked.label);
  } catch (e) {
    if (/session_started/.test(e.message)) {
      const mk = await vscode.window.showWarningMessage('会话已开始，不能切换模式。要用「' + picked.label + '」新建一个对话吗？', '新建对话', '取消');
      if (mk === '新建对话') {
        const cwd = await vscode.window.showInputBox({
          prompt: '新会话的工作目录（留空用默认）',
          value: (vscode.workspace.workspaceFolders || [])[0] ? vscode.workspace.workspaceFolders[0].uri.fsPath : '',
        });
        if (cwd === undefined) { return; }
        const nr = await request('POST', '/api/dsh/new', cwd ? { cwd, agentPreset: picked.id } : { agentPreset: picked.id });
        if (nr.ok) { openChatPanel(nr.sid, '新对话'); }
      }
    } else { throw e; }
  }
}

// ---------- 控制台（持久 shell） ----------

function consolePage() {
  const { base, token } = cfg();
  return '<!doctype html><html><head><meta charset="utf-8"><style>'
    + 'html,body{height:100%;margin:0;padding:0;font-family:var(--vscode-font-family);}'
    + 'body{display:flex;flex-direction:column;background:#0f1115;color:#d8dee9}'
    + '.bar{display:flex;gap:6px;padding:8px;background:#161a21;align-items:center}'
    + 'select{padding:5px 8px;background:#0f1115;color:#d8dee9;border:1px solid #2a3140;border-radius:6px}'
    + 'button{padding:5px 10px;border:0;border-radius:6px;background:#2b3a67;color:#fff;cursor:pointer}'
    + '#out{flex:1;overflow:auto;margin:0;padding:10px;white-space:pre-wrap;word-break:break-all;font-family:Consolas,monospace;font-size:13px}'
    + '#row{display:flex;gap:6px;padding:8px;background:#161a21}'
    + '#inp{flex:1;padding:6px 8px;background:#0f1115;color:#d8dee9;border:1px solid #2a3140;border-radius:6px;font-family:Consolas,monospace}'
    + '</style></head><body>'
    + '<div class="bar"><select id="sh"><option value="cmd">cmd</option><option value="powershell">PowerShell</option><option value="bash">Git Bash</option></select>'
    + '<button id="restart">重启 shell</button><button id="clear">清屏</button></div>'
    + '<pre id="out"></pre>'
    + '<div id="row"><input id="inp" placeholder="输入命令，回车执行"/><button id="run">执行</button></div>'
    + '<script>const vscode=acquireVsCodeApi();'
    + 'const out=document.getElementById("out");'
    + 'const inp=document.getElementById("inp");'
    + 'const sh=document.getElementById("sh");'
    + 'function send(){const t=inp.value;if(!t)return;vscode.postMessage({cmd:"write",data:t+"\\r\\n"});inp.value="";}'
    + 'document.getElementById("run").onclick=send;'
    + 'inp.addEventListener("keydown",(e)=>{if(e.key==="Enter"){send();}});'
    + 'document.getElementById("clear").onclick=()=>{out.textContent="";};'
    + 'document.getElementById("restart").onclick=()=>vscode.postMessage({cmd:"restart"});'
    + 'sh.onchange=()=>vscode.postMessage({cmd:"shell",shell:sh.value});'
    + 'window.addEventListener("message",(e)=>{const m=e.data||{};'
    + 'if(m.cmd==="output"){out.textContent+=m.data;out.scrollTop=out.scrollHeight;}'
    + 'else if(m.cmd==="clear"){out.textContent="";}});'
    + '</script></body></html>';
}

function stopConsolePoll() {
  consoleGen++;
  consolePolling = false;
  if (consoleTimer) { clearTimeout(consoleTimer); consoleTimer = null; }
}

function startConsolePoll(gen) {
  const tick = async () => {
    if (!consolePanel || gen !== consoleGen) { return; }
    try {
      const r = await request('GET', '/api/shell/read?since=' + consolePos);
      if (r && r.ok) {
        consolePos = r.pos || consolePos;
        if (r.data) { consolePanel.webview.postMessage({ cmd: 'output', data: r.data }); }
      }
    } catch (e) { /* 面板关闭或 bridge 暂时不可用 */ }
    if (consolePanel && gen === consoleGen) {
      consoleTimer = setTimeout(tick, 400);
    }
  };
  tick();
}

async function openConsolePanel() {
  if (!consolePanel) {
    consolePanel = vscode.window.createWebviewPanel('dshConsole', 'DSH: 控制台',
      vscode.ViewColumn.Beside, { enableScripts: true, retainContextWhenHidden: true });
    consolePanel.webview.html = consolePage();
    consolePanel.webview.onDidReceiveMessage(async (msg) => {
      try {
        if (msg.cmd === 'write') { await request('POST', '/api/shell/write', { data: msg.data }); }
        else if (msg.cmd === 'shell') {
          consoleKind = msg.shell || 'cmd';
          stopConsolePoll();
          await request('POST', '/api/shell/close', {});
          await request('POST', '/api/shell/open', { shell: consoleKind });
          consolePos = 0;
          consolePanel.webview.postMessage({ cmd: 'clear' });
          consolePanel.title = 'DSH: 控制台 (' + consoleKind + ')';
          const gen = consoleGen;
          startConsolePoll(gen);
        } else if (msg.cmd === 'restart') {
          stopConsolePoll();
          await request('POST', '/api/shell/close', {});
          await request('POST', '/api/shell/open', { shell: consoleKind });
          consolePos = 0;
          consolePanel.webview.postMessage({ cmd: 'clear' });
          const gen = consoleGen;
          startConsolePoll(gen);
        }
      } catch (e) { log('控制台失败：' + e.message); }
    });
    consolePanel.onDidDispose(() => {
      stopConsolePoll();
      consolePanel = null;
      request('POST', '/api/shell/close', {}).catch(() => {});
    });
    consoleKind = 'cmd';
    await request('POST', '/api/shell/open', { shell: consoleKind });
    consolePos = 0;
    consolePanel.title = 'DSH: 控制台 (' + consoleKind + ')';
    const gen = consoleGen;
    startConsolePoll(gen);
  } else {
    consolePanel.reveal(vscode.ViewColumn.Beside);
  }
}

// ---------- 会话操作 ----------

async function sessionMenu() {
  let sid = currentSid;
  let title = currentTitle;
  let pinned = false;
  let archived = false;
  if (!sid) {
    const p = await pickSession();
    if (!p) { return; }
    sid = p.sid; title = p.title; pinned = p.pinned; archived = p.archived;
  } else {
    const r = await request('GET', '/api/dsh/sessions?limit=60');
    const one = (r.sessions || []).find((s) => s.id === sid);
    if (one) { title = one.title || title; pinned = !!one.pinned; archived = !!one.archived; }
  }
  const actions = [
    { label: '重命名', id: 'rename' },
    { label: pinned ? '取消置顶' : '置顶', id: 'pin' },
    { label: archived ? '取消归档' : '归档', id: 'archive' },
  ];
  const picked = await vscode.window.showQuickPick(actions, { placeHolder: '会话操作：' + (title || sid) });
  if (!picked) { return; }
  if (picked.id === 'rename') {
    const t = await vscode.window.showInputBox({ prompt: '新标题', value: title || '' });
    if (!t) { return; }
    await request('POST', '/api/dsh/rename', { sid, title: t });
    if (sid === currentSid) { currentTitle = t; }
    log('已重命名：' + t);
  } else if (picked.id === 'pin') {
    await request('POST', '/api/dsh/pin', { sid, on: !pinned });
    log((pinned ? '已取消置顶：' : '已置顶：') + (title || sid));
  } else if (picked.id === 'archive') {
    await request('POST', '/api/dsh/archive', { sid, on: !archived });
    log((archived ? '已取消归档：' : '已归档：') + (title || sid));
  }
  lastChatKey = '';
  if (panel && sid === currentSid) { refreshChat(); }
}

async function searchSessions() {
  const q = await vscode.window.showInputBox({ prompt: '搜索会话标题/工作目录' });
  if (!q || !q.trim()) { return; }
  const r = await request('GET', '/api/dsh/search?q=' + encodeURIComponent(q.trim()));
  const items = (r.items || []).map((it) => ({
    label: it.snippet || it.sid,
    description: (it.running ? '进行中 · ' : '') + it.sid,
    sid: it.sid,
  }));
  if (!items.length) { vscode.window.showInformationMessage('DSH: 没找到会话'); return; }
  const picked = await vscode.window.showQuickPick(items, { placeHolder: '选择会话' });
  if (picked) { openChatPanel(picked.sid, ''); }
}

async function showStatus() {
  const r = await request('GET', '/api/status');
  const msg = 'DSH ' + (r.dshRunning ? '运行中 (pid ' + r.dshPid + ')' : '未运行') + ' · RPC ' + (r.rpc ? '正常' : '不可用');
  log(msg);
  vscode.window.showInformationMessage('DSH Remote: ' + msg);
}

function activate(context) {
  out = vscode.window.createOutputChannel('DSH Remote');
  const reg = (id, fn) => context.subscriptions.push(vscode.commands.registerCommand(id, fn));

  reg('dshRemote.sessions', async () => {
    try {
      const p = await pickSession();
      if (!p) { return; }
      openChatPanel(p.sid, p.title);
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.openChat', async () => {
    if (currentSid) { openChatPanel(currentSid, currentTitle); return; }
    await vscode.commands.executeCommand('dshRemote.sessions');
  });

  reg('dshRemote.send', async () => {
    try {
      const s = await ensureSession();
      if (!s) { return; }
      const text = await vscode.window.showInputBox({ prompt: '发送到 DSH 会话', placeHolder: '输入消息' });
      if (!text) { return; }
      await request('POST', '/api/dsh/send', { sid: s.sid, text });
      log('已发送：' + text.slice(0, 60));
      lastChatKey = '';
      await refreshChat();
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.newSession', async () => {
    try {
      const cwd = await vscode.window.showInputBox({
        prompt: '新会话的工作目录（留空用默认）',
        value: (vscode.workspace.workspaceFolders || [])[0] ? vscode.workspace.workspaceFolders[0].uri.fsPath : '',
      });
      if (cwd === undefined) { return; }
      const body = cwd ? { cwd } : {};
      const r = await request('POST', '/api/dsh/new', body);
      if (!r.ok) { throw new Error(r.error || '创建失败'); }
      log('新会话 ' + r.sid);
      openChatPanel(r.sid, '新对话');
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.cancel', async () => {
    try {
      const s = await ensureSession();
      if (!s) { return; }
      await request('POST', '/api/dsh/cancel', { sid: s.sid });
      log('已请求打断');
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.model', async () => {
    try { await chooseModel(currentSid); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.permission', async () => {
    try { await choosePermission(currentSid); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.mode', async () => {
    try { await chooseMode(currentSid); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.sessionMenu', async () => {
    try { await sessionMenu(); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.search', async () => {
    try { await searchSessions(); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.status', async () => {
    try { await showStatus(); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.console', async () => {
    try { await openConsolePanel(); } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.exec', async () => {
    try {
      const cmd = await vscode.window.showInputBox({ prompt: '在电脑上执行（cmd.exe）', placeHolder: '例如 dir C:\\Users' });
      if (!cmd) { return; }
      const r = await request('POST', '/api/exec', { cmd });
      out.show(true);
      log('$ ' + cmd + '  (' + r.ms + 'ms, code=' + r.code + ')');
      if (r.stdout) { out.appendLine(r.stdout); }
      if (r.stderr) { out.appendLine('[stderr] ' + r.stderr); }
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.screen', async () => {
    try {
      const { base, token } = cfg();
      const buf = await new Promise((resolve, reject) => {
        const url = new URL(base + '/api/screen.jpg');
        const mod = url.protocol === 'https:' ? https : http;
        mod.get({ hostname: url.hostname, port: url.port || 80, path: url.pathname, headers: { 'X-Bridge-Token': token } }, (res) => {
          const chunks = [];
          res.on('data', (c) => chunks.push(c));
          res.on('end', () => resolve(Buffer.concat(chunks)));
        }).on('error', reject);
      });
      const file = path.join(os.tmpdir(), 'dsh-screen-' + Date.now() + '.jpg');
      fs.writeFileSync(file, buf);
      await vscode.commands.executeCommand('vscode.open', vscode.Uri.file(file));
      log('截图已保存 ' + file + ' (' + buf.length + ' 字节)');
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.browseFiles', async () => {
    try {
      const root = (cfg().fileRoot || os.homedir());
      let path = '.';
      for (;;) {
        const r = await request('GET', '/api/files/list?root=' + encodeURIComponent(root)
          + '&path=' + encodeURIComponent(path));
        if (!r.ok) { throw new Error(r.error || '列目录失败'); }
        const items = [];
        if (path !== '.') { items.push({ label: '$(arrow-up) 上一级', up: true }); }
        for (const e of (r.entries || [])) {
          const isDir = e.type === 'directory' || e.type === 'dir';
          items.push({
            label: (isDir ? '$(folder) ' : '$(file) ') + e.name,
            description: isDir ? '' : String(e.size === undefined ? '' : e.size),
            isDir,
            name: e.name,
          });
        }
        const picked = await vscode.window.showQuickPick(items, {
          placeHolder: root + '\\' + path.replace(/\//g, '\\'),
        });
        if (!picked) { return; }
        if (picked.up) {
          path = path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : '.';
          continue;
        }
        const child = path === '.' ? picked.name : path + '/' + picked.name;
        if (picked.isDir) { path = child; continue; }
        const f = await request('GET', '/api/files/read?root=' + encodeURIComponent(root)
          + '&path=' + encodeURIComponent(child));
        if (!f.ok) { throw new Error(f.error || '读取失败'); }
        const doc = await vscode.workspace.openTextDocument({ content: f.text || '' });
        await vscode.window.showTextDocument(doc, vscode.ViewColumn.Active);
        log('打开 ' + f.path + ' (' + f.bytes + ' 字节)');
        return;
      }
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  reg('dshRemote.sendFile', async () => {
    try {
      const s = await ensureSession();
      if (!s) { return; }
      const editor = vscode.window.activeTextEditor;
      let filePath = editor ? editor.document.uri.fsPath : null;
      if (!filePath) {
        const picked = await vscode.window.showOpenDialog({ canSelectMany: false });
        if (!picked || !picked.length) { return; }
        filePath = picked[0].fsPath;
      }
      const buf = fs.readFileSync(filePath);
      if (buf.length > 6 * 1024 * 1024) { throw new Error('文件超过 6MB'); }
      const note = await vscode.window.showInputBox({ prompt: '附一句话（留空回车直接发送）', value: '' });
      if (note === undefined) { return; }
      const r = await request('POST', '/api/dsh/send', {
        sid: s.sid,
        text: note || '',
        files: [{ name: path.basename(filePath), data: buf.toString('base64') }],
      });
      if (!r.ok) { throw new Error(r.error || '发送失败'); }
      log('已发送文件 ' + path.basename(filePath));
      lastChatKey = '';
      await refreshChat();
    } catch (e) { vscode.window.showErrorMessage('DSH: ' + e.message); }
  });

  log('DSH Remote 已激活，bridge = ' + cfg().base);
}

function deactivate() {
  stopPoll();
  stopConsolePoll();
  if (consolePanel) { consolePanel.dispose(); consolePanel = null; }
}

module.exports = { activate, deactivate };
