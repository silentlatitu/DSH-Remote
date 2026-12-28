// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.graphics.Color;
import android.text.SpannableString;
import android.text.SpannableStringBuilder;
import android.text.style.ForegroundColorSpan;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class Ansi {
    private static final Pattern CODES = Pattern.compile("\\u001b\\[([0-9;]*)m");

    private static final int DEFAULT_COLOR = Color.rgb(233, 237, 245);

    static SpannableStringBuilder render(String text) { return render(text, DEFAULT_COLOR); }

    static SpannableStringBuilder render(String text, int defaultColor) {
        SpannableStringBuilder result = new SpannableStringBuilder();
        Matcher matcher = CODES.matcher(text);
        int color = defaultColor, start = 0;
        while (matcher.find()) {
            append(result, text.substring(start, matcher.start()), color);
            String code = matcher.group(1);
            if (code.equals("0") || code.isEmpty()) color = defaultColor;
            else if (code.equals("30")) color = Color.DKGRAY;
            else if (code.equals("31")) color = Color.rgb(244, 100, 100);
            else if (code.equals("32")) color = Color.rgb(80, 210, 130);
            else if (code.equals("33")) color = Color.rgb(240, 200, 80);
            else if (code.equals("34")) color = Color.rgb(100, 170, 255);
            else if (code.equals("35")) color = Color.rgb(220, 130, 240);
            else if (code.equals("36")) color = Color.rgb(80, 210, 210);
            start = matcher.end();
        }
        append(result, text.substring(start), color);
        return result;
    }

    private static void append(SpannableStringBuilder target, String text, int color) {
        if (text.isEmpty()) return;
        int start = target.length();
        target.append(text);
        target.setSpan(new ForegroundColorSpan(color), start, target.length(), 0);
    }
}
