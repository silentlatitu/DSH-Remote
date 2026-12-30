# SPDX-License-Identifier: Apache-2.0
"""Static regression checks for the dependency-free Android Markdown renderer.

The renderer is Java against android.text spans, so the Python unit test runner
cannot execute it. These checks lock in the public contract, the span types it
emits, the safety properties (no regex, no HTML execution) and the fact that
the chat message view actually calls it.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ANDROID_SRC = ROOT / "android" / "java" / "com" / "dsh" / "remote"


class AndroidMarkdownTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.markdown = (ANDROID_SRC / "Markdown.java").read_text(encoding="utf-8")
        cls.main = (ANDROID_SRC / "MainActivity.java").read_text(encoding="utf-8")
        start = cls.main.index("private View messageView(JSONObject message)")
        end = cls.main.index("private String toolCallSummary", start)
        cls.message_view = cls.main[start:end]

    def test_render_api_exists(self) -> None:
        self.assertIn("final class Markdown", self.markdown)
        self.assertIn(
            "static CharSequence render(String markdown, int textColor, int codeBackground, int linkColor)",
            self.markdown,
        )
        self.assertIn("static boolean hasLinks(CharSequence text)", self.markdown)

    def test_span_types_supported(self) -> None:
        for span in (
            "StyleSpan",
            "RelativeSizeSpan",
            "StrikethroughSpan",
            "TypefaceSpan",
            "BackgroundColorSpan",
            "ForegroundColorSpan",
            "ClickableSpan",
        ):
            self.assertIn(span, self.markdown, span)
        self.assertIn('new TypefaceSpan("monospace")', self.markdown)

    def test_block_syntax_handled(self) -> None:
        for token in (
            "isHorizontalRule",
            "stripClosingHashes",
            "listMarkerEnd",
            "fenceMarker",
            "parseLink",
            "QUOTE_BAR",
        ):
            self.assertIn(token, self.markdown, token)

    def test_no_regex_and_no_html_execution(self) -> None:
        # Skip the explanatory javadoc; the implementation itself must not use
        # regular expressions (backtracking risk) or interpret HTML.
        code = self.markdown.split("*/", 1)[1]
        self.assertNotIn("java.util.regex", code)
        self.assertNotIn("Pattern", code)
        self.assertNotIn("Html.", code)
        self.assertNotIn("fromHtml", code)
        self.assertNotIn("WebView", code)

    def test_only_safe_link_schemes(self) -> None:
        self.assertIn('"http://"', self.markdown)
        self.assertIn('"https://"', self.markdown)
        self.assertIn('"mailto:"', self.markdown)
        self.assertNotIn("javascript:", self.markdown.lower())
        self.assertIn("Intent.ACTION_VIEW", self.markdown)

    def test_message_view_uses_markdown_renderer(self) -> None:
        view = self.message_view
        self.assertIn("Markdown.render(displayText", view)
        self.assertIn("body.setText(rendered)", view)
        self.assertIn("Markdown.hasLinks(rendered)", view)
        self.assertIn("body.setMovementMethod(LinkMovementMethod.getInstance())", view)
        self.assertIn("body.setTextIsSelectable(true)", view)
        self.assertIn("box.addView(body)", view)
        # Meme placeholder removal and the follow/scroll helpers stay intact.
        self.assertIn("[表情:", view)
        self.assertIn("withoutMemes", view)
        self.assertIn("showMemes", view)
        self.assertIn("private void setAndFollow(TextView view, String text)", self.main)
        self.assertIn("private boolean chatAtBottom()", self.main)

    def test_link_movement_method_is_imported(self) -> None:
        self.assertIn("import android.text.method.LinkMovementMethod;", self.main)


if __name__ == "__main__":
    unittest.main()
