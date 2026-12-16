# DSH Remote 交接文档（2026-12-16）

## 当前版本

- 版本：**0.3.83**
- Android：`versionCode 95`，`versionName 0.3.83`
- HarmonyOS：`versionCode 300083`，`versionName 0.3.83`
- Android APK（发布签名）：
  - 文件：`DSHRemote-debug.apk`、`android/DSHRemote-debug.apk`
  - 大小：570,462 字节
  - SHA-256：`000AB38EA78DA8D6E9A3F5B99EE42BAC1DA99441ECAF04306781D5D58AA51F47`
- 公开压缩包：`DSH-Remote-0.3.83-win-android-public.zip`

> 0.3.75 起使用独立发布签名；0.3.74 及更早版本使用已泄漏的调试签名，从这些版本升级前需要先卸载旧版。0.3.75 → 0.3.83 可直接更新。

## 仓库与分支

- GitHub：`https://github.com/silentlatitu/DSH-Remote`
- 分支：`main`
- 0.3.75 安全修复提交：`918a7df`；0.3.76 的 DSH NEXT 兼容修复与 0.3.83 的图标/桌面包修复见 `git log`。
- 注意：该远端仓库使用 **SHA-256 Git 对象格式**。请直接 `git clone`；不要在本地用默认 SHA-1 重新初始化后 push，否则会报 `mismatched algorithms`。

## 结构与功能

- `android/`：原生 Java Android 客户端，无 AndroidX/Gradle，`build.ps1` 手工打包。
- `bridge/`：Windows Python bridge，端口 8770；包含 DSH RPC、文件、终端、投屏、鼠标键盘、电源、语音识别、二维码配对页。0.3.83 起同时兼容旧的 `DeepSeek Harness.exe` 与新的 `DSH NEXT.exe`（当前 DSH NEXT 2.0.28-next）：启动器、bridge 和 dshapi 都会识别两种进程名/安装路径；在 `packaging/` 子目录运行启动器时会自动向上查找 `bridge/`、`android/`。
- `harmony/`：HarmonyOS NEXT ArkTS/ArkUI 客户端源码，API 12；没有预构建 HAP。
- `cpp/`：电脑端截屏辅助程序（`bridge/dshnative.exe`）与手机端投屏对照源码。
- `vscode-ext/`：可选 VS Code 插件。

主要能力：

- Android + HarmonyOS 共用同一个 Windows bridge，不按平台拆 Windows 程序。
- 会话、历史、SSE、图片/文件附件、统计、轨迹、模型/权限、置顶/归档、投屏、鼠标/键盘、文件浏览、终端、电源/WOL、插件管理。
- HarmonyOS 通过 Scan Kit 实时扫码连接；Android 拍照后用 ZXing 解码连接。
- bridge `/api/ping` 返回 `clientPlatform`（识别 X-DSH-Client 或 User-Agent；目前 Harmony 发送 `X-DSH-Client: harmony`）。
- bridge `/pair` 是仅本机可访问的二维码配对页；启动器会自动打开 `http://127.0.0.1:8770/pair`。
- 二维码包含访问令牌与可用服务器地址；不要截图外传。

## 安全状态

已处理：

- 公开仓库/公开包已删除 `android/debug.keystore`，发布 APK 使用新的独立签名私钥；私钥不在仓库中，由维护者单独备份。
- 启动器不再自动把访问令牌写入剪贴板。
- 客户端发送消息时带 `requestId`，bridge 透传给 DSH `session/prompt`；网络重试复用同一 ID，降低重复执行任务的概率。
- 仍不要把 `bridge-token.txt`、`tunnel_url.txt`、`file_roots.json`、`cloudflared.exe`、聊天记录或签名私钥提交到仓库。

仍存在的已知限制：

- 局域网仍是明文 HTTP；访问令牌拥有会话、文件、终端、电源全部权限，没有设备级/权限级隔离。
- 令牌仍会出现在 `/api/apk?t=` 下载链接和配对页中。
- DSH 内部 RPC 版本依赖；目前验证版本为旧 DSH `0.2.2-rc.5` 与 DSH NEXT `2.0.28-next`。
- Cloudflare Quick Tunnel 不保证 SSE/长连接；Android 在 SSE 不可用时每 1.5 秒轮询历史，最长约 1 小时。长期公网使用建议换稳定隧道。
- 投屏是 JPEG 轮询，适合查看和简单操作，不适合高帧率远控。
- Linux 没有独立客户端；DevEco Studio 没有官方 Linux 图形版。

## 验证情况

已验证：

- bridge 启动与 `/api/ping`、`/api/pair` 访问；
- `/pair` 二维码内容用 ZXing 解码成功；
- `/api/shell/open|write|read|close` 实际执行过；
- Android APK 构建成功，`aapt` 校验版本为 `0.3.83 / versionCode 95`，发布证书校验成功；
- Harmony 源码做了静态检查和独立审查，未发现确定编译阻断。

未验证：

- HarmonyOS HAP 构建与真机联调（本机没有 DevEco Studio/HarmonyOS SDK）；
- Android 真机长期运行和实际恢复测试；
- 重复 `requestId` 在 DSH 侧是否真正幂等（当前仅完成客户端/bridge 透传改造）；
- 完整安全审计。

## 构建

### Android

```powershell
cd android
.\build.ps1
```

需要 JDK 17+、Android SDK build-tools。`build.ps1` 默认生成本机调试签名 APK；公开发布 APK 使用独立签名。维护者应使用仓库外的发布密钥重新签名：

```powershell
powershell -ExecutionPolicy Bypass -File .\sign-apk.ps1
```

发布密钥、密码、备份位置只保存在维护者本机，不在仓库中。

### HarmonyOS

1. 安装 DevEco Studio 26.0.1 Release（Windows 64-bit）。
2. 打开 `harmony/`。
3. 登录华为账号，配置签名（包名 `com.dsh.remote.harmony`）。
4. 若提示升级 hvigor/oh-package/modelVersion，允许升级。
5. Build Hap 或 Run 到真机。

工程没有 `hvigorw`，不要直接执行 `hvigorw assembleHap`。

## 下次开工建议

1. 先做真机验证：Android 0.3.83（0.3.74 及更早版本需先卸载；0.3.75 可直接更新）；验证扫码连接、发送、SSE/轮询、投屏、终端。
2. 用 DevEco Studio 编译 Harmony HAP 并真机测试。
3. 若继续做安全加固：优先 TLS/反代、一次性配对码、按权限拆分令牌、服务端请求幂等缓存。
4. 若继续加功能：Harmony 语音/系统分享；DSH 版本兼容检测；更稳定的隧道方案。
5. 发版前同步更新 versionCode/versionName、`VERSION.txt`、README、Harmony 配置、APK 和压缩包。


- 0.3.83 补充：更换 Android/Harmony 应用图标（蓝紫渐变 + 白色对话气泡 + DSH 字样）；桌面发布包修复多副本 bridge 令牌不一致与 DSH NEXT 兼容。



- 0.3.83 补充：Android 设置页新增应用图标选择（7 种配色，通过 activity-alias 切换）；Harmony 在 media 目录提供 app_icon_颜色.png 变体；bridge 电源操作改为自包含（关显示器用 Win32 广播，休眠用 shutdown /h），不再依赖用户桌面上的 lnk/bat。



- 0.3.83 补充：Android 新增 NFC 一贴连接（读取 NDEF 配对标签或把当前连接写入可写标签）；清单增加 NFC 权限与 uses-feature。









