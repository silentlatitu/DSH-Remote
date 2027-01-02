# SPDX-License-Identifier: Apache-2.0
"""LAN-only UDP screen streaming for DSH Remote.

The phone sends a JSON subscription/heartbeat datagram to the bridge's UDP
port (8772 by default). Every active subscription gets a paced stream of JPEG
frames split into <=1200 byte chunks. Each datagram starts with a 16-byte
big-endian header::

    offset  size  field
    0       4     magic "DSHS"
    4       4     frameId    uint32 (per subscriber, wraps)
    8       2     chunkIndex uint16
    10      2     chunkCount uint16
    12      4     frameLen   uint32 (JPEG byte length)

A subscriber that stops sending heartbeats for 5 seconds is dropped. The HTTP
``/api/screen.jpg`` endpoint stays in place as a fallback. This transport is
LAN-only: sources outside the host's physical subnets are ignored, and the
caller is expected to pass the same ``authenticate`` callback used by the HTTP
API (read-only and unknown tokens are rejected).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import socket
import struct
import threading
import time
from typing import Any, Callable

MAGIC = b"DSHS"
HEADER = struct.Struct(">4sIHHI")
HEADER_SIZE = HEADER.size
MAX_CHUNK = 1200
SUB_TYPE = "screen-sub"
DEFAULT_PORT = 8772
DEFAULT_FPS = 60
MAX_FPS = 60
MAX_WIDTH = 7680
MAX_FRAME_BYTES = 16 * 1024 * 1024
SUBSCRIBE_TIMEOUT = 5.0
HEARTBEAT_HINT = 1.5
MAX_SUBSCRIBERS = 16
MAX_PACKET = 2048

LOGGER = logging.getLogger("bridge.screenudp")


def fragment_frame(frame_id: int, payload: bytes, chunk_size: int = MAX_CHUNK) -> list[bytes]:
    """Split one JPEG frame into self-describing datagrams."""
    if not payload:
        raise ValueError("empty frame")
    if not 0 < chunk_size <= 0xFFFF:
        raise ValueError("invalid chunk size")
    count = (len(payload) + chunk_size - 1) // chunk_size
    if count > 0xFFFF:
        raise ValueError("frame too large for the chunk header")
    packets = []
    for index in range(count):
        chunk = payload[index * chunk_size:(index + 1) * chunk_size]
        packets.append(HEADER.pack(MAGIC, frame_id & 0xFFFFFFFF, index, count, len(payload)) + chunk)
    return packets


def parse_packet(data: bytes) -> tuple[int, int, int, int, bytes] | None:
    """Validate one datagram, returning (frame_id, index, count, frame_len, chunk)."""
    if len(data) <= HEADER_SIZE:
        return None
    magic, frame_id, index, count, frame_len = HEADER.unpack_from(data)
    if magic != MAGIC or count == 0 or index >= count or frame_len == 0:
        return None
    if frame_len > MAX_FRAME_BYTES:
        return None
    if count != (frame_len + MAX_CHUNK - 1) // MAX_CHUNK:
        return None
    chunk = data[HEADER_SIZE:]
    if len(chunk) != min(MAX_CHUNK, frame_len - index * MAX_CHUNK):
        return None
    return frame_id, index, count, frame_len, chunk


class FrameAssembler:
    """Reassemble chunks for one sender (mirrors the Android Side).

    A missing/duplicated chunk simply leaves the current frame incomplete; the
    next frameId starts a fresh assembly, so a lost fragment drops the frame.
    """

    def __init__(self) -> None:
        self.frame_id: int | None = None
        self.count = 0
        self.length = 0
        self.parts: list[bytes | None] = []
        self.received = 0
        self.done = False

    def feed(self, data: bytes) -> bytes | None:
        parsed = parse_packet(data)
        if parsed is None:
            return None
        frame_id, index, count, frame_len, chunk = parsed
        if frame_id != self.frame_id:
            self.frame_id = frame_id
            self.count = count
            self.length = frame_len
            self.parts = [None] * count
            self.received = 0
            self.done = False
        elif count != self.count or frame_len != self.length:
            return None
        if self.done or self.parts[index] is not None:
            return None
        self.parts[index] = chunk
        self.received += 1
        if self.received != self.count:
            return None
        frame = b"".join(part if part is not None else b"" for part in self.parts)
        self.done = True
        self.parts = []
        self.received = 0
        return frame if len(frame) == frame_len else None


def parse_subscription(data: bytes) -> dict[str, Any] | None:
    """Decode a subscription/heartbeat datagram (JSON object with our type)."""
    if not data.startswith(b"{"):
        return None
    try:
        message = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if not isinstance(message, dict) or message.get("type") != SUB_TYPE:
        return None
    return message


def _clamp(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(number, high))


def subscription_params(message: dict[str, Any]) -> dict[str, Any]:
    """Normalize the capture parameters carried by a subscription."""
    params: dict[str, Any] = {
        "monitor": _clamp(message.get("monitor", -1), -1, -1, 64),
        "width": _clamp(message.get("width", 1280), 1280, 16, MAX_WIDTH),
        "quality": _clamp(message.get("quality", 92), 92, 1, 100),
        "fps": _clamp(message.get("fps", DEFAULT_FPS), DEFAULT_FPS, 1, MAX_FPS),
    }
    raw = [message.get(name) for name in ("crop_x", "crop_y", "crop_w", "crop_h")]
    if all(value is not None for value in raw):
        try:
            crop_x, crop_y, crop_w, crop_h = (int(value) for value in raw)
        except (TypeError, ValueError):
            crop = None
        else:
            crop = (crop_x, crop_y, crop_w, crop_h) if crop_w > 0 and crop_h > 0 else None
    else:
        crop = None
    params["crop"] = crop
    return params


class _Subscriber:
    __slots__ = ("addr", "params", "last_seen", "next_due", "frame_id")

    def __init__(self, addr: tuple[str, int], params: dict[str, Any], now: float) -> None:
        self.addr = addr
        self.params = params
        self.last_seen = now
        self.next_due = now
        self.frame_id = 0


class ScreenUdp:
    """Receive subscriptions and push captioned JPEG frames over UDP."""

    def __init__(self, port: int, capture: Callable[..., bytes], authenticate: Callable[[str], str],
                 allow: Callable[[str], bool] | None = None, timeout: float = SUBSCRIBE_TIMEOUT,
                 clock: Callable[[], float] = time.monotonic, max_chunk: int = MAX_CHUNK) -> None:
        self.port = int(port)
        self.capture = capture
        self.authenticate = authenticate
        self.allow = allow
        self.timeout = float(timeout)
        self.clock = clock
        self.max_chunk = int(max_chunk)
        self.socket: socket.socket | None = None
        self.running = False
        self.recv_thread: threading.Thread | None = None
        self.send_thread: threading.Thread | None = None
        self.lock = threading.Lock()
        self.subs: dict[tuple[str, int], _Subscriber] = {}
        self._stop = threading.Event()

    # -- lifecycle -------------------------------------------------------
    def start(self) -> None:
        if self.running:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", self.port))
            sock.settimeout(0.5)
        except OSError:
            sock.close()
            raise
        self.socket = sock
        self.port = sock.getsockname()[1]
        self.running = True
        self._stop.clear()
        self.recv_thread = threading.Thread(target=self._receive_loop, name="screen-udp-recv", daemon=True)
        self.send_thread = threading.Thread(target=self._send_loop, name="screen-udp-send", daemon=True)
        self.recv_thread.start()
        self.send_thread.start()

    def stop(self) -> None:
        self.running = False
        self._stop.set()
        sock = self.socket
        self.socket = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass
        for thread in (self.recv_thread, self.send_thread):
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=1)
        self.recv_thread = None
        self.send_thread = None
        with self.lock:
            self.subs.clear()

    # -- observation (diagnostics/tests) ---------------------------------
    def subscriber_count(self) -> int:
        with self.lock:
            return len(self.subs)

    def subscriber_params(self, addr: tuple[str, int]) -> dict[str, Any] | None:
        with self.lock:
            sub = self.subs.get(addr)
            return dict(sub.params) if sub is not None else None

    # -- receive side -----------------------------------------------------
    def _source_allowed(self, source_ip: str) -> bool:
        try:
            address = ipaddress.ip_address(source_ip)
        except ValueError:
            return False
        if not (address.is_private or address.is_loopback):
            return False
        return self.allow is None or bool(self.allow(source_ip))

    def _receive_loop(self) -> None:
        while self.running and self.socket is not None:
            try:
                data, source = self.socket.recvfrom(MAX_PACKET)
            except socket.timeout:
                continue
            except OSError:
                if not self.running:
                    break
                # Windows reports ICMP port-unreachable as WSAECONNRESET here.
                time.sleep(0.02)
                continue
            message = parse_subscription(data)
            if message is None:
                continue
            try:
                self._handle_subscription(message, source)
            except Exception:  # never let a malformed packet kill the listener
                LOGGER.exception("screen-udp subscription failed")

    def _handle_subscription(self, message: dict[str, Any], source: tuple[str, int]) -> None:
        if len(source) != 2 or not isinstance(source[0], str):
            return
        if not self._source_allowed(source[0]):
            return
        token = message.get("token")
        if not isinstance(token, str) or not token:
            return
        try:
            role = self.authenticate(token)
        except Exception:
            return
        if not role or role == "readonly":
            return
        params = subscription_params(message)
        addr = (source[0], int(source[1]))
        now = self.clock()
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                if len(self.subs) >= MAX_SUBSCRIBERS:
                    return
                self.subs[addr] = _Subscriber(addr, params, now)
                LOGGER.info("screen-udp subscribe %s:%s monitor=%s width=%s quality=%s fps=%s",
                            addr[0], addr[1], params["monitor"], params["width"], params["quality"], params["fps"])
                return
            changed = params != sub.params
            sub.params = params
            sub.last_seen = now
            if changed:
                # New capture parameters take effect on the next frame; skip
                # any leftover wait from the previous cadence.
                sub.next_due = now

    # -- send side --------------------------------------------------------
    def _send_loop(self) -> None:
        while self.running:
            now = self.clock()
            due: list[tuple[str, int]] = []
            nearest: float | None = None
            with self.lock:
                for addr, sub in list(self.subs.items()):
                    if now - sub.last_seen > self.timeout:
                        del self.subs[addr]
                        continue
                    if now >= sub.next_due:
                        due.append(addr)
                    event = min(sub.next_due, sub.last_seen + self.timeout)
                    nearest = event if nearest is None else min(nearest, event)
            for addr in due:
                if not self.running:
                    return
                self._send_frame(addr)
            if due:
                continue
            if nearest is None:
                wait = 0.05
            else:
                wait = max(0.0, min(0.05, nearest - self.clock()))
            if wait <= 0:
                wait = 0.001
            self._stop.wait(wait)

    def _send_frame(self, addr: tuple[str, int]) -> None:
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                return
            if self.clock() - sub.last_seen > self.timeout:
                del self.subs[addr]
                return
            params = sub.params
            capture_args: dict[str, Any] = {"monitor": params["monitor"], "width": params["width"],
                                            "quality": params["quality"]}
            crop = params["crop"]
            if crop is not None:
                capture_args.update({"crop_x": crop[0], "crop_y": crop[1],
                                     "crop_width": crop[2], "crop_height": crop[3]})
        try:
            jpeg = self.capture(**capture_args)
        except Exception as exc:  # capture failures should not kill the loop
            LOGGER.warning("screen-udp capture failed: %s", exc)
            with self.lock:
                sub = self.subs.get(addr)
                if sub is not None:
                    sub.next_due = self.clock() + min(1.0, 1.0 / max(1, params["fps"]))
            return
        if not jpeg:
            with self.lock:
                sub = self.subs.get(addr)
                if sub is not None:
                    sub.next_due = self.clock() + min(1.0, 1.0 / max(1, params["fps"]))
            return
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                return
            sub.frame_id = (sub.frame_id + 1) & 0xFFFFFFFF
            frame_id = sub.frame_id
        try:
            packets = fragment_frame(frame_id, jpeg, self.max_chunk)
        except ValueError as exc:
            LOGGER.warning("screen-udp frame rejected: %s", exc)
            with self.lock:
                sub = self.subs.get(addr)
                if sub is not None:
                    sub.next_due = self.clock() + min(1.0, 1.0 / max(1, params["fps"]))
            return
        sock = self.socket
        if sock is None:
            return
        for packet in packets:
            if not self.running:
                return
            try:
                sock.sendto(packet, addr)
            except OSError:
                break
        now = self.clock()
        with self.lock:
            sub = self.subs.get(addr)
            if sub is not None:
                # Fixed 1/fps cadence; when a capture overruns its slot, skip
                # the missed slots instead of accumulating a backlog.
                period = 1.0 / max(1, params["fps"])
                sub.next_due = max(sub.next_due + period, now)
