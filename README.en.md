# DSH Remote

[简体中文](README.md) · Version 1.2.4 · Apache-2.0

DSH Remote extends local DeepSeek Harness / DSH NEXT and Kimi Code sessions, files, and computer controls to Android and HarmonyOS. The Windows bridge uses only the Python standard library. LAN clients connect to port 8770; remote access uses a cloudflared HTTPS tunnel. Select the `Kimi Code` model group to use that backend for subsequent new sessions; DSH and Kimi sessions appear together.

This independent project is not affiliated with or endorsed by DeepSeek. The DSH desktop application is supplied by the user under its own terms.

## Quick start

1. Install and sign in to DSH NEXT or DeepSeek Harness, then install Python 3.10+.
2. Run `packaging\Start.bat` on Windows. Use `Start-DSH-Remote.ps1 -LanOnly` to disable the tunnel.
3. Scan the local pairing QR code with the app, or enter the server URL and token manually.

## Development

```powershell
python -m unittest discover -s tests -v
powershell -File .\android\build.ps1
powershell -File .\rust\build.ps1 -Test
powershell -File .\packaging\Build-PublicZip.ps1
```

Android requires JDK 17+, Android platform 36, and build-tools. HarmonyOS sources in `harmony/` target API 12 and build with DevEco Studio. Pinning currently applies to DSH only; unsupported Kimi operations return explicit errors.

The token is stored in `%LOCALAPPDATA%\DSH-Remote\bridge-token.txt`. It grants full remote-control privileges. Use HTTPS for remote access and never publish tokens, pairing QR codes, logs, or signing keys.

## Security switches and optional features

- **Raw file APIs are default-deny.** Set `DSH_FILE_ROOTS` explicitly to an `os.pathsep`-separated list of absolute directories (`;` on Windows), e.g. `$env:DSH_FILE_ROOTS='D:\work;C:\Users\me\Documents'`. When it is unset, `/api/files/raw`, `/api/files/stat`, `/api/fs/dirs` and transfer downloads return 403. The optional `root` query argument only narrows a request. Credential locations (`~/.ssh`, `~/.dsh`, `~/.aws`, `~/.kube`, `~/.netrc`, `~/.git-credentials`, `~/.npmrc`, `AppData`, ...) stay refused even inside an allowed root.
- **The `/m` web client requires the HTTPS tunnel.** It refuses to read tokens or send credentials over plain HTTP. Static responses send a strict CSP, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`. Do not expose port 8770 directly to the internet.
- **UDP discovery (8771) and LAN HTTP are for trusted LANs only.** A same-subnet host may receive a one-time pairing token; use `DSH_UDP=0` or QR pairing on untrusted networks.
- **Phone control (PC → Android)** is opt-in: enable「手机控制轮询」under Settings → Connection (default off) and enable the Accessibility service. The poller stays idle while no `serverToken` exists. From the PC use `python bridge/phone.py status`, `python bridge/phone.py tap 540 1200`, `python bridge/phone.py key back`, etc.
- **HarmonyOS does not support TOTP yet:** with TOTP enabled, Harmony requests return 401. The Android client and `bridge/phone.py` send `X-Bridge-OTP`.

See [the API contract](docs/openapi.yaml), [troubleshooting](docs/troubleshooting.md), [security policy](SECURITY.md), and [license](LICENSE).
