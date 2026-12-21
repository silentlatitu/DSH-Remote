# Changelog

All notable changes follow Keep a Changelog and Semantic Versioning.

## [Unreleased]

### Added
- New-session dialog can choose recent working directories, browse any local folder (including drives), and pick an Agent Preset; manual entry is still available.
- Show pending image thumbnails and file chips before sending; tap an attachment to remove it before sending.

### Fixed
- Keep chat model, permission, and send-mode controls visible above the message list and refresh their labels after loading context.
- Summarize tool calls in chat history instead of exposing raw JSON arguments.
- Render `[表情: ...]` messages using installed meme-pack indexes with compact image sizing.
- Keep chosen new-session values when opening another picker, and show a visible model fallback for sessions without a selected model.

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
