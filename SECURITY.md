# Security policy

Report vulnerabilities privately to the repository owner through GitHub Security Advisories. Include affected versions, reproduction steps, impact, and suggested mitigations. Do not include live tokens, credentials, or personal data.

We aim to acknowledge reports within 48 hours and provide a fix or mitigation within 90 days. Coordinated disclosure is preferred.

The bridge token grants full permissions, including shell and power actions. Protect it as a password. LAN HTTP is permitted by design; remote traffic must use HTTPS. Optional TOTP can be enabled by setting `DSH_2FA_TOTP_SECRET` and sending the current code in `X-Bridge-OTP`; the Android client and `bridge/phone.py` implement it, but the HarmonyOS client does not yet (Harmony requests return 401 once TOTP is enabled). Raw file routes are default-deny and require an explicit `DSH_FILE_ROOTS` allowlist; credential locations such as `~/.ssh`, `~/.aws`, `~/.kube`, `~/.netrc`, `.npmrc` and `AppData` are always refused.

## Threat model: trusted LAN, HTTPS tunnel for remote

UDP discovery (port 8771) and the LAN HTTP API are for a **trusted local network only**. Any host on the same LAN subnet can send a discovery probe and receive a one-time pairing token (the DH envelope only stops passive eavesdropping); that token can be exchanged for an admin-capable device token. Treat the LAN as trusted, or disable discovery with `DSH_UDP=0` and prefer QR pairing. Remote access must go through the cloudflared HTTPS tunnel; MAC addresses are stripped from tunnel responses. The browser client at `/m` refuses to run without HTTPS.

Release signing keys must remain offline or in CI secrets. Release assets include SHA-256 files. This source tree intentionally excludes tokens, logs, DSH account data, cloudflared binaries, and signing material.
