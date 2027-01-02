# SPDX-License-Identifier: Apache-2.0
"""Encrypted cold storage: opaque blob store + /api/cold/* routes.

The bridge never encrypts or decrypts anything; these tests therefore upload
arbitrary "ciphertext" bytes and check they come back byte-for-byte, that the
JSON index tracks metadata/lastAccessed, and that size/quota/auth rules hold.
"""
from __future__ import annotations

import base64
import http.client
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest

if "DSH_DATA_DIR" not in os.environ:
    # Standalone run: keep bridge import side effects inside a throwaway dir.
    # (test_bridge.py sets these first during `unittest discover`.)
    _runtime = tempfile.TemporaryDirectory(prefix="dsh-remote-cold-tests-")
    os.environ["DSH_DATA_DIR"] = str(Path(_runtime.name) / "data")
    os.environ["DSH_CACHE_DIR"] = str(Path(_runtime.name) / "cache")
    os.environ["DSH_LOG_FILE"] = str(Path(_runtime.name) / "bridge.log")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import coldstore
import bridge


def make_multipart(boundary: str, fields: dict[str, str], data: bytes,
                   field: str = "data", filename: str = "") -> bytes:
    chunks = []
    for name, value in fields.items():
        chunks.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode("utf-8"))
    disposition = f'form-data; name="{field}"' + (f'; filename="{filename}"' if filename else "")
    chunks.append(f"--{boundary}\r\nContent-Disposition: {disposition}\r\n"
                  f"Content-Type: application/octet-stream\r\n\r\n".encode("utf-8"))
    chunks.append(data)
    chunks.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(chunks)


class ColdStoreUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "cold"
        self.store = coldstore.ColdStore(self.root, max_file=4096, quota=6000)

    def test_put_list_touch_get_delete_roundtrip(self) -> None:
        payload = b"\x00opaque ciphertext\xff" * 20
        item = self.store.put("报告.pdf", payload, size=len(payload) - 16)
        self.assertRegex(item["id"], r"^[0-9a-f]{32}$")
        self.assertEqual(item["name"], "报告.pdf")
        self.assertEqual(item["size"], len(payload) - 16)
        self.assertEqual(item["cipherSize"], len(payload))
        self.assertEqual(item["lastAccessed"], 0)
        self.assertEqual(item["sha256"], hashlib_sha256(payload))
        self.assertGreater(item["added"], 1_600_000_000)
        self.assertEqual(self.store.blob(item["id"]).read_bytes(), payload)
        self.assertEqual(self.store.get(item["id"])["name"], "报告.pdf")
        self.assertEqual(self.store.stats()["used"], len(payload))

        touched = self.store.touch(item["id"])
        self.assertGreater(touched["lastAccessed"], 0)
        self.assertEqual([row["id"] for row in self.store.list()], [item["id"]])

        removed = self.store.delete(item["id"])
        self.assertEqual(removed["id"], item["id"])
        self.assertFalse((self.store.blobs / item["id"]).exists())
        self.assertEqual(self.store.list(), [])
        self.assertEqual(self.store.stats()["used"], 0)
        with self.assertRaises(coldstore.ColdStoreError) as caught:
            self.store.get(item["id"])
        self.assertEqual(caught.exception.status, 404)

    def test_index_is_json_list_with_required_fields(self) -> None:
        item = self.store.put("a.bin", b"abc")
        raw = json.loads((self.root / "index.json").read_text(encoding="utf-8"))
        self.assertIsInstance(raw, list)
        row = raw[0]
        for key in ("id", "name", "size", "added", "lastAccessed"):
            self.assertIn(key, row, key)
        self.assertEqual(row["id"], item["id"])
        self.assertEqual(row["size"], 3)
        self.assertEqual(row["lastAccessed"], 0)

    def test_index_and_blobs_survive_restart(self) -> None:
        item = self.store.put("persist.bin", b"persist-me")
        self.store.touch(item["id"])
        reopened = coldstore.ColdStore(self.root, max_file=4096, quota=6000)
        row = reopened.get(item["id"])
        self.assertEqual(row["name"], "persist.bin")
        self.assertGreater(row["lastAccessed"], 0)
        self.assertEqual(reopened.blob(item["id"]).read_bytes(), b"persist-me")

    def test_missing_or_corrupt_index_does_not_crash(self) -> None:
        item = self.store.put("keep.bin", b"keep")
        blob = self.store.blobs / item["id"]
        (self.root / "index.json").write_text("{not json", encoding="utf-8")
        recovered = coldstore.ColdStore(self.root, max_file=4096, quota=6000)
        self.assertEqual(recovered.list(), [])
        self.assertTrue(blob.exists(), "orphan blobs must not be deleted silently")
        self.assertTrue(any(p.name.startswith("index.json.corrupt-") for p in self.root.iterdir()))
        # a missing blob drops its stale index entry on load
        fresh = coldstore.ColdStore(Path(self._tmp.name) / "fresh", max_file=4096, quota=6000)
        kept = fresh.put("gone.bin", b"gone")
        (fresh.blobs / kept["id"]).unlink()
        self.assertEqual(coldstore.ColdStore(Path(self._tmp.name) / "fresh").list(), [])

    def test_per_file_and_quota_limits(self) -> None:
        with self.assertRaises(coldstore.ColdStoreError) as too_big:
            self.store.put("big.bin", b"x" * 4097)
        self.assertEqual(too_big.exception.code, "too_large")
        self.assertEqual(too_big.exception.status, 413)
        first = self.store.put("first.bin", b"a" * 4000)
        with self.assertRaises(coldstore.ColdStoreError) as quota:
            self.store.put("second.bin", b"b" * 2001)
        self.assertEqual(quota.exception.code, "quota_exceeded")
        self.assertEqual(self.store.stats()["used"], 4000)
        # deleting frees quota again
        self.store.delete(first["id"])
        self.store.put("second.bin", b"b" * 2001)
        self.assertEqual(self.store.stats()["used"], 2001)

    def test_invalid_names_and_ids_are_rejected(self) -> None:
        for name in ("", "   ", "/", "\\", ".", ".."):
            with self.assertRaises(coldstore.ColdStoreError, msg=name):
                self.store.put(name, b"data")
        self.assertEqual(self.store.put("../../etc/passwd", b"data")["name"], "passwd")
        self.assertEqual(self.store.put("C:\\Users\\x\\photo.jpg", b"data")["name"], "photo.jpg")
        self.assertEqual(self.store.put("\x00bad", b"data")["name"], "bad")
        for bad in ("", "abc", "ABCDEF", "../" + "0" * 29):
            with self.assertRaises(coldstore.ColdStoreError):
                self.store.get(bad)
            with self.assertRaises(coldstore.ColdStoreError):
                self.store.delete(bad)
        with self.assertRaises(coldstore.ColdStoreError) as missing:
            self.store.delete("0" * 32)
        self.assertEqual(missing.exception.status, 404)

    def test_stream_put_does_not_trust_a_short_stream(self) -> None:
        import io
        with self.assertRaises(coldstore.ColdStoreError) as caught:
            self.store.put_stream("short.bin", io.BytesIO(b"only-5"), 10)
        self.assertEqual(caught.exception.code, "incomplete_body")
        self.assertEqual(self.store.list(), [])
        self.assertEqual(self.store.stats()["used"], 0)
        self.assertEqual(self.store.stats()["reserved"], 0)
        self.assertEqual([p.name for p in self.store.blobs.iterdir()], [])

    def test_reservations_prevent_quota_overcommit(self) -> None:
        # Claim 3500 bytes but never finish: the reservation still counts while
        # outstanding, so a concurrent 3000-byte put must be rejected.
        release = threading.Event()
        blocked = threading.Event()

        class BlockingReader:
            def __init__(self) -> None:
                self.calls = 0

            def read(self, size: int = -1) -> bytes:
                self.calls += 1
                if self.calls == 1:
                    return b"x" * 2000
                blocked.set()
                release.wait(5)
                return b""

        errors: list[coldstore.ColdStoreError] = []

        def upload() -> None:
            try:
                self.store.put_stream("slow.bin", BlockingReader(), 3500)
            except coldstore.ColdStoreError as exc:
                errors.append(exc)

        thread = threading.Thread(target=upload)
        thread.start()
        try:
            self.assertTrue(blocked.wait(3), "upload never blocked on its second read")
            self.assertEqual(self.store._reserved, 3500)
            with self.assertRaises(coldstore.ColdStoreError) as quota:
                self.store.put("over.bin", b"z" * 3000)
            self.assertEqual(quota.exception.code, "quota_exceeded")
        finally:
            release.set()
            thread.join(5)
        self.assertEqual([error.code for error in errors], ["incomplete_body"])
        self.assertEqual(self.store.stats()["reserved"], 0)
        self.assertEqual(self.store.list(), [])
        self.assertEqual([p.name for p in self.store.blobs.iterdir()], [])


def hashlib_sha256(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


class ColdStoreHttpTests(unittest.TestCase):
    TOKEN = "0123456789abcdef"

    @classmethod
    def setUpClass(cls) -> None:
        cls._runtime = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._runtime.cleanup)
        cls.store = coldstore.ColdStore(Path(cls._runtime.name) / "cold", max_file=4096, quota=6000)
        cls._saved = (bridge.COLDSTORE, bridge.TOKEN, bridge.SECURITY.master_token)
        bridge.COLDSTORE = cls.store
        bridge.TOKEN = cls.TOKEN
        bridge.SECURITY.master_token = bridge.TOKEN
        bridge.LIMITER = bridge.RateLimiter()
        cls.server = bridge.BridgeServer(("127.0.0.1", 0), bridge.Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.addClassCleanup(cls._restore)

    @classmethod
    def _restore(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        bridge.COLDSTORE, bridge.TOKEN, bridge.SECURITY.master_token = cls._saved

    def setUp(self) -> None:
        bridge.LIMITER = bridge.RateLimiter()
        for item in list(self.store.list()):
            self.store.delete(item["id"])

    def http(self, method: str, path: str, body: bytes | None = None,
             headers: dict[str, str] | None = None, token: str | None = TOKEN):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=15)
        sent = dict(headers or {})
        if token is not None:
            sent["X-Bridge-Token"] = token
        connection.request(method, path, body=body, headers=sent)
        response = connection.getresponse()
        data = response.read()
        status = response.status
        response_headers = {key.lower(): value for key, value in response.getheaders()}
        connection.close()
        return status, data, response_headers

    def put_json(self, name: str, data: bytes, *, size: int | None = None, token: str = TOKEN,
                 extra: dict | None = None):
        payload = {"name": name, "data": base64.b64encode(data).decode("ascii")}
        if size is not None:
            payload["size"] = size
        if extra:
            payload.update(extra)
        return self.http("POST", "/api/cold/put", json.dumps(payload).encode("utf-8"),
                         {"Content-Type": "application/json"}, token=token)

    def test_json_roundtrip_list_get_delete(self) -> None:
        ciphertext = bytes(range(256)) * 3
        status, raw, _ = self.put_json("photo-backup.enc", ciphertext, size=len(ciphertext) - 16)
        self.assertEqual(status, 200, raw)
        item = json.loads(raw)
        self.assertTrue(item["ok"])
        self.assertRegex(item["id"], r"^[0-9a-f]{32}$")
        item_id = item["id"]
        self.assertEqual(item["name"], "photo-backup.enc")
        self.assertEqual(item["size"], len(ciphertext) - 16)
        self.assertEqual(item["lastAccessed"], 0)

        status, raw, _ = self.http("GET", "/api/cold/list")
        self.assertEqual(status, 200)
        listing = json.loads(raw)
        self.assertEqual([row["id"] for row in listing["items"]], [item_id])
        self.assertEqual(listing["used"], len(ciphertext))
        self.assertEqual(listing["quota"], 6000)
        self.assertEqual(listing["maxFile"], 4096)
        self.assertEqual(listing["files"], 1)

        status, body, headers = self.http("GET", "/api/cold/get?id=" + item_id)
        self.assertEqual(status, 200)
        self.assertEqual(body, ciphertext)
        self.assertEqual(headers.get("content-type"), "application/octet-stream")
        row = json.loads(self.http("GET", "/api/cold/list")[1])["items"][0]
        self.assertGreater(row["lastAccessed"], 0)

        status, raw, _ = self.http("POST", "/api/cold/delete", json.dumps({"id": item_id}).encode(),
                                   {"Content-Type": "application/json"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(raw)["deleted"])
        self.assertEqual(json.loads(self.http("GET", "/api/cold/list")[1])["items"], [])
        self.assertEqual(self.http("GET", "/api/cold/get?id=" + item_id)[0], 404)
        self.assertEqual(self.http("POST", "/api/cold/delete", json.dumps({"id": item_id}).encode(),
                                   {"Content-Type": "application/json"})[0], 404)

    def test_multipart_upload_streams_binary_data(self) -> None:
        boundary = "----dsh-test-boundary"
        ciphertext = b"\x00\r\n--not-the-boundary\xff" + os.urandom(3000)
        body = make_multipart(boundary, {"name": "cold blob.bin", "size": str(len(ciphertext) - 16)}, ciphertext)
        status, raw, _ = self.http("POST", "/api/cold/put", body,
                                   {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        self.assertEqual(status, 200, raw)
        item = json.loads(raw)
        self.assertEqual(item["name"], "cold blob.bin")
        self.assertEqual(item["size"], len(ciphertext) - 16)
        self.assertEqual(item["cipherSize"], len(ciphertext))
        self.assertEqual(self.http("GET", "/api/cold/get?id=" + item["id"])[1], ciphertext)
        # the temporary multipart request body is cleaned up
        self.assertEqual(list((self.store.root / "incoming").glob("*.multipart")), [])

    def test_multipart_accepts_filename_when_name_field_is_missing(self) -> None:
        boundary = "quoted-boundary-123"
        ciphertext = b"filename-fallback"
        body = make_multipart(boundary, {}, ciphertext, filename="from-filename.enc")
        status, raw, _ = self.http("POST", "/api/cold/put", body,
                                   {"Content-Type": f'multipart/form-data; boundary="{boundary}"'})
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw)["name"], "from-filename.enc")

    def test_raw_octet_stream_upload(self) -> None:
        ciphertext = os.urandom(777)
        status, raw, _ = self.http("POST", "/api/cold/put?name=raw.bin&size=761", ciphertext,
                                   {"Content-Type": "application/octet-stream"})
        self.assertEqual(status, 200, raw)
        item = json.loads(raw)
        self.assertEqual((item["name"], item["size"], item["cipherSize"]), ("raw.bin", 761, 777))
        self.assertEqual(self.http("GET", "/api/cold/get?id=" + item["id"])[1], ciphertext)

    def test_range_get_returns_slice_and_bumps_access(self) -> None:
        ciphertext = bytes(range(200))
        item = json.loads(self.put_json("range.bin", ciphertext)[1])
        status, body, headers = self.http("GET", f"/api/cold/get?id={item['id']}", headers={"Range": "bytes=10-19"})
        self.assertEqual(status, 206)
        self.assertEqual(body, ciphertext[10:20])
        self.assertEqual(headers.get("content-range"), f"bytes 10-19/{len(ciphertext)}")
        self.assertEqual(headers.get("accept-ranges"), "bytes")
        self.assertGreater(self.store.get(item["id"])["lastAccessed"], 0)

    def test_auth_roles_on_cold_routes(self) -> None:
        ciphertext = b"secret-ciphertext"
        self.assertEqual(self.put_json("x.bin", ciphertext, token="bad")[0], 401)
        self.assertEqual(self.http("GET", "/api/cold/list", token=None)[0], 401)

        device = bridge.SECURITY.create("cold-device", readonly=False, admin=False)
        readonly = bridge.SECURITY.create("cold-readonly", readonly=True)
        self.assertEqual(self.put_json("device.bin", ciphertext, token=device["token"])[0], 200)
        # a normal device token can list/get (and delete) cold items
        self.assertEqual(self.http("GET", "/api/cold/list", token=device["token"])[0], 200)
        self.assertEqual(self.http("GET", "/api/cold/list", token=readonly["token"])[0], 200)
        # ... but a readonly token must not write
        self.assertEqual(self.put_json("readonly.bin", ciphertext, token=readonly["token"])[0], 403)
        item_id = json.loads(self.http("GET", "/api/cold/list", token=readonly["token"])[1])["items"][0]["id"]
        self.assertEqual(self.http("POST", "/api/cold/delete", json.dumps({"id": item_id}).encode(),
                                   {"Content-Type": "application/json"}, token=readonly["token"])[0], 403)
        self.assertEqual(self.http("POST", "/api/cold/delete", json.dumps({"id": item_id}).encode(),
                                   {"Content-Type": "application/json"}, token=device["token"])[0], 200)

    def test_size_quota_and_validation_errors(self) -> None:
        status, raw, _ = self.put_json("too-big.bin", b"x" * 4097)
        self.assertEqual(status, 413, raw)
        self.assertEqual(json.loads(raw)["error"], "too_large")
        status, raw, _ = self.put_json("declared-too-big.bin", b"x" * 10, size=999999)
        self.assertEqual(status, 400, raw)
        self.assertEqual(json.loads(raw)["error"], "invalid_size")
        self.assertEqual(self.put_json("", b"x")[0], 400)
        self.assertEqual(self.put_json("bad-b64.bin", b"x")[0], 200)  # control: valid put works

        status, raw, _ = self.http("POST", "/api/cold/put", b"not-json", {"Content-Type": "application/json"})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(raw)["error"], "invalid_json")
        status, raw, _ = self.http("POST", "/api/cold/put", b"x", {"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertEqual(self.http("GET", "/api/cold/get?id=not-an-id")[0], 400)
        self.assertEqual(self.http("GET", "/api/cold/get?id=" + "0" * 32)[0], 404)
        self.assertEqual(self.http("GET", "/api/cold/get")[0], 400)

        self.store.put("fill.bin", b"q" * 4000)
        status, raw, _ = self.put_json("quota.bin", b"z" * 2001)
        self.assertEqual(status, 413, raw)
        self.assertEqual(json.loads(raw)["error"], "quota_exceeded")

    def test_incomplete_multipart_is_rejected_without_leftovers(self) -> None:
        boundary = "truncated-boundary"
        body = make_multipart(boundary, {"name": "cut.bin"}, b"abcdefgh" * 100)
        status, raw, _ = self.http("POST", "/api/cold/put", body[:-40],
                                   {"Content-Type": f"multipart/form-data; boundary={boundary}"})
        self.assertEqual(status, 400, raw)
        self.assertEqual(json.loads(raw)["error"], "invalid_multipart")
        self.assertEqual(self.store.list(), [])

    def test_list_and_get_never_expose_keys_or_plaintext(self) -> None:
        # The bridge has no decrypt route and stores only what it was given.
        item = json.loads(self.put_json("opaque.bin", b"only-ciphertext-here")[1])
        status, raw, _ = self.http("GET", "/api/cold/list")
        self.assertEqual(status, 200)
        row = json.loads(raw)["items"][0]
        self.assertEqual(set(row) >= {"id", "name", "size", "added", "lastAccessed"}, True)
        self.assertNotIn("key", " ".join(row.keys()).lower())
        self.assertEqual(self.http("POST", "/api/cold/decrypt", b"{}", {"Content-Type": "application/json"})[0], 404)
        self.assertEqual(self.http("GET", "/api/cold/get?id=" + item["id"])[1], b"only-ciphertext-here")


if __name__ == "__main__":
    unittest.main()
