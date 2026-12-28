#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""DSH shell 用的手机控制 CLI（PC → 手机，经 bridge 的 HTTP API）。

用法示例:
    python bridge/phone.py status
    python bridge/phone.py tap 540 1200
    python bridge/phone.py swipe 300 1600 300 500 250
    python bridge/phone.py key back
    python bridge/phone.py text "Hello"
    python bridge/phone.py open com.android.settings
    python bridge/phone.py url https://example.com
    python bridge/phone.py toast "hi"
    python bridge/phone.py vibrate 200
    python bridge/phone.py volume up
    python bridge/phone.py raw clipboard_set '{"text":"hello"}'

Token 读取顺序: DSH_BRIDGE_TOKEN → %DSH_DATA_DIR%/bridge-token.txt →
%LOCALAPPDATA%/DSH-Remote/bridge-token.txt → bridge/bridge-token.txt。
bridge 地址: --base 或 DSH_BRIDGE_URL，否则 http://127.0.0.1:$DSH_BRIDGE_PORT（默认 8770）。
输出统一为一行 JSON；退出码 0=成功，1=失败（手机报错/超时/网络错误），2=参数错误。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import struct
import sys
import time
from typing import Any
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

DEFAULT_PORT = "8770"
MAX_WAIT = 15.0


class CliError(Exception):
    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status


def _data_dir() -> Path:
    override = os.environ.get("DSH_DATA_DIR", "").strip()
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA", "").strip() or str(Path.home() / "AppData" / "Local")
    return Path(local) / "DSH-Remote"


def _token() -> str:
    from_env = os.environ.get("DSH_BRIDGE_TOKEN", "").strip()
    if from_env:
        return from_env
    candidates = [_data_dir() / "bridge-token.txt", Path(__file__).resolve().parent / "bridge-token.txt"]
    for path in candidates:
        try:
            token = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if token:
            return token
    raise CliError(f"bridge_token_missing: {candidates[0]}")


def _totp_secret() -> str:
    from_env = os.environ.get("DSH_2FA_TOTP_SECRET", "").strip()
    if from_env:
        return from_env
    path = _data_dir() / "security" / "security.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    return str(value.get("totpSecret", "") or "") if isinstance(value, dict) else ""


def _totp(secret: str, at: float | None = None) -> str:
    """RFC 6238 SHA-1 / 6 digits / 30s，与 Android Totp.java 及 bridge 的 _totp 一致。"""
    if not secret:
        return ""
    try:
        normalized = secret.strip().replace(" ", "").upper()
        key = base64.b32decode(normalized + "=" * (-len(normalized) % 8))
        counter = int((time.time() if at is None else at) // 30)
        digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
        return f"{value % 1000000:06d}"
    except Exception:
        return ""


def _base_url(argument: str | None) -> str:
    raw = (argument or os.environ.get("DSH_BRIDGE_URL", "")).strip()
    if not raw:
        port = os.environ.get("DSH_BRIDGE_PORT", "").strip() or DEFAULT_PORT
        raw = f"http://127.0.0.1:{port}"
    return raw.rstrip("/")


def _request(base: str, path: str, body: dict[str, Any] | None = None, timeout: float = 20.0) -> dict[str, Any]:
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urlrequest.Request(base + path, data=data, method="GET" if data is None else "POST")
    req.add_header("X-Bridge-Token", _token())
    req.add_header("X-DSH-Client", "dsh-phone-cli")
    req.add_header("Accept", "application/json")
    otp = _totp(_totp_secret())
    if otp:
        req.add_header("X-Bridge-OTP", otp)
    if data is not None:
        req.add_header("Content-Type", "application/json; charset=utf-8")
    try:
        with urlrequest.urlopen(req, timeout=max(1.0, timeout)) as response:
            raw = response.read().decode("utf-8", "replace")
    except urlerror.HTTPError as exc:
        try:
            raw = exc.read().decode("utf-8", "replace")
        except Exception:
            raw = ""
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {}
        message = str(payload.get("error") or "") if isinstance(payload, dict) else ""
        raise CliError(message or f"http_{exc.code}", exc.code) from None
    except (urlerror.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        raise CliError(f"bridge_unreachable: {reason}") from None
    try:
        value = json.loads(raw)
    except ValueError:
        raise CliError("invalid_json_response") from None
    if not isinstance(value, dict):
        raise CliError("invalid_json_response")
    return value


def _number(text: str) -> int | float:
    try:
        value = float(str(text).strip())
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"not a number: {text!r}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(f"expected a non-negative finite number: {text!r}")
    return int(value) if value.is_integer() else value


def _milliseconds(text: str) -> int:
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError(f"not an integer: {text!r}") from None
    if value < 1 or value > 60000:
        raise argparse.ArgumentTypeError(f"expected 1..60000 ms: {text!r}")
    return value


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="phone.py", description="DSH Remote 手机控制 CLI（PC → 手机）。")
    parser.add_argument("--base", default=None, help="bridge 地址（默认 DSH_BRIDGE_URL 或 http://127.0.0.1:8770）")
    parser.add_argument("--wait", type=float, default=MAX_WAIT, metavar="SECONDS", help="等待手机结果的最长秒数（0-15，默认 15）")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="查看队列/设备在线状态")

    command = sub.add_parser("tap", help="点击屏幕坐标")
    command.add_argument("x", type=_number)
    command.add_argument("y", type=_number)

    command = sub.add_parser("swipe", help="从 (x1,y1) 滑动到 (x2,y2)")
    for name in ("x1", "y1", "x2", "y2"):
        command.add_argument(name, type=_number)
    command.add_argument("duration", nargs="?", type=_milliseconds, default=300, metavar="MS", help="滑动时长，默认 300ms")

    command = sub.add_parser("key", help="系统按键")
    command.add_argument("key", choices=("back", "home", "recents"))

    command = sub.add_parser("text", help="向当前焦点输入框填入文字")
    command.add_argument("value", nargs="+", metavar="TEXT")

    command = sub.add_parser("open", help="按包名打开 App")
    command.add_argument("package")

    command = sub.add_parser("url", help="用浏览器打开 http(s) 链接")
    command.add_argument("url")

    command = sub.add_parser("toast", help="在手机上显示 Toast")
    command.add_argument("message", nargs="+", metavar="MSG")

    command = sub.add_parser("vibrate", help="振动指定毫秒")
    command.add_argument("ms", type=_milliseconds, nargs="?", default=300)

    command = sub.add_parser("volume", help="调整媒体音量")
    command.add_argument("direction", choices=("up", "down", "mute"))

    command = sub.add_parser("raw", help="发送任意 action + JSON 参数（给 phonecontrol 队列）")
    command.add_argument("raw_action")
    command.add_argument("raw_json", nargs="?", default="{}", metavar="JSON", help="JSON 对象；'-' 表示从 stdin 读取")
    return parser


def _parse_raw(action: str, raw: str) -> tuple[str, dict[str, Any]]:
    text = sys.stdin.read() if raw == "-" else raw
    try:
        params = json.loads(text or "{}")
    except ValueError as exc:
        raise CliError(f"invalid_json: {exc}") from None
    if not isinstance(params, dict):
        raise CliError("invalid_json: params must be an object")
    params.pop("action", None)
    return action, params


def _build_command(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    name = args.command
    if name == "tap":
        return "tap", {"x": args.x, "y": args.y}
    if name == "swipe":
        return "swipe", {"x1": args.x1, "y1": args.y1, "x2": args.x2, "y2": args.y2, "duration": args.duration}
    if name == "key":
        return "key", {"key": args.key}
    if name == "text":
        return "text", {"text": " ".join(args.value)}
    if name == "toast":
        return "toast", {"message": " ".join(args.message)}
    if name == "open":
        package = args.package.strip()
        if not package:
            raise CliError("package_required")
        return "open", {"package": package}
    if name == "url":
        url = args.url.strip()
        parsed = urlparse.urlsplit(url)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            raise CliError("invalid_url: expected http(s)://...")
        return "url", {"url": url}
    if name == "vibrate":
        return "vibrate", {"ms": args.ms}
    if name == "volume":
        return "volume", {"direction": args.direction}
    if name == "raw":
        return _parse_raw(args.raw_action.strip(), args.raw_json)
    raise CliError("unknown_command")


def _emit(value: dict[str, Any]) -> None:
    print(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _run(args: argparse.Namespace) -> int:
    base = _base_url(args.base)
    if args.command == "status":
        payload = _request(base, "/api/phone/status", timeout=20.0)
        if not payload.get("ok"):
            raise CliError(str(payload.get("error") or "status_failed"))
        _emit(payload)
        return 0

    action, params = _build_command(args)
    sent = _request(base, "/api/phone/command", {"action": action, **params}, timeout=20.0)
    command_id = str(sent.get("id") or "")
    if not sent.get("ok") or not command_id:
        raise CliError(str(sent.get("error") or "enqueue_failed"))

    wait = max(0.0, min(float(args.wait), MAX_WAIT))
    query = urlparse.urlencode({"id": command_id, "wait": f"{wait:g}"})
    answer = _request(base, "/api/phone/result?" + query, timeout=wait + 15.0)
    if not answer.get("ok"):
        raise CliError(str(answer.get("error") or "result_failed"))
    record = answer.get("result")
    if not isinstance(record, dict):
        raise CliError("invalid_result_response")
    status = str(record.get("status") or "unknown")
    if status == "done":
        if record.get("ok"):
            _emit({"ok": True, "id": command_id, "action": record.get("action", action), "result": record.get("result")})
            return 0
        _emit({"ok": False, "id": command_id, "action": record.get("action", action),
               "error": record.get("error") or "phone_error"})
        return 1
    error = "timed_out_waiting_for_phone" if status == "pending" else "unknown_command"
    _emit({"ok": False, "id": command_id, "error": error, "status": status})
    return 1


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        return _run(args)
    except CliError as exc:
        out: dict[str, Any] = {"ok": False, "error": exc.message}
        if exc.http_status:
            out["httpStatus"] = exc.http_status
        _emit(out)
        return 1
    except KeyboardInterrupt:
        _emit({"ok": False, "error": "interrupted"})
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
