<div align="center">

# 📱 DSH Remote

**DeepSeek Harness, in your pocket.**

Keep your AI sessions going from your phone — browse files, open a terminal, watch the desktop, use the keyboard and mouse. One app connects DSH NEXT / DeepSeek Harness, Kimi Code and a local LocalMaxxer engine.

[![version](https://img.shields.io/badge/version-1.2.4-356fe5)](CHANGELOG.md)
[![platform](https://img.shields.io/badge/Windows-10%2F11-0078D4)]()
[![android](https://img.shields.io/badge/Android-7.0%2B-3DDC84)]()
[![harmony](https://img.shields.io/badge/HarmonyOS-API%2012-0A59F7)]()
[![license](https://img.shields.io/badge/license-Apache--2.0-green)](LICENSE)

[简体中文](README.md) · [Changelog](CHANGELOG.md) · [API contract](docs/openapi.yaml) · [Troubleshooting](docs/troubleshooting.md) · [Security](SECURITY.md)

</div>

---

## 📸 At a glance

![DSH Remote demo](docs/screenshots/demo.gif)

<p align="center">
  <img src="docs/screenshots/sessions.png" width="220" alt="Session list">
  <img src="docs/screenshots/chat.png" width="220" alt="Chat">
  <img src="docs/screenshots/cast.png" width="220" alt="Screen casting">
</p>
<p align="center">
  <img src="docs/screenshots/cast-keyboard.png" width="220" alt="107-key on-screen keyboard">
  <img src="docs/screenshots/cast-keymouse.png" width="220" alt="Simulated mouse touchpad">
  <img src="docs/screenshots/drawer.png" width="220" alt="Drawer menu">
</p>

> Real device screenshots (Huawei ANA-AN00). The GIF walks through: session list → chat → casting → 107-key keyboard → mouse touchpad.

## ✨ Why DSH Remote

- **A second screen for your agent**: live replies, thinking, tool status — whatever happens on the desktop shows up on the phone.
- **More than chat**: file transfer, remote terminal, screen casting, keyboard and mouse, voice input, power actions and Wake-on-LAN.
- **Three backends**: DSH NEXT / DeepSeek Harness, Kimi Code and a local LocalMaxxer engine, with one merged session list and a model picker.
- **Security by design**: one-time pairing tokens, revocable device tokens, username/password or verification codes or TOTP, and a default-deny file allowlist.
- **Dependency-light**: the Windows bridge uses only the Python standard library; the Rust helper has no third-party crates; the Android app has no third-party UI library.
- **Works away from home**: a cloudflared HTTPS tunnel, plus an `/m` browser client (HTTPS required) for iOS and any other device.

## 🚀 30-second start

1. Install and sign in to **DSH NEXT / DeepSeek Harness**, and install **Python 3.10+**.
2. On Windows run `packaging\Start.bat`. For LAN only: `powershell -File packaging\Start-DSH-Remote.ps1 -LanOnly`.
3. Pair the phone app by **QR code**, by "UDP 广播发现局域网设备" (LAN discovery), or by entering the server address and token.
4. After updating the APK, the model picker shows the **DSH / Kimi Code / LocalMax** groups.

Environment check:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\Start-DSH-Remote.ps1 -CheckOnly
```

Browser client (iOS Safari / desktop) — HTTPS tunnel only:

```text
https://<your-tunnel-host>/m?t=<one-time-token>
```

## 🧩 Feature map

### 💬 Sessions and chat
Session list · new · rename · archive · pin · search · history · retry · export; streaming replies, reasoning, tool status, queue/steer, model and permission switching; feedback, session stats, trajectory, generated files.

### 📎 Attachments and content
Image / file attachments, meme packs, Markdown rendering (Android: headings, bold/italic, code blocks, lists, quotes, clickable links), PDF / Markdown export.

### 🖥️ Control the PC
File browser · remote terminal (ANSI / multi-session / history / resize) · screen casting (quality / zoom / touch / shortcuts) · keyboard & mouse · clipboard · power · Wake-on-LAN · window/app management · local speech recognition (SenseVoice).

### 📲 The other way: PC → phone
DSH (the agent) can drive your Android phone: `tap` / `swipe` / `key back|home|recents` / `text` / `open <package>` / `url` / `toast` / `vibrate` / `volume`.
CLI: `python bridge/phone.py status`, `python bridge/phone.py tap 540 1200`, `python bridge/phone.py key back`, …
Opt-in: enable "手机控制轮询" under Settings → Connection and enable the Accessibility service. Off by default; an empty token keeps the poller idle.

### 🔐 Pairing and login
- **QR / NFC pairing**: one-time, short-lived token; exchange it at `POST /api/pair/exchange` for a revocable device token.
- **LAN UDP discovery (8771)**: ephemeral DH handshake with an encrypted announce, answered only to same-subnet private sources; includes the physical NIC MAC and a one-time token.
- **Login methods**: username/password (PBKDF2-HMAC-SHA256, hash only), emailed/SMS verification codes, TOTP (Android and CLI).

### 🎨 Client experience
Dark theme, seven accent colours and icons, font scaling, avatar and nickname, tablet layouts, Android Markdown rendering, Chinese/English UI.

## 🧠 Backends

| Backend | Notes |
|---|---|
| **DSH / DSH NEXT** | Default; talks to the local DSH RPC and supports the full feature set. |
| **Kimi Code** | Pick the `Kimi Code` group in the model picker; requires a local `kimi web`. |
| **LocalMax / 本地 AI** | Runs the LocalMaxxer `lmx-engine` over its private stdio protocol. Needs one fully downloaded model; plain chat only (no attachments/tools). |

## 🏗️ Architecture

```text
   Android / HarmonyOS / browser (/m)
              │  HTTP JSON + SSE + token
              ▼
   Python bridge  :8770 ──── cloudflared HTTPS tunnel
              │  127.0.0.1 dynamic port
              ▼
   DSH NEXT / DeepSeek Harness · Kimi · LocalMaxxer
```

- Windows bridge: `bridge/` — Python standard library only.
- Android: `android/` — Java 17, no Gradle (PowerShell + SDK tools).
- HarmonyOS: `harmony/` — ArkTS, API 12 / DevEco Studio.
- Rust helper: `rust/` — casting JPEG encoder + WebSocket forwarding, no third-party crates.
- Web client: `web/` (served at `/m`).

## ⚙️ Environment variables

| Variable | Purpose |
|---|---|
| `DSH_FILE_ROOTS` | Raw file APIs stay **default-deny** until this is set (`;`-separated absolute directories). Credential dirs (`.ssh`/`.dsh`/`.aws`/`.kube` …) are always refused. |
| `DSH_UDP` / `DSH_UDP_PORT` | Disable / change LAN UDP discovery (default 8771). |
| `DSH_LAN_ONLY=1` | Skip the cloudflared tunnel; LAN only. |
| `DSH_BACKEND` | Default backend: `dsh` / `kimi` / `localmax`. |
| `DSH_AUTH_TARGETS` | Owner e-mail / phone numbers allowed to receive verification codes. |
| `DSH_SMTP_HOST` … / `DSH_SMS_WEBHOOK` | E-mail / SMS code delivery. |
| `DSH_2FA_TOTP_SECRET` | Global TOTP second factor. |
| `DSH_DATA_DIR` / `DSH_CACHE_DIR` / `DSH_LOG_FILE` | Isolated data / cache / log paths. |
| `DSH_NATIVE_DISABLE=1` / `DSH_NATIVE_EXE` | Disable / override the native helper. |
| `LOCALMAX_ENGINE` / `LOCALMAX_MODELS_DIR` | LocalMaxxer engine / model directory override. |

## 🛠️ Build and test

```powershell
python -m unittest discover -s tests -v
powershell -File .\android\build.ps1
powershell -File .\rust\build.ps1 -Test
powershell -File .\packaging\Build-PublicZip.ps1
```

- Android: JDK 17+, Android SDK platform 36, build-tools; release signing via `DSH_KEYSTORE` / `DSH_KEY_ALIAS` / `DSH_KEYSTORE_PASSWORD` and `android\build.ps1 -Release`.
- HarmonyOS: DevEco Studio (API 12 / modelVersion 5.0.0) builds the HAP.
- Support matrix: Windows 10/11, Python 3.10+, DSH 0.2.2-rc.5 or DSH NEXT 2.0.28-next, Kimi Code CLI (`kimi web`), Android 7.0 / API 24+, HarmonyOS API 12.

## 🔒 Security notes

- The token grants **full remote control privileges** — treat it like a password. Authoritative file: `%LOCALAPPDATA%\DSH-Remote\bridge-token.txt`.
- **UDP 8771 and LAN HTTP are for trusted LANs only.** On untrusted networks use `DSH_UDP=0` or QR pairing only. Remote access must use the HTTPS tunnel.
- Plain HTTP is for the LAN only; never expose port 8770 to the internet.
- HarmonyOS does not support TOTP yet (requests return 401 once enabled).
- This independent project is not affiliated with or endorsed by DeepSeek.
- Third-party components: ZXing core (Apache-2.0) and separately obtained cloudflared (Cloudflare terms). See [`NOTICE`](NOTICE) and [`LICENSE`](LICENSE).
