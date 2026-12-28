# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import threading
import time
import uuid
from typing import Any


class SecurityStore:
    def __init__(self, root: Path, master_token: str) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self.file = root / "security.json"
        self.audit_file = root / "audit.jsonl"
        self.master_token = master_token
        self.lock = threading.RLock()
        try:
            self.data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}
        self.data.setdefault("devices", [])
        self.data.setdefault("totpSecret", "")
        # One-time pairing tokens: sha256(token) -> expiry (epoch seconds).
        # They only live in memory, so a bridge restart invalidates every
        # outstanding pairing code instead of leaking reusable credentials.
        self.pairing: dict[str, float] = {}
        # Per-target verification codes (email/SMS), keyed by sha256(target).
        # In memory only; expires/attempts are per target, not global.
        self.codes: dict[str, dict[str, Any]] = {}
        self.code_sent: dict[str, float] = {}

    def _pairing_prune(self) -> None:
        now = time.time()
        for digest in [key for key, expiry in self.pairing.items() if expiry <= now]:
            del self.pairing[digest]

    def create_pairing(self, ttl: float = 120.0) -> dict[str, Any]:
        """Mint a single-use pairing token with a short lifetime."""
        token = secrets.token_hex(16)
        expires = time.time() + ttl
        with self.lock:
            self._pairing_prune()
            if len(self.pairing) >= 256:
                oldest = min(self.pairing, key=self.pairing.get)
                del self.pairing[oldest]
            self.pairing[self._digest(token)] = expires
        return {"token": token, "expires": expires, "ttl": ttl}

    def consume_pairing(self, token: str) -> bool:
        """Validate a pairing token and burn it. Returns True only once."""
        if not token:
            return False
        digest = self._digest(token)
        now = time.time()
        with self.lock:
            expiry = self.pairing.pop(digest, None)
            self._pairing_prune()
        return expiry is not None and expiry > now

    # --- account login (username/password) ---------------------------------
    def set_password(self, username: str, password: str) -> None:
        salt = secrets.token_bytes(16)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210000)
        with self.lock:
            self.data["account"] = {"username": username[:64], "salt": salt.hex(),
                                    "hash": digest.hex(), "iterations": 210000}
            self._save()

    def has_account(self) -> bool:
        return bool(self.data.get("account"))

    def check_password(self, username: str, password: str) -> bool:
        account = self.data.get("account") or {}
        if not account:
            return False
        try:
            salt = bytes.fromhex(str(account["salt"]))
            expected = str(account["hash"])
            iterations = int(account.get("iterations", 210000))
            stored_user = str(account.get("username", ""))
        except (KeyError, ValueError):
            return False
        # Always run PBKDF2 (even for a wrong username) to keep timing uniform.
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        user_ok = hmac.compare_digest(stored_user, username)
        hash_ok = hmac.compare_digest(digest.hex(), expected)
        return user_ok and hash_ok

    # --- verification codes (email / SMS) ----------------------------------
    @staticmethod
    def _code_key(target: str) -> str:
        return str(target).strip().casefold()

    def _codes_prune(self, now: float) -> None:
        for key in [k for k, v in self.codes.items() if v["expires"] <= now]:
            del self.codes[key]
        while len(self.codes) > 64:
            oldest = min(self.codes, key=lambda k: self.codes[k]["expires"])
            del self.codes[oldest]

    def code_cooldown(self, target: str, seconds: float = 20.0) -> bool:
        """True when a new code may be sent to this target right now."""
        now = time.time()
        with self.lock:
            return now - self.code_sent.get(self._code_key(target), 0.0) >= seconds

    def reserve_code_slot(self, target: str, seconds: float = 20.0) -> bool:
        """Atomically check-and-reserve the per-target send cooldown."""
        now = time.time()
        key = self._code_key(target)
        with self.lock:
            if now - self.code_sent.get(key, 0.0) < seconds:
                return False
            self.code_sent[key] = now
            return True

    def release_code_slot(self, target: str) -> None:
        with self.lock:
            self.code_sent.pop(self._code_key(target), None)

    def create_code(self, target: str, ttl: float = 300.0) -> str:
        code = f"{secrets.randbelow(1000000):06d}"
        now = time.time()
        with self.lock:
            self._codes_prune(now)
            self.codes[self._digest(self._code_key(target))] = {
                "digest": self._digest(code), "expires": now + ttl, "tries": 0}
            self.code_sent[self._code_key(target)] = now
        return code

    def clear_code(self, target: str) -> None:
        with self.lock:
            self.codes.pop(self._digest(self._code_key(target)), None)

    def consume_code(self, target: str, code: str) -> bool:
        key = self._digest(self._code_key(target))
        now = time.time()
        with self.lock:
            self._codes_prune(now)
            record = self.codes.get(key)
            if not record or record["expires"] <= now:
                return False
            record["tries"] += 1
            if record["tries"] > 5:
                del self.codes[key]
                return False
            if not hmac.compare_digest(str(record["digest"]), self._digest(code.strip())):
                return False
            del self.codes[key]
            return True

    def revoke_token(self, token: str) -> bool:
        """Destroy the device token that authenticated the current request."""
        if not token:
            return False
        digest = self._digest(token)
        with self.lock:
            for device in self.data["devices"]:
                if hmac.compare_digest(digest, device.get("sha256", "")):
                    device["revoked"] = True
                    self._save()
                    return True
        return False

    def _save(self) -> None:
        with self.lock:
            temporary = self.file.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
            for attempt in range(5):
                try:
                    os.replace(temporary, self.file)
                    return
                except PermissionError:
                    # Windows AV/indexer can briefly hold the target file.
                    if attempt == 4:
                        raise
                    time.sleep(0.05 * (attempt + 1))

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def authenticate(self, token: str) -> str:
        with self.lock:
            if hmac.compare_digest(token, self.master_token):
                return "admin"
            digest = self._digest(token)
            now = time.time()
            for device in self.data["devices"]:
                if not device.get("revoked") and hmac.compare_digest(digest, device["sha256"]):
                    if now - float(device.get("lastUsed", 0)) > 60:
                        device["lastUsed"] = now
                        self._save()
                    if device.get("readonly"):
                        return "readonly"
                    return "admin" if device.get("admin") else "device"
            return ""

    def devices(self) -> list[dict[str, Any]]:
        with self.lock:
            return [{key: value for key, value in device.items() if key != "sha256"} for device in self.data["devices"]]

    def create(self, name: str, readonly: bool, admin: bool = False) -> dict[str, Any]:
        token = secrets.token_hex(16)
        device = {"id": uuid.uuid4().hex[:12], "name": name[:100] or "Device", "sha256": self._digest(token),
                  "readonly": bool(readonly), "admin": bool(admin) and not readonly,
                  "created": time.time(), "lastUsed": 0, "revoked": False}
        with self.lock:
            self.data["devices"].append(device)
            self._save()
        return {key: value for key, value in device.items() if key != "sha256"} | {"token": token}

    def revoke(self, device_id: str) -> None:
        with self.lock:
            device = next((row for row in self.data["devices"] if row["id"] == device_id), None)
            if not device:
                raise FileNotFoundError(device_id)
            device["revoked"] = True
            self._save()

    def totp_secret(self) -> str:
        return os.environ.get("DSH_2FA_TOTP_SECRET", "") or str(self.data.get("totpSecret", ""))

    def set_totp(self, enabled: bool, secret: str = "") -> str:
        with self.lock:
            if enabled:
                secret = secret.strip().replace(" ", "").upper() or base64.b32encode(os.urandom(20)).decode("ascii").rstrip("=")
                base64.b32decode(secret + "=" * (-len(secret) % 8))
                self.data["totpSecret"] = secret
            else:
                secret = ""
                self.data["totpSecret"] = ""
            self._save()
            return secret

    def audit(self, route: str, method: str, client: str, role: str) -> None:
        with self.lock:
            row = {"time": time.time(), "route": route, "method": method, "client": client, "role": role}
            try:
                if self.audit_file.exists() and self.audit_file.stat().st_size > 1024 * 1024:
                    # Keep the previous window instead of silently wiping the trail.
                    try:
                        self.audit_file.replace(self.audit_file.with_name("audit.1.jsonl"))
                    except OSError:
                        pass  # locked by AV/indexer: keep appending to the current file
                with self.audit_file.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, separators=(",", ":")) + "\n")
            except OSError:
                # Audit failure must not take the whole API down (403 on every request).
                pass
