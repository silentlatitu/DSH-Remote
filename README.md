# DSH Remote

[English](README.en.md) · 版本 1.2.3 · Apache-2.0

DSH Remote 把本机 DeepSeek Harness / DSH NEXT 与 Kimi Code 的会话、文件和电脑控制能力扩展到 Android 与 HarmonyOS。电脑端 bridge 仅使用 Python 标准库，监听 `0.0.0.0:8770`；远程访问通过 cloudflared HTTPS 隧道。模型选择中的 `Kimi Code` 分组用于切换后续新会话的后端，DSH 与 Kimi 会话会合并显示。

本项目与 DeepSeek 官方无隶属或背书关系。DSH 桌面程序需用户自备并遵守其条款。

## 快速开始

1. 安装并登录 DSH NEXT 或 DeepSeek Harness，安装 Python 3.10+。
2. 在 Windows 运行 `packaging\Start.bat`。仅局域网使用可运行 `powershell -File packaging\Start-DSH-Remote.ps1 -LanOnly`。
3. 在自动打开的本机配对页中，用手机扫码，或复制服务器地址与令牌到 App。

环境检查：

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\Start-DSH-Remote.ps1 -CheckOnly
```

## 功能

- 会话列表、归档、搜索、新建、重命名、历史、重试和导出；置顶目前仅支持 DSH，Kimi 不支持的操作会返回明确错误。
- 流式回复、思考过程、工具状态、排队/插话、模型与权限切换。
- 图片和文件附件、表情、消息反馈、会话统计、轨迹和生成文件。
- 二维码与 NFC 配对（一次性令牌，扫码后换取可撤销的设备令牌）、局域网 UDP 发现（仅私网同网段应答，端口 8771；整包用临时 DH 加密，含物理网卡 MAC 与一次性令牌）、用户名密码 / 邮箱短信验证码登录、局域网地址自动切换、APK 校验更新。
- 文件浏览、远程终端、投屏、键鼠、电源、WoL 和语音识别。
- 深色主题、七套主题色与图标、字体缩放、头像和昵称。
- bridge 持久缓存、单飞、断路器、请求去重、限流、指标和结构化日志。

## 构建与测试

```powershell
python -m unittest discover -s tests -v
powershell -File .\android\build.ps1
powershell -File .\rust\build.ps1 -Test
powershell -File .\packaging\Build-PublicZip.ps1
```

Android 构建需要 JDK 17+、Android SDK platform 36 和 build-tools。发布签名通过 `DSH_KEYSTORE`、`DSH_KEY_ALIAS`、`DSH_KEYSTORE_PASSWORD` 注入，运行 `android\build.ps1 -Release`。

HarmonyOS 源码位于 `harmony/`，使用 DevEco Studio（API 12 / modelVersion 5.0.0）构建 HAP。

`rust/` 提供无第三方 crate 依赖的原生模块，负责 GDI/GDI+ 投屏 JPEG 编码与 DSH/Kimi WebSocket 转发。`rust\build.ps1` 将可执行文件输出到 `native/`。设置 `DSH_NATIVE_DISABLE=1` 可切换回纯 Python 实现，设置 `DSH_NATIVE_EXE` 可指定其他原生模块路径。

## 安全开关与可选功能

- **原始文件 API 默认拒绝。** 必须显式设置 `DSH_FILE_ROOTS`（`os.pathsep` 分隔的绝对目录，Windows 用 `;`），例如 `$env:DSH_FILE_ROOTS='D:\work;C:\Users\me\Documents'`。未设置时 `/api/files/raw`、`/api/files/stat`、`/api/fs/dirs` 与文件传输下载一律返回 403；`root` 查询参数可选且只用于收窄路径。`~/.ssh`、`~/.dsh`、`~/.aws`、`~/.kube`、`~/.netrc`、`~/.git-credentials`、`~/.npmrc`、`AppData` 等凭据位置即使在允许的根目录内也始终拒绝。
- **`/m` 网页客户端仅经 HTTPS 隧道访问。** 页面在明文 HTTP 下拒绝读取令牌或发送凭据；静态资源响应带严格 CSP、`X-Frame-Options: DENY`、`Referrer-Policy: no-referrer`、`Cache-Control: no-store`。不要把 8770 明文端口直接暴露到公网。
- **UDP 发现（8771）与局域网 HTTP 仅用于可信局域网。** 同网段主机可能获取一次性配对令牌；不可信网络请用 `DSH_UDP=0` 关闭发现，或只用二维码配对。
- **手机控制（PC → Android）。** 在 Android「设置 → 连接 → 手机控制轮询」显式开启（默认关闭），并在系统设置中启用无障碍服务；未配对（空令牌）时轮询线程保持空闲。PC 端用 `python bridge/phone.py status`、`python bridge/phone.py tap 540 1200`、`python bridge/phone.py key back` 等命令。
- **HarmonyOS 暂不支持 TOTP 二次验证。** bridge 启用 TOTP 后 Harmony 请求会返回 401；目前 Android 客户端与 `bridge/phone.py` 会发送 `X-Bridge-OTP`。启用前请先用 Android/CLI，或关闭 TOTP。

## 架构

```text
Android / HarmonyOS
        │ HTTP JSON + SSE + token
        ▼
Python bridge :8770 ── cloudflared Quick Tunnel
        │ 127.0.0.1 动态端口
        ▼
DSH NEXT / DeepSeek Harness RPC
```

令牌权威文件为 `%LOCALAPPDATA%\DSH-Remote\bridge-token.txt`。不要把配对二维码、令牌或签名密钥公开。接口契约见 [`docs/openapi.yaml`](docs/openapi.yaml)，排障见 [`docs/troubleshooting.md`](docs/troubleshooting.md)。

## 安全与许可

单令牌具有全部远程控制权限。明文 HTTP 仅用于局域网，远程访问必须使用 HTTPS。安全上报见 [`SECURITY.md`](SECURITY.md)。

第三方组件包括 ZXing core（Apache-2.0）和单独获取的 cloudflared（Cloudflare 条款）。详见 [`NOTICE`](NOTICE) 与 [`LICENSE`](LICENSE)。
