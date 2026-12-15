package com.dsh.remote;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.os.Handler;
import android.os.Looper;
import android.view.MotionEvent;
import android.view.View;

import java.util.ArrayDeque;
import java.util.Deque;
import java.util.Random;

/** 离线贪吃蛇：纯本地游戏，不依赖网络；支持滑动手势和外部方向按钮。 */
public class SnakeView extends View {
    public interface Listener {
        void onScore(int score);
        void onGameOver(int score);
    }

    static final int COLS = 18;
    static final int ROWS = 18;

    int colorBg = 0xFFFFFFFF;
    int colorInk = 0xFF1A1A1A;
    int colorMuted = 0xFF8A8F99;
    int colorAccent = 0xFF4D6BFE;
    int colorLine = 0xFFECEEF2;

    final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    final Deque<int[]> snake = new ArrayDeque<>();
    final Handler handler = new Handler(Looper.getMainLooper());
    final Random random = new Random();

    int dirX = 1, dirY = 0;
    int nextDirX = 1, nextDirY = 0;
    int foodX = -1, foodY = -1;
    int score = 0;
    long tickMs = 160;
    long baseTickMs = 160;
    boolean running = false;
    boolean gameOver = false;
    float downX, downY;
    Listener listener;

    public SnakeView(Context context) {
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

    /** 开始/重新开始一局。 */
    /** 用户可调的基础速度（毫秒/步）：越小越快。 */
    public void setBaseTick(long ms) {
        baseTickMs = Math.max(50, Math.min(400, ms));
        tickMs = baseTickMs;
        if (running && !gameOver) {
            handler.removeCallbacks(ticker);
            handler.postDelayed(ticker, tickMs);
        }
    }

    public void start() {
        reset();
        running = true;
        handler.removeCallbacks(ticker);
        handler.postDelayed(ticker, tickMs);
        if (listener != null) { listener.onScore(score); }
        invalidate();
    }

    void reset() {
        handler.removeCallbacks(ticker);
        running = false;
        gameOver = false;
        snake.clear();
        int sx = COLS / 2;
        int sy = ROWS / 2;
        snake.addLast(new int[]{sx, sy});
        snake.addLast(new int[]{sx - 1, sy});
        snake.addLast(new int[]{sx - 2, sy});
        dirX = 1;
        dirY = 0;
        nextDirX = 1;
        nextDirY = 0;
        score = 0;
        tickMs = baseTickMs;
        placeFood();
    }

    final Runnable ticker = new Runnable() {
        @Override
        public void run() {
            if (!running || gameOver) { return; }
            step();
            if (running && !gameOver) {
                handler.postDelayed(this, tickMs);
            }
        }
    };

    void placeFood() {
        for (int tries = 0; tries < 500; tries++) {
            int x = random.nextInt(COLS);
            int y = random.nextInt(ROWS);
            if (!occupied(x, y)) {
                foodX = x;
                foodY = y;
                return;
            }
        }
        // 几乎填满棋盘：找第一个空位
        for (int y = 0; y < ROWS; y++) {
            for (int x = 0; x < COLS; x++) {
                if (!occupied(x, y)) {
                    foodX = x;
                    foodY = y;
                    return;
                }
            }
        }
        foodX = -1;
        foodY = -1;
    }

    boolean occupied(int x, int y) {
        for (int[] p : snake) {
            if (p[0] == x && p[1] == y) { return true; }
        }
        return false;
    }

    void step() {
        dirX = nextDirX;
        dirY = nextDirY;
        int[] head = snake.peekFirst();
        if (head == null) { return; }
        int nx = head[0] + dirX;
        int ny = head[1] + dirY;
        boolean eating = (nx == foodX && ny == foodY);
        if (nx < 0 || ny < 0 || nx >= COLS || ny >= ROWS) {
            finish();
            return;
        }
        // 蛇尾本回合会移走，不进食时可以移动到蛇尾格子
        int i = 0;
        int n = snake.size();
        for (int[] p : snake) {
            if (i == n - 1 && !eating) { break; }
            if (p[0] == nx && p[1] == ny) {
                finish();
                return;
            }
            i++;
        }
        snake.addFirst(new int[]{nx, ny});
        if (eating) {
            score++;
            long minTick = Math.max(50, baseTickMs * 55 / 100);
            long dec = Math.max(1, baseTickMs / 50);
            tickMs = Math.max(minTick, tickMs - dec);
            if (listener != null) { listener.onScore(score); }
            placeFood();
            if (foodX < 0) { finish(); return; }
        } else {
            snake.removeLast();
        }
        invalidate();
    }

    void finish() {
        running = false;
        gameOver = true;
        handler.removeCallbacks(ticker);
        if (listener != null) { listener.onGameOver(score); }
        invalidate();
    }

    void setDirection(int dx, int dy) {
        if (gameOver || !running) { return; }
        if (snake.size() > 1 && dx == -dirX && dy == -dirY) { return; }
        if (dx == 0 && dy == 0) { return; }
        nextDirX = dx;
        nextDirY = dy;
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        int w = getWidth();
        int h = getHeight();
        if (w <= 0 || h <= 0) { return; }
        int cell = Math.min(w / COLS, h / ROWS);
        int boardW = cell * COLS;
        int boardH = cell * ROWS;
        int ox = (w - boardW) / 2;
        int oy = (h - boardH) / 2;

        paint.setStyle(Paint.Style.FILL);
        paint.setColor(colorBg);
        canvas.drawRect(0, 0, w, h, paint);

        paint.setStyle(Paint.Style.STROKE);
        paint.setStrokeWidth(Math.max(1, cell / 36f));
        paint.setColor(colorLine);
        canvas.drawRoundRect(new RectF(ox, oy, ox + boardW, oy + boardH), cell * 0.4f, cell * 0.4f, paint);

        paint.setStyle(Paint.Style.FILL);
        if (foodX >= 0) {
            paint.setColor(colorAccent);
            float cx = ox + (foodX + 0.5f) * cell;
            float cy = oy + (foodY + 0.5f) * cell;
            canvas.drawCircle(cx, cy, cell * 0.34f, paint);
        }
        int idx = 0;
        float pad = Math.max(1.5f, cell * 0.08f);
        for (int[] p : snake) {
            float l = ox + p[0] * cell + pad;
            float t = oy + p[1] * cell + pad;
            float r = ox + (p[0] + 1) * cell - pad;
            float b = oy + (p[1] + 1) * cell - pad;
            paint.setColor(idx == 0 ? colorInk : colorAccent);
            canvas.drawRoundRect(new RectF(l, t, r, b), cell * 0.22f, cell * 0.22f, paint);
            idx++;
        }

        if (gameOver) {
            paint.setColor((colorBg & 0x00FFFFFF) | 0xD8000000);
            canvas.drawRect(0, 0, w, h, paint);
            paint.setColor(colorBg);
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTextSize(cell * 1.1f);
            paint.setFakeBoldText(true);
            canvas.drawText("游戏结束  得分 " + score, w / 2f, h / 2f - cell * 0.6f, paint);
            paint.setFakeBoldText(false);
            paint.setTextSize(cell * 0.72f);
            canvas.drawText("点击画面或「重新开始」再来一局", w / 2f, h / 2f + cell * 0.8f, paint);
        }
    }

    @Override
    protected void onMeasure(int widthMeasureSpec, int heightMeasureSpec) {
        int w = MeasureSpec.getSize(widthMeasureSpec);
        int hMode = MeasureSpec.getMode(heightMeasureSpec);
        int h = MeasureSpec.getSize(heightMeasureSpec);
        int size;
        if (hMode == MeasureSpec.UNSPECIFIED || h <= 0) {
            size = w;
        } else {
            size = Math.min(w, h);
        }
        int finalW = w;
        if (MeasureSpec.getMode(widthMeasureSpec) == MeasureSpec.UNSPECIFIED) { finalW = size; }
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
            if (Math.abs(dx) < threshold && Math.abs(dy) < threshold) {
                // 轻点也可重新开始
                return true;
            }
            if (Math.abs(dx) > Math.abs(dy)) {
                setDirection(dx > 0 ? 1 : -1, 0);
            } else {
                setDirection(0, dy > 0 ? 1 : -1);
            }
            return true;
        }
        return super.onTouchEvent(event);
    }

    @Override
    protected void onDetachedFromWindow() {
        running = false;
        handler.removeCallbacks(ticker);
        super.onDetachedFromWindow();
    }
}
