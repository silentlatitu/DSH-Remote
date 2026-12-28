// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.media.AudioManager;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.os.VibratorManager;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Polls the bridge for PC-issued phone commands on a background daemon thread
 * while MainActivity is alive, executes them and posts every result back.
 *
 * <p>Credentials come from the same SharedPreferences("dsh_remote") the main
 * activity uses: serverBase, serverToken and totpSecret.
 */
final class PhoneControlPoller {
    private static final String PREFS = "dsh_remote";
    private static final String DEFAULT_BASE = "http://127.0.0.1:8770";
    private static final long INTERVAL_MS = 1200;
    private static final long IDLE_MS = 15000;
    private static final int CONNECT_TIMEOUT_MS = 5000;
    private static final int READ_TIMEOUT_MS = 12000;
    private static final Object LOCK = new Object();
    private static boolean running;   // guarded by LOCK
    private static long generation;   // guarded by LOCK
    private static Thread worker;     // guarded by LOCK

    private PhoneControlPoller() { }

    /** Starts the single poller thread if it is not already running. */
    static void start(Context context) {
        if (context == null) return;
        final Context app = context.getApplicationContext();
        synchronized (LOCK) {
            if (running && worker != null && worker.isAlive()) return;
            running = true;
            final long mine = ++generation;
            Thread thread = new Thread(() -> loop(app, mine), "dsh-phone-control");
            thread.setDaemon(true);
            worker = thread;
            thread.start();
        }
    }

    /** Stops the poller thread (it exits after the current request/timeout). */
    static void stop() {
        Thread thread;
        synchronized (LOCK) {
            running = false;
            generation++;
            thread = worker;
            worker = null;
        }
        if (thread != null) thread.interrupt();
    }

    private static boolean active(long mine) {
        synchronized (LOCK) { return running && generation == mine; }
    }

    private static void loop(Context context, long mine) {
        while (active(mine)) {
            boolean ready = false;
            try {
                SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
                String token = prefs.getString("serverToken", "");
                ready = token != null && !token.trim().isEmpty();
                // Unpaired/empty-token installs must not hit the default
                // 127.0.0.1:8770 every 1.2 s; stay idle until a token exists.
                if (ready) pollOnce(context);
            } catch (Exception error) {
                // Bridge unreachable / bad reply: keep the daemon alive and retry.
            }
            if (!active(mine)) return;
            try {
                Thread.sleep(ready ? INTERVAL_MS : IDLE_MS);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return;
            }
        }
    }

    private static void pollOnce(Context context) throws Exception {
        SharedPreferences prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        String token = prefs.getString("serverToken", "");
        token = token == null ? "" : token.trim();
        if (token.isEmpty()) return;
        String base = prefs.getString("serverBase", DEFAULT_BASE);
        base = base == null ? "" : base.trim();
        if (base.isEmpty()) {
            String remote = prefs.getString("remoteUrl", "");
            base = remote == null ? "" : remote.trim();
        }
        if (base.isEmpty()) return;
        while (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        String otpSecret = prefs.getString("totpSecret", "");

        String device = (Build.MANUFACTURER + " " + Build.MODEL).trim();
        String path = "/api/phone/commands?device=" + URLEncoder.encode(device, "UTF-8");
        JSONObject response = new JSONObject(request(base + path, "GET", null, token, otpSecret));
        JSONArray commands = response.optJSONArray("commands");
        if (commands == null) return;
        for (int index = 0; index < commands.length(); index++) {
            JSONObject command = commands.optJSONObject(index);
            if (command == null) continue;
            String id = command.optString("id", "");
            if (id.isEmpty()) continue;
            JSONObject reply = new JSONObject();
            reply.put("id", id);
            try {
                reply.put("result", execute(context, command));
                reply.put("ok", true);
            } catch (Exception error) {
                String message = error.getMessage();
                reply.put("ok", false);
                reply.put("error", message == null || message.isEmpty() ? error.getClass().getSimpleName() : message);
            }
            postResult(base, reply, token, otpSecret);
        }
    }

    /** Posts one result, retrying once after a short pause if the bridge is unreachable. */
    private static void postResult(String base, JSONObject reply, String token, String otpSecret) {
        for (int attempt = 0; attempt < 2; attempt++) {
            try {
                request(base + "/api/phone/result", "POST", reply.toString(), token, otpSecret);
                return;
            } catch (Exception error) {
                if (attempt == 1) return;
                try {
                    Thread.sleep(250);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    return;
                }
            }
        }
    }

    private static PhoneControlService requireService() {
        PhoneControlService service = PhoneControlService.getInstance();
        if (service == null) throw new IllegalStateException("accessibility_not_enabled");
        return service;
    }

    private static double number(JSONObject command, String key) {
        return command.optDouble(key, Double.NaN);
    }

    private static Object execute(Context context, JSONObject command) throws Exception {
        String action = command.optString("action", "").trim().toLowerCase(Locale.ROOT);
        switch (action) {
            case "tap": {
                double x = number(command, "x");
                double y = number(command, "y");
                if (Double.isNaN(x) || Double.isNaN(y) || x < 0 || y < 0) throw new IllegalArgumentException("invalid_coordinates");
                if (!requireService().tap((float) x, (float) y)) throw new IllegalStateException("gesture_rejected");
                return true;
            }
            case "swipe": {
                double x1 = number(command, "x1");
                double y1 = number(command, "y1");
                double x2 = number(command, "x2");
                double y2 = number(command, "y2");
                if (Double.isNaN(x1) || Double.isNaN(y1) || Double.isNaN(x2) || Double.isNaN(y2) || x1 < 0 || y1 < 0 || x2 < 0 || y2 < 0) {
                    throw new IllegalArgumentException("invalid_coordinates");
                }
                double duration = number(command, "duration");
                long ms = Double.isNaN(duration) ? 300 : (long) Math.max(1, Math.min(duration, 60000));
                if (!requireService().swipe((float) x1, (float) y1, (float) x2, (float) y2, ms)) {
                    throw new IllegalStateException("gesture_rejected");
                }
                return true;
            }
            case "key": {
                String key = command.optString("key", "").trim().toLowerCase(Locale.ROOT);
                if (!requireService().global(key)) throw new IllegalArgumentException("unknown_key");
                return true;
            }
            case "text": {
                String value = command.optString("text", "");
                if (!requireService().text(value)) throw new IllegalStateException("text_failed");
                return true;
            }
            case "open": {
                String packageName = command.optString("package", "").trim();
                if (packageName.isEmpty()) throw new IllegalArgumentException("package_required");
                Intent launch = context.getPackageManager().getLaunchIntentForPackage(packageName);
                if (launch == null) throw new IllegalArgumentException("package_not_found");
                launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(launch);
                return packageName;
            }
            case "url": {
                String value = command.optString("url", "").trim();
                Uri uri = Uri.parse(value);
                String scheme = uri.getScheme();
                boolean http = "http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme);
                if (!http || uri.getHost() == null) throw new IllegalArgumentException("invalid_url");
                Intent view = new Intent(Intent.ACTION_VIEW, uri);
                view.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                context.startActivity(view);
                return value;
            }
            case "toast": {
                String message = command.optString("message", command.optString("text", ""));
                new Handler(Looper.getMainLooper()).post(() -> Toast.makeText(context, message, Toast.LENGTH_SHORT).show());
                return true;
            }
            case "vibrate": {
                double seconds = number(command, "ms");
                long ms = Double.isNaN(seconds) ? 300 : (long) seconds;
                ms = Math.max(1, Math.min(ms, 60000));
                vibrate(context, ms);
                return ms;
            }
            case "volume": {
                String direction = command.optString("direction", "").trim().toLowerCase(Locale.ROOT);
                int adjustment;
                switch (direction) {
                    case "up": adjustment = AudioManager.ADJUST_RAISE; break;
                    case "down": adjustment = AudioManager.ADJUST_LOWER; break;
                    case "mute": adjustment = AudioManager.ADJUST_MUTE; break;
                    default: throw new IllegalArgumentException("unknown_volume_direction");
                }
                AudioManager audio = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
                if (audio == null) throw new IllegalStateException("audio_unavailable");
                audio.adjustStreamVolume(AudioManager.STREAM_MUSIC, adjustment, AudioManager.FLAG_SHOW_UI);
                JSONObject result = new JSONObject();
                result.put("direction", direction);
                result.put("level", audio.getStreamVolume(AudioManager.STREAM_MUSIC));
                result.put("max", audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC));
                return result;
            }
            case "clipboard_set": {
                ClipboardManager clipboard = (ClipboardManager) context.getSystemService(Context.CLIPBOARD_SERVICE);
                if (clipboard == null) throw new IllegalStateException("clipboard_unavailable");
                clipboard.setPrimaryClip(ClipData.newPlainText("DSH Remote", command.optString("text", "")));
                return true;
            }
            default:
                throw new IllegalArgumentException("unknown_action");
        }
    }

    @SuppressWarnings("deprecation")
    private static void vibrate(Context context, long ms) {
        Vibrator vibrator;
        if (Build.VERSION.SDK_INT >= 31) {
            VibratorManager manager = (VibratorManager) context.getSystemService(Context.VIBRATOR_MANAGER_SERVICE);
            vibrator = manager == null ? null : manager.getDefaultVibrator();
        } else {
            vibrator = (Vibrator) context.getSystemService(Context.VIBRATOR_SERVICE);
        }
        if (vibrator == null || !vibrator.hasVibrator()) throw new IllegalStateException("vibrator_unavailable");
        if (Build.VERSION.SDK_INT >= 26) vibrator.vibrate(VibrationEffect.createOneShot(ms, VibrationEffect.DEFAULT_AMPLITUDE));
        else vibrator.vibrate(ms);
    }

    /** Minimal authenticated JSON request; mirrors MainActivity's httpGet/httpPost headers. */
    private static String request(String url, String method, String payload, String token, String otpSecret) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        try {
            connection.setConnectTimeout(CONNECT_TIMEOUT_MS);
            connection.setReadTimeout(READ_TIMEOUT_MS);
            connection.setRequestMethod(method);
            connection.setUseCaches(false);
            connection.setRequestProperty("X-Bridge-Token", token == null ? "" : token);
            connection.setRequestProperty("X-DSH-Client", "android");
            connection.setRequestProperty("Accept", "application/json");
            String otp = Totp.now(otpSecret);
            if (!otp.isEmpty()) connection.setRequestProperty("X-Bridge-OTP", otp);
            if (payload != null) {
                byte[] body = payload.getBytes(StandardCharsets.UTF_8);
                connection.setDoOutput(true);
                connection.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                connection.setFixedLengthStreamingMode(body.length);
                try (OutputStream out = connection.getOutputStream()) { out.write(body); }
            }
            int status = connection.getResponseCode();
            InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
            String body = readAll(stream);
            if (status >= 400) throw new IOException("HTTP " + status + " " + body);
            return body;
        } finally {
            connection.disconnect();
        }
    }

    private static String readAll(InputStream stream) throws IOException {
        if (stream == null) return "";
        try (InputStream input = stream) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buffer = new byte[8192];
            int read;
            while ((read = input.read(buffer)) >= 0) out.write(buffer, 0, read);
            return new String(out.toByteArray(), StandardCharsets.UTF_8);
        }
    }
}
