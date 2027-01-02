# DSH Remote handoff

Version: 1.2.4 (Android versionCode 122, HarmonyOS 300114).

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

## Release sequence
Run tests, increment all version fields, build and verify the APK, update SHA-256 records, create the public ZIP, then verify local and uploaded digests. Publish a new patch release for rollback instead of mutating tags or deleting old releases. `harmony-release.yml` builds and uploads the unsigned HAP on a self-hosted runner labeled `dsh-harmony`; `harmony/build.ps1` automatically discovers the DevEco SDK and performs a clean build.

## Support matrix
Windows 10/11, Python 3.10+, DSH 0.2.2-rc.5 or DSH NEXT 2.0.28-next, Kimi Code CLI with `kimi web`, Android 7.0/API 24+, HarmonyOS API 12. Community support is provided without an SLA.
