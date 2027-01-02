# Changelog

All notable changes follow Keep a Changelog and Semantic Versioning.

## [Unreleased]

## [1.3.1] - 2027-01-02

### Added
- Android chat top bar now has a 模式 (Agent Preset) chip showing the session's current DSH mode (标准模式 / 聊天模式 / PTC 模式 / 极简模式 / 创造模式). It lists every preset with its description and switches via `POST /api/dsh/preset` while DSH reports the session as selectable; once DSH has locked the mode after the first turn it explains why and offers to create a new session with the chosen preset instead. `GET /api/dsh/context` now returns `agentPreset` (`current`, `selectable`, `supported`, `catalog`).

### Fixed
- DSH NEXT mode switching: `agentPresets/select` is agent-scoped and takes `agentId` + `agentPreset`. `dshapi.select_preset` previously sent `agent` and always failed with HTTP 400 `args fields do not match the descriptor`, so `/api/dsh/preset` could never switch modes. The modern `agentId` shape is used first, legacy shapes remain as descriptor-mismatch fallbacks, and real refusals (for example an already-started session) are surfaced unchanged.

## [1.3.0] - 2027-01-02

### Added
- Encrypted cold storage: Android 设置 → 数据 → 加密冷存储 encrypts App cache files (untouched for 90 days, or least-recently-used files when free space is below 1 GB) with AES-256-GCM on the phone. Each file gets a random 256-bit DEK and 96-bit IV; the DEK is wrapped by a non-exportable Android Keystore key. The bridge adds `/api/cold/put|list|get|delete` (opaque ciphertext + JSON index only; 200 MB per file and 8 GB quota by default, tunable via `DSH_COLD_MAX_FILE_MB` / `DSH_COLD_QUOTA_MB`), Range downloads and `lastAccessed` updates.
- Screen casting over LAN UDP: `bridge/screenudp.py` (UDP 8772, `DSH_SCREEN_UDP_PORT`, `DSH_SCREEN_UDP=0` disables) accepts JSON subscriptions carrying the bridge token, monitor, width, quality, crop and fps, and streams JPEG frames as `DSHS` datagrams with a 16-byte big-endian header (frame id, chunk index/count, frame length) and ≤1200-byte chunks. Tokens go through normal authentication (read-only/invalid rejected), sources must be on a physical LAN subnet, subscribers heartbeat every 1.5 s and a stream stops after 5 s without one. Android (`ScreenUdp.java`) reassembles frames and falls back to the HTTP `/api/screen.jpg` loop after 1 s without a complete UDP frame (also before the first frame, on tunnels or non-LAN endpoints).
- On-screen keyboard and simulated mouse for casting: the casting page gains 键盘 / 鼠标 switch buttons, a 107-key Windows keyboard paged into 字母 / 符号 / 功能 / 小键盘 with every key a ≥48 dp touch target and latching Ctrl/Shift/Alt/Win modifiers, and a gesture touchpad (one-finger move, tap = left click, two-finger tap = right click, two-finger vertical swipe = wheel at 30 dp per notch).
- Terminal shell picker: `GET /api/terminal/shells` lists the shells the host can launch (`cmd`, `powershell`, plus `wsl`/`bash` when installed); Android shows a picker for new terminal sessions and persists the choice in preferences.
- User-defined Fun apps: 设置 → 娱乐 is no longer hard-coded. The list lives in SharedPreferences `funApps` (`[{"name","package"}]`, empty by default), entries are added via a name+package dialog or picked from installed launcher activities, and long-press / 编辑 edits or deletes them.
- Chinese preset names: `GET /api/dsh/presets` enriches each DSH NEXT preset with the Chinese `name` and `description` (标准模式, 聊天模式, PTC 模式, 极简模式, 创造模式); unknown ids fall back to `name = id`. The Android preset picker shows the name (with the default marker) and the description on a second line.

### Changed
- Windows terminal sessions now default to ConPTY (a real interactive TTY, so `python` gets `isatty() == True`). `DSH_TERMINAL_BACKEND=pipe` restores the old pipe backend, `DSH_TERMINAL_BACKEND=conpty` forces ConPTY and surfaces the error instead of falling back; the fallback reason is recorded and diagnostics exposes `capabilities.conpty` dynamically.
- Screen casting is reworked for low latency: the default capture interval is now 17 ms (60 fps; FeatureCenter still offers 15/30/60 fps) instead of the previous 250 ms, captured frames composite the mouse cursor (`GetCursorInfo`/`DrawIconEx`, PowerShell fallback does the same via P/Invoke), and frames normally travel over UDP instead of one HTTP request per frame while `GET /api/screen.jpg` remains the fallback.
- Screen casting no longer starts `dsh-remote-native.exe capture` for every frame. A persistent `capture-loop` child keeps its GDI/GDI+ objects and JPEG memory stream alive and streams `u32 LE length + JPEG` records; on Windows 8+ it captures with DXGI Desktop Duplication (staging texture → top-down DIB section, cursor composited on the scaled target) and reuses the cached JPEG when the desktop pixels (SSE4.2 CRC32 compare) and cursor did not change. The bridge (`bridge/screenudp.py`) starts one loop per distinct monitor/width/quality/crop request, shares its latest frame between subscribers, sends fps changes on stdin and falls back to the one-shot `capture` callback (GDI `BitBlt`) when the loop is unavailable.

### Fixed
- ConPTY: child stdin/stdout/stderr handles are correct when the bridge itself runs with redirected std handles, the HPCON value is passed through the process attribute, output is drained to EOF on close, and start-up failures report why ConPTY fell back to the pipe backend.
- Screen casting: a capture loop that exits before its first frame now falls back to one-shot capture and is retried after a short backoff instead of disabling the native stream permanently.

## [1.2.4] - 2026-12-30

### Security
- File APIs (`files/raw`, `files/stat`, `fs/dirs`, transfer downloads) enforce a server-side `DSH_FILE_ROOTS` allowlist that is **default-deny**: when the variable is unset every raw-file route returns 403. `root` is optional and only narrows a requested path. Credential locations (`.ssh`, `.dsh`, `.aws`, `.kube`, `.netrc`, `.git-credentials`, `.npmrc`, `AppData`, ...) are always refused, even inside an allowed root.
- `/m` static responses send `Content-Security-Policy` (same-origin scripts/styles/connections, `frame-ancestors 'none'`, `base-uri 'none'`, `form-action 'self'`), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and `Cache-Control: no-store`, emitted once by `Handler.send_web()`.
- Android phone control polling is now opt-in (`phoneControl`, default false) with a Settings toggle; an empty `serverToken` keeps the poller idle instead of requesting `127.0.0.1:8770` every 1.2 s.
- Phone control queue: pending/dispatched commands expire after 120 s and a dispatched command is redelivered after a 15 s lease; the verification-code cooldown check-and-reserve is atomic.
- Rust native module: `read_frame` rejects a new data frame while a fragmented message is open and requires control frames to have FIN=1 and payload <= 125 bytes.
- `requestId` is validated against `[0-9A-Za-z_-]{1,100}` — no path traversal via upload filenames.
- Rust native module: WebSocket handshake no longer drops frames that arrive in the same read as the HTTP response; reassembled messages capped at 16 MiB.
- Android: sampled image decoding (inSampleSize), content streams closed, files > 12MB rejected before reading into memory, ANSI terminal rendering, install-receiver cleanup, toast null-safety.

### Fixed
- Web client: SSE/history race fixed with chat/stream generations and a stream data sequence. A late history response can no longer clear live `streamText`/`streamReason`/`streamTools`; refresh/foreground clear first and start a new generation, and SSE reconnect backfills history.
- HarmonyOS `scanPair` prefers the `https://` server in the QR (LAN only as fallback) and writes `serverBase`/`serverToken` only after `/api/pair/exchange` succeeds. TOTP is documented as unsupported on Harmony (requests return 401 when enabled) and noted on the Harmony settings page.
- Native discovery: a general `OSError` in the UDP receive loop backs off 50 ms instead of spinning; `WSAEMSGSIZE` oversized datagrams are still skipped and the bridge keeps answering.
- Packaging: public ZIP/sync exclusions cover `.rust-tmp`, `.test-tmp`, `security.json`, `audit*.jsonl`, `*.tmp`, `.local.properties` and `.DS_Store` (`.ruff_cache` was already excluded).
- DSH NEXT: session pin/archive now use the workspace controller RPCs (`workspace/pinSession`/`workspace/unpinSession` and `workspace/archiveSession`/`workspace/unarchiveSession`) and the session list reflects the pinned/archived ids from the workspace baseline. Older DSH keeps using `session/pin`/`session/archive`; when neither exists the API returns a structured `pin_not_supported`/`archive_not_supported` error instead of the raw RPC 404.
- SSE: closing a stream (or shutting down the bridge) now signals the reader, reaps its native child process (`terminate` then `kill`) and detects a disconnected client within about a second instead of waiting for the next keep-alive write.
- Auth: the failed-login IP lockout only gates unauthenticated callers, so a request with a valid token (and TOTP when enabled) still succeeds while an IP is locked out.
- DSH NEXT: changing the permission preset from the chat top bar now goes through the `permissionPresets/set` RPC (`{request: {sessionId, preset}}`). The old `/permission` call through `commands/execute` used the retired `{sessionId, sid, command}` argument shape and was rejected with HTTP 400 by 2.0.28-next; older DSH builds fall back to the new agent-scoped `{agentId, line, submittedAttachments}` command shape, then to the legacy one.
- DSH NEXT questionnaires (`ask_user_question`) now reach the phone. The bridge renders the questions/options as readable text in the assistant message and folds the submitted `tool/result` answers (or the internal `user-question-reply` user message for timed questions) back into history; SSE emits the same text as delta frames. The phone can read the questionnaire and the chosen answers. `POST /api/dsh/questionnaire/answer` forwards to DSH's `userQuestions/answer` for timed questions that are still `continued`; blocking questions can only be answered in the DSH desktop UI.

### Added
- Android: chat message bodies now render Markdown (headings, bold/italic/strikethrough, inline and fenced code, lists, quotes, links and horizontal rules). The renderer is dependency-free, emits only Android spans (no HTML), uses a hand-written scanner with a bounded budget instead of regular expressions, and only links http/https/mailto URLs.
- LocalMax backend: `DSH_BACKEND=localmax` or `POST /api/backend {"backend":"localmax"}` routes chat, model catalog, permissions, sessions, search/export and workspace browsing to the LocalMaxxer local engine (`lmx-engine` over its length-prefixed stdin/stdout JSON protocol). Create/prompt/stream/cancel/retry/rename/pin/archive and model selection work per session; generated files, presets, feedback, questionnaires and image/file attachments return `*_not_supported`, matching Kimi's guard rails. DSH and Kimi behaviour is unchanged.
- LAN-only UDP discovery (v2): the phone broadcasts an ephemeral DH public value on port 8771; the bridge answers only same-subnet private sources and seals the announce (host name, private endpoints, physical NIC MAC, one-time pairing token) with the DH shared key. Virtual adapter and public IPs are never advertised. Android gains a "UDP 广播发现局域网设备" action; tunnel responses strip the MAC.
- Login methods: username/password (PBKDF2-HMAC-SHA256 hash only) and single-use 6-digit verification codes delivered by SMTP email or an SMS webhook; `POST /api/auth/login` issues a revocable device token, `POST /api/auth/logout` destroys it, device tokens are stored only as SHA-256 hashes and login failures are rate limited.
- One-time pairing tokens: QR pairing payloads now carry a single-use, short-lived token instead of the master token. Clients exchange it via `POST /api/pair/exchange` for a revocable device token (admin-capable, listed in `/api/devices`).

### Changed
- Release 1.2.4: Android versionCode 119, HarmonyOS versionCode 300114.
- Audit log rotates to `audit.1.jsonl` instead of being silently truncated.
- Request latency metrics reset per request rather than per keep-alive connection.
- Client disconnects no longer dump tracebacks into `bridge.err.log`.

## [1.2.3] - 2026-12-24

### Fixed
- Normalize DSH image/file attachments so Android and HarmonyOS render images and files in chat history instead of dropping them.
- Improve meme matching with fuzzy scoring so slightly reworded `[表情: ...]` placeholders still resolve, and show thumbnails in the meme picker.
- Replace the inaccurate Windows speech recognizer with a local open-source SenseVoice + sherpa-onnx pipeline, and recognize continuous speech as one utterance for better accuracy.

## [1.2.2] - 2026-12-23

### Fixed
- Android: keep chat auto-follow state independent of content growth. Scroll-to-bottom is decided from the position before each text/image/tool-status update (and before a keyboard resize) and applied only after the next layout pass; fixes the reply area oscillating and leaving the last message or composer off-screen while a long reply streams.
- Android: guard each SSE stream thread with a generation token so a disconnected old stream can no longer clear `streamOpen` for the new one, and ignore stale posted frames.
- bridge: normalize SSE frame `seq` to one monotonic connection-local counter. DSH durable events carry session-cursor numbers; mixing them with the assistant-stream counter made the Android client drop later deltas after a tool call, leaving the reply stuck at "正在执行".

## [1.2.1] - 2026-12-23

### Fixed
- Pin the Android chat composer (attachments, message input, send buttons) outside the message scroll view so it stays visible above the soft keyboard.
- Auto-scroll the Android chat only while the user is at the bottom, and keep the bottom anchored when the keyboard or asynchronously loaded images change the layout.

## [1.2.0] - 2026-12-22

### Added
- Add bidirectional clipboard, persistent file-transfer queues, window/app management, and multi-session terminals with ANSI/history/resize.
- Add casting quality controls, touch/shortcut input, device tokens and TOTP, background notifications, continuous speech, templates, Markdown/diff and PDF export.
- Add diagnostics, mDNS, Windows autostart/tray, feature centers on Android and HarmonyOS, English controls, and tablet layouts.

## [1.1.10] - 2026-12-22

### Fixed
- Allow camera apps to create and write QR and avatar photos through the app content provider, so captured images can be decoded.

## [1.1.9] - 2026-12-22

### Added
- New-session dialog can choose recent working directories, browse any local folder (including drives), and pick an Agent Preset; manual entry is still available.
- Show pending image thumbnails and file chips before sending; tap an attachment to remove it before sending.

### Fixed
- Keep chat model, permission, and send-mode controls visible above the message list and refresh their labels after loading context.
- Summarize tool calls in chat history instead of exposing raw JSON arguments.
- Render `[表情: ...]` messages using installed meme-pack indexes with compact image sizing.
- Keep chosen new-session values when opening another picker, and show a visible model fallback for sessions without a selected model.
- Support Python 3.14 keyboard input and deliver remote-terminal output without waiting for a 4096-byte buffer.
- Adapt workspace files and session trajectories to DSH NEXT 2.0.28-next RPCs, and report unsupported generated-file enumeration explicitly.
- Fetch fresh cache entries when the monotonic clock is below 120 seconds, and isolate test cache, token, and log paths.

## [1.1.8] - 2026-12-20

### Added
- Add native-resolution region capture to Android screen casting: zoom and pan request only the visible desktop area at source resolution, support up to 20x zoom, and keep full-desktop and cropped-frame coordinates aligned for large multi-monitor layouts.

## [1.1.7] - 2026-12-20

### Changed
- Capture Android screen casting at up to 1920 pixels when fitted and native monitor width while zoomed, raise JPEG quality from 82 to 92, and allow source widths up to 7680 pixels for multi-monitor desktops.

### Fixed
- Preserve the zoom level when screen-casting frames switch between fitted and native resolutions.

## [1.1.6] - 2026-12-20

### Fixed
- Hide DSH system prompts, runtime context, skill catalogs, time snapshots, and system reminders from conversation history while preserving real user messages and assistant replies.
- Version the history cache so previously persisted blank cards and internal context cannot reappear after a bridge restart.

## [1.1.5] - 2026-12-20

### Added
- Add Android screen-casting pinch zoom, panning, double-tap zoom, and zoom/reset controls, with remote click coordinates mapped through the displayed image matrix.

## [1.1.4] - 2026-12-20

### Fixed
- Use one Android chat scroll container so sending a message and streaming a reply scroll the whole page to the latest content instead of leaving the outer page in the middle.
- Scroll to the latest HarmonyOS message immediately after sending.

## [1.1.3] - 2026-12-20

### Fixed
- Filter messages without visible content on Android and HarmonyOS so stale or malformed history entries cannot render as blank cards.

## [1.1.2] - 2026-12-20

### Fixed
- Ignore DSH permission, sandbox, turn, and other non-message events in history so they no longer appear as blank assistant cards on Android and HarmonyOS.

## [1.1.1] - 2026-12-19

### Fixed
- Use the user's home directory when Android or HarmonyOS creates a Kimi Code session with an empty workspace path.
- Verify Android and HarmonyOS session lists, history loading, backend switching, Kimi session creation, and the Kimi model group on real emulators.

## [1.1.0] - 2026-12-18

### Security
- Restrict pairing to direct loopback requests and reject proxy headers; isolate Cloudflare clients by validated CF-Connecting-IP for rate limiting.

### Fixed
- Reset stream sequence tracking on every client connection, decode terminal output incrementally, and complete queued-message lifecycles.
- Start Kimi through the resolved executable with continuous stdout draining, register session backends explicitly, and implement Kimi workspace file reads.
- Validate Rust WebSocket accept signatures and server frames, release GDI handles on failure, and fall back to Python screenshots on native errors.
- Complete Android cached statistics/files, avatar display, NFC pairing guidance, and backend selection on HarmonyOS.
- Install Rust in release CI and expand proxy, Unicode, backend, and live protocol regression coverage.
- Fix pending rejection/multi-turn behavior, preserve the debug certificate, make APK/native builds reproducible, and produce an unsigned Harmony HAP with hvigor.

### Changed
- Return explicit errors for Kimi-unsupported pin, preset, feedback, and generated-file operations instead of reporting false success.

## [1.0.1] - 2026-12-17

### Added
- Dependency-free Rust native module for Windows GDI/GDI+ screen capture and JPEG encoding.
- Rust DSH/Kimi WebSocket forwarding with Python protocol normalization and fallback implementations.

## [1.0.0] - 2026-12-17

### Changed
- Start the public release series at 1.0.0 with DSH / DSH NEXT and Kimi Code as peer backends.

## [0.3.84] - 2026-12-17

### Added
- Kimi Code as a peer backend to DSH / DSH NEXT through the existing model picker.
- Combined DSH and Kimi sessions, histories, search, model catalogs, streaming, cancellation, rename, archive, statistics, and exports.
- Local `kimi web` lifecycle, REST and WebSocket clients, persistent backend selection, and optional live Kimi smoke coverage.

## [0.3.83] - 2026-12-17

### Added
- Standard-library Windows bridge with DSH RPC discovery, sessions, streaming, files, terminal, media, remote control, pairing, and APK distribution.
- Persistent stale-while-revalidate caches, singleflight, circuit breakers, bounded workers, rate limits, idempotent sends, metrics, and atomic cache writes.
- Native Android and HarmonyOS clients, seven launcher themes, QR/NFC pairing, and verified Android updates.
- PowerShell launchers, public packaging, API contract, tests, CI, and contributor documentation.

### Security
- Constant-time token comparison, local-only pairing, path containment, request limits, and optional TOTP second factor.
