# -*- coding: utf-8 -*-
"""直接调本地 DeepSeek Harness 的 /api 接口（cookie 鉴权 + typert RPC 信封）。

接口形状来自 asar 里的 descriptor：
  /dsh/node_modules/@deepseek-ai/dsh-api-session-controller/lib/typert.host.js
所有 session/* 接口都只有一个参数 request，且必须 with_request=False。
"""
import base64, hashlib, hmac, json, os, re, threading, time, urllib.parse, urllib.request, uuid

AUTH = os.environ.get("DSH_AUTHORITY", "")
_AUTH_AT = 0.0


def _candidate_authorities():
    """DSH 进程所有本机 LISTENING 端口（同一进程里插件也会开自己的端口，比如 Our Free Model 网关 8326）。"""
    import subprocess
    out = []
    try:
        pids = set()
        for image in ("DeepSeek Harness.exe", "DSH NEXT.exe"):
            tl = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + image, "/FO", "CSV", "/NH"],
                                capture_output=True, text=True, timeout=15).stdout
            for line in tl.splitlines():
                parts = [p.strip('"') for p in line.split(",")]
                if len(parts) >= 2 and parts[0].lower() == image.lower():
                    pids.add(parts[1])
        if not pids:
            return out
        ns = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, timeout=20).stdout
        for line in ns.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[0] == "TCP" and parts[3] == "LISTENING" and parts[4] in pids:
                host, _, port = parts[1].rpartition(":")
                if host in ("127.0.0.1", "0.0.0.0", "[::1]"):
                    cand = "127.0.0.1:" + port
                    if cand not in out:
                        out.append(cand)
    except Exception:
        return out
    return out


def _cookie_for(a):
    secret = _secret()
    name = "dsh-auth-" + _b64(hashlib.sha256(a.encode()).digest())
    now = int(time.time() * 1000)
    body = _b64(json.dumps({"version": 1, "authority": a, "issuedAt": now,
                            "expiresAt": now + 86400000}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return name + "=v1." + body + "." + sig


def _probe_authority(a):
    """用 session/list 探测这个端口是不是 DSH 的正式 RPC 服务（排除插件自己的网关端口）。"""
    try:
        env = {"type": "client-request", "rpcId": uuid.uuid4().hex,
               "method": "session/list", "payload": {"args": {"_request": {}}}}
        req = urllib.request.Request("http://" + a + "/api/session/list", method="POST")
        req.add_header("Cookie", _cookie_for(a))
        req.add_header("Content-Type", "application/json")
        req.data = json.dumps(env).encode()
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode("utf-8"))
            return bool((data.get("result") or {}).get("ok"))
    except Exception:
        return False


def discover_authority():
    """DSH 每次启动端口都会变；多个本机监听端口里只认能通过 session/list 鉴权的那个。"""
    for cand in _candidate_authorities():
        if _probe_authority(cand):
            return cand
    return None


def authority(force=False):
    global AUTH, _AUTH_AT
    if not force and AUTH and time.time() - _AUTH_AT < 600:
        return AUTH
    fixed = os.environ.get("DSH_AUTHORITY")
    if fixed:
        AUTH = fixed
        _AUTH_AT = time.time()
        return AUTH
    cands = _candidate_authorities()
    found = None
    if AUTH and AUTH in cands and _probe_authority(AUTH):
        found = AUTH
    else:
        for cand in cands:
            if cand == AUTH:
                continue
            if _probe_authority(cand):
                found = cand
                break
    if found:
        AUTH = found
        _AUTH_AT = time.time()
    return AUTH
CRED = os.path.join(os.path.expanduser("~"), ".dsh", ".credentials.yaml")


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _secret():
    raw = open(CRED, "r", encoding="utf-8").read()
    m = re.search(r"client-connection/browser-session:[\s\S]{0,400}?secret:\s*(\S+)", raw)
    if not m:
        raise RuntimeError("找不到 browser-session secret")
    s = m.group(1).strip()
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def cookie():
    return _cookie_for(authority())


def rpc(endpoint, args=None, timeout=20, with_request=True):
    method = endpoint
    env = {"type": "client-request", "rpcId": uuid.uuid4().hex,
           "method": method, "payload": {"args": dict(args or {}, **({"_request": {}} if with_request else {}))}}
    last_exc = None
    for attempt in (0, 1):
        try:
            req = urllib.request.Request("http://" + authority() + "/api/" + endpoint, method="POST")
            req.add_header("Cookie", cookie())
            req.add_header("Content-Type", "application/json")
            req.data = json.dumps(env).encode()
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            result = data.get("result") or {}
            if not result.get("ok"):
                raise RuntimeError((result.get("error") or {}).get("message", "rpc failed"))
            return result.get("value")
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                try:
                    authority(force=True)
                except Exception:
                    pass
    raise last_exc


# ---------- 业务封装 ----------

_WORKSPACE_FILE = os.path.join(os.path.expanduser("~"), ".dsh", "storages", "workspace.json")
_ws_lock = threading.Lock()
_ws_cache = {"key": None, "pinned": set(), "archived": set(), "workspaces": {}, "default_ws": None}


def workspace_flags():
    """置顶/归档会话 id（DSH 把它们存在 workspace.json 的 global 里，不随 session/list 下发）。"""
    with _ws_lock:
        try:
            st = os.stat(_WORKSPACE_FILE)
            key = (st.st_mtime_ns, st.st_size)
        except Exception:
            return set(), set()
        if _ws_cache["key"] == key:
            return _ws_cache["pinned"], _ws_cache["archived"]
        workspaces = {}
        default_ws = None
        try:
            data = json.load(open(_WORKSPACE_FILE, "r", encoding="utf-8"))
            g = data.get("global") or {}
            pinned = set(g.get("pinnedSessionIds") or [])
            archived = set(g.get("archivedSessionIds") or [])
            default_ws = g.get("defaultWorkspaceId")
            tables = data.get("tables") or {}
            for wid, w in (tables.get("workspaces") or {}).items():
                if isinstance(w, dict):
                    workspaces[wid] = {"path": w.get("path") or "",
                                       "title": w.get("title") or "",
                                       "sessionIds": list(w.get("sessionIds") or [])}
        except Exception:
            pinned, archived = set(), set()
        _ws_cache.update({"key": key, "pinned": pinned, "archived": archived,
                          "workspaces": workspaces, "default_ws": default_ws})
        return pinned, archived


def _norm_ws_path(p):
    if not p:
        return ""
    try:
        p = os.path.realpath(p)
    except Exception:
        p = os.path.abspath(p)
    return os.path.normcase(os.path.normpath(p))


def workspace_id_for_path(cwd):
    """把会话目录匹配到 DSH 的 Workspace 实体（精确或最长前缀），让手机建会话也归到工作区。"""
    if not cwd:
        return None
    workspace_flags()
    ws = _ws_cache.get("workspaces") or {}
    target = _norm_ws_path(cwd)
    best = None
    for wid, w in ws.items():
        wp = _norm_ws_path(w.get("path"))
        if not wp:
            continue
        if target == wp:
            return wid
        prefix = wp if wp.endswith(os.sep) else wp + os.sep
        if target.startswith(prefix):
            if best is None or len(wp) > best[1]:
                best = (wid, len(wp))
    return best[0] if best else None


def default_workspace_id():
    """没传 cwd 时，按 DSH 默认工作区或最近活跃会话所属工作区归属。"""
    workspace_flags()
    ws = _ws_cache.get("workspaces") or {}
    if not ws:
        return None
    d = _ws_cache.get("default_ws")
    if d in ws:
        return d
    _, archived = workspace_flags()
    try:
        items = (rpc("session/list") or {}).get("items") or []
    except Exception:
        return None
    items = [it for it in items if it.get("sessionId") not in archived]
    items.sort(key=lambda it: -(it.get("updatedAt") or 0))
    for it in items:
        sid = it.get("sessionId")
        for wid, w in ws.items():
            if sid in (w.get("sessionIds") or []):
                return wid
    return None


def sessions(limit=60, include_blank=False, archived="all"):
    items = (rpc("session/list") or {}).get("items") or []
    pinned, archived_set = workspace_flags()
    out = []
    for it in items:
        proj = ((it.get("projections") or {}).get("values") or {})
        if not include_blank and (it.get("blank") or not proj.get("sessionListMetadata", {}).get("lastPromptAt")):
            continue
        model = ((proj.get("modelSelection") or {}).get("lastUsed") or {})
        sid = it.get("sessionId")
        out.append({
            "id": sid,
            "title": proj.get("title") or "",
            "cwd": it.get("cwd") or proj.get("workingDirectory") or "",
            "running": bool(it.get("running")),
            "updatedAt": it.get("updatedAt") or 0,
            "model": model.get("model") or "",
            "permission": (proj.get("permissions") or {}).get("currentValue") or "",
            "pinned": sid in pinned,
            "archived": sid in archived_set,
        })
    mode = str(archived or "all").strip().lower()
    if mode == "exclude":
        out = [x for x in out if not x["archived"]]
    elif mode == "only":
        out = [x for x in out if x["archived"]]
    out.sort(key=lambda x: -(x["updatedAt"] or 0))
    return out[:limit]


def _addr(sid):
    return {"kind": "session", "sessionId": sid}


def events(sid, max_messages=60, before_seq=None, through_seq=None):
    req = {"address": _addr(sid), "maxMessages": int(max_messages)}
    if before_seq is not None:
        req["beforeSeq"] = int(before_seq)
    if through_seq is not None:
        req["throughSeq"] = int(through_seq)
    return rpc("session/events", {"request": req}, with_request=False, timeout=40)


def _text_of(content):
    parts = []
    for c in content or []:
        if c.get("type") == "text":
            parts.append(c.get("text") or "")
        elif c.get("type") == "image":
            parts.append("[图片]")
        elif c.get("type") == "file":
            parts.append("[文件]")
    return "".join(parts).strip()


def _text_only(content):
    return "".join(c.get("text") or "" for c in content or [] if c.get("type") == "text").strip()


def _format_tool_args(raw):
    """把工具参数字符串 JSON 展开成 key: value 多行，避免手机端看到一整串转义 JSON。"""
    obj = raw
    if isinstance(obj, str):
        try:
            obj = json.loads(obj)
        except Exception:
            return raw.replace("\\n", "\n")[:1200]
    if isinstance(obj, dict):
        lines = []
        for k, v in obj.items():
            if isinstance(v, str):
                sv = v
            else:
                try:
                    sv = json.dumps(v, ensure_ascii=False)
                except Exception:
                    sv = str(v)
            if len(sv) > 300:
                sv = sv[:300] + "…"
            lines.append("%s: %s" % (k, sv))
            if len(lines) >= 12:
                break
        if lines:
            return "\n".join(lines)
    try:
        return json.dumps(obj, ensure_ascii=False)[:1200]
    except Exception:
        return str(raw)[:1200]


def _images_of(content):
    out = []
    for c in content or []:
        if c.get("type") != "image":
            continue
        att = c.get("attachment") or {}
        aid = att.get("attachmentId") or ""
        if not aid:
            continue
        out.append({"id": aid, "mediaType": att.get("mediaType") or "image/jpeg",
                    "width": att.get("width"), "height": att.get("height"),
                    "name": att.get("name") or ""})
    return out


def messages(sid, max_messages=60, before_seq=None):
    """把 events 折成手机端可渲染的消息列表。图片在 messages[i].images（附件 id），由 /api/dsh/attachment 取。"""
    page = events(sid, max_messages, before_seq)
    msgs = []
    for rec in page.get("records") or []:
        ev = rec.get("event") or {}
        t = ev.get("type")
        d = ev.get("data") or {}
        seq = ev.get("seq")
        tm = ev.get("time")
        if t == "user/message":
            src = (d.get("source") or {})
            if src.get("kind") not in (None, "user"):
                continue
            txt = _text_only(d.get("content"))
            if txt.startswith("<system-reminder>"):
                continue
            msg = {"seq": seq, "role": "user", "text": txt, "time": tm}
            imgs = _images_of(d.get("content"))
            if imgs:
                msg["images"] = imgs
            msgs.append(msg)
        elif t == "assistant/message":
            blocks = ((d.get("message") or {}).get("content")) or []
            txt = ""
            tools = []
            files = []
            think = ""
            for b in blocks:
                if b.get("type") == "text":
                    txt += b.get("text") or ""
                elif b.get("type") == "reasoning":
                    think += b.get("text") or ""
                elif b.get("type") == "tool-call":
                    name = b.get("name") or ""
                    raw = b.get("arguments") or ""
                    tools.append({"name": name, "args": raw[:400]})
                    if str(name).lower() in ("write", "create", "write_file", "apply_patch"):
                        try:
                            a = json.loads(raw) if isinstance(raw, str) else (raw or {})
                            for key in ("file_path", "path", "target", "target_file", "filename"):
                                p = a.get(key)
                                if isinstance(p, str) and p.strip():
                                    files.append(p.strip())
                                    break
                        except Exception:
                            pass
            think_out = think.strip()
            if len(think_out) > 4000:
                think_out = think_out[:4000] + "\n…（思考过长已截断）"
            msg = {"seq": seq, "role": "assistant", "text": txt.strip(), "reasoning": think_out,
                   "tools": tools, "time": tm, "usage": d.get("usage"),
                   "messageId": (d.get("message") or {}).get("id") or ""}
            if files:
                files = [p for p in dict.fromkeys(files) if (not os.path.isabs(p)) or os.path.exists(p)]
            if files:
                msg["files"] = files
            imgs = _images_of(blocks)
            if imgs:
                msg["images"] = imgs
            msgs.append(msg)
        elif t == "turn/end":
            msgs.append({"seq": seq, "role": "meta", "text": "", "time": tm,
                         "turn": d.get("turn"), "reason": (d.get("reason") or {}).get("kind")})
        elif t == "system/message":
            continue
        elif t == "session/title":
            pass
        elif t.endswith("/message") or t == "error":
            continue
    return {"sid": sid, "cursor": page.get("cursor"), "hasMore": bool(page.get("hasMore")),
            "messages": [m for m in msgs if m["role"] != "meta" or m.get("reason") != "completed"]}


_generated_cache = {}


def export_conversation(sid):
    """整段会话导出 Markdown（用户/助手正文 + 生成文件清单），走 DSH 现有 session/events。"""
    page = events(sid, 2000) or {}
    recs = page.get("records") or []
    seen_seq = set(r.get("seq") for r in recs if isinstance(r, dict))
    guard = 0
    while page.get("hasMore") and recs and guard < 20:
        guard += 1
        first_seq = recs[0].get("seq")
        if not isinstance(first_seq, int) or first_seq <= 0:
            break
        page = events(sid, 2000, before_seq=first_seq) or {}
        more = page.get("records") or []
        new = [r for r in more if r.get("seq") not in seen_seq]
        if not new:
            break
        recs = new + recs
        for r in new:
            seen_seq.add(r.get("seq"))
    v = {}
    try:
        v = (projections(sid) or {}).get("values") or {}
    except Exception:
        pass
    title = str(v.get("title") or "")
    sel = v.get("modelSelection") or {}
    model = sel.get("lastUsed") or sel.get("next") or {}
    model_label = ""
    if isinstance(model, dict):
        model_label = ("%s / %s" % (model.get("provider") or "", model.get("model") or "")).strip(" /")
    entries = []
    files = []
    seen_files = set()
    for rec in recs:
        e = rec.get("event") or {}
        t = e.get("type")
        d = e.get("data") or {}
        if t == "user/message":
            if (d.get("source") or {}).get("kind") not in (None, "user"):
                continue
            text = _text_of(d.get("content"))
            if not text or text.startswith("<system-reminder>"):
                continue
            entries.append(("user", text))
        elif t == "assistant/message":
            blocks = ((d.get("message") or {}).get("content")) or []
            text = "".join(b.get("text") or "" for b in blocks if b.get("type") == "text").strip()
            if text:
                entries.append(("assistant", text))
        elif t == "tool/call":
            name = str(d.get("name") or "")
            if name not in ("write", "create", "write_file", "apply_patch"):
                continue
            args = d.get("arguments")
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except Exception:
                    args = {}
            p = (args or {}).get("file_path") or (args or {}).get("path")
            if not p:
                continue
            p = str(p)
            if p not in seen_files and (not os.path.isabs(p) or os.path.exists(p)):
                seen_files.add(p)
                files.append(p)
    lines = []
    lines.append("# " + (title or "DSH 会话"))
    lines.append("")
    lines.append("- 会话 ID：" + sid)
    if model_label:
        lines.append("- 模型：" + model_label)
    lines.append("- 消息数：" + str(len(entries)))
    lines.append("")
    for role, text in entries:
        lines.append("## " + ("你" if role == "user" else "DeepSeek"))
        lines.append("")
        lines.append(text)
        lines.append("")
    if files:
        lines.append("## 生成的文件")
        lines.append("")
        for p in files:
            lines.append("- " + p)
        lines.append("")
    return {"sid": sid, "title": title, "markdown": "\n".join(lines), "files": files}


def generated_files(sid, refresh=False):
    """全会话扫描 write/create 工具调用产出的文件（不限于当前历史窗口）。"""
    now = time.time()
    cached = _generated_cache.get(sid)
    if cached and not refresh and now - cached["t"] < 20:
        return cached["files"]
    try:
        r = events(sid, 2000) or {}
    except Exception:
        return cached["files"] if cached else []
    files = []
    seen = set()
    for rec in (r.get("records") or []):
        e = rec.get("event") or {}
        if e.get("type") != "tool/call":
            continue
        d = e.get("data") or {}
        name = str(d.get("name") or "")
        if name not in ("write", "create", "write_file", "apply_patch"):
            continue
        args = d.get("arguments")
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:
                args = {}
        if not isinstance(args, dict):
            continue
        p = (args.get("file_path") or args.get("path") or args.get("target")
             or args.get("target_file") or args.get("filename"))
        if not p:
            continue
        p = str(p).strip()
        if not p or p in seen:
            continue
        if os.path.isabs(p) and not os.path.exists(p):
            continue
        seen.add(p)
        files.append(p)
    files = files[-300:]
    _generated_cache[sid] = {"t": now, "files": files}
    return files


def session_stats(sid):
    """会话统计、缓存命中率、上下文占用，全部来自 DSH 的 session/projections。"""
    r = projections(sid) or {}
    v = r.get("values") or {}
    stats = v.get("sessionStats") or {}
    usage = v.get("tokenUsage") or {}
    pressure = v.get("contextPressure") or {}
    breakdown = v.get("contextBreakdown") or {}
    sel = v.get("modelSelection") or {}
    model = sel.get("lastUsed") or sel.get("next") or {}
    uncached = int(usage.get("uncachedInputTokens") or 0)
    cache_read = int(usage.get("cacheReadTokens") or 0)
    cache_write = int(usage.get("cacheWriteTokens") or 0)
    prompt = uncached + cache_read + cache_write
    return {
        "sid": sid,
        "asOfSeq": r.get("asOfSeq"),
        "sessionStats": stats,
        "tokenUsage": usage,
        "contextPressure": pressure,
        "contextBreakdown": breakdown,
        "model": model,
        "cacheHitRate": (cache_read / prompt) if prompt > 0 else None,
        "promptTokens": prompt,
    }


def pending_messages(sid, existing=None):
    """把 session/state 里的排队/插话消息折成手机端可显示的 pending 用户消息。"""
    try:
        st = state(sid) or {}
    except Exception:
        return []
    queue = st.get("queue") or []
    if not isinstance(queue, list):
        return []
    existing_texts = set()
    for m in (existing or []):
        if m.get("role") == "user":
            existing_texts.add((m.get("text") or "").strip())
    out = []
    for i, item in enumerate(queue):
        if not isinstance(item, dict):
            continue
        placement = str(item.get("placement") or "queued")
        content = item.get("content") or []
        text = _text_only(content)
        if text.startswith("<system-reminder>"):
            continue
        if not text:
            if any(isinstance(c, dict) and c.get("type") == "image" for c in content):
                text = "[图片]"
            elif any(isinstance(c, dict) and c.get("type") == "file" for c in content):
                text = "[文件]"
        if not text or text.strip() in existing_texts:
            continue
        out.append({"seq": 900000 + i, "role": "user", "text": text, "pending": True,
                    "placement": placement, "time": int(time.time() * 1000)})
    return out


def trajectory(sid, limit=160):
    """把 session/events 折成按轮次的轨迹：用户/助手/工具调用、耗时、token。"""
    page = events(sid, max_messages=limit)
    records = page.get("records") or []
    turns = []
    by_turn = {}
    calls = {}
    last_turn = None
    last_step = None

    def get_turn(no, tm):
        nonlocal last_turn
        if no is None:
            no = last_turn if last_turn is not None else 0
        t = by_turn.get(no)
        if t is None:
            t = {"turn": no, "start": tm or 0, "end": 0, "items": [], "reason": "",
                 "usage": {"inputTokens": 0, "outputTokens": 0, "cacheReadTokens": 0,
                           "cacheWriteTokens": 0, "totalTokens": 0}}
            by_turn[no] = t
            turns.append(t)
        if last_turn is None or (isinstance(no, int) and isinstance(last_turn, int) and no >= last_turn):
            last_turn = no
        return t

    for rec in records:
        ev = rec.get("event") or {}
        t = ev.get("type")
        d = ev.get("data") or {}
        tm = ev.get("time") or 0
        if t == "turn/start":
            no = d.get("turn")
            tr = get_turn(no, tm)
            if tm and (not tr["start"] or tm < tr["start"]):
                tr["start"] = tm
            last_step = None
        elif t == "turn/end":
            tr = get_turn(d.get("turn"), tm)
            tr["end"] = tm
            tr["reason"] = (d.get("reason") or {}).get("kind") or ""
        elif t == "step/start":
            last_step = (d.get("turn"), d.get("step"))
        elif t == "user/message":
            src = d.get("source") or {}
            if src.get("kind") not in (None, "user"):
                continue
            txt = _text_only(d.get("content"))
            if not txt or txt.startswith("<system-reminder>"):
                continue
            tr = get_turn(last_step[0] if last_step else last_turn, tm)
            tr["items"].append({"kind": "user", "time": tm, "text": txt[:1200]})
        elif t == "assistant/message":
            tr = get_turn(d.get("turn"), tm)
            blocks = ((d.get("message") or {}).get("content")) or []
            txt = ""
            think = ""
            for b in blocks:
                if b.get("type") == "text":
                    txt += b.get("text") or ""
                elif b.get("type") == "reasoning":
                    think += b.get("text") or ""
            usage = d.get("usage") or {}
            for k in ("inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens", "totalTokens"):
                try:
                    tr["usage"][k] += int(usage.get(k) or 0)
                except Exception:
                    pass
            src = ((d.get("message") or {}).get("source")) or {}
            tr["items"].append({"kind": "assistant", "time": tm, "step": d.get("step"),
                                "text": txt.strip()[:1500], "reasoning": think.strip()[:500],
                                "provider": src.get("provider") or "", "model": src.get("model") or "",
                                "usage": usage})
        elif t == "tool/call":
            tr = get_turn(d.get("turn"), tm)
            item = {"kind": "tool", "time": tm, "step": d.get("step"), "name": d.get("name") or "",
                    "args": _format_tool_args(d.get("arguments")), "result": "", "isError": False,
                    "durationMs": 0, "callId": d.get("callId") or ""}
            tr["items"].append(item)
            calls[item["callId"]] = item
        elif t == "tool/result":
            msg = d.get("message") or {}
            cid = msg.get("toolCallId") or ((msg.get("source") or {}).get("callId")) or ""
            item = calls.get(cid)
            if item is not None:
                txt = ""
                for b in msg.get("content") or []:
                    if b.get("type") == "text":
                        txt += b.get("text") or ""
                item["result"] = txt.strip()[:800]
                item["isError"] = bool(msg.get("isError"))
                if tm and item.get("time"):
                    item["durationMs"] = max(0, int(tm - item["time"]))
    for tr in turns:
        last_t = tr["items"][-1]["time"] if tr["items"] else tr["start"]
        tr["durationMs"] = max(0, int((tr["end"] or last_t) - tr["start"]))
    return {"sid": sid, "cursor": page.get("cursor"), "hasMore": bool(page.get("hasMore")), "turns": turns}


def agent_presets():
    """agentPresets/list：可选的会话 preset（standard/ptc/minimal/cordis…）。"""
    return rpc("agentPresets/list", with_request=False)


def select_preset(sid, preset):
    """agentPresets/select：会话首轮之前切换 preset。"""
    return rpc("agentPresets/select", {"agentId": sid, "agentPreset": preset}, with_request=False)


def upload_file(sid, name, data_b64):
    """fileUploads/upload -> {receiptId, file}；receiptId 喂给 prompt 的 file 内容块。"""
    return rpc("fileUploads/upload", {"agentId": sid, "request": {"data": data_b64, "name": name}},
               with_request=False, timeout=60)


def prompt(sid, text, mode="queue", request_id=None, images=None, files=None):
    """发一条消息。images: [{"mediaType":"image/png|jpeg|webp|gif","data":<base64>,"name"?}]

    content 支持 text / image（base64）/ file(receiptId)。空 text + 有图也合法。
    """
    content = []
    if text:
        content.append({"type": "text", "text": text})
    for img in (images or []):
        item = {"type": "image", "mediaType": img.get("mediaType") or "image/jpeg",
                "data": img.get("data")}
        if img.get("name"):
            item["name"] = img["name"]
        content.append(item)
    for f in (files or []):
        content.append({"type": "file", "receiptId": f["receiptId"]})
    req = {"requestId": request_id or uuid.uuid4().hex, "sessionId": sid,
           "mode": mode if mode in ("queue", "steer") else "queue",
           "content": content}
    return rpc("session/prompt", {"request": req}, with_request=False, timeout=30)


def cancel(sid):
    return rpc("session/cancel", {"request": {"sessionId": sid}}, with_request=False)


def create(cwd=None, agent_preset=None, attach_workspace=False):
    req = {}
    if attach_workspace:
        wid = workspace_id_for_path(cwd) if cwd else default_workspace_id()
        if wid:
            req["workspaceId"] = wid
        elif cwd:
            req["cwd"] = cwd
    elif cwd:
        req["cwd"] = cwd
    if agent_preset:
        req["agentPreset"] = agent_preset
    return rpc("session/create", {"request": req}, with_request=False)


def state(sid):
    return rpc("session/state", {"request": {"sessionId": sid}}, with_request=False)


if __name__ == "__main__":
    ss = sessions()
    print("sessions:", len(ss))
    for s in ss[:8]:
        print(" -", (s["title"] or "(无标题)")[:26], "|", s["id"][:22], "| running=", s["running"])
    if ss:
        m = messages(ss[0]["id"], 10)
        print("last session messages:", len(m["messages"]), "cursor", m["cursor"])
        for x in m["messages"][-4:]:
            print("   ", x["role"], (x["text"] or "")[:60].replace("\n", " "))

def model_catalog():
    """模型目录：DSH NEXT 用 models/catalog，旧版用 session/modelCatalog。"""
    try:
        return rpc("models/catalog", with_request=False)
    except Exception:
        return rpc("session/modelCatalog", with_request=False)


def select_model(sid, provider, model, effort=None):
    req = {"sessionId": sid, "provider": provider, "model": model}
    if effort:
        req["reasoningEffort"] = effort
    return rpc("session/selectModel", {"request": req}, with_request=False)


def permission_catalog():
    """permissionPresets/catalog：可选的权限预设。参数无。"""
    return rpc("permissionPresets/catalog", with_request=False)


def set_permission(sid, preset):
    """权限只能通过 /permission 指令改（commands/execute），不能当普通消息发。"""
    return rpc("commands/execute", {"agentId": sid, "line": "/permission " + preset,
                                    "submittedAttachments": []}, with_request=False)


def projections(sid):
    return rpc("session/projections", {"request": {"sessionId": sid}}, with_request=False)


def context(sid=None):
    """当前会话（或默认）的模型 + 权限快照，一次给手机端。"""
    out = {"model": {}, "permission": {}}
    try:
        out["model"]["catalog"] = model_catalog()
    except Exception as e:
        out["model"]["error"] = str(e)
    try:
        out["permission"]["catalog"] = permission_catalog()
    except Exception as e:
        out["permission"]["error"] = str(e)
    cur_model = ((out["model"].get("catalog") or {}).get("default")) or None
    cur_perm = ((out["permission"].get("catalog") or {}).get("defaultPreset")) or None
    if sid:
        try:
            v = (projections(sid) or {}).get("values") or {}
            sel = v.get("modelSelection") or {}
            cur_model = sel.get("next") or sel.get("lastUsed") or cur_model
            perm = (v.get("permissions") or {}).get("currentValue")
            if perm:
                cur_perm = perm
        except Exception as e:
            out["sessionError"] = str(e)
    out["model"]["current"] = cur_model or {}
    out["permission"]["current"] = cur_perm or ""
    out["agentPreset"] = ""
    if sid:
        try:
            v = (projections(sid) or {}).get("values") or {}
            out["agentPreset"] = v.get("agentPreset") or ""
        except Exception:
            pass
    return out


def search(query):
    """session/search。注意：本机部署把 session-query 索引配成 openAt="never"，
    调它会报 `session search is disabled`，所以上层请用 search_sessions()。"""
    return rpc("session/search", {"request": {"query": query}}, with_request=False)


def search_sessions(query, limit=40, scan=0):
    """本地搜索：先按标题/工作目录匹配（session/list）。

    scan>0 时再扫最近 N 个会话的消息正文（慢，默认不扫）。
    """
    q = (query or "").strip().lower()
    if not q:
        return []
    out = []
    items = sessions(200)
    for s in items:
        title = (s.get("title") or "").lower()
        cwd = (s.get("cwd") or "").lower()
        if q in title or q in cwd:
            out.append({"sid": s["id"], "snippet": s.get("title") or s.get("cwd") or "",
                        "running": s.get("running"), "match": "title"})
            if len(out) >= limit:
                return out
    if scan > 0:
        for s in items[:scan]:
            try:
                page = messages(s["id"], 40)
            except Exception:
                continue
            for m in reversed(page.get("messages") or []):
                text = (m.get("text") or "")
                if q in text.lower():
                    out.append({"sid": s["id"],
                                "snippet": (s.get("title") or "") + " · " + text.strip()[:120],
                                "running": s.get("running"), "match": "message"})
                    break
            if len(out) >= limit:
                break
    return out


def last_user_text(sid):
    """该会话最后一条用户消息的文本（重试用）。"""
    page = messages(sid, 12)
    for m in reversed(page.get("messages") or []):
        if m.get("role") == "user" and (m.get("text") or "").strip():
            return m["text"]
    return None


# ---------- 电脑文件（workspaceFiles，作用域=会话的 cwd） ----------

def ws_list(sid, path="."):
    """列目录。path 必须是会话工作区内的相对路径（或工作区内的绝对路径）。"""
    return rpc("workspaceFiles/list", {"workspaceFileScopeId": sid, "path": path or "."}, with_request=False)


def ws_read(sid, path, start_line=None, max_lines=None):
    """读文本文件的一页。range 传 {} 就是第一页。"""
    rng = {}
    if start_line is not None:
        rng["startLine"] = int(start_line)
    if max_lines is not None:
        rng["maxLines"] = int(max_lines)
    return rpc("workspaceFiles/read", {"workspaceFileScopeId": sid, "path": path, "range": rng},
               with_request=False, timeout=40)


def ws_stat(sid, path):
    return rpc("workspaceFiles/stat", {"workspaceFileScopeId": sid, "path": path}, with_request=False)


def feedback_put(sid, message_id, rating, note=None, if_version=None):
    """给助手消息点赞/踩。rating: positive | negative；ifVersion=null 表示新建。"""
    req = {"sessionId": sid, "messageId": message_id, "rating": rating, "ifVersion": if_version}
    if note:
        req["note"] = note
    return rpc("messageFeedback/put", {"request": req}, with_request=False)

def rename(sid, title):
    return rpc("session/rename", {"request": {"sessionId": sid, "title": title}}, with_request=False)

def pin(sid, on=True):
    ep = "workspace/pinSession" if on else "workspace/unpinSession"
    return rpc(ep, {"request": {"sessionId": sid}}, with_request=False)


def archive(sid, on=True):
    ep = "workspace/archiveSession" if on else "workspace/unarchiveSession"
    return rpc(ep, {"request": {"sessionId": sid}}, with_request=False)


# ---------- 表情包（dsh-meme 插件：/dsh-memes-api + /dsh-memes 图片路由） ----------

def http_get_json(path, timeout=30):
    req = urllib.request.Request("http://" + authority() + path)
    req.add_header("Cookie", cookie())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_get_bytes(path, timeout=30):
    req = urllib.request.Request("http://" + authority() + path)
    req.add_header("Cookie", cookie())
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), (r.headers.get("Content-Type") or "application/octet-stream")


# 匹配规则照搬 dsh-meme 前端 client.js 的 foldCaption / looseCaption / splitDescTokens /
# buildMemeIndex / buildMemeSearch / matchDesc，保证同一段 [表情: 描述] 在手机端配到同一张图。
def _fold_caption(s):
    s = str(s or "").strip()
    s = re.sub(r"[\u201c\u201d\u2018\u2019\u300c\u300d\u300e\u300f\u00ab\u00bb]", '"', s)
    return re.sub(r"\s+", " ", s)


def _loose_caption(s):
    return re.sub(r"[\"'\s]", "", _fold_caption(s))


def _split_desc_tokens(s):
    parts = re.split(r"[\s,.!?;:、，。！？；：\u201c\u201d\u2018\u2019()（）\[\]【】《》…·～~\-]+", _fold_caption(s))
    out = [re.sub(r"[\"']", "", t) for t in parts]
    out = [t for t in out if len(t) >= 2]
    out.sort(key=lambda t: -len(t))
    return out


_meme_lock = threading.Lock()
_meme_cache = {"at": 0.0, "idx": None}
MEME_INDEX_TTL = 60.0


def _add_meme_key(mp, key, row):
    raw = str(key or "").strip()
    if not raw:
        return
    seen = []
    for form in (raw, _fold_caption(raw), _loose_caption(raw)):
        if form not in seen:
            seen.append(form)
    for form in seen:
        if form and form not in mp:
            mp[form] = row


def _meme_index():
    with _meme_lock:
        idx = _meme_cache["idx"]
        if idx is not None and time.time() - _meme_cache["at"] < MEME_INDEX_TTL:
            return idx
        data = http_get_json("/dsh-memes-api?packId=all", timeout=30)
        rows = data.get("memes") or []
        captions = {}
        keywords = {}
        search = []
        for row in rows:
            caption = row.get("caption") or ""
            _add_meme_key(captions, row.get("caption"), row)
            _add_meme_key(captions, row.get("file_name"), row)
            _add_meme_key(captions, caption[:80], row)
            _add_meme_key(captions, caption[:100], row)
            kw = row.get("keywords") or ""
            _add_meme_key(keywords, kw, row)
            for word in re.split(r"\s+", kw):
                _add_meme_key(keywords, word, row)
            hay = []
            parts = []
            for s in (row.get("caption"), row.get("keywords"), row.get("file_name")):
                f = _fold_caption(s)
                if not f:
                    continue
                l = _loose_caption(s)
                hay.append(f)
                if l and l != f:
                    hay.append(l)
                parts.append(str(s or ""))
            tokens = list(dict.fromkeys(_split_desc_tokens(" ".join(parts))))
            search.append({"hay": hay, "tokens": tokens, "row": row})
        idx = {"caption": captions, "keyword": keywords, "search": search, "rows": rows, "at": time.time()}
        _meme_cache["idx"] = idx
        _meme_cache["at"] = time.time()
        return idx


def match_meme(desc):
    """把 [表情: 描述] 的描述匹配到图库里的那张图（返回 API 里的 row，可能为 None）。"""
    raw = str(desc or "").strip()
    if not raw:
        return None
    idx = _meme_index()
    forms = (raw, _fold_caption(raw), _loose_caption(raw))
    for mp in (idx["caption"], idx["keyword"]):
        for form in forms:
            row = mp.get(form)
            if row:
                return row
    needles = list(dict.fromkeys(_loose_caption(t) for t in _split_desc_tokens(raw)))
    needles = [n for n in needles if n]
    best = None
    best_len = 0
    best_count = 0
    for item in idx["search"]:
        longest = 0
        count = 0
        for needle in needles:
            ln = len(needle) if any(needle in h for h in item["hay"]) else 0
            for token in item["tokens"]:
                t = _loose_caption(token)
                if t and (needle in t or t in needle):
                    ln = max(ln, min(len(needle), len(t)))
            if ln:
                longest = max(longest, ln)
                count += 1
        if longest > best_len or (longest == best_len and count > best_count):
            best = item["row"]
            best_len = longest
            best_count = count
    return best


def meme_image(desc=None, path=None):
    """取表情图片字节：path 是 API 里的 "packId/rel"，desc 则先走 match_meme。返回 (bytes, content_type)。"""
    rel = path or ""
    if not rel:
        row = match_meme(desc)
        if not row:
            return None
        rel = row.get("path") or ""
    if not rel:
        return None
    url = "/dsh-memes/" + "/".join(urllib.parse.quote(seg) for seg in rel.split("/"))
    return http_get_bytes(url, timeout=30)


def meme_list(q="", limit=60, offset=0):
    """列出图库（维护/浏览用），q 按 caption/keywords/file_name 子串筛。"""
    idx = _meme_index()
    q = str(q or "").strip().lower()
    matched = []
    for row in idx["rows"]:
        hay = " ".join(str(row.get(k) or "") for k in ("caption", "keywords", "file_name")).lower()
        if q and q not in hay:
            continue
        matched.append(row)
    try:
        offset = max(0, int(offset))
    except Exception:
        offset = 0
    return matched[offset:offset + max(0, int(limit))]


# ---------- 会话附件（用户发的图片等，~/.dsh/attachments/v1/objects/<前2位>/<sha256>） ----------

ATTACH_ROOT = os.path.join(os.path.expanduser("~"), ".dsh", "attachments", "v1", "objects")


def attachment_bytes(aid):
    """attachmentId 形如 sha256:<64位hex>，返回 (bytes, content_type) 或 None。"""
    m = re.match(r"^sha256:([0-9a-f]{64})$", str(aid or "").strip().lower())
    if not m:
        return None
    h = m.group(1)
    fp = os.path.join(ATTACH_ROOT, h[:2], h)
    if not os.path.isfile(fp):
        return None
    try:
        with open(fp, "rb") as f:
            data = f.read()
    except Exception:
        return None
    ctype = "application/octet-stream"
    if data[:3] == b"\xff\xd8\xff":
        ctype = "image/jpeg"
    elif data[:8] == b"\x89PNG\r\n\x1a\n":
        ctype = "image/png"
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        ctype = "image/gif"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ctype = "image/webp"
    return data, ctype


# ---------- 插件管理（DSH pluginManager） ----------

def plugin_bundles():
    """当前 profile 的插件包（bundle）列表，供手机端插件管理页使用。"""
    raw = rpc("pluginManager/listBundles", {}, with_request=False, timeout=30) or []
    out = []
    for b in raw:
        if not isinstance(b, dict):
            continue
        meta = b.get("meta") or {}
        title = meta.get("title") or b.get("name") or ""
        if isinstance(title, dict):
            title = title.get("zh") or title.get("en") or b.get("name") or ""
        desc = meta.get("description") or b.get("description") or ""
        if isinstance(desc, dict):
            desc = desc.get("zh") or desc.get("en") or ""
        out.append({
            "name": b.get("name") or "",
            "title": str(title),
            "version": b.get("version") or "",
            "description": str(desc)[:240],
            "enabled": bool(b.get("enabled")),
            "installed": bool(b.get("installed")),
            "optional": bool(b.get("optional")),
            "removable": bool(b.get("removable")),
            "official": bool(b.get("official")),
            "readOnlyReason": b.get("readOnlyReason") or "",
        })
    return out


def plugin_set_bundle(name, enabled):
    return rpc("pluginManager/setBundleEnabled", {"name": name, "enabled": bool(enabled)},
               with_request=False, timeout=30)
