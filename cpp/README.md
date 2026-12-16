# C++ 源码（电脑端 + 手机端）

两边是同一件事的两半：电脑端把屏幕**采集/编码**成 JPEG/PNG，手机端把帧**解码并缩放/平移显示**。
实际执行文件分别是：

| 端 | 实际执行文件 | C++ 源码 | 说明 |
| --- | --- | --- | --- |
| 电脑 | `bridge\dshnative.exe` | `cpp\pc\screencapture.cpp` | 真实参与运行，bridge 优先调用它截屏/枚举显示器 |
| 手机 | `android\DSHRemote-debug.apk` | `cpp\android\screen_view.cpp` | 对照参考实现，便于阅读；APK 本身仍是 Java（0.3.83） |

## 电脑端 `pc/`

- 对应 Java/PowerShell 旧实现的 `bridge.py` 中的 `screenshot()` / `list_screens()`。
- 用 GDI `BitBlt` 截屏、GDI+ 做高质量缩放和 JPEG(质量 95)/PNG 编码；`screens` 子命令输出与旧 PowerShell 相同格式的 JSON。
- 重新编译（需要 MinGW-w64 g++）：

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\cpp\pc\build.ps1
  ```

  产物是 `bridge\dshnative.exe`；如果删掉这个 exe，bridge 会自动回退到原来的 PowerShell 实现。

## 手机端 `android/`

`screen_view.cpp` 把 `MainActivity.java` 里的投屏链路按同样规则写成 C++，方便对照：

- 取帧策略：`monitor=-1` 用 7680 宽，单屏用 3840 宽，单屏且 `zoom > 2.05` 时请求 PNG，否则 JPEG（同 `startScreen()`）。
- 缩放/平移：`ZoomImageView` 的 FIT_CENTER 基准、1~12 倍缩放、双击 1×/2.5×、拖动速度 `sqrt(zoom)`、平移边界、放大后整数像素对齐与最近邻采样。
- 解码：用 `third_party/stb` 的 `stb_image` 读 JPEG/PNG（仅为了让这份 C++ 源码能独立编译运行；手机实际解码走 Android 的 `BitmapFactory`）。
- 这不是 APK 的一部分，也没有接入 JNI；手机端执行文件仍为 `android\DSHRemote-debug.apk`，界面和功能不变。

在电脑上编译并跑一个演示（可选）：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\cpp\android\build.ps1
.\cpp\android\screen_view_demo.exe frame.jpg 1080 2400 view.png 2.5
```

`frame.jpg` 可以是从 `/api/screen.jpg` 保存的一帧；demo 会按手机端的缩放/平移规则算出显示结果并写到 `view.png`。






