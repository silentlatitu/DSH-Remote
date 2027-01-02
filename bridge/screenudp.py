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

When the native module is available, :class:`ScreenUdp` starts one persistent
``dsh-remote-native capture-loop`` child process per distinct capture request
(monitor, width, quality, crop). The native loop keeps its GDI/GDI+ objects
alive and writes ``u32 LE length + JPEG`` records to stdout; this module reads
them on a daemon thread, keeps only the latest frame and shares it between
subscribers. Every emitted frame is still fragmented into the same ``DSHS``
datagrams, so the wire protocol is unchanged. Without the native loop the old
one-shot ``capture`` callback is used for every frame.
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
import socket
import struct
import subprocess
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
CREATE_NO_WINDOW = 0x08000000

LOGGER = logging.getLogger("bridge.screenudp")


def _debug(message: str) -> None:
    """Temporary diagnostics for the persistent capture loop."""
    path = os.environ.get("DSH_SCREEN_DEBUG")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(f"{time.time():.3f} {message}\n")
    except OSError:
        pass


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


def capture_args(params: dict[str, Any]) -> dict[str, Any]:
    """Keyword arguments for the one-shot capture callback / loop factory."""
    args: dict[str, Any] = {"monitor": params["monitor"], "width": params["width"],
                            "quality": params["quality"]}
    crop = params["crop"]
    if crop is not None:
        args.update({"crop_x": crop[0], "crop_y": crop[1], "crop_width": crop[2],
                     "crop_height": crop[3]})
    return args


class CaptureLoop:
    """Persistent native capture child process (``capture-loop``).

    The process writes records of ``u32 little-endian length`` followed by the
    JPEG bytes to stdout and accepts control lines on stdin (``fps N``,
    ``x y src_w src_h out_w out_h quality fps``, ``quit``). A daemon thread
    keeps only the latest frame so a slow subscriber can never build a backlog.
    """

    def __init__(self, command: list[str], on_frame: Callable[[], None] | None = None) -> None:
        self.command = list(command)
        self.on_frame = on_frame
        self.process: subprocess.Popen[bytes] | None = None
        self._stdin: Any = None
        self._thread: threading.Thread | None = None
        self.lock = threading.Lock()
        self._latest: tuple[int, bytes] | None = None
        self._seq = 0
        self._done = False
        self._ever_frame = False
        self._closing = False
        self.error: str | None = None

    def start(self) -> None:
        flags = CREATE_NO_WINDOW if os.name == "nt" else 0
        stderr: Any = subprocess.DEVNULL
        debug_path = os.environ.get("DSH_SCREEN_DEBUG")
        if debug_path:
            try:
                stderr = open(debug_path + ".native-stderr.log", "ab")
            except OSError:
                stderr = subprocess.DEVNULL
        self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=stderr, creationflags=flags)
        self._stdin = self.process.stdin
        self._thread = threading.Thread(target=self._read_loop, name="screen-capture-loop", daemon=True)
        self._thread.start()

    def _read_loop(self) -> None:
        stdout = self.process.stdout if self.process is not None else None
        try:
            while stdout is not None and not self._closing:
                header = stdout.read(4)
                if not header or len(header) < 4:
                    break
                (length,) = struct.unpack("<I", header)
                if length == 0 or length > MAX_FRAME_BYTES:
                    self.error = f"invalid capture-loop frame length {length}"
                    break
                payload = stdout.read(length)
                if not payload or len(payload) != length:
                    break
                if not payload.startswith(b"\xff\xd8"):
                    self.error = "capture-loop produced a non-JPEG frame"
                    break
                with self.lock:
                    self._seq += 1
                    self._latest = (self._seq, payload)
                    self._ever_frame = True
                callback = self.on_frame
                if callback is not None:
                    try:
                        callback()
                    except Exception:  # a wake-up callback must never kill the reader
                        pass
        except (OSError, ValueError) as exc:
            self.error = str(exc)
        finally:
            with self.lock:
                self._done = True

    def latest(self) -> tuple[int, bytes] | None:
        with self.lock:
            return self._latest

    def alive(self) -> bool:
        with self.lock:
            return not self._done

    def produced(self) -> bool:
        with self.lock:
            return self._ever_frame

    def send(self, line: str) -> bool:
        stdin = self._stdin
        if stdin is None:
            return False
        try:
            stdin.write((line.rstrip("\n") + "\n").encode("ascii"))
            stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def close(self) -> None:
        self._closing = True
        process = self.process
        stdin = self._stdin
        if stdin is not None:
            try:
                stdin.write(b"quit\n")
                stdin.flush()
            except (OSError, ValueError):
                pass
            try:
                stdin.close()
            except (OSError, ValueError):
                pass
        if process is not None:
            try:
                process.wait(timeout=0.6)
            except subprocess.TimeoutExpired:
                try:
                    process.kill()
                except OSError:
                    pass
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    pass
            try:
                if process.stdout is not None:
                    process.stdout.close()
            except (OSError, ValueError):
                pass
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=1.0)


class _Subscriber:
    __slots__ = ("addr", "params", "last_seen", "next_due", "frame_id", "group_key", "last_seq")

    def __init__(self, addr: tuple[str, int], params: dict[str, Any], now: float) -> None:
        self.addr = addr
        self.params = params
        self.last_seen = now
        self.next_due = now
        self.frame_id = 0
        self.group_key: tuple[Any, ...] | None = None
        self.last_seq = 0


class _CaptureGroup:
    __slots__ = ("loop", "fps")

    def __init__(self, loop: CaptureLoop, fps: int) -> None:
        self.loop = loop
        self.fps = fps


class ScreenUdp:
    """Receive subscriptions and push captioned JPEG frames over UDP."""

    def __init__(self, port: int, capture: Callable[..., bytes], authenticate: Callable[[str], str],
                 allow: Callable[[str], bool] | None = None, timeout: float = SUBSCRIBE_TIMEOUT,
                 clock: Callable[[], float] = time.monotonic, max_chunk: int = MAX_CHUNK,
                 capture_loop: Callable[..., list[str] | None] | None = None) -> None:
        self.port = int(port)
        self.capture = capture
        # Optional factory: given the capture parameters (plus fps) it returns
        # the argv of a persistent ``capture-loop`` process, or None when the
        # native loop is unavailable (then the one-shot callback is used).
        self.capture_loop = capture_loop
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
        self.groups: dict[tuple[Any, ...], _CaptureGroup] = {}
        self.stream_broken = False
        self._frame_event = threading.Event()
        self._next_spawn_at = 0.0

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
        for key in list(self.groups):
            self._close_group(key)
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
            self._frame_event.clear()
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
            if self.streams_enabled():
                self._reconcile_streams()
            waiting = False
            for addr in due:
                if not self.running:
                    return
                outcome = self._deliver(addr)
                if outcome == "wait":
                    waiting = True
            if waiting:
                # A subscriber is due but its shared capture loop has not
                # produced a newer frame yet. The loop's reader thread sets
                # this event as soon as one arrives.
                self._frame_event.wait(0.05)
                continue
            if due:
                continue
            if nearest is None:
                wait = 0.05
            else:
                wait = max(0.0, min(0.05, nearest - self.clock()))
            if wait <= 0:
                wait = 0.001
            self._stop.wait(wait)

    def streams_enabled(self) -> bool:
        return self.capture_loop is not None and not self.stream_broken

    @staticmethod
    def _group_key(params: dict[str, Any]) -> tuple[Any, ...]:
        return (params["monitor"], params["width"], params["quality"], params["crop"])

    def _deliver(self, addr: tuple[str, int]) -> str:
        """Send the newest available frame to one due subscriber."""
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                return "skip"
            params = sub.params
            key = self._group_key(params)
            group = self.groups.get(key) if sub.group_key == key else None
            last_seq = sub.last_seq
        _debug(f"deliver {addr} key={key} group={group is not None} last_seq={last_seq}")
        if group is not None:
            snapshot = group.loop.latest()
            _debug(f"  latest={None if snapshot is None else snapshot[0]}")
            if snapshot is None or snapshot[0] == last_seq:
                # Only the latest frame is kept: wait for the capture loop
                # instead of re-sending (or re-capturing) an old frame.
                return "wait"
            seq, jpeg = snapshot
            self._send_stream_frame(addr, jpeg, seq, params)
            return "sent"
        # No native loop for this request: the old one-shot capture path.
        self._send_frame(addr)
        return "sent"

    def _start_group(self, key: tuple[Any, ...], params: dict[str, Any], fps: int) -> None:
        factory = self.capture_loop
        if factory is None or self.stream_broken:
            return
        try:
            command = factory(**capture_args(params), fps=fps)
        except Exception:
            LOGGER.exception("screen-udp capture loop factory failed")
            command = None
        if not command:
            self.stream_broken = True
            _debug(f"start_group {key}: factory returned no command -> stream_broken")
            return
        loop = CaptureLoop(list(command), on_frame=self._frame_event.set)
        try:
            loop.start()
        except OSError as exc:
            LOGGER.warning("screen-udp capture loop could not start: %s", exc)
            self.stream_broken = True
            _debug(f"start_group {key}: start failed {exc!r} -> stream_broken")
            return
        self.groups[key] = _CaptureGroup(loop, fps)
        _debug(f"start_group {key} fps={fps} pid={loop.process.pid if loop.process else None} cmd={command}")

    def _close_group(self, key: tuple[Any, ...]) -> None:
        group = self.groups.pop(key, None)
        if group is not None:
            _debug(f"close_group {key} alive={group.loop.alive()} produced={group.loop.produced()} error={group.loop.error}")
            try:
                group.loop.close()
            except Exception:
                LOGGER.exception("screen-udp capture loop shutdown failed")
        with self.lock:
            for sub in self.subs.values():
                if sub.group_key == key:
                    sub.group_key = None
                    sub.last_seq = 0

    def _reconcile_streams(self) -> None:
        """Keep one persistent capture loop per distinct capture request.

        Called from the send thread only. Subscribers with the same monitor,
        width, quality and crop share the loop's latest frame; the highest fps
        they request drives the loop's pacing. Geometry changes start a new
        loop, fps changes are sent to the running loop as a control line.
        """
        with self.lock:
            subscribers = [(addr, sub, dict(sub.params)) for addr, sub in self.subs.items()]
        wanted: dict[tuple[Any, ...], dict[str, Any]] = {}
        for _addr, _sub, params in subscribers:
            key = self._group_key(params)
            entry = wanted.get(key)
            if entry is None:
                wanted[key] = {"params": params, "fps": params["fps"]}
            elif params["fps"] > entry["fps"]:
                entry["fps"] = params["fps"]
        for key in list(self.groups):
            if key not in wanted:
                self._close_group(key)
        for key, entry in wanted.items():
            group = self.groups.get(key)
            if group is None:
                continue
            if not group.loop.alive():
                produced = group.loop.produced()
                reason = group.loop.error
                self._close_group(key)
                if not produced:
                    _debug(f"dead group {key} before first frame error={reason} -> retry later")
                    LOGGER.warning("screen-udp capture loop exited before its first frame (%s); "
                                   "falling back to one-shot capture and retrying shortly", reason)
                else:
                    LOGGER.warning("screen-udp capture loop exited (%s); restarting shortly", reason)
                # Either way a transient capture-loop failure is retried after
                # a short backoff; until then subscribers stay on the one-shot
                # capture path instead of losing the native stream forever.
                self._next_spawn_at = self.clock() + 1.0
                _debug(f"dead group {key} error={reason} -> respawn at {self._next_spawn_at}")
                continue
            if entry["fps"] != group.fps and group.loop.send(f"fps {entry['fps']}"):
                group.fps = entry["fps"]
        now = self.clock()
        _debug(f"reconcile wanted={list(wanted)} groups={list(self.groups)} broken={self.stream_broken} spawn_at={self._next_spawn_at} now={now}")
        if now >= self._next_spawn_at:
            for key, entry in wanted.items():
                if key not in self.groups and not self.stream_broken:
                    self._start_group(key, entry["params"], entry["fps"])
        for _addr, sub, params in subscribers:
            key = self._group_key(params)
            attached = key if key in self.groups else None
            if sub.group_key != attached:
                sub.group_key = attached
                sub.last_seq = 0

    def _send_stream_frame(self, addr: tuple[str, int], jpeg: bytes, seq: int,
                           params: dict[str, Any]) -> None:
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                return
            sub.frame_id = (sub.frame_id + 1) & 0xFFFFFFFF
            frame_id = sub.frame_id
            # Fixed 1/fps cadence; when a frame overruns its slot, skip the
            # missed slots instead of accumulating a backlog.
            period = 1.0 / max(1, params["fps"])
            sub.next_due = max(sub.next_due + period, self.clock())
            sub.last_seq = seq
        try:
            packets = fragment_frame(frame_id, jpeg, self.max_chunk)
        except ValueError as exc:
            LOGGER.warning("screen-udp frame rejected: %s", exc)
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

    def _send_frame(self, addr: tuple[str, int]) -> None:
        with self.lock:
            sub = self.subs.get(addr)
            if sub is None:
                return
            if self.clock() - sub.last_seen > self.timeout:
                del self.subs[addr]
                return
            params = sub.params
            one_shot_args = capture_args(params)
        try:
            jpeg = self.capture(**one_shot_args)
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
