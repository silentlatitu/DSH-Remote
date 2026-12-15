# -*- coding: utf-8 -*-
"""极简 WebSocket 客户端 + session/follow 流式读取（只用标准库）。

DSH 的 stream 类 Remote（session/follow、session/control）必须走 WebSocket 载体：
  ws://127.0.0.1:3080/api/remote.mux
消息格式（@deepseek-ai/dsh-api-gateway/src/stream-protocol.ts）：
  -> {"type":"open","streamId":"s1","endpoint":"session/follow","payload":{"args":{"request":{...}}}}
  -> {"type":"cancel","streamId":"s1"}
  <- {"type":"item","streamId":"s1","value":{...}} | {"type":"error",...} | {"type":"end",...}
"""
import base64, json, os, socket, struct, sys, time, urllib.parse, uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dshapi


class WsError(Exception):
    pass


class WsClient:
    def __init__(self, path="/api/remote.mux", timeout=30):
        host, _, port = dshapi.AUTH.partition(":")
        self.sock = socket.create_connection((host, int(port or 80)), timeout=timeout)
        self.sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (
            "GET %s HTTP/1.1\r\n"
            "Host: %s\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            "Sec-WebSocket-Key: %s\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "Cookie: %s\r\n"
            "\r\n" % (path, dshapi.AUTH, key, dshapi.cookie())
        )
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise WsError("握手失败：连接被关闭")
            buf += chunk
        head, _, self.rest = buf.partition(b"\r\n\r\n")
        status = head.split(b"\r\n")[0]
        if b" 101 " not in status:
            raise WsError("握手失败：" + status.decode("utf-8", "replace"))

    def _recv_exact(self, n):
        while len(self.rest) < n:
            chunk = self.sock.recv(max(4096, n - len(self.rest)))
            if not chunk:
                raise WsError("连接已关闭")
            self.rest += chunk
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send_text(self, text):
        data = text.encode("utf-8")
        header = bytearray([0x81])
        mask = os.urandom(4)
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        header += mask
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + masked)

    def recv_text(self, timeout=None):
        """返回一条文本消息；连接关闭返回 None。"""
        if timeout is not None:
            self.sock.settimeout(timeout)
        parts = []
        while True:
            h = self._recv_exact(2)
            fin = h[0] & 0x80
            opcode = h[0] & 0x0F
            length = h[1] & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._recv_exact(8))[0]
            payload = self._recv_exact(length) if length else b""
            if opcode == 0x8:
                return None
            if opcode == 0x9:
                self._send_pong(payload)
                continue
            if opcode == 0xA:
                continue
            parts.append(payload)
            if fin:
                return b"".join(parts).decode("utf-8", "replace")

    def _send_pong(self, payload):
        mask = os.urandom(4)
        header = bytearray([0x8A, 0x80 | min(len(payload), 125)]) + mask
        body = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self.sock.sendall(bytes(header) + body)

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


def follow(sid, timeout=60, assistant=False):
    """打开 session/follow，逐个 yield 下行帧。调用方 close 生成器即断开。

    assistant=True 时会额外收到 token 级 process-local 帧：
      value = {"type":"assistant-stream","frame":{type:start|chunk|end, revision, attemptId, index, chunk}}
      chunk.type: block-start / text-delta / reasoning-delta / block-end / usage / finish
    revision 必须连续，跳了说明丢帧，要重置缓冲。
    """
    ws = WsClient(timeout=timeout)
    stream_id = uuid.uuid4().hex[:12]
    req = {"address": {"kind": "session", "sessionId": sid}}
    if assistant:
        req["assistantStream"] = True
    ws.send_text(json.dumps({
        "type": "open", "streamId": stream_id, "endpoint": "session/follow",
        "payload": {"args": {"request": req}},
    }))
    try:
        while True:
            try:
                text = ws.recv_text(timeout=timeout)
            except socket.timeout:
                ws.send_text(json.dumps({"type": "cancel", "streamId": stream_id}))
                break
            if text is None:
                break
            try:
                msg = json.loads(text)
            except Exception:
                continue
            if msg.get("streamId") != stream_id:
                continue
            yield msg
            if msg.get("type") in ("end", "error"):
                break
    finally:
        ws.close()


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else dshapi.sessions(1)[0]["id"]
    print("sid", sid)
    t0 = time.time()
    n = 0
    for msg in follow(sid, timeout=10):
        n += 1
        t = msg.get("type")
        v = msg.get("value")
        if isinstance(v, dict):
            keys = list(v.keys())
            head = json.dumps(v, ensure_ascii=False)[:260]
        else:
            keys = None
            head = str(v)[:260]
        print(round(time.time() - t0, 2), t, keys, head)
        if n > 12:
            break
