// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Intent;
import android.graphics.Path;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import java.util.Locale;

/**
 * AccessibilityService that lets the PC drive the phone: tap/swipe gestures,
 * global navigation keys and setting text in the focused input field.
 *
 * <p>The user must enable "DSH Remote 手机控制" in system accessibility settings
 * before any of these methods can succeed.
 */
public class PhoneControlService extends AccessibilityService {
    private static volatile PhoneControlService instance;

    /** Returns the connected service, or null when accessibility is not enabled. */
    static PhoneControlService getInstance() {
        return instance;
    }

    @Override protected void onServiceConnected() {
        super.onServiceConnected();
        instance = this;
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {
        // Gesture/text commands are initiated by PhoneControlPoller; no events are needed.
    }

    @Override public void onInterrupt() {
        // Nothing to interrupt: gestures are short and stateless.
    }

    @Override public boolean onUnbind(Intent intent) {
        if (instance == this) instance = null;
        return super.onUnbind(intent);
    }

    @Override public void onDestroy() {
        if (instance == this) instance = null;
        super.onDestroy();
    }

    /** Single tap at (x, y) in screen pixels. */
    public boolean tap(float x, float y) {
        if (!validPoint(x, y)) return false;
        Path path = new Path();
        path.moveTo(x, y);
        return dispatch(new GestureDescription.Builder()
            .addStroke(new GestureDescription.StrokeDescription(path, 0, 80))
            .build());
    }

    /** Straight-line swipe from (x1, y1) to (x2, y2) taking durationMs milliseconds. */
    public boolean swipe(float x1, float y1, float x2, float y2, long durationMs) {
        if (!validPoint(x1, y1) || !validPoint(x2, y2)) return false;
        if (durationMs < 1) durationMs = 1;
        if (durationMs > 60000) durationMs = 60000;
        Path path = new Path();
        path.moveTo(x1, y1);
        path.lineTo(x2, y2);
        return dispatch(new GestureDescription.Builder()
            .addStroke(new GestureDescription.StrokeDescription(path, 0, durationMs))
            .build());
    }

    private boolean dispatch(GestureDescription gesture) {
        return dispatchGesture(gesture, null, null);
    }

    private static boolean validPoint(float x, float y) {
        return !Float.isNaN(x) && !Float.isInfinite(x) && !Float.isNaN(y) && !Float.isInfinite(y) && x >= 0 && y >= 0;
    }

    /** Performs a global action: "back", "home" or "recents". */
    public boolean global(String action) {
        if (action == null) return false;
        int code;
        switch (action.trim().toLowerCase(Locale.ROOT)) {
            case "back": code = GLOBAL_ACTION_BACK; break;
            case "home": code = GLOBAL_ACTION_HOME; break;
            case "recents": code = GLOBAL_ACTION_RECENTS; break;
            default: return false;
        }
        return performGlobalAction(code);
    }

    /** Replaces the text of the currently focused input field (ACTION_SET_TEXT). */
    public boolean text(String value) {
        AccessibilityNodeInfo root = getRootInActiveWindow();
        if (root == null) return false;
        AccessibilityNodeInfo focused = root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (focused == null || !focused.isEditable()) return false;
        Bundle arguments = new Bundle();
        arguments.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, value == null ? "" : value);
        return focused.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, arguments);
    }
}
