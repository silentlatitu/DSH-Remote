# SPDX-License-Identifier: Apache-2.0
"""Tests for the HTTPS-only browser client (web/) and bridge/webclient.py."""
from __future__ import annotations

import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_TEST_RUNTIME = tempfile.TemporaryDirectory(prefix="dsh-remote-webclient-tests-")
ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"

# Same prerequisites as tests/test_bridge.py: these must be set before bridge
# (or webclient) is imported.  setdefault keeps test_bridge's temp dir when
# both modules run in one process.
os.environ.setdefault("DSH_DATA_DIR", str(Path(_TEST_RUNTIME.name) / "data"))
os.environ.setdefault("DSH_CACHE_DIR", str(Path(_TEST_RUNTIME.name) / "cache"))
os.environ.setdefault("DSH_LOG_FILE", str(Path(_TEST_RUNTIME.name) / "logs" / "bridge.log"))
sys.path.insert(0, str(ROOT / "bridge"))

import webclient  # noqa: E402


def read(name: str) -> str:
    return (WEB / name).read_text(encoding="utf-8")


class WebFilesTests(unittest.TestCase):
    """The client is a plain static site: web/index.html + app.js + style.css."""

    def test_files_exist(self) -> None:
        for name in ("index.html", "app.js", "style.css", "manifest.webmanifest", "icon.svg"):
            path = WEB / name
            self.assertTrue(path.is_file(), f"missing web/{name}")
            self.assertGreater(path.stat().st_size, 100, f"web/{name} looks empty")

    def test_index_is_mobile_and_self_contained(self) -> None:
        html = read("index.html")
        self.assertTrue(html.lower().startswith("<!doctype html>"))
        self.assertIn('name="viewport"', html)
        self.assertIn("width=device-width", html)
        self.assertIn('lang="zh-CN"', html)
        self.assertIn('href="/m/style.css"', html)
        self.assertIn('src="/m/app.js"', html)
        self.assertIn('href="/m/manifest.webmanifest"', html)
        # A strict CSP: only same-origin scripts; no inline <script> bodies.
        self.assertIn("Content-Security-Policy", html)
        self.assertIn("script-src 'self'", html)
        self.assertEqual(len(re.findall(r"<script\b", html)), 1)
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)[^>]*>")
        self.assertNotIn("onclick=", html)
        self.assertNotIn("onerror=", html)
        # No external subresources (fonts, CDNs, ...).
        self.assertNotRegex(html, r"(?:src|href)\s*=\s*[\"']https?://")
        self.assertNotIn("http://", html)
        # The login view is bilingual and offers all three credential paths.
        self.assertIn('data-tab="token"', html)
        self.assertIn('data-tab="password"', html)
        self.assertIn('data-tab="code"', html)
        self.assertIn('id="insecure"', html)
        self.assertIn('id="messages"', html)
        self.assertIn('id="input"', html)

    def test_https_only_gate_is_in_app_js(self) -> None:
        js = read("app.js")
        self.assertIn("location.protocol !== 'https:'", js)
        self.assertIn("function httpsOk() { return location.protocol === 'https:'; }", js)
        self.assertIn("showScreen('insecure')", js)
        # No localhost/LAN loophole: the gate has no alternative branch.
        self.assertFalse("localhost" in js.lower(), "app.js must not carve out a localhost exception")
        self.assertFalse("127.0.0.1" in js, "app.js must not carve out a loopback exception")
        # The gate (inside init) runs before ?t= / localStorage is read.
        init = js[js.index("function init()"):]
        gate = init.index("location.protocol !== 'https:'")
        token_read = init.index("new URL(location.href)")
        self.assertLess(gate, token_read)
        self.assertIn("showScreen('insecure');\n      return;", init)
        # api() has a second guard so nothing can send a token on plain HTTP.
        api = js[js.index("async function api("):js.index("function errorText(")]
        self.assertIn("if (!httpsOk()) throw", api)
        self.assertIn("'X-Bridge-Token': S.token", api)
        # the notice wording explains the HTTPS-tunnel-only rule
        self.assertIn("仅经 HTTPS 隧道访问", js)
        self.assertIn("HTTPS tunnel", js)

    def test_api_contract(self) -> None:
        js = read("app.js")
        self.assertIn("/api/dsh/sessions?limit=60&archived=exclude", js)
        self.assertIn("/api/dsh/history?sid=' + encodeURIComponent(sid) + '&limit=60'", js)
        self.assertIn("'/api/dsh/send'", js)
        self.assertIn("'/api/dsh/stream?sid=' + encodeURIComponent(sid)", js)
        self.assertIn("'/api/auth/login'", js)
        self.assertIn("'/api/auth/code'", js)
        self.assertIn("'X-Bridge-Token': S.token", js)
        # send payload: {sid, text, requestId, mode:"auto"}
        self.assertRegex(js, r"method: 'POST', body: \{ sid: sid, text: text, requestId: newRequestId\(\), mode: 'auto' \}")
        self.assertIn("A-Za-z_.-", js)  # requestId charset enforced when generating it
        self.assertIn("crypto.randomUUID", js)
        # token from ?t= or entered in the page; password + email/SMS code login
        self.assertIn("url.searchParams.get('t')", js)
        self.assertIn("url.searchParams.delete('t')", js)
        self.assertIn("username: username, password: password", js)
        self.assertIn("channel: $('codeChannel').value, target: target", js)
        self.assertIn("target: target, code: code", js)

    def test_stream_is_fetch_based_with_custom_header(self) -> None:
        js = read("app.js")
        self.assertNotIn("new EventSource", js)
        self.assertIn("res.body.getReader()", js)
        self.assertIn("'Accept': 'text/event-stream'", js)
        self.assertIn("new TextDecoder", js)
        self.assertIn("indexOf('data:') === 0", js)
        self.assertIn("JSON.parse(payload)", js)
        for frame_type in ("turn/start", "turn/end", "delta", "reasoning", "state", "error"):
            self.assertIn(frame_type, js)

    def test_untrusted_text_is_never_parsed_as_html(self) -> None:
        js = read("app.js")
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("outerHTML", js)
        self.assertNotIn("insertAdjacentHTML", js)
        self.assertNotIn("document.write", js)
        self.assertNotIn("eval(", js)
        # messages and reasoning are rendered with textContent
        self.assertIn("textContent = text", js)
        self.assertIn("textContent = reasoning", js)
        self.assertIn("textContent = S.streamText", js)

    def test_stream_history_generation_guard(self) -> None:
        """A late history response must not wipe SSE deltas from a new stream."""
        js = read("app.js")
        history = js[js.index("async function loadHistory(sid)"):js.index("function updateChatStatus()")]
        self.assertIn("var streamGen = S.streamGen;", history)
        self.assertIn("var streamSeq = S.streamSeq;", history)
        self.assertIn("if (S.streamGen !== streamGen)", history)
        self.assertIn("if (S.streamSeq === streamSeq && !S.turnActive)", history)
        stream = js[js.index("async function startStream(sid)"):js.index("/* events + boot")]
        self.assertIn("var gen = S.streamGen;", stream)
        self.assertIn("dispatchSseBlock(block, sid, gen)", stream)
        self.assertIn("function restartStreamWithHistory(sid)", js)

    def test_manifest(self) -> None:
        manifest = json.loads(read("manifest.webmanifest"))
        self.assertEqual(manifest["start_url"], "/m")
        self.assertEqual(manifest["scope"], "/m")
        self.assertEqual(manifest["display"], "standalone")
        for icon in manifest.get("icons", []):
            self.assertTrue(icon["src"].startswith("/m/"))
            self.assertTrue((WEB / icon["src"].split("/")[-1]).is_file())

    @unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
    def test_inline_javascript_syntax(self) -> None:
        node = shutil.which("node")
        proc = subprocess.run([node, "--check", str(WEB / "app.js")], capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)


class WebclientStaticTests(unittest.TestCase):
    """bridge/webclient.py only maps the fixed /m allowlist into web/."""

    def test_web_dir(self) -> None:
        self.assertEqual(Path(webclient.WEB_DIR), WEB.resolve())
        self.assertTrue(WEB.is_dir())

    def test_serve_page_and_assets(self) -> None:
        expected = {
            "/m": ("index.html", "text/html"),
            "/m/": ("index.html", "text/html"),
            "/m/index.html": ("index.html", "text/html"),
            "/m/app.js": ("app.js", "text/javascript"),
            "/m/style.css": ("style.css", "text/css"),
            "/m/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
            "/m/icon.svg": ("icon.svg", "image/svg+xml"),
        }
        for route, (name, ctype) in expected.items():
            with self.subTest(route=route):
                served = webclient.serve(route)
                self.assertIsNotNone(served, route)
                body, content_type = served
                self.assertEqual(body, (WEB / name).read_bytes())
                self.assertIn(ctype, content_type)
                if name != "icon.svg":
                    self.assertIn("charset=utf-8", content_type)

    def test_query_string_and_trailing_hash_are_ignored(self) -> None:
        self.assertEqual(webclient.serve("/m?t=secret")[0], webclient.page())
        self.assertEqual(webclient.serve("/m/app.js?v=1#x")[0], (WEB / "app.js").read_bytes())
        # the query only selects the allow-listed route; it cannot name a file
        self.assertEqual(webclient.serve("/m?x=/m/app.js")[0], webclient.page())
        self.assertEqual(webclient.serve("/m/?t=x&next=/m/../bridge/bridge.py")[0], webclient.page())

    def test_unknown_and_traversal_routes_are_refused(self) -> None:
        for route in (
            "",
            "/",
            "/m/unknown.js",
            "/m/app.js/",
            "/m//app.js",
            "/m/../bridge/bridge.py",
            "/m/..%2fbridge.py",
            "/m/%2e%2e/bridge/bridge.py",
            "/m/..\\bridge\\bridge.py",
            "/bridge/bridge.py",
            "/m/../../VERSION.txt",
            "/m/app.js%00.html",
            "//evil.example/m",
            "/m/index.html/",
        ):
            with self.subTest(route=route):
                self.assertIsNone(webclient.serve(route))
                self.assertIsNone(webclient.route_file(route))
        self.assertIsNone(webclient.serve(None))  # type: ignore[arg-type]
        self.assertIsNone(webclient.route_file(None))  # type: ignore[arg-type]

    def test_read_file_cannot_escape_web_dir(self) -> None:
        self.assertEqual(webclient.read_file("index.html"), webclient.page())
        self.assertIsNone(webclient.read_file("../bridge/bridge.py"))
        self.assertIsNone(webclient.read_file("../VERSION.txt"))
        self.assertIsNone(webclient.read_file("..\\bridge\\bridge.py"))
        self.assertIsNone(webclient.read_file(str(ROOT / "VERSION.txt")))
        self.assertIsNone(webclient.read_file("/etc/passwd"))
        self.assertIsNone(webclient.read_file("C:\\Windows\\win.ini"))
        self.assertIsNone(webclient.read_file(""))
        self.assertIsNone(webclient.read_file("app.js\x00.html"))
        self.assertIsNone(webclient.read_file("missing.js"))
        self.assertEqual(webclient.read_file("app.js"), (WEB / "app.js").read_bytes())

    def test_content_type(self) -> None:
        self.assertTrue(webclient.content_type("x.html").startswith("text/html"))
        self.assertTrue(webclient.content_type("x.js").startswith("text/javascript"))
        self.assertTrue(webclient.content_type("x.css").startswith("text/css"))
        self.assertIn("manifest", webclient.content_type("x.webmanifest"))
        self.assertEqual(webclient.content_type("x.bin"), "application/octet-stream")

    def test_constants_used_by_wiring(self) -> None:
        self.assertEqual(webclient.FILES["/m"], "index.html")
        self.assertEqual(webclient.FILES["/m/app.js"], "app.js")
        self.assertEqual(webclient.FILES["/m/style.css"], "style.css")
        # WEB_DIR / FILES must not contain anything that could leave web/
        for name in webclient.FILES.values():
            self.assertNotIn("/", name)
            self.assertNotIn("\\", name)
            self.assertNotIn("..", name)
            self.assertTrue((WEB / name).is_file(), name)


class WebClientRouteTests(unittest.TestCase):
    """End-to-end checks of the proposed bridge wiring.

    A BridgeServer is created with a Handler subclass containing exactly the
    wiring snippet documented in bridge/webclient.py; bridge.py itself is not
    touched here.  One extra test probes the real bridge.Handler and skips
    until the lead wires the routes (it fails if /m sits behind require_auth).
    """

    TOKEN = "0123456789abcdef"

    @classmethod
    def setUpClass(cls) -> None:
        from urllib.parse import urlparse

        import bridge

        cls.bridge = bridge
        bridge.TOKEN = cls.TOKEN
        bridge.SECURITY.master_token = cls.TOKEN
        bridge.CACHE = bridge.RpcCache()
        bridge.LIMITER = bridge.RateLimiter()

        class WiredHandler(bridge.Handler):
            """The snippet from bridge/webclient.py, applied to the real Handler."""

            def _dispatch(self, method: str) -> None:
                if method == "GET":
                    asset = webclient.serve(urlparse(self.path).path)
                    if asset is not None:
                        self.send_web(asset[0], asset[1])
                        return
                super()._dispatch(method)

        cls.server = bridge.BridgeServer(("127.0.0.1", 0), WiredHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    def setUp(self) -> None:
        self.bridge.LIMITER = self.bridge.RateLimiter()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=3)

    def get(self, path: str, token: str = "", port: int = 0) -> tuple[int, str, bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", port or self.port, timeout=10)
        try:
            headers = {"X-Bridge-Token": token} if token else {}
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            body = response.read()
            return response.status, response.getheader("Content-Type") or "", body
        finally:
            conn.close()

    def test_wired_page_is_served_without_a_token(self) -> None:
        status, content_type, body = self.get("/m")
        self.assertEqual(status, 200)
        self.assertIn("text/html", content_type)
        self.assertEqual(body, webclient.page())
        # Same page with the token in the URL (handled client-side).
        status2, _, body2 = self.get("/m?t=" + self.TOKEN)
        self.assertEqual(status2, 200)
        self.assertEqual(body2, webclient.page())

    def test_wired_asset_routes(self) -> None:
        for route, ctype in (
            ("/m/app.js", "text/javascript"),
            ("/m/style.css", "text/css"),
            ("/m/manifest.webmanifest", "application/manifest+json"),
            ("/m/icon.svg", "image/svg+xml"),
            ("/m/", "text/html"),
        ):
            with self.subTest(route=route):
                asset_status, asset_type, asset_body = self.get(route)
                self.assertEqual(asset_status, 200, route)
                self.assertIn(ctype, asset_type)
                self.assertEqual(asset_body, webclient.serve(route)[0])

    def test_wired_security_headers(self) -> None:
        self.assertEqual(
            self.bridge.WEB_CSP,
            "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
            "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        )
        expected = {
            "Content-Security-Policy": self.bridge.WEB_CSP,
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        }
        for route in ("/m", "/m/", "/m/app.js", "/m/style.css", "/m/manifest.webmanifest", "/m/icon.svg"):
            with self.subTest(route=route):
                conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
                try:
                    conn.request("GET", route)
                    response = conn.getresponse()
                    response.read()
                    self.assertEqual(response.status, 200)
                    for name, value in expected.items():
                        # exactly one occurrence: the helper must not double-send headers
                        self.assertEqual(response.headers.get_all(name) or [], [value], name)
                finally:
                    conn.close()

    def test_real_handler_sets_security_headers_when_wired(self) -> None:
        server = self.bridge.BridgeServer(("127.0.0.1", 0), self.bridge.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            try:
                conn.request("GET", "/m")
                response = conn.getresponse()
                response.read()
            finally:
                conn.close()
            if response.status != 200:
                self.skipTest("bridge.py has not wired the web client yet")
            self.assertEqual(response.headers.get("Content-Security-Policy"), self.bridge.WEB_CSP)
            self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
            self.assertEqual(response.headers.get("Referrer-Policy"), "no-referrer")
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_wiring_exposes_nothing_outside_web(self) -> None:
        # Send the valid token so a refused lookup yields 404 (not a failed-auth count).
        for route in ("/m/../bridge/bridge.py", "/m/%2e%2e/bridge/bridge.py", "/web/app.js",
                      "/m/unknown.js", "/m/..%5cbridge%5cbridge.py"):
            with self.subTest(route=route):
                traversal_status, _, traversal_body = self.get(route, self.TOKEN)
                self.assertNotEqual(traversal_status, 200, route)
                self.assertNotIn(b"import webclient", traversal_body)
                self.assertNotIn(b"def _dispatch", traversal_body)

    def test_real_bridge_handler_still_skips_until_wired(self) -> None:
        """Probe the unmodified bridge.Handler; skip while routes are not wired."""
        server = self.bridge.BridgeServer(("127.0.0.1", 0), self.bridge.Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            status, _, _ = self.get("/m", port=port)
            if status == 200:
                self.assertEqual(self.get("/m", port=port)[2], webclient.page())
                for route, ctype in (("/m/app.js", "text/javascript"), ("/m/style.css", "text/css"),
                                     ("/m/manifest.webmanifest", "application/manifest+json")):
                    with self.subTest(route=route):
                        asset_status, asset_type, asset_body = self.get(route, port=port)
                        self.assertEqual(asset_status, 200, route)
                        self.assertIn(ctype, asset_type)
                        self.assertEqual(asset_body, webclient.serve(route)[0])
                return
            with_token = self.get("/m", self.TOKEN, port=port)
            if with_token[0] == 200 and with_token[2] == webclient.page():
                self.fail("/m is wired only after require_auth(); serve the web client BEFORE auth "
                          "(the login page must load without a token)")
            if with_token[0] == 404:
                self.skipTest("bridge.py has not wired the web client yet (see bridge/webclient.py docstring)")
            self.fail(f"unexpected GET /m response: {status} (with token: {with_token[0]})")
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
