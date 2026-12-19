# Troubleshooting

## Connection fails

```powershell
Get-NetTCPConnection -LocalPort 8770 -State Listen
Get-Content "$env:LOCALAPPDATA\DSH-Remote\bridge-token.txt"
Get-Content .\bridge\bridge.err.log -Tail 50
```

Confirm the app uses the same token, Windows Firewall allows Python on the active network profile, and both devices can reach the selected address. For a tunnel, use the exact `https://*.trycloudflare.com` URL without an added path.

## Sessions return `502 dsh_busy`

Check that DSH NEXT or DeepSeek Harness is running and signed in. The bridge discovers only loopback listening ports owned by those process names. Cached sessions and history remain available for up to 12 hours. Restart DSH if its RPC port changed and the cache no longer refreshes.

## Model catalog is empty

Inspect `GET /api/dsh/context?sid=...`; `model.error` records catalog failure. DSH NEXT uses `models/catalog`; the legacy client falls back to `session/modelCatalog`.

## Bridge will not start

Check whether port 8770 is occupied. Reuse an existing healthy instance through the launcher, or stop the project instance with `packaging\Stop-DSH-Remote.ps1`. Review both `bridge.out.log` and `bridge.err.log`.

## Updates

`versionCode` must increase for Android to accept an upgrade. A signature mismatch requires uninstalling the old package, which removes its local app settings. A failed SHA-256 comparison blocks installation.

## Files, shell, and screenshots

`files/raw` requires a `root` and rejects resolved paths outside it. Only one shell is active per bridge. Screenshots require an interactive Windows desktop; a locked or disconnected session can return a blank image.

## Power actions

Optional `bridge/tools/shutcheck.bat` must print exactly `OK`; `BLOCK:reason` prevents the action. Without scripts, Windows receives a three-second shutdown or reboot command.
