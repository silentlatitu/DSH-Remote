# SPDX-License-Identifier: Apache-2.0
"""Deliver login verification codes by email (SMTP) or SMS webhook."""
from __future__ import annotations

import json
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib import request
from urllib.parse import urlparse


def available() -> dict[str, bool]:
    return {
        "email": bool(os.environ.get("DSH_SMTP_HOST", "")),
        "sms": bool(os.environ.get("DSH_SMS_WEBHOOK", "")),
    }


def send_code(channel: str, target: str, code: str) -> None:
    if channel == "email":
        _email(target, code)
        return
    if channel == "sms":
        _sms(target, code)
        return
    raise ValueError("unsupported channel")


def _email(target: str, code: str) -> None:
    host = os.environ.get("DSH_SMTP_HOST", "")
    if not host:
        raise ValueError("email_not_configured")
    port = int(os.environ.get("DSH_SMTP_PORT", "587"))
    user = os.environ.get("DSH_SMTP_USER", "")
    password = os.environ.get("DSH_SMTP_PASSWORD", "")
    sender = os.environ.get("DSH_SMTP_FROM", user or "dsh-remote@localhost")
    message = EmailMessage()
    message["Subject"] = "DSH Remote 登录验证码"
    message["From"] = sender
    message["To"] = target
    message.set_content(f"你的 DSH Remote 验证码是 {code}，5 分钟内有效，仅可使用一次。")
    with smtplib.SMTP(host, port, timeout=15) as server:
        if os.environ.get("DSH_SMTP_TLS", "1") != "0":
            server.starttls(context=ssl.create_default_context())
        if user:
            server.login(user, password)
        server.send_message(message)


def _sms(target: str, code: str) -> None:
    webhook = os.environ.get("DSH_SMS_WEBHOOK", "")
    if not webhook:
        raise ValueError("sms_not_configured")
    parsed = urlparse(webhook)
    if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ValueError("sms_webhook_must_be_https")
    body = json.dumps({"to": target, "code": code,
                       "text": f"DSH Remote 验证码 {code}，5 分钟内有效。"}).encode("utf-8")
    req = request.Request(webhook, data=body, headers={"Content-Type": "application/json"})
    with request.urlopen(req, timeout=15) as response:
        response.read()
