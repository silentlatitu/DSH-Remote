# DSH Remote handoff

Version: 1.2.4 (Android versionCode 124, HarmonyOS 300114).

## Layout
- `bridge/`: Python HTTP service, DSH RPC implementation, and Kimi Web backend (`kimibackend.py`).
- `android/`: Java 17 native app, SDK-independent PowerShell build, ZXing core.
- `harmony/`: HarmonyOS API 12 ArkTS source project and unsigned HAP build output.
- `packaging/`: launch, stop, and public ZIP scripts.
- `rust/`: dependency-free native capture and WebSocket module; `native/` contains the built executable.
- `tests/`: unit and real-loopback HTTP integration tests, plus optional live DSH/Kimi smoke scripts.
- `docs/`: OpenAPI, decisions, and troubleshooting.

## Runtime data
The token and persistent RPC cache live under `%LOCALAPPDATA%\DSH-Remote`. `DSH_DATA_DIR`, `DSH_CACHE_DIR`, and `DSH_LOG_FILE` override runtime data, cache, and log locations for isolated runs. `bridge/tunnel_url.txt` contains the temporary public tunnel. Signing material belongs in `dist/release-signing/` locally or CI secrets; it is never a source asset.

## Terminal
Windows terminal sessions default to ConPTY (a real interactive TTY, so `python` gets `isatty() == True`). If ConPTY cannot start, the session falls back to the legacy pipe backend and records `fallbackReason`. `DSH_TERMINAL_BACKEND=pipe` forces the old behavior; `DSH_TERMINAL_BACKEND=conpty` forces ConPTY and surfaces the error instead of falling back. `GET /api/terminal/shells` lists the shells the host can launch (`cmd` and `powershell`, plus `wsl`/`bash` when installed) for the Android shell picker; diagnostics exposes `capabilities.conpty` dynamically.

## Encrypted cold storage
The phone frees its own cache by encrypting files before upload: AES-256-GCM per file with a random 256-bit data key and 96-bit IV, the data key wrapped by an AES-256-GCM key that lives in the Android Keystore (alias `dsh_cold_wrap_v1`; wrapped DEK/IVs stay in the phone-only `coldIndex` preference). The bridge only stores ciphertext under `%LOCALAPPDATA%\DSH-Remote\cold` (or `DSH_DATA_DIR\cold`): `index.json` plus `blobs/<id>`; `POST /api/cold/put` takes JSON `{name,data(base64),size?}`, `multipart/form-data` (`name`/`size` + `data` part) or raw `application/octet-stream`; `GET /api/cold/list`, `GET /api/cold/get?id=` (raw ciphertext, Range supported, bumps `lastAccessed`), `POST /api/cold/delete {id}`. `DSH_COLD_MAX_FILE_MB` (default 200) and `DSH_COLD_QUOTA_MB` (default 8192) tune the limits. Android: 设置 → 数据 → 加密冷存储. Only the App's private cache dir is eligible; files untouched for 90 days are cold, and below 1 GB free the least-recently-used cache files are evicted until 1 GB is projected free. Clearing App data or uninstalling the App destroys the Keystore key, making the PC copies undecryptable by design. There is no server-side decrypt endpoint.

## Screen casting over UDP
The casting page now streams JPEG frames over LAN UDP instead of one HTTP request per frame; `GET /api/screen.jpg` stays as the fallback. The bridge (`bridge/screenudp.py`, default port 8772, `DSH_SCREEN_UDP_PORT`, `DSH_SCREEN_UDP=0` disables) accepts JSON subscriptions `{"type":"screen-sub","token":"<bridge token>","monitor":-1,"width":1920,"quality":92,"crop_x":...,"crop_y":...,"crop_w":...,"crop_h":...,"fps":60}`. Tokens go through the normal `SECURITY.authenticate` (read-only/invalid rejected) and sources must be on a physical LAN subnet (same `_lan_source_allowed` guard as discovery; never the tunnel). Subscribers must re-send the subscription as a heartbeat (Android does every 1.5 s); 5 s without one stops the stream. Each datagram has a 16-byte big-endian header — `DSHS` magic, frameId (u32), chunkIndex (u16), chunkCount (u16), frameLen (u32) — followed by ≤1200 bytes of JPEG; a lost chunk drops that frame, and the phone reassembles by frameId (`android/java/com/dsh/remote/ScreenUdp.java`). Android falls back to the HTTP loop when UDP has produced no complete frame for 1 s (also used before the first frame and on non-LAN/tunnel endpoints). Screen capture now composites the mouse cursor: the native `capture` command calls `GetCursorInfo`/`DrawIconEx` onto the source DC before scaling and JPEG encoding (default quality 92), and the PowerShell fallback (`quality != 92` or native missing) does the same via `Add-Type` P/Invoke. The default casting rate is 60 fps (`screenDelay = 17`); FeatureCenter still offers 15/30/60.

## Fun apps and preset names
设置 → 娱乐 no longer hard-codes six apps: its list is user-defined in SharedPreferences `funApps = [{"name":"...","package":"..."}]` (empty by default). Add via a dialog with name + package, or pick from installed launcher activities (auto-fills both); long-press an entry (or its 编辑 button) to launch/edit/delete. The 插件管理 entry is unchanged. `GET /api/dsh/presets` now enriches each preset with the Chinese `name`/`description` copied from DSH NEXT (`dshapi.AGENT_PRESET_INFO`: standard 标准模式, chat 聊天模式, ptc PTC 模式, minimal 极简模式, cordis 创造模式); unknown ids fall back to `name = id`. The Android preset picker shows the name (default marker) plus the description as a second line.

## Release sequence
Run tests, increment all version fields, build and verify the APK, update SHA-256 records, create the public ZIP, then verify local and uploaded digests. Publish a new patch release for rollback instead of mutating tags or deleting old releases. `harmony-release.yml` builds and uploads the unsigned HAP on a self-hosted runner labeled `dsh-harmony`; `harmony/build.ps1` automatically discovers the DevEco SDK and performs a clean build.

## Support matrix
Windows 10/11, Python 3.10+, DSH 0.2.2-rc.5 or DSH NEXT 2.0.28-next, Kimi Code CLI with `kimi web`, Android 7.0/API 24+, HarmonyOS API 12. Community support is provided without an SLA.
