# SPDX-License-Identifier: Apache-2.0
"""Opaque encrypted cold storage for the phone cache offload feature.

The phone does the cryptography: every offloaded file is sealed with
AES-256-GCM under a random one-off data key, and that data key is wrapped by
a non-exportable Android Keystore key before it is written to the phone's
local index.  Only ciphertext travels here.  This module is deliberately
"dumb": it persists opaque blobs plus a small JSON index (id, name, size,
added, lastAccessed) and never sees a key or a byte of plaintext.
"""
from __future__ import annotations

import hashlib
import io
import json
import mmap
import os
from pathlib import Path
import re
import secrets
import threading
import time
from typing import Any, BinaryIO

ID_RE = re.compile(r"^[0-9a-f]{32}$")
CHUNK = 1024 * 1024
DEFAULT_MAX_FILE = 200 * 1024 * 1024
DEFAULT_QUOTA = 8 * 1024 * 1024 * 1024


class ColdStoreError(Exception):
    """A cold-storage failure that maps directly to a JSON error + HTTP status."""

    def __init__(self, code: str, message: str = "", status: int = 400) -> None:
        super().__init__(message or code)
        self.code = code
        self.message = message or code
        self.status = status


def clean_name(value: Any) -> str:
    """Return a display name (never a path) or raise for an unusable one."""
    name = str(value or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    name = "".join(ch for ch in name if ord(ch) >= 32 and ch != "\x7f")
    if not name or name in {".", ".."}:
        raise ColdStoreError("invalid_name", "A file name is required")
    if len(name) > 255:
        raise ColdStoreError("invalid_name", "File name is longer than 255 characters")
    return name


def _number(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return fallback


class BoundedReader:
    """Expose exactly ``length`` bytes of an already-positioned stream.

    Used to stream one multipart part (or a raw request body) straight into
    :meth:`ColdStore.put_stream` without buffering it in memory.
    """

    def __init__(self, stream: BinaryIO, length: int) -> None:
        self.stream = stream
        self.remaining = int(length)

    def read(self, size: int = -1) -> bytes:
        if self.remaining <= 0:
            return b""
        if size is None or size < 0 or size > self.remaining:
            size = self.remaining
        data = self.stream.read(size)
        self.remaining -= len(data)
        return data


class ColdStore:
    """Ciphertext blob store with a JSON index and a byte quota."""

    def __init__(self, root: Path, *, max_file: int = DEFAULT_MAX_FILE, quota: int = DEFAULT_QUOTA) -> None:
        self.root = Path(root)
        self.blobs = self.root / "blobs"
        self.index_path = self.root / "index.json"
        self.max_file = int(max_file)
        self.quota = int(quota)
        self._lock = threading.RLock()
        self._items: dict[str, dict[str, Any]] = {}
        self._reserved = 0
        self.blobs.mkdir(parents=True, exist_ok=True)
        self._load()

    # ------------------------------------------------------------------ index
    def _load(self) -> None:
        with self._lock:
            rows: Any = []
            try:
                rows = json.loads(self.index_path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                rows = []
            except (OSError, ValueError):
                # Keep the broken index for inspection instead of silently
                # losing its names; start a fresh one (orphan blobs are left
                # on disk untouched).
                try:
                    self.index_path.replace(self.index_path.with_name(
                        f"{self.index_path.name}.corrupt-{int(time.time())}"))
                except OSError:
                    pass
            if isinstance(rows, dict):
                rows = rows.get("items", [])
            items: dict[str, dict[str, Any]] = {}
            for row in rows if isinstance(rows, list) else []:
                if not isinstance(row, dict):
                    continue
                item_id = str(row.get("id", ""))
                if not ID_RE.fullmatch(item_id):
                    continue
                blob = self.blobs / item_id
                try:
                    cipher_size = blob.stat().st_size
                except OSError:
                    continue
                items[item_id] = {
                    "id": item_id,
                    "name": str(row.get("name") or item_id)[:255],
                    "size": int(_number(row.get("size"), cipher_size)),
                    "added": _number(row.get("added"), 0.0),
                    "lastAccessed": _number(row.get("lastAccessed"), 0.0),
                    "cipherSize": cipher_size,
                    "sha256": str(row.get("sha256") or ""),
                }
            self._items = items
            self._save()

    def _save(self) -> None:
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            temporary = self.index_path.with_name(self.index_path.name + ".tmp")
            temporary.write_text(json.dumps(list(self._items.values()), ensure_ascii=False, separators=(",", ":")),
                                 encoding="utf-8")
            os.replace(temporary, self.index_path)

    def _used(self) -> int:
        return sum(int(item.get("cipherSize", 0)) for item in self._items.values())

    @staticmethod
    def _check_id(item_id: str) -> None:
        if not isinstance(item_id, str) or not ID_RE.fullmatch(item_id):
            raise ColdStoreError("invalid_id", "Invalid cold item id")

    # ---------------------------------------------------------------- queries
    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"files": len(self._items), "used": self._used(), "reserved": self._reserved,
                    "quota": self.quota, "maxFile": self.max_file}

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = [dict(item) for item in self._items.values()]
        return sorted(rows, key=lambda row: row["added"], reverse=True)

    def get(self, item_id: str) -> dict[str, Any]:
        self._check_id(item_id)
        with self._lock:
            item = self._items.get(item_id)
            if item is None:
                raise ColdStoreError("not_found", "Cold item not found", 404)
            return dict(item)

    def blob(self, item_id: str) -> Path:
        self.get(item_id)
        return self.blobs / item_id

    def touch(self, item_id: str) -> dict[str, Any]:
        """Record a retrieval: bump lastAccessed and persist the index."""
        self._check_id(item_id)
        with self._lock:
            item = self._items.get(item_id)
            if item is None:
                raise ColdStoreError("not_found", "Cold item not found", 404)
            item["lastAccessed"] = round(time.time(), 3)
            self._save()
            return dict(item)

    # ------------------------------------------------------------------ writes
    def put(self, name: str, data: bytes | bytearray, *, size: int | None = None) -> dict[str, Any]:
        payload = bytes(data)
        return self.put_stream(name, io.BytesIO(payload), len(payload), size=size)

    def put_stream(self, name: str, stream: BinaryIO, length: int, *, size: int | None = None) -> dict[str, Any]:
        """Store exactly ``length`` ciphertext bytes read from ``stream``.

        ``size`` is the client-declared original (plaintext) length; it is
        only bookkeeping for display and defaults to the stored length.
        """
        name = clean_name(name)
        if isinstance(length, bool) or not isinstance(length, int):
            raise ColdStoreError("invalid_size", "Invalid content length")
        if length < 0:
            raise ColdStoreError("invalid_size", "Content length must not be negative")
        if length > self.max_file:
            raise ColdStoreError("too_large", f"File exceeds the {self.max_file} byte limit", 413)
        if size is None:
            plain_size = length
        else:
            try:
                plain_size = int(size)
            except (TypeError, ValueError) as exc:
                raise ColdStoreError("invalid_size", "size must be an integer") from exc
            if plain_size < 0 or plain_size > self.max_file:
                raise ColdStoreError("invalid_size", "size is out of range")
        with self._lock:
            if self._used() + self._reserved + length > self.quota:
                raise ColdStoreError("quota_exceeded", "Cold storage quota exceeded", 413)
            self._reserved += length
        temporary = self.blobs / f".incoming-{secrets.token_hex(8)}.tmp"
        try:
            digest = hashlib.sha256()
            remaining = length
            with temporary.open("wb") as handle:
                while remaining:
                    chunk = stream.read(min(CHUNK, remaining))
                    if not chunk:
                        raise ColdStoreError("incomplete_body", "Request ended before Content-Length", 400)
                    handle.write(chunk)
                    digest.update(chunk)
                    remaining -= len(chunk)
            with self._lock:
                item_id = secrets.token_hex(16)
                while item_id in self._items:
                    item_id = secrets.token_hex(16)
                os.replace(temporary, self.blobs / item_id)
                item = {"id": item_id, "name": name, "size": plain_size,
                        "added": round(time.time(), 3), "lastAccessed": 0.0,
                        "cipherSize": length, "sha256": digest.hexdigest()}
                self._items[item_id] = item
                self._save()
            return dict(item)
        except BaseException:
            try:
                temporary.unlink()
            except OSError:
                pass
            raise
        finally:
            with self._lock:
                self._reserved -= length

    def delete(self, item_id: str) -> dict[str, Any]:
        self._check_id(item_id)
        with self._lock:
            item = self._items.pop(item_id, None)
            if item is None:
                raise ColdStoreError("not_found", "Cold item not found", 404)
            try:
                (self.blobs / item_id).unlink(missing_ok=True)
            except OSError as exc:
                self._items[item_id] = item
                raise ColdStoreError("busy", "Cold item is being read", 409) from exc
            self._save()
            return dict(item)


def parse_multipart(path: Path, boundary: str) -> tuple[dict[str, str], dict[str, Any] | None]:
    """Locate small text fields and the single binary ``data`` part.

    The binary part is returned as byte offsets into ``path`` so the caller can
    stream it straight into :meth:`ColdStore.put_stream`; a 200 MB upload never
    sits in memory (the file is only mmap'ed for boundary scanning).
    """
    delimiter = b"--" + boundary.encode("latin-1")
    fields: dict[str, str] = {}
    data_part: dict[str, Any] | None = None
    try:
        handle = path.open("rb")
    except OSError as exc:
        raise ColdStoreError("invalid_multipart", "Multipart body is unavailable") from exc
    with handle:
        data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
        try:
            pos = data.find(delimiter)
            if pos < 0:
                raise ColdStoreError("invalid_multipart", "Multipart boundary not found")
            pos += len(delimiter)
            while True:
                if data[pos:pos + 2] == b"--":
                    break
                if data[pos:pos + 2] != b"\r\n":
                    raise ColdStoreError("invalid_multipart", "Malformed multipart boundary")
                pos += 2
                header_end = data.find(b"\r\n\r\n", pos)
                if header_end < 0:
                    raise ColdStoreError("invalid_multipart", "Malformed multipart headers")
                headers = bytes(data[pos:header_end]).decode("utf-8", "replace")
                pos = header_end + 4
                next_boundary = data.find(b"\r\n" + delimiter, pos)
                if next_boundary < 0:
                    raise ColdStoreError("invalid_multipart", "Unterminated multipart part")
                start, end = pos, next_boundary
                disposition = ""
                for line in headers.split("\r\n"):
                    if line.lower().startswith("content-disposition:"):
                        disposition = line.split(":", 1)[1]
                match = re.search(r'(?:^|;)\s*name="([^"]*)"', disposition) \
                    or re.search(r"(?:^|;)\s*name=([^;\s]+)", disposition)
                name = match.group(1) if match else ""
                filename_match = re.search(r'filename="([^"]*)"', disposition)
                if name == "data" or filename_match:
                    if data_part is not None:
                        raise ColdStoreError("invalid_multipart", "More than one data part")
                    data_part = {"name": name, "filename": filename_match.group(1) if filename_match else "",
                                 "start": start, "end": end}
                elif name:
                    if end - start > CHUNK:
                        raise ColdStoreError("invalid_multipart", "Text field is too large")
                    fields[name] = bytes(data[start:end]).decode("utf-8", "replace")
                pos = next_boundary + 2 + len(delimiter)
        finally:
            data.close()
    return fields, data_part
