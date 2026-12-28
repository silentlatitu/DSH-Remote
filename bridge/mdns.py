# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import ipaddress
import socket
import struct
import threading


SERVICE = "_dsh-remote._tcp.local"


def _name(value: str) -> bytes:
    return b"".join(bytes([len(part)]) + part.encode("ascii") for part in value.rstrip(".").split(".")) + b"\0"


def _read_name(packet: bytes, offset: int) -> tuple[str, int]:
    parts = []
    while offset < len(packet):
        length = packet[offset]
        offset += 1
        if length == 0:
            break
        if length & 0xC0 == 0xC0:
            offset += 1
            break
        parts.append(packet[offset:offset + length].decode("ascii", "replace"))
        offset += length
    return ".".join(parts), offset


def response(query: bytes, hostname: str, port: int, address: str, version: str) -> bytes:
    if len(query) < 12:
        return b""
    query_id, flags, questions, _, _, _ = struct.unpack(">HHHHHH", query[:12])
    if not questions or flags & 0x8000:
        return b""
    qname, offset = _read_name(query, 12)
    if offset + 4 > len(query):
        return b""
    question = query[12:offset + 4]
    instance = "DSH Remote." + SERVICE
    records = []
    def record(name: str, kind: int, data: bytes) -> None:
        records.append(_name(name) + struct.pack(">HHIH", kind, 1, 120, len(data)) + data)
    if qname == SERVICE:
        record(SERVICE, 12, _name(instance))
        record(instance, 33, struct.pack(">HHH", 0, 0, port) + _name(hostname))
        record(instance, 16, f"version={version}".encode() and bytes([len(f"version={version}")]) + f"version={version}".encode())
    if qname == hostname:
        record(hostname, 1, ipaddress.ip_address(address).packed)
    if not records:
        return b""
    return struct.pack(">HHHHHH", query_id, 0x8400, 1, len(records), 0, 0) + question + b"".join(records)


class MdnsResponder:
    def __init__(self, hostname: str, port: int, address: str, version: str, listen_port: int = 5353) -> None:
        self.hostname = hostname.rstrip(".") + ".local"
        self.port = port
        self.address = address
        self.version = version
        self.listen_port = listen_port
        self.socket: socket.socket | None = None
        self.thread: threading.Thread | None = None
        self.running = False

    def start(self) -> None:
        if self.running:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", self.listen_port))
        try:
            membership = ipaddress.ip_address("224.0.0.251").packed + socket.inet_aton("0.0.0.0")
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, membership)
        except OSError:
            pass
        sock.settimeout(.5)
        self.socket = sock
        self.running = True
        self.thread = threading.Thread(target=self._run, name="mdns", daemon=True)
        self.thread.start()

    def _run(self) -> None:
        while self.running and self.socket:
            try:
                packet, source = self.socket.recvfrom(9000)
                reply = response(packet, self.hostname, self.port, self.address, self.version)
                if reply:
                    self.socket.sendto(reply, source)
            except socket.timeout:
                continue
            except OSError:
                break

    def stop(self) -> None:
        self.running = False
        if self.socket:
            self.socket.close()
            self.socket = None
        if self.thread:
            self.thread.join(timeout=1)
            self.thread = None
