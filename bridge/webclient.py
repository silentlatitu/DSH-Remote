# SPDX-License-Identifier: Apache-2.0
"""Static-file helper for the HTTPS-only mobile web client.

The browser page lives in ``web/`` at the repository root::

    web/index.html  web/app.js  web/style.css  web/manifest.webmanifest  web/icon.svg

Wiring in ``bridge.py`` (do not forget the import)::

    import webclient

    # inside Handler._dispatch(), AFTER the /pair routes and BEFORE
    # ``if not self.require_auth(route):`` so the login page loads without a token
    if method == "GET":
        asset = webclient.serve(route)
        if asset is not None:
            # Handler.send_web() adds the CSP / X-Frame-Options / Referrer-Policy /
            # Cache-Control headers and sends the body exactly once.
            self.send_web(asset[0], asset[1])
            return

``serve`` maps an explicit allowlist of ``/m`` routes to files inside
``WEB_DIR``; it never joins user-controlled path segments, and it verifies
that the resolved file is really inside ``WEB_DIR``.  The page is static and
contains no token.  Its JavaScript refuses to read or send credentials unless
``location.protocol === "https:"``; there is no localhost / LAN exception.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
WEB_DIR = (HERE.parent / "web").resolve()

#: Exact URL path -> file name inside WEB_DIR.  Nothing else is served.
FILES: dict[str, str] = {
    "/m": "index.html",
    "/m/": "index.html",
    "/m/index.html": "index.html",
    "/m/app.js": "app.js",
    "/m/style.css": "style.css",
    "/m/manifest.webmanifest": "manifest.webmanifest",
    "/m/icon.svg": "icon.svg",
}

CONTENT_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ico": "image/x-icon",
}


def _inside_web_dir(candidate: Path) -> Optional[Path]:
    """Return the resolved file only when it really is a file inside WEB_DIR."""
    try:
        resolved = candidate.resolve(strict=True)
        resolved.relative_to(WEB_DIR)
    except (OSError, ValueError):
        return None
    return resolved if resolved.is_file() else None


def route_file(route: str) -> Optional[Path]:
    """Map an allow-listed URL path (``/m``, ``/m/app.js``, ...) to a file.

    The path is matched against the fixed ``FILES`` table, so traversal tricks,
    percent-encoded dots, absolute paths and unknown files can never match.
    A query string / fragment is ignored.  Returns None when not served.
    """
    if not isinstance(route, str):
        return None
    path = route.split("#", 1)[0].split("?", 1)[0]
    name = FILES.get(path)
    if name is None:
        return None
    # Defense in depth: even the mapped name is verified to stay inside WEB_DIR.
    if "/" in name or "\\" in name or "\x00" in name or name in {"", ".", ".."}:
        return None
    return _inside_web_dir(WEB_DIR / name)


def content_type(path: str | Path) -> str:
    """Content-Type for a web asset, chosen by its file suffix."""
    name = str(path).casefold()
    best = ""
    for suffix in CONTENT_TYPES:
        if name.endswith(suffix) and len(suffix) > len(best):
            best = suffix
    return CONTENT_TYPES[best] if best else "application/octet-stream"


def serve(route: str) -> Optional[tuple[bytes, str]]:
    """Return ``(body, content_type)`` for a web-client route, or None.

    ``route`` is the URL path (``urlparse(self.path).path``); a query string is
    tolerated and ignored.  None means "not a web-client asset", so the bridge
    should just continue with its normal routing.
    """
    file = route_file(route)
    if file is None:
        return None
    try:
        body = file.read_bytes()
    except OSError:
        return None
    return body, content_type(file)


def read_file(name: str) -> Optional[bytes]:
    """Read one file by *relative name* inside WEB_DIR, refusing any escape.

    Convenience for other callers; URL routing should use :func:`serve` with
    its explicit allowlist.  ``name`` must stay inside WEB_DIR (no absolute
    paths, no ``..`` traversal, no NUL bytes).
    """
    if not isinstance(name, str) or not name or "\x00" in name:
        return None
    if name.startswith(("/", "\\")):
        return None
    file = _inside_web_dir(WEB_DIR / name)
    if file is None:
        return None
    try:
        return file.read_bytes()
    except OSError:
        return None


def page() -> bytes:
    """Bytes of the web client entry page (``web/index.html``)."""
    data = read_file("index.html")
    if data is None:
        raise FileNotFoundError("web/index.html")
    return data
