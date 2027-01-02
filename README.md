<div align="center">

# 📱 DSH Remote

**把 DeepSeek Harness 装进口袋。**

在手机上继续你的 AI 会话、翻文件、开终端、看桌面、敲键盘——顺手遥控整台电脑。
一个 App，接上 DSH NEXT / DeepSeek Harness、Kimi Code，还有本地跑的 LocalMaxxer。

[![version](https://img.shields.io/badge/version-1.2.4-356fe5)](CHANGELOG.md)
[![platform](https://img.shields.io/badge/Windows-10%2F11-0078D4)]()
[![android](https://img.shields.io/badge/Android-7.0%2B-3DDC84)]()
[![harmony](https://img.shields.io/badge/HarmonyOS-API%2012-0A59F7)]()
[![license](https://img.shields.io/badge/license-Apache--2.0-green)](LICENSE)

[English](README.en.md) · [更新日志](CHANGELOG.md) · [API 契约](docs/openapi.yaml) · [排障](docs/troubleshooting.md) · [安全策略](SECURITY.md)

</div>

---

## 📸 一眼看懂

![DSH Remote 演示](docs/screenshots/demo.gif)

<p align="center">
  <img src="docs/screenshots/sessions.png" width="220" alt="会话列表">
  <img src="docs/screenshots/chat.png" width="220" alt="聊天">
  <img src="docs/screenshots/cast.png" width="220" alt="投屏">
</p>
<p align="center">
  <img src="docs/screenshots/cast-keyboard.png" width="220" alt="107 键模拟键盘">
  <img src="docs/screenshots/cast-keymouse.png" width="220" alt="模拟鼠标触控板">
  <img src="docs/screenshots/drawer.png" width="220" alt="侧边菜单">
</p>

> 真机截图（华为 ANA-AN00 · Android / HarmonyOS）。上面是 5 帧动图：会话列表 → 聊天 → 投屏 → 107 键模拟键盘 → 模拟鼠标触控板。

## ✨ 为什么是它

- **手机 = 第二块屏**：会话、思考过程、工具状态、流式回复——桌面上发生什么，手机上就看到什么。
- **不只是聊天**：传文件、开终端、看投屏、动键鼠、语音输入、开关机、WoL 唤醒……都能在手机上完成。
- **三种后端任选**：DSH NEXT / DeepSeek Harness、Kimi Code、本地 LocalMaxxer 引擎，会话列表合并显示，模型选择里一键切换。
- **安全设计不是摆设**：一次性配对令牌、可撤销设备令牌、用户名密码 / 验证码 / TOTP、默认拒绝的文件白名单。
- **零依赖的桥**：Windows 端 bridge 只用 Python 标准库；Rust 原生模块无第三方 crate；Android 无第三方 UI 库。
- **出门也能用**：cloudflared HTTPS 隧道，iOS / 任意设备用浏览器打开 `/m` 即可（强制 HTTPS）。

## 🚀 30 秒上手

1. 装好并登录 **DSH NEXT / DeepSeek Harness**，并安装 **Python 3.10+**。
2. Windows 下运行 `packaging\Start.bat`。只想局域网用：`powershell -File packaging\Start-DSH-Remote.ps1 -LanOnly`。
3. 用手机 App **扫码**（或「UDP 广播发现局域网设备」，或手动填地址+令牌）配对。
4. 手机装新 APK 后，模型选择里能看到 **DSH / Kimi Code / LocalMax / 本地 AI** 分组。

环境自检：

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\Start-DSH-Remote.ps1 -CheckOnly
```

浏览器客户端（iOS Safari / 桌面）——仅 HTTPS 隧道：

```text
https://<你的隧道域名>/m?t=<一次性令牌>
```

## 🧩 功能全景

### 💬 会话与聊天
会话列表 · 新建 · 重命名 · 归档 · 置顶 · 搜索 · 历史 · 重试 · 导出；流式回复、思考过程、工具状态、排队/插话、模型与权限切换；消息反馈、会话统计、轨迹、生成文件。

### 📎 附件与内容
图片 / 文件附件、表情包、Markdown 渲染（Android：标题、粗斜体、代码块、列表、引用、可点链接）、PDF / Markdown 导出。

### 🖥️ 遥控电脑
文件浏览 · 远程终端（ANSI / 多会话 / 历史 / 改尺寸）· 投屏（画质 / 缩放 / 触控 / 快捷键）· 键鼠 · 剪贴板 · 电源 · WoL · 窗口/应用管理 · 语音识别（本地 SenseVoice）。

### 📲 反过来：PC → 手机
DSH（AI）能控制你的 Android 手机：`tap` / `swipe` / `key back|home|recents` / `text` / `open <package>` / `url` / `toast` / `vibrate` / `volume`。
命令行：`python bridge/phone.py status`、`python bridge/phone.py tap 540 1200`、`python bridge/phone.py key back` ……
需要在手机「设置 → 连接 → 手机控制轮询」手动开启，并在系统设置里启用无障碍服务（默认关闭，空令牌时不会轮询）。

### 🔐 配对与登录
- **二维码 / NFC 配对**：一次性、短效令牌；扫码后经 `POST /api/pair/exchange` 换取可撤销设备令牌。
- **局域网 UDP 发现（8771）**：临时 DH 握手 + 整包加密，只应答同网段私网来源；广播内容含物理网卡 MAC 与一次性令牌。
- **登录方式**：用户名密码（PBKDF2-HMAC-SHA256，只存哈希）、邮箱 SMTP / 短信 webhook 动态码、TOTP（Android / CLI 支持）。

### 🎨 客户端体验
深色主题、七套主题色与图标、字体缩放、头像与昵称、平板布局、Android Markdown 渲染、中英文界面。

## 🧠 后端

| 后端 | 说明 |
|---|---|
| **DSH / DSH NEXT** | 默认。走本机 DSH RPC（自动发现端口），支持完整功能。 |
| **Kimi Code** | 在模型选择里选 `Kimi Code` 分组；需本机装好 `kimi web`。 |
| **LocalMax / 本地 AI** | 走 LocalMaxxer 的 `lmx-engine`（本地私有 stdio 协议）。需至少下载完一个模型；纯聊天，不支持附件/工具。 |

## 🏗️ 架构

```text
   Android / HarmonyOS / 浏览器(/m)
              │  HTTP JSON + SSE + token
              ▼
   Python bridge  :8770 ──── cloudflared HTTPS 隧道
              │  127.0.0.1 动态端口
              ▼
   DSH NEXT / DeepSeek Harness · Kimi · LocalMaxxer
```

- Windows 端 bridge：`bridge/`，只依赖 Python 标准库。
- Android：`android/`，纯 Java 17，无 Gradle（PowerShell + SDK 工具链）。
- HarmonyOS：`harmony/`，ArkTS，API 12 / DevEco Studio。
- Rust 原生模块：`rust/`，投屏 JPEG 编码 + WebSocket 转发，无第三方 crate。
- 网页客户端：`web/`（`/m`）。

## ⚙️ 常用环境变量

| 变量 | 作用 |
|---|---|
| `DSH_FILE_ROOTS` | **必填才开放文件接口**（`;` 分隔的绝对目录）。默认拒绝所有 raw 文件访问；`.ssh`/`.dsh`/`.aws`/`.kube` 等凭据目录始终拒绝。 |
| `DSH_UDP` / `DSH_UDP_PORT` | 关闭 / 修改局域网 UDP 发现（默认 8771）。 |
| `DSH_LAN_ONLY=1` | 不启动 cloudflared 隧道，仅局域网。 |
| `DSH_BACKEND` | `dsh` / `kimi` / `localmax` 默认后端。 |
| `DSH_AUTH_TARGETS` | 允许接收验证码的邮箱/手机号（`;` 或 `,` 分隔）。 |
| `DSH_SMTP_HOST` … / `DSH_SMS_WEBHOOK` | 邮件 / 短信验证码投递。 |
| `DSH_2FA_TOTP_SECRET` | 全局 TOTP 二次验证。 |
| `DSH_DATA_DIR` / `DSH_CACHE_DIR` / `DSH_LOG_FILE` | 隔离数据 / 缓存 / 日志位置。 |
| `DSH_NATIVE_DISABLE=1` / `DSH_NATIVE_EXE` | 关闭原生模块 / 指定路径。 |
| `LOCALMAX_ENGINE` / `LOCALMAX_MODELS_DIR` | LocalMaxxer 引擎 / 模型目录覆盖。 |

## 🛠️ 构建与测试

```powershell
python -m unittest discover -s tests -v
powershell -File .\android\build.ps1
powershell -File .\rust\build.ps1 -Test
powershell -File .\packaging\Build-PublicZip.ps1
```

- Android：JDK 17+、Android SDK platform 36、build-tools；发布签名用 `DSH_KEYSTORE` / `DSH_KEY_ALIAS` / `DSH_KEYSTORE_PASSWORD`，`android\build.ps1 -Release`。
- HarmonyOS：DevEco Studio（API 12 / modelVersion 5.0.0）构建 HAP。
- 兼容性：Windows 10/11、Python 3.10+、DSH 0.2.2-rc.5 或 DSH NEXT 2.0.28-next、Kimi Code CLI（`kimi web`）、Android 7.0/API 24+、HarmonyOS API 12。

## 🔒 安全须知

- 令牌 = **全部远程控制权限**，请像密码一样保管；权威文件：`%LOCALAPPDATA%\DSH-Remote\bridge-token.txt`。
- **UDP 8771 与局域网 HTTP 仅限可信局域网**；不可信网络请 `DSH_UDP=0` 或只用二维码配对。远程访问必须走 HTTPS 隧道。
- 明文 HTTP 仅用于局域网。不要把 8770 直接暴露公网。
- HarmonyOS 暂不支持 TOTP（启用后 Harmony 请求 401）。
- 本项目与 DeepSeek 官方无隶属或背书关系。
- 第三方组件：ZXing core（Apache-2.0）、cloudflared（Cloudflare 条款）。详见 [`NOTICE`](NOTICE) 与 [`LICENSE`](LICENSE)。
