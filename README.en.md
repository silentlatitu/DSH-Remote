# DSH Remote

[简体中文](README.md) · Version 1.1.1 · Apache-2.0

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

See [the API contract](docs/openapi.yaml), [troubleshooting](docs/troubleshooting.md), [security policy](SECURITY.md), and [license](LICENSE).
