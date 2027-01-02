// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.app.AlertDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.os.StatFs;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Comparator;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.crypto.AEADBadTagException;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Phone-side encrypted cold storage for App cache files.
 *
 * <p>Every offloaded file is encrypted on the phone with AES-256-GCM under a
 * fresh random 256-bit data key (DEK) and a fresh random 96-bit IV.  The DEK
 * is wrapped with a second AES-256-GCM key that lives in the Android Keystore
 * (non-exportable, generated on first use) and only the wrapped DEK + IVs are
 * kept in the local index.  The bridge only ever stores ciphertext plus
 * (name, size, added, lastAccessed) metadata; it has no key and no decrypt
 * endpoint.  Clearing App data / uninstalling the App destroys the Keystore
 * key, so cold files on the PC are only retrievable from this phone.</p>
 *
 * <p>Only DSH Remote's own cache directory is ever touched.  Photos, videos
 * and other Apps' data are out of scope by construction.</p>
 */
final class ColdStore {
    static final String PREFS = "dsh_remote";
    static final String KEY_INDEX = "coldIndex";
    static final String KEYSTORE = "AndroidKeyStore";
    static final String KEY_ALIAS = "dsh_cold_wrap_v1";
    /** Cache files not touched for this long are considered cold. */
    static final long COLD_AGE_MS = 90L * 24 * 60 * 60 * 1000;
    /** Below this much free phone storage we proactively evict least-recently-used cache files. */
    static final long LOW_SPACE_BYTES = 1024L * 1024 * 1024;
    /** Default bridge single-file cap (ciphertext bytes); refreshed from /api/cold/list. */
    static final long MAX_CIPHER_BYTES = 200L * 1024 * 1024;
    private static final int GCM_TAG_BITS = 128, IV_BYTES = 12, DEK_BYTES = 32, BUFFER_BYTES = 256 * 1024;

    private final MainActivity activity;
    private final SharedPreferences prefs;
    private final Handler ui = new Handler(Looper.getMainLooper());
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final SecureRandom random = new SecureRandom();
    private final Object indexLock = new Object();
    private TextView summary, status, listHeader;
    private LinearLayout list;
    private volatile boolean busy;
    private volatile long serverMaxFile = MAX_CIPHER_BYTES;

    ColdStore(MainActivity activity) {
        this.activity = activity;
        this.prefs = activity.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    void close() { io.shutdownNow(); }

    // ------------------------------------------------------------- UI: cold page
    private int px(float dp) { return Math.round(dp * activity.getResources().getDisplayMetrics().density); }
    private int ink() { return prefs.getBoolean("themeDark", false) ? 0xffe9edf5 : 0xff172033; }
    private int muted() { return prefs.getBoolean("themeDark", false) ? 0xffa0a9b8 : 0xff697386; }
    private TextView text(String value, float size, int color) {
        TextView view = new TextView(activity); view.setText(value); view.setTextSize(size); view.setTextColor(color);
        view.setPadding(px(2), px(4), px(2), px(4)); view.setLineSpacing(0, 1.12f); return view;
    }
    private Button button(String label, View.OnClickListener click) {
        Button button = new Button(activity); button.setText(label); button.setAllCaps(false); button.setOnClickListener(click);
        return button;
    }
    private void toast(String value) { ui.post(() -> Toast.makeText(activity, value, Toast.LENGTH_LONG).show()); }
    private static String message(Exception error) {
        if (error instanceof AEADBadTagException) return "解密失败：数据已损坏或密钥不匹配";
        String text = error.getMessage();
        return text == null || text.isEmpty() ? error.getClass().getSimpleName() : text;
    }

    /** Render the "冷存储" page into the Activity's page body. */
    void open(LinearLayout target) {
        target.removeAllViews();
        target.addView(text("加密冷存储", 20, ink()));
        target.addView(text("把 App 缓存里长期未用的文件用 AES-256-GCM 加密后存到电脑，成功后删除手机本地副本以释放空间。"
                + "只处理 DSH Remote 自己的缓存（下载的附件、生成文件等），不会碰相册、视频或其他应用的数据。", 13, muted()));
        summary = text("", 13, ink());
        target.addView(summary);
        target.addView(button("把长期未用的缓存转冷", v -> planAndConfirm()));
        target.addView(button("刷新列表", v -> refresh()));
        status = text("", 13, muted());
        target.addView(status);
        listHeader = text("电脑上的加密冷数据", 14, muted());
        target.addView(listHeader);
        list = new LinearLayout(activity); list.setOrientation(LinearLayout.VERTICAL); target.addView(list);
        refreshLocalSummary();
        refresh();
    }

    private void refreshLocalSummary() {
        if (summary == null) return;
        long now = System.currentTimeMillis();
        List<File> planned = plan(now);
        long bytes = 0;
        for (File file : planned) bytes += file.length();
        long free = availableBytes();
        summary.setText("手机缓存 " + size(cacheBytes()) + " · 可用空间 " + size(free)
                + (free < LOW_SPACE_BYTES ? "（低于 1 GB）" : "") + "\n可转冷：" + planned.size() + " 个文件 / " + size(bytes)
                + "（90 天未用；空间不足时按最久未用优先，直到腾出 1 GB）");
    }

    /** GET /api/cold/list (via MainActivity's LAN/tunnel auto-failover HTTP). */
    void refresh() {
        io.execute(() -> {
            try {
                byte[] raw = activity.coldGetBytes("/api/cold/list");
                JSONObject result = new JSONObject(new String(raw, StandardCharsets.UTF_8));
                if (!result.optBoolean("ok")) throw new IOException(result.optString("error", "读取失败"));
                serverMaxFile = Math.max(1024L, result.optLong("maxFile", MAX_CIPHER_BYTES));
                ui.post(() -> renderList(result));
            } catch (Exception error) {
                final String message = message(error);
                ui.post(() -> { if (status != null) status.setText("读取电脑列表失败：" + message); });
            }
        });
    }

    private void renderList(JSONObject result) {
        if (list == null) return;
        list.removeAllViews();
        JSONArray items = result.optJSONArray("items");
        int count = items == null ? 0 : items.length();
        if (listHeader != null) {
            listHeader.setText("电脑上的加密冷数据：" + count + " 个 · " + size(result.optLong("used")) + " / 配额 "
                    + size(result.optLong("quota")));
        }
        if (count == 0) {
            list.addView(text("还没有冷数据。点上面的按钮把长期未用的 App 缓存加密转存到电脑。", 14, muted()));
            refreshLocalSummary();
            return;
        }
        for (int i = 0; i < count; i++) {
            JSONObject item = items.optJSONObject(i);
            if (item != null) list.addView(itemView(item));
        }
        refreshLocalSummary();
    }

    private View itemView(final JSONObject item) {
        final String id = item.optString("id");
        LinearLayout box = new LinearLayout(activity); box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(px(2), px(8), px(2), px(8));
        box.addView(text(item.optString("name", "?"), 16, ink()));
        long added = secondsToMillis(item.optDouble("added", 0));
        long last = secondsToMillis(item.optDouble("lastAccessed", 0));
        box.addView(text(size(item.optLong("size", item.optLong("cipherSize"))) + " · 转存 " + time(added) + " · "
                + (last > 0 ? "最近取回 " + time(last) : "从未取回"), 12, muted()));
        final JSONObject local = localMeta(id);
        box.addView(text(local == null ? "本机没有这把解密钥匙（由其他设备转存）" : "本机可解密 · AES-256-GCM", 12, muted()));
        LinearLayout actions = new LinearLayout(activity); actions.setOrientation(LinearLayout.HORIZONTAL);
        if (local != null) actions.addView(button("取回并打开", v -> confirmRetrieve(item, local)));
        actions.addView(button("删除电脑副本", v -> confirmDelete(item)));
        box.addView(actions);
        return box;
    }

    // ------------------------------------------------------- cold data selection
    long availableBytes() {
        try { return new StatFs(activity.getCacheDir().getAbsolutePath()).getAvailableBytes(); }
        catch (Exception ignored) { return activity.getCacheDir().getUsableSpace(); }
    }

    private long cacheBytes() {
        long total = 0;
        for (File file : candidates()) total += file.length();
        return total;
    }

    /**
     * Every regular file under the App's private cache dir, least-recently-used
     * first (lastModified doubles as "last used" on Android).  Our own scratch
     * files are skipped, as are empty files (they free nothing).
     */
    List<File> candidates() {
        List<File> files = new ArrayList<>();
        collect(activity.getCacheDir(), files, 0);
        Collections.sort(files, new Comparator<File>() {
            @Override public int compare(File a, File b) {
                int byTime = Long.compare(a.lastModified(), b.lastModified());
                return byTime != 0 ? byTime : a.getName().compareTo(b.getName());
            }
        });
        return files;
    }

    private void collect(File dir, List<File> out, int depth) {
        if (dir == null || depth > 4) return;
        File[] children = dir.listFiles();
        if (children == null) return;
        for (File child : children) {
            String name = child.getName();
            if (name.startsWith("cold-restore-") || name.startsWith(".cold-")) continue;
            if (child.isDirectory()) { collect(child, out, depth + 1); continue; }
            if (!child.isFile()) continue;
            long length = child.length();
            if (length <= 0 || length + 16 > serverMaxFile) continue;
            out.add(child);
        }
    }

    /**
     * LRU plan: files older than 90 days are always cold; when free space is
     * below LOW_SPACE_BYTES the least-recently-used files are added (newest
     * last) until the projected free space reaches the threshold again.
     */
    List<File> plan(long now) {
        List<File> sorted = candidates();
        List<File> planned = new ArrayList<>();
        long projected = availableBytes();
        for (File file : sorted) {
            if (now - file.lastModified() > COLD_AGE_MS) { planned.add(file); projected += file.length(); }
        }
        if (projected >= LOW_SPACE_BYTES) return planned;
        for (File file : sorted) {
            if (planned.contains(file)) continue;
            planned.add(file);
            projected += file.length();
            if (projected >= LOW_SPACE_BYTES) break;
        }
        return planned;
    }

    private void planAndConfirm() {
        if (busy) { toast("正在处理，请稍候…"); return; }
        final List<File> planned = plan(System.currentTimeMillis());
        if (planned.isEmpty()) {
            toast("没有符合条件的冷缓存：没有 90 天未用的文件，可用空间也高于 1 GB");
            return;
        }
        long bytes = 0;
        StringBuilder names = new StringBuilder();
        for (int i = 0; i < planned.size(); i++) {
            File file = planned.get(i);
            bytes += file.length();
            if (i < 5) names.append("\n· ").append(file.getName()).append("（").append(size(file.length())).append("）");
        }
        if (planned.size() > 5) names.append("\n… 等共 ").append(planned.size()).append(" 个文件");
        new AlertDialog.Builder(activity).setTitle("加密转冷")
                .setMessage("将把下面 " + planned.size() + " 个 App 缓存文件用 AES-256-GCM 加密后存到电脑，成功后删除手机本地副本：\n"
                        + names + "\n\n共 " + size(bytes) + "。取回需要本机和保存了密钥的本 App。")
                .setNegativeButton("取消", null)
                .setPositiveButton("加密转存", (dialog, which) -> offload(planned)).show();
    }

    private void offload(final List<File> files) {
        if (busy) return;
        busy = true;
        if (status != null) status.setText("正在加密转存 0/" + files.size() + " …");
        io.execute(() -> {
            int ok = 0, failed = 0;
            long freed = 0;
            String lastError = "";
            for (int i = 0; i < files.size(); i++) {
                File file = files.get(i);
                try {
                    long length = file.length();
                    encodeAndUpload(file);
                    ok++;
                    freed += length;
                } catch (Exception error) {
                    failed++;
                    lastError = file.getName() + "：" + message(error);
                }
                final int done = i + 1;
                final int total = files.size();
                ui.post(() -> { if (status != null) status.setText("正在加密转存 " + done + "/" + total + " …"); });
            }
            final int okCount = ok, failedCount = failed;
            final long freedBytes = freed;
            final String failure = failed > 0 ? "；失败 " + failedCount + " 个（" + lastError + "）" : "";
            busy = false;
            ui.post(() -> { if (status != null) status.setText("转存完成：成功 " + okCount + " 个，释放 " + size(freedBytes) + failure); });
            refresh();
        });
    }

    // ------------------------------------------------------- encrypt + upload
    private interface BaseTask<T> { T run(String base) throws Exception; }

    private <T> T withBase(BaseTask<T> task) throws Exception {
        String base = activity.coldBase();
        try { return task.run(base); }
        catch (Exception first) {
            String replacement = activity.coldResolveEndpoint(base);
            if (replacement == null || replacement.isEmpty() || replacement.equals(base)) throw first;
            return task.run(replacement);
        }
    }

    private void encodeAndUpload(final File file) throws Exception {
        final String name = displayName(file.getName());
        final long plainSize = file.length();
        if (plainSize + 16 > serverMaxFile) throw new IOException("文件超过单文件上限 " + size(serverMaxFile));
        byte[] dekBytes = new byte[DEK_BYTES];
        byte[] iv = new byte[IV_BYTES];
        random.nextBytes(dekBytes);
        random.nextBytes(iv);
        SecretKey dek = new SecretKeySpec(dekBytes, "AES");
        Cipher wrap = Cipher.getInstance("AES/GCM/NoPadding");
        wrap.init(Cipher.ENCRYPT_MODE, wrappingKey());
        wrap.updateAAD(wrapAad(name));
        byte[] wrappedDek = wrap.doFinal(dekBytes);
        byte[] wrapIv = wrap.getIV();
        java.util.Arrays.fill(dekBytes, (byte) 0);

        JSONObject result = withBase(base -> uploadAt(base, file, name, plainSize, dek, iv));
        final String id = result.optString("id");
        if (id.isEmpty()) throw new IOException("服务器没有返回冷数据 id");
        JSONObject meta = new JSONObject();
        meta.put("id", id).put("name", name).put("size", plainSize)
                .put("added", result.optDouble("added", System.currentTimeMillis() / 1000.0))
                .put("lastAccessed", 0)
                .put("path", file.getAbsolutePath())
                .put("iv", Base64.encodeToString(iv, Base64.NO_WRAP))
                .put("wrappedDek", Base64.encodeToString(wrappedDek, Base64.NO_WRAP))
                .put("wrapIv", Base64.encodeToString(wrapIv, Base64.NO_WRAP))
                .put("sha256", result.optString("plainSha256"))
                .put("mtime", file.lastModified());
        // Persist the decrypt material BEFORE deleting the only plaintext copy.
        if (!putMeta(id, meta)) throw new IOException("无法保存本地密钥索引，已取消转存");
        if (!file.delete()) {
            try {
                JSONObject rollback = new JSONObject(); rollback.put("id", id);
                activity.coldPostJson("/api/cold/delete", rollback, 15000);
            } catch (Exception ignored) { }
            removeMeta(id);
            throw new IOException("本地文件无法删除，已取消转存");
        }
    }

    /**
     * Stream an encrypted multipart body straight to the bridge:
     * file -> AES-256-GCM (DEK, random IV) -> HTTP socket.  No plaintext or
     * ciphertext temp file is created, so a nearly-full phone can still
     * offload a file larger than its remaining free space.
     */
    private JSONObject uploadAt(String base, File file, String name, long plainSize, SecretKey dek, byte[] iv)
            throws Exception {
        String boundary = "----DSHRemoteCold" + hex(randomBytes(12));
        byte[] head = ("--" + boundary + "\r\nContent-Disposition: form-data; name=\"name\"\r\n\r\n" + name + "\r\n"
                + "--" + boundary + "\r\nContent-Disposition: form-data; name=\"size\"\r\n\r\n" + plainSize + "\r\n"
                + "--" + boundary + "\r\nContent-Disposition: form-data; name=\"data\"\r\n"
                + "Content-Type: application/octet-stream\r\n\r\n").getBytes(StandardCharsets.UTF_8);
        byte[] foot = ("\r\n--" + boundary + "--\r\n").getBytes(StandardCharsets.UTF_8);
        long bodyLength = head.length + plainSize + 16 + foot.length;
        HttpURLConnection c = open(base + "/api/cold/put", "POST");
        c.setConnectTimeout(8000); c.setReadTimeout(180000);
        c.setRequestProperty("Content-Type", "multipart/form-data; boundary=" + boundary);
        c.setFixedLengthStreamingMode(bodyLength);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, dek, new GCMParameterSpec(GCM_TAG_BITS, iv));
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try {
            try (OutputStream out = c.getOutputStream()) {
                out.write(head);
                long remaining = plainSize;
                try (InputStream in = new FileInputStream(file)) {
                    byte[] buffer = new byte[BUFFER_BYTES];
                    while (remaining > 0) {
                        int read = in.read(buffer, 0, (int) Math.min(buffer.length, remaining));
                        if (read < 0) throw new IOException("文件在上传过程中变小了");
                        if (read == 0) continue;
                        digest.update(buffer, 0, read);
                        byte[] chunk = cipher.update(buffer, 0, read);
                        if (chunk != null && chunk.length > 0) out.write(chunk);
                        remaining -= read;
                    }
                }
                byte[] tag = cipher.doFinal();
                if (tag != null && tag.length > 0) out.write(tag);
                out.write(foot);
                out.flush();
            }
            int code = c.getResponseCode();
            byte[] response = readAll(code >= 400 ? c.getErrorStream() : c.getInputStream());
            if (code >= 400) throw new IOException(trim(new String(response, StandardCharsets.UTF_8)));
            JSONObject result = new JSONObject(new String(response, StandardCharsets.UTF_8));
            if (!result.optBoolean("ok")) throw new IOException(result.optString("error", "上传失败"));
            result.put("plainSha256", hex(digest.digest()));
            return result;
        } finally { c.disconnect(); }
    }

    // ------------------------------------------------------- download + decrypt
    private void confirmRetrieve(final JSONObject item, final JSONObject local) {
        if (busy) { toast("正在处理，请稍候…"); return; }
        new AlertDialog.Builder(activity).setTitle("取回并打开")
                .setMessage("从电脑下载密文，用本机密钥解密并写回：\n" + local.optString("path") + "\n\n将占用手机空间约 "
                        + size(local.optLong("size")) + "。")
                .setNegativeButton("取消", null)
                .setPositiveButton("取回", (dialog, which) -> retrieve(item.optString("id"))).show();
    }

    private void retrieve(final String id) {
        final JSONObject meta = localMeta(id);
        if (meta == null) { toast("本机没有这个文件的解密密钥"); return; }
        if (busy) { toast("正在处理，请稍候…"); return; }
        busy = true;
        if (status != null) status.setText("正在取回并解密 " + meta.optString("name") + " …");
        io.execute(() -> {
            try {
                final File out = downloadAndDecrypt(id, meta);
                busy = false;
                ui.post(() -> {
                    if (status != null) status.setText("已取回并解密：" + out.getName());
                    refreshLocalSummary();
                    activity.openColdFile(out);
                    refresh();
                });
            } catch (Exception error) {
                busy = false;
                final String message = message(error);
                ui.post(() -> { if (status != null) status.setText("取回失败：" + message); toast("取回失败：" + message); });
            }
        });
    }

    private File downloadAndDecrypt(final String id, final JSONObject meta) throws Exception {
        final String name = meta.optString("name");
        final File target = new File(meta.optString("path"));
        final File parent = target.getParentFile() != null ? target.getParentFile() : activity.getCacheDir();
        if (!parent.exists() && !parent.mkdirs()) throw new IOException("无法创建目标目录");
        final File temp = File.createTempFile("cold-restore-", ".tmp", parent);
        boolean success = false;
        try {
            String digest = withBase(base -> downloadAt(base, id, meta, name, temp));
            if (temp.length() != meta.optLong("size")) throw new IOException("解密后的大小与记录不符");
            if (!meta.optString("sha256").isEmpty() && !meta.optString("sha256").equalsIgnoreCase(digest)) {
                throw new IOException("解密后的校验和不符");
            }
            if (target.exists()) target.delete();
            if (!temp.renameTo(target)) {
                try (InputStream in = new FileInputStream(temp); OutputStream out = new FileOutputStream(target)) {
                    byte[] buffer = new byte[BUFFER_BYTES]; int read;
                    while ((read = in.read(buffer)) >= 0) out.write(buffer, 0, read);
                }
                temp.delete();
            }
            success = true;
            meta.put("lastAccessed", System.currentTimeMillis() / 1000.0);
            putMeta(id, meta);
            return target;
        } finally {
            if (!success && temp.exists()) temp.delete();
        }
    }

    private String downloadAt(String base, String id, JSONObject meta, String name, File temp) throws Exception {
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, unwrapDek(meta),
                new GCMParameterSpec(GCM_TAG_BITS, Base64.decode(meta.optString("iv"), Base64.NO_WRAP)));
        cipher.updateAAD(name.getBytes(StandardCharsets.UTF_8));
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        HttpURLConnection c = open(base + "/api/cold/get?id=" + URLEncoder.encode(id, "UTF-8"), "GET");
        c.setConnectTimeout(8000); c.setReadTimeout(180000);
        try {
            int code = c.getResponseCode();
            if (code >= 400) throw new IOException(trim(new String(readAll(c.getErrorStream()), StandardCharsets.UTF_8)));
            try (InputStream in = c.getInputStream(); FileOutputStream out = new FileOutputStream(temp)) {
                byte[] buffer = new byte[BUFFER_BYTES]; int read;
                while ((read = in.read(buffer)) >= 0) {
                    if (read == 0) continue;
                    byte[] plain = cipher.update(buffer, 0, read);
                    if (plain != null && plain.length > 0) { out.write(plain); digest.update(plain); }
                }
                byte[] last = cipher.doFinal();
                if (last != null && last.length > 0) { out.write(last); digest.update(last); }
                out.flush();
            }
        } finally { c.disconnect(); }
        return hex(digest.digest());
    }

    // ------------------------------------------------------------- crypto + index
    private static byte[] wrapAad(String name) {
        return ("dsh-cold-dek-v1:" + name).getBytes(StandardCharsets.UTF_8);
    }

    /** AES-256-GCM key in the Android Keystore, created on first use (never exportable). */
    private SecretKey wrappingKey() throws Exception {
        KeyStore store = KeyStore.getInstance(KEYSTORE);
        store.load(null);
        if (store.containsAlias(KEY_ALIAS)) {
            java.security.Key key = store.getKey(KEY_ALIAS, null);
            if (key instanceof SecretKey) return (SecretKey) key;
            throw new IOException("冷存储的 Keystore 密钥类型异常");
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, KEYSTORE);
        generator.init(new KeyGenParameterSpec.Builder(KEY_ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return generator.generateKey();
    }

    private SecretKey unwrapDek(JSONObject meta) throws Exception {
        byte[] wrapped = Base64.decode(meta.optString("wrappedDek"), Base64.NO_WRAP);
        byte[] wrapIv = Base64.decode(meta.optString("wrapIv"), Base64.NO_WRAP);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, wrappingKey(), new GCMParameterSpec(GCM_TAG_BITS, wrapIv));
        cipher.updateAAD(wrapAad(meta.optString("name")));
        byte[] raw = cipher.doFinal(wrapped);
        if (raw.length != DEK_BYTES) throw new IOException("解包后的数据密钥长度无效");
        return new SecretKeySpec(raw, "AES");
    }

    private JSONObject readIndex() {
        try { return new JSONObject(prefs.getString(KEY_INDEX, "{}")); }
        catch (Exception ignored) { return new JSONObject(); }
    }

    JSONObject localMeta(String id) {
        synchronized (indexLock) { return readIndex().optJSONObject(id); }
    }

    private boolean putMeta(String id, JSONObject meta) {
        synchronized (indexLock) {
            JSONObject index = readIndex();
            try { index.put(id, meta); } catch (Exception error) { return false; }
            return prefs.edit().putString(KEY_INDEX, index.toString()).commit();
        }
    }

    private void removeMeta(String id) {
        synchronized (indexLock) {
            JSONObject index = readIndex(); index.remove(id);
            prefs.edit().putString(KEY_INDEX, index.toString()).commit();
        }
    }

    // ------------------------------------------------------------------ delete
    private void confirmDelete(final JSONObject item) {
        if (busy) { toast("正在处理，请稍候…"); return; }
        new AlertDialog.Builder(activity).setTitle("删除电脑副本")
                .setMessage("删除电脑上的加密文件「" + item.optString("name") + "」？删除后无法恢复。")
                .setNegativeButton("取消", null)
                .setPositiveButton("删除", (dialog, which) -> deleteItem(item.optString("id"))).show();
    }

    private void deleteItem(final String id) {
        if (busy) { toast("正在处理，请稍候…"); return; }
        busy = true;
        io.execute(() -> {
            try {
                JSONObject payload = new JSONObject(); payload.put("id", id);
                activity.coldPostJson("/api/cold/delete", payload, 20000);
                removeMeta(id);
                busy = false;
                ui.post(() -> { if (status != null) status.setText("已删除电脑上的加密副本"); refresh(); });
            } catch (Exception error) {
                busy = false;
                final String message = message(error);
                ui.post(() -> { if (status != null) status.setText("删除失败：" + message); toast("删除失败：" + message); });
            }
        });
    }

    // ------------------------------------------------------- startup reminder
    /** Once a day, if there is cold cache to move, offer to open the cold page. */
    void maybePromptOnStart() {
        long now = System.currentTimeMillis();
        if (now - prefs.getLong("coldPromptAt", 0L) < 24L * 3600 * 1000) return;
        final List<File> planned = plan(now);
        if (planned.isEmpty()) return;
        prefs.edit().putLong("coldPromptAt", now).apply();
        long bytes = 0;
        for (File file : planned) bytes += file.length();
        final String text = "有 " + planned.size() + " 个长期未用的 App 缓存（" + size(bytes)
                + "）可以加密转存到电脑，释放手机空间。";
        ui.postDelayed(() -> {
            if (activity.isFinishing() || activity.isDestroyed()) return;
            new AlertDialog.Builder(activity).setTitle("加密冷存储").setMessage(text)
                    .setNegativeButton("以后再说", null)
                    .setPositiveButton("去转冷", (dialog, which) -> activity.openColdStore()).show();
        }, 1500);
    }

    // ------------------------------------------------------------------ helpers
    private HttpURLConnection open(String url, String method) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setRequestMethod(method);
        c.setRequestProperty("X-Bridge-Token", activity.featureToken());
        c.setRequestProperty("X-DSH-Client", "android");
        String otp = Totp.now(prefs.getString("totpSecret", ""));
        if (!otp.isEmpty()) c.setRequestProperty("X-Bridge-OTP", otp);
        return c;
    }

    private static byte[] readAll(InputStream in) throws IOException {
        if (in == null) return new byte[0];
        try (InputStream stream = in) {
            java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
            byte[] buffer = new byte[16384]; int read;
            while ((read = stream.read(buffer)) >= 0) out.write(buffer, 0, read);
            return out.toByteArray();
        }
    }

    private byte[] randomBytes(int length) {
        byte[] value = new byte[length]; random.nextBytes(value); return value;
    }

    private static String hex(byte[] value) {
        StringBuilder out = new StringBuilder(value.length * 2);
        for (byte item : value) out.append(String.format(Locale.ROOT, "%02x", item & 0xff));
        return out.toString();
    }

    private static String trim(String value) { return value.length() > 400 ? value.substring(0, 400) : value; }

    /** Multipart-safe display name: control characters would break the form part headers. */
    private static String displayName(String raw) {
        StringBuilder out = new StringBuilder();
        for (int i = 0; i < raw.length(); i++) {
            char ch = raw.charAt(i);
            out.append(ch < 0x20 || ch == 0x7f ? '_' : ch);
        }
        String value = out.toString().trim();
        if (value.isEmpty() || value.equals(".") || value.equals("..")) value = "cold-" + System.currentTimeMillis() + ".bin";
        return value.length() > 200 ? value.substring(0, 200) : value;
    }

    private static long secondsToMillis(double value) { return value <= 0 ? 0 : (long) (value * 1000.0); }

    private static String time(long millis) {
        return millis <= 0 ? "" : new SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.CHINA).format(new Date(millis));
    }

    private static String size(long bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024L * 1024) return String.format(Locale.ROOT, "%.1f KB", bytes / 1024.0);
        if (bytes < 1024L * 1024 * 1024) return String.format(Locale.ROOT, "%.1f MB", bytes / 1048576.0);
        return String.format(Locale.ROOT, "%.2f GB", bytes / 1073741824.0);
    }
}
