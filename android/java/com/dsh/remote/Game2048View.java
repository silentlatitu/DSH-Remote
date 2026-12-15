package com.dsh.remote;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.Handler;
import android.os.Looper;
import android.view.MotionEvent;
import android.view.View;

import java.util.Random;

/** 离线 2048：滑动合并数字方块，纯本地可玩。 */
public class Game2048View extends View {
    public interface Listener {
        void onScore(int score);
        void onGameOver(int score);
    }

    static final int N = 4;
    int colorBg = 0xFFFFFFFF;
    int colorInk = 0xFF1A1A1A;
    int colorMuted = 0xFF8A8F99;
    int colorAccent = 0xFF4D6BFE;
    int colorLine = 0xFFECEEF2;

    final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Random random = new Random();
    final int[][] grid = new int[N][N];
    int score = 0;
    boolean gameOver = false;
    float downX, downY;
    Listener listener;

    public Game2048View(Context context) {
        super(context);
        setFocusable(true);
        reset();
    }

    public void setColors(int bg, int ink, int muted, int accent, int line) {
        colorBg = bg;
        colorInk = ink;
        colorMuted = muted;
        colorAccent = accent;
        colorLine = line;
        invalidate();
    }

    public void setListener(Listener l) {
        listener = l;
    }

    public void start() {
        reset();
        if (listener != null) { listener.onScore(0); }
        invalidate();
    }

    void reset() {
        for (int y = 0; y < N; y++) {
            for (int x = 0; x < N; x++) { grid[y][x] = 0; }
        }
        score = 0;
        gameOver = false;
        spawn();
        spawn();
    }

    void spawn() {
        int empty = 0;
        for (int y = 0; y < N; y++) {
            for (int x = 0; x < N; x++) {
                if (grid[y][x] == 0) { empty++; }
            }
        }
        if (empty == 0) { return; }
        int pick = random.nextInt(empty);
        int v = random.nextInt(10) == 0 ? 4 : 2;
        for (int y = 0; y < N; y++) {
            for (int x = 0; x < N; x++) {
                if (grid[y][x] == 0) {
                    if (pick == 0) {
                        grid[y][x] = v;
                        return;
                    }
                    pick--;
                }
            }
        }
    }

    /** 把一行/一列向一端压缩合并，返回是否发生变化。 */
    boolean slideLine(int[] line, boolean reverse) {
        int n = line.length;
        int[] src = new int[n];
        for (int i = 0; i < n; i++) {
            src[i] = reverse ? line[n - 1 - i] : line[i];
        }
        int[] out = new int[n];
        int len = 0;
        for (int i = 0; i < n; i++) {
            if (src[i] != 0) { out[len++] = src[i]; }
        }
        for (int i = 0; i < n - 1; i++) {
            if (out[i] != 0 && out[i] == out[i + 1]) {
                out[i] = out[i] * 2;
                score += out[i];
                for (int j = i + 1; j < n - 1; j++) { out[j] = out[j + 1]; }
                out[n - 1] = 0;
            }
        }
        boolean changed = false;
        for (int i = 0; i < n; i++) {
            int v = reverse ? out[n - 1 - i] : out[i];
            if (v != line[i]) { changed = true; }
            line[i] = v;
        }
        return changed;
    }

    void move(int dx, int dy) {
        if (gameOver) { return; }
        boolean changed = false;
        if (dx != 0) {
            boolean reverse = dx > 0;
            for (int y = 0; y < N; y++) {
                int[] line = new int[N];
                for (int x = 0; x < N; x++) { line[x] = grid[y][x]; }
                if (slideLine(line, reverse)) { changed = true; }
                for (int x = 0; x < N; x++) { grid[y][x] = line[x]; }
            }
        } else if (dy != 0) {
            boolean reverse = dy > 0;
            for (int x = 0; x < N; x++) {
                int[] line = new int[N];
                for (int y = 0; y < N; y++) { line[y] = grid[y][x]; }
                if (slideLine(line, reverse)) { changed = true; }
                for (int y = 0; y < N; y++) { grid[y][x] = line[y]; }
            }
        }
        if (changed) {
            spawn();
            if (listener != null) { listener.onScore(score); }
            if (!hasMoves()) {
                gameOver = true;
                if (listener != null) { listener.onGameOver(score); }
            }
            invalidate();
        }
    }

    boolean hasMoves() {
        for (int y = 0; y < N; y++) {
            for (int x = 0; x < N; x++) {
                if (grid[y][x] == 0) { return true; }
                if (x + 1 < N && grid[y][x] == grid[y][x + 1]) { return true; }
                if (y + 1 < N && grid[y][x] == grid[y + 1][x]) { return true; }
            }
        }
        return false;
    }

    int tileColor(int v) {
        switch (v) {
            case 2: return 0xFFEEE4DA;
            case 4: return 0xFFEDE0C8;
            case 8: return 0xFFF2B179;
            case 16: return 0xFFF59563;
            case 32: return 0xFFF67C5F;
            case 64: return 0xFFF65E3B;
            case 128: return 0xFFEDCF72;
            case 256: return 0xFFEDCC61;
            case 512: return 0xFFEDC850;
            case 1024: return 0xFFEDC53F;
            case 2048: return 0xFFEDC22E;
            default: return 0xFF3C3A32;
        }
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) { return; }
        int size = Math.min(w, h);
        int ox = (w - size) / 2;
        int oy = (h - size) / 2;
        int pad = Math.max(4, size / 44);
        int cell = (size - pad * (N + 1)) / N;

        paint.setStyle(Paint.Style.FILL);
        paint.setColor(colorLine);
        canvas.drawRoundRect(new RectF(ox, oy, ox + size, oy + size), cell * 0.12f, cell * 0.12f, paint);

        for (int y = 0; y < N; y++) {
            for (int x = 0; x < N; x++) {
                int v = grid[y][x];
                float l = ox + pad + x * (cell + pad);
                float t = oy + pad + y * (cell + pad);
                float r = l + cell;
                float b = t + cell;
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(v == 0 ? colorBg : tileColor(v));
                canvas.drawRoundRect(new RectF(l, t, r, b), cell * 0.1f, cell * 0.1f, paint);
                if (v == 0) { continue; }
                paint.setColor(v <= 4 ? colorInk : 0xFFFFFFFF);
                paint.setTextAlign(Paint.Align.CENTER);
                int digits = String.valueOf(v).length();
                float ts = cell * (digits <= 2 ? 0.48f : digits == 3 ? 0.38f : 0.30f);
                paint.setTextSize(ts);
                paint.setFakeBoldText(true);
                Paint.FontMetrics fm = paint.getFontMetrics();
                float ty = t + cell / 2f - (fm.ascent + fm.descent) / 2f;
                canvas.drawText(String.valueOf(v), l + cell / 2f, ty, paint);
                paint.setFakeBoldText(false);
            }
        }

        if (gameOver) {
            paint.setColor((colorBg & 0x00FFFFFF) | 0xD8000000);
            canvas.drawRect(0, 0, w, h, paint);
            paint.setColor(colorBg);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setFakeBoldText(true);
            paint.setTextSize(cell * 0.42f);
            canvas.drawText("游戏结束  得分 " + score, w / 2f, h / 2f - cell * 0.2f, paint);
            paint.setFakeBoldText(false);
            paint.setTextSize(cell * 0.26f);
            canvas.drawText("点击画面或「重新开始」再来一局", w / 2f, h / 2f + cell * 0.45f, paint);
        }
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int w = MeasureSpec.getSize(widthMeasureSpec);
        int hMode = MeasureSpec.getMode(heightMeasureSpec);
        int h = MeasureSpec.getSize(heightMeasureSpec);
        int size = (hMode == MeasureSpec.UNSPECIFIED || h <= 0) ? w : Math.min(w, h);
        int finalW = (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) ? size : w;
        setMeasuredDimension(finalW, size);
    }

    @Override
    public boolean onTouchEvent(MotionEvent event) {
        int action = event.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN) {
            downX = event.getX();
            downY = event.getY();
            return true;
        }
        if (action == MotionEvent.ACTION_UP) {
            if (gameOver) {
                start();
                return true;
            }
            float dx = event.getX() - downX;
            float dy = event.getY() - downY;
            float threshold = Math.max(18f, getWidth() / 12f);
            if (Math.abs(dx) < threshold && Math.abs(dy) < threshold) { return true; }
            if (Math.abs(dx) > Math.abs(dy)) {
                move(dx > 0 ? 1 : -1, 0);
            } else {
                move(0, dy > 0 ? 1 : -1);
            }
            return true;
        }
        return super.onTouchEvent(event);
    }
}
