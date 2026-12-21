// SPDX-License-Identifier: Apache-2.0
package com.dsh.remote;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Matrix;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.view.GestureDetector;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.widget.ImageView;

final class ZoomImageView extends ImageView {
    interface OnImageClickListener { void onImageClick(float x, float y); }
    interface OnZoomChangeListener { void onZoomChanged(float zoom); }

    private static final float MAX_ZOOM = 20f;
    private final Matrix viewMatrix = new Matrix();
    private final Matrix fitMatrix = new Matrix();
    private final Matrix frameMatrix = new Matrix();
    private final Matrix inverseMatrix = new Matrix();
    private final RectF imageRect = new RectF();
    private final float[] matrixValues = new float[9];
    private final ScaleGestureDetector scaleDetector;
    private final GestureDetector gestureDetector;
    private OnImageClickListener imageClickListener;
    private OnZoomChangeListener zoomChangeListener;
    private float fitScale;
    private int desktopWidth = 1920, desktopHeight = 1080;
    private int frameLeft, frameTop, frameWidth = 1920, frameHeight = 1080;
    private volatile float visibleLeft, visibleTop, visibleRight = 1f, visibleBottom = 1f;

    ZoomImageView(Context context) {
        super(context);
        setScaleType(ScaleType.MATRIX);
        scaleDetector = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScaleBegin(ScaleGestureDetector detector) {
                getParent().requestDisallowInterceptTouchEvent(true);
                return getDrawable() != null;
            }
            @Override public boolean onScale(ScaleGestureDetector detector) {
                viewMatrix.postScale(detector.getScaleFactor(), detector.getScaleFactor(), detector.getFocusX(), detector.getFocusY());
                constrainView();
                applyFrameMatrix();
                notifyZoomChanged();
                return true;
            }
        });
        gestureDetector = new GestureDetector(context, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent event) { return true; }
            @Override public boolean onSingleTapConfirmed(MotionEvent event) {
                performClick();
                if (imageClickListener != null) {
                    float[] point = imagePoint(event.getX(), event.getY());
                    if (point != null) imageClickListener.onImageClick(point[0], point[1]);
                }
                return true;
            }
            @Override public boolean onDoubleTap(MotionEvent event) {
                if (currentZoom() > 1.05f) resetZoom();
                else zoomTo(3f, event.getX(), event.getY());
                return true;
            }
            @Override public boolean onScroll(MotionEvent first, MotionEvent current, float distanceX, float distanceY) {
                if (currentZoom() > 1f && !scaleDetector.isInProgress()) {
                    getParent().requestDisallowInterceptTouchEvent(true);
                    viewMatrix.postTranslate(-distanceX, -distanceY);
                    constrainView();
                    applyFrameMatrix();
                    return true;
                }
                return false;
            }
        });
    }

    void setOnImageClickListener(OnImageClickListener listener) { imageClickListener = listener; }

    void setOnZoomChangeListener(OnZoomChangeListener listener) { zoomChangeListener = listener; listener.onZoomChanged(currentZoom()); }

    void setDesktopSize(int width, int height) {
        if (width <= 0 || height <= 0) return;
        desktopWidth = width;
        desktopHeight = height;
        frameLeft = frameTop = 0;
        frameWidth = width;
        frameHeight = height;
        resetMatrix();
    }

    void setFrameRegion(int left, int top, int width, int height) {
        frameLeft = left;
        frameTop = top;
        frameWidth = Math.max(1, width);
        frameHeight = Math.max(1, height);
        applyFrameMatrix();
    }

    float[] getVisibleImageBounds() { return new float[]{visibleLeft, visibleTop, visibleRight, visibleBottom}; }

    private void notifyZoomChanged() { if (zoomChangeListener != null) zoomChangeListener.onZoomChanged(currentZoom()); }

    void zoomBy(float factor) { zoomTo(currentZoom() * factor, getWidth() / 2f, getHeight() / 2f); }

    void resetZoom() {
        viewMatrix.set(fitMatrix);
        applyFrameMatrix();
        notifyZoomChanged();
    }

    private void zoomTo(float target, float x, float y) {
        if (fitScale == 0f) return;
        float zoom = Math.max(1f, Math.min(MAX_ZOOM, target));
        viewMatrix.postScale(zoom / currentZoom(), zoom / currentZoom(), x, y);
        constrainView();
        applyFrameMatrix();
        notifyZoomChanged();
    }

    private float currentZoom() {
        if (fitScale == 0f) return 1f;
        viewMatrix.getValues(matrixValues);
        return matrixValues[Matrix.MSCALE_X] / fitScale;
    }

    @Override public void setImageBitmap(Bitmap bitmap) {
        super.setImageBitmap(bitmap);
        if (bitmap == null || viewMatrix.isIdentity()) resetMatrix();
        else applyFrameMatrix();
    }

    @Override protected void onSizeChanged(int width, int height, int oldWidth, int oldHeight) {
        super.onSizeChanged(width, height, oldWidth, oldHeight);
        resetMatrix();
    }

    private void resetMatrix() {
        if (getWidth() == 0 || getHeight() == 0 || desktopWidth <= 0 || desktopHeight <= 0) {
            fitScale = 0f;
            return;
        }
        fitScale = Math.min(getWidth() / (float)desktopWidth, getHeight() / (float)desktopHeight);
        float x = (getWidth() - desktopWidth * fitScale) / 2f;
        float y = (getHeight() - desktopHeight * fitScale) / 2f;
        fitMatrix.setScale(fitScale, fitScale);
        fitMatrix.postTranslate(x, y);
        resetZoom();
    }

    private void constrainView() {
        if (fitScale == 0f) return;
        float zoom = currentZoom();
        if (zoom < 1f) viewMatrix.set(fitMatrix);
        else if (zoom > MAX_ZOOM) viewMatrix.postScale(MAX_ZOOM / zoom, MAX_ZOOM / zoom, getWidth() / 2f, getHeight() / 2f);
        imageRect.set(0, 0, desktopWidth, desktopHeight);
        viewMatrix.mapRect(imageRect);
        float dx = imageRect.width() <= getWidth() ? (getWidth() - imageRect.width()) / 2f - imageRect.left
            : imageRect.left > 0 ? -imageRect.left : imageRect.right < getWidth() ? getWidth() - imageRect.right : 0;
        float dy = imageRect.height() <= getHeight() ? (getHeight() - imageRect.height()) / 2f - imageRect.top
            : imageRect.top > 0 ? -imageRect.top : imageRect.bottom < getHeight() ? getHeight() - imageRect.bottom : 0;
        viewMatrix.postTranslate(dx, dy);
    }

    private void applyFrameMatrix() {
        Drawable drawable = getDrawable();
        if (drawable == null || drawable.getIntrinsicWidth() <= 0 || drawable.getIntrinsicHeight() <= 0) return;
        viewMatrix.getValues(matrixValues);
        float[] values = new float[9];
        values[Matrix.MSCALE_X] = matrixValues[Matrix.MSCALE_X] * frameWidth / drawable.getIntrinsicWidth();
        values[Matrix.MSCALE_Y] = matrixValues[Matrix.MSCALE_Y] * frameHeight / drawable.getIntrinsicHeight();
        values[Matrix.MSKEW_X] = matrixValues[Matrix.MSKEW_X];
        values[Matrix.MSKEW_Y] = matrixValues[Matrix.MSKEW_Y];
        values[Matrix.MTRANS_X] = matrixValues[Matrix.MSCALE_X] * frameLeft + matrixValues[Matrix.MTRANS_X];
        values[Matrix.MTRANS_Y] = matrixValues[Matrix.MSCALE_Y] * frameTop + matrixValues[Matrix.MTRANS_Y];
        values[Matrix.MPERSP_0] = matrixValues[Matrix.MPERSP_0];
        values[Matrix.MPERSP_1] = matrixValues[Matrix.MPERSP_1];
        values[Matrix.MPERSP_2] = matrixValues[Matrix.MPERSP_2];
        frameMatrix.setValues(values);
        setImageMatrix(frameMatrix);
        updateVisibleBounds();
        invalidate();
    }

    private void updateVisibleBounds() {
        if (!viewMatrix.invert(inverseMatrix)) return;
        imageRect.set(0, 0, getWidth(), getHeight());
        inverseMatrix.mapRect(imageRect);
        visibleLeft = Math.max(0f, Math.min(1f, imageRect.left / desktopWidth));
        visibleTop = Math.max(0f, Math.min(1f, imageRect.top / desktopHeight));
        visibleRight = Math.max(0f, Math.min(1f, imageRect.right / desktopWidth));
        visibleBottom = Math.max(0f, Math.min(1f, imageRect.bottom / desktopHeight));
    }

    private float[] imagePoint(float x, float y) {
        if (!viewMatrix.invert(inverseMatrix)) return null;
        float[] point = {x, y};
        inverseMatrix.mapPoints(point);
        float normalizedX = point[0] / desktopWidth;
        float normalizedY = point[1] / desktopHeight;
        if (normalizedX < 0 || normalizedX > 1 || normalizedY < 0 || normalizedY > 1) return null;
        return new float[]{normalizedX, normalizedY};
    }

    @Override public boolean performClick() { return super.performClick(); }

    @Override public boolean onTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN && currentZoom() > 1f) getParent().requestDisallowInterceptTouchEvent(true);
        scaleDetector.onTouchEvent(event);
        gestureDetector.onTouchEvent(event);
        if (event.getActionMasked() == MotionEvent.ACTION_UP || event.getActionMasked() == MotionEvent.ACTION_CANCEL) getParent().requestDisallowInterceptTouchEvent(false);
        return true;
    }
}
