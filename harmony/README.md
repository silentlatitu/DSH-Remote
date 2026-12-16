# DSH Remote — HarmonyOS NEXT 客户端

纯血鸿蒙（HarmonyOS NEXT）手机端客户端，使用 **ArkTS + ArkUI Stage 模型**，不依赖 Android APK / AndroidX / Java。电脑端仍然是原来的 Windows `bridge`（不改动现有 Windows/Android 端）。

- 目标平台：HarmonyOS NEXT（API 12 / 5.0.0 及以上）
- 包名：`com.dsh.remote.harmony`
- 版本：`0.3.83`（versionCode `300083`）
- 自定义图标：`AppScope/resources/base/media/` 与 `entry/src/main/resources/base/media/` 已内置 `app_icon_<颜色>.png` 变体；鸿蒙不支持运行时切换桌面图标，构建前把选中的文件改名为 `app_icon.png` / `icon.png` 即可
- 最低 SDK：`compatibleSdkVersion: "5.0.0(12)"`
- 当前交付：完整源码工程；**本机没有 DevEco Studio / HarmonyOS SDK，未在本机编译出 HAP**。

## 功能（第一版）

已实现：

- 连接设置：服务器地址、访问令牌，测试连接并保存到本机 Preferences
- 会话列表：拉取 DSH 会话、运行中/归档标记、模型/权限显示、按标题或 cwd 本地搜索
- 打开会话：加载最近 40 条历史消息，显示用户/助手消息与思考内容
- 新建会话：首条消息自动在 bridge 创建会话（bridge 已按 Workspace 归属）
- 发送消息：走 `POST /api/dsh/send`；支持从相册选择最多 9 张图片随消息发送（base64，不做压缩）
- 图片选择：使用系统 `PhotoViewPicker`，不需要媒体权限；图片直接读取原始字节
- 文件附件：使用系统 `DocumentViewPicker` 选一个文件，以 base64 `files` 随消息发送
- 实时流：走 `GET /api/dsh/stream?sid=` SSE，解析：
  - `reasoning` / `delta` 增量
  - `stream` 开始/结束
  - `turn/start`、`turn/end`、`tool/call`、`tool/result`
- 停止生成：`POST /api/dsh/cancel`
- 会话信息页：模型/轮次/耗时/缓存命中率/上下文/Token 统计、生成文件列表
- 会话操作：重命名、置顶/取消置顶、归档/取消归档、复制会话 Markdown
- 电脑电源：锁定、关闭显示器、休眠、关机、重启（操作前确认）、远程开机（WOL，输入 MAC）
- 消息复制：长按消息气泡复制文本
- 插件管理：列出插件包名称/版本/说明/启用状态，可切换可移除插件并刷新
- 电脑投屏：显示器列表、切换显示器、每 2 秒刷新查看
- 虚拟鼠标：点击画面按显示器缩放/坐标映射发送左键点击，另有右键按钮
- 虚拟键盘：发送文本到电脑焦点窗口，支持 Enter/退格/Tab/Esc
- 电脑文件浏览：以当前会话工作目录为根，查看目录、文本文件和图片
- 电脑终端：CMD/PowerShell/Bash 选择、命令输入、实时输出、Ctrl+C、清屏
- 会话轨迹页：按轮次展示助手正文/思考、工具调用名/参数/结果
- 模型与权限：读取 context，切换 provider/model/推理强度，切换只读/工作区可写/完全访问权限
- 扫码连接：设置页扫描电脑 `/pair` 页面二维码，自动尝试二维码中的局域网/远程地址
- 连接状态、错误提示、自动滚动；请求带 `X-DSH-Client: harmony`，首页显示 bridge 识别出的 `clientPlatform`

暂未移植（后续补）：

- 语音输入、STT、拍照附件
- 会话系统分享/引用
- 娱乐/设置页
- 小鲸鱼挂件（此功能已在全项目按授权要求移除，鸿蒙端不包含）
- 主题/外观/字体设置、娱乐页、游戏、自定义快捷方式

## 开发/编译

前置：

1. 安装 **DevEco Studio 5.0 或更新版本**，安装 HarmonyOS SDK（API 12 或更高）。
2. 用华为账号完成签名配置（File → Project Structure → Signing Configs；可先用自动签名）。
3. 使用 HarmonyOS NEXT 真机或模拟器；**混血鸿蒙（HarmonyOS 2/3/4，兼容 Android）请直接安装 Android APK，不要用本工程**。

步骤：

1. DevEco Studio 打开本目录（`DSH-Remote/harmony`）。
2. 等待 ohpm 同步（本工程无第三方依赖）。
3. 连接开启开发者模式的 HarmonyOS NEXT 手机。
4. Run `entry`，或 Build → Build Hap(s)/APP(s) → Build Hap(s)。

构建产物一般位于：

```text
entry/build/default/outputs/default/entry-default-signed.hap
```

命令行：DevEco Studio 同步工程后，可在其 Terminal 里使用 `hvigorw`/IDE 自带构建工具执行 `assembleHap`；如果根目录没有 `hvigorw`，请让 DevEco Sync/生成 wrapper，或直接使用 IDE 的 Build 菜单。具体命令以你本机 DevEco 生成的工程为准。

本机没有 `hvigorw`、ohpm 和 HarmonyOS SDK，因此没有实际执行上述构建；如 DevEco 报 SDK/构建版本不匹配，请把工程根目录和 `entry` 的 `modelVersion`、`compatibleSdkVersion` 调到本机 DevEco 的 API 版本（例如 `5.0.0(12)` / 更高 API）。

## 连接电脑端

电脑端保持不变：

1. 启动 Windows 上的 DeepSeek Harness 和 `bridge/bridge.py`（或 `Start.bat`）。
2. 在手机 App 的设置里填：
   - 地址：`http://<电脑局域网IP>:8770` 或 cloudflared 的 `https://xxx.trycloudflare.com`
   - 令牌：电脑 `bridge/bridge-token.txt`
3. 点「连接并保存」。

网络说明：

- 需要 `ohos.permission.INTERNET`。
- 工程带 `resources/base/profile/network_config.json`，允许局域网 HTTP 明文；在部分 DevEco/SDK 版本上如果没有生效，请确认 `module.json5` 的 `metadata` 名称或 `network_security_config` 引用方式与该 SDK 文档一致。
- 远程隧道仍由电脑端 cloudflared 提供；鸿蒙端不直接创建隧道。
- 令牌只保存在本机 Preferences 中，请不要把已经配好的设备或令牌分享给他人。

## 目录

```text
harmony/
├─ AppScope/
│  ├─ app.json5
│  └─ resources/base/{element/media}
├─ build-profile.json5
├─ hvigorfile.ts
├─ oh-package.json5
├─ hvigor/hvigor-config.json5
└─ entry/
   ├─ build-profile.json5
   ├─ hvigorfile.ts
   ├─ oh-package.json5
   └─ src/main/
      ├─ module.json5
      ├─ ets/entryability/EntryAbility.ets
      ├─ ets/common/Models.ets
      ├─ ets/common/ApiClient.ets
      ├─ ets/pages/Index.ets
      └─ resources/base/{element/media/profile}
```

## 接口映射

| HarmonyOS 功能 | Windows bridge 接口 |
|---|---|
| 测试连接 | `GET /api/ping` |
| 会话列表 | `GET /api/dsh/sessions?limit=100` |
| 历史消息 | `GET /api/dsh/history?sid=&limit=40` |
| 发送/新会话 | `POST /api/dsh/send` |
| 停止 | `POST /api/dsh/cancel` |
| 实时流 | `GET /api/dsh/stream?sid=`（SSE） |
| 运行状态 | `GET /api/dsh/state?sid=` |
| 会话统计 | `GET /api/dsh/stats?sid=` |
| 会话轨迹 | `GET /api/dsh/trajectory?sid=` |
| 模型/权限上下文 | `GET /api/dsh/context?sid=` |
| 切换模型/权限 | `POST /api/dsh/model|permission` |
| 生成文件 | `GET /api/dsh/generated?sid=` |
| 会话导出 | `GET /api/dsh/export?sid=` |
| 电脑电源 | `POST /api/power` |
| 远程开机 WOL | `POST /api/wol` |
| 插件管理 | `GET /api/dsh/plugins`、`POST /api/dsh/plugin` |
| 重命名/置顶/归档 | `POST /api/dsh/rename|pin|archive` |
| 显示器列表 | `GET /api/screens` |
| 电脑投屏 | `GET /api/screen.jpg?monitor=&w=1600&t=<token>` |
| 虚拟鼠标 | `POST /api/mouse` |
| 虚拟键盘 | `POST /api/keyboard` |
| 文件列表/读取 | `GET /api/files/list|read|raw` |
| 电脑终端 | `POST /api/shell/open|write|close`、`GET /api/shell/read` |

所有请求带 `X-Bridge-Token` 头。

## 许可

项目自有代码采用 MIT License，见仓库根目录 `LICENSE`。本工程不包含 DeepSeek Harness 本体、Android APK、第三方鲸鱼插件及其素材，也不包含 `freelane.py`。






