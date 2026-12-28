# SPDX-License-Identifier: Apache-2.0
"""LAN-only UDP broadcast discovery for DSH Remote (protocol v2).

The phone broadcasts a JSON probe carrying an ephemeral Diffie-Hellman
public value. The bridge answers *only* to sources on the same LAN subnet
(private address space), never to public addresses, and seals the whole
announce (host name, endpoints, physical NIC MAC, one-time pairing token,
...) with a key derived from the DH shared secret.
"""
from __future__ import annotations

import ipaddress
import errno
import json
import socket
import threading
import time
from typing import Any, Callable

import lancrypto

PROBE_TYPE = "dsh-remote-discover"
ANNOUNCE_TYPE = "dsh-remote-announce"
VERSION = 2
DEFAULT_PORT = 8771
MAX_PACKET = 4096


def make_probe() -> tuple[dict[str, Any], int]:
    """Return (probe payload, ephemeral private exponent)."""
    private, public = lancrypto.generate_keypair()
    return {"type": PROBE_TYPE, "v": VERSION, "pub": lancrypto.public_hex(public)}, private


def open_announce(message: dict[str, Any], private: int) -> dict[str, Any] | None:
    """Decrypt an announce received in reply to make_probe()."""
    if not isinstance(message, dict) or message.get("type") != ANNOUNCE_TYPE or message.get("v") != VERSION:
        return None
    try:
        peer = lancrypto.parse_public_hex(str(message["pub"]))
        key = lancrypto.derive_key(pow(peer, private, lancrypto.PRIME))
        plain = lancrypto.open_sealed(key, bytes.fromhex(str(message["body"])))
        value = json.loads(plain.decode("utf-8"))
    except (KeyError, TypeError, ValueError):
        return None
    return value if isinstance(value, dict) else None


class UdpDiscovery:
    """Answer LAN discovery probes with an encrypted announce payload."""

    def __init__(self, listen_port: int, answer: Callable[[str], dict[str, Any]],
                 allow: Callable[[str], bool] | None = None) -> None:
        self.listen_port = listen_port
        self.answer = answer
        self.allow = allow
        self.socket: socket.socket | None = None
        self.thread: threading.Thread | None = None
        self.running = False
        self.last_seen: dict[str, float] = {}
        self.lock = threading.Lock()

    def start(self) -> None:
        if self.running:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.bind(("", self.listen_port))
        sock.settimeout(0.5)
        self.socket = sock
        self.running = True
        self.thread = threading.Thread(target=self._run, name="udp-discovery", daemon=True)
        self.thread.start()

    def _throttle_ok(self, ip: str) -> bool:
        """Throttle probes per source so a LAN peer cannot flood token minting."""
        now = time.monotonic()
        with self.lock:
            if len(self.last_seen) > 512:
                self.last_seen = {key: value for key, value in self.last_seen.items() if now - value < 5}
            if now - self.last_seen.get(ip, -1e9) < 0.5:
                return False
            self.last_seen[ip] = now
            return True

    def _run(self) -> None:
        while self.running and self.socket:
            try:
                data, source = self.socket.recvfrom(MAX_PACKET)
            except socket.timeout:
                continue
            except OSError as exc:
                # Windows raises WSAEMSGSIZE (10040) for a datagram larger than
                # the receive buffer: skip that packet and keep serving instead
                # of killing the discovery thread.
                if not self.running:
                    break
                code = getattr(exc, "winerror", None) or exc.errno
                if code not in (10040, getattr(errno, "WSAEMSGSIZE", None)):
                    # Any other socket error would otherwise spin this loop at
                    # 100% CPU; back off briefly before retrying recvfrom().
                    time.sleep(0.05)
                continue
            if len(data) > MAX_PACKET or not data.startswith(b"{"):
                continue
            try:
                message = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            if not isinstance(message, dict) or message.get("type") != PROBE_TYPE:
                continue
            if message.get("v") != VERSION or "pub" not in message:
                continue
            # LAN only: refuse public sources and (when a guard is given) any
            # source outside our physical subnets.
            try:
                address = ipaddress.ip_address(source[0])
            except ValueError:
                continue
            if not (address.is_private or address.is_loopback):
                continue
            if self.allow is not None and not self.allow(source[0]):
                continue
            if not self._throttle_ok(source[0]):
                continue
            try:
                client_public = lancrypto.parse_public_hex(str(message["pub"]))
            except (TypeError, ValueError):
                continue
            try:
                private, public = lancrypto.generate_keypair()
                key = lancrypto.derive_key(pow(client_public, private, lancrypto.PRIME))
                plain = json.dumps(self.answer(source[0]), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                sealed = lancrypto.seal(key, plain)
            except Exception:
                continue
            payload = json.dumps({"type": ANNOUNCE_TYPE, "v": VERSION,
                                  "pub": lancrypto.public_hex(public),
                                  "body": sealed.hex()}, separators=(",", ":")).encode("utf-8")
            if len(payload) > MAX_PACKET:
                continue
            try:
                self.socket.sendto(payload, source)
            except OSError:
                continue

    def stop(self) -> None:
        self.running = False
        if self.socket:
            try:
                self.socket.close()
            except OSError:
                pass
            self.socket = None
        if self.thread:
            self.thread.join(timeout=1)
            self.thread = None


def discover(port: int = DEFAULT_PORT, timeout: float = 1.5,
             target: str = "255.255.255.255") -> list[dict[str, Any]]:
    """Broadcast a probe and return the decrypted announce replies (CLI/tests)."""
    probe, private = make_probe()
    payload = json.dumps(probe, separators=(",", ":")).encode("utf-8")
    results: dict[str, dict[str, Any]] = {}
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.settimeout(min(timeout, 0.3))
        try:
            sock.sendto(payload, (target, port))
        except OSError:
            return []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data, source = sock.recvfrom(MAX_PACKET)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                message = json.loads(data.decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                continue
            plain = open_announce(message, private)
            if plain is not None:
                plain["_source"] = source[0]
                results[source[0]] = plain
    return list(results.values())
