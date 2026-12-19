# Security policy

Report vulnerabilities privately to the repository owner through GitHub Security Advisories. Include affected versions, reproduction steps, impact, and suggested mitigations. Do not include live tokens, credentials, or personal data.

We aim to acknowledge reports within 48 hours and provide a fix or mitigation within 90 days. Coordinated disclosure is preferred.

The bridge token grants full permissions, including shell and power actions. Protect it as a password. LAN HTTP is permitted by design; remote traffic must use HTTPS. Optional TOTP can be enabled by setting `DSH_2FA_TOTP_SECRET` and sending the current code in `X-Bridge-OTP`.

Release signing keys must remain offline or in CI secrets. Release assets include SHA-256 files. This source tree intentionally excludes tokens, logs, DSH account data, cloudflared binaries, and signing material.
