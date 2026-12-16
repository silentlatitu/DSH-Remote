#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""DSH Remote bridge —— 电脑端控制台服务（监听 0.0.0.0:8770，局域网明文 HTTP）。

兼容层（老接口，手机 App 还在用）：
  GET  /api/ping
  GET  /api/status                       DSH 进程/端口状态
  POST /api/launch                       NSudo 拉起 DSH
  POST /api/exec                         {"cmd":"..."} 走 cmd.exe
  GET  /api/screen.jpg?monitor=&w=       截屏 JPEG（monitor=-1 全部虚拟屏；0..N 单屏；w 最大宽度）
  GET  /api/screens                      显示器列表（index/name/width/height/primary）
  GET  /api/apk                          下载最新安卓 APK（手机浏览器打开即可安装）
  GET  /api/apk/info                     APK 版本/大小/sha256（App 内检查更新用）
新增（走 dshapi，直连 127.0.0.1:3080 的正式 RPC）：
  GET  /api/dsh/sessions?limit=60        真会话列表
  GET  /api/dsh/history?sid=&limit=60&before=   会话消息
  POST /api/dsh/send  {"sid":"...","text":"...","mode":"queue|steer"}
  POST /api/dsh/new   {"cwd":"..."}      新建会话
  POST /api/dsh/rename {"sid","title"}   重命名会话
  GET  /api/dsh/state?sid=               运行态
  GET  /api/dsh/stream?sid=              SSE：session/follow 实时事件流
  GET  /api/dsh/context?sid=             模型目录+权限目录+当前选中
  GET  /api/dsh/search?q=&scan=0        搜会话（标题+工作目录；scan=N 再扫最近 N 个会话正文）
                                        （DSH 自带 session/search 在本机部署被禁用 openAt=never）
  POST /api/dsh/retry  {"sid"}           重发该会话最后一条用户消息
  POST /api/dsh/model    {"sid","provider","model","reasoningEffort"}
  POST /api/dsh/permission {"sid","preset"}   （走 commands/execute 的 /permission）
  GET  /api/dsh/meme/image?desc=&path=   表情图片（dsh-meme 图库；desc=[表情: 描述] 里的描述；无命中 404）
  GET  /api/dsh/memes?q=&limit=          列表情图库（维护/浏览用）
  GET  /api/dsh/attachment?id=sha256:... 会话附件（用户发的图片等）
控制台（持久 shell）：
  POST /api/shell/open {"shell":"cmd|powershell|bash"}  GET /api/shell/read?since=N
  POST /api/shell/write {"data":"..."}  POST /api/shell/close
鉴权：请求头 X-Bridge-Token 或查询参数 t。
"""
import base64
import hashlib
import html
import ipaddress
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dshapi  # noqa: E402
import dshstream  # noqa: E402
import qrcodegen  # noqa: E402

TOKEN_FILE = os.path.join(HERE, "bridge-token.txt")
CENTRAL_TOKEN_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local"),
    "DSH-Remote")
CENTRAL_TOKEN_FILE = os.path.join(CENTRAL_TOKEN_DIR, "bridge-token.txt")


def _find_dsh_exe():
    """自动定位 DeepSeek Harness 桌面程序：环境变量 → 常见安装目录 → 卸载注册表。"""
    env = (os.environ.get("DSH_EXE") or "").strip().strip('"')
    candidates = []
    if env:
        candidates.append(env)
    local = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), "AppData", "Local")
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    pf86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    candidates += [
        os.path.join(local, "Programs", "DSH NEXT", "DSH NEXT.exe"),
        os.path.join(local, "DSH NEXT", "DSH NEXT.exe"),
        os.path.join(pf, "DSH NEXT", "DSH NEXT.exe"),
        os.path.join(pf86, "DSH NEXT", "DSH NEXT.exe"),
        os.path.join(local, "Programs", "DeepSeek Harness", "DeepSeek Harness.exe"),
        os.path.join(local, "DeepSeek Harness", "DeepSeek Harness.exe"),
        os.path.join(pf, "DeepSeek Harness", "DeepSeek Harness.exe"),
        os.path.join(pf86, "DeepSeek Harness", "DeepSeek Harness.exe"),
    ]
    for c in candidates:
        try:
            if c and os.path.isfile(c):
                return os.path.normpath(c)
        except Exception:
            pass
    try:
        import winreg
        roots = [(winreg.HKEY_LOCAL_MACHINE, winreg.KEY_READ | winreg.KEY_WOW64_64KEY),
                 (winreg.HKEY_LOCAL_MACHINE, winreg.KEY_READ | winreg.KEY_WOW64_32KEY),
                 (winreg.HKEY_CURRENT_USER, winreg.KEY_READ)]
        seen = set()
        for root, flags in roots:
            try:
                base = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall", 0, flags)
            except Exception:
                continue
            idx = 0
            while True:
                try:
                    name = winreg.EnumKey(base, idx)
                    idx += 1
                except OSError:
                    break
                if name in seen:
                    continue
                seen.add(name)
                try:
                    k = winreg.OpenKey(base, name)
                    try:
                        dn = str(winreg.QueryValueEx(k, "DisplayName")[0])
                    except Exception:
                        dn = ""
                    if "deepseek harness" not in dn.lower() and "dsh next" not in dn.lower():
                        continue
                    for valname in ("InstallLocation", "DisplayIcon", "UninstallString"):
                        try:
                            v = str(winreg.QueryValueEx(k, valname)[0]).strip().strip('"')
                        except Exception:
                            continue
                        if valname == "DisplayIcon":
                            v = v.split(",")[0].strip().strip('"')
                        if v.lower().endswith(".exe") and os.path.isfile(v):
                            return v
                        if v and os.path.isdir(v):
                            for exe_name in ("DSH NEXT.exe", "DeepSeek Harness.exe"):
                                exe = os.path.join(v, exe_name)
                                if os.path.isfile(exe):
                                    return exe
                except Exception:
                    pass
    except Exception:
        pass
    return candidates[0] if candidates else "DeepSeek Harness.exe"


DSH_EXE = _find_dsh_exe()
NSUDO = os.environ.get("NSUDO") or r"C:\systemtools_windows\NSudo 6.2.1812.31\x64\NSudo.exe"


def desktop_file(name):
    for base in (os.path.join(os.path.expanduser("~"), "Desktop"),
                 os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")):
        p = os.path.join(base, name)
        if os.path.isfile(p):
            return p
    return os.path.join(os.path.expanduser("~"), "Desktop", name)
PORT = 8770
SHOT = os.path.join(HERE, "shot.jpg")
STT_SCRIPT = os.path.join(HERE, "stt.ps1")

CAPTURE_PS = r"""
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
$idx = __MON__
$screens = [System.Windows.Forms.Screen]::AllScreens
if ($idx -ge 0 -and $idx -lt $screens.Count) { $vs = $screens[$idx].Bounds } else { $vs = [System.Windows.Forms.SystemInformation]::VirtualScreen }
$scale = [Math]::Min(1.0, __MAXW__ / $vs.Width)
$w = [int]($vs.Width * $scale); $h = [int]($vs.Height * $scale)
$full = New-Object System.Drawing.Bitmap $vs.Width, $vs.Height
$fg = [System.Drawing.Graphics]::FromImage($full)
$fg.CopyFromScreen($vs.Location, [System.Drawing.Point]::Empty, $vs.Size)
$small = New-Object System.Drawing.Bitmap $w, $h
$sg = [System.Drawing.Graphics]::FromImage($small)
$sg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBilinear
$sg.DrawImage($full, 0, 0, $w, $h)
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq "image/jpeg" }
$ep = New-Object System.Drawing.Imaging.EncoderParameters 1
$ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter ([System.Drawing.Imaging.Encoder]::Quality, [long]95)
$small.Save("__SHOT__", $codec, $ep)
"""

CAPTURE_PNG_PS = CAPTURE_PS[:CAPTURE_PS.index("$codec =")] + '$small.Save("__SHOT__", [System.Drawing.Imaging.ImageFormat]::Png)\n'

LIST_SCREENS_PS = r"""
Add-Type -AssemblyName System.Windows.Forms
$out = @()
$i = 0
foreach ($s in [System.Windows.Forms.Screen]::AllScreens) {
    $out += [pscustomobject]@{ index = $i; name = $s.DeviceName; width = $s.Bounds.Width; height = $s.Bounds.Height; x = $s.Bounds.X; y = $s.Bounds.Y; primary = [bool]$s.Primary }
    $i += 1
}
$out | ConvertTo-Json -Compress
"""


ROOTS_FILE = os.path.join(HERE, "file_roots.json")
_roots_lock = threading.Lock()


def root_session(root):
    """拿到（必要时创建）一个 cwd=root 的空白会话，用作 workspaceFiles 的作用域。"""
    root = os.path.abspath(root)
    with _roots_lock:
        try:
            data = json.load(open(ROOTS_FILE, "r", encoding="utf-8"))
        except Exception:
            data = {}
        sid = data.get(root)
        if sid:
            try:
                dshapi.state(sid)
                return sid
            except Exception:
                pass
        try:
            v = dshapi.create(root)
            sid = v["sessionId"]
        except Exception:
            raise
        data[root] = sid
        try:
            json.dump(data, open(ROOTS_FILE, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass
        return sid


def load_token():
    # 令牌集中保存到 %LOCALAPPDATA%\DSH-Remote\bridge-token.txt，
    # 这样多份 bridge 副本（桌面发布包 / 项目目录 / packaging 目录）共用同一个令牌，
    # 避免“已在运行的 bridge 用了另一个 token”导致新副本误判未启动。
    if os.path.exists(CENTRAL_TOKEN_FILE):
        t = open(CENTRAL_TOKEN_FILE, "r", encoding="utf-8").read().strip()
        if t:
            return t
    if os.path.exists(TOKEN_FILE):
        t = open(TOKEN_FILE, "r", encoding="utf-8").read().strip()
        if t:
            try:
                os.makedirs(CENTRAL_TOKEN_DIR, exist_ok=True)
                open(CENTRAL_TOKEN_FILE, "w", encoding="utf-8").write(t)
            except Exception:
                pass
            return t
    t = uuid.uuid4().hex[:16]
    try:
        os.makedirs(CENTRAL_TOKEN_DIR, exist_ok=True)
        open(CENTRAL_TOKEN_FILE, "w", encoding="utf-8").write(t)
    except Exception:
        pass
    try:
        open(TOKEN_FILE, "w", encoding="utf-8").write(t)
    except Exception:
        pass
    return t


TOKEN = load_token()


def detect_client_platform(headers):
    """Identify the connecting client platform for /api/ping diagnostics.

    This is read-only: it does not change routing or any existing behavior.
    Explicit X-DSH-Client wins; otherwise fall back to User-Agent.
    """
    explicit = str(headers.get("X-DSH-Client") or "").strip().lower()
    if explicit in ("harmony", "harmonyos"):
        return "harmony"
    if explicit in ("android", "linux", "windows"):
        return explicit
    ua = str(headers.get("User-Agent") or "").lower()
    if "harmonyos" in ua or "arkts" in ua or "harmony" in ua:
        return "harmony"
    if "android" in ua or "dalvik" in ua:
        return "android"
    if "windows" in ua:
        return "windows"
    if "linux" in ua:
        return "linux"
    return "unknown"
_shot_lock = threading.Lock()
_shot_cache = {"at": 0.0}


def dsh_pid():
    for image in ("DeepSeek Harness.exe", "DSH NEXT.exe"):
        try:
            out = subprocess.run(
                ["tasklist", "/FI", "IMAGENAME eq " + image, "/FO", "CSV", "/NH"],
                capture_output=True, text=True, timeout=10).stdout
            for line in out.splitlines():
                if image in line:
                    return int(line.split(",")[1].strip('"'))
        except Exception:
            pass
    return None


def launch_dsh():
    if os.path.exists(NSUDO):
        subprocess.Popen([NSUDO, "-U:T", "-ShowWindowMode:Hide", DSH_EXE])
    else:
        subprocess.Popen([DSH_EXE], shell=False)


def screenshot(monitor=-1, maxw=1200, fmt="jpeg"):
    with _shot_lock:
        template = CAPTURE_PNG_PS if fmt == "png" else CAPTURE_PS
        script = (template.replace("__SHOT__", SHOT)
                  .replace("__MON__", str(int(monitor)))
                  .replace("__MAXW__", str(float(maxw))))
        try:
            if os.path.exists(SHOT):
                os.remove(SHOT)
        except Exception:
            pass
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                        "-Command", script], capture_output=True, timeout=30)
        try:
            with open(SHOT, "rb") as f:
                data = f.read()
            _shot_cache["at"] = time.time()
            return data
        except Exception:
            return None


def list_screens():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                              "-Command", LIST_SCREENS_PS], capture_output=True, timeout=20).stdout
        data = json.loads(out.decode("utf-8", "replace") or "[]")
        if isinstance(data, dict):
            data = [data]
        return data
    except Exception:
        return []


# ---------- 多连接方式：局域网 / 蓝牙 PAN / Cloudflare WARP / Cloudflare Tunnel ----------

ENDPOINTS_PS = r"""
Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' } | ForEach-Object {
    $ip = $null
    if ($_.IPv4Address) { $ip = ($_.IPv4Address | Select-Object -First 1).IPAddress }
    if ($ip) {
        [pscustomobject]@{ alias = $_.InterfaceAlias; description = $_.InterfaceDescription; ip = $ip; mac = $_.NetAdapter.MacAddress }
    }
} | ConvertTo-Json -Compress
"""
CLOUDFLARED = os.path.join(HERE, "cloudflared.exe")
TUNNEL_URL_FILE = os.path.join(HERE, "tunnel_url.txt")
_ep_lock = threading.Lock()
_ep_cache = {"at": 0.0, "items": []}
ENDPOINTS_MAX_AGE = 20.0
_tunnel_proc = None


def tunnel_url():
    try:
        with open(TUNNEL_URL_FILE, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""


def local_endpoints():
    now = time.time()
    with _ep_lock:
        if now - _ep_cache["at"] < ENDPOINTS_MAX_AGE:
            items = [dict(x) for x in _ep_cache["items"]]
        else:
            items = []
            try:
                out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                                      "-Command", ENDPOINTS_PS], capture_output=True, timeout=20).stdout
                data = json.loads(out.decode("utf-8", "replace") or "[]")
                if isinstance(data, dict):
                    data = [data]
                seen = set()
                for item in data:
                    ip = (item.get("ip") or "").strip()
                    if not ip or ip.startswith("127.") or ip.startswith("169.254."):
                        continue
                    name = ((item.get("alias") or "") + " " + (item.get("description") or "")).lower()
                    if any(k in name for k in ("virtualbox", "hyper-v", "vethernet", "vmware", "wsl",
                                                "loopback", "tap-", "openvpn")):
                        continue
                    if "bluetooth" in name or "蓝牙" in name:
                        etype, label = "bt", "蓝牙"
                    elif "warp" in name or "cloudflare" in name:
                        etype, label = "warp", "Cloudflare WARP"
                    elif ip.startswith("192.168.44.") or ip.startswith("192.168.137.") or ip.startswith("192.168.49."):
                        etype, label = "bt", "蓝牙/共享"
                    else:
                        etype, label = "lan", "局域网"
                    url = "http://" + ip + ":" + str(PORT)
                    if url in seen:
                        continue
                    seen.add(url)
                    items.append({"type": etype, "label": label, "url": url, "name": item.get("alias") or "",
                                  "mac": item.get("mac") or ""})
            except Exception:
                pass
            _ep_cache["items"] = [dict(x) for x in items]
            _ep_cache["at"] = now
    remote = tunnel_url()
    if remote and all(x.get("url") != remote for x in items):
        items.append({"type": "remote", "label": "Cloudflare Tunnel", "url": remote, "name": "cloudflared"})
    return items


def make_pair_payload():
    servers = []
    for item in local_endpoints():
        url = str(item.get("url") or "").rstrip("/")
        if not url:
            continue
        host = urlparse(url).hostname or ""
        if host in ("127.0.0.1", "localhost", "::1"):
            continue
        if url not in servers:
            servers.append(url)
    return {"type": "dsh-remote-pair", "v": 1, "token": TOKEN, "servers": servers}


def make_qr_svg(text, border=4):
    try:
        qr = qrcodegen.QrCode.encode_text(text, qrcodegen.QrCode.Ecc.MEDIUM)
    except Exception:
        return ""
    size = qr.get_size()
    dim = size + border * 2
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges">' % (dim, dim),
        '<rect width="100%%" height="100%%" fill="#ffffff"/>',
        '<g fill="#000000">',
    ]
    for y in range(size):
        for x in range(size):
            if qr.get_module(x, y):
                parts.append('<rect x="%d" y="%d" width="1" height="1"/>' % (x + border, y + border))
    parts.append("</g></svg>")
    return "".join(parts)


def pairing_page_html():
    payload = make_pair_payload()
    payload_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    svg = make_qr_svg(payload_text)
    servers = "".join("<li><code>%s</code></li>" % html.escape(u) for u in payload["servers"]) or "<li>（未发现可用地址）</li>"
    token = html.escape(str(payload["token"]))
    payload_attr = html.escape(payload_text, quote=True)
    qr_html = svg if svg else "<p>二维码生成失败，请复制下方连接信息。</p>"
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DSH Remote 扫码连接</title>
<style>
body{margin:0;background:#f4f6fa;color:#111827;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:620px;margin:0 auto;padding:28px 20px}
h1{font-size:24px;margin:0 0 10px}
h2{font-size:15px;margin:20px 0 8px}
p{line-height:1.6;color:#4b5563;font-size:14px}
.card{background:#fff;border-radius:16px;padding:22px;box-shadow:0 8px 28px rgba(0,0,0,.06)}
.qr{background:#fff;border:1px solid #e5e7eb;border-radius:14px;padding:14px;margin:16px auto;width:min(80vw,340px)}
.qr svg{display:block;width:100%%;height:auto}
ul{padding-left:20px;margin:6px 0}
code{background:#f3f4f6;border-radius:6px;padding:2px 5px;word-break:break-all;font-size:12px}
.buttons{display:flex;gap:10px;flex-wrap:wrap;margin-top:14px}
button{border:0;border-radius:10px;padding:10px 14px;background:#2563eb;color:#fff;font-size:14px;cursor:pointer}
button.secondary{background:#e8eef9;color:#2563eb}
.note{font-size:12px;color:#9ca3af;margin-top:14px}
details{margin-top:14px;background:#f9fafb;border-radius:10px;padding:10px 12px}
summary{cursor:pointer;color:#2563eb;font-size:13px}
</style></head><body><div class="wrap">
<h1>DSH Remote 扫码连接</h1>
<p>用手机 DSH Remote 的“扫码连接”扫描下方二维码。二维码包含电脑地址和访问令牌，请勿截图分享给他人。</p>
<div class="qr">%s</div>
<h2>可用连接地址</h2>
<ul>%s</ul>
<div class="buttons">
<button data-value="%s" onclick="copyValue(this,'token')">复制令牌</button>
<button class="secondary" data-value="%s" onclick="copyValue(this,'payload')">复制二维码内容</button>
</div>
<details><summary>手动连接信息</summary>
<p>令牌：<code id="token">%s</code></p>
<p>二维码内容：<code>%s</code></p>
</details>
<p class="note">此页面仅允许在这台电脑上通过 127.0.0.1 / localhost 打开；手机无法直接访问本页面。</p>
</div>
<script>
function copyValue(el, kind){
  var text = el.getAttribute('data-value') || '';
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(function(){ alert(kind === 'token' ? '令牌已复制' : '二维码内容已复制'); },
      function(){ alert('复制失败，请手动选择文本复制'); });
  } else { alert('当前浏览器不支持自动复制，请展开“手动连接信息”复制'); }
}
</script></body></html>""" % (qr_html, servers, html.escape(str(payload["token"]), quote=True), payload_attr, token, html.escape(payload_text))


def send_wol(mac, broadcast=None):
    """向指定 MAC 发 Wake-on-LAN 魔术包（UDP 9/7）。"""
    import socket
    clean = re.sub(r"[^0-9A-Fa-f]", "", str(mac or ""))
    if len(clean) != 12:
        raise ValueError("bad mac")
    packet = b"\xff" * 6 + bytes.fromhex(clean) * 16
    targets = []
    if broadcast:
        targets.append(str(broadcast))
    targets.append("255.255.255.255")
    # 从本机 LAN 地址推算 /24 广播地址
    for ep in local_endpoints():
        if ep.get("type") != "lan":
            continue
        try:
            host = ep["url"].split("://", 1)[1].split(":", 1)[0]
            if re.match(r"^\d+\.\d+\.\d+\.\d+$", host):
                targets.append(host.rsplit(".", 1)[0] + ".255")
        except Exception:
            pass
    targets = list(dict.fromkeys(targets))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for t in targets:
            for port in (9, 7):
                try:
                    s.sendto(packet, (t, port))
                except Exception:
                    pass
        return targets
    finally:
        s.close()


def power_action(action):
    """关机 / 重启 / 锁屏。"""
    act = str(action or "").strip().lower()
    if act == "shutdown":
        cmd = ["shutdown", "/s", "/t", "3"] if os.name == "nt" else ["shutdown", "-h", "now"]
    elif act == "reboot":
        cmd = ["shutdown", "/r", "/t", "3"] if os.name == "nt" else ["shutdown", "-r", "now"]
    elif act == "lock":
        if os.name != "nt":
            raise ValueError("unsupported")
        cmd = ["rundll32.exe", "user32.dll,LockWorkStation"]
    elif act == "monitor_off":
        if os.name != "nt":
            raise ValueError("unsupported")
        # 默认用系统自带能力关闭显示器（不依赖用户桌面上的 lnk/ps1）；
        # 用户如果自备了提权脚本，可通过环境变量 DSH_MONITOR_OFF_PS1 指定覆盖。
        ps1 = os.environ.get("DSH_MONITOR_OFF_PS1") or ""
        if ps1 and os.path.isfile(ps1):
            cmd_line = [r"C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe",
                        "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1]
            if os.path.isfile(NSUDO):
                cmd_line = [NSUDO, "-U:T", "-ShowWindowMode:Hide"] + cmd_line
            subprocess.Popen(cmd_line, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=0x08000000)
            return act
        import ctypes
        HWND_BROADCAST = 0xFFFF
        WM_SYSCOMMAND = 0x0112
        SC_MONITORPOWER = 0xF170
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.c_ulong()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, 2, SMTO_ABORTIFHUNG, 5000,
            ctypes.byref(result))
        return act
    elif act == "hibernate":
        if os.name != "nt":
            raise ValueError("unsupported")
        custom = os.environ.get("DSH_HIBERNATE_CMD") or ""
        cmd = ["cmd.exe", "/c", custom] if custom else ["shutdown", "/h"]
    else:
        raise ValueError("unknown action")
    subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=0x08000000 if os.name == "nt" else 0)
    return act


def mouse_action(payload):
    """虚拟鼠标：move / click / scroll。坐标为虚拟屏物理像素，点击时可先移动再到点。"""
    if os.name != "nt":
        raise ValueError("unsupported")
    import ctypes
    u = ctypes.windll.user32
    act = str(payload.get("action") or "").strip().lower()
    x = payload.get("x")
    y = payload.get("y")
    if act in ("move", "click", "scroll") and x is not None and y is not None:
        u.SetCursorPos(int(x), int(y))
    if act == "move":
        return "move"
    if act == "click":
        button = str(payload.get("button") or "left").lower()
        count = int(payload.get("count") or 1)
        down, up = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010),
                    "middle": (0x0020, 0x0040)}.get(button, (0x0002, 0x0004))
        for _ in range(max(1, min(5, count))):
            u.mouse_event(down, 0, 0, 0, 0)
            time.sleep(0.02)
            u.mouse_event(up, 0, 0, 0, 0)
            time.sleep(0.06)
        return "click"
    if act == "scroll":
        dy = int(payload.get("dy") or 0)
        u.mouse_event(0x0800, 0, 0, dy, 0)   # MOUSEEVENTF_WHEEL，+120 向上滚
        return "scroll"
    raise ValueError("unknown_action")


def keyboard_action(payload):
    """虚拟键盘：type 文本（支持中文，按 UTF-16 逐字发 KEYEVENTF_UNICODE）/ key 组合键。"""
    if os.name != "nt":
        raise ValueError("unsupported")
    import ctypes
    from ctypes import wintypes
    ULONG_PTR = ctypes.c_size_t
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]
    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]
    class INPUTUNION(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]
    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("u", INPUTUNION)]
    u = ctypes.windll.user32
    def send(items):
        n = len(items)
        if n <= 0:
            return
        arr = (INPUT * n)(*items)
        u.SendInput(n, arr, ctypes.sizeof(INPUT))
    def key_item(vk=0, scan=0, flags=0):
        inp = INPUT()
        inp.type = 1
        inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
        return inp
    def tap_vk(vk):
        send([key_item(vk, 0, 0), key_item(vk, 0, 2)])
    act = str(payload.get("action") or "").strip().lower()
    if act == "type":
        text = str(payload.get("text") or "")
        data = text.encode("utf-16-le", "surrogatepass")
        for i in range(0, len(data), 2):
            code = data[i] | (data[i + 1] << 8)
            if code in (0x0A, 0x0D):
                tap_vk(0x0D)
                continue
            if code == 0x09:
                tap_vk(0x09)
                continue
            send([key_item(0, code, 0x0004), key_item(0, code, 0x0004 | 0x0002)])
            time.sleep(0.002)
        return "type"
    if act == "key":
        combo = str(payload.get("key") or "").strip().lower()
        if not combo:
            raise ValueError("key_required")
        vk_map = {"enter": 0x0D, "return": 0x0D, "backspace": 0x08, "tab": 0x09, "esc": 0x1B,
                  "escape": 0x1B, "space": 0x20, "delete": 0x2E, "del": 0x2E,
                  "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
                  "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
                  "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74,
                  "f6": 0x75, "f7": 0x76, "f8": 0x77, "f9": 0x78, "f10": 0x79,
                  "f11": 0x7A, "f12": 0x7B, "win": 0x5B, "ctrl": 0x11, "shift": 0x10,
                  "alt": 0x12, "printscreen": 0x2C}
        mod_map = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B}
        parts = [p.strip() for p in combo.split("+") if p.strip()]
        mods = []
        for p in parts[:-1]:
            if p not in mod_map:
                raise ValueError("unknown_modifier:" + p)
            mods.append(mod_map[p])
        last = parts[-1]
        if len(last) == 1:
            vk = ord(last.upper()) if last.isalpha() else (ord(last) if last.isdigit() else 0)
            if last.isalpha():
                vk = 0x41 + (ord(last.upper()) - ord("A"))
            elif last.isdigit():
                vk = 0x30 + (ord(last) - ord("0"))
            else:
                raise ValueError("unknown_key:" + last)
        else:
            if last not in vk_map:
                raise ValueError("unknown_key:" + last)
            vk = vk_map[last]
        items = [key_item(m, 0, 0) for m in mods]
        items.append(key_item(vk, 0, 0))
        items.append(key_item(vk, 0, 2))
        for m in reversed(mods):
            items.append(key_item(m, 0, 2))
        send(items)
        return "key"
    raise ValueError("unknown_action")


def has_cloudflared_process():
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq cloudflared.exe", "/NH"],
                             capture_output=True, text=True, timeout=10).stdout.lower()
        return "cloudflared.exe" in out
    except Exception:
        return False


def start_tunnel():
    """启动 Cloudflare 快速隧道（cloudflared.exe 存在时），把公网地址写到 tunnel_url.txt。"""
    global _tunnel_proc
    if not os.path.isfile(CLOUDFLARED):
        return
    if os.environ.get("DSH_REMOTE_TUNNEL", "1") == "0":
        return
    # bridge 重启时若上一次的 cloudflared 还活着且 URL 文件还在，直接复用，避免隧道地址每次重启都变
    if tunnel_url() and has_cloudflared_process():
        return

    def loop():
        global _tunnel_proc
        while True:
            proc = None
            try:
                proc = subprocess.Popen(
                    [CLOUDFLARED, "tunnel", "--url", "http://127.0.0.1:" + str(PORT), "--no-autoupdate"],
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                    errors="replace", bufsize=1,
                    creationflags=0x08000000 if os.name == "nt" else 0)
                _tunnel_proc = proc
                url = ""
                failed = False
                for line in proc.stdout:
                    if "429" in line or "failed" in line.lower():
                        failed = True
                    if not url:
                        m = re.search(r"https://[a-zA-Z0-9.-]+\.trycloudflare\.com", line)
                        if m:
                            url = m.group(0)
                            print("cloudflare tunnel:", url, flush=True)
                            try:
                                with open(TUNNEL_URL_FILE, "w", encoding="utf-8") as f:
                                    f.write(url + "\n")
                            except Exception:
                                pass
                proc.wait()
                if failed and not url:
                    time.sleep(50)
            except Exception as exc:
                print("tunnel error:", exc, flush=True)
            finally:
                _tunnel_proc = None
                try:
                    with open(TUNNEL_URL_FILE, "w", encoding="utf-8") as f:
                        f.write("")
                except Exception:
                    pass
                if proc is not None:
                    try:
                        proc.wait(timeout=3)
                    except Exception:
                        pass
            time.sleep(8)
    threading.Thread(target=loop, name="cloudflared-tunnel", daemon=True).start()



# ---------- 交互式控制台（持久 shell 会话：cmd / powershell / bash） ----------
def transcribe_pcm(raw_audio, rate=16000, channels=1, bits=16):
    """PCM16 -> WAV -> Windows 中文语音识别，返回 {ok,text/error}。"""
    wav_path = os.path.join(tempfile.gettempdir(), "dsh_stt_" + uuid.uuid4().hex + ".wav")
    out_path = wav_path + ".txt"
    try:
        with wave.open(wav_path, "wb") as w:
            w.setnchannels(channels)
            w.setsampwidth(max(1, bits // 8))
            w.setframerate(rate)
            w.writeframes(raw_audio)
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-File", STT_SCRIPT, "-Wav", wav_path],
            capture_output=True, timeout=90)
        text = ""
        if os.path.exists(out_path):
            with open(out_path, "r", encoding="utf-8", errors="replace") as f:
                text = f.read().strip().lstrip("\ufeff").strip()
        if text.startswith("ERR:"):
            return {"ok": False, "error": text[4:]}
        return {"ok": True, "text": text}
    finally:
        for p in (wav_path, out_path):
            try:
                os.remove(p)
            except Exception:
                pass


class _Shell:
    proc = None
    buf = bytearray()
    lock = threading.Lock()
    kind = "cmd"
    gen = 0
    SHELLS = ("cmd", "powershell", "bash")

    @classmethod
    def argv(cls, kind):
        if kind == "powershell":
            exe = shutil.which("pwsh") or shutil.which("powershell") or "powershell.exe"
            return [exe, "-NoLogo", "-NoProfile", "-NoExit", "-Command",
                    "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; $OutputEncoding=[System.Text.Encoding]::UTF8"]
        if kind == "bash":
            for cand in (r"C:\Program Files\Git\bin\bash.exe", r"C:\Program Files\Git\usr\bin\bash.exe"):
                if os.path.exists(cand):
                    return [cand, "--login", "-i"]
            return [shutil.which("bash") or "bash", "-l"]
        return ["cmd.exe", "/Q", "/K", "chcp 65001>nul"]

    @classmethod
    def start(cls, kind="cmd"):
        kind = kind if kind in cls.SHELLS else "cmd"
        if cls.proc is not None and cls.proc.poll() is None:
            if cls.kind == kind:
                return True
            cls.close()
        cls.kind = kind
        cls.buf = bytearray()
        cls.gen += 1
        try:
            cls.proc = subprocess.Popen(
                cls.argv(kind),
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                bufsize=0, cwd=os.path.expanduser("~"))
        except Exception:
            cls.proc = None
            return False
        def reader():
            while True:
                try:
                    chunk = cls.proc.stdout.read(4096)
                except Exception:
                    break
                if not chunk:
                    break
                with cls.lock:
                    cls.buf.extend(chunk)
        threading.Thread(target=reader, daemon=True).start()
        return True

    @classmethod
    def write(cls, data, echo=True):
        if cls.proc is None or cls.proc.poll() is not None:
            if not cls.start(cls.kind):
                return False
        try:
            # cmd.exe 的管道模式不会把输入回显到 stdout，这里补一份（客户端可用 echo:false 关掉自己回显）；
            # PowerShell / Git Bash 自己会回显，不要重复。
            if cls.kind == "cmd" and echo:
                with cls.lock:
                    cls.buf.extend(data.encode("utf-8"))
            cls.proc.stdin.write(data.encode("utf-8"))
            cls.proc.stdin.flush()
            return True
        except Exception:
            return False

    @classmethod
    def read(cls, since):
        with cls.lock:
            total = len(cls.buf)
            if since > total:
                since = 0
            chunk = bytes(cls.buf[since:total])
        return chunk.decode("utf-8", "replace"), total

    @classmethod
    def close(cls):
        p = cls.proc
        cls.proc = None
        if p is None:
            return
        if p.poll() is None:
            try:
                if os.name == "nt":
                    # 连同 shell 里启动的子进程一起结束（taskkill /T），避免留下后台命令
                    subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
                else:
                    p.terminate()
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
            try:
                p.wait(timeout=2)
            except Exception:
                pass

# ---------- DSH RPC 短缓存：DSH 本机接口在大会话/高负载下可能 10~20s 才返回，列表/历史/统计做短缓存 ----------
_RPC_LOCK = threading.Lock()
_SESS_CACHE = {}    # (limit, archived) -> {"at": t, "data": ...}
_HIST_CACHE = {}    # sid -> {"at": t, "data": ...}
_MISC_CACHE = {}    # "name:sid[:extra]" -> {"at": t, "data": ...}
_SESS_FL = {}       # 单飞锁，避免 DSH 卡住时一堆请求同时压过去
_HIST_FL = {}
_SESS_TTL = 60.0
_HIST_TTL = 8.0
_STALE_MAX = 12 * 3600.0   # 缓存数据最多兜底 12 小时；DSH 挂掉/卡死时手机仍能看到列表和历史
_BG_RETRY_GAP = 120.0      # 后台刷新失败后 2 分钟内不再重试，避免把 DSH 压得更卡
_RPC_CACHE_DIR = os.path.join(CENTRAL_TOKEN_DIR, "rpc-cache")


def _cache_file(name):
    return os.path.join(_RPC_CACHE_DIR, name)


def _init_rpc_cache():
    """把上次成功的结果从磁盘读回来：DSH 卡死/重启后，手机也能立刻看到最后的列表和历史。"""
    try:
        os.makedirs(_RPC_CACHE_DIR, exist_ok=True)
    except Exception:
        return
    try:
        for f in os.listdir(_RPC_CACHE_DIR):
            p = os.path.join(_RPC_CACHE_DIR, f)
            try:
                raw = json.load(open(p, "r", encoding="utf-8"))
            except Exception:
                continue
            at = float(raw.get("at") or 0)
            data = raw.get("data")
            if f.startswith("sessions_") and f.endswith(".json"):
                parts = f[len("sessions_"):-len(".json")].split("_")
                if len(parts) >= 2:
                    try:
                        key = (int(parts[0]), "_".join(parts[1:]))
                    except Exception:
                        continue
                    with _RPC_LOCK:
                        _SESS_CACHE[key] = {"at": at, "data": data, "busy": False, "fail_at": 0}
            elif f.startswith("history_") and f.endswith(".json"):
                sid = f[len("history_"):-len(".json")]
                with _RPC_LOCK:
                    _HIST_CACHE[sid] = {"at": at, "data": data, "busy": False, "fail_at": 0}
    except Exception:
        pass


def _save_sessions_cache(key, data):
    try:
        os.makedirs(_RPC_CACHE_DIR, exist_ok=True)
        limit, archived = key
        name = "sessions_%d_%s.json" % (limit, re.sub(r"[^0-9a-zA-Z._-]", "_", str(archived)))
        json.dump({"at": time.time(), "data": data}, open(_cache_file(name), "w", encoding="utf-8"))
    except Exception:
        pass


def _save_history_cache(sid, data):
    try:
        os.makedirs(_RPC_CACHE_DIR, exist_ok=True)
        name = "history_%s.json" % re.sub(r"[^0-9a-zA-Z._-]", "_", sid)
        json.dump({"at": time.time(), "data": data}, open(_cache_file(name), "w", encoding="utf-8"))
    except Exception:
        pass


def _misc_cached(key, ttl, fetch):
    with _RPC_LOCK:
        item = _MISC_CACHE.get(key)
    if item is not None and time.time() - item["at"] < ttl:
        return item["data"]
    data = fetch()
    with _RPC_LOCK:
        _MISC_CACHE[key] = {"at": time.time(), "data": data}
    return data


def _fetch_sessions(limit, archived):
    return dshapi.sessions(limit, archived=archived)


def _spawn_sessions_refresh(key, limit, archived):
    with _RPC_LOCK:
        item = _SESS_CACHE.get(key)
        if item is None:
            return
        now = time.time()
        if item.get("busy"):
            return
        if now - item.get("fail_at", 0) < _BG_RETRY_GAP:
            return
        item["busy"] = True
    threading.Thread(target=_refresh_sessions_bg, args=(limit, archived), daemon=True).start()


def _sessions_cached(limit, archived):
    key = (limit, archived)
    with _RPC_LOCK:
        item = _SESS_CACHE.get(key)
    now = time.time()
    if item is not None and item.get("data") is not None and now - item["at"] < _STALE_MAX:
        # 有缓存就先回，绝不因 DSH 卡住而让手机干等
        if now - item["at"] > 15:
            _spawn_sessions_refresh(key, limit, archived)
        return item["data"]
    with _RPC_LOCK:
        lock = _SESS_FL.setdefault(key, threading.Lock())
    with lock:
        with _RPC_LOCK:
            item = _SESS_CACHE.get(key)
            if item is not None and item.get("data") is not None and time.time() - item["at"] < _STALE_MAX:
                return item["data"]
            if item is not None and time.time() - item.get("fail_at", 0) < _BG_RETRY_GAP:
                return None
        try:
            data = _fetch_sessions(limit, archived)
        except Exception:
            with _RPC_LOCK:
                _SESS_CACHE[key] = {"at": 0, "data": None, "busy": False, "fail_at": time.time()}
            return None
        with _RPC_LOCK:
            _SESS_CACHE[key] = {"at": time.time(), "data": data, "busy": False, "fail_at": 0}
        _save_sessions_cache(key, data)
        return data


def _refresh_sessions_bg(limit, archived):
    key = (limit, archived)
    try:
        data = _fetch_sessions(limit, archived)
        with _RPC_LOCK:
            _SESS_CACHE[key] = {"at": time.time(), "data": data, "busy": False, "fail_at": 0}
        _save_sessions_cache(key, data)
    except Exception:
        with _RPC_LOCK:
            item = _SESS_CACHE.get(key)
            if item is not None:
                item["busy"] = False
                item["fail_at"] = time.time()


def _load_history(sid, limit, before):
    data = dshapi.messages(sid, limit, before)
    if not before:
        try:
            pending = dshapi.pending_messages(sid, data.get("messages") or [])
            if pending:
                data["messages"] = (data.get("messages") or []) + pending
        except Exception:
            pass
    return data


def _spawn_history_refresh(sid, limit):
    with _RPC_LOCK:
        item = _HIST_CACHE.get(sid)
        if item is None:
            return
        now = time.time()
        if item.get("busy"):
            return
        if now - item.get("fail_at", 0) < _BG_RETRY_GAP:
            return
        item["busy"] = True
    threading.Thread(target=_refresh_history_bg, args=(sid, limit), daemon=True).start()


def _history_cached(sid, limit, before):
    if before is not None:
        return _load_history(sid, limit, before)
    with _RPC_LOCK:
        item = _HIST_CACHE.get(sid)
    now = time.time()
    if item is not None and item.get("data") is not None and now - item["at"] < _STALE_MAX:
        if now - item["at"] > _HIST_TTL:
            _spawn_history_refresh(sid, limit)
        return item["data"]
    with _RPC_LOCK:
        lock = _HIST_FL.setdefault(sid, threading.Lock())
    with lock:
        with _RPC_LOCK:
            item = _HIST_CACHE.get(sid)
            if item is not None and item.get("data") is not None and time.time() - item["at"] < _STALE_MAX:
                return item["data"]
            if item is not None and time.time() - item.get("fail_at", 0) < _BG_RETRY_GAP:
                return None
        try:
            data = _load_history(sid, limit, before)
        except Exception:
            with _RPC_LOCK:
                _HIST_CACHE[sid] = {"at": 0, "data": None, "busy": False, "fail_at": time.time()}
            return None
        with _RPC_LOCK:
            _HIST_CACHE[sid] = {"at": time.time(), "data": data, "busy": False, "fail_at": 0}
        _save_history_cache(sid, data)
        return data


def _refresh_history_bg(sid, limit):
    try:
        data = _load_history(sid, limit, None)
        with _RPC_LOCK:
            _HIST_CACHE[sid] = {"at": time.time(), "data": data, "busy": False, "fail_at": 0}
        _save_history_cache(sid, data)
    except Exception:
        with _RPC_LOCK:
            item = _HIST_CACHE.get(sid)
            if item is not None:
                item["busy"] = False
                item["fail_at"] = time.time()


def _invalidate_sessions():
    with _RPC_LOCK:
        _SESS_CACHE.clear()


def _invalidate_history(sid):
    with _RPC_LOCK:
        _HIST_CACHE.pop(sid, None)


def _prewarm_caches():
    """启动后先预取会话列表和最近几个会话的历史，避免手机第一次打开等 DSH 慢接口十几秒。"""
    time.sleep(2.0)
    try:
        rows = _sessions_cached(60, "all") or []
        sids = [r.get("id") for r in rows if isinstance(r, dict)][:3]
        for sid in sids:
            if not sid:
                continue
            try:
                _history_cached(sid, 20, None)
            except Exception:
                pass
    except Exception:
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "DSHBridge/0.2"

    def log_message(self, fmt, *args):
        sys.stderr.write("bridge: " + (fmt % args) + "\n")

    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def pair_allowed(self):
        host = self.headers.get("Host") or ""
        try:
            hostname = urlparse("http://" + host).hostname
            addr = self.client_address[0] if self.client_address else ""
            return (hostname in ("127.0.0.1", "localhost", "::1")
                    and ipaddress.ip_address(addr).is_loopback)
        except Exception:
            return False

    def send_pair_page(self):
        body = pairing_page_html().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def authorized(self, query):
        tok = self.headers.get("X-Bridge-Token") or query.get("t", [""])[0]
        if tok != TOKEN:
            self.send_json({"ok": False, "error": "unauthorized"}, 401)
            return False
        return True

    def do_GET(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path == "/pair":
            if not self.pair_allowed():
                self.send_json({"ok": False, "error": "forbidden"}, 403)
                return
            self.send_pair_page()
            return
        if not self.authorized(query):
            return
        if url.path == "/api/ping":
            self.send_json({"ok": True, "time": int(time.time()), "host": os.environ.get("COMPUTERNAME", ""),
                            "clientPlatform": detect_client_platform(self.headers)})
        elif url.path == "/api/status":
            pid = dsh_pid()
            self.send_json({"ok": True, "dshRunning": pid is not None, "dshPid": pid,
                            "rpc": self._probe_rpc()})
        elif url.path in ("/api/screen.jpg", "/api/screen.png"):
            try:
                monitor = int(query.get("monitor", ["-1"])[0] or -1)
            except Exception:
                monitor = -1
            try:
                maxw = float(query.get("w", ["1200"])[0] or 1200)
            except Exception:
                maxw = 1200
            maxw = max(400.0, min(7680.0, maxw))
            fmt = query.get("fmt", [""])[0].strip().lower()
            if not fmt:
                fmt = "png" if url.path.endswith(".png") else "jpeg"
            data = screenshot(monitor, maxw, fmt)
            if not data:
                self.send_json({"ok": False, "error": "capture_failed"}, 500)
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if fmt == "png" else "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        elif url.path == "/api/screens":
            try:
                self.send_json({"ok": True, "screens": list_screens()})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/endpoints":
            try:
                self.send_json({"ok": True, "endpoints": local_endpoints(), "tunnel": tunnel_url()})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/shell/read":
            since = int(query.get("since", ["0"])[0] or 0)
            data, total = _Shell.read(since)
            self.send_json({"ok": True, "data": data, "pos": total, "shell": _Shell.kind,
                            "gen": _Shell.gen,
                            "running": _Shell.proc is not None and _Shell.proc.poll() is None})
        elif url.path == "/api/dsh/sessions":
            try:
                limit = int(query.get("limit", ["60"])[0])
                archived = query.get("archived", ["all"])[0]
                rows = _sessions_cached(limit, archived)
                if rows is None:
                    self.send_json({"ok": False, "error": "dsh_busy"}, 502)
                    return
                self.send_json({"ok": True, "sessions": rows})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/history":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                limit = int(query.get("limit", ["60"])[0])
                before = query.get("before", [""])[0]
                before = int(before) if before else None
                data = _history_cached(sid, limit, before)
                if data is None:
                    self.send_json({"ok": False, "error": "dsh_busy"}, 502)
                    return
                self.send_json({"ok": True, **data})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/generated":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                refresh = query.get("refresh", ["0"])[0] == "1"
                files = _misc_cached("generated:" + sid + ":" + ("1" if refresh else "0"), 20.0,
                                     lambda: dshapi.generated_files(sid, refresh))
                self.send_json({"ok": True, "sid": sid, "files": files})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/trajectory":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                limit = int(query.get("limit", ["160"])[0] or 160)
                data = dshapi.trajectory(sid, limit)
                try:
                    existing = []
                    for t in (data.get("turns") or []):
                        for it in (t.get("items") or []):
                            if it.get("kind") == "user":
                                existing.append({"role": "user", "text": it.get("text") or ""})
                    data["pending"] = dshapi.pending_messages(sid, existing)
                    st = dshapi.state(sid) or {}
                    data["running"] = bool(st.get("running"))
                    data["active"] = bool(st.get("active"))
                except Exception:
                    pass
                self.send_json({"ok": True, **data})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/export":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                self.send_json({"ok": True, **dshapi.export_conversation(sid)})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/plugins":
            try:
                self.send_json({"ok": True, "bundles": dshapi.plugin_bundles()})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/stats":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                v = _misc_cached("stats:" + sid, 5.0, lambda: dshapi.session_stats(sid))
                self.send_json({"ok": True, **v})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/search":
            q = query.get("q", [""])[0].strip()
            if not q:
                self.send_json({"ok": True, "items": []})
                return
            try:
                scan = int(query.get("scan", ["0"])[0] or 0)
                items = dshapi.search_sessions(q, scan=scan)
                self.send_json({"ok": True, "items": items})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/files/list":
            root = query.get("root", [""])[0].strip()
            path = query.get("path", ["."])[0]
            sid = query.get("sid", [""])[0].strip()
            try:
                if root:
                    sid = root_session(root)
                    full = os.path.join(os.path.abspath(root), path if path not in (".", "") else "")
                    if not os.path.abspath(full).startswith(os.path.abspath(root)):
                        path = "."
                if not sid:
                    self.send_json({"ok": False, "error": "sid_or_root_required"}, 400)
                    return
                v = dshapi.ws_list(sid, path)
                self.send_json({"ok": True, "sid": sid, "path": v.get("path"),
                                "entries": v.get("entries") or [], "truncated": bool(v.get("truncated"))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/files/read":
            root = query.get("root", [""])[0].strip()
            path = query.get("path", [""])[0]
            sid = query.get("sid", [""])[0].strip()
            try:
                if root:
                    sid = root_session(root)
                if not sid or not path:
                    self.send_json({"ok": False, "error": "sid_and_path_required"}, 400)
                    return
                v = dshapi.ws_read(sid, path)
                text = v.get("text") or ""
                self.send_json({"ok": True, "path": v.get("absolutePath"), "text": text[:200000],
                                "lines": v.get("lines"), "bytes": v.get("bytes"), "eof": bool(v.get("eof"))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/files/raw":
            root = query.get("root", [""])[0].strip()
            rel = query.get("path", [""])[0].strip()
            if not root or not rel:
                self.send_json({"ok": False, "error": "root_path_required"}, 400)
                return
            try:
                root_abs = os.path.abspath(root)
                full = os.path.abspath(os.path.join(root_abs, rel.replace("/", os.sep)))
                if os.path.commonpath([root_abs, full]) != root_abs:
                    self.send_json({"ok": False, "error": "forbidden"}, 403)
                    return
                if not os.path.isfile(full):
                    self.send_json({"ok": False, "error": "not_found"}, 404)
                    return
                with open(full, "rb") as f:
                    data = f.read()
                ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/files/stat":
            p = query.get("path", [""])[0].strip()
            if not p:
                self.send_json({"ok": False, "error": "path_required"}, 400)
                return
            try:
                ap = os.path.abspath(os.path.expanduser(p))
                st = os.stat(ap)
                self.send_json({"ok": True, "path": ap, "name": os.path.basename(ap) or ap,
                                "type": "directory" if os.path.isdir(ap) else "file",
                                "size": st.st_size})
            except Exception:
                self.send_json({"ok": False, "error": "not_found"}, 404)
        elif url.path == "/api/dsh/presets":
            try:
                v = dshapi.agent_presets()
                self.send_json({"ok": True, "presets": v.get("presets") or []})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/context":
            sid = query.get("sid", [""])[0] or None
            try:
                v = _misc_cached("context:" + (sid or "default"), 30.0, lambda: dshapi.context(sid))
                self.send_json({"ok": True, **v})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/stream":
            sid = query.get("sid", [""])[0]
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            self.stream_follow(sid)
        elif url.path == "/api/dsh/state":
            sid = query.get("sid", [""])[0]
            try:
                self.send_json({"ok": True, "state": _misc_cached("state:" + sid, 2.0, lambda: dshapi.state(sid))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/meme/image":
            desc = query.get("desc", [""])[0]
            path = query.get("path", [""])[0]
            try:
                img = dshapi.meme_image(desc=desc, path=path)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
                return
            if not img:
                self.send_json({"ok": False, "error": "no_match"}, 404)
                return
            data, ctype = img
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(data)
        elif url.path == "/api/dsh/memes":
            q = query.get("q", [""])[0]
            try:
                limit = int(query.get("limit", ["60"])[0] or 60)
                offset = int(query.get("offset", ["0"])[0] or 0)
                rows = dshapi.meme_list(q, limit, offset)
                self.send_json({"ok": True, "items": rows})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/apk/info":
            apk = os.path.normpath(os.path.join(HERE, "..", "android", "DSHRemote-debug.apk"))
            mf = os.path.normpath(os.path.join(HERE, "..", "android", "AndroidManifest.xml"))
            if not os.path.isfile(apk):
                self.send_json({"ok": False, "error": "apk_not_found"}, 404)
                return
            try:
                manifest = open(mf, "r", encoding="utf-8").read()
                vc = re.search(r'android:versionCode="(\d+)"', manifest)
                vn = re.search(r'android:versionName="([^"]+)"', manifest)
                with open(apk, "rb") as f:
                    apk_bytes = f.read()
                self.send_json({"ok": True,
                                "versionCode": int(vc.group(1)) if vc else 0,
                                "versionName": vn.group(1) if vn else "",
                                "size": len(apk_bytes),
                                "sha256": hashlib.sha256(apk_bytes).hexdigest(),
                                "mtime": int(os.path.getmtime(apk))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/apk":
            apk = os.path.normpath(os.path.join(HERE, "..", "android", "DSHRemote-debug.apk"))
            if not os.path.isfile(apk):
                self.send_json({"ok": False, "error": "apk_not_found"}, 404)
                return
            with open(apk, "rb") as f:
                data = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.android.package-archive")
            self.send_header("Content-Disposition", 'attachment; filename="DSHRemote-debug.apk"')
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        elif url.path == "/api/dsh/attachment":
            aid = query.get("id", [""])[0]
            try:
                img = dshapi.attachment_bytes(aid)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
                return
            if not img:
                self.send_json({"ok": False, "error": "not_found"}, 404)
                return
            data, ctype = img
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=3600")
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_json({"ok": False, "error": "not_found"}, 404)

    def stream_follow(self, sid):
        """SSE：把 session/follow 的事件推给手机（HTTP/1.0，无 Content-Length，连接关闭即结束）。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

        def emit(obj):
            self.wfile.write(("data: " + json.dumps(obj, ensure_ascii=False) + "\n\n").encode("utf-8"))
            self.wfile.flush()

        gen = None
        try:
            emit({"type": "open"})
            gen = dshstream.follow(sid, timeout=90, assistant=True)
            last_rev = None
            for msg in gen:
                kind = msg.get("type")
                if kind == "item":
                    v = msg.get("value")
                    if isinstance(v, dict) and v.get("type") == "event":
                        emit({"type": "event", "event": v.get("event")})
                    elif isinstance(v, dict) and v.get("type") == "snapshot":
                        emit({"type": "snapshot", "cursor": v.get("cursor")})
                    elif isinstance(v, dict) and v.get("type") == "assistant-stream":
                        frame = v.get("frame") or {}
                        ft = frame.get("type")
                        rev = frame.get("revision")
                        if last_rev is not None and isinstance(rev, int) and rev != last_rev + 1:
                            # 丢帧：让客户端丢掉已累积的半截文本
                            emit({"type": "stream", "state": "reset"})
                        if isinstance(rev, int):
                            last_rev = rev
                        if ft == "start":
                            last_rev = rev if isinstance(rev, int) else None
                            emit({"type": "stream", "state": "start",
                                  "turn": frame.get("turn"), "step": frame.get("step")})
                        elif ft == "chunk":
                            ch = frame.get("chunk") or {}
                            if ch.get("type") == "text-delta" and ch.get("text"):
                                emit({"type": "delta", "text": ch.get("text")})
                            elif ch.get("type") == "reasoning-delta" and ch.get("text"):
                                emit({"type": "reasoning", "text": ch.get("text")})
                        elif ft == "end":
                            emit({"type": "stream", "state": "end",
                                  "outcome": ((frame.get("outcome") or {}).get("kind"))})
                elif kind == "error":
                    emit({"type": "error", "error": msg.get("error")})
                else:
                    break
        except Exception as exc:
            try:
                emit({"type": "error", "error": str(exc)[:200]})
            except Exception:
                pass
        finally:
            try:
                if gen is not None:
                    gen.close()
            except Exception:
                pass
            try:
                self.wfile.write(b": bye\n\n")
                self.wfile.flush()
            except Exception:
                pass

    def _probe_rpc(self):
        try:
            dshapi.rpc("session/list", timeout=5)
            return True
        except Exception:
            return False

    def do_POST(self):
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if not self.authorized(query):
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        ctype = str(self.headers.get("Content-Type") or "").lower()
        if url.path == "/api/stt" and "application/octet-stream" in ctype:
            try:
                if not raw:
                    self.send_json({"ok": False, "error": "empty_audio"}, 400)
                    return
                if len(raw) > 16 * 1024 * 1024:
                    self.send_json({"ok": False, "error": "audio_too_large"}, 413)
                    return
                rate = int(query.get("rate", ["16000"])[0] or 16000)
                channels = int(query.get("channels", ["1"])[0] or 1)
                bits = int(query.get("bits", ["16"])[0] or 16)
                result = transcribe_pcm(raw, rate, channels, bits)
                self.send_json(result, 200 if result.get("ok") else 500)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
            return
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            payload = {}

        if url.path == "/api/stt":
            try:
                raw_audio = base64.b64decode(payload.get("data") or "")
                if not raw_audio:
                    self.send_json({"ok": False, "error": "empty_audio"}, 400)
                    return
                if len(raw_audio) > 16 * 1024 * 1024:
                    self.send_json({"ok": False, "error": "audio_too_large"}, 413)
                    return
                rate = int(payload.get("rate") or 16000)
                channels = int(payload.get("channels") or 1)
                bits = int(payload.get("bits") or 16)
                result = transcribe_pcm(raw_audio, rate, channels, bits)
                self.send_json(result, 200 if result.get("ok") else 500)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
            return

        if url.path == "/api/launch":
            if dsh_pid() is not None:
                self.send_json({"ok": True, "already": True})
                return
            try:
                launch_dsh()
                self.send_json({"ok": True})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/exec":
            cmd = (payload.get("cmd") or "").strip()
            if not cmd:
                self.send_json({"ok": False, "error": "empty"}, 400)
                return
            timeout = float(payload.get("timeout") or 25)
            started = time.time()
            try:
                proc = subprocess.run(["cmd.exe", "/c", cmd], capture_output=True, timeout=timeout)
                self.send_json({
                    "ok": True,
                    "code": proc.returncode,
                    "stdout": proc.stdout.decode("utf-8", "replace")[-20000:],
                    "stderr": proc.stderr.decode("utf-8", "replace")[-8000:],
                    "ms": int((time.time() - started) * 1000),
                })
            except subprocess.TimeoutExpired:
                self.send_json({"ok": False, "error": "timeout"}, 504)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/dsh/send":
            sid = (payload.get("sid") or "").strip()
            text = payload.get("text") or ""
            mode = payload.get("mode") or "queue"
            images = payload.get("images") or []
            files = payload.get("files") or []
            request_id = (payload.get("requestId") or "").strip() or None
            if not text.strip() and not images and not files:
                self.send_json({"ok": False, "error": "empty"}, 400)
                return
            try:
                title = ""
                cwd = ""
                if not sid:
                    # 没有 sid = 首页/新会话：必须新建会话，不能劫持到正在运行的旧会话
                    cwd = payload.get("cwd") or ""
                    sid = dshapi.create(cwd=(cwd or None),
                                        agent_preset=(payload.get("agentPreset") or None),
                                        attach_workspace=True)["sessionId"]
                if mode == "auto":
                    try:
                        st = dshapi.state(sid) or {}
                        mode = "steer" if st.get("running") else "queue"
                    except Exception:
                        mode = "queue"
                provider = (payload.get("provider") or "").strip()
                model = (payload.get("model") or "").strip()
                effort = (payload.get("reasoningEffort") or "").strip() or None
                if provider and model:
                    try:
                        dshapi.select_model(sid, provider, model, effort)
                    except Exception:
                        pass
                receipts = []
                for f in files:
                    up = dshapi.upload_file(sid, f.get("name") or "file.bin", f.get("data") or "")
                    receipts.append({"receiptId": up["receiptId"]})
                try:
                    r = dshapi.prompt(sid, text, mode, request_id=request_id, images=images, files=receipts)
                except Exception:
                    if mode == "steer":
                        r = dshapi.prompt(sid, text, "queue", request_id=request_id, images=images, files=receipts)
                    else:
                        raise
                self.send_json({"ok": True, "sid": sid, "title": title, "cwd": cwd,
                                "accepted": bool(r.get("accepted")), "mode": mode})
                _invalidate_history(sid)
                _invalidate_sessions()
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/new":
            try:
                cwd = (payload.get("cwd") or "").strip() or None
                preset = (payload.get("agentPreset") or "").strip() or None
                v = dshapi.create(cwd, preset, attach_workspace=True)
                self.send_json({"ok": True, "sid": v.get("sessionId"), "agentPreset": v.get("agentPreset")})
                _invalidate_sessions()
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/rename":
            sid = (payload.get("sid") or "").strip()
            title = (payload.get("title") or "").strip()
            try:
                dshapi.rename(sid, title)
                self.send_json({"ok": True})
                _invalidate_sessions()
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/shell/open":
            kind = (payload.get("shell") or "cmd").strip().lower()
            self.send_json({"ok": _Shell.start(kind), "shell": _Shell.kind})
        elif url.path == "/api/shell/write":
            data = payload.get("data") or ""
            echo = payload.get("echo", True)
            self.send_json({"ok": _Shell.write(data, echo=bool(echo))})
        elif url.path == "/api/shell/close":
            _Shell.close()
            self.send_json({"ok": True})
        elif url.path == "/api/client/exit":
            # App 退出时调用：只清理 App 使用期间拉起的临时 shell 进程树；
            # 不动 DSH 本体、cloudflared 隧道、freelane 代理等核心进程/文件
            _Shell.close()
            self.send_json({"ok": True})
        elif url.path == "/api/wol":
            mac = payload.get("mac") or ""
            try:
                targets = send_wol(mac, payload.get("broadcast"))
                self.send_json({"ok": True, "mac": mac, "broadcast": targets})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
        elif url.path == "/api/power":
            try:
                act = payload.get("action")
                power_action(act)
                self.send_json({"ok": True, "action": act})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
        elif url.path == "/api/mouse":
            try:
                mouse_action(payload)
                self.send_json({"ok": True})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
        elif url.path == "/api/keyboard":
            try:
                keyboard_action(payload)
                self.send_json({"ok": True})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 400)
        elif url.path == "/api/dsh/pin":
            sid = (payload.get("sid") or "").strip()
            on = bool(payload.get("on", True))
            try:
                v = dshapi.pin(sid, on)
                self.send_json({"ok": True, "value": v})
                _invalidate_sessions()
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/dsh/archive":
            sid = (payload.get("sid") or "").strip()
            on = bool(payload.get("on", True))
            try:
                v = dshapi.archive(sid, on)
                self.send_json({"ok": True, "value": v})
                _invalidate_sessions()
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 500)
        elif url.path == "/api/dsh/retry":
            sid = (payload.get("sid") or "").strip()
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                text = dshapi.last_user_text(sid)
                if not text:
                    self.send_json({"ok": False, "error": "no_user_message"}, 404)
                    return
                dshapi.prompt(sid, text)
                self.send_json({"ok": True, "text": text[:200]})
                _invalidate_history(sid)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/feedback":
            sid = (payload.get("sid") or "").strip()
            mid = (payload.get("messageId") or "").strip()
            rating = (payload.get("rating") or "").strip()
            if not sid or not mid or rating not in ("positive", "negative"):
                self.send_json({"ok": False, "error": "sid_messageId_rating_required"}, 400)
                return
            try:
                self.send_json({"ok": True, "result": dshapi.feedback_put(sid, mid, rating, payload.get("note"))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/preset":
            sid = (payload.get("sid") or "").strip()
            preset = (payload.get("preset") or "").strip()
            if not sid or not preset:
                self.send_json({"ok": False, "error": "sid_preset_required"}, 400)
                return
            try:
                self.send_json({"ok": True, "result": dshapi.select_preset(sid, preset)})
            except Exception as exc:
                msg = str(exc)
                if "already started" in msg:
                    msg = "session_started"   # 首轮之后不能换 preset，只能新建会话
                self.send_json({"ok": False, "error": msg}, 502)
        elif url.path == "/api/dsh/model":
            sid = (payload.get("sid") or "").strip()
            provider = (payload.get("provider") or "").strip()
            model = (payload.get("model") or "").strip()
            effort = payload.get("reasoningEffort") or None
            if not sid or not provider or not model:
                self.send_json({"ok": False, "error": "sid_provider_model_required"}, 400)
                return
            try:
                self.send_json({"ok": True, "selected": dshapi.select_model(sid, provider, model, effort)})
                with _RPC_LOCK:
                    _MISC_CACHE.pop("context:" + sid, None)
                    _MISC_CACHE.pop("context:default", None)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/plugin":
            name = (payload.get("name") or "").strip()
            if not name:
                self.send_json({"ok": False, "error": "name_required"}, 400)
                return
            try:
                self.send_json({"ok": True, "result": dshapi.plugin_set_bundle(name, bool(payload.get("enabled")))})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/permission":
            sid = (payload.get("sid") or "").strip()
            preset = (payload.get("preset") or "").strip()
            if not sid or not preset:
                self.send_json({"ok": False, "error": "sid_preset_required"}, 400)
                return
            try:
                self.send_json({"ok": True, "result": dshapi.set_permission(sid, preset)})
                with _RPC_LOCK:
                    _MISC_CACHE.pop("context:" + sid, None)
                    _MISC_CACHE.pop("context:default", None)
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        elif url.path == "/api/dsh/cancel":
            sid = (payload.get("sid") or "").strip()
            if not sid:
                self.send_json({"ok": False, "error": "sid_required"}, 400)
                return
            try:
                dshapi.cancel(sid)
                self.send_json({"ok": True})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, 502)
        else:
            self.send_json({"ok": False, "error": "not_found"}, 404)


def main():
    print("DSH Remote bridge")
    print("  token :", TOKEN)
    print("  port  :", PORT)
    print("  dsh   :", DSH_EXE)
    try:
        import freelane
        freelane.start()
        print("  free  : 127.0.0.1:18890 -> opencode free lane")
    except Exception as exc:
        print("  free  : proxy failed:", exc)
    try:
        start_tunnel()
    except Exception as exc:
        print("  tunnel: start failed:", exc)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    _init_rpc_cache()
    threading.Thread(target=_prewarm_caches, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("bye")


if __name__ == "__main__":
    main()
