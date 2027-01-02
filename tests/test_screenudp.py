# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json
import socket
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bridge"))
import screenudp


def fake_jpeg(size: int, seed: int = 0) -> bytes:
    body = bytes((index * 7 + seed) % 251 for index in range(max(0, size - 4)))
    return b"\xff\xd8" + body + b"\xff\xd9"


class FragmentTests(unittest.TestCase):
    def test_fragments_carry_header_and_reassemble(self) -> None:
        payload = fake_jpeg(screenudp.MAX_CHUNK * 3 + 17, 3)
        packets = screenudp.fragment_frame(7, payload)
        self.assertEqual(len(packets), 4)
        for index, packet in enumerate(packets):
            self.assertLessEqual(len(packet), screenudp.HEADER_SIZE + screenudp.MAX_CHUNK)
            magic, frame_id, chunk_index, chunk_count, frame_len = screenudp.HEADER.unpack_from(packet)
            self.assertEqual(magic, b"DSHS")
            self.assertEqual((frame_id, chunk_index, chunk_count, frame_len), (7, index, 4, len(payload)))
        assembler = screenudp.FrameAssembler()
        for packet in packets[:-1]:
            self.assertIsNone(assembler.feed(packet))
        self.assertEqual(assembler.feed(packets[-1]), payload)

    def test_reassembly_handles_reorder_and_drops_incomplete_frame(self) -> None:
        first = fake_jpeg(screenudp.MAX_CHUNK * 2 + 5, 1)
        second = fake_jpeg(screenudp.MAX_CHUNK + 9, 2)
        assembler = screenudp.FrameAssembler()
        packets = screenudp.fragment_frame(1, first)
        self.assertIsNone(assembler.feed(packets[2]))
        self.assertIsNone(assembler.feed(packets[0]))
        self.assertEqual(assembler.feed(packets[1]), first)
        # Duplicate chunks after completion must not deliver the frame twice.
        self.assertIsNone(assembler.feed(packets[1]))

        packets = screenudp.fragment_frame(2, second)
        self.assertIsNone(assembler.feed(packets[0]))
        # Frame 3 starts while frame 2 is incomplete: the partial frame 2 is dropped.
        third = fake_jpeg(screenudp.MAX_CHUNK * 2 + 100, 3)
        third_packets = screenudp.fragment_frame(3, third)
        self.assertIsNone(assembler.feed(third_packets[0]))
        self.assertIsNone(assembler.feed(third_packets[1]))
        self.assertEqual(assembler.feed(third_packets[2]), third)
        # A late chunk of the dropped frame 2 must not complete anything.
        self.assertIsNone(assembler.feed(packets[1]))
        fourth = fake_jpeg(screenudp.MAX_CHUNK + 33, 4)
        fourth_packets = screenudp.fragment_frame(4, fourth)
        self.assertIsNone(assembler.feed(fourth_packets[0]))
        self.assertEqual(assembler.feed(fourth_packets[1]), fourth)

    def test_malformed_packets_are_rejected(self) -> None:
        payload = fake_jpeg(2500)
        packets = screenudp.fragment_frame(9, payload)
        self.assertIsNone(screenudp.parse_packet(b""))
        self.assertIsNone(screenudp.parse_packet(b"NOPE" + packets[0][4:]))
        self.assertIsNone(screenudp.parse_packet(packets[0][:-1]))
        header = bytearray(packets[0])
        # frameLen that no longer matches chunkCount (3 chunks -> 4 expected)
        header[12:16] = (len(payload) + screenudp.MAX_CHUNK).to_bytes(4, "big")
        self.assertIsNone(screenudp.parse_packet(bytes(header)))
        self.assertIsNone(screenudp.parse_packet(packets[0][:4] + bytes(4) + (0).to_bytes(2, "big") + (0).to_bytes(2, "big") + bytes(4)))
        with self.assertRaises(ValueError):
            screenudp.fragment_frame(1, b"")

    def test_subscription_parsing_and_defaults(self) -> None:
        message = {"type": "screen-sub", "token": "t", "monitor": 1, "width": 640, "quality": 70,
                   "crop_x": 10, "crop_y": 20, "crop_w": 300, "crop_h": 200, "fps": 500}
        params = screenudp.subscription_params(message)
        self.assertEqual(params, {"monitor": 1, "width": 640, "quality": 70, "fps": 60,
                                  "crop": (10, 20, 300, 200)})
        defaults = screenudp.subscription_params({})
        self.assertEqual(defaults, {"monitor": -1, "width": 1280, "quality": 92, "fps": 60, "crop": None})
        partial = screenudp.subscription_params({"crop_x": 1, "crop_w": 50})
        self.assertIsNone(partial["crop"])
        self.assertEqual(screenudp.parse_subscription(b'{"type":"screen-sub"}'), {"type": "screen-sub"})
        self.assertIsNone(screenudp.parse_subscription(b'{"type":"probe"}'))
        self.assertIsNone(screenudp.parse_subscription(b"not json"))
        self.assertIsNone(screenudp.parse_subscription(b"\xff\xfe"))


class ScreenUdpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.jpeg = fake_jpeg(4000, 11)
        self.captures: list[dict] = []
        self.roles = {"admin-token": "admin", "device-token": "device", "ro-token": "readonly", "bad": ""}

        def capture(**kwargs):
            self.captures.append(kwargs)
            return self.jpeg

        self.server = screenudp.ScreenUdp(0, capture, self.roles.get, timeout=0.3)
        self.server.start()
        self.client = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.client.bind(("127.0.0.1", 0))
        self.client.settimeout(0.05)

    def tearDown(self) -> None:
        self.client.close()
        self.server.stop()

    def send_sub(self, token: str = "admin-token", **overrides) -> None:
        message = {"type": "screen-sub", "token": token, "monitor": 1, "width": 640, "quality": 70,
                   "crop_x": 10, "crop_y": 20, "crop_w": 300, "crop_h": 200, "fps": 60}
        message.update(overrides)
        self.client.sendto(json.dumps(message).encode("utf-8"), ("127.0.0.1", self.server.port))

    def read_frame(self, timeout: float = 1.5) -> bytes | None:
        assembler = screenudp.FrameAssembler()
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                data = self.client.recv(2048)
            except socket.timeout:
                continue
            except ConnectionResetError:
                continue
            frame = assembler.feed(data)
            if frame is not None:
                return frame
        return None

    def wait_until(self, predicate, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if predicate():
                return True
            time.sleep(0.01)
        return predicate()

    def test_authenticated_subscription_streams_fragmented_frames(self) -> None:
        self.send_sub("device-token")
        self.assertEqual(self.read_frame(), self.jpeg)
        self.assertTrue(self.wait_until(lambda: len(self.captures) >= 1))
        self.assertEqual(self.server.subscriber_count(), 1)
        self.assertEqual(self.captures[0], {"monitor": 1, "width": 640, "quality": 70,
                                            "crop_x": 10, "crop_y": 20, "crop_width": 300, "crop_height": 200})
        # Subsequent frames keep flowing without another subscription packet.
        count = len(self.captures)
        self.assertTrue(self.wait_until(lambda: len(self.captures) > count))
        self.assertEqual(self.read_frame(), self.jpeg)

    def test_invalid_and_readonly_tokens_are_rejected(self) -> None:
        self.send_sub("bad")
        self.send_sub("")
        self.send_sub("ro-token")
        self.client.settimeout(0.25)
        with self.assertRaises(socket.timeout):
            self.client.recv(2048)
        self.assertEqual(self.server.subscriber_count(), 0)
        self.assertEqual(self.captures, [])
        self.client.settimeout(0.05)
        self.send_sub("admin-token")
        self.assertEqual(self.read_frame(), self.jpeg)

    def test_subscriber_times_out_without_heartbeat(self) -> None:
        self.send_sub("admin-token")
        self.assertEqual(self.read_frame(), self.jpeg)
        started = time.monotonic()
        last = started
        deadline = started + 1.0
        self.client.settimeout(0.05)
        while time.monotonic() < deadline:
            try:
                if self.client.recv(2048):
                    last = time.monotonic()
            except socket.timeout:
                continue
        self.assertLess(last - started, 0.3 + 0.35, "frames kept flowing after the heartbeat timeout")
        self.assertTrue(self.wait_until(lambda: self.server.subscriber_count() == 0))
        self.client.settimeout(0.25)
        with self.assertRaises(socket.timeout):
            self.client.recv(2048)

    def test_heartbeat_keeps_subscription_alive_and_params_can_change(self) -> None:
        self.send_sub("admin-token")
        self.assertEqual(self.read_frame(), self.jpeg)
        started = time.monotonic()
        next_heartbeat = started
        late_frame = False
        self.client.settimeout(0.03)
        while time.monotonic() - started < 0.75:
            if time.monotonic() >= next_heartbeat:
                self.send_sub("admin-token")
                next_heartbeat += 0.1
            try:
                if self.client.recv(2048) and time.monotonic() - started > 0.45:
                    late_frame = True
            except socket.timeout:
                pass
        self.assertTrue(late_frame, "heartbeats did not keep the stream alive past the timeout")
        self.assertEqual(self.server.subscriber_count(), 1)
        self.send_sub("admin-token", width=800, quality=60, fps=15)
        self.assertTrue(self.wait_until(lambda: any(item.get("width") == 800 and item.get("quality") == 60
                                                   for item in self.captures)))
        params = self.server.subscriber_params(("127.0.0.1", self.client.getsockname()[1]))
        self.assertEqual(params["width"], 800)
        self.assertEqual(params["fps"], 15)

    def test_stop_halts_stream(self) -> None:
        self.send_sub("admin-token")
        self.assertEqual(self.read_frame(), self.jpeg)
        self.server.stop()
        self.assertFalse(self.server.running)
        time.sleep(0.1)
        while True:
            try:
                self.client.recv(2048)
            except socket.timeout:
                break
        self.client.settimeout(0.2)
        with self.assertRaises(socket.timeout):
            self.client.recv(2048)


if __name__ == "__main__":
    unittest.main()
