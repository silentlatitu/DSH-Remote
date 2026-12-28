# Troubleshooting

## Connection fails

```powershell
Get-NetTCPConnection -LocalPort 8770 -State Listen
Get-Content "$env:LOCALAPPDATA\DSH-Remote\bridge-token.txt"
Get-Content .\bridge\bridge.err.log -Tail 50
```

Confirm the app uses the same token, Windows Firewall allows Python on the active network profile, and both devices can reach the selected address. For a tunnel, use the exact `https://*.trycloudflare.com` URL without an added path.

## LAN discovery

LAN only, and **trusted LAN only**. The phone broadcasts a JSON probe `{"type":"dsh-remote-discover","v":2,"pub":"<ephemeral DH public value>"}` to UDP port 8771. The bridge answers unicast **only** to private sources on the same physical subnet — never to public addresses and never through the tunnel. The announce is sealed with a key derived from the ephemeral Diffie-Hellman shared secret (HMAC-SHA256 stream + tag), so the physical NIC MAC and the short-lived one-time pairing token never travel in clear text. The DH envelope only stops passive eavesdropping: any host on the same subnet can send a probe and receive a one-time pairing token, so do not enable discovery on an untrusted network. Only private IPv4 addresses of up/down physical adapters are advertised (virtual adapters and public IPs are filtered out). The phone exchanges the token for a device token via `POST /api/pair/exchange`. Allow UDP 8771 through Windows Firewall (or use the QR code). Set `DSH_UDP=0` or `DSH_UDP_PORT` to disable/change the port.

## Web client `/m`

`/m` is the HTTPS-only browser client. Open it through the cloudflared HTTPS tunnel (`https://<tunnel-host>/m?t=<token>` or the tunnel URL without a token and log in there); the page refuses to read or send credentials on plain HTTP. Static responses carry `Content-Security-Policy` (`default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`), `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`. Do not port-forward 8770 to the internet.

## HarmonyOS and TOTP

TOTP two-factor authentication is optional (`DSH_2FA_TOTP_SECRET`; clients send the current code as `X-Bridge-OTP`). The Android client and `bridge/phone.py` compute and send it. **HarmonyOS does not support TOTP yet: after TOTP is enabled, Harmony requests return 401.** Use the Android client or the CLI, or disable TOTP before pairing Harmony.

To start an account login, an admin sets a username/password with `POST /api/auth/password` (PBKDF2-HMAC-SHA256 hash only). `POST /api/auth/login` accepts `{username,password}` or `{target,code}`; `POST /api/auth/code` sends a 6-digit single-use code (5 min TTL) via SMTP (`DSH_SMTP_HOST/PORT/USER/PASSWORD/FROM`) or an SMS webhook (`DSH_SMS_WEBHOOK`). Device tokens are stored only as SHA-256 hashes; `POST /api/auth/logout` revokes the calling token. Repeated failures are rate limited. Authenticated responses never include the MAC when the request arrives through the cloudflared tunnel.

## Tokens

The local pairing page and QR code no longer embed the permanent master token. They carry a one-time token that a phone consumes once for a revocable device token. The master token in `%LOCALAPPDATA%\DSH-Remote\bridge-token.txt` is still accepted for manual connection; rotate it by deleting the file and restarting the bridge.

## Sessions return `502 dsh_busy`

Check that DSH NEXT or DeepSeek Harness is running and signed in. The bridge discovers only loopback listening ports owned by those process names. Cached sessions and history remain available for up to 12 hours. Restart DSH if its RPC port changed and the cache no longer refreshes.

## Model catalog is empty

Inspect `GET /api/dsh/context?sid=...`; `model.error` records catalog failure. DSH NEXT uses `models/catalog`; the legacy client falls back to `session/modelCatalog`.

## Bridge will not start

Check whether port 8770 is occupied. Reuse an existing healthy instance through the launcher, or stop the project instance with `packaging\Stop-DSH-Remote.ps1`. Review both `bridge.out.log` and `bridge.err.log`.

## Updates

`versionCode` must increase for Android to accept an upgrade. A signature mismatch requires uninstalling the old package, which removes its local app settings. A failed SHA-256 comparison blocks installation.

## Files, shell, and screenshots

`/api/files/raw`, `/api/files/stat`, `/api/fs/dirs`, and transfer downloads are confined to the server-side `DSH_FILE_ROOTS` allowlist. The `root` query argument on `files/raw` is now optional and only narrows the requested path; it is not the authority. Raw file access is **default deny**: when `DSH_FILE_ROOTS` is unset (or has no existing absolute directory) every raw-file route returns 403. Set it explicitly to an `os.pathsep`-separated list of absolute directories (`;` on Windows), for example `$env:DSH_FILE_ROOTS='D:\work;C:\Users\me\Documents'`. Relative entries are ignored. Credential locations stay blocked even inside an allowed root: `~/.ssh`, `~/.dsh`, `~/.aws`, `~/.kube`, `~/.netrc`, `~/.git-credentials`, `~/.npmrc`, `AppData`, and similar. Only one shell is active per bridge. Screenshots require an interactive Windows desktop; a locked or disconnected session can return a blank image.

## Phone control (PC → Android)

Android polls the bridge for PC-issued phone commands only when the user turns on「手机控制轮询」under 设置 → 连接 (default off, SharedPreferences key `phoneControl`). With no `serverToken` (unpaired) the poller stays idle and does not hit the default `127.0.0.1:8770`. The phone also needs its Accessibility service enabled. From the PC:

```powershell
python bridge/phone.py status
python bridge/phone.py tap 540 1200
python bridge/phone.py key back
python bridge/phone.py text "hello"
```

The CLI reads the bridge token from `DSH_BRIDGE_TOKEN` or the runtime data directory and sends `X-Bridge-OTP` when TOTP is configured. The bridge keeps a bounded in-memory queue: pending/dispatched commands expire after 120 s, and a dispatched command with no answer is redelivered after a 15 s lease.

## Power actions

Optional `bridge/tools/shutcheck.bat` must print exactly `OK`; `BLOCK:reason` prevents the action. Without scripts, Windows receives a three-second shutdown or reboot command.
