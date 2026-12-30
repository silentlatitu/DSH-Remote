// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.content.Context;
import android.content.Intent;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.TextPaint;
import android.text.style.BackgroundColorSpan;
import android.text.style.ClickableSpan;
import android.text.style.ForegroundColorSpan;
import android.text.style.RelativeSizeSpan;
import android.text.style.StrikethroughSpan;
import android.text.style.StyleSpan;
import android.text.style.TypefaceSpan;
import android.view.View;
import android.widget.Toast;
import java.util.ArrayList;
import java.util.List;

/**
 * Dependency-free Markdown to Android {@link Spanned} renderer for chat bodies.
 *
 * <p>Block syntax: ATX headings (1-6), fenced code blocks, blockquotes,
 * unordered/ordered lists (with simple task checkboxes) and horizontal rules.
 * Inline syntax: bold, italic, bold-italic, strikethrough, code spans, links
 * (with safe schemes only) and autolinks. Unrecognised markup is left as
 * literal text.</p>
 *
 * <p>Safety and performance: the output is only text plus Android spans - HTML
 * is never interpreted. Inline parsing is a hand-written character scanner
 * (no regular expressions, so no catastrophic backtracking) with a bounded
 * search budget and bounded emphasis nesting, so hostile or very long input
 * degrades to plain text instead of hanging or overflowing the stack.</p>
 */
final class Markdown {
    private static final int SPAN = Spanned.SPAN_EXCLUSIVE_EXCLUSIVE;
    private static final int MAX_INLINE_DEPTH = 12;
    private static final int MAX_QUOTE_DEPTH = 6;
    private static final float[] HEADING_SIZES = {1.6f, 1.45f, 1.3f, 1.18f, 1.08f, 1.0f};
    private static final String QUOTE_BAR = "\u258e ";
    private static final String RULE =
            "\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
            + "\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500";

    private Markdown() {}

    /**
     * Renders Markdown into a SpannableStringBuilder suitable for a TextView.
     *
     * @param textColor      base text colour (used for code text and dimmed rules)
     * @param codeBackground translucent or solid background behind code
     * @param linkColor      colour and underline for links, bullets and numbers
     */
    static CharSequence render(String markdown, int textColor, int codeBackground, int linkColor) {
        SpannableStringBuilder out = new SpannableStringBuilder();
        if (markdown == null || markdown.isEmpty()) return out;
        String source = markdown.replace("\r\n", "\n").replace('\r', '\n');
        int[] budget = {Math.max(16384, source.length() * 24)};
        List<String> lines = splitLines(source);
        int total = lines.size();
        int index = 0;
        while (index < total) {
            String line = lines.get(index);
            String fence = fenceMarker(line);
            if (fence != null) {
                // Gather the whole fence in one go so a code block is a single span.
                int close = index + 1;
                while (close < total) {
                    String candidate = fenceMarker(lines.get(close));
                    if (candidate != null && candidate.charAt(0) == fence.charAt(0)
                            && candidate.length() >= fence.length()) break;
                    close++;
                }
                int start = out.length();
                for (int k = index + 1; k < close; k++) {
                    if (k > index + 1) out.append('\n');
                    out.append(lines.get(k));
                }
                int end = out.length();
                if (end > start) {
                    out.setSpan(new TypefaceSpan("monospace"), start, end, SPAN);
                    out.setSpan(new BackgroundColorSpan(codeBackground), start, end, SPAN);
                    out.setSpan(new ForegroundColorSpan(textColor), start, end, SPAN);
                    out.setSpan(new RelativeSizeSpan(0.94f), start, end, SPAN);
                }
                index = close < total ? close + 1 : total;
            } else {
                appendBlock(out, line, textColor, codeBackground, linkColor, budget);
                index++;
            }
            if (index < total) out.append('\n');
        }
        return out;
    }

    /** True when the rendered text contains at least one clickable link span. */
    static boolean hasLinks(CharSequence text) {
        if (!(text instanceof Spanned)) return false;
        Spanned spanned = (Spanned) text;
        return spanned.getSpans(0, spanned.length(), LinkSpan.class).length > 0;
    }

    // ------------------------------------------------------------------ blocks

    private static List<String> splitLines(String source) {
        List<String> lines = new ArrayList<>();
        int start = 0;
        while (true) {
            int end = source.indexOf('\n', start);
            if (end < 0) {
                lines.add(source.substring(start));
                return lines;
            }
            lines.add(source.substring(start, end));
            start = end + 1;
        }
    }

    /** Returns the run of fence characters when the line opens/closes a code fence. */
    private static String fenceMarker(String line) {
        int p = 0;
        while (p < line.length() && p < 4 && line.charAt(p) == ' ') p++;
        if (p > 3 || p + 3 > line.length()) return null;
        char c = line.charAt(p);
        if (c != '`' && c != '~') return null;
        int q = p;
        while (q < line.length() && line.charAt(q) == c) q++;
        if (q - p < 3) return null;
        return line.substring(p, q);
    }

    private static void appendBlock(SpannableStringBuilder out, String line, int textColor,
                                    int codeBackground, int linkColor, int[] budget) {
        int indent = 0;
        while (indent < line.length() && indent < 4
                && (line.charAt(indent) == ' ' || line.charAt(indent) == '\t')) indent++;
        String rest = line.substring(indent);
        if (indent < 4 && !rest.isEmpty()) {
            String trimmed = rest.trim();
            if (trimmed.isEmpty()) return;

            if (isHorizontalRule(trimmed)) {
                int start = out.length();
                out.append(RULE);
                int end = out.length();
                out.setSpan(new ForegroundColorSpan(withAlpha(textColor, 0.35f)), start, end, SPAN);
                out.setSpan(new RelativeSizeSpan(0.8f), start, end, SPAN);
                return;
            }

            int hashes = 0;
            while (hashes < rest.length() && hashes < 6 && rest.charAt(hashes) == '#') hashes++;
            if (hashes > 0 && (hashes == rest.length() || rest.charAt(hashes) == ' '
                    || rest.charAt(hashes) == '\t')) {
                String content = stripClosingHashes(rest.substring(hashes).trim());
                int start = out.length();
                inline(out, content, 0, content.length(), textColor, codeBackground, linkColor, budget, 0);
                int end = out.length();
                if (end > start) {
                    out.setSpan(new RelativeSizeSpan(HEADING_SIZES[hashes - 1]), start, end, SPAN);
                    out.setSpan(new StyleSpan(Typeface.BOLD), start, end, SPAN);
                }
                return;
            }

            if (rest.charAt(0) == '>') {
                String content = rest;
                int level = 0;
                while (level < MAX_QUOTE_DEPTH && !content.isEmpty() && content.charAt(0) == '>') {
                    content = content.substring(1);
                    if (!content.isEmpty() && (content.charAt(0) == ' ' || content.charAt(0) == '\t')) {
                        content = content.substring(1);
                    }
                    level++;
                }
                for (int q = 0; q < level; q++) {
                    int start = out.length();
                    out.append(QUOTE_BAR);
                    out.setSpan(new ForegroundColorSpan(withAlpha(linkColor, 0.55f)), start, out.length(), SPAN);
                }
                inline(out, content, 0, content.length(), textColor, codeBackground, linkColor, budget, 0);
                return;
            }

            int markerEnd = listMarkerEnd(rest);
            if (markerEnd > 0) {
                boolean ordered = rest.charAt(0) >= '0' && rest.charAt(0) <= '9';
                if (indent > 0) out.append(line, 0, indent);
                if (ordered) {
                    int start = out.length();
                    out.append(rest, 0, markerEnd);
                    int digits = 0;
                    while (digits < rest.length() && Character.isDigit(rest.charAt(digits))) digits++;
                    out.setSpan(new ForegroundColorSpan(linkColor), start, start + digits, SPAN);
                } else {
                    int start = out.length();
                    out.append("\u2022 ");
                    out.setSpan(new ForegroundColorSpan(linkColor), start, out.length(), SPAN);
                }
                String content = rest.substring(markerEnd);
                if (content.length() >= 4 && content.charAt(0) == '[' && content.charAt(2) == ']'
                        && (content.charAt(3) == ' ' || content.charAt(3) == '\t')) {
                    char mark = content.charAt(1);
                    if (mark == ' ' || mark == 'x' || mark == 'X') {
                        out.append(mark == ' ' ? "\u2610 " : "\u2611 ");
                        content = content.substring(4);
                    }
                }
                inline(out, content, 0, content.length(), textColor, codeBackground, linkColor, budget, 0);
                return;
            }
        }
        inline(out, line, 0, line.length(), textColor, codeBackground, linkColor, budget, 0);
    }

    private static boolean isHorizontalRule(String trimmed) {
        if (trimmed.length() < 3) return false;
        char marker = 0;
        int count = 0;
        for (int i = 0; i < trimmed.length(); i++) {
            char c = trimmed.charAt(i);
            if (c == ' ' || c == '\t') continue;
            if (c != '-' && c != '*' && c != '_') return false;
            if (marker == 0) marker = c;
            else if (marker != c) return false;
            count++;
        }
        return count >= 3;
    }

    private static String stripClosingHashes(String text) {
        int end = text.length();
        while (end > 0 && text.charAt(end - 1) == '#') end--;
        if (end == text.length()) return text;
        if (end == 0) return "";
        if (text.charAt(end - 1) == ' ' || text.charAt(end - 1) == '\t') return text.substring(0, end).trim();
        return text;
    }

    /** Index just past an unordered/ordered list marker and its padding, or -1. */
    private static int listMarkerEnd(String s) {
        int len = s.length();
        if (len >= 2 && (s.charAt(0) == '-' || s.charAt(0) == '*' || s.charAt(0) == '+')
                && (s.charAt(1) == ' ' || s.charAt(1) == '\t')) {
            int p = 2;
            while (p < len && (s.charAt(p) == ' ' || s.charAt(p) == '\t')) p++;
            return p;
        }
        int p = 0;
        while (p < len && p < 9 && s.charAt(p) >= '0' && s.charAt(p) <= '9') p++;
        if (p > 0 && p + 1 < len && (s.charAt(p) == '.' || s.charAt(p) == ')')
                && (s.charAt(p + 1) == ' ' || s.charAt(p + 1) == '\t')) {
            int q = p + 2;
            while (q < len && q - p < 4 && (s.charAt(q) == ' ' || s.charAt(q) == '\t')) q++;
            return q;
        }
        return -1;
    }

    // ------------------------------------------------------------------ inline

    private static void inline(SpannableStringBuilder out, String s, int from, int to,
                               int textColor, int codeBackground, int linkColor,
                               int[] budget, int depth) {
        if (from >= to) return;
        if (depth > MAX_INLINE_DEPTH) {
            out.append(s, from, to);
            return;
        }
        int i = from;
        int plain = from;
        while (i < to) {
            if (budget[0] <= 0) break;
            char c = s.charAt(i);
            if (c == '\\') {
                if (i + 1 < to && isEscapable(s.charAt(i + 1))) {
                    out.append(s, plain, i);
                    out.append(s.charAt(i + 1));
                    i += 2;
                    plain = i;
                    continue;
                }
                i++;
                continue;
            }
            if (c == '`') {
                int run = runLength(s, i, to, '`');
                int close = findBacktickClose(s, i + run, to, run, budget);
                if (close < 0) {
                    i += run;
                    continue;
                }
                out.append(s, plain, i);
                String code = s.substring(i + run, close);
                if (code.length() >= 2 && code.charAt(0) == ' ' && code.charAt(code.length() - 1) == ' '
                        && !isAllSpaces(code)) {
                    code = code.substring(1, code.length() - 1);
                }
                int start = out.length();
                out.append(code);
                int end = out.length();
                if (end > start) applyCodeSpan(out, start, end, textColor, codeBackground);
                i = close + run;
                plain = i;
                continue;
            }
            if (c == '*' || c == '_') {
                out.append(s, plain, i);
                int next = tryEmphasis(out, s, i, to, c, textColor, codeBackground, linkColor, budget, depth);
                plain = i;
                if (next > i) {
                    i = next;
                    plain = i;
                } else {
                    // No emphasis starts in this run: skip the rest of it too, so a
                    // long run of '*' or '_' cannot trigger quadratic re-scanning.
                    i += runLength(s, i, to, c);
                }
                continue;
            }
            if (c == '~') {
                if (i + 2 < to && s.charAt(i + 1) == '~' && !Character.isWhitespace(s.charAt(i + 2))) {
                    int close = findClosing(s, i + 2, to, '~', 2, false, budget);
                    if (close >= 0) {
                        out.append(s, plain, i);
                        int start = out.length();
                        inline(out, s, i + 2, close, textColor, codeBackground, linkColor, budget, depth + 1);
                        int end = out.length();
                        if (end > start) out.setSpan(new StrikethroughSpan(), start, end, SPAN);
                        i = close + 2;
                        plain = i;
                        continue;
                    }
                }
                i++;
                continue;
            }
            if (c == '[' || c == '!') {
                int open = c == '[' ? i : (i + 1 < to && s.charAt(i + 1) == '[' ? i + 1 : -1);
                if (open >= 0) {
                    LinkMatch link = parseLink(s, open, to, budget);
                    if (link != null) {
                        out.append(s, plain, i);
                        int start = out.length();
                        String label = link.label.isEmpty() ? link.url : link.label;
                        inline(out, label, 0, label.length(), textColor, codeBackground, linkColor, budget, depth + 1);
                        int end = out.length();
                        if (end > start) out.setSpan(new LinkSpan(link.url, linkColor), start, end, SPAN);
                        i = link.end;
                        plain = i;
                        continue;
                    }
                }
                i++;
                continue;
            }
            if (c == '<') {
                int close = s.indexOf('>', i + 1);
                boolean found = charge(budget, (close > i && close < to ? close : to) - i + 1);
                if (found && close > i + 1 && close < to) {
                    String candidate = s.substring(i + 1, close);
                    if (isSafeUrl(candidate)) {
                        out.append(s, plain, i);
                        int start = out.length();
                        out.append(candidate);
                        out.setSpan(new LinkSpan(candidate, linkColor), start, out.length(), SPAN);
                        i = close + 1;
                        plain = i;
                        continue;
                    }
                }
                if (budget[0] <= 0) break;
                i++;
                continue;
            }
            i++;
        }
        out.append(s, plain, to);
    }

    private static void applyCodeSpan(SpannableStringBuilder out, int start, int end,
                                      int textColor, int codeBackground) {
        out.setSpan(new TypefaceSpan("monospace"), start, end, SPAN);
        out.setSpan(new BackgroundColorSpan(codeBackground), start, end, SPAN);
        out.setSpan(new ForegroundColorSpan(textColor), start, end, SPAN);
        out.setSpan(new RelativeSizeSpan(0.94f), start, end, SPAN);
    }

    /**
     * Tries to parse emphasis starting at {@code i}. Returns the index just past
     * the closing run on success, or -1 when the run is not valid emphasis.
     */
    private static int tryEmphasis(SpannableStringBuilder out, String s, int i, int to, char c,
                                   int textColor, int codeBackground, int linkColor,
                                   int[] budget, int depth) {
        int run = runLength(s, i, to, c);
        int longest = run >= 3 ? 3 : run;
        for (int len = longest; len >= 1; len--) {
            if (i + len >= to) continue;
            if (Character.isWhitespace(s.charAt(i + len))) continue;
            if (c == '_' && i > 0 && isWordChar(s.charAt(i - 1))) continue;
            int close = findClosing(s, i + len, to, c, len, c == '_', budget);
            if (close < 0) continue;
            int start = out.length();
            inline(out, s, i + len, close, textColor, codeBackground, linkColor, budget, depth + 1);
            int end = out.length();
            if (end == start) continue;
            int style = len == 3 ? Typeface.BOLD_ITALIC : len == 2 ? Typeface.BOLD : Typeface.ITALIC;
            out.setSpan(new StyleSpan(style), start, end, SPAN);
            return close + len;
        }
        return -1;
    }

    /** Finds a closing delimiter run at least {@code minRun} long. */
    private static int findClosing(String s, int from, int to, char c, int minRun,
                                   boolean underscore, int[] budget) {
        int i = from;
        while (i < to) {
            int idx = s.indexOf(c, i);
            if (idx < 0 || idx >= to) return -1;
            if (!charge(budget, idx - i + 1)) return -1;
            int run = runLength(s, idx, to, c);
            if (isEscaped(s, idx, budget)) {
                i = idx + run;
                continue;
            }
            if (run < minRun) {
                i = idx + run;
                continue;
            }
            if (minRun == 1 && run >= 2) {
                i = idx + run;
                continue;
            }
            if (idx <= from) {
                i = idx + run;
                continue;
            }
            if (Character.isWhitespace(s.charAt(idx - 1))) {
                i = idx + run;
                continue;
            }
            if (underscore) {
                int after = idx + run;
                if (after < to && isWordChar(s.charAt(after))) {
                    i = idx + run;
                    continue;
                }
            }
            return idx;
        }
        return -1;
    }

    private static int findBacktickClose(String s, int from, int to, int run, int[] budget) {
        int i = from;
        while (i < to) {
            int idx = s.indexOf('`', i);
            if (idx < 0 || idx >= to) return -1;
            if (!charge(budget, idx - i + 1)) return -1;
            int other = runLength(s, idx, to, '`');
            if (other == run) return idx;
            i = idx + other;
        }
        return -1;
    }

    private static boolean isEscaped(String s, int index, int[] budget) {
        int p = index - 1;
        int slashes = 0;
        while (p >= 0 && s.charAt(p) == '\\') {
            slashes++;
            p--;
            if (!charge(budget, 1)) return true;
        }
        return (slashes & 1) == 1;
    }

    private static int runLength(String s, int from, int to, char c) {
        int p = from;
        while (p < to && s.charAt(p) == c) p++;
        return p - from;
    }

    private static boolean isAllSpaces(String s) {
        for (int i = 0; i < s.length(); i++) {
            if (!Character.isWhitespace(s.charAt(i))) return false;
        }
        return true;
    }

    private static boolean isEscapable(char c) {
        return "\\`*_{}[]()#+-.!~|<>".indexOf(c) >= 0;
    }

    private static boolean isWordChar(char c) {
        return Character.isLetterOrDigit(c);
    }

    private static boolean charge(int[] budget, int cost) {
        budget[0] -= cost;
        return budget[0] > 0;
    }

    // ------------------------------------------------------------------ links

    private static final class LinkMatch {
        final String label;
        final String url;
        final int end;

        LinkMatch(String label, String url, int end) {
            this.label = label;
            this.url = url;
            this.end = end;
        }
    }

    /**
     * Parses {@code [label](url)} starting at {@code open} (which must point at
     * '['). Returns null when the syntax is not recognised or the URL scheme is
     * not one we are willing to open.
     */
    private static LinkMatch parseLink(String s, int open, int to, int[] budget) {
        int labelEnd = -1;
        int depth = 0;
        int i = open;
        while (i < to) {
            if (!charge(budget, 1)) return null;
            char ch = s.charAt(i);
            if (ch == '\\' && i + 1 < to) {
                i += 2;
                continue;
            }
            if (ch == '`') {
                int run = runLength(s, i, to, '`');
                int close = findBacktickClose(s, i + run, to, run, budget);
                if (close >= 0) {
                    i = close + run;
                    continue;
                }
                i += run;
                continue;
            }
            if (ch == '[') {
                depth++;
            } else if (ch == ']') {
                depth--;
                if (depth == 0) {
                    labelEnd = i;
                    break;
                }
            }
            i++;
        }
        if (labelEnd < 0 || labelEnd + 1 >= to || s.charAt(labelEnd + 1) != '(') return null;

        int p = labelEnd + 2;
        int paren = 0;
        int urlEnd = -1;
        while (p < to) {
            if (!charge(budget, 1)) return null;
            char ch = s.charAt(p);
            if (ch == '\\' && p + 1 < to) {
                p += 2;
                continue;
            }
            if (ch == '(') {
                paren++;
            } else if (ch == ')') {
                if (paren == 0) {
                    urlEnd = p;
                    break;
                }
                paren--;
            }
            p++;
        }
        if (urlEnd < 0) return null;
        String inner = s.substring(labelEnd + 2, urlEnd).trim();
        if (inner.isEmpty()) return null;
        String url;
        if (inner.charAt(0) == '<') {
            int gt = inner.indexOf('>');
            if (gt < 0) return null;
            url = inner.substring(1, gt).trim();
        } else {
            int ws = -1;
            for (int k = 0; k < inner.length(); k++) {
                if (Character.isWhitespace(inner.charAt(k))) {
                    ws = k;
                    break;
                }
            }
            url = ws < 0 ? inner : inner.substring(0, ws);
        }
        if (url.isEmpty()) return null;
        url = unescape(url);
        if (!isSafeUrl(url)) return null;
        return new LinkMatch(s.substring(open + 1, labelEnd), url, urlEnd + 1);
    }

    private static String unescape(String s) {
        if (s.indexOf('\\') < 0) return s;
        StringBuilder b = new StringBuilder(s.length());
        for (int i = 0; i < s.length(); i++) {
            char ch = s.charAt(i);
            if (ch == '\\' && i + 1 < s.length() && isEscapable(s.charAt(i + 1))) {
                b.append(s.charAt(i + 1));
                i++;
            } else {
                b.append(ch);
            }
        }
        return b.toString();
    }

    /** Only web and mail links are opened; other schemes stay literal text. */
    private static boolean isSafeUrl(String url) {
        if (url == null || url.isEmpty()) return false;
        String lower = url.toLowerCase(java.util.Locale.ROOT);
        if (lower.startsWith("http://")) return url.length() > 7;
        if (lower.startsWith("https://")) return url.length() > 8;
        if (lower.startsWith("mailto:")) return url.length() > 7;
        return false;
    }

    /** Clickable, coloured, underlined link that opens the system dialer/browser. */
    private static final class LinkSpan extends ClickableSpan {
        private final String url;
        private final int color;

        LinkSpan(String url, int color) {
            this.url = url;
            this.color = color;
        }

        @Override
        public void updateDrawState(TextPaint ds) {
            ds.setColor(color);
            ds.setUnderlineText(true);
        }

        @Override
        public void onClick(View widget) {
            Context context = widget.getContext();
            try {
                Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
                intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(intent);
            } catch (Exception e) {
                Toast.makeText(context, "无法打开链接", Toast.LENGTH_SHORT).show();
            }
        }
    }

    private static int withAlpha(int color, float alpha) {
        int a = Math.round(((color >>> 24) & 0xff) * alpha);
        return (a << 24) | (color & 0x00ffffff);
    }
}
