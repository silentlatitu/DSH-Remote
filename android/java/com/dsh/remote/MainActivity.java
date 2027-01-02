// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Dialog;
import android.app.PendingIntent;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.net.Uri;
import android.nfc.NdefMessage;
import android.nfc.NdefRecord;
import android.nfc.NfcAdapter;
import android.nfc.Tag;
import android.nfc.tech.Ndef;
import android.nfc.tech.NdefFormatable;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.Parcelable;
import android.provider.MediaStore;
import android.provider.Settings;
import android.text.InputType;
import android.text.TextUtils;
import android.text.method.LinkMovementMethod;
import android.util.Base64;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewConfiguration;
import android.view.Window;
import android.view.WindowManager;
import android.webkit.MimeTypeMap;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import com.google.zxing.BinaryBitmap;
import com.google.zxing.ChecksumException;
import com.google.zxing.FormatException;
import com.google.zxing.NotFoundException;
import com.google.zxing.RGBLuminanceSource;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.io.BufferedReader;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.text.SimpleDateFormat;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicBoolean;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

public final class MainActivity extends Activity {
    private static final int REQ_IMAGE = 11, REQ_FILE = 12, REQ_QR = 13, REQ_AVATAR = 14, REQ_CAMERA = 15;
    private static final String[] COLORS = {"blue", "green", "purple", "orange", "red", "pink", "teal"};
    private static final int[] ACCENTS = {0xff356fe5, 0xff239967, 0xff8155d9, 0xffe27b28, 0xffdb4b4b, 0xffd4508a, 0xff168b91};
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService netPool = Executors.newFixedThreadPool(2);
    private final ExecutorService imgPool = Executors.newFixedThreadPool(2);
    private final ArrayDeque<Runnable> navigation = new ArrayDeque<>();
    private final List<JSONObject> sessions = new ArrayList<>();
    private final List<JSONObject> messages = new ArrayList<>();
    private final List<JSONObject> endpoints = new ArrayList<>();
    private final Set<String> collapsedGroups = new HashSet<>();
    private final Set<String> imgLoading = new HashSet<>();
    private final Map<String, Long> thinkMsByKey = new HashMap<>();
    private SharedPreferences prefs;
    private LinearLayout root, content;
    private TextView headerTitle, connDot;
    private String serverBase = "", remoteUrl = "", serverToken = "", connMode = "auto", wolMac = "";
    private boolean themeDark, showArchived, showMemes = true, chatOpen, streamOpen, historyLoading;
    private int accent, fontScale = 100, currentPage, lastStreamSeq;
    private float scale;
    private int PAGE = 0xfff4f6fa, CARD = 0xffffffff, INK = 0xff172033, MUTED = 0xff697386, LINE = 0xffe1e6ef, BLUE = 0xff356fe5, BUBBLE = 0xffe8f0ff;
    private String sid = "", chatTitle = "", modelLabel = "模型", permLabel = "权限", sendMode = "auto", thinkMode = "duration";
    private JSONObject modelCatalog = new JSONObject(), permissionCatalog = new JSONObject();
    private String presetLabel = "模式", presetId = "";
    private boolean presetSelectable = false;
    private JSONArray presetCatalog = new JSONArray();
    private JSONObject lastStats, lastGeneratedFiles;
    private ScrollView chatScroll;
    private boolean chatPendingBottom;
    private LinearLayout chatList;
    private TextView streamThinkView, streamTextView, pendingView, toolStatusView;
    private TextView chatModelChip, chatPermissionChip, chatModeChip, chatPresetChip;
    private LinearLayout pendingPreviewBox;
    private EditText chatInput;
    private final StringBuilder streamBuf = new StringBuilder(), reasonBuf = new StringBuilder();
    private volatile HttpURLConnection streamConn;
    private Thread streamThread;
    private long lastSessionsAt, lastEndpointResolve, streamStartedAt;
    private int autoTicks;
    private JSONArray pendingImages = new JSONArray(), pendingFiles = new JSONArray();
    private Uri cameraUri;
    private NfcAdapter nfc;
    private boolean nfcWrite;
    private AudioRecord recorder;
    private volatile boolean recording;
    private volatile boolean destroyed;
    private ByteArrayOutputStream pcm;
    private String terminalShell = "cmd";
    private int terminalPos;
    private boolean terminalOpen;
    private int terminalPollToken;
    volatile int screenMonitor = -1, screenQuality = 92, screenDelay = 17;
    private String voiceSessionId = "";
    private ColdStore coldStore;

    interface Task<T> { T run() throws Exception; }
    interface Callback<T> { void accept(T value); }

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        scale = getResources().getDisplayMetrics().density;
        prefs = getSharedPreferences("dsh_remote", MODE_PRIVATE);
        loadPrefs();
        applyThemeColors();
        Thread.setDefaultUncaughtExceptionHandler((thread, error) -> {
            prefs.edit().putString("lastError", thread.getName() + ": " + error).apply();
            error.printStackTrace();
            android.os.Process.killProcess(android.os.Process.myPid());
        });
        getWindow().setStatusBarColor(PAGE);
        getWindow().setNavigationBarColor(PAGE);
        buildRoot();
        nfc = NfcAdapter.getDefaultAdapter(this);
        handlePairIntent(getIntent());
        showSessions();
        startConnectionMonitor();
        coldStore = new ColdStore(this);
        coldStore.maybePromptOnStart();
        // Phone control is opt-in: only poll the bridge when the user enabled
        // the "手机控制轮询" switch in Settings.
        if (prefs.getBoolean("phoneControl", false)) PhoneControlPoller.start(this);
    }

    private void loadPrefs() {
        serverBase = prefs.getString("serverBase", "http://127.0.0.1:8770");
        remoteUrl = prefs.getString("remoteUrl", "");
        serverToken = prefs.getString("serverToken", "");
        connMode = prefs.getString("connMode", "auto");
        themeDark = prefs.getBoolean("themeDark", false);
        showArchived = prefs.getBoolean("showArchived", false);
        showMemes = prefs.getBoolean("showMemes", true);
        accent = prefs.getInt("accent", 0);
        fontScale = prefs.getInt("fontScale", 100);
        sendMode = prefs.getString("sendMode", "auto");
        thinkMode = prefs.getString("thinkMode", "duration");
        terminalShell = prefs.getString("terminalShell", "cmd");
        String collapsed = prefs.getString("collapsedGroups", "");
        collapsedGroups.addAll(Arrays.asList(collapsed.split("\\u0001")));
        restoreEndpoints();
    }

    private void savePrefs() {
        prefs.edit().putString("serverBase", serverBase).putString("remoteUrl", remoteUrl).putString("serverToken", serverToken)
            .putString("connMode", connMode).putBoolean("themeDark", themeDark).putBoolean("showArchived", showArchived)
            .putBoolean("showMemes", showMemes).putInt("accent", accent).putInt("fontScale", fontScale)
            .putString("sendMode", sendMode).putString("thinkMode", thinkMode)
            .putString("terminalShell", terminalShell)
            .putString("collapsedGroups", TextUtils.join("\u0001", collapsedGroups)).apply();
    }

    private void applyThemeColors() {
        BLUE = ACCENTS[Math.max(0, Math.min(accent, ACCENTS.length - 1))];
        PAGE = themeDark ? 0xff11151c : 0xfff4f6fa;
        CARD = themeDark ? 0xff1c222d : 0xffffffff;
        INK = themeDark ? 0xffe9edf5 : 0xff172033;
        MUTED = themeDark ? 0xffa0a9b8 : 0xff697386;
        LINE = themeDark ? 0xff303948 : 0xffe1e6ef;
        BUBBLE = themeDark ? 0xff253b5d : 0xffe8f0ff;
    }

    private int dp(float value) { return Math.round(value * scale); }
    private GradientDrawable round(int color, float radius) {
        GradientDrawable d = new GradientDrawable(); d.setColor(color); d.setCornerRadius(dp(radius)); return d;
    }
    private GradientDrawable roundStroke(int color, float radius, int line) {
        GradientDrawable d = round(color, radius); d.setStroke(dp(1), line); return d;
    }
    private TextView tv(String text, float size, int color) {
        TextView v = new TextView(this); v.setText(text); v.setTextSize(size * fontScale / 100f); v.setTextColor(color);
        v.setLineSpacing(0, 1.12f); v.setPadding(dp(4), dp(4), dp(4), dp(4)); return v;
    }
    private TextView chip(String text, boolean on) {
        TextView v = tv(text, 13, on ? Color.WHITE : BLUE); v.setGravity(Gravity.CENTER); v.setBackground(round(on ? BLUE : CARD, 18));
        v.setPadding(dp(14), dp(8), dp(14), dp(8)); return v;
    }
    private Button button(String text, View.OnClickListener click) {
        Button b = new Button(this); b.setText(text); b.setTextSize(14 * fontScale / 100f); b.setTextColor(Color.WHITE);
        b.setBackground(round(BLUE, 12)); b.setOnClickListener(click); b.setAllCaps(false); b.setMinHeight(dp(44)); return b;
    }
    private EditText input(String hint, String value) {
        EditText e = new EditText(this); e.setHint(hint); e.setText(value); e.setTextSize(15 * fontScale / 100f); e.setTextColor(INK);
        e.setHintTextColor(MUTED); e.setBackground(roundStroke(CARD, 12, LINE)); e.setPadding(dp(14), dp(8), dp(14), dp(8)); return e;
    }
    private LinearLayout vertical() {
        LinearLayout v = new LinearLayout(this); v.setOrientation(LinearLayout.VERTICAL); return v;
    }
    private LinearLayout card() {
        LinearLayout v = vertical(); v.setPadding(dp(12), dp(10), dp(12), dp(10)); v.setBackground(roundStroke(CARD, 16, LINE));
        LinearLayout.LayoutParams p = new LinearLayout.LayoutParams(-1, -2); p.setMargins(dp(4), dp(6), dp(4), dp(6)); v.setLayoutParams(p); return v;
    }
    private void addSection(LinearLayout page, String label, String[][] rows) {
        page.addView(tv(label, 13, MUTED)); LinearLayout group = card();
        for (String[] row : rows) {
            TextView v = tv(row[0], 16, INK); v.setPadding(dp(10), dp(15), dp(10), dp(15)); v.setContentDescription(row[0]);
            v.setOnClickListener(x -> settingAction(row[1])); group.addView(v);
        }
        page.addView(group);
    }
    private TextView row(String text, View.OnClickListener click) {
        TextView v = tv(text, 16, INK); v.setPadding(dp(12), dp(14), dp(12), dp(14)); v.setBackground(round(CARD, 12));
        v.setOnClickListener(click); v.setContentDescription(text); return v;
    }
    private void toast(String text) { ui.post(() -> Toast.makeText(this, text, Toast.LENGTH_SHORT).show()); }
    private void copy(String text) {
        ((ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("DSH Remote", text)); toast("已复制");
    }
    private String enc(String value) {
        try { return URLEncoder.encode(value == null ? "" : value, "UTF-8"); } catch (Exception e) { return ""; }
    }
    String featureBase() { return serverBase; }
    String featureToken() { return serverToken; }
    String featureSid() { return sid; }
    void pickFeatureUpload() { pick(16, "*/*"); }
    void setFeatureDraft(String text) { if (chatInput != null) chatInput.setText(text); else toast(text); }
    void setCasting(int monitor, int quality, int delay) { screenMonitor = monitor; screenQuality = quality; screenDelay = delay; toast("投屏设置已保存"); }
    void toggleFeatureLanguage() { boolean english = !prefs.getBoolean("english", false); prefs.edit().putBoolean("english", english).apply(); recreate(); }
    void setTotpSecret(String secret) { prefs.edit().putString("totpSecret", secret).apply(); }
    // Encrypted cold storage (ColdStore.java) reuses the normal LAN -> tunnel
    // resolution and the same authenticated HTTP helpers as the rest of the App.
    String coldBase() { return serverBase; }
    String coldResolveEndpoint(String failedBase) { return resolveEndpoint(failedBase); }
    byte[] coldGetBytes(String path) throws IOException { return httpGetBytes(path); }
    String coldPostJson(String path, JSONObject json, int readMs) throws IOException { return httpPostTimeout(path, json, readMs); }
    private void confirm(String title, String message, Runnable yes) {
        new AlertDialog.Builder(this).setTitle(title).setMessage(message).setNegativeButton("取消", null)
            .setPositiveButton("确定", (d, w) -> yes.run()).show();
    }
    private void choices(String title, String[] items, Callback<Integer> picked) {
        new AlertDialog.Builder(this).setTitle(title).setItems(items, (d, which) -> picked.accept(which)).show();
    }

    private void buildRoot() {
        root = vertical(); root.setBackgroundColor(PAGE);
        LinearLayout header = new LinearLayout(this); header.setGravity(Gravity.CENTER_VERTICAL); header.setPadding(dp(8), dp(8), dp(8), dp(8));
        TextView menu = tv("☰", 25, INK); menu.setContentDescription("菜单"); menu.setOnClickListener(v -> openDrawer()); header.addView(menu);
        headerTitle = tv("DSH Remote", 19, INK); headerTitle.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1)); header.addView(headerTitle);
        connDot = tv("●", 16, MUTED); connDot.setContentDescription("连接状态"); connDot.setOnClickListener(v -> openConnection()); header.addView(connDot);
        root.addView(header);
        FrameLayout body = new FrameLayout(this); content = vertical(); body.addView(content, new FrameLayout.LayoutParams(-1, -1)); root.addView(body, new LinearLayout.LayoutParams(-1, 0, 1));
        setContentView(root);
    }

    private ScrollView page(String title) {
        FeatureCenter.detach(); headerTitle.setText(title); content.removeAllViews(); ScrollView scroll = new ScrollView(this); scroll.setFillViewport(true);
        boolean tablet = getResources().getConfiguration().smallestScreenWidthDp >= 600;
        LinearLayout page = vertical(); page.setPadding(dp(tablet ? 40 : 10), dp(4), dp(tablet ? 40 : 10), dp(24)); scroll.addView(page); content.addView(scroll);
        scroll.setTag(page); return scroll;
    }
    private LinearLayout pageBody(ScrollView scroll) { return (LinearLayout)scroll.getTag(); }
    private void pushNav() {
        final int previous = currentPage;
        navigation.push(() -> { if (previous == 1) showSessions(); else if (previous == 2) showChat(sid, chatTitle); else if (previous == 3) openSettings(); else showSessions(); });
    }
    @Override public void onBackPressed() {
        if (!navigation.isEmpty()) navigation.pop().run(); else super.onBackPressed();
    }

    private byte[] httpGetBytesAt(String base, String path) throws IOException {
        HttpURLConnection c = (HttpURLConnection)new URL(base + path).openConnection(); c.setConnectTimeout(6000); c.setReadTimeout(15000);
        c.setRequestProperty("X-Bridge-Token", serverToken); c.setRequestProperty("X-DSH-Client", "android");
        String otp = Totp.now(prefs.getString("totpSecret", "")); if (!otp.isEmpty()) c.setRequestProperty("X-Bridge-OTP", otp);
        int status = c.getResponseCode(); InputStream in = status >= 400 ? c.getErrorStream() : c.getInputStream();
        byte[] bytes = readAll(in); c.disconnect(); if (status >= 400) throw new IOException("HTTP " + status + " " + new String(bytes, StandardCharsets.UTF_8)); return bytes;
    }
    private byte[] httpGetBytes(String path) throws IOException {
        try { return httpGetBytesAt(serverBase, path); }
        catch (IOException first) {
            String replacement = resolveEndpoint(serverBase);
            if (!replacement.equals(serverBase)) return httpGetBytesAt(replacement, path);
            throw first;
        }
    }
    private String httpGet(String path) throws IOException { return new String(httpGetBytes(path), StandardCharsets.UTF_8); }
    private String httpPostAtTimeout(String base, String path, JSONObject json, int readMs) throws IOException {
        byte[] payload = json.toString().getBytes(StandardCharsets.UTF_8); HttpURLConnection c = (HttpURLConnection)new URL(base + path).openConnection();
        c.setRequestMethod("POST"); c.setDoOutput(true); c.setConnectTimeout(6000); c.setReadTimeout(readMs); c.setRequestProperty("Content-Type", "application/json");
        c.setRequestProperty("X-Bridge-Token", serverToken); c.setRequestProperty("X-DSH-Client", "android");
        String otp = Totp.now(prefs.getString("totpSecret", "")); if (!otp.isEmpty()) c.setRequestProperty("X-Bridge-OTP", otp); c.setFixedLengthStreamingMode(payload.length);
        try (OutputStream out = c.getOutputStream()) { out.write(payload); }
        int status = c.getResponseCode(); byte[] bytes = readAll(status >= 400 ? c.getErrorStream() : c.getInputStream()); c.disconnect();
        if (status >= 400) throw new IOException("HTTP " + status + " " + new String(bytes, StandardCharsets.UTF_8));
        return new String(bytes, StandardCharsets.UTF_8);
    }
    private String httpPostWithToken(String base, String path, JSONObject json, String token, int readMs) throws IOException {
        byte[] payload = json.toString().getBytes(StandardCharsets.UTF_8); HttpURLConnection c = (HttpURLConnection)new URL(base + path).openConnection();
        c.setRequestMethod("POST"); c.setDoOutput(true); c.setConnectTimeout(6000); c.setReadTimeout(readMs); c.setRequestProperty("Content-Type", "application/json");
        c.setRequestProperty("X-Bridge-Token", token); c.setRequestProperty("X-DSH-Client", "android"); c.setFixedLengthStreamingMode(payload.length);
        try (OutputStream out = c.getOutputStream()) { out.write(payload); }
        int status = c.getResponseCode(); byte[] bytes = readAll(status >= 400 ? c.getErrorStream() : c.getInputStream()); c.disconnect();
        if (status >= 400) throw new IOException("HTTP " + status + " " + new String(bytes, StandardCharsets.UTF_8));
        return new String(bytes, StandardCharsets.UTF_8);
    }
    private String httpPostTimeout(String path, JSONObject json, int readMs) throws IOException {
        try { return httpPostAtTimeout(serverBase, path, json, readMs); }
        catch (IOException first) {
            String replacement = resolveEndpoint(serverBase);
            if (!replacement.equals(serverBase)) return httpPostAtTimeout(replacement, path, json, readMs);
            throw first;
        }
    }
    private String httpPost(String path, JSONObject json) throws IOException { return httpPostTimeout(path, json, 30000); }
    private boolean probeBase(String base) {
        try { return new JSONObject(new String(httpGetBytesAt(base, "/api/ping"), StandardCharsets.UTF_8)).optBoolean("ok"); }
        catch (Exception e) { return false; }
    }
    private String resolveEndpoint(String skip) {
        if (System.currentTimeMillis() - lastEndpointResolve < 3000) return serverBase;
        lastEndpointResolve = System.currentTimeMillis();
        List<String> candidates = new ArrayList<>();
        if (!"remote".equals(connMode)) candidates.add(serverBase);
        if (!"lan".equals(connMode) && !remoteUrl.isEmpty()) candidates.add(remoteUrl);
        for (JSONObject endpoint : endpoints) candidates.add(endpoint.optString("url"));
        candidates.add("http://127.0.0.1:8770");
        for (String base : candidates) if (!base.isEmpty() && !base.equals(skip) && probeBase(base)) {
            serverBase = base; savePrefs(); refreshEndpointsAt(base); return base;
        }
        return serverBase;
    }
    private void refreshEndpointsAt(String base) {
        try {
            JSONObject result = new JSONObject(new String(httpGetBytesAt(base, "/api/endpoints"), StandardCharsets.UTF_8));
            JSONArray rows = result.optJSONArray("endpoints"); synchronized (endpoints) { endpoints.clear();
                if (rows != null) for (int i = 0; i < rows.length(); i++) { JSONObject item = rows.getJSONObject(i); endpoints.add(item); if (!item.optString("mac").isEmpty()) wolMac = item.optString("mac"); }
            }
            prefs.edit().putString("endpoints", rows == null ? "[]" : rows.toString()).apply();
        } catch (Exception ignored) { }
    }
    private void restoreEndpoints() {
        try { JSONArray rows = new JSONArray(prefs.getString("endpoints", "[]")); for (int i = 0; i < rows.length(); i++) endpoints.add(rows.getJSONObject(i)); } catch (Exception ignored) { }
    }
    private static byte[] readAll(InputStream in) throws IOException {
        if (in == null) return new byte[0];
        try (InputStream stream = in) {
            ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] buf = new byte[65536]; int n;
            while ((n = stream.read(buf)) >= 0) out.write(buf, 0, n); return out.toByteArray();
        }
    }
    /** Decode an image URI downsampled to at most maxSide pixels on the long edge. */
    private Bitmap decodeSampled(Uri uri, int maxSide) throws IOException {
        BitmapFactory.Options bounds = new BitmapFactory.Options(); bounds.inJustDecodeBounds = true;
        try (InputStream in = getContentResolver().openInputStream(uri)) { if (in == null) throw new IOException("图片无效"); BitmapFactory.decodeStream(in, null, bounds); }
        int sample = 1; int longest = Math.max(bounds.outWidth, bounds.outHeight);
        while (sample < 16 && longest / sample > maxSide) sample *= 2;
        BitmapFactory.Options options = new BitmapFactory.Options(); options.inSampleSize = sample;
        try (InputStream in = getContentResolver().openInputStream(uri)) { if (in == null) throw new IOException("图片无效"); Bitmap bitmap = BitmapFactory.decodeStream(in, null, options); if (bitmap == null) throw new IOException("图片无效"); return bitmap; }
    }
    private <T> void async(Task<T> task, Callback<T> success) {
        async(task, success, error -> toast(error));
    }
    private <T> void async(Task<T> task, Callback<T> success, Callback<String> failure) {
        netPool.execute(() -> { try { T value = task.run(); ui.post(() -> success.accept(value)); } catch (Exception e) { ui.post(() -> failure.accept(errorText(e))); } });
    }
    private String errorText(Exception e) {
        String text = e.getMessage() == null ? e.toString() : e.getMessage();
        try { JSONObject object = new JSONObject(text.substring(text.indexOf("{"))); return object.optString("error", text); } catch (Exception ignored) { return text; }
    }

    private void startConnectionMonitor() {
        new Thread(() -> { while (!destroyed && !Thread.currentThread().isInterrupted()) {
            boolean ok = probeBase(serverBase); if (ok) refreshEndpointsAt(serverBase);
            ui.post(() -> connDot.setTextColor(ok ? 0xff27a56f : 0xffd05050));
            try { Thread.sleep(30000); } catch (InterruptedException e) { return; }
        }}, "dsh-connection-monitor").start();
    }

    private void showSessions() {
        currentPage = 1; chatOpen = false; closeStream(); navigation.clear(); LinearLayout page = pageBody(page("会话"));
        LinearLayout actions = new LinearLayout(this); actions.addView(button("新建会话", v -> showNewSession()));
        actions.addView(button("搜索", v -> openSearch())); actions.addView(button("刷新", v -> loadSessions(true))); page.addView(actions);
        LinearLayout list = vertical(); list.setTag("sessions"); page.addView(list); renderSessions(); loadSessions(true);
    }
    private void loadSessions(boolean force) {
        if (!force && System.currentTimeMillis() - lastSessionsAt < 3000) return; lastSessionsAt = System.currentTimeMillis();
        async(() -> {
            JSONObject primary = new JSONObject(httpGet("/api/dsh/sessions?limit=40&archived=" + (showArchived ? "all" : "exclude")));
            return primary.optJSONArray("sessions");
        }, rows -> { synchronized (sessions) { sessions.clear(); if (rows != null) for (int i = 0; i < rows.length(); i++) sessions.add(rows.optJSONObject(i)); } renderSessions(); });
    }
    private void renderSessions() {
        ScrollView scroll = content.getChildCount() > 0 && content.getChildAt(0) instanceof ScrollView ? (ScrollView)content.getChildAt(0) : null;
        if (currentPage != 1 || scroll == null) return; LinearLayout body = pageBody(scroll); LinearLayout list = (LinearLayout)body.findViewWithTag("sessions"); if (list == null) return;
        list.removeAllViews(); Map<String, List<JSONObject>> groups = new LinkedHashMap<>(); synchronized (sessions) {
            for (JSONObject session : sessions) groups.computeIfAbsent(session.optString("cwd", "未分组"), k -> new ArrayList<>()).add(session);
        }
        if (groups.isEmpty()) list.addView(tv("暂无会话。请确认 DSH 已启动，或新建会话。", 15, MUTED));
        for (Map.Entry<String, List<JSONObject>> group : groups.entrySet()) {
            String folder = group.getKey(); boolean collapsed = collapsedGroups.contains(folder);
            TextView head = row((collapsed ? "▸ " : "▾ ") + pathDisplayName(folder) + "  (" + group.getValue().size() + ")", v -> {
                if (collapsed) collapsedGroups.remove(folder); else collapsedGroups.add(folder); savePrefs(); renderSessions();
            }); head.setTextColor(MUTED); head.setOnLongClickListener(v -> { copy(folder); return true; }); list.addView(head);
            if (collapsed) continue;
            for (JSONObject session : group.getValue()) list.addView(sessionRow(session));
        }
    }
    private View sessionRow(JSONObject session) {
        LinearLayout box = card(); String title = session.optString("title", "未命名"); String id = session.optString("id");
        TextView name = tv((session.optBoolean("pinned") ? "[置顶] " : "") + title, 16, INK); box.addView(name);
        String model = session.optString("model"); String time = formatTime(session.optLong("updatedAt"));
        box.addView(tv((session.optBoolean("running") ? "● 运行中  " : "") + model + "  " + time, 12, MUTED));
        box.setOnClickListener(v -> showChat(id, title));
        box.setOnLongClickListener(v -> { sessionMenu(session); return true; }); return box;
    }
    private String formatTime(long value) {
        if (value <= 0) return "";
        if (value > 100000000000000000L) value /= 1000000;
        else if (value > 100000000000000L) value /= 1000;
        else if (value < 100000000000L) value *= 1000;
        return new SimpleDateFormat("MM-dd HH:mm", Locale.getDefault()).format(new Date(value));
    }
    private void sessionMenu(JSONObject session) {
        String id = session.optString("id"); choices(session.optString("title"), new String[]{"重命名", session.optBoolean("pinned") ? "取消置顶" : "置顶", session.optBoolean("archived") ? "取消归档" : "归档", "转发", "查看文件夹", "完整路径"}, which -> {
            if (which == 0) showRename(id, session.optString("title"));
            else if (which == 1) postSimple("/api/dsh/pin", json("sid", id, "on", !session.optBoolean("pinned")), () -> loadSessions(true));
            else if (which == 2) postSimple("/api/dsh/archive", json("sid", id, "on", !session.optBoolean("archived")), () -> loadSessions(true));
            else if (which == 3) { sid = id; forwardMessages(); }
            else if (which == 4) openFiles(id, session.optString("cwd")); else copy(session.optString("cwd"));
        });
    }
    private void showRename(String id, String old) {
        EditText e = input("会话标题", old); new AlertDialog.Builder(this).setTitle("重命名").setView(e).setNegativeButton("取消", null)
            .setPositiveButton("保存", (d, w) -> postSimple("/api/dsh/rename", json("sid", id, "title", e.getText().toString()), () -> loadSessions(true))).show();
    }
    private void showNewSession() {
        LinearLayout box = vertical(); EditText cwd = input("工作目录（可留空）", ""); EditText preset = input("Agent Preset（可留空）", "");
        cwd.setSaveEnabled(false); preset.setSaveEnabled(false);
        LinearLayout cwdRow = new LinearLayout(this); cwdRow.setOrientation(LinearLayout.HORIZONTAL); cwdRow.addView(cwd, new LinearLayout.LayoutParams(0, -2, 1));
        Button pickCwd = button("选择", v -> chooseWorkingDirectory(cwd)); cwdRow.addView(pickCwd);
        LinearLayout presetRow = new LinearLayout(this); presetRow.setOrientation(LinearLayout.HORIZONTAL); presetRow.addView(preset, new LinearLayout.LayoutParams(0, -2, 1));
        Button pickPreset = button("选择", v -> chooseAgentPreset(preset)); presetRow.addView(pickPreset);
        box.addView(cwdRow); box.addView(presetRow);
        new AlertDialog.Builder(this).setTitle("新建会话").setView(box).setNegativeButton("取消", null).setPositiveButton("创建", (d, w) ->
            async(() -> new JSONObject(httpPost("/api/dsh/new", json("cwd", cwd.getText().toString(), "agentPreset", preset.getText().toString()))), result -> showChat(result.optString("sid"), "新会话"))).show();
    }
    private void chooseWorkingDirectory(EditText target) {
        LinkedHashSet<String> dirs = new LinkedHashSet<>();
        synchronized (sessions) { for (JSONObject session : sessions) { String path = session.optString("cwd", "").trim(); if (!path.isEmpty()) dirs.add(path); } }
        String current = target.getText().toString().trim(); if (!current.isEmpty()) dirs.add(current);
        ArrayList<String> values = new ArrayList<>(); ArrayList<String> labels = new ArrayList<>();
        values.add(""); labels.add("浏览其他文件夹…");
        values.add(""); labels.add("留空（使用默认目录）");
        for (String path : dirs) { values.add(path); labels.add(path); }
        new AlertDialog.Builder(this).setTitle("选择工作目录").setItems(labels.toArray(new String[0]), (d, which) -> {
            if (which == 0) browseWorkingDirectory(target, "");
            else target.setText(values.get(which));
        }).setNegativeButton("取消", null).show();
    }
    private void browseWorkingDirectory(EditText target, String path) {
        async(() -> new JSONObject(httpGet("/api/fs/dirs?path=" + enc(path))), result -> showWorkingDirectoryChooser(target, result));
    }
    private void showWorkingDirectoryChooser(EditText target, JSONObject result) {
        String current = result.optString("path", ""); String parent = result.optString("parent", "");
        JSONArray rows = result.optJSONArray("dirs");
        ArrayList<String> labels = new ArrayList<>(); ArrayList<String> actions = new ArrayList<>();
        if (!current.isEmpty()) { labels.add("✓ 使用这个文件夹"); actions.add("__select__"); }
        if (!current.isEmpty()) { labels.add("↑ 上一级" + (parent.isEmpty() ? "（磁盘列表）" : "")); actions.add(parent); }
        for (int i = 0; rows != null && i < rows.length(); i++) { JSONObject row = rows.optJSONObject(i); String name = row == null ? "" : row.optString("name", ""); String path = row == null ? "" : row.optString("path", ""); if (!name.isEmpty() && !path.isEmpty()) { labels.add("📁 " + name); actions.add(path); } }
        if (labels.isEmpty()) { toast("没有可浏览的文件夹"); return; }
        new AlertDialog.Builder(this).setTitle(current.isEmpty() ? "选择磁盘" : current).setItems(labels.toArray(new String[0]), (d, which) -> {
            String action = actions.get(which);
            if ("__select__".equals(action)) target.setText(current); else browseWorkingDirectory(target, action);
        }).setNegativeButton("取消", null).show();
    }
    private void chooseAgentPreset(EditText target) {
        async(() -> new JSONObject(httpGet("/api/dsh/presets")), result -> {
            JSONArray rows = result.optJSONArray("presets");
            ArrayList<String> ids = new ArrayList<>(), labels = new ArrayList<>(), descriptions = new ArrayList<>();
            ids.add(""); labels.add("留空（使用默认）"); descriptions.add("");
            for (int i = 0; rows != null && i < rows.length(); i++) {
                JSONObject item = rows.optJSONObject(i); String id = item == null ? "" : item.optString("id", "").trim();
                if (id.isEmpty()) continue;
                String name = item.optString("name", "").trim(); if (name.isEmpty()) name = id;
                ids.add(id); labels.add(name + (item.optBoolean("isDefault") ? "（默认）" : ""));
                descriptions.add(item.optString("description", "").trim());
            }
            ArrayAdapter<String> adapter = new ArrayAdapter<String>(this, android.R.layout.simple_list_item_2, android.R.id.text1, labels) {
                @Override public View getView(int position, View convertView, ViewGroup parent) {
                    View view = super.getView(position, convertView, parent);
                    TextView title = view.findViewById(android.R.id.text1), detail = view.findViewById(android.R.id.text2);
                    if (title != null) title.setText(labels.get(position));
                    if (detail != null) {
                        detail.setText(descriptions.get(position));
                        detail.setVisibility(descriptions.get(position).isEmpty() ? View.GONE : View.VISIBLE);
                        detail.setTextColor(MUTED);
                    }
                    return view;
                }
            };
            new AlertDialog.Builder(this).setTitle("选择 Agent Preset").setAdapter(adapter, (d, which) -> target.setText(ids.get(which))).setNegativeButton("取消", null).show();
        });
    }
    private JSONObject json(Object... values) {
        JSONObject object = new JSONObject(); try { for (int i = 0; i + 1 < values.length; i += 2) object.put(String.valueOf(values[i]), values[i + 1]); } catch (JSONException ignored) { } return object;
    }
    private void postSimple(String path, JSONObject data, Runnable done) { async(() -> new JSONObject(httpPost(path, data)), result -> { if (result.optBoolean("ok")) done.run(); else toast(result.optString("error")); }); }

    private void showChat(String id, String title) {
        if (currentPage != 2) pushNav(); currentPage = 2; sid = id; chatTitle = title; chatOpen = true; closeStream();
        lastStats = null; lastGeneratedFiles = null;
        presetLabel = "模式"; presetId = ""; presetSelectable = false;
        headerTitle.setText(title); content.removeAllViews();
        LinearLayout chips = new LinearLayout(this);
        chatPresetChip = chip(presetLabel, false); chatPresetChip.setOnClickListener(v -> showPresetPicker());
        chatModelChip = chip(modelLabel, false); chatModelChip.setOnClickListener(v -> showModelPicker());
        chatPermissionChip = chip(permLabel, false); chatPermissionChip.setOnClickListener(v -> showPermPicker());
        chatModeChip = chip("自动", false); chatModeChip.setOnClickListener(v -> showSteerPicker());
        chips.addView(chatModelChip); chips.addView(chatPresetChip); chips.addView(chatPermissionChip); chips.addView(chatModeChip);
        android.widget.HorizontalScrollView chipScroll = new android.widget.HorizontalScrollView(this);
        chipScroll.setHorizontalScrollBarEnabled(false); chipScroll.addView(chips); content.addView(chipScroll);
        updateChatChips();
        chatScroll = new ScrollView(this); chatScroll.setFillViewport(true);
        chatScroll.getViewTreeObserver().addOnGlobalLayoutListener(() -> {
            if (chatScroll != null && chatPendingBottom) {
                chatPendingBottom = false;
                chatScroll.scrollTo(0, Math.max(0, chatScroll.getChildAt(0).getHeight() - chatScroll.getHeight()));
            }
        });
        chatScroll.setOnTouchListener((v, ev) -> { if (ev.getActionMasked() == android.view.MotionEvent.ACTION_DOWN) chatPendingBottom = false; return false; });
        chatScroll.addOnLayoutChangeListener((v, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            int oldHeight = oldBottom - oldTop, newHeight = bottom - top;
            if (newHeight != oldHeight && chatScroll.getChildCount() > 0) {
                boolean wasBottom = chatScroll.getScrollY() + oldHeight >= chatScroll.getChildAt(0).getHeight() - dp(24);
                if (wasBottom) scrollChatBottom();
            }
        });
        LinearLayout page = vertical(); page.setPadding(dp(10), dp(4), dp(10), dp(24)); chatScroll.addView(page); chatScroll.setTag(page);
        content.addView(chatScroll, new LinearLayout.LayoutParams(-1, 0, 1));
        chatList = vertical(); page.addView(chatList, new LinearLayout.LayoutParams(-1, -2));
        streamThinkView = tv("", 12, MUTED); streamTextView = tv("", 16, INK); toolStatusView = tv("", 12, BLUE); pendingView = tv("", 12, MUTED);
        page.addView(toolStatusView); page.addView(streamThinkView); page.addView(streamTextView); page.addView(pendingView);
        LinearLayout composer = vertical(); composer.setPadding(dp(10), dp(2), dp(10), dp(8));
        pendingPreviewBox = vertical(); composer.addView(pendingPreviewBox);
        LinearLayout attach = new LinearLayout(this);
        String[] labels = {"图片", "文件", "表情", "语音"}; for (String label : labels) { TextView b = chip(label, false); b.setOnClickListener(v -> chatAttachment(label)); attach.addView(b); }
        composer.addView(attach); chatInput = input("发送消息…", ""); chatInput.setMinLines(2); chatInput.setMaxLines(6); composer.addView(chatInput);
        LinearLayout send = new LinearLayout(this); send.addView(button("发送", v -> sendMessage())); send.addView(button("取消生成", v -> postSimple("/api/dsh/cancel", json("sid", sid), () -> toast("已取消"))));
        send.addView(button("更多", v -> chatMenu())); composer.addView(send);
        content.addView(composer);
        renderPendingAttachments();
        messages.clear(); streamBuf.setLength(0); reasonBuf.setLength(0); lastStreamSeq = 0; loadHistory(true); loadContext(); startStream();
        ui.postDelayed(this::loadChatStats, 300); ui.postDelayed(this::loadGeneratedFiles, 600);
    }
    private void updateChatChips() {
        if (chatModelChip != null) chatModelChip.setText(modelLabel);
        if (chatPresetChip != null) chatPresetChip.setText(presetLabel);
        if (chatPermissionChip != null) chatPermissionChip.setText(permLabel);
        if (chatModeChip != null) chatModeChip.setText(sendMode.equals("steer") ? "插话" : sendMode.equals("queue") ? "排队" : "自动");
    }

    private void loadHistory(boolean showProgress) {
        if (historyLoading || sid.isEmpty()) return; historyLoading = true; if (showProgress && pendingView != null) pendingView.setText("加载历史…");
        final String requestedSid = sid;
        async(() -> new JSONObject(httpGet("/api/dsh/history?sid=" + enc(requestedSid) + "&limit=60")), result -> {
            historyLoading = false; if (!requestedSid.equals(sid)) return; JSONArray rows = result.optJSONArray("messages"); synchronized (messages) {
                messages.clear(); if (rows != null) for (int i = 0; i < rows.length(); i++) messages.add(rows.optJSONObject(i));
                if (messages.size() > 600) messages.subList(0, messages.size() - 600).clear();
            }
            streamBuf.setLength(0); reasonBuf.setLength(0); streamTextView.setText(""); streamThinkView.setText(""); pendingView.setText(""); renderHistory();
        }, error -> { historyLoading = false; if (showProgress) pendingView.setText("历史加载失败"); toast(error); });
    }
    private void renderHistory() {
        if (chatList == null) return; boolean atBottom = chatAtBottom(); chatList.removeAllViews(); int hidden; synchronized (messages) { hidden = Math.max(0, messages.size() - 200);
            if (hidden > 0) chatList.addView(tv("已折叠 " + hidden + " 条更早消息", 12, MUTED));
            for (JSONObject message : messages.subList(hidden, messages.size())) if (hasVisibleContent(message)) chatList.addView(messageView(message));
        }
        if (atBottom) scrollChatBottom();
    }
    private boolean chatAtBottom() {
        if (chatScroll == null || chatScroll.getChildCount() == 0) return true;
        View child = chatScroll.getChildAt(0);
        return chatScroll.getScrollY() + chatScroll.getHeight() >= child.getHeight() - dp(24);
    }
    private void scrollChatBottom() {
        if (chatScroll == null) return;
        chatPendingBottom = true;
    }
    private void setAndFollow(TextView view, String text) {
        boolean atBottom = chatAtBottom();
        view.setText(text);
        if (atBottom) scrollChatBottom();
    }
    private boolean hasVisibleContent(JSONObject message) {
        if (!message.optString("text").trim().isEmpty()) return true;
        if (!"hide".equals(thinkMode) && !message.optString("reasoning").trim().isEmpty()) return true;
        JSONArray images = message.optJSONArray("images"); if (images != null && images.length() > 0) return true;
        JSONArray files = message.optJSONArray("files"); if (files != null && files.length() > 0) return true;
        JSONArray tools = message.optJSONArray("tools"); return tools != null && tools.length() > 0;
    }
    private View messageView(JSONObject message) {
        String role = message.optString("role"); LinearLayout box = card();
        if ("user".equals(role)) box.setBackground(round(BUBBLE, 16));
        String text = message.optString("text");
        Matcher memeMatcher = Pattern.compile("\\[表情:\\s*([^\\]]+)\\]").matcher(text);
        ArrayList<String> memeDescs = new ArrayList<>(); StringBuilder withoutMemes = new StringBuilder(); int lastEnd = 0;
        while (memeMatcher.find()) { memeDescs.add(memeMatcher.group(1).trim()); withoutMemes.append(text, lastEnd, memeMatcher.start()); lastEnd = memeMatcher.end(); }
        if (!memeDescs.isEmpty()) withoutMemes.append(text, lastEnd, text.length());
        String displayText = !memeDescs.isEmpty() && showMemes ? withoutMemes.toString().trim() : text;
        if (!displayText.isEmpty()) {
            CharSequence rendered = Markdown.render(displayText, INK, (INK & 0x00ffffff) | 0x22000000, BLUE);
            TextView body = tv("", 16, INK); body.setText(rendered); body.setTextIsSelectable(true);
            if (Markdown.hasLinks(rendered)) body.setMovementMethod(LinkMovementMethod.getInstance());
            box.addView(body);
        }
        String reasoning = message.optString("reasoning"); if (!reasoning.isEmpty() && !"hide".equals(thinkMode)) {
            if ("duration".equals(thinkMode)) box.addView(tv("已思考 " + Math.max(1, reasoning.length() / 20) + " 秒", 12, MUTED));
            else { TextView think = tv(reasoning, 13, MUTED); think.setBackground(round(PAGE, 10)); box.addView(think); }
        }
        JSONArray images = message.optJSONArray("images"); if (images != null) for (int i = 0; i < images.length(); i++) addAttachmentImage(box, imageId(images.opt(i)));
        if (showMemes) for (String desc : memeDescs) { ImageView image = new ImageView(this); image.setAdjustViewBounds(true); image.setMaxWidth(dp(180)); image.setMaxHeight(dp(180)); box.addView(image);
            loadImage(image, "/api/dsh/meme/image?desc=" + enc(desc));
        }
        JSONArray tools = message.optJSONArray("tools"); if (tools != null && tools.length() > 0) box.addView(tv("工具调用：" + toolCallSummary(tools), 12, MUTED));
        JSONArray files = message.optJSONArray("files"); if (files != null) for (int i = 0; i < files.length(); i++) addFileAttachment(box, files.optJSONObject(i));
        box.setOnLongClickListener(v -> { messageMenu(message); return true; }); return box;
    }
    private String toolCallSummary(JSONArray tools) {
        StringBuilder summary = new StringBuilder();
        for (int i = 0; i < tools.length(); i++) { JSONObject tool = tools.optJSONObject(i); String name = tool == null ? "" : tool.optString("name", tool.optString("tool", "")); if (name.trim().isEmpty()) name = "工具"; if (summary.indexOf(name) >= 0) continue; if (summary.length() > 0) summary.append("、"); summary.append(name); }
        return summary.length() == 0 ? "工具" : summary.toString();
    }
    private void addAttachmentImage(LinearLayout box, String id) {
        if (id == null || id.isEmpty() || id.startsWith("data:")) return; ImageView image = new ImageView(this); image.setAdjustViewBounds(true); image.setMaxHeight(dp(320)); box.addView(image);
        loadImage(image, "/api/dsh/attachment?id=" + enc(id));
    }
    private String imageId(Object value) {
        if (value == null) return "";
        if (value instanceof String) return (String)value;
        if (value instanceof JSONObject) {
            JSONObject object = (JSONObject)value;
            JSONObject attachment = object.optJSONObject("attachment");
            if (attachment != null) return attachment.optString("attachmentId", attachment.optString("id", ""));
            return object.optString("attachmentId", object.optString("id", ""));
        }
        return "";
    }
    private void addFileAttachment(LinearLayout box, JSONObject file) {
        if (file == null) return;
        String id = file.optString("id", file.optString("attachmentId", ""));
        String name = file.optString("name", "文件");
        long size = file.optLong("size", 0);
        String label = "附件 " + name + (size > 0 ? "  (" + formatSize(size) + ")" : "");
        TextView row = tv(label, 14, BLUE); row.setPadding(dp(8), dp(8), dp(8), dp(8)); row.setBackground(round(PAGE, 10));
        if (!id.isEmpty()) row.setOnClickListener(v -> openAttachment(id, name));
        box.addView(row);
    }
    private String formatSize(long bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return String.format(Locale.ROOT, "%.1f KB", bytes / 1024.0);
        return String.format(Locale.ROOT, "%.1f MB", bytes / (1024.0 * 1024.0));
    }
    private void openAttachment(String id, String name) {
        if (id == null || id.isEmpty()) { toast("附件不可用"); return; }
        async(() -> {
            byte[] bytes = httpGetBytes("/api/dsh/attachment?id=" + enc(id));
            String safe = pathDisplayName(name); if (safe.isEmpty()) safe = "attachment.bin";
            File out = new File(getCacheDir(), safe); try (FileOutputStream stream = new FileOutputStream(out)) { stream.write(bytes); } return out;
        }, file -> {
            Uri uri = Uri.parse("content://com.dsh.remote.fileprovider/" + file.getName());
            Intent view = new Intent(Intent.ACTION_VIEW);
            view.setDataAndType(uri, MimeTypeMap.getSingleton().getMimeTypeFromExtension(MimeTypeMap.getFileExtensionFromUrl(file.getName())));
            view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            try { startActivity(Intent.createChooser(view, "打开文件")); } catch (Exception e) { toast("没有可打开此文件的应用"); }
        });
    }
    private void loadImage(ImageView target, String path) {
        synchronized (imgLoading) { if (!imgLoading.add(path)) return; }
        imgPool.execute(() -> { try { byte[] bytes = httpGetBytes(path); Bitmap bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                ui.post(() -> { boolean atBottom = chatAtBottom(); target.setImageBitmap(bitmap); synchronized (imgLoading) { imgLoading.remove(path); } if (atBottom) scrollChatBottom(); });
            } catch (Exception e) { synchronized (imgLoading) { imgLoading.remove(path); } }
        });
    }
    private void messageMenu(JSONObject message) {
        choices("消息", new String[]{"复制文本", "转发到其他会话", "点赞", "点踩", "重试"}, which -> {
            if (which == 0) copy(message.optString("text")); else if (which == 1) forwardOne(message);
            else if (which == 2 || which == 3) postSimple("/api/dsh/feedback", json("sid", sid, "messageId", message.optString("messageId"), "rating", which == 2 ? "positive" : "negative", "note", ""), () -> toast("反馈已提交"));
            else postSimple("/api/dsh/retry", json("sid", sid), () -> { pendingView.setText("重试中…"); startStream(); });
        });
    }
    private void chatAttachment(String label) {
        if (label.equals("图片")) pick(REQ_IMAGE, "image/*"); else if (label.equals("文件")) pick(REQ_FILE, "*/*");
        else if (label.equals("表情")) openMemes(); else toggleRecording();
    }
    private void renderPendingAttachments() {
        if (pendingPreviewBox == null) return;
        pendingPreviewBox.removeAllViews();
        int imageCount = pendingImages.length(), fileCount = pendingFiles.length();
        if (imageCount + fileCount == 0) { pendingPreviewBox.setVisibility(View.GONE); return; }
        pendingPreviewBox.setVisibility(View.VISIBLE);
        pendingPreviewBox.addView(tv("待发送附件（" + (imageCount + fileCount) + " 项，点一下可移除）", 12, MUTED));
        HorizontalScrollView scroll = new HorizontalScrollView(this); LinearLayout strip = new LinearLayout(this); strip.setOrientation(LinearLayout.HORIZONTAL);
        for (int i = 0; i < imageCount; i++) {
            final int index = i;
            ImageView thumb = new ImageView(this); thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
            try { byte[] bytes = Base64.decode(pendingImages.optString(i), Base64.DEFAULT); Bitmap bitmap = BitmapFactory.decodeByteArray(bytes, 0, bytes.length); if (bitmap != null) thumb.setImageBitmap(bitmap); } catch (Exception ignored) { }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(72), dp(72)); lp.setMargins(dp(4), dp(5), dp(4), dp(5)); thumb.setLayoutParams(lp);
            thumb.setContentDescription("待发送图片 " + (i + 1) + "，点按移除");
            thumb.setOnClickListener(v -> { removePendingImage(index); toast("已移除图片"); });
            strip.addView(thumb);
        }
        for (int i = 0; i < fileCount; i++) {
            final int index = i; JSONObject file = pendingFiles.optJSONObject(i); String name = file == null ? "文件" : file.optString("name", "文件");
            TextView fileChip = tv("📄 " + name + "  ✕", 12, INK); fileChip.setBackground(roundStroke(CARD, 12, LINE)); fileChip.setPadding(dp(10), dp(10), dp(10), dp(10));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2); lp.setMargins(dp(4), dp(5), dp(4), dp(5)); fileChip.setLayoutParams(lp);
            fileChip.setContentDescription("待发送文件 " + name + "，点按移除");
            fileChip.setOnClickListener(v -> { removePendingFile(index); toast("已移除文件"); });
            strip.addView(fileChip);
        }
        scroll.addView(strip); pendingPreviewBox.addView(scroll);
    }
    private void removePendingImage(int index) {
        JSONArray next = new JSONArray(); for (int i = 0; i < pendingImages.length(); i++) if (i != index) next.put(pendingImages.opt(i));
        pendingImages = next; renderPendingAttachments();
    }
    private void removePendingFile(int index) {
        JSONArray next = new JSONArray(); for (int i = 0; i < pendingFiles.length(); i++) if (i != index) next.put(pendingFiles.opt(i));
        pendingFiles = next; renderPendingAttachments();
    }
    private void pick(int request, String type) {
        Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT); intent.setType(type); intent.addCategory(Intent.CATEGORY_OPENABLE);
        try { startActivityForResult(intent, request); } catch (ActivityNotFoundException e) { toast("没有可用的文件选择器"); }
    }
    private void sendMessage() {
        String text = chatInput.getText().toString(); if (text.trim().isEmpty() && pendingImages.length() == 0 && pendingFiles.length() == 0) return;
        JSONObject data = json("sid", sid, "text", text, "mode", sendMode, "requestId", UUID.randomUUID().toString(), "images", pendingImages, "files", pendingFiles);
        String requestId = data.optString("requestId"); pendingImages = new JSONArray(); pendingFiles = new JSONArray(); chatInput.setText("");
        renderPendingAttachments();
        synchronized (messages) { messages.add(json("role", "user", "text", text, "messageId", requestId, "seq", System.currentTimeMillis())); }
        renderHistory(); scrollChatBottom(); pendingView.setText("排队中…"); streamBuf.setLength(0); reasonBuf.setLength(0); streamTextView.setText("");
        async(() -> new JSONObject(httpPostTimeout("/api/dsh/send", data, 60000)), result -> { if (result.optBoolean("ok")) { setAndFollow(pendingView, result.optString("mode").equals("steer") ? "插话已接受" : "排队已接受"); startStream(); } else toast(result.optString("error")); });
    }
    private int streamGeneration;
    private void startStream() {
        if (sid.isEmpty()) return; closeStream(); lastStreamSeq = 0; final String requestedSid = sid; streamStartedAt = System.currentTimeMillis();
        final int generation = ++streamGeneration;
        streamThread = new Thread(() -> { try {
            if (!probeBase(serverBase)) resolveEndpoint("");
            HttpURLConnection c = (HttpURLConnection)new URL(serverBase + "/api/dsh/stream?sid=" + enc(requestedSid)).openConnection(); streamConn = c;
            c.setConnectTimeout(8000); c.setReadTimeout(90000); c.setRequestProperty("X-Bridge-Token", serverToken); c.setRequestProperty("Accept", "text/event-stream");
            String otp = Totp.now(prefs.getString("totpSecret", "")); if (!otp.isEmpty()) c.setRequestProperty("X-Bridge-OTP", otp);
            streamOpen = true; autoTicks = 0; BufferedReader reader = new BufferedReader(new InputStreamReader(c.getInputStream(), StandardCharsets.UTF_8)); String line;
            while (streamOpen && generation == streamGeneration && requestedSid.equals(sid) && (line = reader.readLine()) != null) {
                if (!line.startsWith("data:")) continue; try { JSONObject frame = new JSONObject(line.substring(5).trim()); ui.post(() -> { if (generation == streamGeneration) onStreamFrame(frame); }); } catch (JSONException ignored) { }
            }
            c.disconnect();
        } catch (Exception ignored) { }
        finally {
            if (generation == streamGeneration) { streamOpen = false; streamConn = null; if (requestedSid.equals(sid) && chatOpen) startAutoRefresh(); } }
        }, "dsh-sse"); streamThread.start();
    }
    private void closeStream() { streamOpen = false; streamGeneration++; HttpURLConnection c = streamConn; if (c != null) c.disconnect(); streamConn = null; }
    private void onStreamFrame(JSONObject frame) {
        int seq = frame.optInt("seq", ++lastStreamSeq); if (seq <= lastStreamSeq && frame.has("seq")) return; lastStreamSeq = seq;
        String type = frame.optString("type");
        if (type.equals("delta")) streamBuf.append(frame.optString("text"));
        else if (type.equals("reasoning")) reasonBuf.append(frame.optString("text"));
        else if (type.equals("tool/call") || type.equals("tool/result")) { setAndFollow(toolStatusView, (type.equals("tool/call") ? "正在执行 " : "工具完成 ") + frame.optJSONObject("data")); }
        else if (type.equals("turn/end")) { setAndFollow(toolStatusView, ""); loadHistory(false); }
        else if (type.equals("state")) setAndFollow(pendingView, frame.toString());
        else if (type.equals("error")) setAndFollow(pendingView, frame.optString("error"));
        scheduleStreamSync();
    }
    private boolean streamSyncScheduled;
    private void scheduleStreamSync() {
        if (streamSyncScheduled) return; streamSyncScheduled = true; ui.postDelayed(() -> { streamSyncScheduled = false;
            boolean atBottom = chatAtBottom();
            streamTextView.setText(streamBuf.toString());
            streamThinkView.setText(thinkMode.equals("hide") ? "" : thinkMode.equals("duration") && streamStartedAt > 0 ? "思考中… " + (System.currentTimeMillis() - streamStartedAt) / 1000 + " 秒" : reasonBuf.toString());
            if (atBottom) scrollChatBottom();
        }, 80);
    }
    private void startAutoRefresh() {
        if (!chatOpen || autoTicks >= 2400) { if (autoTicks >= 2400) toast("自动刷新已暂停，请手动刷新"); return; } autoTicks++;
        ui.postDelayed(() -> { if (chatOpen && !streamOpen) { loadHistory(false); startAutoRefresh(); } }, 3000);
    }
    private void chatMenu() {
        choices("会话", new String[]{"刷新", "重试", "会话统计", "生成的文件", "会话轨迹", "导出会话", "打开工作目录"}, which -> {
            if (which == 0) loadHistory(true); else if (which == 1) postSimple("/api/dsh/retry", json("sid", sid), () -> startStream());
            else if (which == 2) openStats(); else if (which == 3) openGeneratedFiles(); else if (which == 4) openTrajectory();
            else if (which == 5) async(() -> httpGet("/api/dsh/export?sid=" + enc(sid)), this::showTextDialog); else openFiles(sid, currentCwd());
        });
    }
    private String currentCwd() { synchronized (sessions) { for (JSONObject s : sessions) if (sid.equals(s.optString("id"))) return s.optString("cwd"); } return ""; }

    private void loadContext() {
        final String requestedSid = sid;
        async(() -> new JSONObject(httpGet("/api/dsh/context?sid=" + enc(sid))), result -> {
            if (!requestedSid.equals(sid)) return;
            modelCatalog = result.optJSONObject("model") == null ? new JSONObject() : result.optJSONObject("model").optJSONObject("catalog");
            JSONObject current = result.optJSONObject("model") == null ? null : result.optJSONObject("model").optJSONObject("current");
            String currentModel = current == null ? "" : current.optString("model", "").trim();
            modelLabel = currentModel.isEmpty() ? "模型" : currentModel;
            permissionCatalog = result.optJSONObject("permission") == null ? new JSONObject() : result.optJSONObject("permission").optJSONObject("catalog");
            permLabel = result.optJSONObject("permission") == null ? "权限" : result.optJSONObject("permission").optString("current", "权限");
            JSONObject presetInfo = result.optJSONObject("agentPreset");
            if (presetInfo == null || !presetInfo.optBoolean("supported", true)) {
                presetId = ""; presetSelectable = false; presetLabel = "模式";
                if (chatPresetChip != null) chatPresetChip.setVisibility(View.GONE);
            } else {
                presetId = presetInfo.optString("current", "");
                presetSelectable = presetInfo.optBoolean("selectable", false);
                JSONArray rows = presetInfo.optJSONArray("catalog");
                if (rows != null) presetCatalog = rows;
                String label = presetId;
                for (int i = 0; i < presetCatalog.length(); i++) {
                    JSONObject item = presetCatalog.optJSONObject(i);
                    if (item != null && presetId.equals(item.optString("id", ""))) { label = item.optString("name", presetId); break; }
                }
                presetLabel = label == null || label.trim().isEmpty() ? "模式" : label.trim();
                if (chatPresetChip != null) chatPresetChip.setVisibility(View.VISIBLE);
            }
            updateChatChips();
        });
    }
    private void showModelPicker() {
        if (modelCatalog == null) { toast("模型目录尚未加载"); loadContext(); return; }
        JSONArray groups = modelCatalog.optJSONArray("groups"); if (groups == null || groups.length() == 0) { toast("暂无可用模型"); return; }
        String[] names = new String[groups.length()]; for (int i = 0; i < names.length; i++) names[i] = groups.optJSONObject(i).optString("name", groups.optJSONObject(i).optString("id"));
        choices("选择厂商", names, which -> showModelsOfGroup(groups.optJSONObject(which)));
    }
    private void showModelsOfGroup(JSONObject group) {
        JSONArray models = group.optJSONArray("models"); if (models == null) return; String[] names = new String[models.length()];
        for (int i = 0; i < names.length; i++) { JSONObject m = models.optJSONObject(i); names[i] = m.optString("name", m.optString("id")) + (m.optString("id").equals(modelLabel) ? "（当前）" : ""); }
        choices(group.optString("name"), names, which -> pickModelById(group.optString("id"), models.optJSONObject(which)));
    }
    private void pickModelById(String provider, JSONObject model) {
        JSONObject reasoning = model.optJSONObject("reasoning"); JSONArray efforts = reasoning == null ? null : reasoning.optJSONArray("efforts");
        if (efforts == null || efforts.length() == 0) postModel(provider, model.optString("id"), "");
        else { String[] names = new String[efforts.length()]; for (int i = 0; i < names.length; i++) names[i] = efforts.optJSONObject(i).optString("name", efforts.optJSONObject(i).optString("id"));
            choices("推理强度", names, which -> postModel(provider, model.optString("id"), efforts.optJSONObject(which).optString("id"))); }
    }
    private void postModel(String provider, String model, String effort) {
        pendingView.setText("切换模型中…"); postSimple("/api/dsh/model", json("sid", sid, "provider", provider, "model", model, "reasoningEffort", effort), () -> { modelLabel = model; toast("模型已切换"); showChat(sid, chatTitle); });
    }
    private void showPermPicker() {
        JSONArray options = permissionCatalog == null ? null : permissionCatalog.optJSONArray("options"); if (options == null || options.length() == 0) { toast("权限目录尚未加载"); return; }
        String[] names = new String[options.length()]; for (int i = 0; i < names.length; i++) { Object item = options.opt(i); names[i] = item instanceof JSONObject ? ((JSONObject)item).optString("name", ((JSONObject)item).optString("id", ((JSONObject)item).optString("value"))) : String.valueOf(item); }
        choices("权限", names, which -> { Object item = options.opt(which); String id = item instanceof JSONObject ? ((JSONObject)item).optString("id", ((JSONObject)item).optString("value")) : String.valueOf(item);
            postSimple("/api/dsh/permission", json("sid", sid, "preset", id), () -> { permLabel = names[which]; updateChatChips(); toast("权限已更新"); }); });
    }
    private void showPresetPicker() {
        if (presetCatalog == null || presetCatalog.length() == 0) {
            async(() -> new JSONObject(httpGet("/api/dsh/presets")), result -> {
                JSONArray rows = result.optJSONArray("presets"); if (rows != null) presetCatalog = rows;
                if (presetCatalog.length() == 0) { toast("没有可用模式"); return; }
                showPresetPicker();
            });
            return;
        }
        ArrayList<String> ids = new ArrayList<>(), labels = new ArrayList<>(), names = new ArrayList<>(), descriptions = new ArrayList<>();
        for (int i = 0; i < presetCatalog.length(); i++) {
            JSONObject item = presetCatalog.optJSONObject(i); if (item == null) continue;
            String id = item.optString("id", "").trim(); if (id.isEmpty()) continue;
            String name = item.optString("name", "").trim(); if (name.isEmpty()) name = id;
            ids.add(id); names.add(name); labels.add(name + (id.equals(presetId) ? "（当前）" : ""));
            descriptions.add(item.optString("description", "").trim());
        }
        if (ids.isEmpty()) { toast("没有可用模式"); return; }
        ArrayAdapter<String> adapter = new ArrayAdapter<String>(this, android.R.layout.simple_list_item_2, android.R.id.text1, labels) {
            @Override public View getView(int position, View convertView, ViewGroup parent) {
                View view = super.getView(position, convertView, parent);
                TextView title = view.findViewById(android.R.id.text1), detail = view.findViewById(android.R.id.text2);
                if (title != null) title.setText(labels.get(position));
                if (detail != null) {
                    detail.setText(descriptions.get(position));
                    detail.setVisibility(descriptions.get(position).isEmpty() ? View.GONE : View.VISIBLE);
                    detail.setTextColor(MUTED);
                }
                return view;
            }
        };
        new AlertDialog.Builder(this).setTitle(presetSelectable ? "选择模式" : "选择模式（当前会话已锁定）").setAdapter(adapter,
            (d, which) -> applyPresetChoice(ids.get(which), names.get(which))).setNegativeButton("取消", null).show();
    }
    private void applyPresetChoice(String id, String name) {
        if (id.isEmpty()) return;
        if (id.equals(presetId)) { toast("当前已是「" + name + "」"); return; }
        if (!presetSelectable) {
            new AlertDialog.Builder(this).setTitle("当前会话不能换模式")
                .setMessage("DSH 已在当前会话固定「" + presetLabel + "」，开始对话后不能中途切换。\n\n用「" + name + "」新建一个会话？")
                .setNegativeButton("取消", null).setPositiveButton("新建会话", (d, w) -> createPresetSession(id, name)).show();
            return;
        }
        if (pendingView != null) pendingView.setText("切换模式中…");
        async(() -> new JSONObject(httpPost("/api/dsh/preset", json("sid", sid, "preset", id))), result -> {
            if (result.optBoolean("ok")) {
                presetId = id; presetLabel = name; updateChatChips();
                if (pendingView != null) pendingView.setText("");
                toast("模式已切换为「" + name + "」"); loadContext();
            } else {
                if (pendingView != null) pendingView.setText("");
                toast(result.optString("error", "模式切换失败"));
            }
        }, error -> {
            if (pendingView != null) pendingView.setText("");
            toast(error);
        });
    }
    private void createPresetSession(String id, String name) {
        async(() -> new JSONObject(httpPost("/api/dsh/new", json("cwd", currentCwd(), "agentPreset", id))), result -> {
            if (result.optBoolean("ok")) showChat(result.optString("sid"), name + " · 新会话");
            else toast(result.optString("error", "新建会话失败"));
        });
    }
    private void showSteerPicker() {
        choices("繁忙时发送方式", new String[]{"自动", "插话", "排队"}, which -> { sendMode = new String[]{"auto", "steer", "queue"}[which]; savePrefs(); updateChatChips(); toast("发送方式已保存"); });
    }
    private void loadChatStats() { if (chatOpen) async(() -> new JSONObject(httpGet("/api/dsh/stats?sid=" + enc(sid))), result -> lastStats = result); }
    private void loadGeneratedFiles() { if (chatOpen) async(() -> new JSONObject(httpGet("/api/dsh/generated?sid=" + enc(sid))), result -> lastGeneratedFiles = result); }

    private void openDrawer() {
        Dialog dialog = new Dialog(this); dialog.requestWindowFeature(Window.FEATURE_NO_TITLE); LinearLayout box = vertical(); box.setPadding(dp(20), dp(24), dp(20), dp(20)); box.setBackgroundColor(PAGE);
        String avatarData = prefs.getString("avatar", "");
        if (!avatarData.isEmpty()) {
            try { byte[] bytes = Base64.decode(avatarData, Base64.DEFAULT); ImageView avatar = new ImageView(this); avatar.setImageBitmap(BitmapFactory.decodeByteArray(bytes, 0, bytes.length)); avatar.setAdjustViewBounds(true); avatar.setMaxHeight(dp(72)); avatar.setMaxWidth(dp(72)); box.addView(avatar); }
            catch (Exception ignored) { box.addView(tv("DSH", 28, BLUE)); }
        } else { TextView avatar = tv("DSH", 28, BLUE); avatar.setGravity(Gravity.CENTER); box.addView(avatar); }
        boolean english = prefs.getBoolean("english", false);
        box.addView(tv(prefs.getString("nickname", "DSH 用户"), 20, INK)); box.addView(row(english ? "Sessions" : "会话列表", v -> { dialog.dismiss(); showSessions(); }));
        box.addView(row(english ? "Feature center" : "功能中心", v -> { dialog.dismiss(); openFeatureCenter(); }));
        box.addView(row(english ? "Remote control" : "远程控制", v -> { dialog.dismiss(); openRemoteControl(); })); box.addView(row(english ? "Connection" : "连接设置", v -> { dialog.dismiss(); openConnection(); }));
        box.addView(row(english ? "Settings" : "设置", v -> { dialog.dismiss(); openSettings(); })); box.addView(row(english ? "Help" : "帮助与反馈", v -> { dialog.dismiss(); showHelpDialog(); }));
        dialog.setContentView(box); dialog.show(); Window window = dialog.getWindow(); if (window != null) { window.setLayout(dp(300), -1); window.setGravity(Gravity.START | Gravity.TOP); window.setBackgroundDrawable(round(PAGE, 0)); }
    }
    private void openFeatureCenter() {
        pushNav(); currentPage = 14;
        FeatureCenter.show(this, pageBody(page(prefs.getBoolean("english", false) ? "Feature center" : "功能中心")));
    }
    private void openSettings() {
        if (currentPage != 3) pushNav(); currentPage = 3; LinearLayout page = pageBody(page("设置"));
        addSection(page, "个人资料", new String[][]{{"头像", "avatar"}, {"昵称", "nickname"}});
        addSection(page, "界面", new String[][]{{"界面风格", "theme"}, {"主题色", "accent"}, {"应用图标", "icon"}, {"字体大小", "font"}});
        addSection(page, "聊天", new String[][]{{"繁忙时发送方式", "steer"}, {"显示表情包图片", "memes"}, {"思考过程", "think"}, {"朗读音色", "tts"}});
        boolean phoneControl = prefs.getBoolean("phoneControl", false);
        addSection(page, "连接", new String[][]{{"连接设置", "connection"}, {"测试连接", "test"},
            {phoneControl ? "手机控制轮询：已开启" : "手机控制轮询：已关闭", "phoneControl"}});
        addSection(page, "娱乐", new String[][]{{"音乐 / 购物 / 游戏 / 插件", "fun"}});
        addSection(page, "会话", new String[][]{{"会话统计", "stats"}, {"生成的文件", "generated"}, {"会话轨迹", "trajectory"}, {"显示已归档会话", "archived"}});
        addSection(page, "应用", new String[][]{{"DeepSeek 免费版", "deepseek"}, {"语言", "language"}, {"文件打开方式", "fileRules"}});
        addSection(page, "账号", new String[][]{{"账号管理", "account"}}); addSection(page, "数据", new String[][]{{"数据管理", "data"}, {"加密冷存储", "cold"}});
        addSection(page, "关于", new String[][]{{"检查更新", "update"}, {"服务协议", "agreement"}, {"帮助与反馈", "help"}});
        page.addView(tv("DSH Remote " + appVersionLabel(), 12, MUTED));
    }
    private void settingAction(String key) {
        if (key.equals("avatar")) showAvatarMenu(); else if (key.equals("nickname")) showNicknameDialog();
        else if (key.equals("theme")) showThemePicker(); else if (key.equals("accent")) showAccentPicker(); else if (key.equals("icon")) showIconPicker(); else if (key.equals("font")) showFontSizePicker();
        else if (key.equals("steer")) showSteerPicker(); else if (key.equals("memes")) { showMemes = !showMemes; savePrefs(); toast(showMemes ? "已显示表情" : "已隐藏表情"); }
        else if (key.equals("think")) showThinkModePicker(); else if (key.equals("tts")) openTtsSettings(); else if (key.equals("connection")) openConnection(); else if (key.equals("test")) testConnection();
        else if (key.equals("fun")) openFun(); else if (key.equals("stats")) openStats(); else if (key.equals("generated")) openGeneratedFiles(); else if (key.equals("trajectory")) openTrajectory();
        else if (key.equals("archived")) { showArchived = !showArchived; savePrefs(); toast(showArchived ? "显示归档" : "隐藏归档"); }
        else if (key.equals("phoneControl")) {
            boolean enabled = !prefs.getBoolean("phoneControl", false);
            prefs.edit().putBoolean("phoneControl", enabled).apply();
            if (enabled) { PhoneControlPoller.start(this); toast("手机控制轮询已开启（需开启无障碍服务）"); }
            else { PhoneControlPoller.stop(); toast("手机控制轮询已关闭"); }
            openSettings();
        }
        else if (key.equals("deepseek")) openDeepSeek(); else if (key.equals("language")) showLanguageDialog(); else if (key.equals("fileRules")) showFileRulesMenu();
        else if (key.equals("account")) showAccountDialog(); else if (key.equals("data")) showDataDialog(); else if (key.equals("update")) checkUpdate(true);
        else if (key.equals("agreement")) showAgreementDialog(); else if (key.equals("help")) showHelpDialog();
        else if (key.equals("cold")) openColdStore();
    }
    void openColdStore() {
        if (currentPage != 3) pushNav(); currentPage = 15; coldStore.open(pageBody(page("冷存储")));
    }
    private void showThemePicker() { choices("界面风格", new String[]{"浅色", "深色"}, which -> { themeDark = which == 1; applyThemeColors(); savePrefs(); recreate(); }); }
    private void showAccentPicker() { choices("主题色", new String[]{"蓝", "绿", "紫", "橙", "红", "粉", "青"}, which -> { accent = which; applyThemeColors(); savePrefs(); recreate(); }); }
    private void showFontSizePicker() {
        String[] values = {"70%", "85%", "100%", "120%", "140%", "160%"}; choices("字体大小", values, which -> { fontScale = new int[]{70, 85, 100, 120, 140, 160}[which]; savePrefs(); recreate(); });
    }
    private void applyLauncherIcon(int selected) {
        PackageManager pm = getPackageManager(); for (int i = 0; i < COLORS.length; i++) {
            String name = "Launcher" + Character.toUpperCase(COLORS[i].charAt(0)) + COLORS[i].substring(1);
            pm.setComponentEnabledSetting(new ComponentName(this, "com.dsh.remote." + name), i == selected ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP);
        }
    }
    private void showIconPicker() { choices("应用图标", new String[]{"蓝", "绿", "紫", "橙", "红", "粉", "青"}, which -> { applyLauncherIcon(which); prefs.edit().putInt("icon", which).apply(); toast("图标已切换"); }); }
    private void showThinkModePicker() { choices("思考过程", new String[]{"显示", "隐藏", "仅时长"}, which -> { thinkMode = new String[]{"show", "hide", "duration"}[which]; savePrefs(); }); }
    private void openTtsSettings() { try { startActivity(new Intent("com.android.settings.TTS_SETTINGS")); } catch (Exception e) { startActivity(new Intent(Settings.ACTION_SETTINGS)); } }
    private void showAvatarMenu() {
        choices("头像", new String[]{"从相册选择", "拍照", "恢复默认"}, which -> { if (which == 0) pick(REQ_AVATAR, "image/*"); else if (which == 1) takePhoto(REQ_CAMERA); else prefs.edit().remove("avatar").apply(); });
    }
    private void showNicknameDialog() {
        EditText e = input("昵称", prefs.getString("nickname", "DSH 用户")); new AlertDialog.Builder(this).setTitle("昵称").setView(e).setNegativeButton("取消", null)
            .setPositiveButton("保存", (d, w) -> prefs.edit().putString("nickname", e.getText().toString()).apply()).show();
    }
    private void showLanguageDialog() { choices("语言 / Language", new String[]{"简体中文", "English"}, which -> { prefs.edit().putBoolean("english", which == 1).apply(); recreate(); }); }
    private void showFileRulesMenu() {
        EditText e = input("扩展名，例如 pdf", ""); choices("默认文件打开方式", new String[]{"内置查看", "系统选择", "指定应用"}, which -> {
            String mode = new String[]{"builtin", "system", "app"}[which]; if (which < 2) new AlertDialog.Builder(this).setTitle("文件规则").setView(e).setPositiveButton("保存", (d, w) -> prefs.edit().putString("fileRule_" + e.getText().toString().toLowerCase(), mode).apply()).show();
            else toast("请在系统打开方式中选择目标应用");
        });
    }
    private void showAccountDialog() { showTextDialog("账号数据由本机 DSH 桌面程序管理。DSH Remote 不保存或上传你的 DSH 账号密码。"); }
    private void showDataDialog() {
        choices("数据管理", new String[]{"清理图片缓存", "导出本地配置", "重置连接设置"}, which -> {
            if (which == 0) { for (File f : getCacheDir().listFiles()) f.delete(); toast("缓存已清理"); }
            else if (which == 1) { String safe = "服务器：" + serverBase + "\n主题：" + (themeDark ? "深色" : "浅色") + "\n（令牌未包含）"; showTextDialog(safe); }
            else confirm("重置连接", "清除服务器地址、令牌和端点缓存？", () -> { prefs.edit().remove("serverBase").remove("remoteUrl").remove("serverToken").remove("endpoints").apply(); toast("已重置，请重新配对"); });
        });
    }
    private void showAgreementDialog() { showTextDialog("DSH Remote 是独立开源工具，与 DeepSeek 官方无隶属或背书关系。使用本软件产生的操作与后果由用户自行承担。远程控制接口具有完整权限，请仅在可信网络中使用并保护令牌。"); }
    private void showHelpDialog() {
        String diagnostic = "版本：" + appVersionLabel() + "\n服务器：" + serverBase + "\n连接状态：" + connectionStateLabel() + "\n最近错误：" + prefs.getString("lastError", "无");
        new AlertDialog.Builder(this).setTitle("帮助与反馈").setMessage(diagnostic + "\n\n排查：确认 bridge 正在运行、令牌一致、手机与电脑网络可达。")
            .setPositiveButton("复制诊断", (d, w) -> copy(diagnostic)).setNegativeButton("关闭", null).show();
    }
    private void showTextDialog(String text) { new AlertDialog.Builder(this).setTitle("DSH Remote").setMessage(text).setPositiveButton("复制", (d, w) -> copy(text)).setNegativeButton("关闭", null).show(); }

    private void openConnection() {
        pushNav(); currentPage = 4; LinearLayout page = pageBody(page("连接设置")); EditText server = input("服务器地址", serverBase); EditText remote = input("远程 HTTPS 地址（可选）", remoteUrl); EditText token = input("令牌", serverToken);
        page.addView(server); page.addView(remote); page.addView(token); page.addView(row("连接方式：" + connMode, v -> choices("连接方式", new String[]{"自动", "局域网", "远程"}, which -> { connMode = new String[]{"auto", "lan", "remote"}[which]; savePrefs(); openConnection(); })));
        page.addView(button("测试连接", v -> { serverBase = server.getText().toString().trim().replaceAll("/$", ""); remoteUrl = remote.getText().toString().trim().replaceAll("/$", ""); serverToken = token.getText().toString().trim(); testConnection(); }));
        page.addView(button("扫码连接", v -> scanQr())); page.addView(button("UDP 广播发现局域网设备", v -> discoverLan())); page.addView(button("NFC 一贴连接", v -> { if (nfc == null) { toast("此设备不支持 NFC"); } else { nfcWrite = false; new AlertDialog.Builder(this).setTitle("NFC 一贴连接").setMessage("请将已有配对标签贴近手机背面，读取成功后会自动测试连接。").setNegativeButton("取消", null).show(); } }));
        page.addView(button("写入 NFC 配对标签", v -> writeNfcTag())); page.addView(button("保存", v -> {
            serverBase = server.getText().toString().trim().replaceAll("/$", ""); remoteUrl = remote.getText().toString().trim().replaceAll("/$", ""); serverToken = token.getText().toString().trim(); savePrefs(); resolveEndpoint(""); showSessions();
        }));
    }
    private void testConnection() {
        async(() -> new JSONObject(httpGet("/api/ping")), result -> { toast(result.optBoolean("ok") ? "连接成功：" + result.optString("host") : "连接失败"); connDot.setTextColor(result.optBoolean("ok") ? 0xff27a56f : 0xffd05050); if (result.optBoolean("ok")) { savePrefs(); refreshEndpointsAt(serverBase); } });
    }
    private void handlePairPayload(String payload) {
        try {
            JSONObject pair = new JSONObject(payload); if (!"dsh-remote-pair".equals(pair.optString("type"))) throw new JSONException("type");
            String token = pair.getString("token");
            JSONArray servers = pair.getJSONArray("servers"); remoteUrl = ""; serverBase = "";
            for (int i = 0; i < servers.length(); i++) { String url = servers.getString(i).replaceAll("/$", ""); if (url.startsWith("https://")) remoteUrl = url; else if (serverBase.isEmpty()) serverBase = url; }
            if (serverBase.isEmpty()) serverBase = remoteUrl;
            if (pair.optBoolean("once", false)) { toast("配对信息已读取，正在换发设备令牌…"); exchangePairToken(token); }
            else { serverToken = token; savePrefs(); testConnection(); toast("配对信息已读取"); }
        } catch (Exception e) { toast("无效的配对数据"); }
    }
    /** Burn the one-time pairing token for a revocable device token. */
    private void exchangePairToken(String oneTimeToken) {
        String base = serverBase.isEmpty() ? remoteUrl : serverBase;
        if (base.isEmpty()) { toast("没有可用的服务器地址"); return; }
        String name = Build.MODEL == null || Build.MODEL.isEmpty() ? "Android" : Build.MODEL;
        async(() -> new JSONObject(httpPostWithToken(base, "/api/pair/exchange", json("name", name, "platform", "android"), oneTimeToken, 15000)), result -> {
            serverToken = result.optString("token");
            if (serverToken.isEmpty()) { toast("配对失败：服务器未返回设备令牌"); return; }
            savePrefs(); testConnection(); toast("配对成功，已换发本机设备令牌");
        }, error -> toast("配对失败：" + error));
    }
    /** Broadcast a UDP probe and let the user pick one of the bridges that answered. */
    private void discoverLan() {
        toast("正在通过 UDP 广播搜索局域网设备…");
        async(() -> LanDiscovery.scan(2000), devices -> {
            if (devices.isEmpty()) { toast("没有发现设备（请确认手机与电脑在同一局域网）"); return; }
            String[] labels = new String[devices.size()];
            for (int i = 0; i < devices.size(); i++) { LanDiscovery.Device d = devices.get(i); labels[i] = d.name + "  " + d.version + "\n" + d.mac + "\n" + d.url; }
            new AlertDialog.Builder(this).setTitle("发现设备").setItems(labels, (dialog, which) -> connectDiscovered(devices.get(which))).setNegativeButton("取消", null).show();
        }, error -> toast("搜索失败：" + error));
    }
    private void connectDiscovered(LanDiscovery.Device device) {
        serverBase = device.url; if (!device.mac.isEmpty()) wolMac = device.mac;
        if (!device.token.isEmpty()) { toast("已发现 " + device.name + "，正在配对…"); exchangePairToken(device.token); }
        else { savePrefs(); openConnection(); }
    }
    private void scanQr() { takePhoto(REQ_QR); }
    private void takePhoto(int request) {
        try {
            File file = new File(getCacheDir(), request == REQ_QR ? "pair-qr.jpg" : "avatar-camera.jpg"); cameraUri = Uri.fromFile(file);
            cameraUri = Uri.parse("content://com.dsh.remote.fileprovider/" + file.getName());
            Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE); intent.putExtra(MediaStore.EXTRA_OUTPUT, cameraUri); intent.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivityForResult(intent, request);
        } catch (Exception e) { toast("无法打开相机：" + e.getMessage()); }
    }
    private void decodeQr(Uri uri) {
        async(() -> {
            Bitmap bitmap = decodeSampled(uri, 1600);
            int[] pixels = new int[bitmap.getWidth() * bitmap.getHeight()]; bitmap.getPixels(pixels, 0, bitmap.getWidth(), 0, 0, bitmap.getWidth(), bitmap.getHeight());
            RGBLuminanceSource source = new RGBLuminanceSource(bitmap.getWidth(), bitmap.getHeight(), pixels);
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(source))).getText();
        }, this::handlePairPayload);
    }
    private String buildPairJson() {
        JSONArray servers = new JSONArray(); if (!serverBase.isEmpty()) servers.put(serverBase); if (!remoteUrl.isEmpty()) servers.put(remoteUrl);
        return json("type", "dsh-remote-pair", "v", 1, "token", serverToken, "servers", servers).toString();
    }
    private void writeNfcTag() { if (nfc == null) toast("此设备不支持 NFC"); else { nfcWrite = true; new AlertDialog.Builder(this).setTitle("写入配对").setMessage("请将空白 NFC 标签贴近手机背面。").setNegativeButton("取消", (d, w) -> nfcWrite = false).show(); } }
    private void handleNfcIntent(Intent intent) {
        Tag tag = intent.getParcelableExtra(NfcAdapter.EXTRA_TAG); if (tag == null) return;
        if (nfcWrite) { netPool.execute(() -> { try {
                NdefMessage message = new NdefMessage(NdefRecord.createMime("application/dsh-remote.pair", buildPairJson().getBytes(StandardCharsets.UTF_8)));
                Ndef ndef = Ndef.get(tag); if (ndef != null) { ndef.connect(); if (!ndef.isWritable() || ndef.getMaxSize() < message.getByteArrayLength()) throw new IOException("标签不可写或容量不足"); ndef.writeNdefMessage(message); ndef.close(); }
                else { NdefFormatable format = NdefFormatable.get(tag); if (format == null) throw new IOException("不支持此标签"); format.connect(); format.format(message); format.close(); }
                ui.post(() -> { nfcWrite = false; toast("NFC 标签已写入"); });
            } catch (Exception e) { ui.post(() -> toast("NFC 写入失败：" + e.getMessage())); } }); return; }
        Parcelable[] raw = intent.getParcelableArrayExtra(NfcAdapter.EXTRA_NDEF_MESSAGES);
        if (raw == null) {
            netPool.execute(() -> { try { Ndef ndef = Ndef.get(tag); if (ndef != null) { ndef.connect(); NdefMessage message = ndef.getNdefMessage(); ndef.close(); if (message != null) ui.post(() -> handleNdefMessage(message)); } } catch (Exception e) { ui.post(() -> toast("NFC 读取失败：" + e.getMessage())); } });
            return;
        }
        for (Parcelable item : raw) handleNdefMessage((NdefMessage)item);
    }
    private void handleNdefMessage(NdefMessage message) {
        for (NdefRecord record : message.getRecords()) {
            try { String mime = new String(record.getType(), StandardCharsets.UTF_8); String payload;
                if ("application/dsh-remote.pair".equals(mime)) payload = new String(record.getPayload(), StandardCharsets.UTF_8);
                else { byte[] bytes = record.getPayload(); int language = bytes[0] & 0x3f; payload = new String(bytes, 1 + language, bytes.length - 1 - language, StandardCharsets.UTF_8); }
                handlePairPayload(payload); return;
            } catch (Exception ignored) { }
        }
    }
    private void handlePairIntent(Intent intent) { if (intent != null && (NfcAdapter.ACTION_NDEF_DISCOVERED.equals(intent.getAction()) || NfcAdapter.ACTION_TAG_DISCOVERED.equals(intent.getAction()) || NfcAdapter.ACTION_TECH_DISCOVERED.equals(intent.getAction()))) handleNfcIntent(intent); }
    @Override protected void onNewIntent(Intent intent) { super.onNewIntent(intent); handlePairIntent(intent); }
    @Override protected void onResume() { super.onResume(); if (nfc != null) nfc.enableReaderMode(this, this::handleNfcTag, NfcAdapter.FLAG_READER_NFC_A | NfcAdapter.FLAG_READER_NFC_B | NfcAdapter.FLAG_READER_NFC_F | NfcAdapter.FLAG_READER_NFC_V, null); }
    private void handleNfcTag(Tag tag) { Intent intent = new Intent(NfcAdapter.ACTION_TAG_DISCOVERED); intent.putExtra(NfcAdapter.EXTRA_TAG, tag); handleNfcIntent(intent); }
    @Override protected void onPause() { super.onPause(); if (nfc != null) nfc.disableReaderMode(this); }

    private void openStats() {
        if (sid.isEmpty()) { toast("请先打开会话"); return; }
        if (lastStats != null) { showJsonPage("会话统计", lastStats); return; }
        async(() -> new JSONObject(httpGet("/api/dsh/stats?sid=" + enc(sid))), result -> { lastStats = result; showJsonPage("会话统计", result); });
    }
    private void openGeneratedFiles() {
        if (sid.isEmpty()) { toast("请先打开会话"); return; }
        if (lastGeneratedFiles != null) { showGeneratedFiles(lastGeneratedFiles); return; }
        async(() -> new JSONObject(httpGet("/api/dsh/generated?sid=" + enc(sid) + "&refresh=1")), result -> { lastGeneratedFiles = result; showGeneratedFiles(result); });
    }
    private void showGeneratedFiles(JSONObject result) {
        LinearLayout page = pageBody(page("生成的文件")); JSONArray rows = result.optJSONArray("files"); if (rows == null || rows.length() == 0) page.addView(tv("暂无生成文件", 15, MUTED));
        for (int i = 0; rows != null && i < rows.length(); i++) { JSONObject file = rows.optJSONObject(i); page.addView(row(file.optString("name") + "  " + file.optLong("size") + " B", v -> downloadGenerated(file))); }
    }
    private void downloadGenerated(JSONObject file) { String path = file.optString("path"); async(() -> httpGet("/api/files/read?sid=" + enc(sid) + "&path=" + enc(path)), text -> { try { showTextDialog(new JSONObject(text).optString("text")); } catch (JSONException e) { toast("文件读取失败"); } }); }
    private void openTrajectory() {
        if (sid.isEmpty()) { toast("请先打开会话"); return; } async(() -> new JSONObject(httpGet("/api/dsh/trajectory?sid=" + enc(sid) + "&limit=160")), result -> showJsonPage("会话轨迹", result));
    }
    private void showJsonPage(String title, JSONObject value) {
        pushNav(); currentPage = 5; LinearLayout page = pageBody(page(title)); TextView text = tv(value.toString(), 13, INK); text.setTextIsSelectable(true); page.addView(text);
    }
    private void openSearch() {
        pushNav(); currentPage = 6; LinearLayout page = pageBody(page("搜索会话")); EditText query = input("标题、路径或正文", ""); page.addView(query); LinearLayout results = vertical(); page.addView(results);
        page.addView(button("搜索", v -> async(() -> new JSONObject(httpGet("/api/dsh/search?q=" + enc(query.getText().toString()) + "&scan=1")), result -> {
            results.removeAllViews(); JSONArray rows = result.optJSONArray("items"); for (int i = 0; rows != null && i < rows.length(); i++) { JSONObject item = rows.optJSONObject(i); results.addView(row(item.optString("title") + "\n" + item.optString("cwd"), x -> showChat(item.optString("id"), item.optString("title")))); }
        })));
    }
    private void forwardMessages() { choices("转发", new String[]{"复制会话文本", "选择目标会话"}, which -> { if (which == 0) copy(messagesText()); else chooseForwardTarget(messagesText()); }); }
    private void forwardOne(JSONObject message) { chooseForwardTarget(message.optString("text")); }
    private String messagesText() { StringBuilder out = new StringBuilder(); synchronized (messages) { for (JSONObject m : messages) out.append(m.optString("role")).append(": ").append(m.optString("text")).append("\n\n"); } return out.toString(); }
    private void chooseForwardTarget(String text) {
        synchronized (sessions) { String[] names = new String[sessions.size()]; for (int i = 0; i < names.length; i++) names[i] = sessions.get(i).optString("title");
            choices("目标会话", names, which -> { JSONObject target = sessions.get(which); postSimple("/api/dsh/send", json("sid", target.optString("id"), "text", text, "mode", "queue", "requestId", UUID.randomUUID().toString()), () -> toast("已转发")); }); }
    }
    private void openMemes() {
        pushNav(); currentPage = 7; LinearLayout page = pageBody(page("表情")); EditText query = input("搜索表情", ""); LinearLayout list = vertical(); page.addView(query); page.addView(list);
        page.addView(button("搜索", v -> async(() -> new JSONObject(httpGet("/api/dsh/memes?q=" + enc(query.getText().toString()) + "&limit=60")), result -> {
            list.removeAllViews(); JSONArray rows = result.optJSONArray("items");
            if (rows == null || rows.length() == 0) { list.addView(tv("未找到表情", 14, MUTED)); return; }
            for (int i = 0; i < rows.length(); i++) {
                JSONObject meme = rows.optJSONObject(i);
                String desc = meme.optString("desc", ""); String path = meme.optString("path", "");
                LinearLayout item = new LinearLayout(this); item.setOrientation(LinearLayout.HORIZONTAL); item.setGravity(Gravity.CENTER_VERTICAL);
                item.setPadding(dp(10), dp(8), dp(10), dp(8)); item.setBackground(round(CARD, 12));
                ImageView thumb = new ImageView(this); thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(110), dp(110)); lp.setMargins(0, 0, dp(12), 0); thumb.setLayoutParams(lp); item.addView(thumb);
                TextView label = tv(desc.isEmpty() ? "表情" : desc, 14, INK); item.addView(label);
                item.setOnClickListener(clicked -> { chatInput.append("[表情: " + desc + "]"); onBackPressed(); });
                list.addView(item);
                if (!path.isEmpty()) loadImage(thumb, "/api/dsh/meme/image?path=" + enc(path));
                else if (!desc.isEmpty()) loadImage(thumb, "/api/dsh/meme/image?desc=" + enc(desc));
            }
        })));
    }

    private void openFiles(String sessionId, String path) {
        pushNav(); currentPage = 8; LinearLayout page = pageBody(page("文件")); TextView current = tv(path, 13, MUTED); page.addView(current); LinearLayout list = vertical(); page.addView(list);
        async(() -> new JSONObject(httpGet("/api/files/list?sid=" + enc(sessionId) + "&path=" + enc(path))), result -> {
            current.setText(result.optString("path", path)); JSONArray rows = result.optJSONArray("entries");
            if (rows == null || rows.length() == 0) { String cwd = currentCwd(); page.addView(button("打开本机路径", v -> openLocalFiles(cwd))); }
            for (int i = 0; rows != null && i < rows.length(); i++) { JSONObject item = rows.optJSONObject(i); String name = item.optString("name", item.optString("path")); String full = item.optString("path", path + File.separator + name); boolean dir = item.optBoolean("directory", "directory".equals(item.optString("type")));
                list.addView(row((dir ? "[目录] " : "[文件] ") + name, v -> { if (dir) openFiles(sessionId, full); else openRemoteFile(sessionId, full); })); }
        });
    }
    private void openLocalFiles(String root) {
        EditText path = input("完整文件路径", root); new AlertDialog.Builder(this).setTitle("读取电脑文件").setView(path).setNegativeButton("取消", null).setPositiveButton("读取", (d, w) -> {
            async(() -> new String(httpGetBytes("/api/files/raw?root=" + enc(root) + "&path=" + enc(path.getText().toString())), StandardCharsets.UTF_8), this::showTextDialog);
        }).show();
    }
    private void openRemoteFile(String sessionId, String path) {
        String ext = MimeTypeMap.getFileExtensionFromUrl(path).toLowerCase(Locale.ROOT); String rule = prefs.getString("fileRule_" + ext, "system");
        if (rule.equals("builtin")) async(() -> new JSONObject(httpGet("/api/files/read?sid=" + enc(sessionId) + "&path=" + enc(path))), result -> showTextDialog(result.optString("text")));
        else choices(path, new String[]{"内置查看", "下载并打开", "复制路径"}, which -> {
            if (which == 0) async(() -> new JSONObject(httpGet("/api/files/read?sid=" + enc(sessionId) + "&path=" + enc(path))), result -> showTextDialog(result.optString("text")));
            else if (which == 1) downloadAndOpen(currentCwd(), path); else copy(path);
        });
    }
    private void downloadAndOpen(String root, String path) {
        async(() -> { byte[] bytes = httpGetBytes("/api/files/raw?root=" + enc(root) + "&path=" + enc(path)); File out = new File(getCacheDir(), pathDisplayName(path)); try (FileOutputStream stream = new FileOutputStream(out)) { stream.write(bytes); } return out; }, file -> {
            openColdFile(file);
        });
    }
    /** Open a restored cache file through the App's FileProvider (also used after cold retrieval). */
    void openColdFile(File file) {
        String relative = file.getName();
        try {
            String base = getCacheDir().getCanonicalPath(); String full = file.getCanonicalPath();
            if (full.startsWith(base + File.separator)) relative = full.substring(base.length() + 1).replace('\\', '/');
        } catch (Exception ignored) { }
        Uri uri = Uri.parse("content://com.dsh.remote.fileprovider/" + Uri.encode(relative, "/")); Intent view = new Intent(Intent.ACTION_VIEW); view.setDataAndType(uri, MimeTypeMap.getSingleton().getMimeTypeFromExtension(MimeTypeMap.getFileExtensionFromUrl(file.getName()))); view.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        try { startActivity(Intent.createChooser(view, "打开文件")); } catch (Exception e) { toast("没有可打开此文件的应用"); }
    }

    private void openRemoteControl() {
        pushNav(); currentPage = 9; LinearLayout page = pageBody(page("远程控制"));
        page.addView(row("投屏与键鼠", v -> openScreen())); page.addView(row("远程终端", v -> openTerminal())); page.addView(row("电源", v -> powerMenu())); page.addView(row("局域网唤醒（WoL）", v -> wakeOnLan()));
        page.addView(row("执行电脑命令", v -> { EditText command = input("cmd 命令", ""); new AlertDialog.Builder(this).setTitle("执行命令").setView(command).setPositiveButton("执行", (d, w) -> async(() -> new JSONObject(httpPost("/api/exec", json("cmd", command.getText().toString()))), result -> showTextDialog(result.optString("output")))).setNegativeButton("取消", null).show(); }));
        page.addView(row("启动 DSH", v -> postSimple("/api/launch", new JSONObject(), () -> toast("DSH 启动命令已发送"))));
    }
    private void powerMenu() {
        String[] labels = {"关机", "重启", "锁定", "关闭显示器", "休眠"}; String[] actions = {"shutdown", "reboot", "lock", "monitor_off", "hibernate"};
        choices("电源操作", labels, which -> confirm("确认" + labels[which], "此操作将直接控制电脑。", () -> postSimple("/api/power", json("action", actions[which], "confirm", true), () -> toast("命令已发送"))));
    }
    private void wakeOnLan() { EditText mac = input("MAC 地址", wolMac); new AlertDialog.Builder(this).setTitle("局域网唤醒").setView(mac).setPositiveButton("唤醒", (d, w) -> postSimple("/api/wol", json("mac", mac.getText().toString()), () -> toast("魔术包已发送"))).setNegativeButton("取消", null).show(); }
    private volatile boolean screenRunning;
    private volatile float screenZoom = 1f;
    private int screenX, screenY, screenWidth = 1920, screenHeight = 1080;
    private final Set<String> screenMods = new LinkedHashSet<>();
    private final Map<String, List<TextView>> screenModButtons = new HashMap<>();
    private final List<Button> screenKbTabs = new ArrayList<>();
    private final List<View> screenKbPages = new ArrayList<>();
    private TextView screenModStatus;
    private final Object screenMouseLock = new Object();
    private final ExecutorService screenMousePool = Executors.newSingleThreadExecutor();
    private int screenMouseDx, screenMouseDy;
    private boolean screenMousePumping;
    private static final float SCREEN_MOUSE_SENSITIVITY = 1.6f;
    private static final int SCREEN_WHEEL_STEP_DP = 30, SCREEN_WHEEL_DELTA = 120;
    private static final Set<String> SCREEN_KEY_ACTION_NAMES = new HashSet<>(Arrays.asList("ENTER", "ESC", "TAB", "BACKSPACE", "DELETE", "UP", "DOWN", "LEFT", "RIGHT", "HOME", "END"));
    // Paged 107-key Windows keyboard (4 pages). Every key is a >= 48dp touch target:
    // 5 columns on a 360dp phone give ~64dp wide, 50dp tall keys (6 columns ~53dp, 4 columns ~81dp).
    // "label weight" (space separated) widens a key inside its row.
    private static final String[] SCREEN_KEYBOARD_TABS = {"字母", "符号", "功能", "小键盘"};
    private static final String[][][] SCREEN_KEYBOARD_PAGES = {
        {   // 字母：QWERTY 折成每行 5 键
            {"Q", "W", "E", "R", "T"},
            {"Y", "U", "I", "O", "P"},
            {"A", "S", "D", "F", "G"},
            {"H", "J", "K", "L", ";"},
            {"Z", "X", "C", "V", "B"},
            {"N", "M", ",", ".", "/"},
            {"Shift", "Ctrl", "Alt", "Win"},
            {"Space 3", "Backspace", "Enter"}
        },
        {   // 符号 / 数字
            {"1", "2", "3", "4", "5", "6"},
            {"7", "8", "9", "0", "-", "="},
            {"`", "~", "!", "@", "#", "$"},
            {"%", "^", "&", "*", "(", ")"},
            {"_", "+", "[", "]", "{", "}"},
            {"\\", "|", ";", ":", "'", "\""},
            {",", ".", "<", ">", "?", "/"},
            {"Space 3", "Backspace 1.5", "Enter 1.5"}
        },
        {   // F1-F12 + 导航 / 编辑键
            {"Esc", "F1", "F2", "F3", "F4"},
            {"F5", "F6", "F7", "F8", "F9"},
            {"F10", "F11", "F12", "PrtSc", "ScrLk"},
            {"Pause", "Ins", "Home", "PgUp", "Del"},
            {"End", "PgDn", "Mute", "Vol-", "Vol+"},
            {"←", "↑", "↓", "→", "Menu"},
            {"Tab", "Caps", "Backspace", "Enter", "Space"}
        },
        {   // 数字小键盘
            {"NumLk", "/", "*", "-"},
            {"7", "8", "9", "+"},
            {"4", "5", "6", "Backspace"},
            {"1", "2", "3", "Enter"},
            {"0 2", ".", "Space"}
        }
    };
    private void openScreen() {
        pushNav(); currentPage = 10; ScrollView screenScroll = page("投屏"); LinearLayout page = pageBody(screenScroll); ZoomImageView image = new ZoomImageView(this); image.setBackgroundColor(Color.BLACK); page.addView(image, new LinearLayout.LayoutParams(-1, dp(420)));
        TextView zoomLevel = tv("100%", 10, MUTED); zoomLevel.setGravity(Gravity.CENTER); zoomLevel.setSingleLine(true); zoomLevel.setPadding(0, 0, 0, 0); image.setOnZoomChangeListener(zoom -> { screenZoom = zoom; zoomLevel.setText(Math.round(zoom * 100) + "%"); });
        LinearLayout zoomControls = new LinearLayout(this); zoomControls.addView(button("放大", v -> image.zoomBy(1.5f))); zoomControls.addView(button("缩小", v -> image.zoomBy(1f / 1.5f))); zoomControls.addView(button("还原", v -> image.resetZoom())); zoomControls.addView(zoomLevel, new LinearLayout.LayoutParams(0, -1, 1)); page.addView(zoomControls);
        page.addView(tv("双指缩放，放大后拖动；双击放大或还原。轻点画面可远程点击。", 12, MUTED));
        screenMods.clear(); screenModButtons.clear(); screenKbTabs.clear(); screenKbPages.clear(); screenModStatus = null;
        synchronized (screenMouseLock) { screenMouseDx = 0; screenMouseDy = 0; }
        final Button keyboardSwitch = screenTabButton("键盘"), mouseSwitch = screenTabButton("鼠标");
        keyboardSwitch.setContentDescription("展开或收起键盘面板"); mouseSwitch.setContentDescription("展开或收起鼠标触控板");
        final LinearLayout keyboardPanel = vertical(); keyboardPanel.setVisibility(View.GONE);
        final LinearLayout mousePanel = vertical(); mousePanel.setVisibility(View.GONE);
        LinearLayout screenSwitches = new LinearLayout(this); screenSwitches.addView(keyboardSwitch, screenButtonParams()); screenSwitches.addView(mouseSwitch, screenButtonParams());
        page.addView(screenSwitches); page.addView(keyboardPanel); page.addView(mousePanel);
        keyboardSwitch.setOnClickListener(v -> {
            boolean show = keyboardPanel.getVisibility() != View.VISIBLE;
            keyboardPanel.setVisibility(show ? View.VISIBLE : View.GONE);
            if (show) mousePanel.setVisibility(View.GONE); else clearScreenModifiers();
            styleScreenTab(keyboardSwitch, show); styleScreenTab(mouseSwitch, false);
            if (show) screenScroll.post(() -> screenScroll.smoothScrollTo(0, Math.max(0, screenSwitches.getTop() - dp(6))));
        });
        mouseSwitch.setOnClickListener(v -> {
            boolean show = mousePanel.getVisibility() != View.VISIBLE;
            mousePanel.setVisibility(show ? View.VISIBLE : View.GONE);
            if (show) { keyboardPanel.setVisibility(View.GONE); clearScreenModifiers(); }
            styleScreenTab(mouseSwitch, show); styleScreenTab(keyboardSwitch, false);
            if (show) screenScroll.post(() -> screenScroll.smoothScrollTo(0, Math.max(0, screenSwitches.getTop() - dp(6))));
        });
        buildScreenKeyboardPanel(keyboardPanel);
        buildScreenMousePanel(mousePanel);
        screenRunning = true; image.setOnImageClickListener((normalizedX, normalizedY) -> {
            int x = screenX + (int)(normalizedX * screenWidth), y = screenY + (int)(normalizedY * screenHeight);
            postSimple("/api/mouse", json("action", "click", "x", x, "y", y, "button", "left"), () -> { }); });
        netPool.execute(() -> { int monitor = screenMonitor; try { JSONObject displays = new JSONObject(httpGet("/api/screens")); JSONArray rows = displays.optJSONArray("screens");
            if (rows != null && rows.length() > 0) { int left = rows.getJSONObject(0).getInt("x"), top = rows.getJSONObject(0).getInt("y"), right = left, bottom = top;
                for (int i = 0; i < rows.length(); i++) { JSONObject item = rows.getJSONObject(i); left = Math.min(left, item.getInt("x")); top = Math.min(top, item.getInt("y")); right = Math.max(right, item.getInt("x") + item.getInt("width")); bottom = Math.max(bottom, item.getInt("y") + item.getInt("height")); }
                screenX = left; screenY = top; screenWidth = right - left; screenHeight = bottom - top; }
        } catch (Exception ignored) { }
        ui.post(() -> image.setDesktopSize(screenWidth, screenHeight));
        final int[] region = {0, 0, screenWidth, screenHeight};
        final AtomicBoolean frameQueued = new AtomicBoolean(false);
        ScreenUdp.Listener udpListener = jpeg -> {
            Bitmap bitmap = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length);
            if (bitmap == null || !frameQueued.compareAndSet(false, true)) return;
            int left, top, width, height;
            synchronized (region) { left = region[0]; top = region[1]; width = region[2]; height = region[3]; }
            ui.post(() -> { frameQueued.set(false); if (!screenRunning || currentPage != 10) return;
                image.setFrameRegion(left, top, width, height); image.setImageBitmap(bitmap); });
        };
        ScreenUdp udp = null;
        String udpHost = null;
        long nextHttp = System.nanoTime();
        try {
            while (screenRunning && currentPage == 10) {
                try {
                    String host = new URL(serverBase).getHost();
                    if (!host.equals(udpHost)) {
                        // LAN-only: never push a token to a tunnel/public endpoint over UDP.
                        if (udp != null) { udp.stop(); udp = null; }
                        udpHost = host;
                        if (isLanHost(host)) {
                            try {
                                udp = new ScreenUdp(host, ScreenUdp.DEFAULT_PORT, serverToken,
                                        screenParams(monitor, screenQuality, screenDelay, Math.min(1920, screenWidth), null), udpListener);
                                udp.start();
                            } catch (Exception ignored) { udp = null; }
                        }
                    }
                } catch (Exception ignored) { }
                boolean highResolution = screenZoom > 1.05f;
                int captureWidth;
                int frameLeft = 0, frameTop = 0, frameWidth = screenWidth, frameHeight = screenHeight;
                int[] crop = null;
                if (highResolution) {
                    float[] bounds = image.getVisibleImageBounds(); int cropX = screenX + (int)(bounds[0] * screenWidth), cropY = screenY + (int)(bounds[1] * screenHeight);
                    int cropWidth = Math.max(1, (int)Math.ceil((bounds[2] - bounds[0]) * screenWidth)), cropHeight = Math.max(1, (int)Math.ceil((bounds[3] - bounds[1]) * screenHeight));
                    frameLeft = cropX - screenX; frameTop = cropY - screenY; frameWidth = cropWidth; frameHeight = cropHeight;
                    captureWidth = cropWidth;
                    crop = new int[]{cropX, cropY, cropWidth, cropHeight};
                } else captureWidth = Math.min(1920, screenWidth);
                synchronized (region) { region[0] = frameLeft; region[1] = frameTop; region[2] = frameWidth; region[3] = frameHeight; }
                if (udp != null) udp.update(screenParams(monitor, screenQuality, screenDelay, captureWidth, crop));
                long period = Math.max(1, screenDelay) * 1_000_000L;
                boolean udpLive = udp != null && udp.lastFrameAge() < 1000;
                long nowNanos = System.nanoTime();
                if (udpLive) nextHttp = Math.max(nextHttp, nowNanos + period);
                if (!udpLive && nowNanos >= nextHttp) {
                    try {
                        byte[] bytes = httpGetBytes("/api/screen.jpg?monitor=" + monitor + "&w=" + captureWidth + "&quality=" + screenQuality
                                + (crop == null ? "" : "&x=" + crop[0] + "&y=" + crop[1] + "&crop_w=" + crop[2] + "&crop_h=" + crop[3]));
                        // UDP may have delivered a newer frame while HTTP was in flight.
                        if (udp == null || udp.lastFrameAge() >= 1000) {
                            Bitmap frame = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                            if (frame != null && frameQueued.compareAndSet(false, true)) {
                                final int left = frameLeft, top = frameTop, width = frameWidth, height = frameHeight;
                                ui.post(() -> { frameQueued.set(false); if (!screenRunning || currentPage != 10) return;
                                    image.setFrameRegion(left, top, width, height); image.setImageBitmap(frame); });
                            }
                        }
                    } catch (Exception e) { try { Thread.sleep(1500); } catch (InterruptedException ignored) { break; } nextHttp = System.nanoTime(); continue; }
                    nextHttp += period;
                    nowNanos = System.nanoTime();
                    if (nextHttp < nowNanos) nextHttp = nowNanos;
                }
                if (udpLive) Thread.sleep(50);
                else {
                    long waitNanos = nextHttp - System.nanoTime();
                    if (waitNanos > 100_000_000L) waitNanos = 100_000_000L;
                    if (waitNanos > 1_000_000L) Thread.sleep(waitNanos / 1_000_000L, (int)(waitNanos % 1_000_000L));
                    else Thread.sleep(1);
                }
            }
        } catch (InterruptedException ignored) { }
        finally { if (udp != null) udp.stop(); }
        });
    }
    private static int screenFps(int delay) { if (delay <= 17) return 60; if (delay <= 33) return 30; if (delay <= 67) return 15; return Math.max(1, Math.min(60, 1000 / Math.max(1, delay))); }
    private static JSONObject screenParams(int monitor, int quality, int delay, int width, int[] crop) {
        JSONObject params = new JSONObject();
        try {
            params.put("monitor", monitor); params.put("quality", quality); params.put("fps", screenFps(delay)); params.put("width", width);
            if (crop != null) { params.put("crop_x", crop[0]); params.put("crop_y", crop[1]); params.put("crop_w", crop[2]); params.put("crop_h", crop[3]); }
        } catch (JSONException ignored) { }
        return params;
    }
    private boolean isLanHost(String host) {
        if (host == null || host.isEmpty()) return false;
        try {
            for (java.net.InetAddress address : java.net.InetAddress.getAllByName(host))
                if (address.isLoopbackAddress() || address.isSiteLocalAddress() || address.isLinkLocalAddress()) return true;
        } catch (Exception ignored) { }
        return false;
    }
    private Button screenTabButton(String label) { Button b = button(label, null); b.setMinHeight(dp(48)); styleScreenTab(b, false); return b; }
    private LinearLayout.LayoutParams screenButtonParams() { LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(48), 1); lp.setMargins(dp(2), dp(2), dp(2), dp(2)); return lp; }
    private void styleScreenTab(Button b, boolean active) { b.setTextColor(active ? Color.WHITE : BLUE); b.setBackground(active ? round(BLUE, 12) : roundStroke(CARD, 12, LINE)); }
    private void buildScreenKeyboardPanel(LinearLayout panel) {
        panel.addView(tv("模拟键盘（107 键 · 分页大按键）", 14, INK));
        screenModStatus = tv("", 12, MUTED); panel.addView(screenModStatus); updateScreenModStatus();
        panel.addView(buildScreenKeyboard());
        panel.addView(tv("每页按键 ≥ 48dp。点 Ctrl / Shift / Alt / Win 会锁存修饰键（高亮），再点取消；锁存后按其它键会作为组合键发送。", 12, MUTED));
        EditText keys = input("键盘文本", ""); panel.addView(keys);
        panel.addView(button("发送键盘输入", v -> postSimple("/api/keyboard", json("action", "type", "text", keys.getText().toString()), () -> keys.setText(""))));
    }
    private LinearLayout buildScreenKeyboard() {
        screenKbTabs.clear(); screenKbPages.clear(); LinearLayout root = vertical();
        LinearLayout tabs = new LinearLayout(this); tabs.setGravity(Gravity.CENTER_VERTICAL);
        for (int i = 0; i < SCREEN_KEYBOARD_TABS.length; i++) { final int index = i; Button tab = screenTabButton(SCREEN_KEYBOARD_TABS[i]); tab.setContentDescription(SCREEN_KEYBOARD_TABS[i] + "键盘页"); tab.setOnClickListener(v -> showScreenKeyboardPage(index)); tabs.addView(tab, screenButtonParams()); screenKbTabs.add(tab); }
        root.addView(tabs);
        for (String[][] rows : SCREEN_KEYBOARD_PAGES) {
            LinearLayout page = vertical(); page.setVisibility(View.GONE);
            for (String[] row : rows) {
                LinearLayout line = new LinearLayout(this);
                for (String spec : row) {
                    int split = spec.lastIndexOf(' '); String label = split < 0 ? spec : spec.substring(0, split); float weight = split < 0 ? 1f : Float.parseFloat(spec.substring(split + 1));
                    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, dp(50), weight); lp.setMargins(dp(1), dp(1), dp(1), dp(1));
                    line.addView(buildScreenKey(label), lp);
                }
                page.addView(line);
            }
            root.addView(page); screenKbPages.add(page);
        }
        showScreenKeyboardPage(0); return root;
    }
    private void showScreenKeyboardPage(int index) {
        for (int i = 0; i < screenKbPages.size(); i++) { screenKbPages.get(i).setVisibility(i == index ? View.VISIBLE : View.GONE); styleScreenTab(screenKbTabs.get(i), i == index); }
    }
    private void buildScreenMousePanel(LinearLayout panel) {
        panel.addView(tv("模拟鼠标（触摸板）", 14, INK));
        panel.addView(tv("单指滑动：移动指针　·　单指轻点：左键\n双指轻点：右键　·　双指上下滑：滚轮（上滑向上，下滑向下）\n灵敏度 1.6×；画面上的轻点仍是坐标点击。", 12, MUTED));
        TextView pad = tv("触摸板\n单指滑动移动指针\n单指轻点左键 · 双指轻点右键 · 双指上下滑滚轮", 13, MUTED);
        pad.setGravity(Gravity.CENTER); pad.setBackground(roundStroke(CARD, 14, LINE)); pad.setLayoutParams(new LinearLayout.LayoutParams(-1, dp(300))); pad.setContentDescription("模拟鼠标触摸板");
        pad.setOnTouchListener(new ScreenTouchpad()); panel.addView(pad);
    }
    private TextView buildScreenKey(String label) {
        final TextView key = new TextView(this); key.setText(label); key.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, label.length() == 1 ? 16f : label.length() <= 2 ? 14f : label.length() <= 4 ? 12f : 11f);
        key.setTextColor(INK); key.setGravity(Gravity.CENTER); key.setSingleLine(true); key.setIncludeFontPadding(false); key.setPadding(0, 0, 0, 0);
        key.setBackground(roundStroke(CARD, 6, LINE)); key.setContentDescription(label);
        if ("Ctrl".equals(label) || "Shift".equals(label) || "Alt".equals(label) || "Win".equals(label)) {
            List<TextView> buttons = screenModButtons.get(label); if (buttons == null) { buttons = new ArrayList<>(); screenModButtons.put(label, buttons); }
            buttons.add(key); key.setOnClickListener(v -> toggleScreenModifier(label));
        } else key.setOnClickListener(v -> sendScreenKey(label));
        return key;
    }
    private void toggleScreenModifier(String modifier) {
        if (!screenMods.remove(modifier)) screenMods.add(modifier);
        boolean on = screenMods.contains(modifier); List<TextView> buttons = screenModButtons.get(modifier);
        if (buttons != null) for (TextView key : buttons) applyScreenModifierStyle(key, on);
        updateScreenModStatus();
    }
    private void applyScreenModifierStyle(TextView key, boolean on) { key.setTextColor(on ? Color.WHITE : INK); key.setBackground(on ? round(BLUE, 6) : roundStroke(CARD, 6, LINE)); }
    private void clearScreenModifiers() { screenMods.clear(); for (List<TextView> buttons : screenModButtons.values()) for (TextView key : buttons) applyScreenModifierStyle(key, false); updateScreenModStatus(); }
    private void updateScreenModStatus() {
        if (screenModStatus == null) return;
        if (screenMods.isEmpty()) screenModStatus.setText("组合键：无（点 Ctrl / Shift / Alt / Win 锁存修饰键）");
        else screenModStatus.setText("组合键：已锁存 " + TextUtils.join(" + ", screenMods) + "（再点修饰键取消）");
    }
    private String screenKeyToken(String label) {
        switch (label) {
            case "Esc": return "ESC"; case "Tab": return "TAB"; case "Backspace": return "BACKSPACE"; case "Enter": return "ENTER";
            case "Caps": return "CAPSLOCK"; case "Del": return "DELETE"; case "Ins": return "INSERT"; case "Home": return "HOME"; case "End": return "END";
            case "PgUp": return "PAGEUP"; case "PgDn": return "PAGEDOWN"; case "PrtSc": return "PRINTSCREEN"; case "ScrLk": return "SCROLLLOCK"; case "Pause": return "PAUSE";
            case "Menu": return "MENU"; case "NumLk": return "NUMLOCK"; case "↑": return "UP"; case "↓": return "DOWN"; case "←": return "LEFT"; case "→": return "RIGHT";
            case "Mute": return "VOLUMEMUTE"; case "Vol-": return "VOLUMEDOWN"; case "Vol+": return "VOLUMEUP";
            default:
                if (label.length() >= 2 && label.charAt(0) == 'F') { try { int number = Integer.parseInt(label.substring(1)); if (number >= 1 && number <= 12) return label; } catch (NumberFormatException ignored) { } }
                return null;
        }
    }
    private void sendScreenKey(String label) {
        String token = screenKeyToken(label);
        if (screenMods.isEmpty()) {
            if (token != null && SCREEN_KEY_ACTION_NAMES.contains(token)) postSimple("/api/keyboard", json("action", "key", "text", token), () -> { });
            else if (token != null) postSimple("/api/keyboard", json("action", "shortcut", "keys", new JSONArray().put(token)), () -> { });
            else postSimple("/api/keyboard", json("action", "type", "text", "Space".equals(label) ? " " : label.toLowerCase(Locale.ROOT)), () -> { });
            return;
        }
        JSONArray combo = new JSONArray(); for (String modifier : screenMods) combo.put(modifier);
        combo.put(token != null ? token : ("Space".equals(label) ? " " : label));
        postSimple("/api/keyboard", json("action", "shortcut", "keys", combo), () -> { });
    }
    private void queueScreenMouseMove(int dx, int dy) {
        boolean start = false;
        synchronized (screenMouseLock) { screenMouseDx += dx; screenMouseDy += dy; if (!screenMousePumping) { screenMousePumping = true; start = true; } }
        if (start) screenMousePool.execute(this::pumpScreenMouseMoves);
    }
    private void pumpScreenMouseMoves() {
        while (true) {
            int dx, dy;
            synchronized (screenMouseLock) {
                if ((screenMouseDx == 0 && screenMouseDy == 0) || currentPage != 10) { screenMouseDx = 0; screenMouseDy = 0; screenMousePumping = false; return; }
                dx = screenMouseDx; dy = screenMouseDy; screenMouseDx = 0; screenMouseDy = 0;
            }
            try { httpPostTimeout("/api/mouse", json("action", "move", "dx", dx, "dy", dy), 4000); } catch (Exception ignored) { }
            try { Thread.sleep(16); } catch (InterruptedException e) { Thread.currentThread().interrupt(); synchronized (screenMouseLock) { screenMousePumping = false; } return; }
        }
    }
    // 触摸板手势：单指滑动 = 相对移动；单指轻点 = 左键；双指轻点 = 右键；双指上下滑 = 滚轮（每 30dp 一格，一格 120）。
    private final class ScreenTouchpad implements View.OnTouchListener {
        private final int slop = Math.max(dp(8), ViewConfiguration.get(MainActivity.this).getScaledTouchSlop());
        private boolean multi, moved, wheeling;
        private float downX, downY, lastX, lastY, resX, resY;
        private float twoLastX, twoLastY, twoTravelX, twoTravelY, wheelAccum;

        @Override public boolean onTouch(View v, MotionEvent ev) {
            switch (ev.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    multi = false; moved = false; wheeling = false;
                    downX = lastX = ev.getX(); downY = lastY = ev.getY(); resX = 0f; resY = 0f;
                    twoLastX = downX; twoLastY = downY; twoTravelX = 0f; twoTravelY = 0f; wheelAccum = 0f;
                    v.getParent().requestDisallowInterceptTouchEvent(true);
                    return true;
                case MotionEvent.ACTION_POINTER_DOWN:
                    if (!multi) { multi = true; wheeling = false; twoTravelX = 0f; twoTravelY = 0f; wheelAccum = 0f; }
                    twoLastX = average(ev, true); twoLastY = average(ev, false);
                    return true;
                case MotionEvent.ACTION_MOVE:
                    if (multi) {
                        if (ev.getPointerCount() < 2) return true;
                        float ax = average(ev, true), ay = average(ev, false);
                        float dx = ax - twoLastX, dy = ay - twoLastY; twoLastX = ax; twoLastY = ay;
                        twoTravelX += dx; twoTravelY += dy;
                        if (!moved && Math.hypot(twoTravelX, twoTravelY) > slop) moved = true;
                        if (!wheeling && Math.abs(twoTravelY) > slop && Math.abs(twoTravelY) > Math.abs(twoTravelX)) wheeling = true;
                        if (wheeling) {
                            wheelAccum -= dy; // 手指向上滑 → 滚轮向上（Windows 正数）
                            int step = dp(SCREEN_WHEEL_STEP_DP), notches = 0;
                            while (wheelAccum >= step) { wheelAccum -= step; notches++; }
                            while (wheelAccum <= -step) { wheelAccum += step; notches--; }
                            if (notches != 0) postSimple("/api/mouse", json("action", "wheel", "dy", notches * SCREEN_WHEEL_DELTA), () -> { });
                        }
                        return true;
                    }
                    float x = ev.getX(), y = ev.getY();
                    if (!moved && Math.hypot(x - downX, y - downY) > slop) moved = true;
                    float fx = (x - lastX) * SCREEN_MOUSE_SENSITIVITY + resX, fy = (y - lastY) * SCREEN_MOUSE_SENSITIVITY + resY;
                    int mdx = Math.round(fx), mdy = Math.round(fy); resX = fx - mdx; resY = fy - mdy;
                    lastX = x; lastY = y;
                    if (mdx != 0 || mdy != 0) queueScreenMouseMove(mdx, mdy);
                    return true;
                case MotionEvent.ACTION_POINTER_UP:
                    return true;
                case MotionEvent.ACTION_UP:
                    v.getParent().requestDisallowInterceptTouchEvent(false);
                    if (multi) { if (!moved) postSimple("/api/mouse", json("action", "click", "button", "right"), () -> { }); }
                    else if (!moved) postSimple("/api/mouse", json("action", "click", "button", "left"), () -> { });
                    return true;
                case MotionEvent.ACTION_CANCEL:
                    v.getParent().requestDisallowInterceptTouchEvent(false);
                    return true;
                default:
                    return true;
            }
        }
        private float average(MotionEvent ev, boolean xAxis) {
            float sum = 0f; int count = ev.getPointerCount();
            for (int i = 0; i < count; i++) sum += xAxis ? ev.getX(i) : ev.getY(i);
            return count == 0 ? 0f : sum / count;
        }
    }
    private void openTerminal() {
        // Ask the bridge which shells this host can actually launch (cmd and
        // powershell always; wsl/bash only when installed).
        async(() -> new JSONObject(httpGet("/api/terminal/shells")), result -> {
            List<String> shells = new ArrayList<>();
            JSONArray rows = result.optJSONArray("shells");
            if (rows != null) for (int i = 0; i < rows.length(); i++) { String shell = rows.optString(i); if (!shell.isEmpty() && !shells.contains(shell)) shells.add(shell); }
            if (shells.isEmpty()) shells.addAll(Arrays.asList("cmd", "powershell"));
            if (!shells.contains(terminalShell)) terminalShell = shells.get(0);
            showTerminalPage(shells);
        }, error -> showTerminalPage(new ArrayList<>(Arrays.asList("cmd", "powershell"))));
    }
    private void showTerminalPage(List<String> shells) {
        pushNav(); currentPage = 11; LinearLayout page = pageBody(page("终端")); TextView output = tv("", 12, INK); output.setTypeface(android.graphics.Typeface.MONOSPACE); output.setTextIsSelectable(true); page.addView(output);
        TextView picker = tv("shell：" + terminalShell + " ▾", 15, BLUE); picker.setPadding(dp(8), dp(10), dp(8), dp(10)); picker.setContentDescription("选择 shell");
        picker.setOnClickListener(v -> choices("选择 shell", shells.toArray(new String[0]), which -> {
            terminalShell = shells.get(which); prefs.edit().putString("terminalShell", terminalShell).apply();
            picker.setText("shell：" + terminalShell + " ▾");
        }));
        page.addView(picker);
        page.addView(tv("选好 shell 后点「打开终端」。ConPTY 提供真正的交互式终端，可直接运行 python。", 12, MUTED));
        EditText command = input("输入命令", ""); page.addView(command);
        page.addView(button("打开终端", v -> {
            final int token = ++terminalPollToken;
            postSimple("/api/shell/open", json("shell", terminalShell), () -> {
                if (token != terminalPollToken) return;
                terminalOpen = true; terminalPos = 0; output.setText(""); pollTerminal(output, token);
            });
        }));
        page.addView(button("发送", v -> { postSimple("/api/shell/write", json("data", command.getText().toString() + "\r\n", "echo", false), () -> command.setText("")); }));
        page.addView(button("关闭终端", v -> { terminalOpen = false; terminalPollToken++; postSimple("/api/shell/close", new JSONObject(), () -> toast("终端已关闭")); }));
    }
    private void pollTerminal(TextView output, int token) {
        if (!terminalOpen || currentPage != 11 || token != terminalPollToken) return;
        async(() -> new JSONObject(httpGet("/api/shell/read?since=" + terminalPos)), result -> {
            if (token != terminalPollToken) return;
            output.append(Ansi.render(result.optString("data"), INK)); terminalPos = result.optInt("pos", terminalPos); ui.postDelayed(() -> pollTerminal(output, token), 700);
        });
    }

    private void openFun() {
        pushNav(); currentPage = 12; showFun();
    }
    // Fun apps are user-defined: SharedPreferences JSON [{"name","package"}], default empty.
    private JSONArray funApps() {
        try { return new JSONArray(prefs.getString("funApps", "[]")); } catch (Exception e) { return new JSONArray(); }
    }
    private void saveFunApps(JSONArray apps) { prefs.edit().putString("funApps", apps.toString()).apply(); }
    private void launchFunApp(String pkg) {
        Intent launch = getPackageManager().getLaunchIntentForPackage(pkg);
        if (launch != null) startActivity(launch); else toast("应用未安装");
    }
    private void showFun() {
        LinearLayout page = pageBody(page("娱乐"));
        JSONArray apps = funApps();
        if (apps.length() == 0) page.addView(tv("还没有自定义应用。点「＋ 添加」从已安装应用中选择，或手动填写名称和包名。", 13, MUTED));
        for (int i = 0; i < apps.length(); i++) {
            JSONObject app = apps.optJSONObject(i); if (app == null) continue;
            String name = app.optString("name", ""), pkg = app.optString("package", "");
            final int index = i;
            LinearLayout line = new LinearLayout(this); line.setGravity(Gravity.CENTER_VERTICAL);
            TextView label = row(name.isEmpty() ? pkg : name, v -> launchFunApp(pkg));
            label.setLayoutParams(new LinearLayout.LayoutParams(0, -2, 1));
            label.setOnLongClickListener(v -> { funAppMenu(index, pkg); return true; });
            line.addView(label); line.addView(button("编辑", v -> funAppMenu(index, pkg)));
            page.addView(line);
        }
        page.addView(button("＋ 添加", v -> editFunApp(-1)));
        page.addView(tv("点条目直接启动；长按条目或点「编辑」可修改、删除。", 12, MUTED));
        page.addView(row("插件管理", v -> openPlugins()));
    }
    private void funAppMenu(int index, String pkg) {
        JSONArray apps = funApps();
        JSONObject app = index >= 0 && index < apps.length() ? apps.optJSONObject(index) : null;
        String name = app == null ? pkg : app.optString("name", pkg);
        choices(name, new String[]{"启动", "编辑", "删除"}, which -> {
            if (which == 0) launchFunApp(pkg);
            else if (which == 1) editFunApp(index);
            else confirm("删除应用", "从娱乐列表移除「" + name + "」？", () -> {
                JSONArray current = funApps();
                if (index >= 0 && index < current.length()) { current.remove(index); saveFunApps(current); }
                showFun();
            });
        });
    }
    private void editFunApp(int index) {
        JSONArray apps = funApps();
        JSONObject existing = index >= 0 && index < apps.length() ? apps.optJSONObject(index) : null;
        LinearLayout box = vertical();
        EditText name = input("应用名称", existing == null ? "" : existing.optString("name", ""));
        EditText pkg = input("包名，例如 com.tencent.mm", existing == null ? "" : existing.optString("package", ""));
        name.setSaveEnabled(false); pkg.setSaveEnabled(false);
        box.addView(button("从已安装应用选择", v -> chooseInstalledFunApp(name, pkg)));
        box.addView(tv("名称", 12, MUTED)); box.addView(name);
        box.addView(tv("包名", 12, MUTED)); box.addView(pkg);
        AlertDialog dialog = new AlertDialog.Builder(this).setTitle(existing == null ? "添加娱乐应用" : "编辑娱乐应用").setView(box)
            .setNegativeButton("取消", null).setPositiveButton("保存", null).create();
        dialog.setOnShowListener(d -> dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            String appName = name.getText().toString().trim(), packageName = pkg.getText().toString().trim();
            if (appName.isEmpty() || packageName.isEmpty()) { toast("请填写名称和包名"); return; }
            JSONArray current = funApps();
            try {
                if (existing == null) {
                    for (int i = 0; i < current.length(); i++) {
                        JSONObject item = current.optJSONObject(i);
                        if (item != null && packageName.equals(item.optString("package"))) { toast("该应用已在列表中"); return; }
                    }
                    current.put(json("name", appName, "package", packageName));
                } else if (index >= 0 && index < current.length()) {
                    JSONObject entry = current.optJSONObject(index); if (entry == null) return;
                    entry.put("name", appName); entry.put("package", packageName);
                }
            } catch (JSONException e) { toast("保存失败：" + e.getMessage()); return; }
            saveFunApps(current); dialog.dismiss(); showFun();
        }));
        dialog.show();
    }
    private void chooseInstalledFunApp(EditText name, EditText pkg) {
        Intent intent = new Intent(Intent.ACTION_MAIN); intent.addCategory(Intent.CATEGORY_LAUNCHER);
        List<ResolveInfo> activities = getPackageManager().queryIntentActivities(intent, 0);
        Map<String, String> unique = new LinkedHashMap<>();
        for (ResolveInfo info : activities) {
            if (info.activityInfo == null) continue;
            String packageName = info.activityInfo.packageName;
            if (packageName == null || packageName.isEmpty() || unique.containsKey(packageName)) continue;
            CharSequence label = info.loadLabel(getPackageManager());
            unique.put(packageName, label == null || label.toString().trim().isEmpty() ? packageName : label.toString().trim());
        }
        ArrayList<String> sorted = new ArrayList<>(unique.keySet());
        Collections.sort(sorted, (a, b) -> unique.get(a).compareToIgnoreCase(unique.get(b)));
        ArrayList<String> labels = new ArrayList<>(), packages = new ArrayList<>(), names = new ArrayList<>();
        for (String packageName : sorted) {
            names.add(unique.get(packageName)); packages.add(packageName);
            labels.add(unique.get(packageName) + " · " + packageName);
        }
        if (labels.isEmpty()) { toast("没有找到可启动的应用"); return; }
        new AlertDialog.Builder(this).setTitle("选择已安装应用").setItems(labels.toArray(new String[0]), (d, which) -> {
            name.setText(names.get(which)); pkg.setText(packages.get(which));
        }).setNegativeButton("取消", null).show();
    }
    private void openPlugins() {
        async(() -> new JSONObject(httpGet("/api/dsh/plugins")), result -> { pushNav(); currentPage = 13; LinearLayout page = pageBody(page("插件")); JSONArray rows = result.optJSONArray("plugins");
            if (rows == null) { page.addView(tv(result.toString(), 13, INK)); return; }
            for (int i = 0; i < rows.length(); i++) { JSONObject plugin = rows.optJSONObject(i); String name = plugin.optString("name"); page.addView(row(name + (plugin.optBoolean("enabled") ? "（已启用）" : ""), v -> postSimple("/api/dsh/plugin", json("name", name, "on", !plugin.optBoolean("enabled")), this::openPlugins))); }
        });
    }
    private void openDeepSeek() { try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse("https://chat.deepseek.com/"))); } catch (Exception e) { toast("无法打开浏览器"); } }

    private void toggleRecording() {
        if (recording) { recording = false; toast("正在识别…"); return; }
        if (Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 21); return; }
        try {
            int rate = 16000, min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            recorder = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, 4096)); pcm = new ByteArrayOutputStream(); recorder.startRecording(); recording = true; toast("录音中，再次点击语音按钮停止");
            new Thread(() -> { byte[] buffer = new byte[4096]; while (recording) { int n = recorder.read(buffer, 0, buffer.length); if (n > 0) pcm.write(buffer, 0, n); }
                recorder.stop(); recorder.release(); recorder = null; byte[] wav = wav(pcm.toByteArray(), rate); try {
                    String result = httpPostBytes("/api/stt", wav, "audio/wav"); String text = new JSONObject(result).optString("text"); ui.post(() -> { chatInput.append(text); toast("语音识别完成"); });
                } catch (Exception e) { ui.post(() -> toast("语音识别失败：" + errorText(e))); }
            }, "dsh-recorder").start();
        } catch (Exception e) { recording = false; toast("无法录音：" + e.getMessage()); }
    }
    void toggleContinuousRecording() {
        if (recording) { recording = false; toast("正在完成连续识别…"); return; }
        if (Build.VERSION.SDK_INT >= 23 && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) { requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 22); return; }
        try {
            int rate = 16000, min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            recorder = new AudioRecord(MediaRecorder.AudioSource.MIC, rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, Math.max(min, 8192));
            voiceSessionId = java.util.UUID.randomUUID().toString().replace("-", "").substring(0, 12);
            recorder.startRecording(); recording = true; toast("连续语音识别中，再次点击停止");
            new Thread(() -> {
                byte[] buffer = new byte[8192]; ByteArrayOutputStream chunk = new ByteArrayOutputStream();
                while (recording) {
                    int n = recorder.read(buffer, 0, buffer.length);
                    if (n > 0) chunk.write(buffer, 0, n);
                    if (chunk.size() >= 64000) { sendVoiceChunk(wav(chunk.toByteArray(), rate), false); chunk.reset(); }
                }
                if (chunk.size() > 0) sendVoiceChunk(wav(chunk.toByteArray(), rate), false);
                try { recorder.stop(); } catch (Exception ignored) { }
                recorder.release(); recorder = null;
                try { sendVoiceChunk(new byte[0], true); } catch (Exception ignored) { }
            }, "dsh-continuous-voice").start();
        } catch (Exception e) { recording = false; toast("无法连续录音：" + e.getMessage()); }
    }
    private void sendVoiceChunk(byte[] audio, boolean last) {
        try {
            String encoded = Base64.encodeToString(audio, Base64.NO_WRAP);
            JSONObject result = new JSONObject(httpPostTimeout("/api/stt/chunk", json("id", voiceSessionId, "data", encoded, "final", last), 60000));
            String delta = result.optString("delta"); if (!delta.isEmpty()) ui.post(() -> { if (chatInput != null) chatInput.append(delta); });
        } catch (Exception e) { ui.post(() -> toast("连续识别失败：" + errorText(e))); }
    }
    private byte[] wav(byte[] pcmData, int rate) {
        ByteArrayOutputStream out = new ByteArrayOutputStream(); writeAscii(out, "RIFF"); littleInt(out, 36 + pcmData.length); writeAscii(out, "WAVEfmt "); littleInt(out, 16); littleShort(out, 1); littleShort(out, 1);
        littleInt(out, rate); littleInt(out, rate * 2); littleShort(out, 2); littleShort(out, 16); writeAscii(out, "data"); littleInt(out, pcmData.length); out.write(pcmData, 0, pcmData.length); return out.toByteArray();
    }
    private void writeAscii(ByteArrayOutputStream out, String text) { byte[] bytes = text.getBytes(StandardCharsets.US_ASCII); out.write(bytes, 0, bytes.length); }
    private void littleInt(ByteArrayOutputStream out, int value) { out.write(value & 255); out.write(value >> 8 & 255); out.write(value >> 16 & 255); out.write(value >> 24 & 255); }
    private void littleShort(ByteArrayOutputStream out, int value) { out.write(value & 255); out.write(value >> 8 & 255); }
    private String httpPostBytes(String path, byte[] bytes, String type) throws IOException {
        HttpURLConnection c = (HttpURLConnection)new URL(serverBase + path).openConnection(); c.setRequestMethod("POST"); c.setDoOutput(true); c.setConnectTimeout(6000); c.setReadTimeout(60000);
        c.setRequestProperty("X-Bridge-Token", serverToken); c.setRequestProperty("Content-Type", type); c.setFixedLengthStreamingMode(bytes.length);
        String otp = Totp.now(prefs.getString("totpSecret", "")); if (!otp.isEmpty()) c.setRequestProperty("X-Bridge-OTP", otp);
        try (OutputStream out = c.getOutputStream()) { out.write(bytes); }
        int status = c.getResponseCode(); byte[] result = readAll(status >= 400 ? c.getErrorStream() : c.getInputStream()); if (status >= 400) throw new IOException(new String(result, StandardCharsets.UTF_8)); return new String(result, StandardCharsets.UTF_8);
    }
    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) { super.onRequestPermissionsResult(request, permissions, results); if (request == 21 && results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) toggleRecording(); if (request == 22 && results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) toggleContinuousRecording(); }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data); if (result != RESULT_OK) return;
        if (request == REQ_QR || request == REQ_CAMERA) { if (request == REQ_QR) decodeQr(cameraUri); else saveAvatar(cameraUri); return; }
        if (request == 16) { if (data != null && data.getData() != null) FeatureCenter.upload(data.getData()); return; }
        if (data == null || data.getData() == null) return; Uri uri = data.getData();
        if (request == REQ_AVATAR) saveAvatar(uri); else if (request == REQ_IMAGE) netPool.execute(() -> { try { addImage(uri); } catch (Exception e) { ui.post(() -> toast(e.getMessage())); } });
        else if (request == REQ_FILE) netPool.execute(() -> { try { addFile(uri); } catch (Exception e) { ui.post(() -> toast(e.getMessage())); } });
    }
    private void addImage(Uri uri) throws Exception {
        if (pendingImages.length() >= 9) throw new IOException("最多添加 9 张图片"); Bitmap bitmap = decodeSampled(uri, 2560);
        float ratio = Math.min(1, 1280f / Math.max(bitmap.getWidth(), bitmap.getHeight())); if (ratio < 1) bitmap = Bitmap.createScaledBitmap(bitmap, Math.round(bitmap.getWidth() * ratio), Math.round(bitmap.getHeight() * ratio), true);
        ByteArrayOutputStream out = new ByteArrayOutputStream(); bitmap.compress(Bitmap.CompressFormat.JPEG, 85, out); pendingImages.put(Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)); int count = pendingImages.length();
        ui.post(() -> { renderPendingAttachments(); toast("图片已添加（" + count + "/9）"); });
    }
    private void addFile(Uri uri) throws Exception {
        long declared = -1; try (android.database.Cursor cursor = getContentResolver().query(uri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) { int index = cursor.getColumnIndex(android.provider.OpenableColumns.SIZE); if (index >= 0 && !cursor.isNull(index)) declared = cursor.getLong(index); }
        }
        if (declared > 12 * 1024 * 1024) throw new IOException("文件不能超过 12MB");
        byte[] bytes = readAll(getContentResolver().openInputStream(uri)); if (bytes.length > 12 * 1024 * 1024) throw new IOException("文件不能超过 12MB"); String name = queryName(uri);
        pendingFiles.put(json("name", name, "data", Base64.encodeToString(bytes, Base64.NO_WRAP))); ui.post(() -> { renderPendingAttachments(); toast("文件已添加：" + name); });
    }
    private String queryName(Uri uri) {
        try (android.database.Cursor cursor = getContentResolver().query(uri, null, null, null, null)) { if (cursor != null && cursor.moveToFirst()) { int index = cursor.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME); if (index >= 0) return cursor.getString(index); } }
        return uri.getLastPathSegment() == null ? "upload.bin" : uri.getLastPathSegment();
    }
    private void saveAvatar(Uri uri) {
        try { Bitmap bitmap = decodeSampled(uri, 1024); ByteArrayOutputStream out = new ByteArrayOutputStream(); bitmap.compress(Bitmap.CompressFormat.JPEG, 75, out);
            prefs.edit().putString("avatar", Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)).apply(); toast("头像已保存");
        } catch (Exception e) { toast("头像保存失败"); }
    }

    private void checkUpdate(boolean manual) {
        async(() -> new JSONObject(httpGet("/api/apk/info")), info -> {
            int local = localVersionCode(), remote = info.optInt("versionCode"); String key = "skip_" + remote;
            if (remote > local && !prefs.getBoolean(key, false)) new AlertDialog.Builder(this).setTitle("发现新版本 " + info.optString("versionName"))
                .setMessage("大小：" + info.optLong("size") / 1024 + " KB\n下载后将校验 SHA-256 并安装。").setNegativeButton("跳过此版本", (d, w) -> prefs.edit().putBoolean(key, true).apply())
                .setNeutralButton("稍后", null).setPositiveButton("下载安装", (d, w) -> downloadUpdate(info)).show();
            else if (manual) toast(remote > local ? "已跳过此版本" : "已是最新版本");
        });
    }
    private int localVersionCode() { try { PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0); return Build.VERSION.SDK_INT >= 28 ? (int)info.getLongVersionCode() : info.versionCode; } catch (Exception e) { return 0; } }
    private String appVersionLabel() { try { PackageInfo info = getPackageManager().getPackageInfo(getPackageName(), 0); return info.versionName + " (" + localVersionCode() + ")"; } catch (Exception e) { return "未知"; } }
    private String connectionStateLabel() { int color = connDot.getCurrentTextColor(); return color == 0xff27a56f ? "已连接" : color == 0xffd05050 ? "未连接" : "检测中"; }
    private static String pathDisplayName(String path) { if (path == null) return ""; String trimmed = path; while (trimmed.length() > 1 && (trimmed.endsWith("/") || trimmed.endsWith("\\"))) trimmed = trimmed.substring(0, trimmed.length() - 1); int cut = Math.max(trimmed.lastIndexOf('/'), trimmed.lastIndexOf('\\')); return cut >= 0 && cut + 1 < trimmed.length() ? trimmed.substring(cut + 1) : trimmed; }
    private void ensureInstallPermission(Runnable ready) {
        if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            new AlertDialog.Builder(this).setTitle("需要安装权限").setMessage("请允许 DSH Remote 安装未知应用。").setNegativeButton("取消", null).setPositiveButton("去设置", (d, w) -> startActivity(new Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:" + getPackageName())))).show();
        } else ready.run();
    }
    private void downloadUpdate(JSONObject info) {
        ensureInstallPermission(() -> { ProgressBar progress = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal); AlertDialog dialog = new AlertDialog.Builder(this).setTitle("下载更新").setView(progress).setCancelable(false).show();
            netPool.execute(() -> { try { byte[] bytes = httpGetBytes("/api/apk"); String actual = sha256(bytes); if (!info.optString("sha256").equalsIgnoreCase(actual)) throw new IOException("APK SHA-256 校验失败");
                    File apk = new File(getCacheDir(), "DSHRemote-update.apk"); try (FileOutputStream out = new FileOutputStream(apk)) { out.write(bytes); } ui.post(() -> { dialog.dismiss(); installApk(apk); });
                } catch (Exception e) { ui.post(() -> { dialog.dismiss(); prefs.edit().putBoolean("skip_" + info.optInt("versionCode"), true).apply(); toast("更新失败：" + errorText(e) + "。如签名冲突，请卸载旧版后重装。"); }); }
            });
        });
    }
    private String sha256(byte[] bytes) throws Exception { byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes); StringBuilder out = new StringBuilder(); for (byte b : digest) out.append(String.format(Locale.ROOT, "%02x", b)); return out.toString(); }
    private void installApk(File apk) {
        String action = "com.dsh.remote.INSTALL_RESULT"; BroadcastReceiver receiver = new BroadcastReceiver() { @Override public void onReceive(Context context, Intent intent) {
            int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE); if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) { Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT); confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); startActivity(confirm); }
            else if (status == PackageInstaller.STATUS_SUCCESS) toast("更新安装成功"); else toast("安装失败：" + intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE)); try { unregisterReceiver(this); } catch (Exception ignored) { }
        }};
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(receiver, new IntentFilter(action), Context.RECEIVER_NOT_EXPORTED); else registerReceiver(receiver, new IntentFilter(action));
        netPool.execute(() -> { PackageInstaller installer = getPackageManager().getPackageInstaller(); PackageInstaller.Session session = null; try {
                PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL); if (Build.VERSION.SDK_INT >= 31) params.setAppPackageName(getPackageName()); int id = installer.createSession(params); session = installer.openSession(id);
                try (OutputStream out = session.openWrite(apk.getName(), 0, apk.length()); FileInputStream in = new FileInputStream(apk)) { byte[] buffer = new byte[65536]; int n; while ((n = in.read(buffer)) >= 0) out.write(buffer, 0, n); session.fsync(out); }
                PendingIntent pending = PendingIntent.getBroadcast(this, id, new Intent(action).setPackage(getPackageName()), PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE); session.commit(pending.getIntentSender());
            } catch (Exception e) { if (session != null) session.abandon(); ui.post(() -> { try { unregisterReceiver(receiver); } catch (Exception ignored) { } toast("安装失败：" + e.getMessage()); }); }
        });
    }

    @Override protected void onDestroy() {
        destroyed = true; chatOpen = false; screenRunning = false; terminalOpen = false; closeStream(); if (recording) recording = false;
        try { new Thread(() -> { try { httpPost("/api/client/exit", new JSONObject()); } catch (Exception ignored) { } }).start(); } catch (Exception ignored) { }
        PhoneControlPoller.stop(); FeatureCenter.detach(); if (coldStore != null) coldStore.close(); netPool.shutdownNow(); imgPool.shutdownNow(); ui.removeCallbacksAndMessages(null); super.onDestroy();
    }
}
