package com.dsh.remote;

import android.app.Activity;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.ImageView;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;

public class MainActivity extends Activity {

    static int BLUE = Color.parseColor("#4D6BFE");
    static int BG = Color.parseColor("#FFFFFF");
    static int CARD = Color.parseColor("#FFFFFF");
    static int INK = Color.parseColor("#1A1A1A");
    static int MUTED = Color.parseColor("#8A8F99");
    static int LINE = Color.parseColor("#ECEEF2");
    static int SOFT = Color.parseColor("#F2F4F8");
    static int BUBBLE = Color.parseColor("#E8EDFF");
    static int PAGE = Color.parseColor("#F5F6F8");
    static final int REQ_AVATAR_IMAGE = 1005;

    FrameLayout root;
    View scrim;
    LinearLayout drawer;
    LinearLayout content;
    boolean chatOpen = false;
    String screen = "home";
    static class Nav {
        String screen, sid, title, feature, fileRoot, filePath, viewerType, viewerRoot, viewerPath, viewerName;
    }
    final java.util.Deque<Nav> navStack = new java.util.ArrayDeque<>();
    boolean navShown = false;
    boolean suppressNavPush = false;
    String currentFeatureName = "";
    String viewerType = "", viewerRoot = "", viewerPath = "", viewerName = "";

    String curProvider = "";
    String curModelId = "";
    String curEffortId = "";
    String curPermValue = "";
    org.json.JSONObject modelCatalog = null;
    org.json.JSONObject permCatalog = null;
    boolean pendingModel = false;
    boolean pendingPerm = false;
    boolean applyLastModelAfterLoad = false;
    String lastProvider = "";
    String lastModel = "";
    String lastEffort = "";
    String currentPreset = "";
    boolean userPickedMode = false;
    float fontScale = 1f;
    boolean showMemes = true;
    // 思考过程显示方式：0 始终展开 / 1 选择展开 / 2 始终不展开 / 3 不显示思考过程（仅显示:思考中）
    int thinkMode = 1;
    // 用户手动展开/收起的思考块：同一会话内历史刷新时保持状态，重开/刷新会话时清空
    final java.util.Set<String> thinkOpenKeys = new java.util.HashSet<>();
    final java.util.Set<String> thinkClosedKeys = new java.util.HashSet<>();
    boolean themeDark = false;
    String launcherIcon = "default";
    String pendingUpdateName = "";
    boolean steerWhenBusy = true;
    boolean showArchived = false;
    final java.util.Set<String> collapsedGroups = new java.util.HashSet<>();
    java.util.List<String[]> lastSessionItems;
    String lastSessionsKey = "";
    volatile long lastSessionsFetchAt = 0;
    final java.util.Map<String, String> fileRules = new java.util.HashMap<>();
    String userName = "於洪列";
    int sysTop = 0;
    int sysBottom = 0;
    String pendingFileData = null;
    EditText chatInput;
    String pendingFileName = null;
    static final int REQ_PICK_FILE = 1002;
    org.json.JSONObject presetList = null;
    TextView modelChip;
    TextView modeBtn;
    String currentMode = "模式";
    String currentSid = null;
    String currentSessionCwd = "";
    String trajectorySid = "";
    String trajectoryTitle = "";
    String statsSid = "";
    String statsTitle = "";
    String genSid = "";
    String genTitle = "";
    org.json.JSONArray generatedFiles = new org.json.JSONArray();
    String chatTitle = "";
    LinearLayout chatList;
    ScrollView chatScroll;
    TextView chatStatsBar;
    TextView chatFilesBtn;
    TextView voiceBtn;
    TextView streamThinkView;
    android.speech.SpeechRecognizer speechRecognizer;
    boolean voiceListening = false;
    boolean voiceUseServer = false;
    boolean serverRecording = false;
    boolean serverUploading = false;
    boolean pendingVoiceStart = false;
    android.media.AudioRecord voiceRecord;
    Thread voiceRecordThread;
    final java.io.ByteArrayOutputStream voicePcm = new java.io.ByteArrayOutputStream();
    long voiceSeq = 0;
    String voiceBase = "";
    String voiceHint = "发消息或语音输入";
    static final int REQ_MIC = 1006;
    int statsReqSeq = 0;
    int genReqSeq = 0;
    long lastStatsLoadAt = 0L;
    long lastGenLoadAt = 0L;
    LinearLayout sessionListBox;
    boolean autoRefresh = false;
    Thread streamThread;
    volatile boolean streamOpen = false;
    volatile HttpURLConnection streamConn;
    long lastReloadAt = 0;
    boolean chatHasMore = false;
    int chatFirstSeq = 0;
    TextView stopBtn;
    TextView streamView;
    final StringBuilder streamBuf = new StringBuilder();
    final StringBuilder reasonBuf = new StringBuilder();
    volatile boolean streamActive = false;
    final java.util.LinkedHashMap<String, String> runningTools = new java.util.LinkedHashMap<>();
    TextView toolStatusView;
    long reasonStartAt = 0;
    long lastReasonMs = 0;
    boolean reasonTickPending = false;
    final java.util.Map<String, Long> thinkMsByKey = new java.util.HashMap<>();
    volatile String connStatus = "waiting";
    TextView drawerConnStatus;
    TextView connSettingsStatus;
    String lastAssistantText = "";
    String lastUserText = "";
    String lastAssistantMsgId = "";
    String fileRoot = "C:\\Users";
    String filePath = ".";
    Runnable searchTask;
    static final int REQ_PICK_IMAGE = 1001;
    static final int REQ_CAPTURE_IMAGE = 1003;
    static final int REQ_CAPTURE_QR = 1006;
    LinearLayout pendingImagesBox;
    final java.util.List<String[]> pendingImages = new java.util.ArrayList<>();
    TextView imageChipView;
    final java.util.List<org.json.JSONObject> chatMsgs = new java.util.ArrayList<>();
    volatile boolean historyLoading = false;
    volatile boolean historyPending = false;
    volatile boolean atBottom = true;
    int chatContentH = -1;
    int chatViewportH = -1;
    String lastHistoryKey = null;
    boolean streamSyncPending = false;
    final java.util.HashSet<String> imgLoading = new java.util.HashSet<>();
    final java.util.concurrent.ExecutorService imgPool = java.util.concurrent.Executors.newFixedThreadPool(2);
    static final int HISTORY_LIMIT = 20;
    static final String TEXT_EXTS = "|txt|md|markdown|json|jsonc|json5|xml|yaml|yml|ini|cfg|conf|config|log|csv|tsv|"
            + "bat|cmd|ps1|psm1|psd1|sh|py|pyw|js|mjs|cjs|ts|jsx|tsx|java|kt|kts|c|h|hpp|hh|cc|cpp|cs|go|rs|php|rb|"
            + "sql|toml|html|htm|css|scss|sass|less|vue|svelte|properties|env|gradle|cmake|lua|pl|r|swift|dart|m|mm|"
            + "asm|s|vbs|reg|tex|bib|rst|adoc|mdx|lock|gitignore|gitattributes|editorconfig|makefile|dockerfile|";
    static final String KNOWN_OTHER_EXTS = "|pdf|doc|docx|xls|xlsx|ppt|pptx|zip|rar|7z|tar|gz|tgz|bz2|xz|apk|exe|msi|"
            + "mp3|wav|flac|m4a|ogg|mp4|mov|mkv|avi|webm|iso|bin|epub|mobi|psd|ai|fig|sketch|ttf|otf|woff|woff2|";
    static final String IMAGE_EXTS = "|jpg|jpeg|png|gif|webp|bmp|";
    static final int TEXT_RENDER_LIMIT = 4000;
    static final java.util.regex.Pattern MEME_RE =
            java.util.regex.Pattern.compile("\\[表情\\s*[:：]\\s*([^\\]]+)\\](?:\\((https?://[^\\s)]+)\\))?");
    static final int MEME_CACHE_MAX = 40;
    final java.util.LinkedHashMap<String, Bitmap> memeCache =
            new java.util.LinkedHashMap<String, Bitmap>(32, 0.75f, true) {
                @Override protected boolean removeEldestEntry(java.util.Map.Entry<String, Bitmap> e) {
                    return size() > MEME_CACHE_MAX;
                }
            };
    final java.util.HashMap<String, Long> memeFailedAt = new java.util.HashMap<>();
    String serverBase = "http://192.168.1.6:8770";
    String serverToken = "";
    String connMode = "auto";        // auto / lan / remote / bt
    String serverBaseType = "lan";
    String remoteUrl = "";
    String btUrl = "";
    String wolMac = "";
    String endpointsCache = "[]";
    final Object connLock = new Object();
    final Handler ui = new Handler(Looper.getMainLooper());
    volatile boolean screenOn = false;
    volatile int screenMonitor = -1;
    final java.util.Map<Integer, int[]> screenGeom = new java.util.HashMap<>();
    long lastMouseMoveAt = 0L;
    final java.util.concurrent.ExecutorService mousePool =
            java.util.concurrent.Executors.newSingleThreadExecutor();
    volatile boolean shellOn = false;
    volatile int screenGen = 0;
    volatile int shellGen = 0;
    volatile String currentShellKind = "cmd";
    long shellPos = 0;
    TextView permChip;

    int dp(float v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }

    GradientDrawable round(int color, float r) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(r));
        return g;
    }

    GradientDrawable roundStroke(int color, float r, int stroke) {
        GradientDrawable g = round(color, r);
        g.setStroke(dp(1), stroke);
        return g;
    }

    TextView tv(String text, float sizeSp, int color) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextSize(sizeSp * fontScale);
        t.setTextColor(color);
        return t;
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        root = new FrameLayout(this);
        root.setBackgroundColor(BG);
        setContentView(root);
        loadPrefs();
        applyLauncherIcon(launcherIcon);
        applyThemeWindow();
        startConnectivity();
        startConnMonitor();

        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        root.addView(content, new FrameLayout.LayoutParams(-1, -1));
        content.setClickable(true);
        content.setOnClickListener(v -> hideKeyboard());

        if (android.os.Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
        }
        root.setOnApplyWindowInsetsListener((v, insets) -> {
            int top = 0;
            int bottom = 0;
            if (android.os.Build.VERSION.SDK_INT >= 30) {
                android.graphics.Insets sys = insets.getInsets(android.view.WindowInsets.Type.statusBars());
                android.graphics.Insets ime = insets.getInsets(android.view.WindowInsets.Type.ime());
                android.graphics.Insets nav = insets.getInsets(android.view.WindowInsets.Type.navigationBars());
                top = sys.top;
                bottom = ime.bottom > nav.bottom ? ime.bottom : nav.bottom;
            } else {
                top = insets.getSystemWindowInsetTop();
                bottom = insets.getSystemWindowInsetBottom();
            }
            sysTop = top;
            sysBottom = bottom;
            content.setPadding(0, top, 0, bottom);
            return insets;
        });

        scrim = new View(this);
        scrim.setBackgroundColor(Color.parseColor("#66000000"));
        scrim.setVisibility(View.GONE);
        scrim.setOnClickListener(v -> closeDrawer());
        root.addView(scrim, new FrameLayout.LayoutParams(-1, -1));

        drawer = buildDrawer();
        drawer.setVisibility(View.GONE);
        root.addView(drawer, new FrameLayout.LayoutParams(dp(300), -1, Gravity.START));

        registerInstallReceiver();
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(
                    android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT,
                    () -> { if (!handleBack()) { finish(); } });
        }
        showHome();
        openLastSession();
        ui.postDelayed(() -> checkUpdate(false), 2500);
    }

    @Override
    protected void onPause() {
        super.onPause();
        stopNfcReader();
    }

    protected void onDestroy() {
        if (isFinishing()) {
            // 用户退出 App：通知电脑端清理 App 使用期间拉起的临时 shell 进程树
            // （不触碰 DSH 本体、cloudflared 隧道等核心进程）
            try {
                final String base = normBase(serverBase);
                final String token = serverToken;
                if (base != null && base.length() > 0) {
                    Thread t = new Thread(() -> {
                        HttpURLConnection c = null;
                        try {
                            c = (HttpURLConnection) new URL(base + "/api/client/exit").openConnection();
                            c.setRequestMethod("POST");
                            c.setConnectTimeout(1200);
                            c.setReadTimeout(1200);
                            c.setRequestProperty("X-Bridge-Token", token);
                            c.setRequestProperty("Content-Type", "application/json");
                            c.setDoOutput(true);
                            c.getOutputStream().write("{}".getBytes("utf-8"));
                            c.getResponseCode();
                        } catch (Exception e) {
                        } finally {
                            if (c != null) { try { c.disconnect(); } catch (Exception e) { } }
                        }
                    });
                    t.setDaemon(true);
                    t.start();
                }
            } catch (Exception e) { }
        }
        super.onDestroy();
    }

    @Override
    public boolean dispatchTouchEvent(android.view.MotionEvent ev) {
        if (ev.getActionMasked() == android.view.MotionEvent.ACTION_DOWN
                && ("chat".equals(screen) || "home".equals(screen))
                && chatInput != null && getCurrentFocus() == chatInput) {
            try {
                int[] loc = new int[2];
                chatInput.getLocationOnScreen(loc);
                android.graphics.Rect r = new android.graphics.Rect(loc[0], loc[1],
                        loc[0] + chatInput.getWidth(), loc[1] + chatInput.getHeight());
                if (!r.contains((int) ev.getRawX(), (int) ev.getRawY())) {
                    hideKeyboard();
                }
            } catch (Exception e) { }
        }
        return super.dispatchTouchEvent(ev);
    }

    boolean handleBack() {
        if (sheetView != null) {
            if (sheetBackRunnable != null) {
                Runnable r = sheetBackRunnable;
                sheetBackRunnable = null;
                r.run();
            } else {
                closeSheet();
            }
            return true;
        }
        if (drawer != null && drawer.getVisibility() == View.VISIBLE) { closeDrawer(); return true; }
        if ("chat".equals(screen)) {
            // 已有会话里点返回：打开历史会话抽屉，保持当前会话不动（不新建/不切走）
            openDrawer();
            return true;
        }
        if (!navStack.isEmpty()) {
            restoreNav(navStack.pop());
            return true;
        }
        if ("home".equals(screen)) { return false; }
        screenOn = false;
        shellOn = false;
        suppressNavPush = true;
        try {
            showHome();
        } finally {
            suppressNavPush = false;
        }
        return true;
    }

    @Override
    public void onBackPressed() {
        if (!handleBack()) { super.onBackPressed(); }
    }

    void showFullTitle(String title) {
        String msg = title == null ? "" : title;
        if ("viewer".equals(screen)) {
            String full = viewerRoot == null ? "" : viewerRoot;
            String rel = viewerPath == null ? "" : viewerPath;
            if (rel.length() == 0) { rel = viewerName == null ? "" : viewerName; }
            if (rel.length() > 0) {
                if (full.length() > 0 && !full.endsWith("\\") && !full.endsWith("/")) { full += "\\"; }
                full += rel;
            }
            msg = "文件名：\n" + (viewerName == null ? title : viewerName) + "\n\n完整路径：\n" + full;
        }
        TextView t = tv(msg, 14, INK);
        t.setTextIsSelectable(true);
        t.setPadding(dp(20), dp(12), dp(20), dp(12));
        new android.app.AlertDialog.Builder(this)
                .setTitle("完整名称")
                .setView(t)
                .setPositiveButton("关闭", null)
                .show();
    }

    LinearLayout topBar(String title, boolean chat) {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(14), dp(10), dp(14), dp(10));

        TextView menu = tv(chat ? "‹" : "≡", chat ? 26 : 22, INK);
        menu.setPadding(dp(6), 0, dp(10), 0);
        menu.setOnClickListener(v -> {
            if (chat) { handleBack(); } else { openDrawer(); }
        });
        bar.addView(menu);

        if (chat && title != null) {
            TextView t = tv(title, 17, INK);
            t.setSingleLine(true);
            t.setEllipsize(android.text.TextUtils.TruncateAt.END);
            t.setOnClickListener(v -> showFullTitle(title));
            bar.addView(t, new LinearLayout.LayoutParams(0, -2, 1f));
        } else {
            bar.addView(new View(this), new LinearLayout.LayoutParams(0, 1, 1f));
        }
        if (chat) {
            TextView drawerBtn = tv("≡", 20, INK);
            drawerBtn.setPadding(dp(8), 0, dp(8), 0);
            drawerBtn.setOnClickListener(v -> openDrawer());
            bar.addView(drawerBtn);
        }

        modeBtn = tv(currentMode, 13, MUTED);
        modeBtn.setPadding(dp(10), dp(4), dp(10), dp(4));
        modeBtn.setOnClickListener(v -> showModePicker());
        bar.addView(modeBtn);

        TextView plus = tv("＋", 22, INK);
        plus.setPadding(dp(8), 0, dp(4), dp(2));
        plus.setOnClickListener(v -> showSystemMenu());
        bar.addView(plus);
        return bar;
    }

    void showHome() {
        pushNav();
        if (voiceListening) { stopVoiceAll(); }
        screen = "home";
        content.setBackgroundColor(BG);
        chatOpen = false;
        currentSid = null;
        autoRefresh = false;
        screenOn = false;
        shellOn = false;
        stopStream();
        content.removeAllViews();
        content.addView(topBar(null, false));

        FrameLayout hero = new FrameLayout(this);
        LinearLayout center = new LinearLayout(this);
        center.setOrientation(LinearLayout.VERTICAL);
        center.setGravity(Gravity.CENTER_HORIZONTAL);

        TextView logo = tv("DSH", 18, Color.WHITE);
        logo.setTypeface(Typeface.DEFAULT_BOLD);
        logo.setGravity(Gravity.CENTER);
        logo.setBackground(round(BLUE, 26));
        center.addView(logo, new LinearLayout.LayoutParams(dp(52), dp(52)));

        TextView hi = tv("欢迎回来，随时开始吧", 22, INK);
        hi.setTypeface(Typeface.DEFAULT_BOLD);
        hi.setPadding(0, dp(14), 0, 0);
        hi.setGravity(Gravity.CENTER);
        center.addView(hi);

        hero.addView(center, new FrameLayout.LayoutParams(-1, -2, Gravity.CENTER));
        content.addView(hero, new LinearLayout.LayoutParams(-1, 0, 1f));
        content.addView(buildComposer());
        loadContext(null);
        navShown = true;
    }

    void pushNav() {
        if (suppressNavPush || !navShown) { return; }
        Nav n = new Nav();
        n.screen = screen;
        if ("chat".equals(screen)) {
            n.sid = currentSid;
            n.title = chatTitle;
        } else if ("feature".equals(screen)) {
            n.feature = currentFeatureName;
        } else if ("files".equals(screen)) {
            n.fileRoot = fileRoot;
            n.filePath = filePath;
        } else if ("viewer".equals(screen)) {
            n.viewerType = viewerType;
            n.viewerRoot = viewerRoot;
            n.viewerPath = viewerPath;
            n.viewerName = viewerName;
        } else if ("trajectory".equals(screen)) {
            n.sid = trajectorySid;
            n.title = trajectoryTitle;
        } else if ("stats".equals(screen)) {
            n.sid = statsSid;
            n.title = statsTitle;
        } else if ("genfiles".equals(screen)) {
            n.sid = genSid;
            n.title = genTitle;
        }
        navStack.push(n);
        while (navStack.size() > 30) { navStack.removeLast(); }
    }

    void restoreNav(Nav n) {
        suppressNavPush = true;
        try {
            if ("home".equals(n.screen)) {
                showHome();
            } else if ("chat".equals(n.screen)) {
                showChat(n.sid, n.title);
            } else if ("settings".equals(n.screen)) {
                openSettings();
            } else if ("connection".equals(n.screen)) {
                openConnection();
            } else if ("feature".equals(n.screen)) {
                openFeature(n.feature);
            } else if ("files".equals(n.screen)) {
                showFileBrowser(n.fileRoot, n.filePath);
            } else if ("viewer".equals(n.screen)) {
                if ("image".equals(n.viewerType)) {
                    openRemoteImage(n.viewerRoot, n.viewerPath, n.viewerName);
                } else {
                    openRemoteFile(n.viewerRoot, n.viewerPath, n.viewerName);
                }
            } else if ("trajectory".equals(n.screen)) {
                openTrajectory(n.sid, n.title);
            } else if ("stats".equals(n.screen)) {
                openStats(n.sid, n.title);
            } else if ("genfiles".equals(n.screen)) {
                openGeneratedFiles(n.sid, n.title);
            } else if ("game".equals(n.screen)) {
                openGame();
            } else if ("game2048".equals(n.screen)) {
                openGame2048();
            } else if ("fun".equals(n.screen)) {
                openFun();
            } else if ("plugins".equals(n.screen)) {
                openPlugins();
            } else {
                showHome();
            }
        } finally {
            suppressNavPush = false;
        }
    }

    void showChat(String sid, String title) {
        pushNav();
        if (voiceListening) { stopVoiceAll(); }
        screen = "chat";
        chatOpen = true;
        content.setBackgroundColor(BG);
        screenOn = false;
        shellOn = false;
        currentSid = sid;
        chatTitle = title == null ? "" : title;
        userPickedMode = false;
        streamBuf.setLength(0);
        streamActive = false;
        streamView = null;
        runningTools.clear();
        toolStatusView = null;
        lastHistoryKey = null;
        historyLoading = false;
        historyPending = false;
        thinkOpenKeys.clear();
        thinkClosedKeys.clear();
        reasonStartAt = 0;
        lastReasonMs = 0;
        reasonTickPending = false;
        thinkMsByKey.clear();
        content.removeAllViews();
        content.addView(topBar(chatTitle, true));

        chatScroll = new ScrollView(this);
        chatList = new LinearLayout(this);
        chatList.setOrientation(LinearLayout.VERTICAL);
        chatList.setPadding(dp(16), dp(8), dp(16), dp(8));
        chatScroll.addView(chatList);
        // 流式文本 setText 后的下一次 layout 才真正长高；post 的 fullScroll 可能跑在 layout 之前，
        // 所以内容长高且当前处于跟随状态时，在 layout 完成后再滚到底部（包括流式思考块、答案块）。
        chatList.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            if (b - t == ob - ot) { return; }
            if (atBottom) {
                chatScroll.post(() -> { if (atBottom) { chatScroll.fullScroll(View.FOCUS_DOWN); } });
            }
        });
        atBottom = true;
        chatContentH = -1;
        chatViewportH = -1;
        chatScroll.setOnScrollChangeListener((v, scrollX, scrollY, oldScrollX, oldScrollY) -> {
            View child = chatScroll.getChildAt(0);
            if (child == null) { return; }
            int h = child.getHeight();
            int vh = chatScroll.getHeight();
            boolean sizeChanged = h != chatContentH || vh != chatViewportH;
            chatContentH = h;
            chatViewportH = vh;
            int max = h - vh;
            if (sizeChanged) {
                // 流式内容长高 / 键盘等使视口变化也会回调 scroll，不代表用户上翻：保持原跟随状态
                if (scrollY >= max - dp(4)) { atBottom = true; }
                return;
            }
            atBottom = scrollY >= max - dp(4);
        });
        content.addView(chatScroll, new LinearLayout.LayoutParams(-1, 0, 1f));
        LinearLayout metaRow = new LinearLayout(this);
        metaRow.setOrientation(LinearLayout.HORIZONTAL);
        metaRow.setGravity(Gravity.CENTER_VERTICAL);
        metaRow.setPadding(dp(16), dp(2), dp(16), dp(5));
        chatStatsBar = tv("", 11.5f, MUTED);
        chatStatsBar.setSingleLine(true);
        chatStatsBar.setEllipsize(android.text.TextUtils.TruncateAt.END);
        chatStatsBar.setOnClickListener(v -> {
            if (currentSid != null) { openStats(currentSid, chatTitle); }
        });
        metaRow.addView(chatStatsBar, new LinearLayout.LayoutParams(0, -2, 1f));
        chatFilesBtn = tv("生成文件", 11.5f, BLUE);
        chatFilesBtn.setPadding(dp(8), 0, dp(2), 0);
        chatFilesBtn.setOnClickListener(v -> {
            if (currentSid != null) { openGeneratedFiles(currentSid, chatTitle); }
        });
        metaRow.addView(chatFilesBtn);
        content.addView(metaRow);
        content.addView(buildComposer());

        chatList.addView(tv("加载中…", 13, MUTED));
        loadHistory(2);
        loadGeneratedFiles(sid, false);
        startStream(sid);
        loadContext(() -> {
            if (applyLastModelAfterLoad) {
                applyLastModelAfterLoad = false;
                pendingModel = false;
                if (lastModel.length() > 0) { postModel(lastProvider, lastModel, lastEffort); }
            } else {
                flushPending();
            }
        });
    }

    void startStream(final String sid) {
        stopStream();
        streamOpen = true;
        lastReloadAt = 0;
        streamThread = new Thread(() -> {
            HttpURLConnection c = null;
            try {
                final String resolved = resolveEndpoint(serverBase);
                final String urlBase = resolved != null ? resolved : serverBase;
                c = (HttpURLConnection) new URL(urlBase + "/api/dsh/stream?sid=" + sid).openConnection();
                c.setRequestProperty("X-Bridge-Token", serverToken);
                c.setConnectTimeout(8000);
                c.setReadTimeout(180000);
                streamConn = c;
                if (c.getResponseCode() != 200) { throw new Exception("http " + c.getResponseCode()); }
                java.io.BufferedReader br = new java.io.BufferedReader(
                        new java.io.InputStreamReader(c.getInputStream(), "utf-8"));
                String line;
                while (streamOpen && (line = br.readLine()) != null) {
                    if (!line.startsWith("data:")) { continue; }
                    final String payload = line.substring(5).trim();
                    ui.post(() -> onStreamFrame(payload, sid));
                }
            } catch (Exception e) {
                // 流断了就退回轮询
            } finally {
                if (c != null) { c.disconnect(); }
                if (streamConn == c) { streamConn = null; }
                streamOpen = false;
            }
            if (chatOpen && sid.equals(currentSid)) {
                ui.post(() -> startAutoRefresh());
            }
        });
        streamThread.start();
    }

    void stopStream() {
        finishReasonTiming();
        streamOpen = false;
        HttpURLConnection c = streamConn;
        streamConn = null;
        if (c != null) { try { c.disconnect(); } catch (Exception e) { } }
    }

    void onStreamFrame(String payload, String sid) {
        if (!chatOpen || sid == null || !sid.equals(currentSid)) { return; }
        try {
            org.json.JSONObject o = new org.json.JSONObject(payload);
            String t = o.optString("type");
            if ("reasoning".equals(t)) {
                streamActive = true;
                if (reasonStartAt == 0) { reasonStartAt = System.currentTimeMillis(); }
                reasonBuf.append(o.optString("text"));
                scheduleStreamSync();
                return;
            }
            if ("delta".equals(t)) {
                streamActive = true;
                finishReasonTiming();
                streamBuf.append(o.optString("text"));
                scheduleStreamSync();
                return;
            }
            if ("stream".equals(t)) {
                String st = o.optString("state");
                finishReasonTiming();
                if ("end".equals(st)) {
                    streamActive = false;
                    streamBuf.setLength(0);
                    reasonBuf.setLength(0);
                } else {
                    streamActive = true;
                    streamBuf.setLength(0);
                    reasonBuf.setLength(0);
                    reasonStartAt = 0;
                    lastReasonMs = 0;
                }
                scheduleStreamSync();
                return;
            }
            if ("event".equals(t)) {
                org.json.JSONObject ev = o.optJSONObject("event");
                String et = ev == null ? "" : ev.optString("type");
                if ("turn/start".equals(et)) {
                    reasonStartAt = 0;
                    lastReasonMs = 0;
                    pendingImages.clear();
                    pendingFileData = null;
                    pendingFileName = null;
                    updateImageChip();
                    runningTools.clear();
                    refreshToolStatusView(false);
                    if (stopBtn != null) { stopBtn.setVisibility(View.VISIBLE); }
                }
                if ("turn/end".equals(et)) {
                    finishReasonTiming();
                    if (stopBtn != null) { stopBtn.setVisibility(View.GONE); }
                    runningTools.clear();
                    refreshToolStatusView(false);
                }
                if ("tool/call".equals(et)) {
                    org.json.JSONObject td = ev.optJSONObject("data");
                    if (td != null) {
                        String tid = td.optString("callId");
                        String tname = td.optString("name");
                        if (tname.length() == 0) { tname = "tool"; }
                        if (tid.length() == 0) { tid = tname + "#" + System.nanoTime(); }
                        runningTools.put(tid, runningToolLabel(tname, td.optString("arguments")));
                        refreshToolStatusView(true);
                    }
                }
                if ("tool/result".equals(et)) {
                    org.json.JSONObject td = ev.optJSONObject("data");
                    String tid = "";
                    if (td != null) {
                        org.json.JSONObject msg = td.optJSONObject("message");
                        if (msg != null) { tid = msg.optString("toolCallId"); }
                    }
                    if (tid.length() > 0) { runningTools.remove(tid); }
                    else if (runningTools.size() <= 1) { runningTools.clear(); }
                    refreshToolStatusView(false);
                }
                if ("assistant/message".equals(et)) {
                    finishReasonTiming();
                    streamActive = false;
                    streamBuf.setLength(0);
                    streamView = null;
                }
                if ("user/message".equals(et) || "assistant/message".equals(et)
                        || "turn/end".equals(et)) {
                    long now = System.currentTimeMillis();
                    if (now - lastReloadAt >= 600) {
                        lastReloadAt = now;
                        loadHistory(1);
                    }
                }
            }
        } catch (Exception e) { }
    }

    void pickFile() {
        try {
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_GET_CONTENT);
            i.setType("*/*");
            i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
            startActivityForResult(android.content.Intent.createChooser(i, "选择文件"), REQ_PICK_FILE);
        } catch (Exception e) {
            android.widget.Toast.makeText(this, "打不开文件选择器", android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    void pickImage() {
        try {
            // 调系统相册/图片 App，而不是通用文件管理器；Android 13+ 用系统照片选择器支持多选
            if (android.os.Build.VERSION.SDK_INT >= 33) {
                android.content.Intent i = new android.content.Intent(android.provider.MediaStore.ACTION_PICK_IMAGES);
                i.setType("image/*");
                i.putExtra(android.content.Intent.EXTRA_ALLOW_MULTIPLE, true);
                i.putExtra(android.provider.MediaStore.EXTRA_PICK_IMAGES_MAX, 10);
                startActivityForResult(i, REQ_PICK_IMAGE);
                return;
            }
        } catch (Exception e) { }
        try {
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_PICK);
            i.setDataAndType(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, "image/*");
            startActivityForResult(i, REQ_PICK_IMAGE);
        } catch (Exception e) {
            try {
                android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_GET_CONTENT);
                i.setType("image/*");
                i.putExtra(android.content.Intent.EXTRA_ALLOW_MULTIPLE, true);
                i.addCategory(android.content.Intent.CATEGORY_OPENABLE);
                startActivityForResult(android.content.Intent.createChooser(i, "选择图片"), REQ_PICK_IMAGE);
            } catch (Exception e2) {
                toastMsg("打不开相册：" + e2.getMessage());
            }
        }
    }

    void takePhoto() {
        try {
            java.io.File f = CameraProvider.captureFile(this);
            if (f.exists()) { f.delete(); }
            android.net.Uri uri = CameraProvider.captureUri();
            android.content.Intent i = new android.content.Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
            i.putExtra(android.provider.MediaStore.EXTRA_OUTPUT, uri);
            i.addFlags(android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.setClipData(android.content.ClipData.newRawUri("image", uri));
            startActivityForResult(i, REQ_CAPTURE_IMAGE);
        } catch (Exception e) {
            toastMsg("打不开相机：" + e.getMessage());
        }
    }

    void scanQrForPairing() {
        try {
            java.io.File f = CameraProvider.captureFile(this);
            if (f.exists()) { f.delete(); }
            android.net.Uri uri = CameraProvider.captureUri();
            android.content.Intent i = new android.content.Intent(android.provider.MediaStore.ACTION_IMAGE_CAPTURE);
            i.putExtra(android.provider.MediaStore.EXTRA_OUTPUT, uri);
            i.addFlags(android.content.Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                    | android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
            i.setClipData(android.content.ClipData.newRawUri("qr", uri));
            startActivityForResult(i, REQ_CAPTURE_QR);
        } catch (Exception e) {
            toastMsg("打不开相机：" + e.getMessage());
        }
    }

    String decodeQrBitmap(Bitmap bm) {
        if (bm == null) { return null; }
        java.util.Map<com.google.zxing.DecodeHintType, Object> hints =
                new java.util.HashMap<com.google.zxing.DecodeHintType, Object>();
        hints.put(com.google.zxing.DecodeHintType.TRY_HARDER, Boolean.TRUE);
        hints.put(com.google.zxing.DecodeHintType.POSSIBLE_FORMATS,
                java.util.Collections.singletonList(com.google.zxing.BarcodeFormat.QR_CODE));
        for (int deg = 0; deg < 360; deg += 90) {
            Bitmap candidate = bm;
            try {
                if (deg != 0) {
                    android.graphics.Matrix m = new android.graphics.Matrix();
                    m.postRotate(deg);
                    candidate = Bitmap.createBitmap(bm, 0, 0, bm.getWidth(), bm.getHeight(), m, true);
                }
                int w = candidate.getWidth();
                int h = candidate.getHeight();
                int[] pixels = new int[w * h];
                candidate.getPixels(pixels, 0, w, 0, 0, w, h);
                com.google.zxing.RGBLuminanceSource source =
                        new com.google.zxing.RGBLuminanceSource(w, h, pixels);
                com.google.zxing.BinaryBitmap binary =
                        new com.google.zxing.BinaryBitmap(new com.google.zxing.common.HybridBinarizer(source));
                com.google.zxing.MultiFormatReader reader = new com.google.zxing.MultiFormatReader();
                reader.setHints(hints);
                try {
                    com.google.zxing.Result result = reader.decodeWithState(binary);
                    if (result != null) { return result.getText(); }
                } catch (Exception e) {
                } finally {
                    reader.reset();
                }
            } catch (Exception e) {
            } finally {
                if (candidate != null && candidate != bm) { candidate.recycle(); }
            }
        }
        return null;
    }

    void handlePairPayload(String raw) {
        if (raw == null || raw.trim().length() == 0) {
            toastMsg("没有识别到配对内容");
            return;
        }
        try {
            org.json.JSONObject o = new org.json.JSONObject(raw);
            if (!"dsh-remote-pair".equals(o.optString("type", ""))) {
                toastMsg("这不是 DSH Remote 配对内容");
                return;
            }
            String tok = o.optString("token", "").trim();
            org.json.JSONArray arr = o.optJSONArray("servers");
            if (tok.length() == 0 || arr == null || arr.length() == 0) {
                toastMsg("配对内容不完整");
                return;
            }
            java.util.List<String> urls = new java.util.ArrayList<>();
            for (int i = 0; i < arr.length(); i++) {
                String u = normBase(arr.optString(i, ""));
                if (u.length() > 0 && !urls.contains(u)) { urls.add(u); }
            }
            if (urls.isEmpty()) {
                toastMsg("配对二维码没有可用服务器地址");
                return;
            }
            String first = urls.get(0);
            String remote = "";
            for (int i = urls.size() - 1; i >= 0; i--) {
                if (urls.get(i).startsWith("https://")) { remote = urls.get(i); break; }
            }
            if (remote.length() == 0 && urls.size() > 1 && !urls.get(1).equals(first)) {
                remote = urls.get(1);
            }
            serverBase = first;
            serverBaseType = first.startsWith("https://") ? "remote" : "lan";
            remoteUrl = remote;
            serverToken = tok;
            connMode = "auto";
            savePrefs();
            hideKeyboard();
            openConnection();
            toastMsg("已填入配对信息，正在测试连接");
            testConnection();
        } catch (Exception e) {
            toastMsg("配对内容解析失败：" + e.getMessage());
        }
    }

    // ---------- NFC 一贴连接（读取/写入 NDEF 标签） ----------
    boolean nfcWriteMode = false;

    void showNfcMenu() {
        new android.app.AlertDialog.Builder(this)
                .setTitle("NFC 一贴连接")
                .setItems(new String[]{ "读取标签并连接", "把当前连接写入标签" }, (d, which) -> {
                    if (which == 0) { startNfcReader(false); } else { startNfcReader(true); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    String buildPairJson() {
        try {
            org.json.JSONArray servers = new org.json.JSONArray();
            String base = normBase(serverBase);
            if (base.length() > 0) { servers.put(base); }
            String rem = normBase(remoteUrl);
            if (rem.length() > 0 && !rem.equals(base)) { servers.put(rem); }
            org.json.JSONObject o = new org.json.JSONObject();
            o.put("type", "dsh-remote-pair");
            o.put("v", 1);
            o.put("token", serverToken == null ? "" : serverToken);
            o.put("servers", servers);
            return o.toString();
        } catch (Exception e) {
            return null;
        }
    }

    void startNfcReader(boolean writeMode) {
        android.nfc.NfcAdapter adapter = android.nfc.NfcAdapter.getDefaultAdapter(this);
        if (adapter == null) {
            toastMsg("这台手机不支持 NFC");
            return;
        }
        if (writeMode && (serverBase == null || serverBase.trim().length() == 0
                || serverToken == null || serverToken.trim().length() == 0)) {
            toastMsg("请先连接电脑，再把连接信息写入标签");
            return;
        }
        nfcWriteMode = writeMode;
        adapter.enableReaderMode(this, new android.nfc.NfcAdapter.ReaderCallback() {
            @Override
            public void onTagDiscovered(android.nfc.Tag tag) {
                onNfcTag(tag);
            }
        }, android.nfc.NfcAdapter.FLAG_READER_NFC_A | android.nfc.NfcAdapter.FLAG_READER_NFC_B
                | android.nfc.NfcAdapter.FLAG_READER_NFC_F | android.nfc.NfcAdapter.FLAG_READER_NFC_V, null);
        toastMsg(writeMode ? "请把可写的 NFC 标签贴到手机背部" : "请把 DSH Remote 配对标签贴到手机背部");
    }

    void stopNfcReader() {
        try {
            android.nfc.NfcAdapter adapter = android.nfc.NfcAdapter.getDefaultAdapter(this);
            if (adapter != null) { adapter.disableReaderMode(this); }
        } catch (Exception e) { }
    }

    void onNfcTag(android.nfc.Tag tag) {
        if (nfcWriteMode) {
            writePairToTag(tag);
        } else {
            readPairFromTag(tag);
        }
    }

    void readPairFromTag(android.nfc.Tag tag) {
        try {
            android.nfc.tech.Ndef ndef = android.nfc.tech.Ndef.get(tag);
            String json = null;
            if (ndef != null) {
                ndef.connect();
                android.nfc.NdefMessage msg = ndef.getNdefMessage();
                if (msg != null) {
                    for (android.nfc.NdefRecord rec : msg.getRecords()) {
                        String type = new String(rec.getType(), "US-ASCII");
                        if (rec.getTnf() == android.nfc.NdefRecord.TNF_MIME_MEDIA
                                && "application/dsh-remote.pair".equals(type)) {
                            json = new String(rec.getPayload(), "UTF-8");
                            break;
                        }
                        if (rec.getTnf() == android.nfc.NdefRecord.TNF_WELL_KNOWN
                                && java.util.Arrays.equals(rec.getType(), android.nfc.NdefRecord.RTD_TEXT)) {
                            json = new String(rec.getPayload(), "UTF-8").substring(3);
                            break;
                        }
                    }
                }
                ndef.close();
            }
            stopNfcReader();
            if (json == null || json.trim().length() == 0) {
                toastMsg("这个标签里没有 DSH Remote 配对信息");
                return;
            }
            handlePairPayload(json);
        } catch (Exception e) {
            stopNfcReader();
            toastMsg("读取 NFC 标签失败：" + e.getMessage());
        }
    }

    void writePairToTag(android.nfc.Tag tag) {
        try {
            String json = buildPairJson();
            if (json == null) {
                stopNfcReader();
                toastMsg("生成配对内容失败");
                return;
            }
            android.nfc.NdefRecord rec = android.nfc.NdefRecord.createMime(
                    "application/dsh-remote.pair", json.getBytes("UTF-8"));
            android.nfc.NdefMessage msg = new android.nfc.NdefMessage(rec);
            android.nfc.tech.Ndef ndef = android.nfc.tech.Ndef.get(tag);
            if (ndef != null) {
                ndef.connect();
                ndef.writeNdefMessage(msg);
                ndef.close();
            } else {
                android.nfc.tech.NdefFormatable fmt = android.nfc.tech.NdefFormatable.get(tag);
                if (fmt == null) {
                    stopNfcReader();
                    toastMsg("这个标签不支持写入 NDEF");
                    return;
                }
                fmt.connect();
                fmt.format(msg);
                fmt.close();
            }
            stopNfcReader();
            toastMsg("已写入标签，以后一贴就能连接");
        } catch (Exception e) {
            stopNfcReader();
            toastMsg("写入 NFC 标签失败：" + e.getMessage());
        }
    }

    void setPendingImageBitmap(Bitmap bm) {
        if (bm == null) { return; }
        if (pendingImages.size() >= 9) { toastMsg("最多一次发送 9 张图片"); return; }
        int w = bm.getWidth();
        int h = bm.getHeight();
        int max = 1280;
        if (w > max || h > max) {
            float k = Math.min(max / (float) w, max / (float) h);
            bm = Bitmap.createScaledBitmap(bm, Math.max(1, (int) (w * k)), Math.max(1, (int) (h * k)), true);
        }
        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
        bm.compress(Bitmap.CompressFormat.JPEG, 80, bo);
        pendingImages.add(new String[]{
                android.util.Base64.encodeToString(bo.toByteArray(), android.util.Base64.NO_WRAP), "image/jpeg" });
        updateImageChip();
    }

    @Override
    protected void onActivityResult(int req, int res, android.content.Intent data) {
        super.onActivityResult(req, res, data);
        if (res != RESULT_OK) { return; }
        if (req == REQ_AVATAR_IMAGE) {
            try {
                if (data == null || data.getData() == null) { return; }
                InputStream in = getContentResolver().openInputStream(data.getData());
                Bitmap bm = BitmapFactory.decodeStream(in);
                if (in != null) { in.close(); }
                if (bm == null) { return; }
                int side = Math.min(bm.getWidth(), bm.getHeight());
                Bitmap sq = Bitmap.createBitmap(bm, (bm.getWidth() - side) / 2, (bm.getHeight() - side) / 2, side, side);
                Bitmap out = Bitmap.createScaledBitmap(sq, 512, 512, true);
                java.io.FileOutputStream fos = new java.io.FileOutputStream(avatarFile());
                out.compress(Bitmap.CompressFormat.PNG, 100, fos);
                fos.close();
                refreshDrawer();
                refreshStylePage();
                toastMsg("头像已更换");
            } catch (Exception e) {
                toastMsg("换头像失败：" + e.getMessage());
            }
            return;
        }
        if (req == REQ_CAPTURE_QR) {
            try {
                java.io.File f = CameraProvider.captureFile(this);
                if (!f.exists() || f.length() == 0) { toastMsg("没有拍到二维码"); return; }
                Bitmap bm = BitmapFactory.decodeFile(f.getAbsolutePath());
                String qr = decodeQrBitmap(bm);
                if (qr == null) { toastMsg("没识别到二维码，请对准电脑屏幕重拍"); return; }
                handlePairPayload(qr);
            } catch (Exception e) {
                toastMsg("二维码识别失败：" + e.getMessage());
            }
            return;
        }
        if (req == REQ_CAPTURE_IMAGE) {
            try {
                java.io.File f = CameraProvider.captureFile(this);
                if (!f.exists() || f.length() == 0) { toastMsg("没有拍到照片"); return; }
                Bitmap bm = BitmapFactory.decodeFile(f.getAbsolutePath());
                setPendingImageBitmap(bm);
            } catch (Exception e) {
                toastMsg("读图失败：" + e.getMessage());
            }
            return;
        }
        if (req == REQ_PICK_IMAGE) {
            try {
                if (data == null) { return; }
                android.content.ClipData clip = data.getClipData();
                if (clip != null && clip.getItemCount() > 0) {
                    for (int i = 0; i < clip.getItemCount(); i++) {
                        android.net.Uri u = clip.getItemAt(i).getUri();
                        if (u == null) { continue; }
                        InputStream in = getContentResolver().openInputStream(u);
                        Bitmap bm = BitmapFactory.decodeStream(in);
                        if (in != null) { in.close(); }
                        setPendingImageBitmap(bm);
                    }
                } else if (data.getData() != null) {
                    InputStream in = getContentResolver().openInputStream(data.getData());
                    Bitmap bm = BitmapFactory.decodeStream(in);
                    if (in != null) { in.close(); }
                    setPendingImageBitmap(bm);
                }
            } catch (Exception e) {
                toastMsg("读图失败：" + e.getMessage());
            }
            return;
        }
        if (data == null || data.getData() == null) { return; }
        if (req == REQ_PICK_FILE) {
            try {
                InputStream in = getContentResolver().openInputStream(data.getData());
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[16384];
                int n;
                while ((n = in.read(buf)) > 0) {
                    bo.write(buf, 0, n);
                    if (bo.size() > 6 * 1024 * 1024) {
                        in.close();
                        android.widget.Toast.makeText(this, "文件太大（上限 6MB）", android.widget.Toast.LENGTH_LONG).show();
                        return;
                    }
                }
                in.close();
                String name = data.getData().getLastPathSegment();
                if (name == null) { name = "file.bin"; }
                int slash = name.lastIndexOf('/');
                if (slash >= 0) { name = name.substring(slash + 1); }
                pendingFileData = android.util.Base64.encodeToString(bo.toByteArray(), android.util.Base64.NO_WRAP);
                pendingFileName = name;
                updateImageChip();
            } catch (Exception e) {
                android.widget.Toast.makeText(this, "读文件失败：" + e.getMessage(), android.widget.Toast.LENGTH_SHORT).show();
            }
            return;
        }
    }

    void updateImageChip() {
        if (imageChipView == null) { return; }
        StringBuilder sb = new StringBuilder();
        if (!pendingImages.isEmpty()) {
            sb.append("已选 ").append(pendingImages.size()).append(" 张图片");
        }
        if (pendingFileData != null) {
            if (sb.length() > 0) { sb.append(" + "); }
            sb.append("已选文件：").append(pendingFileName == null ? "" : pendingFileName);
        }
        if (sb.length() == 0) {
            imageChipView.setVisibility(View.GONE);
        } else {
            imageChipView.setVisibility(View.VISIBLE);
            imageChipView.setText(sb + "  ·  点击取消");
        }
        if (pendingImagesBox != null) {
            pendingImagesBox.removeAllViews();
            if (pendingImages.isEmpty()) {
                pendingImagesBox.setVisibility(View.GONE);
            } else {
                pendingImagesBox.setVisibility(View.VISIBLE);
                for (int idx = 0; idx < pendingImages.size(); idx++) {
                    final int removeIdx = idx;
                    String[] im = pendingImages.get(idx);
                    ImageView iv = new ImageView(this);
                    iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
                    try {
                        byte[] bytes = android.util.Base64.decode(im[0], android.util.Base64.DEFAULT);
                        Bitmap bmp = BitmapFactory.decodeByteArray(bytes, 0, bytes.length);
                        iv.setImageBitmap(bmp);
                    } catch (Exception e) { }
                    iv.setOnClickListener(v -> {
                        if (removeIdx < pendingImages.size()) { pendingImages.remove(removeIdx); }
                        updateImageChip();
                    });
                    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(dp(64), dp(64));
                    lp.rightMargin = dp(8);
                    pendingImagesBox.addView(iv, lp);
                }
            }
        }
    }

    void openCurrentWorkspaceFiles() {
        final String sid = currentSid;
        if (sid == null) {
            showFileBrowser(currentSessionCwd != null && currentSessionCwd.length() > 0 ? currentSessionCwd : fileRoot, ".");
            return;
        }
        if (currentSessionCwd != null && currentSessionCwd.length() > 0) {
            showFileBrowser(currentSessionCwd, ".");
            return;
        }
        new Thread(() -> {
            String res = httpGet("/api/dsh/sessions?limit=200");
            String cwd = "";
            try {
                org.json.JSONArray arr = new org.json.JSONObject(res == null ? "{}" : res).optJSONArray("sessions");
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject o = arr.getJSONObject(i);
                        if (sid.equals(o.optString("id"))) { cwd = o.optString("cwd"); break; }
                    }
                }
            } catch (Exception e) { }
            final String found = cwd == null ? "" : cwd;
            final String root = found.length() > 0 ? found
                    : (currentSessionCwd != null && currentSessionCwd.length() > 0 ? currentSessionCwd : fileRoot);
            ui.post(() -> {
                if (found.length() > 0) { currentSessionCwd = found; }
                showFileBrowser(root, ".");
            });
        }).start();
    }

    void showFileBrowser(final String root, final String path) {
        pushNav();
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screen = "files";
        fileRoot = root;
        filePath = path;
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("电脑文件", true));

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(16), 0, dp(16), dp(8));
        TextView up = tv("↑ 上一级", 13, BLUE);
        up.setOnClickListener(v -> {
            if (path.length() > 0 && !path.equals(".")) {
                int i = path.lastIndexOf('/');
                showFileBrowser(root, i <= 0 ? "." : path.substring(0, i));
                return;
            }
            // 已经在当前根目录：继续往上级目录（直到盘符根）
            String parent = parentPathOf(root);
            if (parent != null) {
                showFileBrowser(parent, ".");
            } else {
                toastMsg("已经是最高级目录");
            }
        });
        bar.addView(up);
        TextView refresh = tv(" 刷新", 13, BLUE);
        refresh.setOnClickListener(v -> {
            boolean old = suppressNavPush;
            suppressNavPush = true;
            try {
                showFileBrowser(root, path);
            } finally {
                suppressNavPush = old;
            }
        });
        bar.addView(refresh);
        final String displayedPath = path.equals(".") ? root : root + "\\" + path.replace("/", "\\");
        TextView pth = tv("  " + displayedPath, 12.5f, MUTED);
        pth.setSingleLine(true);
        pth.setEllipsize(android.text.TextUtils.TruncateAt.START);
        pth.setOnClickListener(v -> {
            TextView d = tv(displayedPath, 14, INK);
            d.setTextIsSelectable(true);
            d.setPadding(dp(20), dp(12), dp(20), dp(12));
            new android.app.AlertDialog.Builder(this)
                    .setTitle("完整路径")
                    .setView(d)
                    .setPositiveButton("关闭", null)
                    .show();
        });
        bar.addView(pth, new LinearLayout.LayoutParams(0, -2, 1f));
        content.addView(bar);

        LinearLayout locateRow = new LinearLayout(this);
        locateRow.setOrientation(LinearLayout.HORIZONTAL);
        locateRow.setGravity(Gravity.CENTER_VERTICAL);
        locateRow.setPadding(dp(16), 0, dp(16), dp(8));
        final EditText pathInput = new EditText(this);
        pathInput.setHint("输入文件夹或文件路径定位，如 C:\\Users\\你的用户名\\Desktop 或 子目录名");
        pathInput.setHintTextColor(Color.parseColor("#B4B8C0"));
        pathInput.setTextSize(13.5f * fontScale);
        pathInput.setTextColor(INK);
        pathInput.setSingleLine(true);
        pathInput.setBackground(roundStroke(CARD, 12, LINE));
        pathInput.setPadding(dp(12), dp(9), dp(12), dp(9));
        locateRow.addView(pathInput, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView go = tv("前往", 13, Color.WHITE);
        go.setGravity(Gravity.CENTER);
        go.setBackground(round(BLUE, 12));
        go.setPadding(dp(12), dp(10), dp(12), dp(10));
        LinearLayout.LayoutParams goLp = new LinearLayout.LayoutParams(-2, -2);
        goLp.leftMargin = dp(8);
        locateRow.addView(go, goLp);
        Runnable doLocate = () -> locateFileEntry(root, path, pathInput.getText().toString());
        go.setOnClickListener(v -> doLocate.run());
        pathInput.setOnEditorActionListener((v, actionId, event) -> { doLocate.run(); return true; });
        content.addView(locateRow);

        final LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(16), 0, dp(16), dp(16));
        list.addView(tv("加载中…", 13, MUTED));
        ScrollView sv = new ScrollView(this);
        sv.addView(list);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        new Thread(() -> {
            final String res = httpGet("/api/files/list?root=" + android.net.Uri.encode(root)
                    + "&path=" + android.net.Uri.encode(path));
            ui.post(() -> {
                list.removeAllViews();
                if (res == null) { list.addView(tv("连接失败", 13, MUTED)); return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        list.addView(tv("读取失败：" + o.optString("error"), 13, MUTED));
                        return;
                    }
                    org.json.JSONArray arr = o.optJSONArray("entries");
                    if (arr == null || arr.length() == 0) { list.addView(tv("空目录", 13, MUTED)); return; }
                    java.util.List<org.json.JSONObject> dirs = new java.util.ArrayList<>();
                    java.util.List<org.json.JSONObject> files = new java.util.ArrayList<>();
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject e = arr.getJSONObject(i);
                        if ("directory".equals(e.optString("type")) || "dir".equals(e.optString("type"))) {
                            dirs.add(e);
                        } else {
                            files.add(e);
                        }
                    }
                    java.util.List<org.json.JSONObject> all = new java.util.ArrayList<>();
                    all.addAll(dirs);
                    all.addAll(files);
                    for (int i = 0; i < all.size(); i++) {
                        org.json.JSONObject e = all.get(i);
                        final String name = e.optString("name");
                        boolean isDir = "directory".equals(e.optString("type")) || "dir".equals(e.optString("type"));
                        LinearLayout row = new LinearLayout(this);
                        row.setOrientation(LinearLayout.HORIZONTAL);
                        row.setGravity(Gravity.CENTER_VERTICAL);
                        row.setPadding(dp(4), dp(14), dp(4), dp(14));
                        row.addView(tv(isDir ? name + "/" : name, 15, isDir ? BLUE : INK),
                                new LinearLayout.LayoutParams(0, -2, 1f));
                        long size = e.optLong("size", -1);
                        row.addView(tv(isDir ? "" : (size < 0 ? "" : humanSize(size)), 12.5f, MUTED));
                        final String child = path.equals(".") ? name : path + "/" + name;
                        row.setOnClickListener(v -> {
                            if (isDir) { showFileBrowser(root, child); }
                            else { openFileWithRules(root, child, name); }
                        });
                        row.setOnLongClickListener(v -> {
                            String fullPath = root + (root.endsWith("\\") || root.endsWith("/") ? "" : "\\")
                                    + child.replace("/", "\\");
                            TextView d = tv("文件名：\n" + name + "\n\n完整路径：\n" + fullPath, 14, INK);
                            d.setTextIsSelectable(true);
                            d.setPadding(dp(20), dp(12), dp(20), dp(12));
                            new android.app.AlertDialog.Builder(this)
                                    .setTitle("文件信息")
                                    .setView(d)
                                    .setPositiveButton("关闭", null)
                                    .show();
                            return true;
                        });
                        list.addView(row);
                    }
                } catch (Exception ex) {
                    list.addView(tv("解析失败：" + ex.getMessage(), 13, MUTED));
                }
            });
        }).start();
    }

    void locateFileEntry(final String root, final String curPath, final String input) {
        String q = input == null ? "" : input.trim();
        if (q.length() == 0) { toastMsg("请输入文件夹或文件路径"); return; }
        boolean absolute = (q.length() >= 2 && q.charAt(1) == ':') || q.startsWith("/") || q.startsWith("\\\\");
        String full;
        if (absolute) {
            full = q;
        } else {
            String base = root;
            if (curPath != null && curPath.length() > 0 && !curPath.equals(".")) {
                base = base + (base.endsWith("\\") || base.endsWith("/") ? "" : "\\") + curPath.replace("/", "\\");
            }
            full = base + (base.endsWith("\\") || base.endsWith("/") ? "" : "\\") + q;
        }
        final String fullPath = full;
        new Thread(() -> {
            final String res = httpGet("/api/files/stat?path=" + android.net.Uri.encode(fullPath));
            ui.post(() -> {
                if (res == null) { toastMsg("定位失败：连不上电脑端"); return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) { toastMsg("路径不存在：" + fullPath); return; }
                    String abs = o.optString("path", fullPath);
                    String type = o.optString("type");
                    if ("directory".equals(type)) {
                        showFileBrowser(abs, ".");
                    } else {
                        int sep = Math.max(abs.lastIndexOf('\\'), abs.lastIndexOf('/'));
                        String name = sep >= 0 ? abs.substring(sep + 1) : abs;
                        String parent = sep > 0 ? abs.substring(0, sep) : abs;
                        if (parent.length() == 2 && parent.charAt(1) == ':') { parent = parent + "\\"; }
                        fileRoot = parent;
                        filePath = ".";
                        openFileWithRules(parent, name, name);
                    }
                } catch (Exception e) { toastMsg("定位失败：" + e.getMessage()); }
            });
        }).start();
    }

    String humanSize(long n) {
        if (n < 1024) return n + " B";
        if (n < 1024 * 1024) return (n / 1024) + " KB";
        return String.format("%.1f MB", n / 1048576.0);
    }

    /** 取上一级目录。Android 的 File 只把 '/' 当分隔符，Windows 路径的 '\\' 会被当成普通字符，
     *  导致 getParentFile() 总是 null（表现为点“上一级”提示已经是最高级目录），所以按字符串自行拆分。 */
    static String parentPathOf(String p) {
        if (p == null) { return null; }
        String s = p;
        while (s.length() > 1 && (s.endsWith("\\") || s.endsWith("/"))) {
            s = s.substring(0, s.length() - 1);
        }
        int i = Math.max(s.lastIndexOf('\\'), s.lastIndexOf('/'));
        if (i < 0) { return null; }
        String parent = s.substring(0, i);
        if (parent.length() == 0) { return null; }
        if (parent.length() == 2 && parent.charAt(1) == ':') { return parent + "\\"; }
        return parent;
    }

    void openRemoteFile(final String root, final String path, final String name) {
        pushNav();
        screen = "viewer";
        viewerType = "text";
        viewerRoot = root;
        viewerPath = path;
        viewerName = name;
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar(name, true));
        final TextView body = tv("加载中…", 13.5f, INK);
        body.setLineSpacing(dp(5), 1f);
        body.setPadding(dp(16), dp(8), dp(16), dp(16));
        body.setTextIsSelectable(true);
        ScrollView sv = new ScrollView(this);
        sv.addView(body);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));
        new Thread(() -> {
            final String res = httpGet("/api/files/read?root=" + android.net.Uri.encode(root)
                    + "&path=" + android.net.Uri.encode(path));
            ui.post(() -> {
                if (res == null) { body.setText("连接失败"); return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) { body.setText("读取失败：" + o.optString("error")); return; }
                    body.setText(o.optString("text"));
                } catch (Exception e) { body.setText("解析失败"); }
            });
        }).start();
    }

    boolean isImageName(String name) {
        if (name == null) { return false; }
        String n = name.toLowerCase();
        return n.endsWith(".jpg") || n.endsWith(".jpeg") || n.endsWith(".png")
                || n.endsWith(".gif") || n.endsWith(".webp") || n.endsWith(".bmp");
    }

    void openRemoteImage(final String root, final String path, final String name) {
        pushNav();
        screen = "viewer";
        viewerType = "image";
        viewerRoot = root;
        viewerPath = path;
        viewerName = name;
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar(name, true));
        final ZoomImageView img = new ZoomImageView(this);
        img.setBackgroundColor(Color.parseColor("#101114"));
        final TextView err = tv("图片加载中…", 14, Color.parseColor("#D8DEE9"));
        err.setGravity(Gravity.CENTER);
        FrameLayout box = new FrameLayout(this);
        box.setBackgroundColor(Color.parseColor("#101114"));
        box.setClipChildren(true);
        box.addView(img, new FrameLayout.LayoutParams(-1, -1));
        box.addView(err, new FrameLayout.LayoutParams(-1, -1));
        content.addView(box, new LinearLayout.LayoutParams(-1, 0, 1f));
        TextView hint = tv("双指缩放 · 拖动平移 · 双击切换缩放", 12.5f, MUTED);
        hint.setPadding(dp(16), dp(8), dp(16), dp(10));
        content.addView(hint);
        new Thread(() -> {
            final byte[] data = httpGetBytes("/api/files/raw?root=" + android.net.Uri.encode(root)
                    + "&path=" + android.net.Uri.encode(path));
            final Bitmap bmp = data == null ? null : BitmapFactory.decodeByteArray(data, 0, data.length);
            ui.post(() -> {
                if (bmp != null) {
                    err.setVisibility(View.GONE);
                    img.setImageBitmap(bmp);
                } else {
                    err.setText("图片读取失败或格式不支持");
                }
            });
        }).start();
    }

    String pendingSpeak = null;
    android.speech.tts.TextToSpeech tts;

    void speak(String text) {
        if (text == null || text.trim().length() == 0) { return; }
        try {
            if (tts != null) {
                tts.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "dsh");
                return;
            }
            pendingSpeak = text;
            tts = new android.speech.tts.TextToSpeech(this, new android.speech.tts.TextToSpeech.OnInitListener() {
                public void onInit(int status) {
                    if (status != android.speech.tts.TextToSpeech.SUCCESS) {
                        tts = null;
                        android.widget.Toast.makeText(MainActivity.this, "这个设备没有语音引擎",
                                android.widget.Toast.LENGTH_SHORT).show();
                        return;
                    }
                    try { tts.setLanguage(java.util.Locale.CHINA); } catch (Exception e) { }
                    if (pendingSpeak != null) {
                        tts.speak(pendingSpeak, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "dsh");
                    }
                }
            });
        } catch (Exception e) {
            android.widget.Toast.makeText(this, "朗读不可用", android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_MIC) {
            boolean granted = grantResults.length > 0
                    && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED;
            boolean want = pendingVoiceStart;
            pendingVoiceStart = false;
            if (granted) {
                if (want) { startVoiceAfterPermission(); }
            } else {
                toastMsg("需要麦克风权限才能语音输入");
            }
        }
    }

    void toggleVoiceInput() {
        if (voiceListening) {
            if (serverRecording) { stopServerVoiceRecording(); return; }
            if (serverUploading) { toastMsg("正在识别，请稍等"); return; }
            finishVoiceInput();
            return;
        }
        if (chatInput == null || !"chat".equals(screen)) { toastMsg("请先进入聊天输入框"); return; }
        if (checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            pendingVoiceStart = true;
            requestPermissions(new String[]{ android.Manifest.permission.RECORD_AUDIO }, REQ_MIC);
            return;
        }
        startVoiceAfterPermission();
    }

    void startVoiceAfterPermission() {
        if (chatInput == null || !"chat".equals(screen) || voiceListening) { return; }
        if (android.speech.SpeechRecognizer.isRecognitionAvailable(this)) {
            startVoiceInput();
        } else {
            startServerVoiceRecording();
        }
    }

    void startVoiceInput() {
        if (chatInput == null || !"chat".equals(screen) || voiceListening) { return; }
        if (!android.speech.SpeechRecognizer.isRecognitionAvailable(this)) {
            startServerVoiceRecording();
            return;
        }
        resetVoiceFlags();
        voiceBase = chatInput.getText().toString();
        voiceHint = chatInput.getHint() == null ? "发消息或语音输入" : chatInput.getHint().toString();
        voiceListening = true;
        voiceUseServer = false;
        chatInput.setHint("正在听…");
        voiceBtn.setText("停止");
        voiceBtn.setTextColor(Color.parseColor("#D9534F"));
        voiceBtn.setBackground(round(Color.parseColor("#FDECEC"), 999));
        try {
            speechRecognizer = android.speech.SpeechRecognizer.createSpeechRecognizer(this);
            speechRecognizer.setRecognitionListener(new android.speech.RecognitionListener() {
                @Override public void onReadyForSpeech(android.os.Bundle params) { }
                @Override public void onBeginningOfSpeech() { }
                @Override public void onRmsChanged(float rmsdB) { }
                @Override public void onBufferReceived(byte[] buffer) { }
                @Override public void onEndOfSpeech() {
                    if (voiceListening && voiceBtn != null) { voiceBtn.setText("识别…"); }
                }
                @Override public void onError(int error) {
                    if (!voiceListening) { return; }
                    if (chatInput != null) {
                        chatInput.setText(voiceBase);
                        chatInput.setSelection(chatInput.getText().length());
                    }
                    finishVoiceInput();
                    if (error == android.speech.SpeechRecognizer.ERROR_NO_MATCH
                            || error == android.speech.SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
                        toastMsg("没听清，请再说一遍");
                    } else if (error == android.speech.SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
                        toastMsg("需要麦克风权限");
                    } else if (error == android.speech.SpeechRecognizer.ERROR_NETWORK
                            || error == android.speech.SpeechRecognizer.ERROR_NETWORK_TIMEOUT
                            || error == android.speech.SpeechRecognizer.ERROR_SERVER) {
                        toastMsg("语音识别服务连不上");
                    } else if (error == android.speech.SpeechRecognizer.ERROR_RECOGNIZER_BUSY) {
                        toastMsg("语音识别忙，稍后再试");
                    } else if (error != android.speech.SpeechRecognizer.ERROR_CLIENT) {
                        toastMsg("语音识别失败（" + error + "）");
                    }
                }
                @Override public void onResults(android.os.Bundle results) {
                    if (!voiceListening || chatInput == null) { return; }
                    java.util.ArrayList<String> list = results.getStringArrayList(
                            android.speech.SpeechRecognizer.RESULTS_RECOGNITION);
                    String text = list != null && !list.isEmpty() && list.get(0) != null
                            ? list.get(0).trim() : "";
                    applyVoiceResult(text);
                    finishVoiceInput();
                }
                @Override public void onPartialResults(android.os.Bundle partialResults) {
                    if (!voiceListening || chatInput == null) { return; }
                    java.util.ArrayList<String> list = partialResults.getStringArrayList(
                            android.speech.SpeechRecognizer.RESULTS_RECOGNITION);
                    if (list != null && !list.isEmpty() && list.get(0) != null) {
                        applyVoiceResult(list.get(0).trim());
                    }
                }
                @Override public void onEvent(int eventType, android.os.Bundle params) { }
            });
            android.content.Intent intent = new android.content.Intent(
                    android.speech.RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE_MODEL,
                    android.speech.RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            intent.putExtra(android.speech.RecognizerIntent.EXTRA_LANGUAGE, "zh-CN");
            intent.putExtra(android.speech.RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            intent.putExtra(android.speech.RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            speechRecognizer.startListening(intent);
        } catch (Exception e) {
            finishVoiceInput();
            toastMsg("语音识别不可用：" + e.getMessage());
        }
    }

    void applyVoiceResult(String text) {
        if (chatInput == null) { return; }
        String sep = (voiceBase.length() > 0 && !voiceBase.endsWith(" ") && !voiceBase.endsWith("\n")
                && text.length() > 0) ? " " : "";
        String nv = voiceBase + (text.length() > 0 ? sep + text : "");
        chatInput.setText(nv);
        chatInput.setSelection(nv.length());
    }

    void stopVoiceRecognizerOnly() {
        try {
            if (speechRecognizer != null) {
                speechRecognizer.cancel();
                speechRecognizer.destroy();
            }
        } catch (Exception e) { }
        speechRecognizer = null;
    }

    void resetVoiceFlags() {
        voiceListening = false;
        voiceUseServer = false;
        serverRecording = false;
        serverUploading = false;
    }

    void releaseVoiceRecord() {
        try {
            if (voiceRecord != null) { voiceRecord.release(); }
        } catch (Exception e) { }
        voiceRecord = null;
    }

    void restoreVoiceUi() {
        if (voiceBtn != null) {
            voiceBtn.setText("语音");
            voiceBtn.setTextColor(BLUE);
            voiceBtn.setBackground(round(BUBBLE, 999));
        }
        if (chatInput != null) {
            chatInput.setHint(voiceHint == null || voiceHint.length() == 0 ? "发消息或语音输入" : voiceHint);
        }
    }

    void finishVoiceInput() {
        resetVoiceFlags();
        stopVoiceRecognizerOnly();
        releaseVoiceRecord();
        restoreVoiceUi();
    }

    void stopVoiceAll() {
        if (!voiceListening && !serverRecording && !serverUploading) { return; }
        ++voiceSeq;
        if (serverRecording) {
            serverRecording = false;
            android.media.AudioRecord rec = voiceRecord;
            try { if (rec != null) { rec.stop(); } } catch (Exception e) { }
            try { if (voiceRecordThread != null) { voiceRecordThread.join(300); } } catch (Exception e) { }
            voiceRecordThread = null;
        }
        resetVoiceFlags();
        stopVoiceRecognizerOnly();
        releaseVoiceRecord();
        restoreVoiceUi();
    }

    void startServerVoiceRecording() {
        if (chatInput == null || !"chat".equals(screen) || voiceListening) { return; }
        int min;
        try {
            min = android.media.AudioRecord.getMinBufferSize(16000,
                    android.media.AudioFormat.CHANNEL_IN_MONO,
                    android.media.AudioFormat.ENCODING_PCM_16BIT);
        } catch (Exception e) { min = 3200; }
        if (min <= 0) { min = 3200; }
        try {
            voiceRecord = new android.media.AudioRecord(android.media.MediaRecorder.AudioSource.MIC,
                    16000, android.media.AudioFormat.CHANNEL_IN_MONO,
                    android.media.AudioFormat.ENCODING_PCM_16BIT, Math.max(min, 3200) * 2);
            if (voiceRecord.getState() != android.media.AudioRecord.STATE_INITIALIZED) {
                releaseVoiceRecord();
                toastMsg("麦克风初始化失败");
                return;
            }
            voiceBase = chatInput.getText().toString();
            voiceHint = chatInput.getHint() == null ? "发消息或语音输入" : chatInput.getHint().toString();
            synchronized (voicePcm) { voicePcm.reset(); }
            voiceListening = true;
            voiceUseServer = true;
            serverRecording = true;
            serverUploading = false;
            chatInput.setHint("正在听…");
            voiceBtn.setText("停止");
            voiceBtn.setTextColor(Color.parseColor("#D9534F"));
            voiceBtn.setBackground(round(Color.parseColor("#FDECEC"), 999));
            final android.media.AudioRecord rec = voiceRecord;
            rec.startRecording();
            voiceRecordThread = new Thread(() -> {
                byte[] buf = new byte[3200];
                try {
                    while (serverRecording) {
                        int n = rec.read(buf, 0, buf.length);
                        if (n <= 0) { continue; }
                        int size;
                        synchronized (voicePcm) {
                            voicePcm.write(buf, 0, n);
                            size = voicePcm.size();
                        }
                        if (size >= 16000 * 2 * 60) {
                            ui.post(() -> { if (serverRecording) { stopServerVoiceRecording(); } });
                            break;
                        }
                    }
                } catch (Exception e) { }
            });
            voiceRecordThread.start();
        } catch (Exception e) {
            resetVoiceFlags();
            releaseVoiceRecord();
            restoreVoiceUi();
            toastMsg("录音失败：" + e.getMessage());
        }
    }

    void stopServerVoiceRecording() {
        if (!serverRecording) { return; }
        serverRecording = false;
        android.media.AudioRecord rec = voiceRecord;
        try { if (rec != null) { rec.stop(); } } catch (Exception e) { }
        try { if (voiceRecordThread != null) { voiceRecordThread.join(400); } } catch (Exception e) { }
        voiceRecordThread = null;
        releaseVoiceRecord();
        byte[] pcm;
        synchronized (voicePcm) { pcm = voicePcm.toByteArray(); }
        if (pcm.length < 1600) {
            resetVoiceFlags();
            restoreVoiceUi();
            toastMsg("没录到声音");
            return;
        }
        serverUploading = true;
        chatInput.setHint("识别中…");
        voiceBtn.setText("识别…");
        final long seq = ++voiceSeq;
        new Thread(() -> {
            String res = httpPostBytesTimeout("/api/stt?rate=16000&channels=1&bits=16", pcm, 120000);
            boolean ok = false;
            String text = "";
            String err = "";
            try {
                org.json.JSONObject o = new org.json.JSONObject(res);
                ok = o.optBoolean("ok");
                text = o.optString("text");
                err = o.optString("error");
            } catch (Exception e) {
                err = "bad_response";
            }
            final boolean fOk = ok;
            final String fText = text;
            final String fErr = err;
            ui.post(() -> {
                if (seq != voiceSeq || !voiceListening || !voiceUseServer || !serverUploading) { return; }
                if (fOk && fText != null && fText.trim().length() > 0) {
                    applyVoiceResult(fText.trim());
                } else {
                    if (chatInput != null) {
                        chatInput.setText(voiceBase);
                        chatInput.setSelection(chatInput.getText().length());
                    }
                    if (fOk) {
                        toastMsg("没听清，请再说一遍");
                    } else {
                        toastMsg("语音识别失败：" + (fErr.length() > 0 ? fErr : "服务不可用"));
                    }
                }
                resetVoiceFlags();
                restoreVoiceUi();
            });
        }).start();
    }

    void shareText(String text) {
        if (text == null || text.length() == 0) { return; }
        try {
            // 长回答直接塞 EXTRA_TEXT 会触发 Binder 大小限制/占用大量内存，改为写成 txt 文件再分享文件
            java.io.File dir = new java.io.File(getCacheDir(), "shared");
            if (!dir.exists()) { dir.mkdirs(); }
            java.io.File[] olds = dir.listFiles();
            if (olds != null) {
                long cutoff = System.currentTimeMillis() - 3600000L;
                for (java.io.File f : olds) {
                    if (f.isFile() && f.lastModified() < cutoff) { f.delete(); }
                }
            }
            java.io.File f = new java.io.File(dir, "DSH-回复.txt");
            java.io.OutputStreamWriter w = new java.io.OutputStreamWriter(
                    new java.io.FileOutputStream(f), "UTF-8");
            try {
                w.write(text);
                w.flush();
            } finally {
                w.close();
            }
            android.net.Uri uri = android.net.Uri.parse("content://com.dsh.remote.share/"
                    + android.net.Uri.encode("DSH-回复.txt"));
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_SEND);
            i.setType("text/plain");
            i.putExtra(android.content.Intent.EXTRA_STREAM, uri);
            i.putExtra(android.content.Intent.EXTRA_SUBJECT, "DSH 回复");
            i.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(android.content.Intent.createChooser(i, "分享"));
        } catch (Exception e) {
            toastMsg("分享失败：" + e.getMessage());
        }
    }

    void shareSession(final String sid, final String title) {
        if (sid == null || sid.length() == 0) { toastMsg("请先在聊天页打开一个会话"); return; }
        new Thread(() -> {
            final String res = httpGet("/api/dsh/export?sid=" + android.net.Uri.encode(sid));
            String md = null;
            String t = title == null ? "" : title;
            String err = null;
            try {
                if (res == null) {
                    err = "连接失败";
                } else {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        err = o.optString("error", "导出失败");
                    } else {
                        md = o.optString("markdown");
                        String tt = o.optString("title");
                        if (tt != null && tt.length() > 0) { t = tt; }
                    }
                }
            } catch (Exception e) {
                err = "解析失败";
            }
            final String fMd = md;
            final String fTitle = t;
            final String fErr = err;
            ui.post(() -> {
                if (fErr != null) { toastMsg("分享失败：" + fErr); return; }
                try {
                    java.io.File dir = new java.io.File(getCacheDir(), "shared");
                    if (!dir.exists()) { dir.mkdirs(); }
                    String base = fTitle == null || fTitle.length() == 0 ? "DSH-会话" : fTitle;
                    base = base.replaceAll("[\\\\/:*?\"<>|\\r\\n]", "_");
                    if (base.length() > 60) { base = base.substring(0, 60); }
                    String mdName = "DSH-会话-" + base + ".txt";
                    String mdText = fMd == null ? "" : fMd;
                    byte[] mdBytes = mdText.getBytes("UTF-8");
                    boolean compress = mdBytes.length > 256 * 1024;
                    String fname;
                    java.io.File f;
                    if (compress) {
                        fname = "DSH-会话-" + base + ".zip";
                        f = new java.io.File(dir, fname);
                        java.util.zip.ZipOutputStream zos = new java.util.zip.ZipOutputStream(
                                new java.io.FileOutputStream(f));
                        try {
                            zos.putNextEntry(new java.util.zip.ZipEntry(mdName));
                            zos.write(mdBytes);
                            zos.closeEntry();
                        } finally {
                            zos.close();
                        }
                    } else {
                        fname = mdName;
                        f = new java.io.File(dir, fname);
                        java.io.FileOutputStream fo = new java.io.FileOutputStream(f);
                        try {
                            fo.write(mdBytes);
                        } finally {
                            fo.close();
                        }
                    }
                    android.net.Uri uri = android.net.Uri.parse("content://com.dsh.remote.share/"
                            + android.net.Uri.encode(fname));
                    android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_SEND);
                    i.setType(compress ? "application/zip" : "text/plain");
                    i.putExtra(android.content.Intent.EXTRA_STREAM, uri);
                    i.putExtra(android.content.Intent.EXTRA_SUBJECT, "DSH 会话：" + base);
                    i.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION);
                    if (compress) {
                        toastMsg("会话文档较大，已压缩为 zip 转发（" + mdBytes.length / 1024 + "KB → "
                                + f.length() / 1024 + "KB）");
                    }
                    startActivity(android.content.Intent.createChooser(i,
                            compress ? "转发会话（zip）" : "转发会话"));
                } catch (Exception e) {
                    toastMsg("分享失败：" + e.getMessage());
                }
            });
        }).start();
    }

    void saveText(String text) {
        if (text == null || text.length() == 0) { return; }
        try {
            java.io.File dir = getExternalFilesDir(null);
            if (dir == null) { dir = getFilesDir(); }
            java.io.File sub = new java.io.File(dir, "saved");
            if (!sub.exists()) { sub.mkdirs(); }
            java.io.File f = new java.io.File(sub, "msg-" + System.currentTimeMillis() + ".txt");
            java.io.FileOutputStream fo = new java.io.FileOutputStream(f);
            fo.write(text.getBytes("utf-8"));
            fo.close();
            android.widget.Toast.makeText(this, "已存档：" + f.getName(),
                    android.widget.Toast.LENGTH_LONG).show();
        } catch (Exception e) {
            android.widget.Toast.makeText(this, "存档失败", android.widget.Toast.LENGTH_SHORT).show();
        }
    }

    void postFeedback(final String rating) {
        final String sid = currentSid;
        if (sid == null || lastAssistantMsgId == null || lastAssistantMsgId.length() == 0) {
            android.widget.Toast.makeText(this, "还没有可评价的消息", android.widget.Toast.LENGTH_SHORT).show();
            return;
        }
        new Thread(() -> {
            final String res = httpPost("/api/dsh/feedback",
                    "{\"sid\":\"" + jsonEsc(sid) + "\",\"messageId\":\"" + jsonEsc(lastAssistantMsgId)
                    + "\",\"rating\":\"" + rating + "\"}");
            ui.post(() -> {
                String msg = "已反馈";
                try {
                    if (!new org.json.JSONObject(res).optBoolean("ok")) { msg = "反馈失败"; }
                } catch (Exception e) { msg = "反馈失败"; }
                android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_SHORT).show();
            });
        }).start();
    }

    void copyText(String text) {
        if (text == null || text.length() == 0) { return; }
        try {
            android.content.ClipboardManager cm =
                    (android.content.ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
            cm.setPrimaryClip(android.content.ClipData.newPlainText("dsh", text));
            android.widget.Toast.makeText(this, "已复制", android.widget.Toast.LENGTH_SHORT).show();
        } catch (Exception e) { }
    }

    void showMessageActions(final String text) {
        new android.app.AlertDialog.Builder(this)
                .setItems(new String[]{ "复制", "引用" }, (d, which) -> {
                    if (which == 0) { copyText(text); }
                    else if (which == 1) { quoteIntoInput(text); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void quoteIntoInput(String text) {
        if (chatInput == null) { toastMsg("请先在聊天页打开输入框"); return; }
        String t = text == null ? "" : text.trim();
        if (t.length() > 2000) { t = t.substring(0, 2000) + "…"; }
        StringBuilder q = new StringBuilder();
        String[] lines = t.split("\n", -1);
        for (String line : lines) { q.append("> ").append(line).append("\n"); }
        q.append("\n");
        String cur = chatInput.getText().toString();
        String nv = q + cur;
        chatInput.setText(nv);
        chatInput.setSelection(nv.length());
        chatInput.requestFocus();
        try {
            android.view.inputmethod.InputMethodManager imm =
                    (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            imm.showSoftInput(chatInput, android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
        } catch (Exception e) { }
        toastMsg("已引用，可继续输入回复");
    }

    void retryLast() {
        final String sid = currentSid;
        if (sid == null) { return; }
        if (stopBtn != null) { stopBtn.setVisibility(View.VISIBLE); }
        new Thread(() -> {
            final String res = httpPost("/api/dsh/retry", "{\"sid\":\"" + jsonEsc(sid) + "\"}");
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        showToastLine("重试失败：" + o.optString("error"));
                    }
                } catch (Exception e) { }
            });
        }).start();
    }

    void scheduleStreamSync() {
        if (streamSyncPending) { return; }
        streamSyncPending = true;
        ui.postDelayed(() -> { streamSyncPending = false; syncStreamView(); }, 80);
    }

    void syncStreamView() {
        if (chatList == null) { return; }
        // 新增/增高的思考块会让 atBottom 被内容变化误判成 false，这里先记住用户原本是否在底部
        final boolean follow = atBottom;
        if (streamView == null || streamView.getParent() == null) {
            // 流式输出时不要整页重绘（长会话会卡死），只在底部挂/复用流式 TextView
            streamView = tv("", 15.5f, INK);
            streamView.setLineSpacing(dp(6), 1f);
            streamView.setPadding(0, dp(10), 0, dp(2));
            chatList.addView(streamView);
        }
        String rt = reasonBuf.toString().trim();
        long elapsedMs = reasonStartAt > 0 ? System.currentTimeMillis() - reasonStartAt : lastReasonMs;
        String thinkHead = "思考中 " + fmtDuration(elapsedMs);
        if (rt.length() > 0) {
            if (streamThinkView == null || streamThinkView.getParent() == null) {
                streamThinkView = tv("", 13, MUTED);
                streamThinkView.setLineSpacing(dp(4), 1f);
                streamThinkView.setPadding(0, dp(8), 0, dp(2));
                int idx = chatList.indexOfChild(streamView);
                chatList.addView(streamThinkView, idx >= 0 ? idx : chatList.getChildCount());
            }
            streamThinkView.setText(thinkMode == 3 ? thinkHead : thinkHead + "\n" + rt);
            streamThinkView.setVisibility(View.VISIBLE);
        } else if (streamThinkView != null) {
            streamThinkView.setVisibility(View.GONE);
        }
        streamView.setText(streamBuf.toString());
        streamView.setVisibility(streamBuf.length() > 0 ? View.VISIBLE : View.GONE);
        // 只有用户本来就在底部时才跟随新输出；往上翻历史时不打断阅读
        if (follow) {
            chatScroll.post(() -> { if (atBottom) { chatScroll.fullScroll(View.FOCUS_DOWN); } });
        }
        // 思考期间即使没有新帧，也持续刷新已用思考时间
        if (reasonStartAt > 0 && chatOpen && !reasonTickPending) {
            reasonTickPending = true;
            ui.postDelayed(() -> {
                reasonTickPending = false;
                if (reasonStartAt > 0 && chatOpen && chatList != null) { scheduleStreamSync(); }
            }, 500);
        }
    }

    void finishReasonTiming() {
        if (reasonStartAt > 0) {
            lastReasonMs = Math.max(1, System.currentTimeMillis() - reasonStartAt);
            reasonStartAt = 0;
        }
    }

    String fmtDuration(long ms) {
        if (ms < 0) { ms = 0; }
        if (ms < 10000) { return String.format(java.util.Locale.US, "%.1fs", ms / 1000.0); }
        long s = Math.round(ms / 1000.0);
        if (s < 60) { return s + "s"; }
        return (s / 60) + "m" + (s % 60) + "s";
    }

    String runningToolLabel(String name, String arguments) {
        String detail = "";
        try {
            org.json.JSONObject a = new org.json.JSONObject(arguments == null ? "" : arguments);
            String desc = a.optString("description", "");
            String cmd = a.optString("command", "");
            if (cmd.length() == 0) { cmd = a.optString("cmd", ""); }
            String path = a.optString("file_path", "");
            if (desc.length() > 0) {
                detail = desc;
            } else if (cmd.length() > 0) {
                detail = trajFirstLine(cmd);
            } else if (path.length() > 0) {
                detail = path;
            }
        } catch (Exception e) { }
        boolean shell = "pwsh".equals(name) || "powershell".equals(name) || "cmd".equals(name)
                || "bash".equals(name) || "sh".equals(name) || "shell".equals(name) || "exec".equals(name);
        String s = (shell ? "正在运行指令：" : "正在运行：") + name;
        if (detail.length() > 0) {
            detail = detail.replace('\n', ' ').trim();
            if (detail.length() > 70) { detail = detail.substring(0, 70) + "…"; }
            s += " · " + detail;
        }
        return s;
    }

    void refreshToolStatusView(boolean scroll) {
        if (chatList == null) { return; }
        if (runningTools.isEmpty()) {
            if (toolStatusView != null && toolStatusView.getParent() != null) {
                chatList.removeView(toolStatusView);
            }
            toolStatusView = null;
            return;
        }
        if (toolStatusView == null || toolStatusView.getParent() == null) {
            toolStatusView = tv("", 12.5f, BLUE);
            toolStatusView.setSingleLine(true);
            toolStatusView.setEllipsize(android.text.TextUtils.TruncateAt.END);
            toolStatusView.setBackground(round(SOFT, 10));
            toolStatusView.setPadding(dp(10), dp(7), dp(10), dp(7));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.topMargin = dp(6);
            chatList.addView(toolStatusView, lp);
        }
        String text = "";
        for (String s : runningTools.values()) { text = s; }
        if (runningTools.size() > 1) {
            text += "（另有 " + (runningTools.size() - 1) + " 个）";
        }
        toolStatusView.setText(text);
        if (scroll && atBottom && chatScroll != null) {
            chatScroll.post(() -> { if (atBottom) { chatScroll.fullScroll(View.FOCUS_DOWN); } });
        }
    }

    void cancelTurn() {
        final String sid = currentSid;
        if (sid == null) { return; }
        new Thread(() -> {
            httpPost("/api/dsh/cancel", "{\"sid\":\"" + jsonEsc(sid) + "\"}");
            ui.post(() -> { if (stopBtn != null) { stopBtn.setVisibility(View.GONE); } });
        }).start();
    }

    void loadHistory(final int scrollMode) {
        final String sid = currentSid;
        if (sid == null) { return; }
        if (historyLoading) { historyPending = true; return; }
        historyLoading = true;
        new Thread(() -> {
            final String res = httpGet("/api/dsh/history?sid=" + sid + "&limit=" + HISTORY_LIMIT);
            java.util.List<org.json.JSONObject> parsed = null;
            boolean hasMore = false;
            String err = null;
            if (res != null) {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        err = "读取失败：" + o.optString("error");
                    } else {
                        org.json.JSONArray arr = o.optJSONArray("messages");
                        parsed = new java.util.ArrayList<>();
                        int n = arr == null ? 0 : arr.length();
                        for (int i = 0; i < n; i++) { parsed.add(arr.getJSONObject(i)); }
                        hasMore = o.optBoolean("hasMore");
                    }
                } catch (Exception e) { err = "解析失败：" + e.getMessage(); }
            }
            final java.util.List<org.json.JSONObject> fParsed = parsed;
            final boolean fHasMore = hasMore;
            final boolean fConnectFailed = res == null;
            final String fKey = res == null ? "<connect-error>"
                    : (err != null ? "err:" + err : (res.length() + ":" + res.hashCode()));
            final String fErr = err;
            ui.post(() -> {
                historyLoading = false;
                boolean again = historyPending;
                historyPending = false;
                if (sid.equals(currentSid)) {
                    renderHistory(fKey, fConnectFailed, fParsed, fHasMore, fErr, scrollMode);
                }
                if (again) { loadHistory(scrollMode); }
            });
        }).start();
    }

    void renderHistory(String key, boolean connectFailed, java.util.List<org.json.JSONObject> parsed,
                       boolean hasMore, String err, int scrollMode) {
        if (chatList == null) { return; }
        if (key.equals(lastHistoryKey)) { return; }  // 内容没变不重绘，避免长会话反复卡顿
        lastHistoryKey = key;
        if (connectFailed) {
            chatList.removeAllViews();
            chatList.addView(tv("连接失败：检查设置里的服务器地址和令牌", 13, MUTED));
            return;
        }
        if (err != null) {
            chatList.removeAllViews();
            chatList.addView(tv(err, 13, MUTED));
            return;
        }
        if (parsed != null) {
            chatMsgs.clear();
            chatMsgs.addAll(parsed);
        }
        chatHasMore = hasMore;
        chatFirstSeq = chatMsgs.size() > 0 ? chatMsgs.get(0).optInt("seq") : 0;
        buildChatView(scrollMode);
        ui.postDelayed(() -> loadChatStats(currentSid), 300);
        ui.postDelayed(() -> loadGeneratedFiles(currentSid, false), 600);
    }

    void loadEarlier() {
        final String sid = currentSid;
        if (sid == null || chatFirstSeq <= 0) { return; }
        final int before = chatFirstSeq - 1;
        new Thread(() -> {
            final String res = httpGet("/api/dsh/history?sid=" + sid + "&limit=" + HISTORY_LIMIT + "&before=" + before);
            if (res == null) { return; }
            java.util.List<org.json.JSONObject> older = null;
            boolean hasMore = false;
            try {
                org.json.JSONObject o = new org.json.JSONObject(res);
                org.json.JSONArray arr = o.optJSONArray("messages");
                int n = arr == null ? 0 : arr.length();
                older = new java.util.ArrayList<>();
                for (int i = 0; i < n; i++) {
                    org.json.JSONObject m = arr.getJSONObject(i);
                    if (m.optInt("seq") < before + 1) { older.add(m); }
                }
                hasMore = o.optBoolean("hasMore");
            } catch (Exception e) { }
            final java.util.List<org.json.JSONObject> fOlder = older;
            final boolean fHasMore = hasMore;
            ui.post(() -> {
                if (!sid.equals(currentSid) || fOlder == null) { return; }
                chatMsgs.addAll(0, fOlder);
                chatHasMore = fHasMore;
                if (!fOlder.isEmpty()) { chatFirstSeq = fOlder.get(0).optInt("seq"); }
                while (chatMsgs.size() > 600) { chatMsgs.remove(0); }
                buildChatView(0);
            });
        }).start();
    }

    void buildChatView(int scrollMode) {
        if (chatList == null) { return; }
        try {
        final int keepY = chatScroll == null ? 0 : chatScroll.getScrollY();
        final int oldHeight = chatList.getHeight();
        final boolean stick = atBottom;
        chatList.removeAllViews();
        toolStatusView = null;
        if (chatHasMore) {
            TextView more = tv("加载更早消息", 13, BLUE);
            more.setPadding(0, dp(8), 0, dp(8));
            more.setOnClickListener(v -> loadEarlier());
            chatList.addView(more);
        }
        if (chatMsgs.isEmpty()) {
            chatList.addView(tv("还没有消息", 13, MUTED));
        }
        boolean lastAssistant = false;
        int lastThinkIdx = -1;
        for (int i0 = 0; i0 < chatMsgs.size(); i0++) {
            org.json.JSONObject mm = chatMsgs.get(i0);
            if ("assistant".equals(mm.optString("role")) && mm.optString("reasoning").length() > 0) {
                lastThinkIdx = i0;
            }
        }
        final int MAX_RENDER = 200;
        final int startIdx = Math.max(0, chatMsgs.size() - MAX_RENDER);
        if (startIdx > 0) {
            TextView folded = tv("已折叠 " + startIdx + " 条更早消息（点按加载更早）", 13, BLUE);
            folded.setPadding(0, dp(8), 0, dp(8));
            folded.setOnClickListener(v -> loadEarlier());
            chatList.addView(folded);
        }
        for (int i = startIdx; i < chatMsgs.size(); i++) {
            org.json.JSONObject m = chatMsgs.get(i);
            String role = m.optString("role");
            String text = m.optString("text");
            org.json.JSONArray imgs = m.optJSONArray("images");
            if ("user".equals(role)) {
                lastUserText = text;
                chatList.addView(userBubble(text, imgs));
                if (m.optBoolean("pending")) {
                    String pl = m.optString("placement", "queued");
                    String st = "steering".equals(pl) ? "已发送（插话），等待中…" : "已发送，排队等待中…";
                    TextView stat = tv(st, 11.5f, MUTED);
                    stat.setGravity(Gravity.END);
                    stat.setPadding(0, dp(2), dp(4), dp(6));
                    chatList.addView(stat);
                }
                lastAssistant = false;
            } else {
                lastAssistantMsgId = m.optString("messageId");
                String think = m.optString("reasoning");
                if (think.length() > 0) {
                    int tseq = m.optInt("seq", -1);
                    String mid = m.optString("messageId", "");
                    String thinkKey = tseq >= 0 ? "seq:" + tseq : (mid.length() > 0 ? "mid:" + mid : "txt:" + think.hashCode());
                    Long cached = thinkMsByKey.get(thinkKey);
                    long thinkMs = cached == null ? 0L : cached;
                    if (thinkMs <= 0 && i == lastThinkIdx && lastReasonMs > 0) {
                        thinkMs = lastReasonMs;
                        thinkMsByKey.put(thinkKey, thinkMs);
                    }
                    if (thinkMode == 3) {
                        TextView vis = tv(thinkMs > 0
                                ? ("思考 " + fmtDuration(thinkMs) + "（内容已隐藏）")
                                : "思考过程已隐藏", 12.5f, MUTED);
                        vis.setPadding(0, dp(8), 0, dp(2));
                        chatList.addView(vis);
                    } else {
                        chatList.addView(thinkBlock(think, "思考", thinkKey, thinkMs));
                    }
                }
                boolean hasImgs = imgs != null && imgs.length() > 0;
                if (text.length() > 0 || hasImgs) {
                    lastAssistantText = text;
                    chatList.addView(assistantBlock(text, imgs));
                }
                org.json.JSONArray msgFiles = m.optJSONArray("files");
                if (msgFiles != null && msgFiles.length() > 0) {
                    chatList.addView(generatedFilesRow(msgFiles));
                }
                org.json.JSONArray tools = m.optJSONArray("tools");
                if (tools != null && tools.length() > 0) {
                    StringBuilder sb = new StringBuilder();
                    for (int k = 0; k < tools.length(); k++) {
                        org.json.JSONObject t = tools.getJSONObject(k);
                        if (sb.length() > 0) { sb.append("  ·  "); }
                        sb.append(t.optString("name"));
                    }
                    chatList.addView(tv("已调用：" + sb.toString(), 12.5f, MUTED));
                }
                lastAssistant = true;
            }
        }
        if (lastAssistant) { chatList.addView(actionRow()); }
        streamView = null;
        streamThinkView = null;
        if (streamActive && reasonBuf.length() > 0) {
            long elapsedMs = reasonStartAt > 0 ? System.currentTimeMillis() - reasonStartAt : lastReasonMs;
            streamThinkView = tv(thinkMode == 3
                    ? "思考中 " + fmtDuration(elapsedMs)
                    : "思考中 " + fmtDuration(elapsedMs) + "\n" + reasonBuf.toString().trim(), 13, MUTED);
            streamThinkView.setLineSpacing(dp(4), 1f);
            streamThinkView.setPadding(0, dp(8), 0, dp(2));
            chatList.addView(streamThinkView);
        }
        if (streamActive && streamBuf.length() > 0) {
            streamView = tv(streamBuf.toString(), 15.5f, INK);
            streamView.setLineSpacing(dp(6), 1f);
            streamView.setPadding(0, dp(10), 0, dp(2));
            chatList.addView(streamView);
        }
        if (!runningTools.isEmpty()) { refreshToolStatusView(false); }
        if (scrollMode == 2) {
            atBottom = true;
            chatScroll.post(() -> { if (atBottom) { chatScroll.fullScroll(View.FOCUS_DOWN); } });
        } else if (scrollMode == 1 && stick) {
            // 历史刷新时如果用户已经上翻，不再自动跟到底部
            chatScroll.post(() -> { if (atBottom) { chatScroll.fullScroll(View.FOCUS_DOWN); } });
        } else if (scrollMode == 0) {
            // 加载更早消息：内容插在上面，保持原来的阅读位置
            chatScroll.post(() -> {
                int delta = chatList.getHeight() - oldHeight;
                chatScroll.scrollTo(0, keepY + Math.max(0, delta));
            });
        } else {
            // 用户正在往上翻：内容更新后回原位，不被弹回底部
            chatScroll.post(() -> { if (!atBottom) { chatScroll.scrollTo(0, keepY); } });
        }
        } catch (Exception e) { }
    }

    String jsonEsc(String v) {
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < v.length(); i++) {
            char c = v.charAt(i);
            if (c == '"' || c == '\\') { sb.append('\\').append(c); }
            else if (c == '\n') { sb.append("\\n"); }
            else if (c == '\r') { sb.append("\\r"); }
            else if (c == '\t') { sb.append("\\t"); }
            else if (c < 0x20) { sb.append(' '); }
            else { sb.append(c); }
        }
        return sb.toString();
    }

    void sendMessage(final String text) {
        final String sid = currentSid;
        final java.util.List<String[]> imagesToSend = new java.util.ArrayList<>(pendingImages);
        final String fileData = pendingFileData;
        final String fileName = pendingFileName;
        pendingImages.clear();
        pendingFileData = null;
        pendingFileName = null;
        updateImageChip();
        new Thread(() -> {
            StringBuilder imgs = new StringBuilder();
            if (!imagesToSend.isEmpty()) {
                imgs.append(",\"images\":[");
                for (int i = 0; i < imagesToSend.size(); i++) {
                    String[] im = imagesToSend.get(i);
                    if (i > 0) { imgs.append(","); }
                    imgs.append("{\"mediaType\":\"").append(im[1] == null ? "image/jpeg" : im[1])
                            .append("\",\"data\":\"").append(im[0]).append("\"}");
                }
                imgs.append("]");
            }
            String imgPart = imgs.toString();
            if (fileData != null) {
                imgPart += ",\"files\":[{\"name\":\"" + jsonEsc(fileName == null ? "file.bin" : fileName)
                        + "\",\"data\":\"" + fileData + "\"}]";
            }
            String presetPart = "";
            if (sid == null) {
                String p = currentPreset;
                if ("ollama".equals(curProvider) && !userPickedMode
                        && (p.length() == 0 || "standard".equals(p))) {
                    p = "minimal";
                }
                if (p.length() > 0) { presetPart = ",\"agentPreset\":\"" + jsonEsc(p) + "\""; }
            }
            String modelPart = "";
            if (sid == null && curModelId.length() > 0) {
                modelPart = ",\"provider\":\"" + jsonEsc(curProvider) + "\",\"model\":\"" + jsonEsc(curModelId) + "\""
                        + (curEffortId.length() == 0 ? "" : ",\"reasoningEffort\":\"" + jsonEsc(curEffortId) + "\"");
            }
            String modePart = steerWhenBusy ? ",\"mode\":\"auto\"" : ",\"mode\":\"queue\"";
            String cwdPart = "";
            if (sid == null && currentSessionCwd != null && currentSessionCwd.length() > 0) {
                cwdPart = ",\"cwd\":\"" + jsonEsc(currentSessionCwd) + "\"";
            }
            String requestId = java.util.UUID.randomUUID().toString();
            String requestPart = ",\"requestId\":\"" + jsonEsc(requestId) + "\"";
            String json = sid == null
                    ? "{\"text\":\"" + jsonEsc(text) + "\"" + imgPart + presetPart + modelPart + modePart + cwdPart + requestPart + "}"
                    : "{\"sid\":\"" + jsonEsc(sid) + "\",\"text\":\"" + jsonEsc(text) + "\"" + imgPart + modePart + requestPart + "}";
            final String res = httpPost("/api/dsh/send", json);
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        showToastLine("发送失败：" + o.optString("error"));
                        return;
                    }
                    String newSid = o.optString("sid");
                    if (sid == null && newSid.length() > 0) {
                        showChat(newSid, o.optString("title", "新对话"));
                        return;
                    }
                    if (stopBtn != null) { stopBtn.setVisibility(View.VISIBLE); }
                    if (chatMsgs != null) {
                        try {
                            org.json.JSONObject mine = new org.json.JSONObject();
                            mine.put("role", "user");
                            mine.put("text", text.length() == 0
                                    ? (!imagesToSend.isEmpty() ? "[图片]" : "[文件]") : text);
                            mine.put("seq", 999999);
                            mine.put("pending", true);
                            mine.put("placement", o.optString("mode", "queue"));
                            chatMsgs.add(mine);
                            buildChatView(2);
                        } catch (Exception e) { }
                    }
                    if (!streamOpen) { startAutoRefresh(); }
                } catch (Exception e) {
                    showToastLine("发送失败：" + e.getMessage());
                }
            });
        }).start();
    }

    void showToastLine(String msg) {
        if (chatList != null) { chatList.addView(tv(msg, 13, Color.parseColor("#D9534F"))); }
    }

    void startAutoRefresh() {
        if (autoRefresh) { return; }
        autoRefresh = true;
        final String sid = currentSid;
        ui.postDelayed(new Runnable() {
            int ticks = 0;
            public void run() {
                if (!autoRefresh || !chatOpen || sid == null || !sid.equals(currentSid)) { autoRefresh = false; return; }
                ticks++;
                if (ticks > 2400) { autoRefresh = false; return; }
                loadHistory(1);
                ui.postDelayed(this, 1500);
            }
        }, 1200);
    }

    boolean hasMeme(String text) {
        return text != null && MEME_RE.matcher(text).find();
    }

    String enc(String s) {
        try { return java.net.URLEncoder.encode(s, "utf-8"); }
        catch (Exception e) { return s; }
    }

    // 把 [表情: 描述] 拆成 文本 + 图片；描述匹配不到图时退回描述文字。
    void addRichText(LinearLayout parent, String text, float sizeSp, int color) {
        if (text == null) { return; }
        final String copyAll = text;
        java.util.regex.Matcher m = MEME_RE.matcher(text);
        int last = 0;
        while (m.find()) {
            if (m.start() > last) {
                String part = text.substring(last, m.start());
                if (part.trim().length() > 0) { parent.addView(richText(part, sizeSp, color, copyAll)); }
            }
            String desc = m.group(1).trim();
            if (showMemes) {
                parent.addView(memeBox(desc));
            } else if (desc.length() > 0) {
                parent.addView(richText(desc, sizeSp, color, copyAll));
            }
            last = m.end();
        }
        if (last < text.length()) {
            String part = text.substring(last);
            if (part.trim().length() > 0) { parent.addView(richText(part, sizeSp, color, copyAll)); }
        }
    }

    boolean mdOverlaps(java.util.List<int[]> ranges, int s, int e) {
        for (int[] r : ranges) {
            if (s < r[1] && e > r[0]) { return true; }
        }
        return false;
    }

    void mdMask(char[] chars, int s, int e) {
        for (int i = Math.max(0, s); i < Math.min(chars.length, e); i++) {
            if (chars[i] != '\n' && chars[i] != '\r') { chars[i] = '\u200B'; }
        }
    }

    void installLinks(TextView t, String text) {
        try {
            String raw = text == null ? "" : text;
            java.util.regex.Pattern md = java.util.regex.Pattern.compile(
                    "\\[([^\\]\\n]+)\\]\\(\\s*(?:<([^>\\n]+)>|([^\\s)]+))\\s*\\)");
            java.util.regex.Matcher m = md.matcher(raw);
            StringBuilder out = new StringBuilder();
            java.util.List<int[]> spans = new java.util.ArrayList<>();
            java.util.List<String> targets = new java.util.ArrayList<>();
            if (m.find()) {
                m.reset();
                int last = 0;
                while (m.find()) {
                    out.append(raw, last, m.start());
                    int start = out.length();
                    out.append(m.group(1));
                    int end = out.length();
                    spans.add(new int[]{ start, end });
                    String target = m.group(2) != null ? m.group(2) : m.group(3);
                    targets.add(target == null ? "" : target.trim());
                    last = m.end();
                }
                out.append(raw, last, raw.length());
            } else {
                out.append(raw);
            }
            String base = out.toString();
            // 轻量 Markdown：把标记替换成等长零宽字符，保留原文本偏移，再叠加样式。
            char[] chars = base.toCharArray();
            java.util.List<Object[]> mdSpans = new java.util.ArrayList<>();
            java.util.List<int[]> codeRanges = new java.util.ArrayList<>();

            java.util.regex.Matcher fence = java.util.regex.Pattern.compile("(?s)```[^\\n]*\\n(.*?)```").matcher(base);
            while (fence.find()) {
                int cs = fence.start(1);
                int ce = fence.end(1);
                mdMask(chars, fence.start(), cs);
                mdMask(chars, ce, fence.end());
                if (ce > cs) {
                    mdSpans.add(new Object[]{ cs, ce, new android.text.style.TypefaceSpan("monospace") });
                    mdSpans.add(new Object[]{ cs, ce, new android.text.style.BackgroundColorSpan(SOFT) });
                }
                codeRanges.add(new int[]{ fence.start(), fence.end() });
            }

            java.util.regex.Matcher inlineCode = java.util.regex.Pattern.compile("`([^`\\n]+)`").matcher(base);
            while (inlineCode.find()) {
                if (mdOverlaps(codeRanges, inlineCode.start(), inlineCode.end())) { continue; }
                int cs = inlineCode.start(1);
                int ce = inlineCode.end(1);
                mdMask(chars, inlineCode.start(), cs);
                mdMask(chars, ce, inlineCode.end());
                mdSpans.add(new Object[]{ cs, ce, new android.text.style.TypefaceSpan("monospace") });
                mdSpans.add(new Object[]{ cs, ce, new android.text.style.BackgroundColorSpan(SOFT) });
                codeRanges.add(new int[]{ cs, ce });
            }

            java.util.regex.Matcher bold = java.util.regex.Pattern.compile("\\*\\*([^*\\n]+)\\*\\*").matcher(base);
            while (bold.find()) {
                if (mdOverlaps(codeRanges, bold.start(), bold.end())) { continue; }
                int cs = bold.start(1);
                int ce = bold.end(1);
                mdMask(chars, bold.start(), cs);
                mdMask(chars, ce, bold.end());
                mdSpans.add(new Object[]{ cs, ce, new android.text.style.StyleSpan(android.graphics.Typeface.BOLD) });
            }

            java.util.regex.Matcher heading = java.util.regex.Pattern.compile("(?m)^(#{1,6})[ \\t]+").matcher(base);
            while (heading.find()) {
                if (mdOverlaps(codeRanges, heading.start(), heading.end())) { continue; }
                int cs = heading.start();
                int ce = heading.end();
                int lineEnd = base.indexOf('\n', ce);
                if (lineEnd < 0) { lineEnd = base.length(); }
                mdMask(chars, cs, ce);
                if (lineEnd > ce) {
                    mdSpans.add(new Object[]{ ce, lineEnd, new android.text.style.StyleSpan(android.graphics.Typeface.BOLD) });
                    mdSpans.add(new Object[]{ ce, lineEnd, new android.text.style.RelativeSizeSpan(1.12f) });
                }
            }

            java.util.regex.Matcher bullet = java.util.regex.Pattern.compile("(?m)^([ \\t]*)[-*] ").matcher(base);
            while (bullet.find()) {
                int pos = bullet.start() + bullet.group(1).length();
                if (pos < chars.length && !mdOverlaps(codeRanges, pos, pos + 1)) { chars[pos] = '•'; }
            }

            java.util.regex.Matcher quote = java.util.regex.Pattern.compile("(?m)^> ").matcher(base);
            while (quote.find()) {
                if (!mdOverlaps(codeRanges, quote.start(), quote.end())) { chars[quote.start()] = '｜'; }
            }

            android.text.SpannableString ss = new android.text.SpannableString(new String(chars));
            for (Object[] rec : mdSpans) {
                int s = (Integer) rec[0];
                int e = (Integer) rec[1];
                if (s >= 0 && e <= chars.length && s < e) {
                    ss.setSpan(rec[2], s, e, android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                }
            }
            for (int i = 0; i < spans.size(); i++) {
                String u = targets.get(i);
                if (u.length() == 0) { continue; }
                int[] sp = spans.get(i);
                ss.setSpan(new android.text.style.URLSpan(u), sp[0], sp[1],
                        android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            // 裸 http(s) 链接自己识别，不再用 Linkify，避免把 Windows 路径误当网页链接
            java.util.regex.Matcher u = java.util.regex.Pattern.compile("https?://[^\\s<>\"']+").matcher(base);
            while (u.find()) {
                int s = u.start();
                int e = u.end();
                while (e > s && ").,;:!?，。；：！？、）】」』".indexOf(base.charAt(e - 1)) >= 0) { e--; }
                if (e <= s) { continue; }
                boolean overlap = mdOverlaps(codeRanges, s, e);
                for (int[] sp : spans) {
                    if (s < sp[1] && e > sp[0]) { overlap = true; break; }
                }
                if (!overlap) {
                    ss.setSpan(new android.text.style.URLSpan(base.substring(s, e)), s, e,
                            android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                }
            }
            t.setText(ss);
            t.setLinkTextColor(BLUE);
            // 不用 LinkMovementMethod：它会让长按复制失效/弹出其它菜单；点击链接由 attachLinkAndCopy 自己处理
            t.setMovementMethod(null);
            t.setLinksClickable(false);
        } catch (Exception e) { }
    }

    View richText(String text, float sizeSp, int color, final String copyAll) {
        TextView t = tv(text, sizeSp, color);
        t.setLineSpacing(dp(6), 1f);
        installLinks(t, text);
        attachLinkAndCopy(t, copyAll);
        return t;
    }

    // 超长消息先渲染前 TEXT_RENDER_LIMIT 字符，点「展开全文」再看全部，避免长上下文一次排版卡死。
    void addMessageText(LinearLayout parent, final String text, final float sizeSp, final int color) {
        if (text == null || text.length() == 0) { return; }
        if (text.length() <= TEXT_RENDER_LIMIT) {
            addRichText(parent, text, sizeSp, color);
            return;
        }
        final LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        parent.addView(box);
        int cut = text.lastIndexOf('\n', TEXT_RENDER_LIMIT);
        if (cut < TEXT_RENDER_LIMIT / 2) { cut = TEXT_RENDER_LIMIT; }
        addRichText(box, text.substring(0, cut), sizeSp, color);
        final TextView more = tv("展开全文（共 " + text.length() + " 字）", 13, BLUE);
        more.setPadding(0, dp(6), 0, dp(6));
        more.setOnClickListener(v -> {
            box.removeAllViews();
            addRichText(box, text, sizeSp, color);
        });
        box.addView(more);
    }

    View memeBox(final String desc) {
        return imageBox("meme:" + desc, "/api/dsh/meme/image?desc=" + enc(desc), desc);
    }

    void addImages(LinearLayout parent, org.json.JSONArray images) {
        if (images == null) { return; }
        for (int k = 0; k < images.length(); k++) {
            org.json.JSONObject im = images.optJSONObject(k);
            if (im == null) { continue; }
            String id = im.optString("id");
            if (id.length() == 0) { continue; }
            parent.addView(imageBox("att:" + id, "/api/dsh/attachment?id=" + enc(id), "[图片]"));
        }
    }

    View imageBox(final String cacheKey, final String urlPath, final String fallbackText) {
        final LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        Bitmap cached = memeCache.get(cacheKey);
        if (cached != null) { box.addView(memeImage(cached)); return box; }
        Long failedAt = memeFailedAt.get(cacheKey);
        if (failedAt != null && System.currentTimeMillis() - failedAt < 15000) {
            if (fallbackText != null && fallbackText.length() > 0) { box.addView(tv(fallbackText, 14, MUTED)); }
            return box;
        }
        if (fallbackText != null && fallbackText.length() > 0) { box.addView(tv(fallbackText, 14, MUTED)); }
        if (!imgLoading.add(cacheKey)) { return box; }  // 同一张图已经在下载，不重复起线程
        imgPool.execute(() -> {
            byte[] data = httpGetBytes(urlPath);
            final Bitmap bmp = data == null ? null : decodeMeme(data);
            ui.post(() -> {
                imgLoading.remove(cacheKey);
                box.removeAllViews();
                if (bmp == null) {
                    memeFailedAt.put(cacheKey, System.currentTimeMillis());
                    if (fallbackText != null && fallbackText.length() > 0) { box.addView(tv(fallbackText, 14, MUTED)); }
                } else {
                    memeCache.put(cacheKey, bmp);
                    box.addView(memeImage(bmp));
                }
            });
        });
        return box;
    }

    Bitmap decodeMeme(byte[] data) {
        BitmapFactory.Options o = new BitmapFactory.Options();
        o.inJustDecodeBounds = true;
        BitmapFactory.decodeByteArray(data, 0, data.length, o);
        int maxDim = Math.max(o.outWidth, o.outHeight);
        int req = dp(150) * 2;
        int sample = 1;
        while (maxDim / (sample * 2) >= req) { sample *= 2; }
        BitmapFactory.Options o2 = new BitmapFactory.Options();
        o2.inSampleSize = sample;
        return BitmapFactory.decodeByteArray(data, 0, data.length, o2);
    }

    View memeImage(Bitmap bmp) {
        ImageView img = new ImageView(this);
        img.setAdjustViewBounds(true);
        img.setScaleType(ImageView.ScaleType.FIT_CENTER);
        img.setImageBitmap(bmp);
        int maxW = dp(150);
        int bw = Math.max(1, bmp.getWidth());
        int bh = Math.max(1, bmp.getHeight());
        int w = maxW;
        int h = (int) ((long) maxW * bh / bw);
        if (w < dp(60) && h < dp(60)) { w = dp(60); h = dp(60); }
        img.setLayoutParams(new LinearLayout.LayoutParams(w, h));
        return img;
    }

    void openUrl(String url) {
        try {
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url));
            i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            toastMsg("打不开链接：" + url);
        }
    }

    View deepSeekJumpRow() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(2), dp(12), dp(2), dp(12));
        TextView label = tv("DeepSeek免费版跳转", 15.5f, INK);
        label.setOnClickListener(v -> openDeepSeek("default"));
        row.addView(label, new LinearLayout.LayoutParams(0, -2, 1f));

        TextView app = tv("APP版", 12.5f, BLUE);
        app.setBackground(round(BUBBLE, 999));
        app.setPadding(dp(10), dp(6), dp(10), dp(6));
        app.setOnClickListener(v -> openDeepSeek("app"));
        LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-2, -2);
        alp.leftMargin = dp(6);
        row.addView(app, alp);

        TextView web = tv("网页版", 12.5f, BLUE);
        web.setBackground(round(BUBBLE, 999));
        web.setPadding(dp(10), dp(6), dp(10), dp(6));
        web.setOnClickListener(v -> openDeepSeek("web"));
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(-2, -2);
        wlp.leftMargin = dp(6);
        row.addView(web, wlp);
        return row;
    }

    void openDeepSeek(String mode) {
        if ("web".equals(mode)) { openDeepSeekWeb(); return; }
        if (openDeepSeekApp()) { return; }
        if ("app".equals(mode)) { toastMsg("未安装 DeepSeek APP，已打开网页版"); }
        openDeepSeekWeb();
    }

    boolean openDeepSeekApp() {
        try {
            android.content.Intent i = getPackageManager().getLaunchIntentForPackage("com.deepseek.chat");
            if (i == null) { return false; }
            i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    void openDeepSeekWeb() {
        try {
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_VIEW,
                    android.net.Uri.parse("https://chat.deepseek.com/"));
            try {
                android.content.Intent probe = new android.content.Intent(android.content.Intent.ACTION_VIEW,
                        android.net.Uri.parse("https://example.com/"));
                android.content.pm.ResolveInfo ri = getPackageManager().resolveActivity(
                        probe, android.content.pm.PackageManager.MATCH_DEFAULT_ONLY);
                if (ri != null && ri.activityInfo != null
                        && !"com.deepseek.chat".equals(ri.activityInfo.packageName)) {
                    i.setPackage(ri.activityInfo.packageName);
                }
            } catch (Exception e) { }
            i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            startActivity(i);
        } catch (Exception e) {
            toastMsg("打不开网页版");
        }
    }

    void openLinkAt(TextView t, float x, float y) {
        try {
            android.text.Layout layout = t.getLayout();
            if (layout == null) { return; }
            int tx = (int) x - t.getTotalPaddingLeft() + t.getScrollX();
            int ty = (int) y - t.getTotalPaddingTop() + t.getScrollY();
            int line = layout.getLineForVertical(ty);
            if (line < 0 || line >= layout.getLineCount()) { return; }
            int off = layout.getOffsetForHorizontal(line, tx);
            CharSequence cs = t.getText();
            if (!(cs instanceof android.text.Spanned)) { return; }
            android.text.Spanned sp = (android.text.Spanned) cs;
            android.text.style.URLSpan picked = null;
            for (int d = 0; d <= 3 && picked == null; d++) {
                int o1 = Math.max(0, off - d);
                android.text.style.URLSpan[] a = sp.getSpans(o1, o1, android.text.style.URLSpan.class);
                if (a != null && a.length > 0) { picked = a[0]; break; }
                int o2 = Math.min(cs.length() - 1, off + d);
                android.text.style.URLSpan[] b = sp.getSpans(o2, o2, android.text.style.URLSpan.class);
                if (b != null && b.length > 0) { picked = b[0]; break; }
            }
            if (picked != null) {
                String url = picked.getURL();
                if (url == null) { return; }
                if (url.startsWith("http://") || url.startsWith("https://")
                        || url.startsWith("mailto:") || url.startsWith("tel:")) {
                    openUrl(url);
                } else {
                    openLocalPath(url);
                }
            }
        } catch (Exception e) { }
    }

    void attachLinkAndCopy(final TextView t, final String copyAll) {
        final float[] down = new float[2];
        final boolean[] moved = { false };
        final boolean[] longPressed = { false };
        final Runnable[] lp = new Runnable[1];
        t.setOnTouchListener((v, ev) -> {
            switch (ev.getActionMasked()) {
                case android.view.MotionEvent.ACTION_DOWN:
                    down[0] = ev.getX();
                    down[1] = ev.getY();
                    moved[0] = false;
                    longPressed[0] = false;
                    v.setPressed(true);
                    lp[0] = () -> {
                        longPressed[0] = true;
                        v.performHapticFeedback(android.view.HapticFeedbackConstants.LONG_PRESS);
                        showMessageActions(copyAll);
                    };
                    t.postDelayed(lp[0], 480);
                    return true;
                case android.view.MotionEvent.ACTION_MOVE:
                    if (!moved[0] && (Math.abs(ev.getX() - down[0]) > dp(10)
                            || Math.abs(ev.getY() - down[1]) > dp(10))) {
                        moved[0] = true;
                        if (lp[0] != null) { t.removeCallbacks(lp[0]); }
                    }
                    return true;
                case android.view.MotionEvent.ACTION_UP:
                    if (lp[0] != null) { t.removeCallbacks(lp[0]); }
                    v.setPressed(false);
                    if (!moved[0] && !longPressed[0]) {
                        openLinkAt(t, ev.getX(), ev.getY());
                    }
                    return true;
                case android.view.MotionEvent.ACTION_CANCEL:
                    if (lp[0] != null) { t.removeCallbacks(lp[0]); }
                    v.setPressed(false);
                    return true;
            }
            return false;
        });
        t.setOnLongClickListener(v -> { showMessageActions(copyAll); return true; });
    }

    View userBubble(String text, org.json.JSONArray images) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.END);
        row.setPadding(0, dp(10), 0, dp(4));
        boolean hasImgs = images != null && images.length() > 0;
        if (!hasMeme(text) && !hasImgs && text.length() <= TEXT_RENDER_LIMIT) {
            TextView b = (TextView) richText(text, 15, INK, text);
            b.setBackground(round(BUBBLE, 18));
            b.setPadding(dp(14), dp(9), dp(14), dp(9));
            row.addView(b);
            return row;
        }
        LinearLayout bubble = new LinearLayout(this);
        bubble.setOrientation(LinearLayout.VERTICAL);
        bubble.setBackground(round(BUBBLE, 18));
        bubble.setPadding(dp(14), dp(9), dp(14), dp(9));
        addImages(bubble, images);
        addMessageText(bubble, text, 15f, INK);
        bubble.setOnLongClickListener(v -> { showMessageActions(text); return true; });
        row.addView(bubble);
        return row;
    }

    View assistantBlock(String text, org.json.JSONArray images) {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(0, dp(10), 0, dp(2));
        addImages(wrap, images);
        addMessageText(wrap, text, 15.5f, INK);
        wrap.setOnLongClickListener(v -> { showMessageActions(text); return true; });
        return wrap;
    }

    // 思考折叠：默认只显示标题，长上下文的思考块不再一次排版进主线程。
    String resolveFilePath(String p) {
        if (p == null) { return ""; }
        String t = p.trim();
        if (t.length() > 2 && t.startsWith("<") && t.endsWith(">")) {
            t = t.substring(1, t.length() - 1).trim();
        }
        if (t.length() == 0) { return ""; }
        if (t.startsWith("file://")) {
            try { t = android.net.Uri.decode(t.substring(7)); } catch (Exception e) { t = t.substring(7); }
            if (t.startsWith("/") && t.length() >= 3 && t.charAt(2) == ':') { t = t.substring(1); }
            t = t.replace('/', '\\');
        } else if (t.indexOf('%') >= 0) {
            try { t = android.net.Uri.decode(t); } catch (Exception e) { }
        }
        boolean abs = (t.length() >= 2 && t.charAt(1) == ':') || t.startsWith("/") || t.startsWith("\\\\");
        if (abs) { return t; }
        String base = currentSessionCwd == null ? "" : currentSessionCwd;
        if (base.length() == 0) { return t; }
        return base + (base.endsWith("\\") || base.endsWith("/") ? "" : "\\") + t.replace("/", "\\");
    }

    void openLocalPath(String path) {
        String full = resolveFilePath(path);
        if (full.length() == 0) { return; }
        int sep = Math.max(full.lastIndexOf('\\'), full.lastIndexOf('/'));
        String name = sep >= 0 ? full.substring(sep + 1) : full;
        String parent = sep > 0 ? full.substring(0, sep) : full;
        if (parent.length() == 2 && parent.charAt(1) == ':') { parent = parent + "\\"; }
        if (name.length() == 0) { return; }
        openFileWithRules(parent, name, name);
    }

    String extOf(String name) {
        if (name == null) { return ""; }
        int slash = Math.max(name.lastIndexOf('\\'), name.lastIndexOf('/'));
        String base = slash >= 0 ? name.substring(slash + 1) : name;
        int dot = base.lastIndexOf('.');
        if (dot < 0 || dot == base.length() - 1) { return ""; }
        return base.substring(dot + 1).toLowerCase();
    }

    boolean isTextExt(String ext) {
        return ext != null && ext.length() > 0 && TEXT_EXTS.contains("|" + ext + "|");
    }

    boolean isKnownOtherExt(String ext) {
        return ext != null && ext.length() > 0 && KNOWN_OTHER_EXTS.contains("|" + ext + "|");
    }

    String defaultModeForExt(String ext) {
        if (ext == null || ext.length() == 0) { return "ask"; }
        if (IMAGE_EXTS.contains("|" + ext + "|")) { return "builtin"; }
        if (TEXT_EXTS.contains("|" + ext + "|")) { return "builtin"; }
        if (KNOWN_OTHER_EXTS.contains("|" + ext + "|")) { return "system"; }
        return "ask";
    }

    String effectiveModeForExt(String ext) {
        String r = fileRules.get(ext);
        if (r != null && r.length() > 0) { return r; }
        return defaultModeForExt(ext);
    }

    String defaultOpenMode(String name) {
        if (isImageName(name)) { return "builtin"; }
        return defaultModeForExt(extOf(name));
    }

    String openModeForFile(String name) {
        String ext = extOf(name);
        String r = fileRules.get(ext);
        if (r != null && r.length() > 0) { return r; }
        return defaultOpenMode(name);
    }

    void rememberOpenRule(String name, String mode) {
        String ext = extOf(name);
        if (ext.length() > 0) {
            fileRules.put(ext, mode);
            saveFileRules();
        }
    }

    void saveFileRules() {
        try {
            org.json.JSONObject o = new org.json.JSONObject();
            for (java.util.Map.Entry<String, String> e : fileRules.entrySet()) {
                o.put(e.getKey(), e.getValue());
            }
            prefs().edit().putString("fileRules", o.toString()).apply();
        } catch (Exception e) { }
    }

    String appLabel(String pkg) {
        try {
            android.content.pm.ApplicationInfo ai = getPackageManager().getApplicationInfo(pkg, 0);
            return String.valueOf(getPackageManager().getApplicationLabel(ai));
        } catch (Exception e) {
            return pkg;
        }
    }

    String ruleLabel(String mode) {
        if ("builtin".equals(mode)) { return "内置查看"; }
        if ("system".equals(mode)) { return "系统选择器"; }
        if ("ask".equals(mode)) { return "每次询问"; }
        if (mode != null && mode.startsWith("app:")) { return "应用：" + appLabel(mode.substring(4)); }
        return mode == null ? "" : mode;
    }

    void openFileWithRules(final String root, final String path, final String name) {
        String mode = openModeForFile(name);
        if ("builtin".equals(mode)) {
            if (isImageName(name)) { openRemoteImage(root, path, name); }
            else { openRemoteFile(root, path, name); }
        } else if ("system".equals(mode)) {
            openExternalFile(root, path, name, null);
        } else if (mode != null && mode.startsWith("app:")) {
            openExternalFile(root, path, name, mode.substring(4));
        } else {
            final String[] opts = { "内置查看", "用系统应用打开", "复制路径" };
            new android.app.AlertDialog.Builder(this)
                    .setTitle("用哪个打开？\n" + name)
                    .setItems(opts, (d, w) -> {
                        if (w == 0) {
                            rememberOpenRule(name, "builtin");
                            if (isImageName(name)) { openRemoteImage(root, path, name); }
                            else { openRemoteFile(root, path, name); }
                        } else if (w == 1) {
                            rememberOpenRule(name, "system");
                            openExternalFile(root, path, name, null);
                        } else {
                            copyText(root + (root.endsWith("\\") || root.endsWith("/") ? "" : "\\")
                                    + path.replace("/", "\\"));
                        }
                    })
                    .setNegativeButton("取消", null)
                    .show();
        }
    }

    void openExternalFile(final String root, final String path, final String name, final String pkg) {
        final int maxBytes = 64 * 1024 * 1024;
        new Thread(() -> {
            final byte[] data = httpGetBytesLimited("/api/files/raw?root=" + android.net.Uri.encode(root)
                    + "&path=" + android.net.Uri.encode(path), maxBytes);
            ui.post(() -> {
                if (data == null) { toastMsg("下载失败或文件太大（上限 64MB）"); return; }
                try {
                    java.io.File dir = new java.io.File(getCacheDir(), "shared");
                    if (!dir.exists()) { dir.mkdirs(); }
                    String safe = name == null ? "file.bin" : name.replaceAll("[\\\\/:*?\"<>|]", "_");
                    if (safe.length() == 0) { safe = "file.bin"; }
                    java.io.File f = new java.io.File(dir, safe);
                    java.io.FileOutputStream fos = new java.io.FileOutputStream(f);
                    fos.write(data);
                    fos.close();
                    android.net.Uri uri = android.net.Uri.parse("content://com.dsh.remote.share/"
                            + android.net.Uri.encode(safe));
                    String ext = extOf(safe);
                    String mime = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
                    if (mime == null) { mime = "application/octet-stream"; }
                    android.content.Intent base = new android.content.Intent(android.content.Intent.ACTION_VIEW);
                    base.setDataAndType(uri, mime);
                    base.addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION
                            | android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    boolean launched = false;
                    if (pkg != null && pkg.length() > 0) {
                        try {
                            android.content.Intent i = new android.content.Intent(base);
                            i.setPackage(pkg);
                            startActivity(i);
                            launched = true;
                        } catch (Exception e) { }
                    }
                    if (!launched) {
                        startActivity(android.content.Intent.createChooser(base, "选择打开方式"));
                    }
                } catch (Exception e) {
                    toastMsg("打开失败：" + e.getMessage());
                }
            });
        }).start();
    }

    void showFileRulesMenu() {
        final java.util.TreeSet<String> exts = new java.util.TreeSet<>();
        for (String s : (TEXT_EXTS + KNOWN_OTHER_EXTS + IMAGE_EXTS).split("\\|")) {
            if (s != null && s.length() > 0) { exts.add(s); }
        }
        exts.addAll(fileRules.keySet());
        final java.util.List<String> list = new java.util.ArrayList<>(exts);
        final String[] items = new String[list.size() + 2];
        items[0] = "添加自定义扩展名…";
        for (int i = 0; i < list.size(); i++) {
            items[i + 1] = "." + list.get(i) + " → " + ruleLabel(effectiveModeForExt(list.get(i)));
        }
        items[items.length - 1] = "恢复自动判断";
        new android.app.AlertDialog.Builder(this)
                .setTitle("文件打开方式（点击一项修改）")
                .setItems(items, (d, w) -> {
                    if (w == 0) { askAddFileRule(); }
                    else if (w == items.length - 1) {
                        fileRules.clear();
                        saveFileRules();
                        toastMsg("已恢复自动判断");
                        openSettings();
                    } else {
                        chooseFileRuleMode(list.get(w - 1));
                    }
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    void askAddFileRule() {
        final EditText e = new EditText(this);
        e.setHint("例如 pdf、docx、bat（不带点）");
        new android.app.AlertDialog.Builder(this)
                .setTitle("添加扩展名规则")
                .setView(e)
                .setPositiveButton("下一步", (d, w) -> {
                    String ext = e.getText().toString().trim().toLowerCase();
                    if (ext.startsWith(".")) { ext = ext.substring(1); }
                    if (ext.length() == 0) { toastMsg("请输入扩展名"); return; }
                    chooseFileRuleMode(ext);
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void chooseFileRuleMode(final String ext) {
        final String current = effectiveModeForExt(ext);
        final String[] opts = { "内置查看", "系统选择器", "指定应用…", "恢复自动判断" };
        new android.app.AlertDialog.Builder(this)
                .setTitle("." + ext + "（当前：" + ruleLabel(current) + "）")
                .setItems(opts, (d, w) -> {
                    if (w == 0) { fileRules.put(ext, "builtin"); saveFileRules(); openSettings(); }
                    else if (w == 1) { fileRules.put(ext, "system"); saveFileRules(); openSettings(); }
                    else if (w == 2) { chooseAppForExt(ext); }
                    else if (w == 3) { fileRules.remove(ext); saveFileRules(); openSettings(); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void chooseAppForExt(final String ext) {
        String mime = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext);
        if (mime == null) { mime = "*/*"; }
        android.content.Intent probe = new android.content.Intent(android.content.Intent.ACTION_VIEW).setType(mime);
        final java.util.List<android.content.pm.ResolveInfo> list =
                getPackageManager().queryIntentActivities(probe, 0);
        final java.util.LinkedHashMap<String, String> pkgs = new java.util.LinkedHashMap<>();
        for (android.content.pm.ResolveInfo ri : list) {
            String p = ri.activityInfo.packageName;
            if (!pkgs.containsKey(p)) {
                pkgs.put(p, String.valueOf(ri.loadLabel(getPackageManager())) + " (" + p + ")");
            }
        }
        if (pkgs.isEmpty()) { toastMsg("没有找到可打开该类型的应用"); return; }
        final java.util.List<String> pkgList = new java.util.ArrayList<>(pkgs.keySet());
        final String[] labels = new String[pkgList.size()];
        for (int i = 0; i < pkgList.size(); i++) { labels[i] = pkgs.get(pkgList.get(i)); }
        new android.app.AlertDialog.Builder(this)
                .setTitle("选择应用（." + ext + "）")
                .setItems(labels, (d, w) -> {
                    fileRules.put(ext, "app:" + pkgList.get(w));
                    saveFileRules();
                    openSettings();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    View generatedFilesRow(org.json.JSONArray files) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(0, dp(6), 0, dp(2));
        box.addView(tv("生成的文件", 12, MUTED));
        for (int i = 0; i < files.length(); i++) {
            final String full = resolveFilePath(files.optString(i));
            if (full.length() == 0) { continue; }
            TextView chip = tv(full, 13, BLUE);
            chip.setBackground(round(BUBBLE, 10));
            chip.setPadding(dp(10), dp(8), dp(10), dp(8));
            chip.setOnClickListener(v -> openLocalPath(full));
            chip.setOnLongClickListener(v -> { copyText(full); return true; });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.topMargin = dp(4);
            box.addView(chip, lp);
        }
        return box;
    }

    View thinkBlock(final String text, final String label, final String key, long thinkMs) {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(0, dp(8), 0, 0);
        final String timeLabel = thinkMs > 0 ? " " + fmtDuration(thinkMs) : "";
        final String headCollapsed = label + timeLabel + "（" + text.length() + " 字，点击展开）";
        final String headClosed = label + timeLabel + "（" + text.length() + " 字）";
        final String headOpen = label + timeLabel + "（点击收起）";
        final TextView head = tv(headCollapsed, 13, MUTED);
        final TextView body = tv("", 13, MUTED);
        body.setLineSpacing(dp(4), 1f);
        final boolean startOpen;
        final boolean clickable;
        if (thinkMode == 0) {
            startOpen = true;
            clickable = true;
        } else if (thinkMode == 2) {
            startOpen = false;
            clickable = false;
        } else {
            // 选择展开：默认折叠；用户在本会话里手动展开/收起的保持住
            clickable = true;
            startOpen = key != null && thinkOpenKeys.contains(key) ? true
                    : key != null && thinkClosedKeys.contains(key) ? false : false;
        }
        final boolean[] loaded = { false };
        if (startOpen) { body.setText(text); loaded[0] = true; }
        body.setVisibility(startOpen ? View.VISIBLE : View.GONE);
        head.setText(startOpen ? headOpen : (clickable ? headCollapsed : headClosed));
        if (clickable) {
            head.setOnClickListener(v -> {
                boolean show = body.getVisibility() != View.VISIBLE;
                if (show && !loaded[0]) { body.setText(text); loaded[0] = true; }
                body.setVisibility(show ? View.VISIBLE : View.GONE);
                head.setText(show ? headOpen : headCollapsed);
                if (key != null && thinkMode == 1) {
                    if (show) {
                        thinkOpenKeys.add(key);
                        thinkClosedKeys.remove(key);
                    } else {
                        thinkClosedKeys.add(key);
                        thinkOpenKeys.remove(key);
                    }
                }
            });
        }
        wrap.addView(head);
        wrap.addView(body);
        return wrap;
    }

    View actionRow() {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dp(8), 0, dp(10));
        String[] labels = { "复制", "赞", "踩", "朗读", "分享", "存档", "重试" };
        for (String s : labels) {
            TextView t = tv(s, 12.5f, MUTED);
            t.setPadding(0, dp(4), dp(18), dp(4));
            if (s.equals("复制")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> copyText(lastAssistantText));
            } else if (s.equals("重试")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> retryLast());
            } else if (s.equals("赞")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> postFeedback("positive"));
            } else if (s.equals("踩")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> postFeedback("negative"));
            } else if (s.equals("朗读")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> speak(lastAssistantText));
            } else if (s.equals("分享")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> shareText(lastAssistantText));
            } else if (s.equals("存档")) {
                t.setTextColor(BLUE);
                t.setOnClickListener(v -> saveText(lastAssistantText));
            }
            row.addView(t);
        }
        return row;
    }

    View buildComposer() {
        LinearLayout wrap = new LinearLayout(this);
        wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(dp(12), dp(6), dp(12), dp(14));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(roundStroke(CARD, 22, LINE));
        card.setPadding(dp(16), dp(14), dp(16), dp(12));
        card.setElevation(dp(4));

        pendingImagesBox = new LinearLayout(this);
        pendingImagesBox.setOrientation(LinearLayout.HORIZONTAL);
        pendingImagesBox.setVisibility(View.GONE);
        android.widget.HorizontalScrollView thumbScroll = new android.widget.HorizontalScrollView(this);
        thumbScroll.setHorizontalScrollBarEnabled(false);
        thumbScroll.addView(pendingImagesBox);
        LinearLayout.LayoutParams tslp = new LinearLayout.LayoutParams(-1, -2);
        tslp.bottomMargin = dp(6);
        card.addView(thumbScroll, tslp);

        imageChipView = tv("", 12.5f, BLUE);
        imageChipView.setBackground(round(BUBBLE, 999));
        imageChipView.setPadding(dp(10), dp(4), dp(10), dp(4));
        imageChipView.setVisibility(View.GONE);
        imageChipView.setOnClickListener(v -> {
            pendingImages.clear();
            pendingFileData = null;
            pendingFileName = null;
            updateImageChip();
        });
        LinearLayout.LayoutParams ilp = new LinearLayout.LayoutParams(-2, -2);
        ilp.bottomMargin = dp(6);
        card.addView(imageChipView, ilp);
        updateImageChip();

        EditText input = new EditText(this);
        chatInput = input;
        input.setHint("发消息或语音输入");
        input.setHintTextColor(Color.parseColor("#B4B8C0"));
        input.setTextSize(15);
        input.setTextColor(INK);
        input.setBackground(null);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setMinLines(1);
        input.setMaxLines(4);
        LinearLayout inputRow = new LinearLayout(this);
        inputRow.setOrientation(LinearLayout.HORIZONTAL);
        inputRow.setGravity(Gravity.CENTER_VERTICAL);
        inputRow.addView(input, new LinearLayout.LayoutParams(0, -2, 1f));
        voiceBtn = tv("语音", 13, BLUE);
        voiceBtn.setBackground(round(BUBBLE, 999));
        voiceBtn.setPadding(dp(10), dp(7), dp(10), dp(7));
        voiceBtn.setOnClickListener(v -> toggleVoiceInput());
        LinearLayout.LayoutParams vlp = new LinearLayout.LayoutParams(-2, -2);
        vlp.leftMargin = dp(6);
        inputRow.addView(voiceBtn, vlp);
        card.addView(inputRow, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout chips = new LinearLayout(this);
        chips.setOrientation(LinearLayout.HORIZONTAL);
        chips.setGravity(Gravity.CENTER_VERTICAL);
        chips.setPadding(0, dp(8), 0, 0);

        modelChip = chip(modelLabel(), false);
        modelChip.setSingleLine(true);
        modelChip.setEllipsize(android.text.TextUtils.TruncateAt.END);
        modelChip.setOnClickListener(v -> showModelPicker());
        LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(0, -2, 1f);
        mlp.rightMargin = dp(8);
        chips.addView(modelChip, mlp);

        permChip = chip(permLabel(), true);
        permChip.setOnClickListener(v -> showPermPicker());
        chips.addView(permChip);


        TextView add = tv("＋", 22, INK);
        add.setPadding(dp(8), 0, dp(8), dp(2));
        add.setOnClickListener(v -> showPlusMenu());
        chips.addView(add);

        stopBtn = tv("■", 15, Color.WHITE);
        stopBtn.setGravity(Gravity.CENTER);
        stopBtn.setBackground(round(Color.parseColor("#9AA0AB"), 18));
        stopBtn.setVisibility(View.GONE);
        stopBtn.setOnClickListener(v -> { cancelTurn(); hideKeyboard(); });
        LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(dp(36), dp(36));
        tlp.leftMargin = dp(6);
        chips.addView(stopBtn, tlp);

        TextView send = tv("↑", 18, Color.WHITE);
        send.setGravity(Gravity.CENTER);
        send.setBackground(round(BLUE, 18));
        send.setOnClickListener(v -> {
            if (voiceListening) { stopVoiceAll(); }
            String text = input.getText().toString().trim();
            if (text.length() == 0 && pendingImages.isEmpty() && pendingFileData == null) { hideKeyboard(); return; }
            input.setText("");
            hideKeyboard();
            sendMessage(text);
        });
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(dp(36), dp(36));
        slp.leftMargin = dp(6);
        chips.addView(send, slp);

        card.addView(chips, new LinearLayout.LayoutParams(-1, -2));
        wrap.addView(card);
        return wrap;
    }

    TextView chip(String label, boolean on) {
        final TextView t = tv(label, 13, on ? BLUE : INK);
        t.setBackground(round(on ? BUBBLE : SOFT, 999));
        t.setPadding(dp(12), dp(8), dp(12), dp(8));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.rightMargin = dp(8);
        t.setLayoutParams(lp);
        return t;
    }

    String effortName(String id) {
        if ("off".equals(id)) return "关";
        if ("low".equals(id)) return "低";
        if ("high".equals(id)) return "高";
        if ("max".equals(id)) return "最大";
        return id;
    }

    String modelDisplayName() {
        if (modelCatalog != null && curModelId.length() > 0) {
            try {
                org.json.JSONArray groups = modelCatalog.optJSONArray("groups");
                if (groups != null) {
                    String fallback = "";
                    for (int i = 0; i < groups.length(); i++) {
                        org.json.JSONObject g = groups.getJSONObject(i);
                        boolean sameProvider = curProvider.length() == 0 || curProvider.equals(g.optString("id"));
                        org.json.JSONArray ms = g.optJSONArray("models");
                        if (ms == null) { continue; }
                        for (int k = 0; k < ms.length(); k++) {
                            org.json.JSONObject m = ms.getJSONObject(k);
                            if (!curModelId.equals(m.optString("id"))) { continue; }
                            if (sameProvider) { return m.optString("name"); }
                            if (fallback.length() == 0) { fallback = m.optString("name"); }
                        }
                    }
                    if (fallback.length() > 0) { return fallback; }
                }
            } catch (Exception e) { }
        }
        return curModelId;
    }

    String modelLabel() {
        if (curModelId.length() == 0) return "模型";
        String n = modelDisplayName();
        if (curEffortId.length() == 0) return n;
        return n + " · " + effortName(curEffortId);
    }

    String permLabel() {
        if ("read-only".equals(curPermValue)) return "只读";
        if ("workspace-write".equals(curPermValue)) return "工作区可写";
        if ("danger-full-access".equals(curPermValue)) return "完全权限";
        return curPermValue.length() == 0 ? "权限" : curPermValue;
    }

    void refreshChips() {
        if (modelChip != null) modelChip.setText(modelLabel());
        if (permChip != null) permChip.setText(permLabel());
    }

    void loadContext(final Runnable then) {
        final String sid = currentSid;
        new Thread(() -> {
            final String res = httpGet("/api/dsh/context" + (sid == null ? "" : "?sid=" + sid));
            ui.post(() -> {
                String nowSid = currentSid;
                boolean stale = (sid == null) ? (nowSid != null) : !sid.equals(nowSid);
                if (stale) { return; }
                if (res != null) { applyContext(res, sid); }
                if (then != null) { then.run(); }
            });
        }).start();
    }

    void applyContext(String res, String sid) {
        try {
            org.json.JSONObject o = new org.json.JSONObject(res);
            if (!o.optBoolean("ok")) { return; }
            org.json.JSONObject mo = o.optJSONObject("model");
            if (mo != null) {
                if (mo.optJSONObject("catalog") != null) { modelCatalog = mo.optJSONObject("catalog"); }
                org.json.JSONObject cur = mo.optJSONObject("current");
                if (cur != null && cur.optString("model").length() > 0) {
                    curProvider = cur.optString("provider");
                    curModelId = cur.optString("model");
                    curEffortId = cur.optString("reasoningEffort");
                    if (sid == null) {
                        // 首页/新会话：用上次选择的模型，而不是 DSH 目录默认值（当前目录默认是 Ollama）
                        if (lastModel.length() > 0) {
                            curProvider = lastProvider;
                            curModelId = lastModel;
                            curEffortId = lastEffort;
                        }
                    } else if (!applyLastModelAfterLoad) {
                        lastProvider = curProvider;
                        lastModel = curModelId;
                        lastEffort = curEffortId;
                        prefs().edit().putString("lastProvider", lastProvider)
                                .putString("lastModel", lastModel).putString("lastEffort", lastEffort).apply();
                    }
                } else if (sid == null && lastModel.length() > 0) {
                    curProvider = lastProvider;
                    curModelId = lastModel;
                    curEffortId = lastEffort;
                }
            }
            String ap = o.optString("agentPreset");
            if (ap.length() > 0) { currentPreset = ap; refreshModeBtn(); }
            org.json.JSONObject po = o.optJSONObject("permission");
            if (po != null) {
                if (po.optJSONObject("catalog") != null) { permCatalog = po.optJSONObject("catalog"); }
                String cur = po.optString("current");
                if (cur.length() > 0) { curPermValue = cur; }
            }
            refreshChips();
        } catch (Exception e) { }
    }

    void postModel(final String provider, final String model, final String effort) {
        curProvider = provider;
        curModelId = model;
        curEffortId = effort == null ? "" : effort;
        lastProvider = provider;
        lastModel = model;
        lastEffort = curEffortId;
        prefs().edit().putString("lastProvider", lastProvider)
                .putString("lastModel", lastModel).putString("lastEffort", lastEffort).apply();
        if (currentSid == null && !userPickedMode) {
            if ("ollama".equals(provider)) {
                currentPreset = "minimal";
            } else if ("minimal".equals(currentPreset)) {
                currentPreset = "standard";
            }
            refreshModeBtn();
        }
        refreshChips();
        final String sid = currentSid;
        if (sid == null) { pendingModel = true; return; }
        new Thread(() -> {
            String json = "{\"sid\":\"" + jsonEsc(sid) + "\",\"provider\":\"" + jsonEsc(provider)
                    + "\",\"model\":\"" + jsonEsc(model) + "\""
                    + (effort == null || effort.length() == 0 ? "" : ",\"reasoningEffort\":\"" + jsonEsc(effort) + "\"")
                    + "}";
            ui.post(() -> toastMsg("正在切换模型…"));
            final String res = httpPost("/api/dsh/model", json);
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res == null ? "{\"ok\":false,\"error\":\"connect_failed\"}" : res);
                    if (!o.optBoolean("ok")) {
                        toastMsg("切换模型失败：" + o.optString("error"));
                        loadContext(null);
                    }
                } catch (Exception e) {
                    toastMsg("切换模型失败");
                }
            });
        }).start();
    }

    void postPermission(final String preset) {
        curPermValue = preset;
        refreshChips();
        final String sid = currentSid;
        if (sid == null) { pendingPerm = true; return; }
        new Thread(() -> {
            httpPost("/api/dsh/permission", "{\"sid\":\"" + jsonEsc(sid) + "\",\"preset\":\"" + jsonEsc(preset) + "\"}");
        }).start();
    }

    void flushPending() {
        if (currentSid == null) { return; }
        if (pendingModel && curModelId.length() > 0) {
            pendingModel = false;
            postModel(curProvider, curModelId, curEffortId);
        }
        if (pendingPerm && curPermValue.length() > 0) {
            pendingPerm = false;
            postPermission(curPermValue);
        }
    }

    interface Picker { void onPick(String value); }

    View sheetView;
    Runnable sheetBackRunnable = null;

    void closeSheet() {
        if (sheetView != null) {
            root.removeView(sheetView);
            sheetView = null;
        }
        sheetBackRunnable = null;
    }

    void showSheet(String title, String[][] items, final Picker picker) {
        String[] values = new String[items.length];
        for (int i = 0; i < items.length; i++) { values[i] = items[i][0]; }
        showSheetValues(title, items, values, picker, null);
    }

    void showSheetValues(String title, String[][] items, final String[] values,
                         final Picker picker, final Runnable back) {
        hideKeyboard();
        if (sheetView != null) {
            root.removeView(sheetView);
            sheetView = null;
        }
        sheetBackRunnable = back;
        FrameLayout host = new FrameLayout(this);
        host.setBackgroundColor(Color.parseColor("#55000000"));
        host.setOnClickListener(v -> closeSheet());

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(CARD);
        panel.setPadding(dp(16), dp(18), dp(16), dp(18));
        panel.setOnClickListener(v -> { });

        LinearLayout headRow = new LinearLayout(this);
        headRow.setOrientation(LinearLayout.HORIZONTAL);
        headRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView backBtn = tv("‹", 26, INK);
        backBtn.setPadding(dp(2), 0, dp(14), dp(4));
        backBtn.setOnClickListener(v -> {
            if (sheetBackRunnable != null) {
                Runnable r = sheetBackRunnable;
                sheetBackRunnable = null;
                r.run();
            } else {
                closeSheet();
            }
        });
        headRow.addView(backBtn);
        TextView head = tv(title, 16, INK);
        head.setTypeface(Typeface.DEFAULT_BOLD);
        headRow.addView(head, new LinearLayout.LayoutParams(0, -2, 1f));
        panel.addView(headRow, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout rowsBox = new LinearLayout(this);
        rowsBox.setOrientation(LinearLayout.VERTICAL);
        for (int i = 0; i < items.length; i++) {
            final String[] it = items[i];
            final String val = values[i];
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.VERTICAL);
            row.setPadding(dp(6), dp(14), dp(6), dp(14));
            row.addView(tv(it[0], 15.5f, INK));
            if (it.length > 1 && it[1] != null && it[1].length() > 0) {
                row.addView(tv(it[1], 12.5f, MUTED));
            }
            row.setOnClickListener(v -> {
                closeSheet();
                if (picker != null) picker.onPick(val);
            });
            rowsBox.addView(row);
            View line = new View(this);
            line.setBackgroundColor(LINE);
            rowsBox.addView(line, new LinearLayout.LayoutParams(-1, dp(1)));
        }
        ScrollView rowScroll = new ScrollView(this);
        rowScroll.addView(rowsBox);
        int maxH = (int) (getResources().getDisplayMetrics().heightPixels * 0.62f);
        int wantH = Math.min(maxH, items.length * dp(62));
        panel.addView(rowScroll, new LinearLayout.LayoutParams(-1, Math.max(dp(80), wantH)));

        TextView cancel = tv("取消", 14, MUTED);
        cancel.setPadding(0, dp(14), 0, 0);
        cancel.setOnClickListener(v -> closeSheet());
        panel.addView(cancel);

        host.addView(panel, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
        root.addView(host, new FrameLayout.LayoutParams(-1, -1));
        sheetView = host;
    }

    String groupLabel(String id, String name) {
        if ("deepseek-official".equals(id)) { return "DeepSeek（官方 API Key）"; }
        if ("deepseek-account".equals(id)) { return "DeepSeek Account（账号额度）"; }
        if ("deepseek-free".equals(id)) { return "DeepSeek 免费版"; }
        if ("ollama".equals(id)) { return "Ollama（本地 · 免费）"; }
        if ("our-free-model".equals(id)) { return "Our Free Model（免费）"; }
        if ("our-free-model-region".equals(id)) { return "Our Free Model（免费 · 地区受限）"; }
        String base = (name == null || name.length() == 0) ? id : name;
        if ("codearts".equals(id) || "buddy".equals(id) || "lobsterai".equals(id)
                || "qodercn".equals(id) || "loomy".equals(id) || "zcode".equals(id)) {
            return base + "（需登录渠道）";
        }
        return base;
    }

    void showModelPicker() {
        if (modelCatalog == null) {
            loadContext(() -> { if (modelCatalog != null) { showModelPicker(); } });
            return;
        }
        try {
            java.util.List<String[]> items = new java.util.ArrayList<>();
            java.util.List<String> values = new java.util.ArrayList<>();
            org.json.JSONArray groups = modelCatalog.optJSONArray("groups");
            if (groups != null) {
                for (int i = 0; i < groups.length(); i++) {
                    org.json.JSONObject g = groups.getJSONObject(i);
                    org.json.JSONArray ms = g.optJSONArray("models");
                    if (ms == null || ms.length() == 0) { continue; }
                    String id = g.optString("id");
                    String name = g.optString("name");
                    String desc = ms.length() + " 个模型";
                    if (id.equals(curProvider)) { desc = "当前 · " + desc; }
                    items.add(new String[]{ groupLabel(id, name), desc });
                    values.add(id);
                }
            }
            if (items.isEmpty()) { return; }
            showSheetValues("选择模型（厂商）", items.toArray(new String[0][]),
                    values.toArray(new String[0]), v -> showModelsOfGroup(v), null);
        } catch (Exception e) { }
    }

    void showModelsOfGroup(final String providerId) {
        if (modelCatalog == null) { return; }
        try {
            org.json.JSONArray groups = modelCatalog.optJSONArray("groups");
            if (groups == null) { return; }
            for (int i = 0; i < groups.length(); i++) {
                org.json.JSONObject g = groups.getJSONObject(i);
                String provider = g.optString("id");
                if (!provider.equals(providerId)) { continue; }
                org.json.JSONArray ms = g.optJSONArray("models");
                if (ms == null) { return; }
                java.util.List<String[]> items = new java.util.ArrayList<>();
                java.util.List<String> values = new java.util.ArrayList<>();
                for (int k = 0; k < ms.length(); k++) {
                    org.json.JSONObject m = ms.getJSONObject(k);
                    String id = m.optString("id");
                    String desc = m.optString("description");
                    if (desc.length() > 80) { desc = desc.substring(0, 80) + "…"; }
                    if (provider.equals(curProvider) && id.equals(curModelId)) {
                        desc = "当前" + (desc.length() > 0 ? " · " + desc : "");
                    }
                    items.add(new String[]{ m.optString("name", id), desc });
                    values.add(id);
                }
                showSheetValues(groupLabel(provider, g.optString("name", provider)), items.toArray(new String[0][]),
                        values.toArray(new String[0]), v -> pickModelById(provider, v),
                        () -> showModelPicker());
                return;
            }
        } catch (Exception e) { }
    }

    void pickModelById(String provider, String model) {
        if (modelCatalog == null) { return; }
        try {
            org.json.JSONArray groups = modelCatalog.optJSONArray("groups");
            if (groups != null) {
                for (int i = 0; i < groups.length(); i++) {
                    org.json.JSONObject g = groups.getJSONObject(i);
                    if (!provider.equals(g.optString("id"))) { continue; }
                    org.json.JSONArray ms = g.optJSONArray("models");
                    if (ms == null) { continue; }
                    for (int k = 0; k < ms.length(); k++) {
                        org.json.JSONObject m = ms.getJSONObject(k);
                        if (!model.equals(m.optString("id"))) { continue; }
                        org.json.JSONObject reasoning = m.optJSONObject("reasoning");
                        if (reasoning == null || reasoning.optJSONArray("efforts") == null) {
                            postModel(provider, model, "");
                        } else {
                            showEffortPicker(provider, model, reasoning);
                        }
                        return;
                    }
                }
            }
        } catch (Exception e) { }
        postModel(provider, model, "");
    }

    void showEffortPicker(final String provider, final String model, org.json.JSONObject reasoning) {
        try {
            org.json.JSONArray efforts = reasoning.optJSONArray("efforts");
            String def = reasoning.optString("defaultEffort");
            java.util.List<String[]> items = new java.util.ArrayList<>();
            for (int i = 0; i < efforts.length(); i++) {
                org.json.JSONObject e = efforts.getJSONObject(i);
                String id = e.optString("id");
                String desc = e.optString("description");
                if (id.equals(def)) { desc = "默认 · " + desc; }
                items.add(new String[]{ e.optString("name"), desc, id });
            }
            if (items.isEmpty()) { postModel(provider, model, ""); return; }
            showSheet("推理等级", items.toArray(new String[0][]), v -> {
                // 用显示名反查 id
                try {
                    for (int i = 0; i < efforts.length(); i++) {
                        org.json.JSONObject e = efforts.getJSONObject(i);
                        if (v.equals(e.optString("name"))) {
                            postModel(provider, model, e.optString("id"));
                            return;
                        }
                    }
                } catch (Exception ex) { }
                postModel(provider, model, "");
            });
        } catch (Exception e) { postModel(provider, model, ""); }
    }

    void showModePicker() {
        if (presetList == null) {
            new Thread(() -> {
                final String res = httpGet("/api/dsh/presets");
                ui.post(() -> {
                    try {
                        if (res != null) {
                            org.json.JSONArray arr = new org.json.JSONObject(res).optJSONArray("presets");
                            if (arr != null) { presetList = new org.json.JSONObject().put("presets", arr); }
                        }
                    } catch (Exception e) { }
                    showModePicker();
                });
            }).start();
            return;
        }
        try {
            org.json.JSONArray arr = presetList.optJSONArray("presets");
            if (arr == null || arr.length() == 0) { return; }
            java.util.List<String[]> items = new java.util.ArrayList<>();
            for (int i = 0; i < arr.length(); i++) {
                org.json.JSONObject p = arr.getJSONObject(i);
                String id = p.optString("id");
                String desc = presetDesc(id);
                if (p.optBoolean("isDefault")) { desc = "默认 · " + desc; }
                if (id.equals(currentPreset)) { desc = desc + "  ·  当前"; }
                items.add(new String[]{ presetName(id), desc });
            }
            showSheet("模式（agentPreset）", items.toArray(new String[0][]), v -> pickPresetByName(v));
        } catch (Exception e) { }
    }

    void pickPresetByName(String label) {
        if (presetList == null) { return; }
        try {
            org.json.JSONArray arr = presetList.optJSONArray("presets");
            for (int i = 0; i < arr.length(); i++) {
                String id = arr.getJSONObject(i).optString("id");
                if (presetName(id).equals(label)) { applyPreset(id); return; }
            }
        } catch (Exception e) { }
    }

    void applyPreset(final String id) {
        userPickedMode = true;
        currentPreset = id;
        refreshModeBtn();
        final String sid = currentSid;
        if (sid == null) { return; }
        new Thread(() -> {
            final String res = httpPost("/api/dsh/preset", "{\"sid\":\"" + jsonEsc(sid) + "\",\"preset\":\"" + jsonEsc(id) + "\"}");
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok") && "session_started".equals(o.optString("error"))) {
                        android.widget.Toast.makeText(this, "这个会话已经开聊了，换模式请先新建会话",
                                android.widget.Toast.LENGTH_LONG).show();
                    }
                } catch (Exception e) { }
            });
        }).start();
    }
    void showPermPicker() {
        if (permCatalog == null) {
            loadContext(() -> { if (permCatalog != null) { showPermPicker(); } });
            return;
        }
        try {
            org.json.JSONArray opts = permCatalog.optJSONArray("options");
            if (opts == null) { return; }
            java.util.List<String[]> items = new java.util.ArrayList<>();
            for (int i = 0; i < opts.length(); i++) {
                org.json.JSONObject o = opts.getJSONObject(i);
                String value = o.optString("value");
                items.add(new String[]{ o.optString("name", value), permDesc(value) + (value.equals(curPermValue) ? "  ·  当前" : ""), value });
            }
            if (items.isEmpty()) { return; }
            showSheet("权限", items.toArray(new String[0][]), v -> {
                // v 是 name，反查 value
                try {
                    for (int i = 0; i < opts.length(); i++) {
                        org.json.JSONObject o = opts.getJSONObject(i);
                        if (v.equals(o.optString("name", o.optString("value")))) {
                            postPermission(o.optString("value"));
                            return;
                        }
                    }
                } catch (Exception ex) { }
            });
        } catch (Exception e) { }
    }

    String presetName(String id) {
        if ("minimal".equals(id)) return "极简模式";
        if ("standard".equals(id)) return "标准模式";
        if ("ptc".equals(id)) return "PTC 模式";
        if ("cordis".equals(id)) return "Cordis 模式";
        return id == null || id.length() == 0 ? "模式" : id;
    }

    String presetDesc(String id) {
        if ("minimal".equals(id)) return "默认，只给最基本的工具（本地 Ollama 推荐）";
        if ("standard".equals(id)) return "完整编码助手：终端 / 文件 / 指令";
        if ("ptc".equals(id)) return "程序化工具调用";
        if ("cordis".equals(id)) return "Cordis 运行时编排";
        return "";
    }

    void refreshModeBtn() {
        if (modeBtn != null) { modeBtn.setText(presetName(currentPreset)); }
    }

    String permDesc(String value) {
        if ("read-only".equals(value)) return "只看不改，最安全";
        if ("workspace-write".equals(value)) return "可读写当前工作区";
        if ("danger-full-access".equals(value)) return "任意命令与文件操作";
        return "";
    }

    ImageView memeThumb(final String desc) {
        final ImageView iv = new ImageView(this);
        iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
        iv.setBackground(round(SOFT, 10));
        final String key = "meme:" + desc;
        Bitmap cached = memeCache.get(key);
        if (cached != null) { iv.setImageBitmap(cached); return iv; }
        if (imgLoading.add(key)) {
            imgPool.execute(() -> {
                byte[] data = httpGetBytes("/api/dsh/meme/image?desc=" + enc(desc));
                final Bitmap bmp = data == null ? null : decodeMeme(data);
                ui.post(() -> {
                    imgLoading.remove(key);
                    if (bmp != null) {
                        memeCache.put(key, bmp);
                        try { iv.setImageBitmap(bmp); } catch (Exception e) { }
                    }
                });
            });
        }
        return iv;
    }

    void loadMemeBatch(final LinearLayout grid, final String q, final int batch) {
        final int batchSize = 24;
        final int offset = batch * batchSize;
        new Thread(() -> {
            String url = "/api/dsh/memes?limit=" + batchSize + "&offset=" + offset
                    + (q == null || q.length() == 0 ? "" : "&q=" + android.net.Uri.encode(q));
            final String res = httpGet(url);
            ui.post(() -> {
                grid.removeAllViews();
                if (res == null) { grid.addView(tv("连不上电脑端或图库不可用", 13, MUTED)); return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    org.json.JSONArray arr = o.optJSONArray("items");
                    if (arr == null || arr.length() == 0) {
                        grid.addView(tv(batch > 0 ? "没有更多表情了" : "没找到表情", 13, MUTED));
                        return;
                    }
                    LinearLayout row = null;
                    for (int i = 0; i < arr.length(); i++) {
                        if (i % 4 == 0) {
                            row = new LinearLayout(this);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setPadding(0, dp(4), 0, dp(4));
                            grid.addView(row, new LinearLayout.LayoutParams(-1, -2));
                        }
                        final org.json.JSONObject m = arr.getJSONObject(i);
                        final String caption = m.optString("caption");
                        LinearLayout cell = new LinearLayout(this);
                        cell.setOrientation(LinearLayout.VERTICAL);
                        cell.setPadding(dp(3), dp(3), dp(3), dp(3));
                        cell.setOnClickListener(v -> {
                            if (chatInput == null) { toastMsg("请先打开聊天输入框"); return; }
                            String cur = chatInput.getText().toString();
                            if (cur.length() > 0 && !cur.endsWith(" ")) { cur += " "; }
                            chatInput.setText(cur + "[表情: " + caption + "]");
                            chatInput.setSelection(chatInput.getText().length());
                            closeSheet();
                            toastMsg("已插入表情");
                        });
                        ImageView iv = memeThumb(caption);
                        cell.addView(iv, new LinearLayout.LayoutParams(dp(76), dp(76)));
                        TextView ct = tv(caption, 11, MUTED);
                        ct.setMaxLines(2);
                        ct.setEllipsize(android.text.TextUtils.TruncateAt.END);
                        cell.addView(ct, new LinearLayout.LayoutParams(dp(76), -2));
                        row.addView(cell, new LinearLayout.LayoutParams(0, -2, 1f));
                    }
                } catch (Exception e) {
                    grid.addView(tv("表情解析失败", 13, MUTED));
                }
            });
        }).start();
    }

    void openMemePicker() {
        hideKeyboard();
        closeSheet();
        final FrameLayout host = new FrameLayout(this);
        host.setBackgroundColor(Color.parseColor("#55000000"));
        host.setOnClickListener(v -> closeSheet());

        LinearLayout panel = new LinearLayout(this);
        panel.setOrientation(LinearLayout.VERTICAL);
        panel.setBackgroundColor(CARD);
        panel.setPadding(dp(14), dp(34), dp(14), dp(24));
        panel.setOnClickListener(v -> { });

        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setOrientation(LinearLayout.HORIZONTAL);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        TextView back = tv("‹", 26, INK);
        back.setPadding(dp(2), 0, dp(10), dp(4));
        back.setOnClickListener(v -> closeSheet());
        titleRow.addView(back);
        TextView title = tv("表情", 16, INK);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        titleRow.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));
        panel.addView(titleRow);

        LinearLayout searchRow = new LinearLayout(this);
        searchRow.setOrientation(LinearLayout.HORIZONTAL);
        searchRow.setGravity(Gravity.CENTER_VERTICAL);
        searchRow.setPadding(0, dp(8), 0, dp(8));
        final EditText qInput = new EditText(this);
        qInput.setHint("搜索关键词，例如 开心 / 摸鱼 / 无语");
        qInput.setHintTextColor(Color.parseColor("#B4B8C0"));
        qInput.setTextSize(13.5f);
        qInput.setTextColor(INK);
        qInput.setSingleLine(true);
        qInput.setBackground(roundStroke(CARD, 12, LINE));
        qInput.setPadding(dp(12), dp(9), dp(12), dp(9));
        searchRow.addView(qInput, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView searchBtn = tv("搜", 13, Color.WHITE);
        searchBtn.setGravity(Gravity.CENTER);
        searchBtn.setBackground(round(BLUE, 12));
        searchBtn.setPadding(dp(14), dp(10), dp(14), dp(10));
        LinearLayout.LayoutParams sqlp = new LinearLayout.LayoutParams(-2, -2);
        sqlp.leftMargin = dp(8);
        searchRow.addView(searchBtn, sqlp);
        panel.addView(searchRow);

        final LinearLayout grid = new LinearLayout(this);
        grid.setOrientation(LinearLayout.VERTICAL);
        ScrollView sv = new ScrollView(this);
        sv.addView(grid);
        panel.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout bottom = new LinearLayout(this);
        bottom.setOrientation(LinearLayout.HORIZONTAL);
        bottom.setPadding(0, dp(8), 0, 0);
        TextView more = tv("换一批", 13.5f, BLUE);
        more.setPadding(0, dp(8), dp(18), dp(8));
        TextView close = tv("关闭", 13.5f, MUTED);
        close.setPadding(dp(18), dp(8), 0, dp(8));
        close.setOnClickListener(v -> closeSheet());
        bottom.addView(more);
        bottom.addView(close);
        panel.addView(bottom);

        final int[] batch = { 0 };
        final String[] query = { "" };
        final Runnable load = new Runnable() {
            @Override public void run() {
                grid.removeAllViews();
                grid.addView(tv("加载表情中…", 13, MUTED));
                loadMemeBatch(grid, query[0], batch[0]);
            }
        };
        more.setOnClickListener(v -> { batch[0]++; load.run(); });
        Runnable doSearch = () -> { query[0] = qInput.getText().toString().trim(); batch[0] = 0; load.run(); };
        searchBtn.setOnClickListener(v -> doSearch.run());
        qInput.setOnEditorActionListener((v, actionId, event) -> { doSearch.run(); return true; });

        host.addView(panel, new FrameLayout.LayoutParams(-1, -1));
        root.addView(host, new FrameLayout.LayoutParams(-1, -1));
        sheetView = host;
        sheetBackRunnable = null;
        load.run();
    }

    void showPlusMenu() {
        String[][] items = {
            { "表情", "从图库选一张插入对话" },
            { "图片上传", "从相册选择图片" },
            { "文件上传", "选择任意文件" },
            { "刷新", "重新同步电脑端会话" },
            { "拍照", "拍一张发过去" },
        };
        showSheet("更多", items, v -> {
            if (v.equals("表情")) { openMemePicker(); }
            else if (v.equals("图片上传")) { pickImage(); }
            else if (v.equals("拍照")) { takePhoto(); }
            else if (v.equals("文件上传")) { pickFile(); }
        });
    }

    LinearLayout buildDrawer() {
        LinearLayout d = new LinearLayout(this);
        d.setOrientation(LinearLayout.VERTICAL);
        d.setBackgroundColor(BG);
        d.setPadding(dp(14), dp(18), dp(14), dp(12));

        EditText search = new EditText(this);
        search.setHint("搜索对话内容...");
        search.setHintTextColor(Color.parseColor("#9AA0AB"));
        search.setTextSize(14);
        search.setBackground(round(SOFT, 999));
        search.setPadding(dp(16), dp(12), dp(16), dp(12));
        search.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence cs, int a, int b, int c) { }
            public void afterTextChanged(android.text.Editable e) { }
            public void onTextChanged(CharSequence cs, int a, int b, int c) {
                final String q = cs.toString().trim();
                if (searchTask != null) { ui.removeCallbacks(searchTask); }
                if (q.length() == 0) {
                    if (sessionListBox != null) { loadSessions(); }
                    return;
                }
                searchTask = () -> runSearch(q);
                ui.postDelayed(searchTask, 400);
            }
        });
        d.addView(search, new LinearLayout.LayoutParams(-1, -2));

        TextView conn = tv("● " + connStatusLabel(), 12, MUTED);
        conn.setTextColor(connStatusColor());
        conn.setPadding(dp(6), dp(8), dp(6), 0);
        drawerConnStatus = conn;
        d.addView(conn);

        TextView newBtn = tv("＋  新建对话", 14, BLUE);
        newBtn.setPadding(dp(12), dp(12), dp(12), dp(12));
        newBtn.setBackground(round(BUBBLE, 12));
        newBtn.setOnClickListener(v -> { closeDrawer(); newSessionInCurrent(); });
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(-1, -2);
        nlp.topMargin = dp(10);
        d.addView(newBtn, nlp);

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setPadding(dp(4), dp(14), dp(4), dp(6));
        head.addView(tv("会话", 13, MUTED), new LinearLayout.LayoutParams(0, -2, 1f));
        d.addView(head);

        ScrollView sv = new ScrollView(this);
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        sessionListBox = list;
        list.addView(tv("加载中…", 13, MUTED));
        loadSessions();
        sv.addView(list);
        d.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        LinearLayout user = new LinearLayout(this);
        user.setOrientation(LinearLayout.HORIZONTAL);
        user.setGravity(Gravity.CENTER_VERTICAL);
        user.setPadding(dp(4), dp(12), dp(4), dp(6));

        Bitmap abm = loadAvatarBitmap();
        View avatarView;
        if (abm != null) {
            ImageView iv = new ImageView(this);
            iv.setImageBitmap(abm);
            iv.setScaleType(ImageView.ScaleType.CENTER_CROP);
            iv.setBackground(round(BLUE, 18));
            iv.setClipToOutline(true);
            avatarView = iv;
        } else {
            String ch = (userName == null || userName.length() == 0) ? "於" : userName.substring(0, 1);
            TextView avatar = tv(ch, 15, Color.WHITE);
            avatar.setGravity(Gravity.CENTER);
            avatar.setBackground(round(BLUE, 18));
            avatarView = avatar;
        }
        user.addView(avatarView, new LinearLayout.LayoutParams(dp(36), dp(36)));

        TextView name = tv("  " + (userName == null || userName.length() == 0 ? "於洪列" : userName), 15, INK);
        user.addView(name, new LinearLayout.LayoutParams(0, -2, 1f));

        TextView more = tv("设置", 13, MUTED);
        user.addView(more);
        user.setOnClickListener(v -> { closeDrawer(); openSettings(); });
        d.addView(user);
        return d;
    }

    View sessionRow(final String sid, String title, boolean running, final String cwd,
                    final boolean pinned, final boolean archived) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        boolean active = sid != null && sid.equals(currentSid);
        row.setBackground(round(active ? BUBBLE : Color.TRANSPARENT, 12));
        row.setPadding(dp(12), dp(14), dp(12), dp(14));
        TextView t = tv(title, 15, active ? BLUE : INK);
        t.setSingleLine(true);
        t.setEllipsize(android.text.TextUtils.TruncateAt.END);
        row.addView(t, new LinearLayout.LayoutParams(0, -2, 1f));
        if (pinned) {
            TextView tag = tv("置顶", 11, BLUE);
            tag.setBackground(round(BUBBLE, 999));
            tag.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(-2, -2);
            tlp.rightMargin = dp(6);
            row.addView(tag, tlp);
        }
        if (archived) {
            TextView tag = tv("已归档", 11, MUTED);
            tag.setBackground(round(SOFT, 999));
            tag.setPadding(dp(6), dp(2), dp(6), dp(2));
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(-2, -2);
            tlp.rightMargin = dp(6);
            row.addView(tag, tlp);
        }
        if (running) {
            row.addView(tv("进行中", 13, BLUE));
        } else {
            TextView more = tv("…", 17, MUTED);
            more.setPadding(dp(8), 0, dp(2), dp(6));
            more.setOnClickListener(v -> showSessionMenu(sid, title, cwd, pinned, archived));
            row.addView(more);
        }
        row.setOnClickListener(v -> {
            currentSessionCwd = cwd == null ? "" : cwd;
            closeDrawer();
            showChat(sid, title);
        });
        return row;
    }

    void runSearch(final String q) {
        new Thread(() -> {
            final String res = httpGet("/api/dsh/search?q=" + android.net.Uri.encode(q));
            ui.post(() -> {
                if (sessionListBox == null || res == null) { return; }
                sessionListBox.removeAllViews();
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    org.json.JSONArray arr = o.optJSONArray("items");
                    int n = arr == null ? 0 : arr.length();
                    if (n == 0) {
                        sessionListBox.addView(tv("没找到「" + q + "」", 13, MUTED));
                        return;
                    }
                    for (int i = 0; i < n; i++) {
                        org.json.JSONObject it = arr.getJSONObject(i);
                        String snippet = it.optString("snippet");
                        sessionListBox.addView(sessionRow(it.optString("sid"), snippet, it.optBoolean("running"), it.optString("cwd"), false, false));
                    }
                } catch (Exception e) { }
            });
        }).start();
    }

    void parseSessionRows(String res, java.util.List<String[]> out) {
        try {
            org.json.JSONArray arr = new org.json.JSONObject(res).optJSONArray("sessions");
            if (arr != null) {
                for (int i = 0; i < arr.length(); i++) {
                    org.json.JSONObject o = arr.getJSONObject(i);
                    out.add(new String[]{ o.optString("id"), o.optString("title"), o.optBoolean("running") ? "1" : "", o.optString("cwd"),
                            o.optBoolean("pinned") ? "1" : "", o.optBoolean("archived") ? "1" : "" });
                }
            }
        } catch (Exception e) { }
    }

    void loadSessions() {
        final long now = System.currentTimeMillis();
        if (now - lastSessionsFetchAt < 3000 && lastSessionItems != null) { return; }
        lastSessionsFetchAt = now;
        new Thread(() -> {
            final java.util.List<String[]> out = new java.util.ArrayList<>();
            String res = httpGet("/api/dsh/sessions?limit=40&archived=exclude");
            boolean ok = res != null;
            if (res != null) { parseSessionRows(res, out); }
            if (showArchived) {
                String arch = httpGet("/api/dsh/sessions?limit=200&archived=only");
                if (arch != null) { parseSessionRows(arch, out); }
            }
            final boolean fOk = ok;
            ui.post(() -> fillSessions((fOk || !out.isEmpty()) ? out : null));
        }).start();
    }

    void fillSessions(final java.util.List<String[]> items) {
        if (sessionListBox == null) { return; }
        lastSessionItems = items;
        if (items == null) {
            sessionListBox.removeAllViews();
            sessionListBox.addView(tv("连接失败，检查连接设置", 13, MUTED));
            return;
        }
        StringBuilder kb = new StringBuilder();
        for (String[] it : items) {
            for (String p : it) { kb.append(p).append('\u0001'); }
            kb.append('\u0002');
        }
        final String key = kb.toString();
        if (key.equals(lastSessionsKey) && sessionListBox.getChildCount() > 0) { return; }
        lastSessionsKey = key;
        sessionListBox.removeAllViews();
        if (items.isEmpty()) {
            sessionListBox.addView(tv("还没有会话", 13, MUTED));
            return;
        }
        java.util.LinkedHashMap<String, java.util.List<String[]>> groups = new java.util.LinkedHashMap<>();
        for (String[] it : items) {
            String cwd = it.length > 3 && it[3] != null ? it[3] : "";
            if (cwd.length() == 0) { cwd = "其他"; }
            java.util.List<String[]> g = groups.get(cwd);
            if (g == null) { g = new java.util.ArrayList<>(); groups.put(cwd, g); }
            g.add(it);
        }
        for (java.util.Map.Entry<String, java.util.List<String[]>> e : groups.entrySet()) {
            boolean collapsed = collapsedGroups.contains(e.getKey());
            sessionListBox.addView(folderHeader(e.getKey(), collapsed));
            if (collapsed) { continue; }
            java.util.List<String[]> g = e.getValue();
            java.util.Collections.sort(g, (a, b) -> {
                boolean pa = a.length > 4 && "1".equals(a[4]);
                boolean pb = b.length > 4 && "1".equals(b[4]);
                if (pa != pb) { return pa ? -1 : 1; }
                boolean aa = a.length > 5 && "1".equals(a[5]);
                boolean ab = b.length > 5 && "1".equals(b[5]);
                if (aa != ab) { return aa ? 1 : -1; }
                return 0;
            });
            for (String[] it : g) {
                String id = it[0];
                String title = it[1];
                if (title == null || title.trim().length() == 0) { title = id; }
                boolean pinned = it.length > 4 && "1".equals(it[4]);
                boolean archived = it.length > 5 && "1".equals(it[5]);
                sessionListBox.addView(sessionRow(id, title, "1".equals(it[2]), it.length > 3 ? it[3] : "", pinned, archived));
            }
        }
    }

    View folderHeader(final String cwd, boolean collapsed) {
        String name = cwd.replace('\\', '/');
        int k = name.lastIndexOf('/');
        if (k >= 0) { name = name.substring(k + 1); }
        if (name.length() == 0) { name = cwd; }
        LinearLayout h = new LinearLayout(this);
        h.setOrientation(LinearLayout.HORIZONTAL);
        h.setGravity(Gravity.CENTER_VERTICAL);
        h.setPadding(dp(6), dp(14), dp(6), dp(6));
        h.addView(tv((collapsed ? "▸ " : "▾ ") + name, 13, MUTED));
        h.setOnClickListener(v -> {
            if (!collapsedGroups.remove(cwd)) { collapsedGroups.add(cwd); }
            StringBuilder sb = new StringBuilder();
            for (String c : collapsedGroups) {
                if (sb.length() > 0) { sb.append('\n'); }
                sb.append(c);
            }
            prefs().edit().putString("collapsedGroups", sb.toString()).apply();
            lastSessionsKey = "";
            if (lastSessionItems != null) { fillSessions(lastSessionItems); }
        });
        return h;
    }

    void showSessionMenu(final String sid, final String title, final String cwd,
                         final boolean pinned, final boolean archived) {
        final String[] items = { "重命名", pinned ? "取消置顶" : "置顶", archived ? "取消归档" : "归档", "转发", "查看文件夹", "显示完整路径" };
        new android.app.AlertDialog.Builder(this)
                .setTitle(title)
                .setItems(items, (d, which) -> {
                    switch (which) {
                        case 0: showRenameDialog(sid, title); break;
                        case 1: sessionAction(sid, "/api/dsh/pin", "{\"sid\":\"" + jsonEsc(sid) + "\",\"on\":" + (!pinned) + "}"); break;
                        case 2: sessionAction(sid, "/api/dsh/archive", "{\"sid\":\"" + jsonEsc(sid) + "\",\"on\":" + (!archived) + "}"); break;
                        case 3:
                            toastMsg("正在打包会话…");
                            shareSession(sid, title);
                            break;
                        case 4:
                            if (cwd != null && cwd.length() > 0) {
                                currentSessionCwd = cwd;
                                closeDrawer();
                                showFileBrowser(cwd, ".");
                            }
                            break;
                        case 5: {
                            final String full = cwd == null || cwd.length() == 0 ? "（未设置工作区路径）" : cwd;
                            new android.app.AlertDialog.Builder(this)
                                    .setTitle("完整路径")
                                    .setMessage(full)
                                    .setPositiveButton("复制", (dd, ww) -> {
                                        copyText(cwd == null ? "" : cwd);
                                    })
                                    .setNegativeButton("关闭", null)
                                    .show();
                            break;
                        }
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void sessionAction(final String sid, final String path, final String body) {
        new Thread(() -> {
            final String res = httpPost(path, body);
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        showToastLine("操作失败：" + o.optString("error"));
                        return;
                    }
                } catch (Exception e) { }
                loadSessions();
            });
        }).start();
    }

    void showRenameDialog(final String sid, String title) {
        final EditText input = new EditText(this);
        input.setText(title);
        input.setSingleLine(true);
        new android.app.AlertDialog.Builder(this)
                .setTitle("重命名会话")
                .setView(input)
                .setPositiveButton("确定", (d, w) -> {
                    final String t2 = input.getText().toString().trim();
                    if (t2.length() == 0) { return; }
                    new Thread(() -> {
                        httpPost("/api/dsh/rename", "{\"sid\":\"" + jsonEsc(sid) + "\",\"title\":\"" + jsonEsc(t2) + "\"}");
                        ui.post(() -> loadSessions());
                    }).start();
                })
                .setNegativeButton("取消", null)
                .show();
    }


    void openLastSession() {
        new Thread(() -> {
            String res = httpGet("/api/dsh/sessions?limit=5");
            try {
                org.json.JSONArray arr = new org.json.JSONObject(res == null ? "{}" : res).optJSONArray("sessions");
                if (arr != null && arr.length() > 0) {
                    org.json.JSONObject o = arr.getJSONObject(0);
                    final String sid = o.optString("id");
                    final String title = o.optString("title");
                    final String cwd = o.optString("cwd");
                    if (sid.length() > 0) {
                        ui.post(() -> {
                            currentSessionCwd = cwd == null ? "" : cwd;
                            showChat(sid, title);
                        });
                    }
                }
            } catch (Exception e) { }
        }).start();
    }
    void openDrawer() {
        hideKeyboard();
        drawer.setVisibility(View.VISIBLE);
        scrim.setVisibility(View.VISIBLE);
        loadSessions();
    }

    void closeDrawer() { drawer.setVisibility(View.GONE); scrim.setVisibility(View.GONE); }

    String formatDuration(long ms) {
        if (ms < 1000) { return ms + "ms"; }
        if (ms < 60000) { return String.format("%.1fs", ms / 1000.0); }
        return String.format("%d分%d秒", ms / 60000, (ms % 60000) / 1000);
    }

    String formatTokens(long n) {
        if (n >= 1000000) { return String.format("%.2fM", n / 1000000.0); }
        if (n >= 1000) { return String.format("%.1fk", n / 1000.0); }
        return String.valueOf(n);
    }

    void addTrajectoryItem(LinearLayout card, String label, String body, int labelColor) {
        if (body == null || body.length() == 0) { return; }
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(0, dp(8), 0, 0);
        TextView l = tv(label, 12.5f, labelColor);
        l.setTypeface(Typeface.DEFAULT_BOLD);
        box.addView(l);
        TextView t = tv(body, 13, INK);
        t.setTextIsSelectable(true);
        t.setPadding(0, dp(2), 0, 0);
        box.addView(t);
        card.addView(box);
    }

    void pickSessionForView(final java.util.function.Consumer<String[]> onPick) {
        new Thread(() -> {
            final String res = httpGet("/api/dsh/sessions?limit=200&archived=all");
            final java.util.List<String[]> items = new java.util.ArrayList<>();
            if (res != null) { parseSessionRows(res, items); }
            ui.post(() -> {
                if (items.isEmpty()) { toastMsg("没有可切换的会话"); return; }
                final String[] labels = new String[items.size()];
                for (int i = 0; i < items.size(); i++) {
                    String[] it = items.get(i);
                    String t = it[1] == null || it[1].length() == 0 ? "未命名会话" : it[1];
                    if (it.length > 2 && "1".equals(it[2])) { t = "● " + t; }
                    labels[i] = t;
                }
                new android.app.AlertDialog.Builder(this)
                        .setTitle("切换会话")
                        .setItems(labels, (d, w) -> onPick.accept(items.get(w)))
                        .setNegativeButton("取消", null)
                        .show();
            });
        }).start();
    }

    View trajectoryCollapsible(String header, String body, int headerColor) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(0, dp(6), 0, 0);
        final TextView h = tv("▸ " + header, 13, headerColor);
        final TextView b = tv("", 12.5f, INK);
        b.setLineSpacing(dp(3), 1f);
        b.setTextIsSelectable(true);
        b.setPadding(0, dp(4), 0, dp(2));
        b.setVisibility(View.GONE);
        final boolean[] loaded = { false };
        h.setOnClickListener(v -> {
            boolean show = b.getVisibility() != View.VISIBLE;
            if (show && !loaded[0]) { b.setText(body); loaded[0] = true; }
            b.setVisibility(show ? View.VISIBLE : View.GONE);
            h.setText((show ? "▾ " : "▸ ") + header);
        });
        box.addView(h);
        box.addView(b);
        return box;
    }

    String trajFirstLine(String s) {
        if (s == null) { return ""; }
        int i = s.indexOf('\n');
        String t = i >= 0 ? s.substring(0, i) : s;
        return t.trim();
    }

    void showTrajectoryDetail(String title, String body) {
        TextView t = tv(body == null ? "" : body, 13, INK);
        t.setTextIsSelectable(true);
        t.setLineSpacing(dp(3), 1f);
        t.setPadding(dp(18), dp(10), dp(18), dp(10));
        ScrollView sv = new ScrollView(this);
        sv.addView(t);
        new android.app.AlertDialog.Builder(this)
                .setTitle(title)
                .setView(sv)
                .setPositiveButton("关闭", null)
                .show();
    }

    View trajectoryCompactRow(String label, String content, int color, String title, String body) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.TOP);
        row.setPadding(0, dp(5), 0, dp(5));
        TextView badge = tv(label, 11.5f, color);
        badge.setGravity(Gravity.CENTER);
        badge.setBackground(round(Color.argb(26, Color.red(color), Color.green(color), Color.blue(color)), 6));
        badge.setPadding(dp(6), dp(2), dp(6), dp(2));
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(dp(48), -2);
        blp.rightMargin = dp(8);
        row.addView(badge, blp);
        TextView val = tv(content == null ? "" : content, 13, INK);
        val.setSingleLine(true);
        val.setEllipsize(android.text.TextUtils.TruncateAt.END);
        row.addView(val, new LinearLayout.LayoutParams(0, -2, 1f));
        if (body != null && body.length() > 0) {
            row.setOnClickListener(v -> showTrajectoryDetail(title, body));
        }
        return row;
    }

    View trajectoryTurnView(org.json.JSONObject tr) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(round(CARD, 14));
        card.setPadding(dp(12), dp(9), dp(12), dp(9));
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
        clp.bottomMargin = dp(8);
        card.setLayoutParams(clp);

        int turn = tr.optInt("turn", 0);
        long dur = tr.optLong("durationMs", 0);
        org.json.JSONObject usage = tr.optJSONObject("usage");
        long tokens = usage == null ? 0 : usage.optLong("totalTokens", 0);
        if (tokens <= 0 && usage != null) {
            tokens = usage.optLong("inputTokens", 0) + usage.optLong("outputTokens", 0);
        }
        String reason = tr.optString("reason", "");
        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView h1 = tv("第 " + turn + " 轮", 13, BLUE);
        h1.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(h1);
        StringBuilder meta = new StringBuilder();
        if (dur > 0) { meta.append("  ").append(formatDuration(dur)); }
        if (tokens > 0) { meta.append("  ").append(formatTokens(tokens)).append(" tokens"); }
        if (reason.length() > 0) { meta.append("  ").append(reason); }
        head.addView(tv(meta.toString(), 11.5f, MUTED));
        card.addView(head);

        org.json.JSONArray items = tr.optJSONArray("items");
        if (items != null) {
            for (int i = 0; i < items.length(); i++) {
                org.json.JSONObject it = items.optJSONObject(i);
                if (it == null) { continue; }
                String kind = it.optString("kind");
                if ("user".equals(kind)) {
                    String text = it.optString("text");
                    card.addView(trajectoryCompactRow("用户", trajFirstLine(text), BLUE, "用户", text));
                } else if ("assistant".equals(kind)) {
                    String think = it.optString("reasoning");
                    if (think.length() > 0) {
                        card.addView(trajectoryCompactRow("思考", trajFirstLine(think), MUTED, "思考", think));
                    }
                    String text = it.optString("text");
                    if (text.length() > 0) {
                        String model = it.optString("model");
                        card.addView(trajectoryCompactRow("助手", trajFirstLine(text), INK,
                                "助手" + (model.length() > 0 ? " · " + model : ""), text));
                    }
                } else if ("tool".equals(kind)) {
                    long td = it.optLong("durationMs", 0);
                    String name = it.optString("name");
                    String args = it.optString("args");
                    String result = it.optString("result");
                    String firstArg = trajFirstLine(args);
                    String firstRes = trajFirstLine(result);
                    StringBuilder sum = new StringBuilder(name);
                    if (td > 0) { sum.append(" (").append(formatDuration(td)).append(")"); }
                    if (firstArg.length() > 0) { sum.append(" ").append(firstArg); }
                    if (firstRes.length() > 0) { sum.append(" → ").append(firstRes); }
                    if (it.optBoolean("isError")) { sum.append("  ✗"); }
                    StringBuilder body = new StringBuilder();
                    body.append("参数：\n").append(args.length() > 0 ? args : "（无）");
                    body.append("\n\n结果：\n").append(result.length() > 0 ? result : "（无输出）");
                    card.addView(trajectoryCompactRow("工具", sum.toString(),
                            it.optBoolean("isError") ? Color.parseColor("#D9534F") : Color.parseColor("#2E7D32"),
                            "工具 · " + name, body.toString()));
                }
            }
        }
        return card;
    }

    void openTrajectory(final String sid, final String title) {
        if (sid == null || sid.length() == 0) {
            toastMsg("请先在聊天页打开一个会话");
            return;
        }
        if (!"trajectory".equals(screen)) { pushNav(); }
        screen = "trajectory";
        trajectorySid = sid;
        trajectoryTitle = title == null ? "" : title;
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("轨迹" + (trajectoryTitle.length() > 0 ? " · " + trajectoryTitle : ""), true));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);
        topRow.setPadding(dp(16), dp(4), dp(16), dp(8));
        final TextView info = tv("加载中…", 12.5f, MUTED);
        topRow.addView(info, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView switchBtn = tv("切换会话", 13, BLUE);
        switchBtn.setPadding(dp(8), dp(6), dp(8), dp(6));
        switchBtn.setOnClickListener(v -> pickSessionForView(it -> openTrajectory(it[0], it[1])));
        topRow.addView(switchBtn);
        TextView refresh = tv("刷新", 13, BLUE);
        refresh.setPadding(dp(8), dp(6), dp(6), dp(6));
        topRow.addView(refresh);
        content.addView(topRow);

        final LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(14), 0, dp(14), dp(20));
        ScrollView sv = new ScrollView(this);
        sv.addView(list);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        final Runnable[] load = new Runnable[1];
        load[0] = () -> {
            list.removeAllViews();
            info.setText("加载中…");
            new Thread(() -> {
                final String res = httpGet("/api/dsh/trajectory?sid=" + android.net.Uri.encode(sid) + "&limit=200");
                ui.post(() -> {
                    if (!"trajectory".equals(screen) || !sid.equals(trajectorySid)) { return; }
                    list.removeAllViews();
                    if (res == null) { info.setText("连接失败"); return; }
                    try {
                        org.json.JSONObject o = new org.json.JSONObject(res);
                        if (!o.optBoolean("ok")) { info.setText("读取失败：" + o.optString("error")); return; }
                        org.json.JSONArray turns = o.optJSONArray("turns");
                        org.json.JSONArray pending = o.optJSONArray("pending");
                        int nTurns = turns == null ? 0 : turns.length();
                        int nPending = pending == null ? 0 : pending.length();
                        if (nTurns == 0 && nPending == 0) {
                            info.setText(o.optBoolean("running") ? "运行中，暂无轨迹" : "暂无轨迹");
                            list.addView(tv("该会话还没有运行记录", 13, MUTED));
                            return;
                        }
                        StringBuilder head = new StringBuilder("已加载最近 ").append(nTurns).append(" 轮");
                        if (o.optBoolean("hasMore")) { head.append("（更早的未加载）"); }
                        if (nPending > 0) { head.append(" · 等待中 ").append(nPending); }
                        if (o.optBoolean("running")) { head.append(" · 运行中"); }
                        info.setText(head.toString());
                        for (int ti = 0; ti < nTurns; ti++) {
                            list.addView(trajectoryTurnView(turns.getJSONObject(ti)));
                        }
                        if (nPending > 0) {
                            LinearLayout card = new LinearLayout(this);
                            card.setOrientation(LinearLayout.VERTICAL);
                            card.setBackground(round(CARD, 14));
                            card.setPadding(dp(12), dp(10), dp(12), dp(10));
                            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                            clp.bottomMargin = dp(10);
                            card.setLayoutParams(clp);
                            TextView h = tv("等待中", 14, BLUE);
                            h.setTypeface(Typeface.DEFAULT_BOLD);
                            card.addView(h);
                            for (int pi = 0; pi < nPending; pi++) {
                                org.json.JSONObject p = pending.optJSONObject(pi);
                                if (p == null) { continue; }
                                String pt = p.optString("text");
                                card.addView(trajectoryCompactRow(
                                        "steering".equals(p.optString("placement", "queued")) ? "插话" : "排队",
                                        trajFirstLine(pt), BLUE, "等待中", pt));
                            }
                            list.addView(card);
                        }
                        sv.post(() -> sv.fullScroll(View.FOCUS_DOWN));
                    } catch (Exception e) {
                        info.setText("解析失败：" + e.getMessage());
                    }
                });
            }).start();
        };
        refresh.setOnClickListener(v -> load[0].run());
        load[0].run();
    }

    String fmtStatTokens(long n) {
        return String.format(java.util.Locale.US, "%,d", n);
    }

    String fmtStatPercent(Double v) {
        if (v == null) { return "—"; }
        return String.format(java.util.Locale.US, "%.1f%%", v * 100.0);
    }

    String fmtStatDuration(double ms) {
        if (ms < 0) { return "—"; }
        if (ms < 1000) { return Math.round(ms) + " ms"; }
        if (ms < 60000) { return String.format(java.util.Locale.US, "%.1f 秒", ms / 1000.0); }
        long sec = Math.round(ms / 1000.0);
        long min = sec / 60;
        long rem = sec % 60;
        if (min < 60) { return min + " 分 " + rem + " 秒"; }
        return (min / 60) + " 小时 " + (min % 60) + " 分";
    }

    LinearLayout statCard(String title, String summary, double progress, String[][] rows) {
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(round(CARD, 16));
        card.setPadding(dp(14), dp(12), dp(14), dp(12));
        card.addView(tv(title, 12.5f, MUTED));
        if (summary != null && summary.length() > 0) {
            TextView s = tv(summary, 21, INK);
            s.setTypeface(Typeface.DEFAULT_BOLD);
            s.setPadding(0, dp(8), 0, dp(2));
            card.addView(s);
        }
        if (progress >= 0) {
            android.widget.ProgressBar pb = new android.widget.ProgressBar(
                    this, null, android.R.attr.progressBarStyleHorizontal);
            pb.setMax(1000);
            int p = (int) Math.round(Math.max(0, Math.min(1, progress)) * 1000);
            pb.setProgress(p);
            pb.setProgressTintList(android.content.res.ColorStateList.valueOf(BLUE));
            pb.setPadding(0, dp(6), 0, dp(4));
            card.addView(pb, new LinearLayout.LayoutParams(-1, dp(10)));
        }
        for (String[] r : rows) {
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(0, dp(6), 0, 0);
            TextView k = tv(r[0], 13, MUTED);
            row.addView(k, new LinearLayout.LayoutParams(0, -2, 1f));
            TextView v = tv(r[1], 13.5f, INK);
            v.setGravity(Gravity.END);
            row.addView(v);
            card.addView(row);
        }
        return card;
    }

    void addStatCard(LinearLayout page, LinearLayout card) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(10);
        page.addView(card, lp);
    }

    String fmtStatCompact(long n) {
        if (n >= 1000000000L) { return String.format(java.util.Locale.US, "%.1fB", n / 1000000000.0); }
        if (n >= 1000000L) { return String.format(java.util.Locale.US, "%.0fM", n / 1000000.0); }
        if (n >= 1000L) { return String.format(java.util.Locale.US, "%.0fK", n / 1000.0); }
        return String.valueOf(n);
    }

    void loadChatStats(final String sid) {
        if (sid == null || sid.length() == 0) { return; }
        long now = System.currentTimeMillis();
        if (now - lastStatsLoadAt < 1500) { return; }
        lastStatsLoadAt = now;
        final int req = ++statsReqSeq;
        new Thread(() -> {
            final String res = httpGet("/api/dsh/stats?sid=" + android.net.Uri.encode(sid));
            ui.post(() -> {
                if (req != statsReqSeq || !"chat".equals(screen) || !sid.equals(currentSid)) { return; }
                if (res == null || chatStatsBar == null) { return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) { return; }
                    org.json.JSONObject stats = o.optJSONObject("sessionStats");
                    if (stats == null) { stats = new org.json.JSONObject(); }
                    org.json.JSONObject usage = o.optJSONObject("tokenUsage");
                    if (usage == null) { usage = new org.json.JSONObject(); }
                    org.json.JSONObject pressure = o.optJSONObject("contextPressure");
                    if (pressure == null) { pressure = new org.json.JSONObject(); }
                    long uncached = usage.optLong("uncachedInputTokens");
                    long cacheRead = usage.optLong("cacheReadTokens");
                    long cacheWrite = usage.optLong("cacheWriteTokens");
                    long prompt = uncached + cacheRead + cacheWrite;
                    Double cacheHit = null;
                    if (!o.isNull("cacheHitRate")) {
                        double d = o.optDouble("cacheHitRate", Double.NaN);
                        if (!Double.isNaN(d)) { cacheHit = d; }
                    }
                    if (cacheHit == null && prompt > 0) { cacheHit = cacheRead / (double) prompt; }
                    long pressureTokens = pressure.optLong("pressureTokens");
                    long window = pressure.optLong("contextWindow");
                    double frac = window > 0 ? pressureTokens / (double) window : -1;
                    long turns = stats.optLong("turns");
                    long steps = stats.optLong("steps");
                    long decodeMs = stats.optLong("decodeMs");
                    long decodeTokens = stats.optLong("decodeTokens");
                    StringBuilder sb = new StringBuilder();
                    if (turns == 0 && steps == 0 && prompt == 0 && window <= 0) {
                        sb.append("会话统计");
                    } else {
                        sb.append(turns).append(" 轮 ").append(steps).append(" 步");
                        if (decodeMs > 0) {
                            sb.append(" · ").append(Math.round(decodeTokens / (decodeMs / 1000.0))).append(" tok/s");
                        }
                        if (prompt > 0) { sb.append(" · ").append(fmtStatCompact(prompt)).append(" tok"); }
                        if (cacheHit != null) { sb.append(" · 缓存 ").append(Math.round(cacheHit * 100)).append("%"); }
                        if (frac >= 0) { sb.append(" · 上下文 ").append(Math.round(frac * 100)).append("%"); }
                    }
                    chatStatsBar.setText(sb.toString());
                } catch (Exception e) { }
            });
        }).start();
    }

    void loadGeneratedFiles(final String sid, final boolean force) {
        if (sid == null || sid.length() == 0) { return; }
        long now = System.currentTimeMillis();
        if (!force && now - lastGenLoadAt < 5000) { return; }
        lastGenLoadAt = now;
        final int req = ++genReqSeq;
        new Thread(() -> {
            final String res = httpGet("/api/dsh/generated?sid=" + android.net.Uri.encode(sid)
                    + (force ? "&refresh=1" : ""));
            ui.post(() -> {
                if (req != genReqSeq || !sid.equals(currentSid)) { return; }
                if (res == null) { return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) { return; }
                    org.json.JSONArray arr = o.optJSONArray("files");
                    generatedFiles = arr == null ? new org.json.JSONArray() : arr;
                    if (chatFilesBtn != null && "chat".equals(screen)) {
                        int n = generatedFiles.length();
                        chatFilesBtn.setText(n > 0 ? "生成文件 " + n : "生成文件");
                    }
                } catch (Exception e) { }
            });
        }).start();
    }

    void openGeneratedFiles(final String sid, final String title) {
        if (sid == null || sid.length() == 0) {
            toastMsg("请先在聊天页打开一个会话");
            return;
        }
        hideKeyboard();
        if (!"genfiles".equals(screen)) { pushNav(); }
        screen = "genfiles";
        genSid = sid;
        genTitle = title == null ? "" : title;
        content.removeAllViews();
        content.setBackgroundColor(PAGE);
        content.addView(topBar("生成的文件" + (genTitle.length() > 0 ? " · " + genTitle : ""), true));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);
        topRow.setPadding(dp(16), dp(2), dp(16), dp(8));
        final TextView info = tv("本次会话 AI 写过的文件", 12.5f, MUTED);
        topRow.addView(info, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView switchBtn = tv("切换会话", 13, BLUE);
        switchBtn.setPadding(dp(8), dp(6), dp(8), dp(6));
        switchBtn.setOnClickListener(v -> pickSessionForView(it -> openGeneratedFiles(it[0], it[1])));
        topRow.addView(switchBtn);
        TextView refresh = tv("刷新", 13, BLUE);
        refresh.setPadding(dp(8), dp(6), dp(6), dp(6));
        topRow.addView(refresh);
        content.addView(topRow);

        final LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(14), 0, dp(14), dp(24));
        ScrollView sv = new ScrollView(this);
        sv.addView(list);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        final Runnable[] load = new Runnable[1];
        load[0] = () -> {
            list.removeAllViews();
            info.setText("加载中…");
            new Thread(() -> {
                final String res = httpGet("/api/dsh/generated?sid=" + android.net.Uri.encode(sid) + "&refresh=1");
                ui.post(() -> {
                    if (!"genfiles".equals(screen) || !sid.equals(genSid)) { return; }
                    list.removeAllViews();
                    if (res == null) { info.setText("连接失败"); return; }
                    try {
                        org.json.JSONObject o = new org.json.JSONObject(res);
                        if (!o.optBoolean("ok")) { info.setText("读取失败：" + o.optString("error")); return; }
                        org.json.JSONArray arr = o.optJSONArray("files");
                        generatedFiles = arr == null ? new org.json.JSONArray() : arr;
                        int n = generatedFiles.length();
                        info.setText("本次会话 AI 写过 " + n + " 个文件（DSH 现有 tool/call 记录）");
                        if (n == 0) {
                            list.addView(tv("没有找到 write/create 工具写出的文件。\n通过 pwsh 等命令生成的文件请用「电脑文件」查看。", 13, MUTED));
                            return;
                        }
                        for (int i = n - 1; i >= 0; i--) {
                            final String p = generatedFiles.optString(i);
                            if (p.length() == 0) { continue; }
                            final String full = resolveFilePath(p);
                            int sep = Math.max(full.lastIndexOf('\\'), full.lastIndexOf('/'));
                            String base = sep >= 0 ? full.substring(sep + 1) : full;
                            if (base.length() == 0) { base = full; }
                            LinearLayout card = new LinearLayout(this);
                            card.setOrientation(LinearLayout.VERTICAL);
                            card.setBackground(round(CARD, 12));
                            card.setPadding(dp(12), dp(10), dp(12), dp(10));
                            card.addView(tv(base, 14, INK));
                            TextView pth = tv(full, 11.5f, MUTED);
                            pth.setPadding(0, dp(3), 0, 0);
                            card.addView(pth);
                            card.setOnClickListener(v -> openLocalPath(full));
                            card.setOnLongClickListener(v -> { copyText(full); return true; });
                            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                            lp.bottomMargin = dp(8);
                            list.addView(card, lp);
                        }
                    } catch (Exception e) {
                        info.setText("解析失败：" + e.getMessage());
                    }
                });
            }).start();
        };
        refresh.setOnClickListener(v -> load[0].run());
        load[0].run();
    }

    void openStats(final String sid, final String title) {
        if (sid == null || sid.length() == 0) {
            toastMsg("请先在聊天页打开一个会话");
            return;
        }
        hideKeyboard();
        if (!"stats".equals(screen)) { pushNav(); }
        screen = "stats";
        statsSid = sid;
        statsTitle = title == null ? "" : title;
        content.removeAllViews();
        content.setBackgroundColor(PAGE);
        content.addView(topBar("会话统计" + (statsTitle.length() > 0 ? " · " + statsTitle : ""), true));

        LinearLayout topRow = new LinearLayout(this);
        topRow.setOrientation(LinearLayout.HORIZONTAL);
        topRow.setGravity(Gravity.CENTER_VERTICAL);
        topRow.setPadding(dp(16), dp(2), dp(16), dp(8));
        final TextView info = tv("数据来自 DSH session/projections", 12.5f, MUTED);
        topRow.addView(info, new LinearLayout.LayoutParams(0, -2, 1f));
        TextView switchBtn = tv("切换会话", 13, BLUE);
        switchBtn.setPadding(dp(8), dp(6), dp(8), dp(6));
        switchBtn.setOnClickListener(v -> pickSessionForView(it -> openStats(it[0], it[1])));
        topRow.addView(switchBtn);
        TextView refresh = tv("刷新", 13, BLUE);
        refresh.setPadding(dp(8), dp(6), dp(6), dp(6));
        topRow.addView(refresh);
        content.addView(topRow);

        final LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(14), 0, dp(14), dp(24));
        ScrollView sv = new ScrollView(this);
        sv.addView(page);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        final Runnable[] load = new Runnable[1];
        load[0] = () -> {
            page.removeAllViews();
            page.addView(tv("加载中…", 14, MUTED));
            new Thread(() -> {
                final String res = httpGet("/api/dsh/stats?sid=" + android.net.Uri.encode(sid));
                ui.post(() -> {
                    if (!"stats".equals(screen) || !sid.equals(statsSid)) { return; }
                    page.removeAllViews();
                    if (res == null) {
                        info.setText("连接失败");
                        page.addView(tv("连接失败：检查服务器地址和令牌", 13, MUTED));
                        return;
                    }
                    try {
                        org.json.JSONObject o = new org.json.JSONObject(res);
                        if (!o.optBoolean("ok")) {
                            info.setText("读取失败");
                            page.addView(tv("读取失败：" + o.optString("error"), 13, MUTED));
                            return;
                        }
                        info.setText("DSH session/projections · 截至事件 #" + o.optInt("asOfSeq", -1));
                        renderStats(page, o);
                    } catch (Exception e) {
                        info.setText("解析失败");
                        page.addView(tv("解析失败：" + e.getMessage(), 13, MUTED));
                    }
                });
            }).start();
        };
        refresh.setOnClickListener(v -> load[0].run());
        load[0].run();
    }

    void renderStats(LinearLayout page, org.json.JSONObject o) {
        org.json.JSONObject stats = o.optJSONObject("sessionStats");
        if (stats == null) { stats = new org.json.JSONObject(); }
        org.json.JSONObject usage = o.optJSONObject("tokenUsage");
        if (usage == null) { usage = new org.json.JSONObject(); }
        org.json.JSONObject pressure = o.optJSONObject("contextPressure");
        if (pressure == null) { pressure = new org.json.JSONObject(); }
        org.json.JSONObject breakdown = o.optJSONObject("contextBreakdown");
        if (breakdown == null) { breakdown = new org.json.JSONObject(); }
        org.json.JSONObject model = o.optJSONObject("model");
        if (model == null) { model = new org.json.JSONObject(); }

        long uncached = usage.optLong("uncachedInputTokens");
        long cacheRead = usage.optLong("cacheReadTokens");
        long cacheWrite = usage.optLong("cacheWriteTokens");
        long output = usage.optLong("outputTokens");
        long prompt = uncached + cacheRead + cacheWrite;
        Double cacheHit = null;
        if (!o.isNull("cacheHitRate")) {
            double d = o.optDouble("cacheHitRate", Double.NaN);
            if (!Double.isNaN(d)) { cacheHit = d; }
        }
        if (cacheHit == null && prompt > 0) { cacheHit = cacheRead / (double) prompt; }

        long pressureTokens = pressure.optLong("pressureTokens");
        long projected = pressure.optLong("projectedTokens");
        long window = pressure.optLong("contextWindow");
        double frac = window > 0 ? pressureTokens / (double) window : -1;
        String pct = frac >= 0 ? String.format(java.util.Locale.US, "%.1f%%", frac * 100.0) : "—";

        long turns = stats.optLong("turns");
        long steps = stats.optLong("steps");
        long llmMs = stats.optLong("llmMs");
        long toolMs = stats.optLong("toolMs");
        long ttftMs = stats.optLong("ttftMs");
        long ttftSteps = stats.optLong("ttftSteps");
        long decodeMs = stats.optLong("decodeMs");
        long decodeTokens = stats.optLong("decodeTokens");

        String[][] contextRows = {
            { "已用 / 上下文窗口", fmtStatTokens(pressureTokens) + " / " + fmtStatTokens(window) },
            { "预计请求占用", fmtStatTokens(projected) },
            { "系统提示", fmtStatTokens(breakdown.optLong("systemTokens")) },
            { "工具定义", fmtStatTokens(breakdown.optLong("toolsTokens")) },
            { "消息", fmtStatTokens(breakdown.optLong("messageTokens")) },
        };
        addStatCard(page, statCard("上下文占用", pct, frac, contextRows));

        String[][] cacheRows = {
            { "缓存读取", fmtStatTokens(cacheRead) },
            { "未命中输入", fmtStatTokens(uncached) },
            { "缓存写入", fmtStatTokens(cacheWrite) },
            { "提示总 tokens", fmtStatTokens(prompt) },
        };
        addStatCard(page, statCard("缓存命中率", fmtStatPercent(cacheHit), -1, cacheRows));

        String[][] statRows = {
            { "输出 tokens", fmtStatTokens(output) },
            { "模型耗时", fmtStatDuration(llmMs) },
            { "工具耗时", fmtStatDuration(toolMs) },
            { "总耗时（模型+工具）", fmtStatDuration(llmMs + toolMs) },
            { "首 token 平均", ttftSteps > 0 ? fmtStatDuration(ttftMs / (double) ttftSteps) : "—" },
            { "生成速度", decodeMs > 0 ? String.format(java.util.Locale.US, "%.1f tok/s",
                    decodeTokens / (decodeMs / 1000.0)) : "—" },
        };
        addStatCard(page, statCard("会话统计", turns + " 轮 · " + steps + " 步", -1, statRows));

        String provider = model.optString("provider", "");
        String modelId = model.optString("model", "");
        String effort = model.optString("reasoningEffort", "");
        String modelSummary = modelId.length() > 0
                ? (provider.length() > 0 ? provider + " / " : "") + modelId : "—";
        String[][] modelRows = {
            { "提供方", provider.length() > 0 ? provider : "—" },
            { "模型", modelId.length() > 0 ? modelId : "—" },
            { "推理等级", effort.length() > 0 ? effort : "—" },
        };
        addStatCard(page, statCard("模型", modelSummary, -1, modelRows));

        TextView foot = tv("命中率 = 缓存读取 ÷（未命中输入 + 缓存读取 + 缓存写入）；"
                + "上下文占用 = pressureTokens ÷ contextWindow。", 11.5f, MUTED);
        foot.setPadding(dp(4), dp(14), dp(4), 0);
        page.addView(foot);
    }

    void openSettings() {
        if (!"settings".equals(screen)) { pushNav(); }
        screen = "settings";
        content.removeAllViews();
        content.setBackgroundColor(PAGE);

        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(dp(8), dp(18), dp(16), dp(14));

        TextView back = tv("‹", 28, INK);
        back.setPadding(dp(10), 0, dp(24), dp(4));
        back.setOnClickListener(v -> handleBack());
        bar.addView(back);

        TextView title = tv("设置", 18, INK);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        bar.addView(title, new LinearLayout.LayoutParams(0, -2, 1f));

        content.addView(bar);

        ScrollView sv = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), 0, dp(16), dp(24));

        addSection(page, "账户", new String[][] {
            { "账号管理", "" },
            { "数据管理", "" },
        });
        addSection(page, "应用", new String[][] {
            { "DeepSeek免费版跳转", "" },
            { "语言", "简体中文" },
            { "外观", accentLabel() },
            { "字体大小", fontSizeLabel() },
            { "个性化", (themeDark ? "深色" : "浅色") + " · " + (showMemes ? "表情图 开" : "表情图 关") + " · " + thinkModeLabel() },
            { "会话轨迹", currentSid == null ? "先打开一个会话" : (chatTitle == null || chatTitle.length() == 0 ? "当前会话" : chatTitle) },
            { "会话统计", currentSid == null ? "先打开一个会话" : "Token / 缓存命中 / 上下文占用" },
            { "生成的文件", currentSid == null ? "先打开一个会话" : "本次会话 AI 写过的文件" },
            { "显示已归档会话", showArchived ? "开" : "关" },
            { "文件打开方式", fileRules.isEmpty() ? "自动判断" : ("自定义 " + fileRules.size() + " 项") },
        });
        addSection(page, "语音", new String[][] {
            { "朗读音色", "系统 TTS 设置" },
        });
        addSection(page, "连接", new String[][] {
            { "连接设置", serverBase },
            { "测试连接", "" },
        });
        addSection(page, "娱乐", new String[][] {
            { "娱乐", "音乐 · 购物 · 游戏 · 插件管理" },
        });
        addSection(page, "关于", new String[][] {
            { "检查更新", localVersionName() },
            { "服务协议", "" },
        });
        addSection(page, "", new String[][] {
            { "帮助与反馈", "" },
        });

        sv.addView(page);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    void addSection(LinearLayout page, String label, String[][] rows) {
        if (label != null && label.length() > 0) {
            TextView head = tv(label, 13, MUTED);
            head.setPadding(dp(6), dp(18), dp(6), dp(8));
            page.addView(head);
        }
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(round(CARD, 16));
        card.setPadding(dp(14), dp(4), dp(14), dp(4));

        for (String[] r : rows) {
            if ("DeepSeek免费版跳转".equals(r[0])) {
                card.addView(deepSeekJumpRow());
                continue;
            }
            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(2), dp(16), dp(2), dp(16));

            row.addView(tv(r[0], 15.5f, INK), new LinearLayout.LayoutParams(0, -2, 1f));
            if (r.length > 1 && r[1] != null && r[1].length() > 0) {
                row.addView(tv(r[1], 14, MUTED));
            }
            TextView arrow = tv("›", 18, MUTED);
            arrow.setPadding(dp(8), 0, 0, dp(2));
            row.addView(arrow);
            row.setOnClickListener(v -> {
                String key = r[0];
                if ("连接设置".equals(key)) { openConnection(); }
                else if ("测试连接".equals(key)) { testConnection(); }
                else if ("娱乐".equals(key)) { openFun(); }
                else if ("检查更新".equals(key)) { checkUpdate(true); }
                else if ("账号管理".equals(key)) { showAccountDialog(); }
                else if ("数据管理".equals(key)) { showDataDialog(); }
                else if ("语言".equals(key)) { showLanguageDialog(); }
                else if ("外观".equals(key)) { showAccentPicker(); }
                else if ("字体大小".equals(key)) { showFontSizePicker(); }
                else if ("个性化".equals(key)) { openPersonalize(); }
                else if ("会话统计".equals(key)) { openStats(currentSid, chatTitle); }
                else if ("生成的文件".equals(key)) { openGeneratedFiles(currentSid, chatTitle); }
                else if ("会话轨迹".equals(key)) {
                    if (currentSid == null) { toastMsg("请先在聊天页打开一个会话"); }
                    else { openTrajectory(currentSid, chatTitle); }
                }
                else if ("文件打开方式".equals(key)) { showFileRulesMenu(); }
                else if ("DeepSeek免费版跳转".equals(key)) { openDeepSeek("default"); }
                else if ("显示已归档会话".equals(key)) {
                    final boolean nv = !showArchived;
                    confirmToggle("显示已归档会话", "将切换到「" + (nv ? "开" : "关") + "」，确定吗？", () -> {
                        showArchived = nv;
                        prefs().edit().putBoolean("showArchived", showArchived).apply();
                        loadSessions();
                        openSettings();
                    });
                }
                else if ("头像".equals(key)) { showAvatarMenu(); }
                else if ("昵称".equals(key)) { showNicknameDialog(); }
                else if ("界面风格".equals(key)) { showThemePicker(); }
                else if ("繁忙时发送方式".equals(key)) { showSteerPicker(); }
                else if ("主题色".equals(key)) { showAccentPicker(); }
                else if ("应用图标".equals(key)) { showIconPicker(); }
                else if ("显示表情包图片".equals(key)) {
                    final boolean nv = !showMemes;
                    confirmToggle("显示表情包图片", "将切换到「" + (nv ? "开" : "关") + "」，确定吗？", () -> {
                        showMemes = nv;
                        prefs().edit().putBoolean("showMemes", showMemes).apply();
                        refreshStylePage();
                    });
                }
                else if ("思考过程".equals(key)) { showThinkModePicker(); }
                else if ("朗读音色".equals(key)) { openTtsSettings(); }
                else if ("服务协议".equals(key)) { showAgreementDialog(); }
                else if ("帮助与反馈".equals(key)) { showHelpDialog(); }
            });
            card.addView(row);
        }
        page.addView(card, new LinearLayout.LayoutParams(-1, -2));
    }

    String accentLabel() {
        if (BLUE == 0xFF2563EB) { return "深海蓝"; }
        if (BLUE == 0xFF10B981) { return "薄荷绿"; }
        if (BLUE == 0xFFA855F7) { return "粉紫"; }
        if (BLUE == 0xFFF97316) { return "日落橙"; }
        if (BLUE == 0xFFE11D48) { return "玫瑰红"; }
        return "经典蓝";
    }

    String fontSizeLabel() {
        if (fontScale < 0.95f) { return "小"; }
        if (fontScale > 1.25f) { return "特大"; }
        if (fontScale > 1.08f) { return "大"; }
        return "标准";
    }

    void showAccountDialog() {
        String tok = serverToken == null ? "" : serverToken;
        String masked = tok.length() == 0 ? "未填写" : (tok.length() <= 4 ? "****" : tok.substring(0, 2) + "****" + tok.substring(tok.length() - 2));
        String msg = "服务器：" + serverBase + "\n访问令牌：" + masked
                + "\n\n会话、模型和记录都保存在电脑端 DSH 上，本机只保存电脑地址和访问令牌。";
        new android.app.AlertDialog.Builder(this)
                .setTitle("账号管理")
                .setMessage(msg)
                .setPositiveButton("测试连接", (d, w) -> testConnection())
                .setNeutralButton("清除令牌", (d, w) -> {
                    serverToken = "";
                    savePrefs();
                    toastMsg("已清除访问令牌，请在连接设置重新填写");
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    void showDataDialog() {
        final int count = memeCache.size();
        new android.app.AlertDialog.Builder(this)
                .setTitle("数据管理")
                .setMessage("当前缓存的图片：" + count + " 张\n聊天记录从电脑端实时读取，不在手机本地长期保存。")
                .setPositiveButton("清除图片缓存", (d, w) -> {
                    memeCache.clear();
                    imgLoading.clear();
                    memeFailedAt.clear();
                    toastMsg("已清除图片缓存");
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    void showLanguageDialog() {
        new android.app.AlertDialog.Builder(this)
                .setTitle("语言")
                .setMessage("界面语言：简体中文\n目前 App 仅提供简体中文界面；电脑端 DSH 的语言请到电脑上设置。")
                .setPositiveButton("知道了", null)
                .show();
    }

    void showAccentPicker() {
        final String[] names = { "经典蓝", "深海蓝", "薄荷绿", "粉紫", "日落橙", "玫瑰红" };
        final int[] cols = { 0xFF4D6BFE, 0xFF2563EB, 0xFF10B981, 0xFFA855F7, 0xFFF97316, 0xFFE11D48 };
        int cur = 0;
        for (int i = 0; i < cols.length; i++) { if (cols[i] == BLUE) { cur = i; break; } }
        new android.app.AlertDialog.Builder(this)
                .setTitle("外观 · 主题色")
                .setSingleChoiceItems(names, cur, (d, which) -> {
                    BLUE = cols[which];
                    prefs().edit().putInt("accent", BLUE).apply();
                    d.dismiss();
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void showFontSizePicker() {
        final String[] names = { "小", "标准", "大", "特大" };
        final float[] vals = { 0.88f, 1.0f, 1.15f, 1.3f };
        int cur = 1;
        for (int i = 0; i < vals.length; i++) {
            if (Math.abs(vals[i] - fontScale) < 0.05f) { cur = i; break; }
        }
        new android.app.AlertDialog.Builder(this)
                .setTitle("字体大小")
                .setSingleChoiceItems(names, cur, (d, which) -> {
                    fontScale = vals[which];
                    prefs().edit().putFloat("fontScale", fontScale).apply();
                    d.dismiss();
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void confirmToggle(String title, String msg, Runnable onOk) {
        new android.app.AlertDialog.Builder(this)
                .setTitle(title)
                .setMessage(msg)
                .setPositiveButton("确定", (d, w) -> onOk.run())
                .setNegativeButton("取消", null)
                .show();
    }

    void openPersonalize() {
        if (!"personalize".equals(screen)) { pushNav(); }
        screen = "personalize";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("个性化", true));

        ScrollView sv = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), 0, dp(16), dp(24));
        addSection(page, "个人资料", new String[][] {
            { "头像", hasAvatar() ? "已自定义" : "默认" },
            { "昵称", userName == null || userName.length() == 0 ? "於洪列" : userName },
        });
        addSection(page, "界面", new String[][] {
            { "界面风格", themeDark ? "深色" : "浅色" },
            { "主题色", accentLabel() },
            { "应用图标", iconLabel() },
            { "字体大小", fontSizeLabel() },
        });
        addSection(page, "聊天", new String[][] {
            { "繁忙时发送方式", steerWhenBusy ? "插话发送" : "排队发送" },
            { "显示表情包图片", showMemes ? "开" : "关" },
            { "思考过程", thinkModeLabel() },
        });
        sv.addView(page);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    void showThemePicker() {
        final boolean[] choice = { themeDark };
        new android.app.AlertDialog.Builder(this)
                .setTitle("界面风格")
                .setSingleChoiceItems(new String[]{ "浅色", "深色" }, themeDark ? 1 : 0,
                        (d, which) -> choice[0] = (which == 1))
                .setPositiveButton("应用", (d, w) -> {
                    if (choice[0] != themeDark) { setThemeDark(choice[0]); }
                    else { refreshStylePage(); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void applyLauncherIcon(String id) {
        String[] ids = { "default", "blue", "purple", "green", "dark", "pink", "orange" };
        String target = null;
        for (String s : ids) {
            if (s.equals(id)) { target = s; break; }
        }
        if (target == null) { target = "default"; }
        android.content.pm.PackageManager pm = getPackageManager();
        for (String s : ids) {
            String alias = "com.dsh.remote.Launcher" + Character.toUpperCase(s.charAt(0)) + s.substring(1);
            int state = s.equals(target)
                    ? android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_ENABLED
                    : android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DISABLED;
            pm.setComponentEnabledSetting(new android.content.ComponentName("com.dsh.remote", alias),
                    state, android.content.pm.PackageManager.DONT_KILL_APP);
        }
        launcherIcon = target;
    }

    String iconLabel() {
        if ("blue".equals(launcherIcon)) { return "蓝色"; }
        if ("purple".equals(launcherIcon)) { return "紫色"; }
        if ("green".equals(launcherIcon)) { return "绿色"; }
        if ("dark".equals(launcherIcon)) { return "深色"; }
        if ("pink".equals(launcherIcon)) { return "粉色"; }
        if ("orange".equals(launcherIcon)) { return "橙色"; }
        return "蓝紫渐变（默认）";
    }

    void showIconPicker() {
        final String[] ids = { "default", "blue", "purple", "green", "dark", "pink", "orange" };
        final String[] names = { "蓝紫渐变（默认）", "蓝色", "紫色", "绿色", "深色", "粉色", "橙色" };
        final String[] choice = { launcherIcon == null || launcherIcon.length() == 0 ? "default" : launcherIcon };
        int cur = 0;
        for (int i = 0; i < ids.length; i++) {
            if (ids[i].equals(choice[0])) { cur = i; break; }
        }
        new android.app.AlertDialog.Builder(this)
                .setTitle("应用图标")
                .setSingleChoiceItems(names, cur, (d, which) -> choice[0] = ids[which])
                .setPositiveButton("应用", (d, w) -> {
                    prefs().edit().putString("launcherIcon", choice[0]).apply();
                    applyLauncherIcon(choice[0]);
                    toastMsg("图标已切换，桌面可能需要几秒刷新");
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void showSteerPicker() {
        final boolean[] choice = { steerWhenBusy };
        new android.app.AlertDialog.Builder(this)
                .setTitle("繁忙时发送方式")
                .setSingleChoiceItems(new String[]{ "排队发送（等当前回答结束）", "插话发送（插入当前运行中的会话）" },
                        steerWhenBusy ? 1 : 0, (d, which) -> choice[0] = (which == 1))
                .setPositiveButton("应用", (d, w) -> {
                    steerWhenBusy = choice[0];
                    prefs().edit().putBoolean("steerWhenBusy", steerWhenBusy).apply();
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void showAvatarMenu() {
        String[] items = { "从相册选择头像", "恢复默认头像" };
        new android.app.AlertDialog.Builder(this)
                .setTitle("头像")
                .setItems(items, (d, which) -> {
                    if (which == 0) { pickAvatarImage(); }
                    else {
                        java.io.File f = avatarFile();
                        if (f.exists()) { f.delete(); }
                        refreshDrawer();
                        refreshStylePage();
                    }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void pickAvatarImage() {
        try {
            if (android.os.Build.VERSION.SDK_INT >= 33) {
                android.content.Intent i = new android.content.Intent(android.provider.MediaStore.ACTION_PICK_IMAGES);
                i.setType("image/*");
                startActivityForResult(i, REQ_AVATAR_IMAGE);
                return;
            }
        } catch (Exception e) { }
        try {
            android.content.Intent i = new android.content.Intent(android.content.Intent.ACTION_PICK);
            i.setDataAndType(android.provider.MediaStore.Images.Media.EXTERNAL_CONTENT_URI, "image/*");
            startActivityForResult(i, REQ_AVATAR_IMAGE);
        } catch (Exception e) {
            toastMsg("打不开相册");
        }
    }

    void showNicknameDialog() {
        final EditText e = new EditText(this);
        e.setText(userName == null ? "" : userName);
        e.setHint("输入昵称");
        new android.app.AlertDialog.Builder(this)
                .setTitle("昵称")
                .setView(e)
                .setPositiveButton("保存", (d, w) -> {
                    String v = e.getText().toString().trim();
                    if (v.length() == 0) { v = "於洪列"; }
                    userName = v;
                    prefs().edit().putString("userName", userName).apply();
                    refreshDrawer();
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void showPersonalizeDialog() {
        final boolean[] checked = { showMemes };
        new android.app.AlertDialog.Builder(this)
                .setTitle("个性化")
                .setMultiChoiceItems(new String[]{ "显示表情包图片" }, checked,
                        (d, which, isChecked) -> { checked[which] = isChecked; })
                .setPositiveButton("保存", (d, w) -> {
                    showMemes = checked[0];
                    prefs().edit().putBoolean("showMemes", showMemes).apply();
                    openSettings();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    String thinkModeLabel() {
        switch (thinkMode) {
            case 0: return "始终展开";
            case 2: return "始终不展开";
            case 3: return "不显示思考过程（仅显示:思考中）";
            default: return "选择展开…";
        }
    }

    void showThinkModePicker() {
        final String[] labels = { "始终展开", "选择展开…", "始终不展开", "不显示思考过程（仅显示:思考中）" };
        new android.app.AlertDialog.Builder(this)
                .setTitle("思考过程")
                .setSingleChoiceItems(labels, thinkMode, (d, which) -> {
                    thinkMode = which;
                    prefs().edit().putInt("thinkMode", thinkMode).apply();
                    d.dismiss();
                    refreshStylePage();
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void openTtsSettings() {
        try {
            startActivity(new android.content.Intent("com.android.settings.TTS_SETTINGS"));
        } catch (Exception e) {
            try {
                startActivity(new android.content.Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS));
                toastMsg("已打开系统设置，请在文字转语音里选择音色");
            } catch (Exception e2) {
                toastMsg("打不开系统语音设置");
            }
        }
    }

    void showAgreementDialog() {
        String txt = "本应用是本地 DeepSeek Harness 的远程客户端：\n"
                + "1. 会话、模型、文件和权限都来自你电脑端运行的 bridge 与 DSH。\n"
                + "2. 手机与电脑之间的连接是局域网明文 HTTP，请只在可信网络中使用。\n"
                + "3. 模型调用产生的费用与额度由电脑端 DSH 及对应模型服务决定。\n"
                + "4. 手机本地只保存连接地址、访问令牌和少量界面偏好设置。";
        new android.app.AlertDialog.Builder(this)
                .setTitle("服务协议")
                .setMessage(txt)
                .setPositiveButton("知道了", null)
                .show();
    }

    void showHelpDialog() {
        String txt = "1. 电脑端运行 bridge.py，连接设置填电脑地址和令牌（bridge-token.txt）。\n"
                + "2. 抽屉里的会话和电脑端 DSH 是同一批；点 ＋ 可新建对话。\n"
                + "3. 投屏支持双指缩放、拖动和切换单个显示器。\n"
                + "4. 电脑文件支持点开文件夹、输入路径定位、上一级返回。\n"
                + "5. 对话里输入 [表情: 描述] 会自动配图；本地 Ollama 建议用极简模式新建对话。\n"
                + "6. 有问题可在对话里直接给助手反馈。";
        new android.app.AlertDialog.Builder(this)
                .setTitle("帮助与反馈")
                .setMessage(txt)
                .setPositiveButton("复制服务器地址", (d, w) -> copyText(serverBase))
                .setNegativeButton("关闭", null)
                .show();
    }

    // ---------- 在线更新（下载 /api/apk，校验 sha256，走 PackageInstaller 安装） ----------

    final android.content.BroadcastReceiver installReceiver = new android.content.BroadcastReceiver() {
        @Override public void onReceive(android.content.Context context, android.content.Intent intent) {
            int status = intent.getIntExtra(android.content.pm.PackageInstaller.EXTRA_STATUS,
                    android.content.pm.PackageInstaller.STATUS_FAILURE);
            if (status == android.content.pm.PackageInstaller.STATUS_PENDING_USER_ACTION) {
                android.content.Intent confirm = intent.getParcelableExtra(android.content.Intent.EXTRA_INTENT);
                if (confirm != null) {
                    confirm.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
                    try { startActivity(confirm); } catch (Exception e) { toastMsg("无法打开安装界面"); }
                }
            } else if (status == android.content.pm.PackageInstaller.STATUS_SUCCESS) {
                toastMsg("安装完成，重开应用生效");
            } else {
                String msg = intent.getStringExtra(android.content.pm.PackageInstaller.EXTRA_STATUS_MESSAGE);
                if (pendingUpdateName.length() > 0) {
                    prefs().edit().putString("skipUpdate", pendingUpdateName).apply();
                }
                toastMsg("安装失败：" + (msg == null ? ("状态 " + status) : msg)
                        + "。如果反复提示，请卸载旧版后从电脑/网盘重新安装。");
            }
        }
    };

    void registerInstallReceiver() {
        android.content.IntentFilter f = new android.content.IntentFilter("com.dsh.remote.INSTALL_RESULT");
        try {
            if (android.os.Build.VERSION.SDK_INT >= 33) {
                registerReceiver(installReceiver, f, android.content.Context.RECEIVER_NOT_EXPORTED);
            } else {
                registerReceiver(installReceiver, f);
            }
        } catch (Exception e) { }
    }

    void toastMsg(String msg) {
        android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_SHORT).show();
    }

    String localVersionName() {
        try {
            android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            return pi.versionName == null ? "" : pi.versionName;
        } catch (Exception e) { return ""; }
    }

    int localVersionCode() {
        try {
            android.content.pm.PackageInfo pi = getPackageManager().getPackageInfo(getPackageName(), 0);
            if (android.os.Build.VERSION.SDK_INT >= 28) { return (int) pi.getLongVersionCode(); }
            return pi.versionCode;
        } catch (Exception e) { return 0; }
    }

    void checkUpdate(final boolean manual) {
        new Thread(() -> {
            final String res = httpGet("/api/apk/info");
            if (res == null) {
                if (manual) { ui.post(() -> toastMsg("检查更新失败：连不上电脑端")); }
                return;
            }
            try {
                org.json.JSONObject o = new org.json.JSONObject(res);
                if (!o.optBoolean("ok")) {
                    if (manual) {
                        final String err = o.optString("error");
                        ui.post(() -> toastMsg("检查更新失败：" + err));
                    }
                    return;
                }
                final int remoteCode = o.optInt("versionCode", 0);
                final String remoteName = o.optString("versionName", "");
                final long size = o.optLong("size", 0);
                final String sha = o.optString("sha256", "");
                final int localCode = localVersionCode();
                final String localName = localVersionName();
                ui.post(() -> {
                    if (remoteCode <= localCode) {
                        if (manual) { toastMsg("已是最新版本 " + localName); }
                        return;
                    }
                    if (!manual && remoteName.equals(prefs().getString("skipUpdate", ""))) { return; }
                    new android.app.AlertDialog.Builder(this)
                            .setTitle("发现新版本")
                            .setMessage("当前 " + localName + "，最新 " + remoteName + "（约 "
                                    + Math.max(1, size / 1024) + " KB）\n下载后按提示安装，重开应用生效。")
                            .setPositiveButton("下载更新", (d, w) -> {
                                pendingUpdateName = remoteName;
                                prefs().edit().putString("skipUpdate", remoteName).apply();
                                if (ensureInstallPermission()) { downloadApk(sha); }
                            })
                            .setNegativeButton("取消", (d, w) -> {
                                if (!manual) { prefs().edit().putString("skipUpdate", remoteName).apply(); }
                            })
                            .show();
                });
            } catch (Exception e) {
                if (manual) { ui.post(() -> toastMsg("检查更新失败：" + e.getMessage())); }
            }
        }).start();
    }

    boolean ensureInstallPermission() {
        if (android.os.Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
            toastMsg("请允许「安装未知应用」后重新检查更新");
            try {
                startActivity(new android.content.Intent(
                        android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                        android.net.Uri.parse("package:" + getPackageName())));
            } catch (Exception e) { }
            return false;
        }
        return true;
    }

    String sha256Hex(byte[] data) {
        try {
            java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
            byte[] d = md.digest(data);
            StringBuilder sb = new StringBuilder();
            for (byte b : d) { sb.append(String.format("%02x", b)); }
            return sb.toString();
        } catch (Exception e) { return ""; }
    }

    void downloadApk(final String expectSha) {
        toastMsg("正在下载更新…");
        new Thread(() -> {
            final byte[] data = httpGetBytes("/api/apk");
            if (data == null) {
                if (pendingUpdateName.length() > 0) {
                    prefs().edit().putString("skipUpdate", pendingUpdateName).apply();
                }
                ui.post(() -> toastMsg("下载失败：连不上电脑端"));
                return;
            }
            if (expectSha.length() > 0 && !expectSha.equalsIgnoreCase(sha256Hex(data))) {
                if (pendingUpdateName.length() > 0) {
                    prefs().edit().putString("skipUpdate", pendingUpdateName).apply();
                }
                ui.post(() -> toastMsg("下载校验失败，请重试"));
                return;
            }
            try {
                installApk(data);
            } catch (Exception e) {
                ui.post(() -> toastMsg("安装失败：" + e.getMessage()));
            }
        }).start();
    }

    void installApk(byte[] data) throws Exception {
        android.content.pm.PackageInstaller pi = getPackageManager().getPackageInstaller();
        android.content.pm.PackageInstaller.SessionParams sp =
                new android.content.pm.PackageInstaller.SessionParams(
                        android.content.pm.PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        sp.setAppPackageName(getPackageName());
        final int sid = pi.createSession(sp);
        android.content.pm.PackageInstaller.Session session = pi.openSession(sid);
        try {
            try (OutputStream os = session.openWrite("base.apk", 0, data.length)) {
                os.write(data);
                session.fsync(os);
            }
            android.content.Intent intent =
                    new android.content.Intent("com.dsh.remote.INSTALL_RESULT").setPackage(getPackageName());
            int flags = android.app.PendingIntent.FLAG_UPDATE_CURRENT;
            if (android.os.Build.VERSION.SDK_INT >= 31) { flags |= android.app.PendingIntent.FLAG_MUTABLE; }
            android.app.PendingIntent pending =
                    android.app.PendingIntent.getBroadcast(this, sid, intent, flags);
            session.commit(pending.getIntentSender());
        } finally {
            session.close();
        }
    }

    void hideKeyboard() {
        View focus = getCurrentFocus();
        android.view.inputmethod.InputMethodManager imm =
                (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (focus != null && imm != null) {
            imm.hideSoftInputFromWindow(focus.getWindowToken(), 0);
            focus.clearFocus();
        }
    }
    void showSystemMenu() {
        String[][] items = {
            { "会话统计", "当前会话的 Token、缓存命中、上下文" },
            { "会话轨迹", "查看 DSH 已有轨迹（包含等待中）" },
            { "生成的文件", "本次会话 AI 写过的文件" },
            { "分享整个会话", "导出为 txt 转发，过大自动压缩" },
            { "投屏", "查看电脑屏幕" },
            { "控制台", "在电脑上执行指令" },
            { "远程查看", "远程桌面预览" },
            { "电脑文件", "浏览与下载电脑文件" },
            { "新建会话", "在电脑上开一个新对话" },
            { "远程开机", "Wake-on-LAN 唤醒电脑" },
            { "远程关机", "关机或重启电脑" },
            { "关闭显示器", "用桌面「关闭显示器」快捷方式关屏" },
            { "休眠电脑", "让电脑进入休眠（桌面休眠.bat）" },
            { "刷新", "重新同步电脑端状态" },
        };
        showSheet("电脑", items, v -> {
            if (v.equals("刷新")) {
                loadSessions();
                android.widget.Toast.makeText(this, "已刷新会话列表", android.widget.Toast.LENGTH_SHORT).show();
                return;
            }
            if (v.equals("会话统计")) { openStats(currentSid, chatTitle); return; }
            if (v.equals("会话轨迹")) { openTrajectory(currentSid, chatTitle); return; }
            if (v.equals("生成的文件")) { openGeneratedFiles(currentSid, chatTitle); return; }
            if (v.equals("分享整个会话")) { shareSession(currentSid, chatTitle); return; }
            if (v.equals("新建会话")) { newSession(); return; }
            if (v.equals("远程开机")) { showWakeDialog(); return; }
            if (v.equals("远程关机")) { showPowerDialog(); return; }
            if (v.equals("关闭显示器")) { sendPower("monitor_off"); return; }
            if (v.equals("休眠电脑")) {
                confirmToggle("休眠电脑", "确定让电脑进入休眠？", () -> sendPower("hibernate"));
                return;
            }
            openFeature(v);
        });
    }

    void showWakeDialog() {
        String mac = wolMac == null ? "" : wolMac.trim();
        if (mac.length() == 0) { showWakeMacDialog(); return; }
        new android.app.AlertDialog.Builder(this)
                .setTitle("远程开机（Wake-on-LAN）")
                .setMessage("向网卡 " + mac + " 发送唤醒魔术包。\n要求：主板/网卡已开启 Wake-on-LAN，手机和电脑在同一局域网（或网关允许广播转发）。")
                .setPositiveButton("发送唤醒包", (d, w) -> sendWol(mac))
                .setNeutralButton("修改 MAC", (d, w) -> showWakeMacDialog())
                .setNegativeButton("取消", null)
                .show();
    }

    void showWakeMacDialog() {
        final EditText e = new EditText(this);
        e.setText(wolMac);
        e.setHint("例如 A8-74-84-72-9D-F8");
        new android.app.AlertDialog.Builder(this)
                .setTitle("电脑有线网卡 MAC 地址")
                .setView(e)
                .setPositiveButton("保存并发送", (d, w) -> {
                    wolMac = e.getText().toString().trim();
                    prefs().edit().putString("wolMac", wolMac).apply();
                    sendWol(wolMac);
                })
                .setNegativeButton("取消", null)
                .show();
    }

    byte[] parseMac(String s) {
        if (s == null) { return null; }
        String clean = s.replaceAll("[^0-9A-Fa-f]", "");
        if (clean.length() != 12) { return null; }
        byte[] out = new byte[6];
        try {
            for (int i = 0; i < 6; i++) {
                out[i] = (byte) Integer.parseInt(clean.substring(i * 2, i * 2 + 2), 16);
            }
        } catch (Exception e) {
            return null;
        }
        return out;
    }

    void sendWol(String macStr) {
        final byte[] mac = parseMac(macStr);
        if (mac == null) {
            toastMsg("MAC 格式不对，例如 A8-74-84-72-9D-F8");
            return;
        }
        new Thread(() -> {
            java.util.LinkedHashSet<String> targets = new java.util.LinkedHashSet<>();
            targets.add("255.255.255.255");
            try {
                String host = java.net.URI.create(normBase(serverBase)).getHost();
                if (host != null && host.matches("\\d+\\.\\d+\\.\\d+\\.\\d+")) {
                    targets.add(host.substring(0, host.lastIndexOf('.')) + ".255");
                }
            } catch (Exception e) { }
            try {
                org.json.JSONArray arr = new org.json.JSONArray(endpointsCache);
                for (int i = 0; i < arr.length(); i++) {
                    org.json.JSONObject ep = arr.optJSONObject(i);
                    if (ep == null || !"lan".equals(ep.optString("type", ""))) { continue; }
                    try {
                        String host = java.net.URI.create(ep.optString("url")).getHost();
                        if (host != null && host.matches("\\d+\\.\\d+\\.\\d+\\.\\d+")) {
                            targets.add(host.substring(0, host.lastIndexOf('.')) + ".255");
                        }
                    } catch (Exception ignore) { }
                }
            } catch (Exception e) { }
            byte[] packet = new byte[6 + 16 * 6];
            for (int i = 0; i < 6; i++) { packet[i] = (byte) 0xFF; }
            for (int i = 0; i < 16; i++) { System.arraycopy(mac, 0, packet, 6 + i * 6, 6); }
            boolean sent = false;
            try {
                java.net.DatagramSocket sock = new java.net.DatagramSocket();
                sock.setBroadcast(true);
                for (String t : targets) {
                    for (int port : new int[]{ 9, 7 }) {
                        try {
                            sock.send(new java.net.DatagramPacket(packet, packet.length,
                                    java.net.InetAddress.getByName(t), port));
                            sent = true;
                        } catch (Exception ignore) { }
                    }
                }
                sock.close();
            } catch (Exception e) { }
            final boolean ok = sent;
            ui.post(() -> toastMsg(ok ? "唤醒包已发送，等电脑启动…（需主板/网卡支持 WOL）" : "发送失败，请检查网络"));
        }).start();
    }

    void showPowerDialog() {
        new android.app.AlertDialog.Builder(this)
                .setTitle("远程关机 / 重启")
                .setMessage("将向电脑发送关机或重启指令，电脑上未保存的内容会丢失。")
                .setPositiveButton("关机", (d, w) -> sendPower("shutdown"))
                .setNeutralButton("重启", (d, w) -> sendPower("reboot"))
                .setNegativeButton("取消", null)
                .show();
    }

    void sendPower(final String action) {
        new Thread(() -> {
            String res = httpPost("/api/power", "{\"action\":\"" + action + "\"}");
            String m;
            try {
                org.json.JSONObject o = new org.json.JSONObject(res);
                if (o.optBoolean("ok")) {
                    if ("monitor_off".equals(action)) {
                        m = "已调用桌面「关闭显示器」快捷方式（按键盘唤醒）";
                    } else if ("hibernate".equals(action)) {
                        m = "已发送休眠指令，电脑正在休眠";
                    } else {
                        m = "已发送" + ("reboot".equals(action) ? "重启" : "关机") + "指令";
                    }
                } else {
                    m = "失败：" + o.optString("error");
                }
            } catch (Exception e) {
                m = "失败：" + res;
            }
            final String msg = m;
            ui.post(() -> toastMsg(msg));
        }).start();
    }

    void newSession() {
        new Thread(() -> {
            String res = httpGet("/api/dsh/sessions?limit=60");
            final java.util.LinkedHashSet<String> dirs = new java.util.LinkedHashSet<>();
            try {
                org.json.JSONArray arr = new org.json.JSONObject(res == null ? "{}" : res).optJSONArray("sessions");
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        String cwd = arr.getJSONObject(i).optString("cwd");
                        if (cwd != null && cwd.length() > 0) { dirs.add(cwd); }
                    }
                }
            } catch (Exception e) { }
            ui.post(() -> {
                final java.util.List<String> opts = new java.util.ArrayList<>(dirs);
                opts.add("输入路径…");
                new android.app.AlertDialog.Builder(this)
                        .setTitle("选择工作区")
                        .setItems(opts.toArray(new String[0]), (d, which) -> {
                            if (which == opts.size() - 1) { askPath(); }
                            else { createSessionIn(opts.get(which)); }
                        })
                        .setNegativeButton("取消", null)
                        .show();
            });
        }).start();
    }

    void newSessionInCurrent() {
        new Thread(() -> {
            String res = httpGet("/api/dsh/sessions?limit=60");
            String cwd = null;
            try {
                org.json.JSONArray arr = new org.json.JSONObject(res == null ? "{}" : res).optJSONArray("sessions");
                if (arr != null) {
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject o = arr.getJSONObject(i);
                        if (currentSid != null && currentSid.equals(o.optString("id"))) {
                            cwd = o.optString("cwd");
                            break;
                        }
                    }
                    if (cwd == null && arr.length() > 0) { cwd = arr.getJSONObject(0).optString("cwd"); }
                }
            } catch (Exception e) { }
            if (cwd == null || cwd.length() == 0) {
                ui.post(this::askPath);
                return;
            }
            createSessionIn(cwd);
        }).start();
    }
    void askPath() {
        final EditText input = new EditText(this);
        input.setHint("例如 C:\\Users\\你的用户名\\Documents\\deepseek-chat");
        input.setSingleLine(true);
        new android.app.AlertDialog.Builder(this)
                .setTitle("工作区路径")
                .setView(input)
                .setPositiveButton("确定", (d, w) -> {
                    String p = input.getText().toString().trim();
                    if (p.length() > 0) { createSessionIn(p); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void createSessionIn(final String cwd) {
        new Thread(() -> {
            String preset = currentPreset;
            if ("ollama".equals(curProvider) && !userPickedMode
                    && (preset.length() == 0 || "standard".equals(preset))) {
                preset = "minimal";   // 本地模型走极简模式：系统提示/工具从 ~12k token 降到 ~2k，回复快很多
            }
            final String usedPreset = preset;
            ui.post(() -> toastMsg("正在创建会话…"));
            String body = "{\"cwd\":\"" + jsonEsc(cwd) + "\""
                    + (usedPreset.length() == 0 ? "" : ",\"agentPreset\":\"" + jsonEsc(usedPreset) + "\"") + "}";
            final String res = httpPost("/api/dsh/new", body);
            ui.post(() -> {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res == null ? "{\"ok\":false,\"error\":\"connect_failed\"}" : res);
                    if (!o.optBoolean("ok")) {
                        showToastLine("新建失败：" + o.optString("error"));
                        return;
                    }
                    String sid = o.optString("sid");
                    if (sid.length() > 0) {
                        applyLastModelAfterLoad = lastModel.length() > 0;
                        pendingModel = false;
                        currentSessionCwd = cwd == null ? "" : cwd;
                        showChat(sid, "新对话");
                    }
                } catch (Exception e) { }
            });
        }).start();
    }
    void startShellPolling(final TextView out, final ScrollView sv, final boolean[] follow) {
        final int gen = ++shellGen;
        shellOn = true;
        shellPos = 0;
        new Thread(() -> {
            long remoteGen = -1;
            while (shellOn && gen == shellGen) {
                String res = httpGet("/api/shell/read?since=" + shellPos);
                if (res != null) {
                    try {
                        org.json.JSONObject o = new org.json.JSONObject(res);
                        final String data = o.optString("data");
                        String sh = o.optString("shell", "");
                        if (sh.length() > 0) { currentShellKind = sh; }
                        long g = o.optLong("gen", -1);
                        if (g >= 0) {
                            if (remoteGen >= 0 && g != remoteGen) {
                                // shell 被切换/重启过，缓冲偏移失效：清空终端并从 0 重新同步
                                remoteGen = g;
                                shellPos = 0;
                                ui.post(() -> out.setText(""));
                                try { Thread.sleep(400); } catch (InterruptedException ie) { return; }
                                continue;
                            }
                            remoteGen = g;
                        }
                        long pos = o.optLong("pos", shellPos);
                        shellPos = pos;
                        if (data.length() > 0) {
                            ui.post(() -> {
                                out.append(data);
                                if (follow[0]) {
                                    sv.post(() -> { if (follow[0]) { sv.fullScroll(View.FOCUS_DOWN); } });
                                }
                            });
                        }
                    } catch (Exception e) { }
                }
                try {
                    Thread.sleep(400);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }).start();
    }
    void postMouse(String body) {
        mousePool.execute(() -> httpPost("/api/mouse", body));
    }

    void postKeyboard(String body) {
        mousePool.execute(() -> httpPost("/api/keyboard", body));
    }

    /** 当前截屏对应的屏幕区域：{x, y, width, height}，mon=-1 为整个虚拟桌面。 */
    int[] screenRect(int mon) {
        if (mon >= 0) {
            int[] g = screenGeom.get(mon);
            return g != null ? g : new int[]{ 0, 0, 1920, 1080 };
        }
        if (screenGeom.isEmpty()) { return new int[]{ 0, 0, 1920, 1080 }; }
        int minX = Integer.MAX_VALUE, minY = Integer.MAX_VALUE;
        int maxX = Integer.MIN_VALUE, maxY = Integer.MIN_VALUE;
        for (int[] g : screenGeom.values()) {
            minX = Math.min(minX, g[0]);
            minY = Math.min(minY, g[1]);
            maxX = Math.max(maxX, g[0] + g[2]);
            maxY = Math.max(maxY, g[1] + g[3]);
        }
        return new int[]{ minX, minY, maxX - minX, maxY - minY };
    }

    void openFeature(final String name) {
        hideKeyboard();
        if (voiceListening) { stopVoiceAll(); }
        chatInput = null;
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screenOn = false;
        shellOn = false;
        if (name.equals("电脑文件")) {
            openCurrentWorkspaceFiles();
            return;
        }
        pushNav();
        currentFeatureName = name;
        screen = "feature";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar(name, true));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(16), dp(8), dp(16), dp(16));

        if (name.equals("控制台(cmd)") || name.equals("控制台")) {
            final TextView out = tv("", 12.5f, Color.parseColor("#D8DEE9"));
            out.setTypeface(android.graphics.Typeface.MONOSPACE);
            out.setBackground(round(Color.parseColor("#0F1115"), 14));
            out.setPadding(dp(12), dp(12), dp(12), dp(12));
            out.setFocusable(false);
            out.setFocusableInTouchMode(false);
            final ScrollView sv = new ScrollView(this);
            sv.setBackground(round(Color.parseColor("#0F1115"), 14));
            sv.addView(out);
            // 只有用户停在底部时才自动跟随新输出；向上翻看历史时不再被拉回底部
            final boolean[] follow = { true };
            final int[] lastH = { -1 };
            final int[] lastVH = { -1 };
            sv.setOnScrollChangeListener((v, sx, sy, osx, osy) -> {
                View ch = sv.getChildAt(0);
                if (ch == null) { return; }
                int h = ch.getHeight();
                int vh = sv.getHeight();
                boolean sizeChanged = h != lastH[0] || vh != lastVH[0];
                lastH[0] = h;
                lastVH[0] = vh;
                int max = h - vh;
                if (sizeChanged) {
                    if (sy >= max - dp(8)) { follow[0] = true; }
                    return;
                }
                follow[0] = sy >= max - dp(8);
            });

            LinearLayout shells = new LinearLayout(this);
            shells.setOrientation(LinearLayout.HORIZONTAL);
            shells.setPadding(0, 0, 0, dp(8));
            String[] shellLabels = { "cmd", "PowerShell", "Bash" };
            String[] shellIds = { "cmd", "powershell", "bash" };
            for (int si = 0; si < shellIds.length; si++) {
                final String sk = shellIds[si];
                TextView sc = chip(shellLabels[si], si == 0);
                sc.setOnClickListener(v -> {
                    currentShellKind = sk;
                    new Thread(() -> {
                        httpPost("/api/shell/open", "{\"shell\":\"" + sk + "\"}");
                        ui.post(() -> { out.setText(""); shellPos = 0; });
                    }).start();
                });
                shells.addView(sc);
            }
            body.addView(shells);
            body.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

            LinearLayout row = new LinearLayout(this);
            row.setOrientation(LinearLayout.HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);

            final EditText cmd = new EditText(this);
            cmd.setHint("输入指令，回车执行");
            cmd.setTextSize(14);
            cmd.setTextColor(INK);
            cmd.setHintTextColor(Color.parseColor("#B4B8C0"));
            cmd.setSingleLine(true);
            cmd.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
            cmd.setShowSoftInputOnFocus(true);
            cmd.setOnTouchListener((v, ev) -> {
                if (ev.getActionMasked() == android.view.MotionEvent.ACTION_DOWN) {
                    v.requestFocus();
                    try {
                        android.view.inputmethod.InputMethodManager imm =
                                (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
                        imm.restartInput(cmd);
                        imm.showSoftInput(cmd, android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
                    } catch (Exception e) { }
                }
                return false;
            });
            cmd.setOnFocusChangeListener((v, hasFocus) -> {
                if (hasFocus) {
                    try {
                        android.view.inputmethod.InputMethodManager imm =
                                (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
                        imm.restartInput(cmd);
                    } catch (Exception e) { }
                }
            });
            cmd.setBackground(roundStroke(CARD, 14, LINE));
            cmd.setPadding(dp(14), dp(12), dp(14), dp(12));
            row.addView(cmd, new LinearLayout.LayoutParams(0, -2, 1f));

            final TextView run = tv("→", 18, Color.WHITE);
            run.setGravity(Gravity.CENTER);
            run.setBackground(round(BLUE, 20));
            LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(dp(44), dp(44));
            rlp.leftMargin = dp(8);
            row.addView(run, rlp);

            LinearLayout.LayoutParams bodyLp = new LinearLayout.LayoutParams(-1, -2);
            bodyLp.topMargin = dp(10);
            body.addView(row, bodyLp);

            Runnable send = () -> {
                String text = cmd.getText().toString();
                if (text.length() == 0) { return; }
                cmd.setText("");
                // 发送后保持输入框焦点和键盘，方便连续输入多条命令
                cmd.requestFocus();
                try {
                    android.view.inputmethod.InputMethodManager imm =
                            (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
                    imm.showSoftInput(cmd, android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
                } catch (Exception e) { }
                boolean localEcho = "cmd".equals(currentShellKind);
                if (localEcho) {
                    out.append("\n> " + text + "\n");
                    if (follow[0]) {
                        sv.post(() -> { if (follow[0]) { sv.fullScroll(View.FOCUS_DOWN); } });
                    }
                }
                String esc = text.replace("\\", "\\\\").replace("\"", "\\\"");
                final String payload = "{\"data\":\"" + esc + "\\r\\n\"" + (localEcho ? ",\"echo\":false" : "") + "}";
                new Thread(() -> httpPost("/api/shell/write", payload)).start();
            };
            run.setOnClickListener(v -> send.run());
            cmd.setOnEditorActionListener((v, actionId, event) -> { send.run(); return true; });

            new Thread(() -> httpPost("/api/shell/open", "{}")).start();
            startShellPolling(out, sv, follow);
            cmd.requestFocus();
            cmd.postDelayed(() -> {
                if (!"feature".equals(screen)) { return; }
                cmd.requestFocus();
                try {
                    android.view.inputmethod.InputMethodManager imm =
                            (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
                    imm.restartInput(cmd);
                    imm.showSoftInput(cmd, android.view.inputmethod.InputMethodManager.SHOW_IMPLICIT);
                } catch (Exception e) { }
            }, 250);        } else if (name.equals("投屏") || name.equals("远程查看")) {
            screenMonitor = -1;
            final ZoomImageView img = new ZoomImageView(this);
            img.setBackgroundColor(Color.parseColor("#101114"));

            final java.util.List<TextView> monitorChips = new java.util.ArrayList<>();
            final java.util.List<Integer> monitorIds = new java.util.ArrayList<>();
            final LinearLayout chipsRow = new LinearLayout(this);
            chipsRow.setOrientation(LinearLayout.HORIZONTAL);
            chipsRow.setGravity(Gravity.CENTER_VERTICAL);
            final android.widget.HorizontalScrollView chipScroll = new android.widget.HorizontalScrollView(this);
            chipScroll.setHorizontalScrollBarEnabled(false);
            chipScroll.addView(chipsRow);

            final Runnable refreshChipStyles = () -> {
                for (int i = 0; i < monitorChips.size(); i++) {
                    TextView c = monitorChips.get(i);
                    boolean on = monitorIds.get(i) == screenMonitor;
                    c.setTextColor(on ? BLUE : INK);
                    c.setBackground(round(on ? BUBBLE : SOFT, 999));
                }
                // 自动按显示器数量调整“全部”视图的拖动速度
                img.panBase = screenMonitor < 0 ? Math.max(1f, monitorIds.size() - 1) : 1f;
            };

            TextView all = tv("全部", 13, BLUE);
            all.setBackground(round(BUBBLE, 999));
            all.setPadding(dp(12), dp(8), dp(12), dp(8));
            LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-2, -2);
            alp.rightMargin = dp(8);
            all.setOnClickListener(v -> { screenMonitor = -1; img.resetZoom(); refreshChipStyles.run(); });
            chipsRow.addView(all, alp);
            monitorChips.add(all);
            monitorIds.add(-1);
            body.addView(chipScroll, new LinearLayout.LayoutParams(-1, -2));

            final TextView zoomLabel = tv("100%", 12.5f, MUTED);
            LinearLayout zoomRow = new LinearLayout(this);
            zoomRow.setOrientation(LinearLayout.HORIZONTAL);
            zoomRow.setGravity(Gravity.CENTER_VERTICAL);
            zoomRow.setPadding(0, 0, 0, dp(6));
            TextView zoomOut = chip("－", false);
            zoomOut.setOnClickListener(v -> img.zoomBy(-0.5f));
            zoomRow.addView(zoomOut);
            TextView zoomIn = chip("＋", false);
            zoomIn.setOnClickListener(v -> img.zoomBy(0.5f));
            zoomRow.addView(zoomIn);
            TextView zoom2x = chip("×2", false);
            zoom2x.setOnClickListener(v -> img.setZoom(2f));
            zoomRow.addView(zoom2x);
            TextView zoom4x = chip("×4", false);
            zoom4x.setOnClickListener(v -> img.setZoom(4f));
            zoomRow.addView(zoom4x);
            TextView zoom8x = chip("×8", false);
            zoom8x.setOnClickListener(v -> img.setZoom(8f));
            zoomRow.addView(zoom8x);
            TextView zoomFit = chip("适应", false);
            zoomFit.setOnClickListener(v -> img.resetZoom());
            zoomRow.addView(zoomFit);
            zoomLabel.setPadding(dp(4), 0, 0, 0);
            zoomRow.addView(zoomLabel);
            android.widget.HorizontalScrollView zoomScroll = new android.widget.HorizontalScrollView(this);
            zoomScroll.setHorizontalScrollBarEnabled(false);
            zoomScroll.addView(zoomRow);
            body.addView(zoomScroll, new LinearLayout.LayoutParams(-1, -2));
            img.zoomListener = () -> zoomLabel.setText(img.zoomPercent() + "%");

            TextView hint = tv("双指缩放 · 拖动平移 · 双击切换缩放；最高 1200%，超过 200% 自动切清晰像素；多显示器可在上方切换单屏", 12.5f, MUTED);
            hint.setPadding(0, 0, 0, dp(6));
            body.addView(hint);

            // 虚拟鼠标：坐标从截图坐标换算到虚拟屏物理像素
            final java.util.function.BiFunction<Float, Float, int[]> toScreen = (bx, by) -> {
                if (img.bitmap == null) { return null; }
                int bw = img.bitmap.getWidth();
                int bh = img.bitmap.getHeight();
                if (bw <= 0 || bh <= 0) { return null; }
                float nx = bx / bw;
                float ny = by / bh;
                if (nx < 0f || ny < 0f || nx > 1f || ny > 1f) { return null; }
                int[] r = screenRect(screenMonitor);
                return new int[]{ r[0] + Math.round(nx * r[2]), r[1] + Math.round(ny * r[3]) };
            };
            img.mouseCallback = new ZoomImageView.MouseCallback() {
                @Override
                public void onMove(float bx, float by) {
                    int[] p = toScreen.apply(bx, by);
                    if (p == null) { return; }
                    long now = System.currentTimeMillis();
                    if (now - lastMouseMoveAt < 80) { return; }
                    lastMouseMoveAt = now;
                    postMouse("{\"action\":\"move\",\"x\":" + p[0] + ",\"y\":" + p[1] + "}");
                }

                @Override
                public void onClick(float bx, float by, int count) {
                    int[] p = toScreen.apply(bx, by);
                    if (p == null) { return; }
                    postMouse("{\"action\":\"click\",\"x\":" + p[0] + ",\"y\":" + p[1]
                            + ",\"button\":\"left\",\"count\":" + count + "}");
                }
            };

            final android.widget.HorizontalScrollView mouseScroll = new android.widget.HorizontalScrollView(this);
            mouseScroll.setHorizontalScrollBarEnabled(false);
            LinearLayout mouseRow = new LinearLayout(this);
            mouseRow.setOrientation(LinearLayout.HORIZONTAL);
            mouseRow.setGravity(Gravity.CENTER_VERTICAL);
            final TextView mouseToggle = chip("鼠标 关", false);
            mouseToggle.setOnClickListener(v -> {
                img.mouseMode = !img.mouseMode;
                mouseToggle.setText(img.mouseMode ? "鼠标 开" : "鼠标 关");
                mouseToggle.setTextColor(img.mouseMode ? BLUE : INK);
                mouseToggle.setBackground(round(img.mouseMode ? BUBBLE : SOFT, 999));
                toastMsg(img.mouseMode ? "鼠标模式：拖动移动光标，点一下左键" : "鼠标模式已关闭");
            });
            mouseRow.addView(mouseToggle);
            String[][] mouseBtns = {
                    { "左键", "{\"action\":\"click\",\"button\":\"left\"}" },
                    { "右键", "{\"action\":\"click\",\"button\":\"right\"}" },
                    { "双击", "{\"action\":\"click\",\"button\":\"left\",\"count\":2}" },
                    { "滚轮↑", "{\"action\":\"scroll\",\"dy\":120}" },
                    { "滚轮↓", "{\"action\":\"scroll\",\"dy\":-120}" },
            };
            for (String[] mb : mouseBtns) {
                final String mj = mb[1];
                TextView b = chip(mb[0], false);
                b.setOnClickListener(v -> postMouse(mj));
                mouseRow.addView(b);
            }
            mouseScroll.addView(mouseRow);
            body.addView(mouseScroll);

            // 虚拟键盘：文字输入 + 常用按键
            LinearLayout kbdRow = new LinearLayout(this);
            kbdRow.setOrientation(LinearLayout.HORIZONTAL);
            kbdRow.setGravity(Gravity.CENTER_VERTICAL);
            kbdRow.setPadding(0, 0, 0, dp(6));
            final EditText kbdInput = new EditText(this);
            kbdInput.setHint("输入文字发送到电脑…");
            kbdInput.setTextSize(13.5f * fontScale);
            kbdInput.setTextColor(INK);
            kbdInput.setHintTextColor(Color.parseColor("#B4B8C0"));
            kbdInput.setSingleLine(true);
            kbdInput.setImeOptions(android.view.inputmethod.EditorInfo.IME_ACTION_SEND);
            kbdInput.setBackground(roundStroke(CARD, 12, LINE));
            kbdInput.setPadding(dp(12), dp(9), dp(12), dp(9));
            kbdRow.addView(kbdInput, new LinearLayout.LayoutParams(0, -2, 1f));
            TextView kbdSend = tv("发送", 13, Color.WHITE);
            kbdSend.setGravity(Gravity.CENTER);
            kbdSend.setBackground(round(BLUE, 12));
            kbdSend.setPadding(dp(14), dp(10), dp(14), dp(10));
            LinearLayout.LayoutParams kslp = new LinearLayout.LayoutParams(-2, -2);
            kslp.leftMargin = dp(8);
            final Runnable sendKbd = () -> {
                String text = kbdInput.getText().toString();
                if (text.length() == 0) { return; }
                kbdInput.setText("");
                postKeyboard("{\"action\":\"type\",\"text\":\"" + jsonEsc(text) + "\"}");
            };
            kbdSend.setOnClickListener(v -> sendKbd.run());
            kbdInput.setOnEditorActionListener((v, actionId, event) -> { sendKbd.run(); return true; });
            kbdRow.addView(kbdSend, kslp);
            body.addView(kbdRow);

            final android.widget.HorizontalScrollView keyScroll = new android.widget.HorizontalScrollView(this);
            keyScroll.setHorizontalScrollBarEnabled(false);
            LinearLayout keyRow = new LinearLayout(this);
            keyRow.setOrientation(LinearLayout.HORIZONTAL);
            keyRow.setGravity(Gravity.CENTER_VERTICAL);
            String[][] keys = {
                    { "Enter", "enter" }, { "退格", "backspace" }, { "Tab", "tab" }, { "Esc", "esc" },
                    { "↑", "up" }, { "↓", "down" }, { "←", "left" }, { "→", "right" },
                    { "Ctrl+C", "ctrl+c" }, { "Ctrl+V", "ctrl+v" }, { "Ctrl+A", "ctrl+a" }, { "Ctrl+Z", "ctrl+z" },
            };
            for (String[] k : keys) {
                final String kk = k[1];
                TextView b = chip(k[0], false);
                b.setOnClickListener(v -> postKeyboard("{\"action\":\"key\",\"key\":\"" + kk + "\"}"));
                keyRow.addView(b);
            }
            keyScroll.addView(keyRow);
            body.addView(keyScroll);

            FrameLayout imgBox = new FrameLayout(this);
            imgBox.setBackgroundColor(Color.parseColor("#101114"));
            imgBox.setClipChildren(true);
            imgBox.addView(img, new FrameLayout.LayoutParams(-1, -1));
            body.addView(imgBox, new LinearLayout.LayoutParams(-1, 0, 1f));

            new Thread(() -> {
                final String res = httpGet("/api/screens");
                if (res == null) { return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    org.json.JSONArray arr = o.optJSONArray("screens");
                    if (arr == null) { return; }
                    final java.util.List<String[]> screens = new java.util.ArrayList<>();
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject s = arr.getJSONObject(i);
                        int idx = s.optInt("index", i);
                        String label = "屏" + (idx + 1) + " " + s.optInt("width") + "×" + s.optInt("height");
                        screens.add(new String[]{ String.valueOf(idx), label });
                    }
                    ui.post(() -> {
                        screenGeom.clear();
                        for (int i = 0; i < arr.length(); i++) {
                            try {
                                org.json.JSONObject s = arr.getJSONObject(i);
                                int idx = s.optInt("index", i);
                                screenGeom.put(idx, new int[]{ s.optInt("x", 0), s.optInt("y", 0),
                                        s.optInt("width", 1920), s.optInt("height", 1080) });
                            } catch (Exception e) { }
                        }
                        for (String[] sc : screens) {
                            final int idx = Integer.parseInt(sc[0]);
                            TextView c = tv(sc[1], 13, INK);
                            c.setBackground(round(SOFT, 999));
                            c.setPadding(dp(12), dp(8), dp(12), dp(8));
                            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
                            lp.rightMargin = dp(8);
                            c.setOnClickListener(v -> {
                                screenMonitor = idx;
                                img.resetZoom();
                                refreshChipStyles.run();
                            });
                            chipsRow.addView(c, lp);
                            monitorChips.add(c);
                            monitorIds.add(idx);
                        }
                        refreshChipStyles.run();
                    });
                } catch (Exception e) { }
            }).start();
            startScreen(img);
        } else if (name.equals("电脑文件")) {
            LinearLayout card = new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setBackground(round(SOFT, 16));
            card.setPadding(dp(14), dp(14), dp(14), dp(14));
            card.addView(tv("浏览器里会列出电脑目录", 14, INK));
            card.addView(tv("可以点开文件下载到手机，也可以把手机文件传上去（等待 bridge 连接）", 12.5f, MUTED));
            body.addView(card);
        } else {
            body.addView(tv(name + "：等待 bridge 连接后可用", 13, MUTED));
        }

        content.addView(body, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    android.content.SharedPreferences prefs() {
        return getSharedPreferences("dsh", MODE_PRIVATE);
    }

    void loadPrefs() {
        serverBase = prefs().getString("base", serverBase);
        serverToken = prefs().getString("token", serverToken);
        fontScale = prefs().getFloat("fontScale", 1f);
        if (fontScale < 0.7f || fontScale > 1.6f) { fontScale = 1f; }
        showMemes = prefs().getBoolean("showMemes", true);
        thinkMode = prefs().getInt("thinkMode", 1);
        if (thinkMode < 0 || thinkMode > 3) { thinkMode = 1; }
        themeDark = prefs().getBoolean("themeDark", false);
        launcherIcon = prefs().getString("launcherIcon", "default");
        steerWhenBusy = prefs().getBoolean("steerWhenBusy", true);
        showArchived = prefs().getBoolean("showArchived", false);
        collapsedGroups.clear();
        String cg = prefs().getString("collapsedGroups", "");
        if (cg.length() > 0) {
            for (String c : cg.split("\n")) {
                if (c.length() > 0) { collapsedGroups.add(c); }
            }
        }
        fileRules.clear();
        try {
            org.json.JSONObject fr = new org.json.JSONObject(prefs().getString("fileRules", "{}"));
            java.util.Iterator<String> fit = fr.keys();
            while (fit.hasNext()) {
                String fk = fit.next();
                fileRules.put(fk, fr.optString(fk));
            }
        } catch (Exception e) { }
        userName = prefs().getString("userName", "於洪列");
        applyThemeColors();
        lastProvider = prefs().getString("lastProvider", "");
        lastModel = prefs().getString("lastModel", "");
        lastEffort = prefs().getString("lastEffort", "");
        BLUE = prefs().getInt("accent", Color.parseColor("#4D6BFE"));
        connMode = prefs().getString("connMode", "auto");
        serverBaseType = prefs().getString("baseType", "lan");
        remoteUrl = prefs().getString("remoteUrl", "");
        btUrl = prefs().getString("btUrl", "");
        wolMac = prefs().getString("wolMac", "");
        endpointsCache = prefs().getString("endpointsCache", "[]");
    }

    void savePrefs() {
        prefs().edit().putString("base", serverBase).putString("token", serverToken)
                .putString("connMode", connMode).putString("baseType", serverBaseType)
                .putString("remoteUrl", remoteUrl).putString("btUrl", btUrl)
                .putString("wolMac", wolMac)
                .putString("endpointsCache", endpointsCache)
                .putBoolean("themeDark", themeDark).putBoolean("steerWhenBusy", steerWhenBusy)
                .putBoolean("showArchived", showArchived)
                .putString("userName", userName).commit();
    }

    void applyThemeColors() {
        if (themeDark) {
            BG = Color.parseColor("#101215");
            CARD = Color.parseColor("#1A1D22");
            INK = Color.parseColor("#E8EAED");
            MUTED = Color.parseColor("#9AA0AB");
            LINE = Color.parseColor("#2A2F37");
            SOFT = Color.parseColor("#23272F");
            BUBBLE = Color.parseColor("#2B3352");
            PAGE = Color.parseColor("#0D0F12");
        } else {
            BG = Color.parseColor("#FFFFFF");
            CARD = Color.parseColor("#FFFFFF");
            INK = Color.parseColor("#1A1A1A");
            MUTED = Color.parseColor("#8A8F99");
            LINE = Color.parseColor("#ECEEF2");
            SOFT = Color.parseColor("#F2F4F8");
            BUBBLE = Color.parseColor("#E8EDFF");
            PAGE = Color.parseColor("#F5F6F8");
        }
    }

    void applyThemeWindow() {
        try {
            getWindow().setStatusBarColor(BG);
            getWindow().setNavigationBarColor(BG);
            View dv = getWindow().getDecorView();
            int flags = dv.getSystemUiVisibility();
            if (themeDark) { flags &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR; }
            else { flags |= View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR; }
            if (android.os.Build.VERSION.SDK_INT >= 26) {
                if (themeDark) { flags &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR; }
                else { flags |= View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR; }
            }
            dv.setSystemUiVisibility(flags);
        } catch (Exception e) { }
    }

    void setThemeDark(boolean dark) {
        themeDark = dark;
        prefs().edit().putBoolean("themeDark", dark).apply();
        applyThemeColors();
        applyThemeWindow();
        if (root != null) { root.setBackgroundColor(BG); }
        if (content != null) { content.setBackgroundColor(BG); }
        refreshDrawer();
        if ("personalize".equals(screen)) { openPersonalize(); }
        else { openSettings(); }
    }

    java.io.File avatarFile() {
        return new java.io.File(getFilesDir(), "avatar.png");
    }

    boolean hasAvatar() {
        return avatarFile().isFile();
    }

    Bitmap loadAvatarBitmap() {
        if (!hasAvatar()) { return null; }
        return BitmapFactory.decodeFile(avatarFile().getAbsolutePath());
    }

    void refreshDrawer() {
        if (drawer == null) { return; }
        android.view.ViewGroup parent = (android.view.ViewGroup) drawer.getParent();
        if (parent == null) { return; }
        int idx = parent.indexOfChild(drawer);
        android.view.ViewGroup.LayoutParams lp = drawer.getLayoutParams();
        boolean wasOpen = drawer.getVisibility() == View.VISIBLE;
        parent.removeView(drawer);
        LinearLayout nd = buildDrawer();
        nd.setVisibility(wasOpen ? View.VISIBLE : View.GONE);
        parent.addView(nd, idx, lp);
        drawer = nd;
    }

    void refreshStylePage() {
        if ("personalize".equals(screen)) { openPersonalize(); }
        else if ("settings".equals(screen)) { openSettings(); }
    }

    String normBase(String s) {
        if (s == null) { return ""; }
        String t = s.trim();
        if (t.length() == 0) { return ""; }
        if (!t.startsWith("http://") && !t.startsWith("https://")) {
            if (t.contains("trycloudflare.com") || !t.contains(":")) { t = "https://" + t; }
            else { t = "http://" + t; }
        }
        while (t.endsWith("/")) { t = t.substring(0, t.length() - 1); }
        return t;
    }

    boolean probeBase(String base) {
        if (base == null || base.length() == 0) { return false; }
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(base + "/api/ping").openConnection();
            c.setRequestProperty("X-Bridge-Token", serverToken);
            c.setConnectTimeout(2500);
            c.setReadTimeout(2500);
            if (c.getResponseCode() != 200) { return false; }
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[1024];
            int n;
            while ((n = in.read(buf)) > 0) {
                bo.write(buf, 0, n);
                if (bo.size() > 4096) { break; }
            }
            in.close();
            String s = bo.toString("utf-8");
            return s.contains("\"ok\":true") || s.contains("\"ok\": true");
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) { c.disconnect(); }
        }
    }

    java.util.List<String[]> collectCandidates() {
        java.util.List<String[]> all = new java.util.ArrayList<>();
        String cur = normBase(serverBase);
        if (cur.length() > 0) {
            all.add(new String[]{ cur, serverBaseType == null || serverBaseType.length() == 0 ? "lan" : serverBaseType });
        }
        String rem = normBase(remoteUrl);
        if (rem.length() > 0) { all.add(new String[]{ rem, "remote" }); }
        String bt = normBase(btUrl);
        if (bt.length() > 0) { all.add(new String[]{ bt, "bt" }); }
        try {
            org.json.JSONArray arr = new org.json.JSONArray(endpointsCache);
            for (int i = 0; i < arr.length(); i++) {
                org.json.JSONObject e = arr.getJSONObject(i);
                String u = normBase(e.optString("url"));
                String t = e.optString("type", "lan");
                if (u.length() > 0) { all.add(new String[]{ u, t }); }
            }
        } catch (Exception e) { }
        java.util.LinkedHashMap<String, String> uniq = new java.util.LinkedHashMap<>();
        for (String[] c : all) {
            if (!uniq.containsKey(c[0])) { uniq.put(c[0], c[1]); }
        }
        java.util.List<String[]> out = new java.util.ArrayList<>();
        for (java.util.Map.Entry<String, String> e : uniq.entrySet()) {
            String type = e.getValue();
            boolean use;
            if ("auto".equals(connMode)) { use = true; }
            else if ("lan".equals(connMode)) { use = "lan".equals(type); }
            else if ("bt".equals(connMode)) { use = "bt".equals(type); }
            else if ("remote".equals(connMode)) { use = "remote".equals(type) || "warp".equals(type); }
            else { use = true; }
            if (use) { out.add(new String[]{ e.getKey(), type }); }
        }
        return out;
    }

    volatile long lastResolveFailAt = 0;

    String resolveEndpoint(String skipBase) {
        synchronized (connLock) {
            long now = System.currentTimeMillis();
            if (now - lastResolveFailAt < 3000) { return null; }
            String skip = normBase(skipBase);
            java.util.List<String[]> cands = collectCandidates();
            // 优先试当前地址之外的其他候选；当前地址已在调用方失败过则跳过
            for (String[] c : cands) {
                if (c[0].equals(skip)) { continue; }
                if (probeBase(c[0])) {
                    lastResolveFailAt = 0;
                    if (!c[0].equals(normBase(serverBase)) || !c[1].equals(serverBaseType)) {
                        serverBase = c[0];
                        serverBaseType = c[1];
                        savePrefs();
                    }
                    final String chosen = c[0];
                    new Thread(() -> refreshEndpointsAt(chosen)).start();
                    return chosen;
                }
            }
            lastResolveFailAt = now;
            return null;
        }
    }

    void refreshEndpointsAt(String base) {
        byte[] data = httpGetBytesAt(base, "/api/endpoints");
        if (data == null) { return; }
        try {
            String res = new String(data, "utf-8");
            org.json.JSONObject o = new org.json.JSONObject(res);
            if (!o.optBoolean("ok")) { return; }
            org.json.JSONArray arr = o.optJSONArray("endpoints");
            if (arr != null) {
                endpointsCache = arr.toString();
                if (wolMac == null || wolMac.trim().length() == 0) {
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject ep = arr.optJSONObject(i);
                        if (ep == null) { continue; }
                        String mac = ep.optString("mac", "");
                        if (mac.length() > 0 && "lan".equals(ep.optString("type", ""))) {
                            wolMac = mac;
                            break;
                        }
                    }
                }
                prefs().edit().putString("endpointsCache", endpointsCache)
                        .putString("wolMac", wolMac).apply();
            }
        } catch (Exception e) { }
    }

    boolean connMonitorStarted = false;

    void startConnMonitor() {
        if (connMonitorStarted) { return; }
        connMonitorStarted = true;
        Thread t = new Thread(() -> {
            long waitSince = 0;
            while (true) {
                boolean ok = pingOnce();
                long now = System.currentTimeMillis();
                String st;
                if (ok) {
                    waitSince = 0;
                    st = "online";
                } else {
                    if (waitSince == 0) { waitSince = now; }
                    st = (now - waitSince >= 10000) ? "offline" : "waiting";
                }
                final String fs = st;
                ui.post(() -> setConnStatus(fs));
                try {
                    long sleep = "online".equals(st) ? 8000 : ("waiting".equals(st) ? 2000 : 8000);
                    Thread.sleep(sleep);
                } catch (InterruptedException e) {
                    return;
                }
            }
        });
        t.setDaemon(true);
        t.start();
    }

    boolean pingOnce() {
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(normBase(serverBase) + "/api/ping").openConnection();
            c.setConnectTimeout(2500);
            c.setReadTimeout(2500);
            c.setRequestProperty("X-Bridge-Token", serverToken);
            if (c.getResponseCode() != 200) { return false; }
            InputStream in = c.getInputStream();
            byte[] buf = new byte[256];
            try { in.read(buf); } catch (Exception e) { }
            in.close();
            return true;
        } catch (Exception e) {
            return false;
        } finally {
            if (c != null) { try { c.disconnect(); } catch (Exception e) { } }
        }
    }

    String connStatusLabel() {
        if ("online".equals(connStatus)) { return "在线"; }
        if ("offline".equals(connStatus)) { return "服务器离线"; }
        return "等待连接…";
    }

    int connStatusColor() {
        if ("online".equals(connStatus)) { return Color.parseColor("#2EA36B"); }
        if ("offline".equals(connStatus)) { return Color.parseColor("#E05252"); }
        return MUTED;
    }

    void setConnStatus(String st) {
        String old = connStatus;
        connStatus = st;
        String label = connStatusLabel();
        int color = connStatusColor();
        if (drawerConnStatus != null) {
            drawerConnStatus.setText("● " + label);
            drawerConnStatus.setTextColor(color);
        }
        if (connSettingsStatus != null) {
            connSettingsStatus.setText("连接状态：" + label);
            connSettingsStatus.setTextColor(color);
        }
        if ("offline".equals(st) && !"offline".equals(old)) {
            toastMsg("服务器离线");
        } else if ("online".equals(st) && "offline".equals(old)) {
            toastMsg("已重新连接");
        }
    }

    void startConnectivity() {
        if (serverToken == null || serverToken.length() == 0) { return; }
        new Thread(() -> {
            String cur = normBase(serverBase);
            if (cur.length() == 0 || !probeBase(cur)) {
                resolveEndpoint(cur);
            } else {
                refreshEndpointsAt(cur);
            }
        }).start();
    }

    void styleModeChips(java.util.List<TextView> chips, String[] ids) {
        for (int i = 0; i < chips.size() && i < ids.length; i++) {
            boolean on = ids[i].equals(connMode);
            TextView c = chips.get(i);
            c.setTextColor(on ? BLUE : INK);
            c.setBackground(round(on ? BUBBLE : SOFT, 999));
        }
    }

    byte[] httpGetBytesAt(String baseUrl, String path) {
        if (baseUrl == null || baseUrl.length() == 0) { return null; }
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(baseUrl + path).openConnection();
            c.setRequestProperty("X-Bridge-Token", serverToken);
            c.setConnectTimeout(6000);
            c.setReadTimeout(20000);
            if (c.getResponseCode() != 200) {
                c.disconnect();
                return null;
            }
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) { bo.write(buf, 0, n); }
            in.close();
            c.disconnect();
            return bo.toByteArray();
        } catch (Exception e) {
            return null;
        }
    }

    byte[] httpGetBytesAtLimited(String baseUrl, String path, int maxBytes) {
        if (baseUrl == null || baseUrl.length() == 0) { return null; }
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(baseUrl + path).openConnection();
            c.setRequestProperty("X-Bridge-Token", serverToken);
            c.setConnectTimeout(6000);
            c.setReadTimeout(30000);
            if (c.getResponseCode() != 200) { c.disconnect(); return null; }
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[16384];
            int n;
            while ((n = in.read(buf)) > 0) {
                bo.write(buf, 0, n);
                if (bo.size() > maxBytes) { in.close(); c.disconnect(); return null; }
            }
            in.close();
            c.disconnect();
            return bo.toByteArray();
        } catch (Exception e) {
            return null;
        }
    }

    byte[] httpGetBytesLimited(String path, int maxBytes) {
        String base = normBase(serverBase);
        byte[] data = httpGetBytesAtLimited(base, path, maxBytes);
        if (data != null) { return data; }
        String next = resolveEndpoint(base);
        if (next == null) { return null; }
        return httpGetBytesAtLimited(next, path, maxBytes);
    }

    byte[] httpGetBytes(String path) {
        String base = normBase(serverBase);
        byte[] data = httpGetBytesAt(base, path);
        if (data != null) { return data; }
        String next = resolveEndpoint(base);
        if (next == null) { return null; }
        return httpGetBytesAt(next, path);
    }

    String httpGet(String path) {
        byte[] b = httpGetBytes(path);
        if (b == null) { return null; }
        try { return new String(b, "utf-8"); } catch (Exception e) { return null; }
    }

    String httpPostAt(String baseUrl, String path, String json) {
        return httpPostAtTimeout(baseUrl, path, json, 30000);
    }

    String httpPostAtTimeout(String baseUrl, String path, String json, int readMs) {
        if (baseUrl == null || baseUrl.length() == 0) { return null; }
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(baseUrl + path).openConnection();
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            c.setRequestProperty("X-Bridge-Token", serverToken);
            c.setConnectTimeout(6000);
            c.setReadTimeout(readMs);
            OutputStream os = c.getOutputStream();
            os.write(json.getBytes("utf-8"));
            os.close();
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) { bo.write(buf, 0, n); }
            in.close();
            c.disconnect();
            return bo.toString("utf-8");
        } catch (Exception e) {
            return null;
        }
    }

    String httpPostTimeout(String path, String json, int readMs) {
        String base = normBase(serverBase);
        String res = httpPostAtTimeout(base, path, json, readMs);
        if (res != null) { return res; }
        String next = resolveEndpoint(base);
        if (next == null) { return "{\"ok\":false,\"error\":\"connect_failed\"}"; }
        String res2 = httpPostAtTimeout(next, path, json, readMs);
        return res2 != null ? res2 : "{\"ok\":false,\"error\":\"connect_failed\"}";
    }

    String httpPostBytesAtTimeout(String baseUrl, String path, byte[] body, int readMs) {
        if (baseUrl == null || baseUrl.length() == 0) { return null; }
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(baseUrl + path).openConnection();
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/octet-stream");
            c.setRequestProperty("X-Bridge-Token", serverToken);
            c.setConnectTimeout(6000);
            c.setReadTimeout(readMs);
            c.setFixedLengthStreamingMode(body.length);
            OutputStream os = c.getOutputStream();
            os.write(body);
            os.close();
            InputStream in = c.getInputStream();
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) { bo.write(buf, 0, n); }
            in.close();
            c.disconnect();
            return bo.toString("utf-8");
        } catch (Exception e) {
            return null;
        }
    }

    String httpPostBytesTimeout(String path, byte[] body, int readMs) {
        String base = normBase(serverBase);
        String res = httpPostBytesAtTimeout(base, path, body, readMs);
        if (res != null) { return res; }
        String next = resolveEndpoint(base);
        if (next == null) { return "{\"ok\":false,\"error\":\"connect_failed\"}"; }
        String res2 = httpPostBytesAtTimeout(next, path, body, readMs);
        return res2 != null ? res2 : "{\"ok\":false,\"error\":\"connect_failed\"}";
    }

    String httpPost(String path, String json) {
        return httpPostTimeout(path, json, 30000);
    }

    void bridgeExec(final TextView out, final String cmd) {
        new Thread(() -> {
            String json = "{\"cmd\":\"" + cmd.replace("\\", "\\\\").replace("\"", "\\\"") + "\"}";
            String res = httpPost("/api/exec", json);
            String show;
            try {
                org.json.JSONObject o = new org.json.JSONObject(res);
                if (o.optBoolean("ok")) {
                    show = "$ " + cmd + "\n" + o.optString("stdout") + o.optString("stderr")
                            + "\n退出码 " + o.optInt("code") + " · " + o.optInt("ms") + " ms";
                } else {
                    show = "失败：" + o.optString("error");
                }
            } catch (Exception e) {
                show = "无法解析返回：" + res;
            }
            final String text = show;
            ui.post(() -> out.setText(text));
        }).start();
    }

    class ZoomImageView extends View {
        volatile float zoom = 1f;
        float panX = 0f, panY = 0f;
        float panBase = 1f;
        Bitmap bitmap;
        boolean mouseMode = false;
        float mouseDownX = 0f, mouseDownY = 0f;
        boolean mouseMoved = false;
        final android.graphics.Paint paint = new android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG);
        Runnable zoomListener = null;
        final android.view.ScaleGestureDetector scaleDetector;
        final android.view.GestureDetector gestureDetector;

        interface MouseCallback {
            void onMove(float bx, float by);
            void onClick(float bx, float by, int count);
        }
        MouseCallback mouseCallback;

        /** 把 View 上的触摸点换算成截图像素坐标（考虑 FIT_CENTER、缩放、平移、整数像素对齐）。 */
        float[] viewToBitmap(float vx, float vy) {
            if (bitmap == null || bitmap.isRecycled() || getWidth() <= 0 || getHeight() <= 0) { return null; }
            float base = Math.min(getWidth() / (float) bitmap.getWidth(), getHeight() / (float) bitmap.getHeight());
            float factor = snapFactor();
            float scale = base * zoom * factor;
            if (scale <= 0f) { return null; }
            float bx = (vx - getWidth() / 2f - panX) / scale + bitmap.getWidth() / 2f;
            float by = (vy - getHeight() / 2f - panY) / scale + bitmap.getHeight() / 2f;
            return new float[]{ bx, by };
        }

        ZoomImageView(android.content.Context c) {
            super(c);
            setWillNotDraw(false);
            setClickable(true);
            paint.setFilterBitmap(true);
            scaleDetector = new android.view.ScaleGestureDetector(c,
                    new android.view.ScaleGestureDetector.SimpleOnScaleGestureListener() {
                @Override public boolean onScale(android.view.ScaleGestureDetector detector) {
                    float z = zoom * detector.getScaleFactor();
                    zoom = Math.max(1f, Math.min(12f, z));
                    clampPan();
                    applyZoom();
                    return true;
                }
            });
            gestureDetector = new android.view.GestureDetector(c,
                    new android.view.GestureDetector.SimpleOnGestureListener() {
                @Override public boolean onScroll(android.view.MotionEvent e1, android.view.MotionEvent e2,
                                                  float dx, float dy) {
                    if (zoom > 1.01f) {
                        // 放大越多拖得越快，但别过头；看“全部”多屏时按屏幕数量略微加速
                        float f = (float) Math.sqrt(zoom) * (0.8f + 0.2f * Math.max(1f, panBase));
                        panX -= dx * f;
                        panY -= dy * f;
                        clampPan();
                        applyZoom();
                        return true;
                    }
                    return false;
                }

                @Override public boolean onDoubleTap(android.view.MotionEvent e) {
                    if (zoom > 1.01f) { zoom = 1f; panX = 0f; panY = 0f; }
                    else { zoom = 2.5f; panX = 0f; panY = 0f; }
                    applyZoom();
                    return true;
                }
            });
        }

        void setImageBitmap(Bitmap bm) {
            bitmap = bm;
            clampPan();
            invalidate();
        }

        float snapFactor() {
            if (bitmap == null || getWidth() <= 0 || getHeight() <= 0) { return 1f; }
            float base = Math.min(getWidth() / (float) bitmap.getWidth(), getHeight() / (float) bitmap.getHeight());
            float eff = base * zoom;
            if (eff >= 1.5f) {
                float snapped = Math.max(2f, Math.round(eff));
                return snapped / eff;
            }
            return 1f;
        }

        @Override protected void onDraw(android.graphics.Canvas canvas) {
            if (bitmap == null || bitmap.isRecycled() || getWidth() <= 0 || getHeight() <= 0) { return; }
            float base = Math.min(getWidth() / (float) bitmap.getWidth(), getHeight() / (float) bitmap.getHeight());
            float eff = base * zoom;
            float factor = 1f;
            if (eff >= 1.5f) {
                // 放大后把显示比例对齐到整数倍像素（函数取整），并关闭双线性插值，文字像素块清晰不发虚
                factor = snapFactor();
                paint.setFilterBitmap(false);
            } else {
                paint.setFilterBitmap(true);
            }
            canvas.save();
            canvas.translate(getWidth() / 2f + panX, getHeight() / 2f + panY);
            canvas.scale(zoom * factor, zoom * factor);
            canvas.scale(base, base);
            canvas.drawBitmap(bitmap, -bitmap.getWidth() / 2f, -bitmap.getHeight() / 2f, paint);
            canvas.restore();
        }

        void clampPan() {
            if (bitmap == null || getWidth() <= 0 || getHeight() <= 0) {
                panX = 0f;
                panY = 0f;
                return;
            }
            float base = Math.min(getWidth() / (float) bitmap.getWidth(), getHeight() / (float) bitmap.getHeight());
            float factor = snapFactor();
            float maxX = Math.max(0f, (bitmap.getWidth() * base * zoom * factor - getWidth()) / 2f);
            float maxY = Math.max(0f, (bitmap.getHeight() * base * zoom * factor - getHeight()) / 2f);
            if (panX > maxX) { panX = maxX; }
            if (panX < -maxX) { panX = -maxX; }
            if (panY > maxY) { panY = maxY; }
            if (panY < -maxY) { panY = -maxY; }
        }

        void applyZoom() {
            clampPan();
            invalidate();
            if (zoomListener != null) { zoomListener.run(); }
        }

        int zoomPercent() {
            return Math.round(zoom * 100f);
        }

        void zoomBy(float delta) {
            zoom = Math.max(1f, Math.min(12f, zoom + delta));
            clampPan();
            applyZoom();
        }

        void setZoom(float z) {
            zoom = Math.max(1f, Math.min(12f, z));
            clampPan();
            applyZoom();
        }

        void resetZoom() {
            zoom = 1f;
            panX = 0f;
            panY = 0f;
            applyZoom();
        }

        @Override public boolean onTouchEvent(android.view.MotionEvent ev) {
            if (mouseMode && ev.getPointerCount() == 1) {
                int action = ev.getActionMasked();
                if (action == android.view.MotionEvent.ACTION_DOWN) {
                    mouseDownX = ev.getX();
                    mouseDownY = ev.getY();
                    mouseMoved = false;
                    return true;
                }
                if (action == android.view.MotionEvent.ACTION_MOVE) {
                    float dx = ev.getX() - mouseDownX;
                    float dy = ev.getY() - mouseDownY;
                    if (Math.abs(dx) > dp(4) || Math.abs(dy) > dp(4)) { mouseMoved = true; }
                    if (mouseMoved && mouseCallback != null) {
                        float[] b = viewToBitmap(ev.getX(), ev.getY());
                        if (b != null) { mouseCallback.onMove(b[0], b[1]); }
                    }
                    return true;
                }
                if (action == android.view.MotionEvent.ACTION_UP) {
                    if (!mouseMoved && mouseCallback != null) {
                        float[] b = viewToBitmap(ev.getX(), ev.getY());
                        if (b != null) { mouseCallback.onClick(b[0], b[1], 1); }
                    }
                    return true;
                }
                if (action == android.view.MotionEvent.ACTION_CANCEL) { return true; }
            }
            scaleDetector.onTouchEvent(ev);
            if (!scaleDetector.isInProgress()) {
                gestureDetector.onTouchEvent(ev);
            }
            return true;
        }
    }

    void startScreen(final ZoomImageView img) {
        final int gen = ++screenGen;
        screenOn = true;
        new Thread(() -> {
            while (screenOn && gen == screenGen) {
                int mon = screenMonitor;
                int maxw = mon < 0 ? 7680 : 3840;
                // 单屏放大超过 200% 时用无损 PNG，避免 JPEG 压缩痕迹糊字；平时用 JPEG 省流量/解码
                boolean png = mon >= 0 && img.zoom > 2.05f;
                byte[] data = httpGetBytes("/api/screen." + (png ? "png" : "jpg")
                        + "?monitor=" + mon + "&w=" + maxw);
                if (data != null) {
                    final Bitmap bmp = BitmapFactory.decodeByteArray(data, 0, data.length);
                    if (bmp != null) {
                        ui.post(() -> { if (screenOn && gen == screenGen) { img.setImageBitmap(bmp); } });
                    }
                }
                try {
                    Thread.sleep(900);
                } catch (InterruptedException e) {
                    return;
                }
            }
        }).start();
    }

    void openConnection() {
        if (!"connection".equals(screen)) { pushNav(); }
        screen = "connection";
        hideKeyboard();
        screenOn = false;
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("连接设置", true));

        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(16), dp(10), dp(16), dp(16));

        final TextView addrStatus = tv("当前使用：" + serverBase + "  [" + serverBaseType + "]", 12.5f, MUTED);
        body.addView(addrStatus);
        connSettingsStatus = tv("连接状态：" + connStatusLabel(), 12.5f, MUTED);
        connSettingsStatus.setTextColor(connStatusColor());
        connSettingsStatus.setPadding(0, dp(4), 0, 0);
        body.addView(connSettingsStatus);

        TextView scanQr = tv("扫码连接（拍电脑屏幕上的二维码）", 14, Color.WHITE);
        scanQr.setGravity(Gravity.CENTER);
        scanQr.setBackground(round(BLUE, 14));
        scanQr.setPadding(0, dp(12), 0, dp(12));
        scanQr.setOnClickListener(v -> scanQrForPairing());
        LinearLayout.LayoutParams qlp = new LinearLayout.LayoutParams(-1, -2);
        qlp.topMargin = dp(12);
        body.addView(scanQr, qlp);

        TextView nfcPair = tv("NFC 一贴连接（读标签 / 写入标签）", 14, BLUE);
        nfcPair.setGravity(Gravity.CENTER);
        nfcPair.setPadding(0, dp(10), 0, dp(10));
        nfcPair.setOnClickListener(v -> showNfcMenu());
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(-1, -2);
        nlp.topMargin = dp(8);
        body.addView(nfcPair, nlp);

        body.addView(tv("连接方式", 13, MUTED));
        LinearLayout modeRow = new LinearLayout(this);
        modeRow.setOrientation(LinearLayout.HORIZONTAL);
        modeRow.setPadding(0, dp(6), 0, dp(10));
        final String[] modeIds = { "auto", "lan", "remote", "bt" };
        final String[] modeLabels = { "自动", "局域网", "远连接", "蓝牙" };
        final java.util.List<TextView> modeChips = new java.util.ArrayList<>();
        for (int i = 0; i < modeIds.length; i++) {
            final String mid = modeIds[i];
            TextView mc = tv(modeLabels[i], 12.5f, INK);
            mc.setPadding(dp(10), dp(8), dp(10), dp(8));
            LinearLayout.LayoutParams mlp = new LinearLayout.LayoutParams(-2, -2);
            mlp.rightMargin = dp(6);
            mc.setOnClickListener(v -> {
                connMode = mid;
                savePrefs();
                styleModeChips(modeChips, modeIds);
                new Thread(() -> {
                    final String chosen = resolveEndpoint(null);
                    ui.post(() -> {
                        if (chosen != null) {
                            toastMsg("已切换：" + serverBase);
                            openConnection();
                        } else {
                            toastMsg("当前网络下没有可用地址，请先连上对应网络或填写地址");
                        }
                    });
                }).start();
            });
            modeChips.add(mc);
            modeRow.addView(mc, mlp);
        }
        body.addView(modeRow);
        styleModeChips(modeChips, modeIds);

        body.addView(tv("远连接地址（Cloudflare Tunnel / WARP 地址）", 13, MUTED));
        final EditText remote = new EditText(this);
        remote.setText(remoteUrl);
        remote.setHint("https://xxx.trycloudflare.com 或 http://172.x.x.x:8770");
        remote.setTextSize(14.5f);
        remote.setTextColor(INK);
        remote.setHintTextColor(Color.parseColor("#B4B8C0"));
        remote.setSingleLine(true);
        remote.setBackground(roundStroke(CARD, 14, LINE));
        remote.setPadding(dp(14), dp(12), dp(14), dp(12));
        body.addView(remote, new LinearLayout.LayoutParams(-1, -2));

        body.addView(tv("蓝牙连接地址（PC 蓝牙 PAN IP，可留空自动发现）", 13, MUTED));
        final EditText bt = new EditText(this);
        bt.setText(btUrl);
        bt.setHint("例如 http://192.168.44.2:8770");
        bt.setTextSize(14.5f);
        bt.setTextColor(INK);
        bt.setHintTextColor(Color.parseColor("#B4B8C0"));
        bt.setSingleLine(true);
        bt.setBackground(roundStroke(CARD, 14, LINE));
        bt.setPadding(dp(14), dp(12), dp(14), dp(12));
        body.addView(bt, new LinearLayout.LayoutParams(-1, -2));

        body.addView(tv("当前电脑地址（含端口，可手动覆盖）", 13, MUTED));
        final EditText base = new EditText(this);
        base.setText(serverBase);
        base.setTextSize(15);
        base.setTextColor(INK);
        base.setSingleLine(true);
        base.setBackground(roundStroke(CARD, 14, LINE));
        base.setPadding(dp(14), dp(12), dp(14), dp(12));
        body.addView(base, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout tokenRow = new LinearLayout(this);
        tokenRow.setOrientation(LinearLayout.HORIZONTAL);
        tokenRow.setGravity(Gravity.CENTER_VERTICAL);
        tokenRow.setPadding(0, dp(14), 0, 0);
        TextView tokenLabel = tv("访问令牌（电脑上 bridge-token.txt）", 13, MUTED);
        tokenRow.addView(tokenLabel, new LinearLayout.LayoutParams(0, -2, 1f));
        final TextView tokenToggle = tv("显示", 13, BLUE);
        tokenToggle.setPadding(dp(10), dp(2), dp(2), dp(2));
        tokenRow.addView(tokenToggle);
        body.addView(tokenRow);
        final EditText token = new EditText(this);
        token.setText(serverToken);
        token.setTextSize(15);
        token.setTextColor(INK);
        token.setSingleLine(true);
        token.setTypeface(Typeface.MONOSPACE);
        token.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        token.setBackground(roundStroke(CARD, 14, LINE));
        token.setPadding(dp(14), dp(12), dp(14), dp(12));
        body.addView(token, new LinearLayout.LayoutParams(-1, -2));
        final boolean[] tokenHidden = { true };
        tokenToggle.setOnClickListener(v -> {
            tokenHidden[0] = !tokenHidden[0];
            token.setInputType(tokenHidden[0]
                    ? (InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD)
                    : (InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD));
            token.setTypeface(Typeface.MONOSPACE);
            token.setSelection(token.getText().length());
            tokenToggle.setText(tokenHidden[0] ? "显示" : "隐藏");
        });

        android.text.TextWatcher saver = new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) { }
            public void onTextChanged(CharSequence s, int a, int b, int c) { }
            public void afterTextChanged(android.text.Editable s) {
                serverBase = base.getText().toString().trim();
                serverToken = token.getText().toString().trim();
                remoteUrl = remote.getText().toString().trim();
                btUrl = bt.getText().toString().trim();
                savePrefs();
            }
        };
        base.addTextChangedListener(saver);
        token.addTextChangedListener(saver);
        remote.addTextChangedListener(saver);
        bt.addTextChangedListener(saver);

        TextView rescan = tv("重新选择可用地址", 14, BLUE);
        rescan.setGravity(Gravity.CENTER);
        rescan.setPadding(0, dp(14), 0, dp(6));
        rescan.setOnClickListener(v -> new Thread(() -> {
            final String chosen = resolveEndpoint(null);
            ui.post(() -> {
                if (chosen != null) {
                    base.setText(serverBase);
                    addrStatus.setText("当前使用：" + serverBase + "  [" + serverBaseType + "]");
                    toastMsg("已连接：" + serverBase);
                } else {
                    toastMsg("没有可用地址");
                }
            });
        }).start());
        body.addView(rescan);

        TextView save = tv("保存", 14, Color.WHITE);
        save.setGravity(Gravity.CENTER);
        save.setBackground(round(BLUE, 14));
        save.setPadding(0, dp(12), 0, dp(12));
        save.setOnClickListener(v -> {
            serverBase = base.getText().toString().trim();
            serverToken = token.getText().toString().trim();
            savePrefs();
            hideKeyboard();
            android.widget.Toast.makeText(this, "已保存", android.widget.Toast.LENGTH_SHORT).show();
        });
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
        slp.topMargin = dp(18);
        body.addView(save, slp);

        TextView test = tv("测试连接", 14, BLUE);
        test.setGravity(Gravity.CENTER);
        test.setPadding(0, dp(14), 0, dp(14));
        test.setOnClickListener(v -> testConnection());
        body.addView(test);

        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.addView(body, new ScrollView.LayoutParams(-1, -2));
        content.addView(scroll, new LinearLayout.LayoutParams(-1, -1));
    }

    void openFun() {
        if (!"fun".equals(screen)) { pushNav(); }
        hideKeyboard();
        if (voiceListening) { stopVoiceAll(); }
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screenOn = false;
        shellOn = false;
        screen = "fun";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("娱乐", true));

        ScrollView sv = new ScrollView(this);
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(8), dp(16), dp(24));

        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(round(CARD, 16));
        card.setPadding(dp(14), dp(4), dp(14), dp(4));
        String musicSub = prefs().getString("appMusic", "");
        musicSub = musicSub.length() > 0 ? appLabel(musicSub) : "";
        String shopSub = prefs().getString("appShop", "");
        shopSub = shopSub.length() > 0 ? appLabel(shopSub) : "";
        addFunRow(card, "来点音乐",
                musicSub.length() > 0 ? ("当前：" + musicSub) : "点击选择手机上的应用",
                this::openMusicApp, "更换",
                () -> chooseAndLaunchApp("appMusic", "选择音乐应用", null));
        addFunRow(card, "买点东西",
                shopSub.length() > 0 ? ("当前：" + shopSub) : "点击选择手机上的应用",
                this::openShoppingApp, "更换",
                () -> chooseAndLaunchApp("appShop", "选择购物应用", "https://www.taobao.com"));
        addFunRow(card, "玩点游戏…", "贪吃蛇 / 2048 / 手机游戏 / 自定义", this::showGameChooser, null, null);
        addFunRow(card, "插件管理", "DSH 插件包启停", this::openPlugins, null, null);
        addFunRow(card, "默认应用设置", "点击跳转系统设置", this::openDefaultAppsSettings, null, null);
        addFunRow(card, "自定义快捷方式", "添加 / 管理（不限于游戏）", this::manageCustomGames, null, null);
        page.addView(card);

        // 用户自定义快捷方式直接显示在娱乐页
        org.json.JSONArray customApps = loadCustomGames();
        if (customApps.length() > 0) {
            LinearLayout customCard = new LinearLayout(this);
            customCard.setOrientation(LinearLayout.VERTICAL);
            customCard.setBackground(round(CARD, 16));
            customCard.setPadding(dp(14), dp(4), dp(14), dp(4));
            for (int i = 0; i < customApps.length(); i++) {
                final int cidx = i;
                org.json.JSONObject o = customApps.optJSONObject(i);
                if (o == null) { continue; }
                final String label = o.optString("label", "自定义");
                final String pkg = o.optString("pkg", "");
                addFunRow(customCard, "我要玩" + label, "打开：" + appLabel(pkg),
                        () -> launchApp(pkg), "更换",
                        () -> chooseApp("为「" + label + "」选择应用", null, p -> {
                            org.json.JSONArray cur = loadCustomGames();
                            try {
                                org.json.JSONObject oo = cur.optJSONObject(cidx);
                                if (oo != null) { oo.put("pkg", p); saveCustomGames(cur); toastMsg("已更换应用"); openFun(); }
                            } catch (Exception e) { }
                        }));
            }
            LinearLayout.LayoutParams cclp = new LinearLayout.LayoutParams(-1, -2);
            cclp.topMargin = dp(12);
            page.addView(customCard, cclp);
        }

        TextView tip = tv("全部离线/系统跳转功能，不依赖电脑", 12, MUTED);
        tip.setPadding(dp(6), dp(14), 0, 0);
        page.addView(tip);

        sv.addView(page);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    void addFunRow(LinearLayout card, String title, String sub, Runnable action,
                   String rightLabel, Runnable rightAction) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(2), dp(15), dp(2), dp(15));
        LinearLayout texts = new LinearLayout(this);
        texts.setOrientation(LinearLayout.VERTICAL);
        texts.addView(tv(title, 15.5f, INK));
        if (sub != null && sub.length() > 0) {
            texts.addView(tv(sub, 12, MUTED));
        }
        row.addView(texts, new LinearLayout.LayoutParams(0, -2, 1f));
        if (rightLabel != null && rightAction != null) {
            TextView change = tv(rightLabel, 12.5f, BLUE);
            change.setBackground(round(SOFT, 999));
            change.setPadding(dp(10), dp(5), dp(10), dp(5));
            change.setOnClickListener(v -> rightAction.run());
            row.addView(change);
            row.setOnLongClickListener(v -> { rightAction.run(); return true; });
        } else {
            TextView arrow = tv("›", 18, MUTED);
            arrow.setPadding(dp(8), 0, 0, dp(2));
            row.addView(arrow);
        }
        row.setOnClickListener(v -> action.run());
        card.addView(row);
    }

    void launchApp(String pkg) {
        try {
            android.content.Intent li = getPackageManager().getLaunchIntentForPackage(pkg);
            if (li == null) { toastMsg("应用不可用"); return; }
            startActivity(li);
        } catch (Exception e) {
            toastMsg("打不开该应用");
        }
    }

    void chooseApp(final String title, final String browserUrl, final java.util.function.Consumer<String> onPicked) {
        final android.content.pm.PackageManager pm = getPackageManager();
        android.content.Intent main = new android.content.Intent(android.content.Intent.ACTION_MAIN);
        main.addCategory(android.content.Intent.CATEGORY_LAUNCHER);
        java.util.List<android.content.pm.ResolveInfo> apps;
        try {
            apps = pm.queryIntentActivities(main, 0);
        } catch (Exception e) {
            apps = new java.util.ArrayList<>();
        }
        final java.util.LinkedHashMap<String, String> byPkg = new java.util.LinkedHashMap<>();
        for (android.content.pm.ResolveInfo ri : apps) {
            if (ri.activityInfo == null) { continue; }
            String pkg = ri.activityInfo.packageName;
            if (pkg == null || pkg.equals(getPackageName()) || byPkg.containsKey(pkg)) { continue; }
            CharSequence lbl = ri.loadLabel(pm);
            String label = lbl == null ? pkg : lbl.toString();
            byPkg.put(pkg, label);
        }
        final java.util.List<String> pkgs = new java.util.ArrayList<>(byPkg.keySet());
        java.util.Collections.sort(pkgs, (a, b) -> byPkg.get(a).compareToIgnoreCase(byPkg.get(b)));
        if (pkgs.isEmpty()) {
            if (browserUrl != null) { openBrowserUrl(browserUrl); }
            else { toastMsg("没有可选的应用"); }
            return;
        }
        String[] labels = new String[pkgs.size()];
        for (int i = 0; i < pkgs.size(); i++) { labels[i] = byPkg.get(pkgs.get(i)); }
        android.app.AlertDialog.Builder b = new android.app.AlertDialog.Builder(this)
                .setTitle(title)
                .setItems(labels, (d, w) -> {
                    if (onPicked != null) { onPicked.accept(pkgs.get(w)); }
                });
        if (browserUrl != null) {
            b.setNegativeButton("浏览器打开", (d, w) -> openBrowserUrl(browserUrl));
        } else {
            b.setNegativeButton("取消", null);
        }
        b.show();
    }

    /** 列出所有有桌面入口的已安装应用让用户选，并记住选择。 */
    void chooseAndLaunchApp(final String prefKey, final String title, final String browserUrl) {
        chooseApp(title, browserUrl, pkg -> {
            prefs().edit().putString(prefKey, pkg).apply();
            launchApp(pkg);
        });
    }

    void openMusicApp() {
        String pkg = prefs().getString("appMusic", "");
        if (pkg.length() > 0 && getPackageManager().getLaunchIntentForPackage(pkg) != null) {
            launchApp(pkg);
            return;
        }
        chooseAndLaunchApp("appMusic", "选择音乐应用", null);
    }

    void openBrowserUrl(String url) {
        try {
            startActivity(new android.content.Intent(android.content.Intent.ACTION_VIEW, android.net.Uri.parse(url)));
        } catch (Exception e) {
            toastMsg("没有可用的浏览器");
        }
    }

    void openShoppingApp() {
        String pkg = prefs().getString("appShop", "");
        if (pkg.length() > 0 && getPackageManager().getLaunchIntentForPackage(pkg) != null) {
            launchApp(pkg);
            return;
        }
        chooseAndLaunchApp("appShop", "选择购物应用", "https://www.taobao.com");
    }

    org.json.JSONArray loadCustomGames() {
        try {
            return new org.json.JSONArray(prefs().getString("customGames", "[]"));
        } catch (Exception e) {
            return new org.json.JSONArray();
        }
    }

    void saveCustomGames(org.json.JSONArray arr) {
        prefs().edit().putString("customGames", arr.toString()).apply();
    }

    void showGameChooser() {
        final String gamePkg = prefs().getString("appGame", "");
        final boolean hasGame = gamePkg.length() > 0
                && getPackageManager().getLaunchIntentForPackage(gamePkg) != null;
        java.util.List<String> labels = new java.util.ArrayList<>();
        labels.add("贪吃蛇（离线）");
        labels.add("2048（离线）");
        if (hasGame) { labels.add("打开手机游戏：" + appLabel(gamePkg)); }
        labels.add(hasGame ? "更换手机游戏应用…" : "选择手机游戏应用…");
        new android.app.AlertDialog.Builder(this)
                .setTitle("玩点游戏…")
                .setItems(labels.toArray(new String[0]), (d, w) -> {
                    if (w == 0) { openGame(); }
                    else if (w == 1) { openGame2048(); }
                    else if (hasGame && w == 2) { launchApp(gamePkg); }
                    else { pickGameApp(); }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void addCustomGame() {
        final EditText input = new EditText(this);
        input.setHint("标签，例如：原神 / 王者 / 网易云");
        input.setSingleLine(true);
        new android.app.AlertDialog.Builder(this)
                .setTitle("添加自定义快捷方式")
                .setView(input)
                .setPositiveButton("下一步", (d, w) -> {
                    final String label = input.getText().toString().trim();
                    if (label.length() == 0) { toastMsg("请先填写标签"); return; }
                    chooseApp("为「" + label + "」选择应用", null, pkg -> {
                        org.json.JSONArray arr = loadCustomGames();
                        try {
                            org.json.JSONObject o = new org.json.JSONObject();
                            o.put("label", label);
                            o.put("pkg", pkg);
                            arr.put(o);
                        } catch (Exception e) { }
                        saveCustomGames(arr);
                        toastMsg("已添加：" + label);
                        if ("fun".equals(screen)) { openFun(); }
                    });
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void renameCustomGame(final int idx, String current) {
        final EditText input = new EditText(this);
        input.setText(current);
        input.setSingleLine(true);
        new android.app.AlertDialog.Builder(this)
                .setTitle("重命名自定义快捷方式")
                .setView(input)
                .setPositiveButton("保存", (d, w) -> {
                    String label = input.getText().toString().trim();
                    if (label.length() == 0) { toastMsg("标签不能为空"); return; }
                    org.json.JSONArray arr = loadCustomGames();
                    try {
                        org.json.JSONObject o = arr.optJSONObject(idx);
                        if (o != null) { o.put("label", label); saveCustomGames(arr); toastMsg("已重命名"); if ("fun".equals(screen)) { openFun(); } }
                    } catch (Exception e) { }
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void manageCustomGames() {
        final org.json.JSONArray arr = loadCustomGames();
        final java.util.List<String> labels = new java.util.ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            org.json.JSONObject o = arr.optJSONObject(i);
            if (o == null) { continue; }
            String lbl = o.optString("label", "游戏");
            labels.add((i + 1) + ". " + lbl + " — " + appLabel(o.optString("pkg", "")));
        }
        labels.add("＋ 添加自定义快捷方式");
        new android.app.AlertDialog.Builder(this)
                .setTitle("自定义快捷方式")
                .setItems(labels.toArray(new String[0]), (d, w) -> {
                    if (w == arr.length()) { addCustomGame(); return; }
                    final int idx = w;
                    final org.json.JSONObject o = arr.optJSONObject(idx);
                    if (o == null) { return; }
                    final String lbl = o.optString("label", "游戏");
                    final String pkg = o.optString("pkg", "");
                    new android.app.AlertDialog.Builder(this)
                            .setTitle("自定义快捷方式：" + lbl)
                            .setItems(new String[]{ "打开", "更换应用", "重命名", "删除" }, (dd, which) -> {
                                if (which == 0) { launchApp(pkg); }
                                else if (which == 1) {
                                    chooseApp("为「" + lbl + "」选择应用", null, p -> {
                                        org.json.JSONArray cur = loadCustomGames();
                                        try {
                                            org.json.JSONObject oo = cur.optJSONObject(idx);
                                            if (oo != null) { oo.put("pkg", p); saveCustomGames(cur); toastMsg("已更换应用"); if ("fun".equals(screen)) { openFun(); } }
                                        } catch (Exception e) { }
                                    });
                                }
                                else if (which == 2) { renameCustomGame(idx, lbl); }
                                else if (which == 3) {
                                    org.json.JSONArray cur = loadCustomGames();
                                    if (idx < cur.length()) {
                                        cur.remove(idx);
                                        saveCustomGames(cur);
                                        toastMsg("已删除");
                                        if ("fun".equals(screen)) { openFun(); }
                                    }
                                }
                            })
                            .setNegativeButton("取消", null)
                            .show();
                })
                .setNegativeButton("关闭", null)
                .show();
    }

    void pickGameApp() {
        final android.content.pm.PackageManager pm = getPackageManager();
        android.content.Intent main = new android.content.Intent(android.content.Intent.ACTION_MAIN);
        main.addCategory("android.intent.category.GAME");
        java.util.List<android.content.pm.ResolveInfo> apps;
        try {
            apps = pm.queryIntentActivities(main, 0);
        } catch (Exception e) {
            apps = new java.util.ArrayList<>();
        }
        final java.util.LinkedHashMap<String, String> byPkg = new java.util.LinkedHashMap<>();
        for (android.content.pm.ResolveInfo ri : apps) {
            if (ri.activityInfo == null) { continue; }
            String pkg = ri.activityInfo.packageName;
            if (pkg == null || pkg.equals(getPackageName()) || byPkg.containsKey(pkg)) { continue; }
            CharSequence lbl = ri.loadLabel(pm);
            byPkg.put(pkg, lbl == null ? pkg : lbl.toString());
        }
        if (byPkg.isEmpty()) {
            // 没声明游戏分类的应用不勉强，退化为全部桌面应用让用户自己选
            chooseAndLaunchApp("appGame", "选择手机游戏应用", null);
            return;
        }
        final java.util.List<String> pkgs = new java.util.ArrayList<>(byPkg.keySet());
        java.util.Collections.sort(pkgs, (a, b) -> byPkg.get(a).compareToIgnoreCase(byPkg.get(b)));
        String[] labels = new String[pkgs.size()];
        for (int i = 0; i < pkgs.size(); i++) { labels[i] = byPkg.get(pkgs.get(i)); }
        new android.app.AlertDialog.Builder(this)
                .setTitle("选择手机游戏应用")
                .setItems(labels, (d, w) -> {
                    String pkg = pkgs.get(w);
                    prefs().edit().putString("appGame", pkg).apply();
                    launchApp(pkg);
                })
                .setNegativeButton("取消", null)
                .show();
    }

    void openDefaultAppsSettings() {
        try {
            startActivity(new android.content.Intent(android.provider.Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS));
        } catch (Exception e) {
            try {
                startActivity(new android.content.Intent(android.provider.Settings.ACTION_SETTINGS));
            } catch (Exception e2) {
                toastMsg("打不开系统设置");
            }
        }
    }

    void openPlugins() {
        if (!"plugins".equals(screen)) { pushNav(); }
        hideKeyboard();
        if (voiceListening) { stopVoiceAll(); }
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screenOn = false;
        shellOn = false;
        screen = "plugins";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("插件管理", true));

        final LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setPadding(dp(16), dp(8), dp(16), dp(24));
        list.addView(tv("加载中…", 13, MUTED));
        ScrollView sv = new ScrollView(this);
        sv.addView(list);
        content.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1f));

        new Thread(() -> {
            final String res = httpGet("/api/dsh/plugins");
            ui.post(() -> {
                list.removeAllViews();
                if (res == null) { list.addView(tv("连接失败，检查连接设置", 13, MUTED)); return; }
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) {
                        list.addView(tv("读取失败：" + o.optString("error"), 13, MUTED));
                        return;
                    }
                    org.json.JSONArray arr = o.optJSONArray("bundles");
                    if (arr == null || arr.length() == 0) {
                        list.addView(tv("没有插件包", 13, MUTED));
                        return;
                    }
                    int enabledCount = 0;
                    for (int i = 0; i < arr.length(); i++) {
                        org.json.JSONObject b = arr.getJSONObject(i);
                        if (b.optBoolean("enabled")) { enabledCount++; }
                    }
                    list.addView(tv("共 " + arr.length() + " 个插件包，已启用 " + enabledCount + " 个（点击可启停）",
                            12, MUTED));
                    for (int i = 0; i < arr.length(); i++) {
                        final org.json.JSONObject b = arr.getJSONObject(i);
                        final String name = b.optString("name");
                        String title = b.optString("title");
                        if (title == null || title.length() == 0) { title = name; }
                        final boolean enabled = b.optBoolean("enabled");
                        String ro = b.optString("readOnlyReason", "");
                        boolean readOnly = ro != null && ro.length() > 0;
                        LinearLayout card = new LinearLayout(this);
                        card.setOrientation(LinearLayout.VERTICAL);
                        card.setBackground(round(CARD, 14));
                        card.setPadding(dp(14), dp(12), dp(14), dp(12));
                        LinearLayout top = new LinearLayout(this);
                        top.setOrientation(LinearLayout.HORIZONTAL);
                        top.setGravity(Gravity.CENTER_VERTICAL);
                        top.addView(tv(title, 15, INK), new LinearLayout.LayoutParams(0, -2, 1f));
                        TextView st = tv(readOnly ? "只读" : (enabled ? "已启用" : "已停用"), 12,
                                readOnly ? MUTED : (enabled ? BLUE : MUTED));
                        st.setBackground(round(enabled && !readOnly ? BUBBLE : SOFT, 999));
                        st.setPadding(dp(8), dp(3), dp(8), dp(3));
                        top.addView(st);
                        card.addView(top);
                        String ver = b.optString("version", "");
                        String sub = name + (ver.length() > 0 ? " · " + ver : "");
                        TextView subTv = tv(sub, 11.5f, MUTED);
                        subTv.setPadding(0, dp(3), 0, 0);
                        card.addView(subTv);
                        String desc = b.optString("description", "");
                        if (desc != null && desc.length() > 0) {
                            TextView dTv = tv(desc, 12, MUTED);
                            dTv.setMaxLines(3);
                            dTv.setEllipsize(android.text.TextUtils.TruncateAt.END);
                            dTv.setPadding(0, dp(4), 0, 0);
                            card.addView(dTv);
                        }
                        if (!readOnly) {
                            card.setOnClickListener(v -> togglePlugin(name, !enabled));
                        }
                        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
                        clp.bottomMargin = dp(8);
                        list.addView(card, clp);
                    }
                } catch (Exception e) {
                    list.addView(tv("解析失败：" + e.getMessage(), 13, MUTED));
                }
            });
        }).start();
    }

    void togglePlugin(final String name, final boolean enabled) {
        toastMsg((enabled ? "正在启用：" : "正在停用：") + name);
        new Thread(() -> {
            final String res = httpPost("/api/dsh/plugin",
                    "{\"name\":\"" + jsonEsc(name) + "\",\"enabled\":" + enabled + "}");
            String err = null;
            if (res == null) {
                err = "连接失败";
            } else {
                try {
                    org.json.JSONObject o = new org.json.JSONObject(res);
                    if (!o.optBoolean("ok")) { err = o.optString("error", "操作失败"); }
                } catch (Exception e) { err = "解析失败"; }
            }
            final String ferr = err;
            ui.post(() -> {
                if (ferr != null) {
                    toastMsg("插件操作失败：" + ferr);
                } else {
                    toastMsg(enabled ? "已启用" : "已停用");
                    openPlugins();
                }
            });
        }).start();
    }

    TextView snakeDirButton(String label, final int dx, final int dy, final SnakeView snake) {
        TextView b = tv(label, 20, INK);
        b.setGravity(Gravity.CENTER);
        b.setBackground(round(SOFT, 14));
        b.setPadding(dp(22), dp(10), dp(22), dp(10));
        b.setOnClickListener(v -> snake.setDirection(dx, dy));
        return b;
    }

    void openGame2048() {
        pushNav();
        if (voiceListening) { stopVoiceAll(); }
        hideKeyboard();
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screenOn = false;
        shellOn = false;
        screen = "game2048";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("2048", true));

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(6), dp(16), dp(14));

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = tv("2048", 20, INK);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(name, new LinearLayout.LayoutParams(0, -2, 1f));
        final TextView bestTv = tv("最高 " + prefs().getInt("best2048", 0), 13, MUTED);
        head.addView(bestTv);
        page.addView(head);

        final TextView scoreTv = tv("得分 0", 14, MUTED);
        scoreTv.setPadding(0, dp(4), 0, dp(8));
        page.addView(scoreTv);

        final Game2048View game = new Game2048View(this);
        game.setColors(BG, INK, MUTED, BLUE, LINE);
        game.setListener(new Game2048View.Listener() {
            @Override
            public void onScore(int score) {
                scoreTv.setText("得分 " + score);
            }

            @Override
            public void onGameOver(int score) {
                int best = prefs().getInt("best2048", 0);
                if (score > best) {
                    prefs().edit().putInt("best2048", score).apply();
                    bestTv.setText("最高 " + score);
                    toastMsg("新纪录：" + score);
                }
                scoreTv.setText("游戏结束  得分 " + score);
            }
        });
        page.addView(game, new LinearLayout.LayoutParams(-1, 0, 1f));

        TextView restart = tv("重新开始", 14, Color.WHITE);
        restart.setGravity(Gravity.CENTER);
        restart.setBackground(round(BLUE, 14));
        restart.setPadding(0, dp(12), 0, dp(12));
        restart.setOnClickListener(v -> {
            scoreTv.setText("得分 0");
            game.start();
        });
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, -2);
        rlp.topMargin = dp(10);
        page.addView(restart, rlp);

        TextView tip = tv("离线可玩 · 滑动屏幕合并相同数字，凑出 2048", 12, MUTED);
        tip.setGravity(Gravity.CENTER);
        tip.setPadding(0, dp(8), 0, 0);
        page.addView(tip);

        content.addView(page, new LinearLayout.LayoutParams(-1, 0, 1f));
        game.start();
    }

    void openGame() {
        pushNav();
        if (voiceListening) { stopVoiceAll(); }
        hideKeyboard();
        chatOpen = false;
        autoRefresh = false;
        stopStream();
        screenOn = false;
        shellOn = false;
        screen = "game";
        content.removeAllViews();
        content.setBackgroundColor(BG);
        content.addView(topBar("离线小游戏", true));

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(6), dp(16), dp(14));

        LinearLayout head = new LinearLayout(this);
        head.setOrientation(LinearLayout.HORIZONTAL);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView name = tv("贪吃蛇", 20, INK);
        name.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(name, new LinearLayout.LayoutParams(0, -2, 1f));
        final TextView bestTv = tv("最高 " + prefs().getInt("snakeBest", 0), 13, MUTED);
        head.addView(bestTv);
        page.addView(head);

        final TextView scoreTv = tv("得分 0", 14, MUTED);
        scoreTv.setPadding(0, dp(4), 0, dp(8));
        page.addView(scoreTv);

        final SnakeView snake = new SnakeView(this);
        snake.setColors(BG, INK, MUTED, BLUE, LINE);
        snake.setListener(new SnakeView.Listener() {
            @Override
            public void onScore(int score) {
                scoreTv.setText("得分 " + score);
            }

            @Override
            public void onGameOver(int score) {
                int best = prefs().getInt("snakeBest", 0);
                if (score > best) {
                    prefs().edit().putInt("snakeBest", score).apply();
                    bestTv.setText("最高 " + score);
                    toastMsg("新纪录：" + score);
                }
                scoreTv.setText("游戏结束  得分 " + score);
            }
        });
        // 速度可调：慢 / 标准 / 快 / 极速
        final int[] speedVals = { 240, 160, 110, 80 };
        final String[] speedLabels = { "慢", "标准", "快", "极速" };
        int speedIdx = prefs().getInt("snakeSpeed", 1);
        if (speedIdx < 0 || speedIdx >= speedVals.length) { speedIdx = 1; }
        final int[] curSpeed = { speedIdx };
        LinearLayout speedRow = new LinearLayout(this);
        speedRow.setOrientation(LinearLayout.HORIZONTAL);
        speedRow.setGravity(Gravity.CENTER_VERTICAL);
        speedRow.setPadding(0, 0, 0, dp(8));
        speedRow.addView(tv("速度 ", 12.5f, MUTED));
        final java.util.List<TextView> speedChips = new java.util.ArrayList<>();
        final Runnable styleSpeeds = () -> {
            for (int i = 0; i < speedChips.size(); i++) {
                boolean on = i == curSpeed[0];
                TextView c = speedChips.get(i);
                c.setTextColor(on ? BLUE : INK);
                c.setBackground(round(on ? BUBBLE : SOFT, 999));
            }
        };
        for (int i = 0; i < speedLabels.length; i++) {
            final int idx = i;
            TextView c = tv(speedLabels[i], 12.5f, INK);
            c.setPadding(dp(12), dp(6), dp(12), dp(6));
            LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-2, -2);
            clp.leftMargin = dp(6);
            c.setOnClickListener(v -> {
                curSpeed[0] = idx;
                prefs().edit().putInt("snakeSpeed", idx).apply();
                snake.setBaseTick(speedVals[idx]);
                styleSpeeds.run();
            });
            speedChips.add(c);
            speedRow.addView(c, clp);
        }
        styleSpeeds.run();
        snake.setBaseTick(speedVals[speedIdx]);
        page.addView(speedRow);

        page.addView(snake, new LinearLayout.LayoutParams(-1, 0, 1f));

        // 方向键排成十字：第一行 ↑，第二行 ← →，第三行 ↓
        LinearLayout padWrap = new LinearLayout(this);
        padWrap.setOrientation(LinearLayout.VERTICAL);
        padWrap.setGravity(Gravity.CENTER);
        padWrap.setPadding(0, dp(10), 0, 0);
        LinearLayout upRow = new LinearLayout(this);
        upRow.setOrientation(LinearLayout.HORIZONTAL);
        upRow.setGravity(Gravity.CENTER);
        upRow.addView(snakeDirButton("↑", 0, -1, snake));
        padWrap.addView(upRow);
        LinearLayout midRow = new LinearLayout(this);
        midRow.setOrientation(LinearLayout.HORIZONTAL);
        midRow.setGravity(Gravity.CENTER);
        midRow.setPadding(0, dp(6), 0, 0);
        LinearLayout.LayoutParams mlpL = new LinearLayout.LayoutParams(-2, -2);
        mlpL.leftMargin = dp(6);
        mlpL.rightMargin = dp(6);
        midRow.addView(snakeDirButton("←", -1, 0, snake), mlpL);
        LinearLayout.LayoutParams mlpR = new LinearLayout.LayoutParams(-2, -2);
        mlpR.leftMargin = dp(6);
        mlpR.rightMargin = dp(6);
        midRow.addView(snakeDirButton("→", 1, 0, snake), mlpR);
        padWrap.addView(midRow);
        LinearLayout downRow = new LinearLayout(this);
        downRow.setOrientation(LinearLayout.HORIZONTAL);
        downRow.setGravity(Gravity.CENTER);
        downRow.setPadding(0, dp(6), 0, 0);
        downRow.addView(snakeDirButton("↓", 0, 1, snake));
        padWrap.addView(downRow);
        page.addView(padWrap);

        TextView restart = tv("重新开始", 14, Color.WHITE);
        restart.setGravity(Gravity.CENTER);
        restart.setBackground(round(BLUE, 14));
        restart.setPadding(0, dp(12), 0, dp(12));
        restart.setOnClickListener(v -> {
            scoreTv.setText("得分 0");
            snake.start();
        });
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, -2);
        rlp.topMargin = dp(10);
        page.addView(restart, rlp);

        TextView tip = tv("离线可玩 · 滑动屏幕或点方向键控制", 12, MUTED);
        tip.setGravity(Gravity.CENTER);
        tip.setPadding(0, dp(8), 0, 0);
        page.addView(tip);

        content.addView(page, new LinearLayout.LayoutParams(-1, 0, 1f));
        snake.start();
    }

    void testConnection() {
        android.widget.Toast.makeText(this, "正在测试…", android.widget.Toast.LENGTH_SHORT).show();
        new Thread(() -> {
            byte[] data = httpGetBytes("/api/ping");
            final String msg = data == null
                    ? "连不上 " + serverBase + "（检查地址、令牌、电脑端是否在跑）"
                    : "连接正常：" + new String(data);
            ui.post(() -> android.widget.Toast.makeText(this, msg, android.widget.Toast.LENGTH_LONG).show());
        }).start();
    }
}
