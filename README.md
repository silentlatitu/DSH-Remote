# DSH Remote（Windows + Android + harmony）

一个不依赖 DSH 官方手机端插件的远程客户端：电脑上运行一个 Python bridge，安卓 App 通过局域网或 Cloudflare 隧道连接电脑上的 **DeepSeek Harness（DSH）桌面版**，和电脑共用同一个 DSH 会话。

- 当前版本：**0.3.83**（Android versionCode 95）
- 下载：GitHub Releases（推荐）：`https://github.com/silentlatitu/DSH-Remote/releases`
- 电脑端：Windows 10/11 x64
- 手机端：Android 7.0+
- 已在 DSH 桌面版 `0.2.2-rc.5` 和 DSH NEXT `2.0.28-next` 上测试。
- 开发交接与已知限制：见 [HANDOFF.md](HANDOFF.md)。

## 一、压缩包里的东西

```
README.md                     本说明
HANDOFF.md                    交接文档与已知限制
Start.bat                     一键启动（推荐）
Stop.bat                      停止 bridge / cloudflared
Start-DSH-Remote.ps1          环境检查 + 下载缺失组件 + 启动
Stop-DSH-Remote.ps1           停止脚本
DSHRemote-debug.apk           安卓安装包（方便直接发送）
bridge/                       电脑端 bridge（bridge.py / dshapi.py / dshstream.py / stt.ps1）
                              含 dshnative.exe（电脑端截屏 C++ 助手，由 cpp/pc 编译）
android/                      安卓源码 + build.ps1 + APK（发布 APK 使用独立签名，私钥不在仓库）
cpp/                          C++ 源码（电脑端 + 手机端对照，见 cpp/README.md）
vscode-ext/                   可选 VS Code 插件源码
harmony/                      纯血鸿蒙 HarmonyOS NEXT（ArkTS）手机端源码（见 harmony/README.md）
```

> 压缩包里**不包含**任何人的访问令牌、Cloudflare 隧道地址、聊天记录、DSH 账号凭据或个人文件。第一次启动时会自动生成新的访问令牌。

## 二、自动环境检查与安装

双击 **Start.bat**。脚本会依次检查：

1. **Python 3.10+**（必需）
   - 没有时询问是否自动下载安装 Python 3.13.11；同意后从 python.org 下载并静默安装到当前用户。
2. **DeepSeek Harness 桌面程序**（必需）
   - 先自动查找常见安装目录、运行中进程和卸载注册表。
   - 没有时询问是否从官方地址 `download.deepseek.com` 下载 Windows 安装包；下载后启动安装向导，安装完成后再继续。
   - DSH 首次使用需要登录自己的账号；本软件不包含、也不代替 DSH 账号。
3. **cloudflared**（可选）
   - 外网远程访问用；没有时询问是否从 Cloudflare 官方 GitHub 下载到 `bridge\cloudflared.exe`。
   - 拒绝下载则只启用局域网，不做公网隧道。
4. **Android APK**
   - APK 已随包附带，**运行不需要 Android SDK/JDK**。
   - 如果电脑检测到 `adb` 且连着安卓设备，会询问是否直接安装 APK。
5. 启动 DSH（如果没在运行）和 bridge，生成/读取访问令牌，等待隧道地址，打印手机连接信息，并自动打开本机扫码配对页 `http://127.0.0.1:8770/pair`。

不想启动、只想查看当前环境状态：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-DSH-Remote.ps1 -CheckOnly
```

只要局域网、不想装 cloudflared：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Start-DSH-Remote.ps1 -LanOnly
```

（`Start.bat` 后面的参数会原样传给脚本，所以 `Start.bat -LanOnly` 也可以。）

手动启动 bridge（不经过启动器）：

```powershell
cd bridge
python bridge.py
```

## 三、手机连接步骤

1. 把 `android\DSHRemote-debug.apk` 传到手机并安装；首次安装需允许「安装未知来源应用」。
2. 启动器窗口会显示：
   - **访问令牌**
   - **局域网地址**（如 `http://192.168.1.100:8770`）
   - **远程地址**（启用 cloudflared 时显示 `https://xxx.trycloudflare.com`）
   - 手机浏览器下载 APK 的地址（局域网和远程各一条）
3. 手机上也可以直接打开启动器打印的 `/api/apk?t=令牌` 地址下载 APK。
4. 打开 App → 连接设置：
   - 推荐：点「扫码连接（拍电脑屏幕上的二维码）」，拍摄电脑上自动打开的 `http://127.0.0.1:8770/pair` 页面二维码，自动填入地址和令牌；
   - 也可以手动填：服务器地址填上面的局域网地址或远程地址，访问令牌填启动器显示的令牌；
   - 先「测试连接」，成功后保存。
5. 连接后打开/新建 DSH 会话即可。会话、模型、权限都来自电脑端的 DSH，手机只是一个远程窗口。

> 局域网地址要求手机和电脑在同一 Wi-Fi/局域网；电脑防火墙首次可能弹窗，请允许 Python 的专用网络访问。  
> 远程地址是 Cloudflare Quick Tunnel，重启或过期后会变；每次启动以启动器显示的为准。

## 四、主要功能

- 会话列表、搜索、置顶/归档；抽屉里分组可折叠；会话转发为 txt（过大自动 zip）。
- 与 DSH 共享会话、模型、权限；多会话并发；排队/插话发送；等待中的消息有状态显示。
- 消息 Markdown 排版、链接/本地文件路径点击、生成文件列表、长按复制/引用、分享整个会话。
- 思考过程流式显示/多种折叠模式/耗时；运行工具时实时显示「正在运行指令：pwsh · 描述」。
- 电脑文件浏览、文本/图片查看；按扩展名配置打开方式（内置/系统/指定 App）。
- 投屏（多显示器、最高 12x、PNG 清晰模式、虚拟鼠标/虚拟键盘）。
- 控制台（cmd/PowerShell/Bash，持久 shell，可回看输出）。
- 远程开机（WOL）、关机/重启/锁屏/关闭显示器/休眠（后两者依赖电脑端相应脚本或回退方案）。
- 会话统计（上下文占用、缓存命中率、耗时、生成速度、模型），轨迹（紧凑台账、等待中消息）、生成文件列表。
- 语音输入：优先手机系统语音识别；手机没有识别服务时，回退到电脑端 Windows 中文语音识别。
- 设置里的 DeepSeek 免费版跳转（先 APP，没装则网页；也可单独选 APP版/网页版）。

## 五、安全与隐私（重要）

- 访问令牌保存在 `bridge\bridge-token.txt`，由 bridge 首次启动自动生成。**不要把令牌发给不信任的人**，不要把这个文件重新打包外传。
- 开启 Cloudflare 隧道时，bridge 端口通过公网地址可达；令牌就是访问凭证。不用远程访问时，删除/不下载 `cloudflared.exe`，或设置环境变量 `DSH_REMOTE_TUNNEL=0` 后重启 bridge，即只保留局域网。
- bridge 提供命令执行、文件访问、投屏、鼠标键盘、关机/休眠等能力，仅在自己控制的电脑上使用，不要在公共/共享电脑上长期运行。
- 本软件不包含 DSH 的对话/账号数据；这些数据在每台电脑的 DSH 本地数据里，由 DSH 自己管理。
- 本包不包含 `dsh-whale-widget` / `dshpet-dshwe` 等 DSH 插件及其素材；Android App 已移除小鲸鱼挂件功能。
- `Stop.bat` 会结束 bridge 和 cloudflared，不会关闭 DSH 本身。
- 从 0.3.75 起，公开 APK 使用独立发布签名，仓库不再包含 `debug.keystore`；0.3.74 及更早版本使用调试签名，安装 0.3.75 前需要先卸载旧版（签名变更，无法直接覆盖升级）。
- 多份 bridge 副本（桌面发布包/项目目录/packaging）共用 `%LOCALAPPDATA%\DSH-Remote\bridge-token.txt` 里的同一个令牌，避免误判“bridge 未启动”。
- 启动器不再自动把访问令牌写入剪贴板；请用扫码配对页或手动复制。
- 手机发送消息会带 `requestId`，bridge 原样传给 DSH 的 `session/prompt`，避免网络超时重试时生成不同请求 ID 导致重复执行任务。
- 局域网 HTTP 仍是明文传输，访问令牌拥有会话、文件、终端和电源等全部权限；在不可信网络请优先使用 HTTPS 隧道，并不要把二维码/令牌发给他人。

## 五之二、已知限制

- Cloudflare Quick Tunnel 不保证 SSE/长连接可用性；SSE 不可用时 Android 会每 1.5 秒轮询历史记录作为兜底，最长约 1 小时，期间仍可继续查看任务进展。
- bridge 依赖 DSH 桌面版的内部 RPC 接口；目前验证版本为旧 DSH 0.2.2-rc.5 与 DSH NEXT 2.0.28-next，DSH 大版本升级后可能需要对 `bridge\dshapi.py` 做兼容适配。
- 局域网连接仍是明文 HTTP；访问令牌拥有会话、文件、终端和电脑控制全部权限，仅建议在可信局域网使用。远程访问请用 HTTPS 隧道，且不要把令牌/二维码发给不信任的人。
- 投屏采用 JPEG 轮询，适合查看 AI 工作进度和简单操作，不适合高帧率远控。
- 远程开机、部分电源操作依赖 Windows 端的脚本和权限配置；Linux 暂没有独立客户端。

## 六、常见问题

**启动器说找不到 DSH**  
安装官方 DSH 桌面版并登录；如果装在非标准位置，安装后设置环境变量 `DSH_EXE` 为 `DeepSeek Harness.exe` 的完整路径。

**Python 自动安装失败**  
手动安装 Python 3.10+（建议 3.13），安装时勾选 Add Python to PATH，然后重新运行 `Start.bat`。

**手机建的会话在电脑 DSH 侧栏显示“未分组”**  
新版本已修复：手机新建会话时会解析对应目录的 DSH 工作区（Workspace），按 workspaceId 创建，电脑端会和同一工作区的会话放在一起。此前已经创建好的“未分组”会话不会被自动迁移，可在电脑 DSH 侧栏手动移到工作区，或从手机重新新建会话。

**手机连不上局域网地址**  
确认手机和电脑同一网络、Windows 防火墙允许 Python 访问专用网络、bridge 窗口/进程仍在运行；也可用启动器显示的远程地址。

**远程地址打不开 / 没有远程地址**  
确认 `bridge\cloudflared.exe` 存在且电脑能访问 Cloudflare；Quick Tunnel 偶尔限流，重试启动即可。没有云隧道时局域网仍可用。

**语音没有反应**  
手机有系统语音识别服务时用手机本地识别；没有时走电脑 Windows 中文语音识别。Windows 需要安装中文语音识别器（语言包/语音识别组件）；如果电脑也没有，可先在手机输入法里用键盘语音。

**如何停止**  
双击 `Stop.bat`。

**如何重新编译安卓 APK**  
需要 JDK 17+ 和 Android SDK（build-tools、platforms/android-36 或兼容版本）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\android\build.ps1
```

`build.ps1` 会从 `ANDROID_HOME` / `ANDROID_SDK_ROOT` 或常见安装目录查找 SDK；输出 `android\DSHRemote-debug.apk`。只运行本软件不需要这些。

**关于模型**  
本软件本身不带大模型；会话使用 DSH 当前配置的模型（DeepSeek 账号/官方 API、Ollama 等）。如果要用本机 Ollama，先在电脑的 DSH 里配置好 Ollama provider 并启动 Ollama。本地小模型的速度/准确率取决于显卡和模型；这不属于 bridge 的功能。

## 七、版本与兼容性

- Android APK 版本：0.3.83（versionCode 95），最低 Android 7.0（API 24）。
- bridge 面向 Windows 10/11，使用 Python 标准库；语音识别依赖 Windows System.Speech 和中文识别器。
- bridge 通过本机 DSH 的 HTTP/WebSocket RPC 通信，DSH 重启后端口变化会自动探测。DSH 大版本升级后接口若变化，需要更新 `bridge\dshapi.py`。
- 首次使用建议先在电脑上打开 DSH 登录并确认能正常对话，再用手机连接。

## 八、C++ 源码与原生截屏

- 电脑端：`cpp/pc/screencapture.cpp` 是实际使用的 C++ 截屏/枚举显示器助手，编译产物为 `bridge\dshnative.exe`。bridge 调用它生成 JPEG/PNG；如果该 exe 不存在，会自动回退到原来的 PowerShell 实现。重新编译：`powershell -NoProfile -ExecutionPolicy Bypass -File .\cpp\pc\build.ps1`。
- 手机端：`cpp/android/screen_view.cpp` 是手机端投屏查看（取帧策略、解码、缩放/平移）的 C++ 对照源码，便于阅读；手机端实际执行文件仍是 `android\DSHRemote-debug.apk`（Java，0.3.83）。`cpp/README.md` 有详细说明。

## 九、HarmonyOS NEXT 手机端

`harmony/` 是纯血鸿蒙 HarmonyOS NEXT 的 ArkTS/ArkUI 客户端，复用同一个 Windows bridge，不使用 Android APK。

- 目前是**第一版核心功能**：连接设置、会话列表/搜索、打开会话、历史消息、发送/新建会话、相册图片/文件附件、SSE 实时思考/文本/工具状态、停止生成、会话统计/生成文件/会话轨迹、模型/权限切换、重命名/置顶/归档、会话 Markdown 复制、长按消息复制、电脑投屏、虚拟鼠标/键盘、电脑文件浏览、电脑终端、电脑电源（锁定/显示器/休眠/关机/重启/WOL）、插件管理。
- 扫码连接：启动器会打开本机 `http://127.0.0.1:8770/pair` 二维码页；手机 App 设置页点“扫码连接”即可自动填入地址/令牌。该页面仅允许本机 localhost 访问，二维码包含令牌，请勿外传。
- NFC 一贴连接：Android 连接设置页可“读取标签并连接”，也可以把当前连接信息写入可写的 NFC 标签，之后一贴即连。
- 暂未移植：语音、会话系统分享/引用、娱乐/设置页等；详见 `harmony/README.md`。
- 纯血 HarmonyOS NEXT（不兼容 Android APK）才用本工程；**混血鸿蒙（HarmonyOS 2/3/4）直接安装 Android APK**。
- 源码已提供，但当前构建机没有 DevEco Studio / HarmonyOS SDK，因此**没有产出 HAP**。请在 DevEco Studio 5.0+ 打开 `harmony/`，配置 API 12+ 与签名后 Run/Build Hap。
- 本工程不包含鲸鱼插件/素材，也不包含 `freelane.py`。

### 同一个 Windows 程序，平台区分由客户端包决定

- Windows 端始终只有**这一份 bridge 程序**，不按手机平台拆成多个 Windows 程序；Android、HarmonyOS NEXT 及后续平台共用同一套 HTTP/SSE 接口。
- 平台区分在客户端侧完成：Android 安装 `DSHRemote-debug.apk`，纯血 HarmonyOS NEXT 使用 `harmony/` 构建 HAP；Linux 手机目前没有独立客户端包，但 bridge 协议本身不依赖 Windows。
- 同一个 bridge 的 `/api/ping` 会返回 `clientPlatform`：优先读取 `X-DSH-Client`，否则看 `User-Agent`。Harmony 客户端请求已带 `X-DSH-Client: harmony`；Android APK 默认 UA 中的 `Dalvik/Android` 会识别为 `android`；Linux 客户端可带 `X-DSH-Client: linux` 或让 UA 含 `Linux`。该字段只用于识别/诊断，不改变原有接口行为；更新后需重启 bridge 生效。

## 十、License 与声明

- 本项目自有代码采用 **MIT License**，详见 [LICENSE](LICENSE)。
- 第三方组件：`cpp/android/third_party/stb/stb_image.h`、`stb_image_write.h` 为 STB 公共领域/MIT 许可，详见各自文件头；`THIRD-PARTY-NOTICES.md` 汇总说明。
- 本项目**不包含** DeepSeek Harness 桌面程序本体、DSH 账号数据、`dsh-whale-widget` / `dshpet-dshwe` 等第三方插件及其美术/音效素材。Android App 已移除小鲸鱼挂件功能。
- 公开仓库版**不包含** `freelane.py`（OpenCode 免费通道代理）；如需接入其他模型，请在 DSH 中自行配置。
- 本项目与 DeepSeek / DeepSeek Harness 官方无隶属或背书关系；“DeepSeek”“DeepSeek Harness”归其权利人所有。使用本软件产生的账号、服务条款与合规责任由使用者自行承担。
- 本软件提供远程命令、文件访问、投屏等能力，请仅用于自己控制的设备，并妥善保管访问令牌。






