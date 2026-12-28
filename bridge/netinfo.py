# SPDX-License-Identifier: Apache-2.0
"""Physical network interface discovery.

The MAC address advertised for LAN discovery must be the *physical* NIC MAC
(Wi-Fi/Ethernet) the phone actually reaches, never a Hyper-V / VirtualBox /
WSL virtual adapter address. Windows only; a failed query returns an empty
list so callers can fall back to the socket-based heuristic.
"""
from __future__ import annotations

import json
import subprocess
import threading
import time
from typing import Any

CREATE_NO_WINDOW = 0x08000000
_CACHE: list[dict[str, Any]] = []
_CACHE_AT = 0.0
_LOCK = threading.Lock()

_PS = (
    "$ErrorActionPreference='SilentlyContinue';"
    "$a=Get-NetAdapter -Physical | Where-Object {$_.Status -eq 'Up'};"
    "$r=foreach($x in $a){$ips=Get-NetIPAddress -InterfaceIndex $x.InterfaceIndex -AddressFamily IPv4 | "
    "Where-Object {$_.IPAddress -notlike '169.254.*'};"
    "foreach($ip in $ips){[pscustomobject]@{mac=($x.MacAddress -replace '-',':');"
    "ip=$ip.IPAddress;prefix=[int]$ip.PrefixLength;desc=$x.InterfaceDescription}}};"
    "if($r){$r | ConvertTo-Json -Compress}"
)


def _query() -> list[dict[str, Any]]:
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-Command", _PS],
            capture_output=True, text=True, timeout=25, creationflags=CREATE_NO_WINDOW,
            encoding="utf-8", errors="replace",
        )
    except (OSError, subprocess.SubprocessError):
        return []
    text = (result.stdout or "").strip()
    if not text:
        return []
    try:
        value = json.loads(text)
    except ValueError:
        return []
    if isinstance(value, dict):
        value = [value]
    rows = []
    if isinstance(value, list):
        for item in value:
            if not isinstance(item, dict):
                continue
            ip = str(item.get("ip", ""))
            mac = str(item.get("mac", "")).upper().replace("-", ":")
            if not ip or ":" not in mac:
                continue
            try:
                prefix = int(item.get("prefix", 24))
            except (TypeError, ValueError):
                prefix = 24
            rows.append({"ip": ip, "mac": mac, "prefix": prefix,
                         "desc": str(item.get("desc", ""))})
    return rows


def physical_interfaces(max_age: float = 30.0) -> list[dict[str, Any]]:
    """Up physical NICs with IPv4 address, MAC and subnet prefix (cached)."""
    global _CACHE, _CACHE_AT
    now = time.time()
    if _CACHE and now - _CACHE_AT < max_age:
        return list(_CACHE)
    with _LOCK:
        if _CACHE and time.time() - _CACHE_AT < max_age:
            return list(_CACHE)
        rows = _query()
        if rows:
            _CACHE = rows
            _CACHE_AT = time.time()
        return list(_CACHE)


def warm() -> None:
    """Populate the cache in the background (PowerShell startup is ~2s)."""
    threading.Thread(target=physical_interfaces, name="netinfo-warm", daemon=True).start()
