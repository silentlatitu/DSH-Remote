# Changelog

All notable changes follow Keep a Changelog and Semantic Versioning.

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
