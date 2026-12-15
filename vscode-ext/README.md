# DSH Remote（VS Code 插件）

把 VS Code 变成 DeepSeek Harness 的最高权限调度窗口。全部走本机 bridge（8770），
和安卓 App 用的是同一个服务、同一个会话。

## 安装（本机手工装，无需市场）

    powershell -NoProfile -ExecutionPolicy Bypass -File .\vscode-ext\install.ps1

装完重启 VS Code（或 Reload Window）。令牌默认从
`%USERPROFILE%\dsh-remote\bridge\bridge-token.txt` 读取；如果把本软件解压到别处，
可以在设置里填 `dshRemote.token`，或设置环境变量 `DSH_REMOTE_TOKEN_FILE` 指向 `bridge\bridge-token.txt`。

## 配置（设置里搜 dshRemote）

- `dshRemote.baseUrl`  默认 `http://127.0.0.1:8770`
- `dshRemote.token`    留空时自动读 bridge-token.txt；也可手动填
- `dshRemote.pollMs`   聊天面板刷新间隔，默认 1500
- `dshRemote.fileRoot` 文件浏览根目录，留空用用户主目录

## 命令（Ctrl+Shift+P 输入 DSH）

| 命令 | 作用 |
| --- | --- |
| DSH: 会话列表 | 列出电脑上真实的 DSH 会话（含置顶/归档标记），选中打开聊天面板 |
| DSH: 打开聊天面板 | 重开当前会话面板 |
| DSH: 发送消息到当前会话 | 输入框发消息（走 session/prompt） |
| DSH: 新建会话 | session/create，可指定 cwd |
| DSH: 打断当前回合 | session/cancel |
| DSH: 切换模型 / 推理强度 | session/modelCatalog + session/selectModel |
| DSH: 切换权限 | /api/dsh/permission（read-only / workspace-write / danger-full-access） |
| DSH: 切换会话模式 | agent preset（standard/ptc/minimal/cordis；首轮后需新建会话） |
| DSH: 会话操作 | 重命名 / 置顶 / 归档 |
| DSH: 搜索会话 | session 标题与工作目录搜索 |
| DSH: 查看 bridge / DSH 状态 | /api/status |
| DSH: 打开控制台 | 持久交互 shell：cmd / PowerShell / Git Bash |
| DSH: 在电脑上执行命令 | /api/exec，输出进 DSH Remote 输出面板 |
| DSH: 查看电脑屏幕 | /api/screen.jpg，存临时文件并打开 |
| DSH: 浏览电脑文件 | 列目录 / 打开电脑上的文本文件 |
| DSH: 把当前文件发送到会话 | 以 file 附件上传并发送 |

## 聊天面板

- 发送 / 打断 / 刷新 / 模型 / 权限 / 模式 按钮
- 自动刷新期间保留正在输入的文字；消息内容没变时不重绘页面
- `[表情: 描述]` 通过 bridge 的 `/api/dsh/meme/image?desc=...` 渲染成图片
  （失败时退回描述文字）
- 助手消息里的工具调用、思考过程会折叠显示

## 控制台面板

顶部选 cmd / PowerShell / Git Bash，点「重启 shell」切换；输入命令回车执行，
输出实时刷新，可清屏。关闭面板时会结束这个持久 shell。
