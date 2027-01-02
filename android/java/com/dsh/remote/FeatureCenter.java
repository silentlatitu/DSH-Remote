// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.app.AlertDialog;
import android.content.Intent;
import android.graphics.Color;
import android.media.MediaPlayer;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONObject;

final class FeatureCenter {
    interface Io { String run() throws Exception; }
    interface Ui { void run(JSONObject value); }

    private final MainActivity activity;
    private final LinearLayout page;
    private final ExecutorService pool = Executors.newFixedThreadPool(3);
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ArrayList<String> terminalIds = new ArrayList<>();
    private String terminalId = "";
    private int terminalPos;
    private boolean terminalPolling;
    private static FeatureCenter active;

    static void show(MainActivity activity, LinearLayout page) {
        active = new FeatureCenter(activity, page);
        active.home();
    }

    static void upload(Uri uri) { if (active != null) active.uploadFile(uri); }
    static void detach() { if (active != null) { active.terminalPolling = false; active.pool.shutdownNow(); active = null; } }

    FeatureCenter(MainActivity activity, LinearLayout page) { this.activity = activity; this.page = page; }

    private void home() {
        clear();
        button("剪贴板、文件互传与传输队列", v -> clipboard());
        button("窗口管理与应用快捷启动", v -> windows());
        button("多标签终端 / ANSI / 历史 / Resize", v -> terminal());
        button("投屏参数、触控板、快捷键与音频", v -> casting());
        button("设备令牌、TOTP 与后台通知", v -> security());
        button("连续语音、TTS、模板、Markdown / Diff / 导出", v -> content());
        button("诊断、mDNS、自启托盘、升级和语言", v -> diagnostics());
    }

    private void clear() { page.removeAllViews(); }
    private TextView text(String value) { TextView view = new TextView(activity); view.setText(value); view.setTextSize(14); view.setTextColor(Color.rgb(23, 32, 51)); view.setPadding(12, 12, 12, 12); page.addView(view); return view; }
    private Button button(String label, View.OnClickListener listener) { Button button = new Button(activity); button.setText(label); button.setOnClickListener(listener); page.addView(button); return button; }
    private EditText input(String hint) { EditText input = new EditText(activity); input.setHint(hint); input.setInputType(InputType.TYPE_CLASS_TEXT); page.addView(input); return input; }
    private void toast(String value) { ui.post(() -> Toast.makeText(activity, value == null ? "操作失败" : value, Toast.LENGTH_SHORT).show()); }
    private void dialog(String value) { ui.post(() -> new AlertDialog.Builder(activity).setTitle("DSH Remote").setMessage(value).setPositiveButton("关闭", null).show()); }

    private void call(Io io, Ui success) {
        pool.execute(() -> {
            try { JSONObject value = new JSONObject(io.run()); ui.post(() -> success.run(value)); }
            catch (Exception error) { toast(error.getMessage() == null ? error.getClass().getSimpleName() : error.getMessage()); }
        });
    }

    private String get(String path) throws Exception { return request(path, null, null); }
    private String post(String path, JSONObject body) throws Exception { return request(path, body.toString(), "application/json"); }
    private String request(String path, String body, String type) throws Exception {
        HttpURLConnection connection = (HttpURLConnection)new URL(activity.featureBase() + path).openConnection();
        connection.setConnectTimeout(6000); connection.setReadTimeout(65000);
        connection.setRequestProperty("X-Bridge-Token", activity.featureToken()); connection.setRequestProperty("X-DSH-Client", "android");
        String otp = Totp.now(activity.getSharedPreferences("dsh_remote", android.content.Context.MODE_PRIVATE).getString("totpSecret", "")); if (!otp.isEmpty()) connection.setRequestProperty("X-Bridge-OTP", otp);
        if (body != null) {
            byte[] bytes = body.getBytes(StandardCharsets.UTF_8); connection.setRequestMethod("POST"); connection.setDoOutput(true);
            connection.setRequestProperty("Content-Type", type); connection.setFixedLengthStreamingMode(bytes.length); connection.getOutputStream().write(bytes);
        }
        int status = connection.getResponseCode(); InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
        ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] buffer = new byte[16384]; int read;
        while ((read = stream.read(buffer)) >= 0) out.write(buffer, 0, read);
        connection.disconnect();
        if (status >= 400) throw new Exception(out.toString("UTF-8"));
        return out.toString("UTF-8");
    }

    private JSONObject json(Object... values) {
        JSONObject result = new JSONObject();
        try { for (int i = 0; i + 1 < values.length; i += 2) result.put(String.valueOf(values[i]), values[i + 1]); } catch (Exception ignored) { }
        return result;
    }

    private void clipboard() {
        clear();
        button("读取电脑剪贴板", v -> call(() -> get("/api/clipboard"), value -> dialog(value.optString("text"))));
        EditText text = input("写入电脑剪贴板的文本");
        button("写入电脑剪贴板", v -> call(() -> post("/api/clipboard", json("text", text.getText().toString())), value -> toast("已写入")));
        button("手机传文件到电脑", v -> activity.pickFeatureUpload());
        EditText path = input("电脑文件完整路径");
        button("电脑文件加入分享队列", v -> call(() -> post("/api/transfers", json("direction", "download", "path", path.getText().toString())), value -> { toast("已加入队列"); transfers(); }));
        button("查看传输队列 / 下载完成文件", v -> transfers());
    }

    private void uploadFile(Uri uri) {
        pool.execute(() -> {
            try {
                InputStream stream = activity.getContentResolver().openInputStream(uri); ByteArrayOutputStream out = new ByteArrayOutputStream();
                byte[] buffer = new byte[65536]; int read; while ((read = stream.read(buffer)) >= 0) out.write(buffer, 0, read);
                String name = uri.getLastPathSegment(); String data = android.util.Base64.encodeToString(out.toByteArray(), android.util.Base64.NO_WRAP);
                JSONObject result = new JSONObject(post("/api/transfers", json("name", name, "data", data)));
                toast("上传已排队：" + result.optJSONObject("task").optString("id")); transfers();
            } catch (Exception error) { toast(error.getMessage()); }
        });
    }

    private void transfers() {
        clear();
        call(() -> get("/api/transfers"), value -> {
            JSONArray rows = value.optJSONArray("items");
            if (rows == null || rows.length() == 0) text("暂无传输任务");
            for (int i = 0; rows != null && i < rows.length(); i++) {
                JSONObject task = rows.optJSONObject(i);
                button(task.optString("direction") + "  " + task.optString("name") + "  " + task.optString("status"), v -> {
                    if (task.optString("status").equals("done")) download(task);
                });
            }
        });
    }

    private void download(JSONObject task) {
        pool.execute(() -> {
            try {
                byte[] body = requestBytes("/api/transfers/file?id=" + task.optString("id"), null);
                File output = new File(activity.getCacheDir(), task.optString("name")); try (FileOutputStream stream = new FileOutputStream(output)) { stream.write(body); }
                toast("已下载：" + output.getName());
            } catch (Exception error) { toast(error.getMessage()); }
        });
    }

    private void windows() {
        clear();
        String[] apps = {"vscode", "devenv", "deveco"};
        for (String app : apps) button("启动 " + app, v -> call(() -> post("/api/apps/launch", json("app", app)), value -> toast("已启动")));
        EditText vm = input("VirtualBox VM 名称（headless）");
        button("启动 VirtualBox VM", v -> call(() -> post("/api/apps/launch", json("app", "virtualbox", "path", vm.getText().toString())), value -> toast("VM 已启动")));
        button("刷新窗口列表", v -> windows());
        call(() -> get("/api/windows"), value -> {
            JSONArray rows = value.optJSONArray("windows");
            for (int i = 0; rows != null && i < Math.min(rows.length(), 60); i++) {
                JSONObject item = rows.optJSONObject(i);
                button(item.optString("process") + "  " + item.optString("title"), v -> choices(item));
            }
        });
    }

    private void choices(JSONObject item) {
        String[] actions = {"focus", "minimize"};
        new AlertDialog.Builder(activity).setItems(actions, (dialog, which) -> call(() -> post("/api/windows/action", json("id", item.optInt("id"), "action", actions[which])), value -> windows())).show();
    }

    private void terminal() {
        clear();
        button("新建 cmd 标签", v -> openTerminal("cmd"));
        button("新建 PowerShell 标签", v -> openTerminal("powershell"));
        button("新建 WSL bash 标签", v -> openTerminal("wsl"));
        button("标签列表", v -> terminalTabs());
        TextView output = text("");
        output.setTypeface(android.graphics.Typeface.MONOSPACE);
        EditText command = input("命令");
        button("发送", v -> {
            if (terminalId.isEmpty()) { toast("请先打开终端"); return; }
            call(() -> post("/api/terminal/write", json("id", terminalId, "data", command.getText().toString() + "\r\n")), value -> command.setText(""));
        });
        EditText cols = input("列数，例如 120"), rows = input("行数，例如 30");
        button("Resize", v -> call(() -> post("/api/terminal/resize", json("id", terminalId, "cols", Integer.parseInt(cols.getText().toString()), "rows", Integer.parseInt(rows.getText().toString()))), value -> toast("已调整")));
        button("历史命令", v -> call(() -> get("/api/terminal/history?id=" + terminalId), value -> dialog(value.toString())));
        button("关闭当前标签", v -> call(() -> post("/api/terminal/close", json("id", terminalId)), value -> { terminalId = ""; terminalPolling = false; }));
        terminalPoll(output);
    }

    private void openTerminal(String shell) {
        call(() -> post("/api/terminal/open", json("shell", shell)), value -> {
            terminalId = value.optString("id"); if (!terminalIds.contains(terminalId)) terminalIds.add(terminalId); terminalPos = 0; toast("已打开 " + terminalId);
        });
    }

    private void terminalTabs() {
        call(() -> get("/api/terminal/list"), value -> {
            JSONArray rows = value.optJSONArray("items"); String[] labels = new String[rows == null ? 0 : rows.length()];
            for (int i = 0; i < labels.length; i++) labels[i] = rows.optJSONObject(i).optString("id") + " / " + rows.optJSONObject(i).optString("shell");
            new AlertDialog.Builder(activity).setItems(labels, (dialog, which) -> { terminalId = rows.optJSONObject(which).optString("id"); terminalPos = 0; }).show();
        });
    }

    private void terminalPoll(TextView output) {
        if (terminalPolling) return;
        terminalPolling = true;
        ui.postDelayed(new Runnable() { @Override public void run() {
            if (!terminalPolling) return;
            if (!terminalId.isEmpty()) pool.execute(() -> {
                try { JSONObject result = new JSONObject(get("/api/terminal/read?id=" + terminalId + "&since=" + terminalPos));
                    String delta = result.optString("data"); terminalPos = result.optInt("pos", terminalPos);
                    if (!delta.isEmpty()) ui.post(() -> output.append(Ansi.render(delta)));
                } catch (Exception ignored) { }
            });
            ui.postDelayed(this, 600);
        } }, 600);
    }

    private void casting() {
        clear();
        button("选择显示器", v -> call(() -> get("/api/screens"), value -> {
            JSONArray rows = value.optJSONArray("screens"); String[] names = new String[rows.length() + 1]; names[0] = "全部";
            for (int i = 0; i < rows.length(); i++) names[i + 1] = "显示器 " + rows.optJSONObject(i).optInt("id");
            new AlertDialog.Builder(activity).setItems(names, (dialog, which) -> activity.setCasting(which - 1, activity.screenQuality, activity.screenDelay)).show();
        }));
        String[] quality = {"30", "60", "92"};
        button("清晰度 / 码率", v -> new AlertDialog.Builder(activity).setItems(quality, (dialog, which) -> activity.setCasting(activity.screenMonitor, Integer.parseInt(quality[which]), activity.screenDelay)).show());
        String[] fps = {"15 fps", "30 fps（默认）", "60 fps"};
        button("帧率", v -> new AlertDialog.Builder(activity).setItems(fps, (dialog, which) -> activity.setCasting(activity.screenMonitor, activity.screenQuality, new int[]{67, 33, 17}[which])).show());
        button("Ctrl+Alt+Delete 以外的常用快捷键", v -> call(() -> post("/api/keyboard", json("action", "shortcut", "keys", new JSONArray().put("CTRL").put("SHIFT").put("ESC"))), value -> toast("已发送 Ctrl+Shift+Esc")));
        EditText paste = input("剪贴板粘贴文本");
        button("写入并 Ctrl+V", v -> call(() -> post("/api/keyboard", json("action", "paste", "text", paste.getText().toString())), value -> toast("已粘贴")));
        button("触控板拖拽测试", v -> call(() -> post("/api/mouse", json("action", "drag", "points", new JSONArray().put(new JSONArray().put(500).put(500)).put(new JSONArray().put(650).put(650)))), value -> toast("拖拽已发送")));
        button("播放 1 秒电脑音频", v -> playAudio("/api/audio.wav?ms=1000", "audio.wav"));
    }

    private void security() {
        clear();
        button("创建只读设备令牌", v -> call(() -> post("/api/devices", json("name", "Android", "readonly", true)), value -> dialog(value.toString())));
        button("设备列表 / 撤销", v -> devices());
        button("启用 TOTP 并显示一次性密钥", v -> call(() -> post("/api/security/totp", json("enabled", true)), value -> { activity.setTotpSecret(value.optString("secret")); dialog(value.toString()); }));
        button("关闭 TOTP", v -> call(() -> post("/api/security/totp", json("enabled", false)), value -> { activity.setTotpSecret(""); toast("已关闭"); }));
        button("开启后台通知", v -> { if (android.os.Build.VERSION.SDK_INT >= 33) activity.requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 23); SyncJobService.schedule(activity); toast("已开启"); });
        button("关闭后台通知", v -> { SyncJobService.stop(activity); toast("已关闭"); });
        button("读取任务通知", v -> call(() -> get("/api/notifications?since=0"), value -> dialog(value.toString())));
    }

    private void devices() {
        clear();
        call(() -> get("/api/devices"), value -> {
            JSONArray rows = value.optJSONArray("items");
            for (int i = 0; rows != null && i < rows.length(); i++) {
                JSONObject device = rows.optJSONObject(i);
                button(device.optString("name") + (device.optBoolean("revoked") ? "（已撤销）" : ""), v -> call(() -> post("/api/devices/revoke", json("id", device.optString("id"))), result -> devices()));
            }
        });
    }

    private void content() {
        clear();
        button("会话模板", v -> call(() -> get("/api/templates"), value -> {
            JSONArray rows = value.optJSONArray("items"); String[] names = new String[rows.length()];
            for (int i = 0; i < rows.length(); i++) names[i] = rows.optJSONObject(i).optString("title");
            new AlertDialog.Builder(activity).setItems(names, (dialog, which) -> activity.setFeatureDraft(rows.optJSONObject(which).optString("text"))).show();
        }));
        button("开始 / 停止连续语音", v -> activity.toggleContinuousRecording());
        EditText speech = input("TTS 文本");
        button("生成并播放 TTS", v -> playAudio("/api/tts", "tts.wav", json("text", speech.getText().toString())));
        EditText before = input("Diff 原文"), after = input("Diff 新文");
        button("查看 Diff", v -> call(() -> post("/api/diff", json("before", before.getText().toString(), "after", after.getText().toString())), value -> dialog(value.optString("diff"))));
        button("导出 Markdown", v -> downloadExport("markdown"));
        button("导出 PDF", v -> downloadExport("pdf"));
    }

    private void playAudio(String path, String name) { playAudio(path, name, null); }
    private void playAudio(String path, String name, JSONObject body) {
        pool.execute(() -> {
            try {
                byte[] wav = requestBytes(path, body);
                File output = new File(activity.getCacheDir(), name); try (FileOutputStream stream = new FileOutputStream(output)) { stream.write(wav); }
                MediaPlayer player = new MediaPlayer(); player.setDataSource(output.getAbsolutePath()); player.prepare(); player.start();
            } catch (Exception error) { toast(error.getMessage()); }
        });
    }

    private byte[] requestBytes(String path, JSONObject body) throws Exception {
        HttpURLConnection connection = (HttpURLConnection)new URL(activity.featureBase() + path).openConnection();
        connection.setConnectTimeout(6000); connection.setReadTimeout(65000); connection.setRequestProperty("X-Bridge-Token", activity.featureToken());
        String otp = Totp.now(activity.getSharedPreferences("dsh_remote", android.content.Context.MODE_PRIVATE).getString("totpSecret", "")); if (!otp.isEmpty()) connection.setRequestProperty("X-Bridge-OTP", otp);
        if (body != null) { byte[] data = body.toString().getBytes(StandardCharsets.UTF_8); connection.setRequestMethod("POST"); connection.setDoOutput(true); connection.setRequestProperty("Content-Type", "application/json"); connection.getOutputStream().write(data); }
        int status = connection.getResponseCode(); InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
        ByteArrayOutputStream out = new ByteArrayOutputStream(); byte[] buffer = new byte[16384]; int read; while ((read = stream.read(buffer)) >= 0) out.write(buffer, 0, read);
        if (status >= 400) throw new Exception(out.toString("UTF-8"));
        return out.toByteArray();
    }

    private void downloadExport(String format) {
        if (activity.featureSid().isEmpty()) { toast("请先打开会话"); return; }
        pool.execute(() -> {
            try {
                byte[] data = requestBytes("/api/dsh/export?format=" + format + "&sid=" + activity.featureSid(), null);
                File output = new File(activity.getCacheDir(), "conversation." + (format.equals("pdf") ? "pdf" : "md"));
                try (FileOutputStream stream = new FileOutputStream(output)) { stream.write(data); }
                toast("已导出：" + output.getName());
            } catch (Exception error) { toast(error.getMessage()); }
        });
    }

    private void diagnostics() {
        clear();
        button("查看诊断", v -> call(() -> get("/api/diagnostics"), value -> dialog(value.toString())));
        button("下载诊断 ZIP", v -> pool.execute(() -> {
            try { byte[] data = requestBytes("/api/diagnostics/export", null); File output = new File(activity.getCacheDir(), "dsh-diagnostics.zip");
                try (FileOutputStream stream = new FileOutputStream(output)) { stream.write(data); } toast("已下载：" + output.getName());
            } catch (Exception error) { toast(error.getMessage()); }
        }));
        button("查看 mDNS / 托盘状态", v -> call(() -> get("/api/system/tray"), value -> dialog(value.toString())));
        button("开启开机自启", v -> call(() -> post("/api/system/autostart", json("enabled", true)), value -> toast("已开启")));
        button("关闭开机自启", v -> call(() -> post("/api/system/autostart", json("enabled", false)), value -> toast("已关闭")));
        button("检查更新", v -> call(() -> get("/api/update/check"), value -> dialog(value.toString())));
        button("切换中英文 / 平板布局", v -> activity.toggleFeatureLanguage());
    }
}
