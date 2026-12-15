// DSH Remote - phone-side screen viewer, C++ reference implementation.
//
// This file is the C++ counterpart (类比) of the Android app's screen-viewing
// path. The phone still executes the APK (android/DSHRemote-debug.apk); this
// source is here so the same logic can be read and compared with the Java code
// in android/java/com/dsh/remote/MainActivity.java:
//
//   * frame request policy  -> MainActivity.startScreen()
//   * fit / zoom / pan math -> MainActivity.ZoomImageView
//   * JPEG/PNG decode       -> BitmapFactory.decodeByteArray()
//
// The PC counterpart is cpp/pc/screencapture.cpp (the producer of the frames).
// This demo compiles on the PC too, so the math can be exercised without a
// phone. It decodes one frame, applies the same zoom/pan rules, and writes the
// view that a phone of the given size would show.
//
// Build (MinGW-w64 g++):
//   powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
// Run:
//   .\screen_view_demo.exe frame.jpg 1080 2400 out.png [zoom]

#define STB_IMAGE_IMPLEMENTATION
#define STB_IMAGE_WRITE_IMPLEMENTATION
#include "third_party/stb/stb_image.h"
#include "third_party/stb/stb_image_write.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

struct FrameRequest {
    int monitor;    // -1 = whole virtual desktop, >= 0 = one monitor
    int maxWidth;   // requested maximum image width
    bool png;       // lossless when zoomed into a single monitor
    std::string url;

    std::string build(long port = 8770) const {
        // Mirrors MainActivity.startScreen():
        // GET /api/screen.<png|jpg>?monitor=<mon>&w=<maxw>
        return "http://127.0.0.1:" + std::to_string(port) + "/api/screen." +
               (png ? "png" : "jpg") + "?monitor=" + std::to_string(monitor) +
               "&w=" + std::to_string(maxWidth);
    }
};

static FrameRequest makeFrameRequest(int monitor, float zoom) {
    FrameRequest r;
    r.monitor = monitor;
    r.maxWidth = (monitor < 0) ? 7680 : 3840;          // all desktops vs one monitor
    r.png = (monitor >= 0 && zoom > 2.05f);            // lossless above ~200%
    r.url = r.build();
    return r;
}

// C++ counterpart of MainActivity.ZoomImageView.
class ZoomView {
public:
    ZoomView(int viewW, int viewH, int imageW, int imageH)
        : viewWidth(viewW), viewHeight(viewH), imageWidth(imageW), imageHeight(imageH) {}

    float zoom = 1.0f;
    float panX = 0.0f;
    float panY = 0.0f;
    float panBase = 1.0f;    // monitor count, lets "all screens" pan a bit faster
    bool mouseMode = false;  // not used by the transform, kept for parity

    float fitBase() const {
        return std::min((float)viewWidth / (float)imageWidth,
                        (float)viewHeight / (float)imageHeight);
    }

    // Snap effective scale to an integer pixel ratio once it is large enough,
    // so text in the screenshot stays crisp (canvas.drawBitmap + filter off).
    float snapFactor() const {
        float base = fitBase();
        float eff = base * zoom;
        if (eff >= 1.5f) {
            float snapped = std::max(2.0f, std::round(eff));
            return snapped / eff;
        }
        return 1.0f;
    }

    void clampPan() {
        float base = fitBase();
        float factor = snapFactor();
        float maxX = std::max(0.0f, (imageWidth * base * zoom * factor - viewWidth) / 2.0f);
        float maxY = std::max(0.0f, (imageHeight * base * zoom * factor - viewHeight) / 2.0f);
        panX = std::max(-maxX, std::min(maxX, panX));
        panY = std::max(-maxY, std::min(maxY, panY));
    }

    // Pinch scale callback: zoom in [1, 12], then clamp the pan.
    void onScale(float scaleFactor) {
        zoom = std::max(1.0f, std::min(12.0f, zoom * scaleFactor));
        clampPan();
    }

    // Drag callback: the more zoomed in, the faster the pan; "all screens"
    // (panBase > 1) gets a small extra factor, same formula as the Java code.
    void onScroll(float dx, float dy) {
        if (zoom > 1.01f) {
            float f = std::sqrt(zoom) * (0.8f + 0.2f * std::max(1.0f, panBase));
            panX -= dx * f;
            panY -= dy * f;
            clampPan();
        }
    }

    void onDoubleTap() {
        if (zoom > 1.01f) {
            zoom = 1.0f;
            panX = panY = 0.0f;
        } else {
            zoom = 2.5f;
            panX = panY = 0.0f;
        }
    }

    // View pixel -> screenshot pixel (FIT_CENTER, zoom, pan, pixel snapping).
    bool viewToBitmap(float vx, float vy, float* bx, float* by) const {
        float base = fitBase();
        float factor = snapFactor();
        float scale = base * zoom * factor;
        if (scale <= 0.0f) return false;
        *bx = (vx - viewWidth / 2.0f - panX) / scale + imageWidth / 2.0f;
        *by = (vy - viewHeight / 2.0f - panY) / scale + imageHeight / 2.0f;
        return true;
    }

    // onDraw(): bilinear while small; nearest-neighbor + integer snapping when
    // enlarged, matching paint.setFilterBitmap(false) in ZoomImageView.
    bool filterBitmap() const { return fitBase() * zoom < 1.5f; }

    int viewWidth, viewHeight, imageWidth, imageHeight;
};

static void renderView(const unsigned char* rgba, int iw, int ih, const ZoomView& view,
                       std::vector<unsigned char>* out) {
    out->assign((size_t)view.viewWidth * view.viewHeight * 3, 0);
    bool filter = view.filterBitmap();
    for (int y = 0; y < view.viewHeight; ++y) {
        for (int x = 0; x < view.viewWidth; ++x) {
            float bx, by;
            if (!view.viewToBitmap(x + 0.5f, y + 0.5f, &bx, &by)) continue;
            unsigned char* dst = &(*out)[((size_t)y * view.viewWidth + x) * 3];
            if (bx < 0 || by < 0 || bx >= iw || by >= ih) continue;
            if (!filter) {
                int sx = std::min(iw - 1, (int)std::floor(bx));
                int sy = std::min(ih - 1, (int)std::floor(by));
                const unsigned char* p = rgba + ((size_t)sy * iw + sx) * 4;
                dst[0] = p[0]; dst[1] = p[1]; dst[2] = p[2];
            } else {
                int x0 = (int)std::floor(bx), y0 = (int)std::floor(by);
                float fx = bx - x0, fy = by - y0;
                for (int c = 0; c < 3; ++c) {
                    auto sample = [&](int sx, int sy) -> float {
                        sx = std::max(0, std::min(iw - 1, sx));
                        sy = std::max(0, std::min(ih - 1, sy));
                        return rgba[((size_t)sy * iw + sx) * 4 + c];
                    };
                    float v = sample(x0, y0) * (1 - fx) * (1 - fy) +
                              sample(x0 + 1, y0) * fx * (1 - fy) +
                              sample(x0, y0 + 1) * (1 - fx) * fy +
                              sample(x0 + 1, y0 + 1) * fx * fy;
                    dst[c] = (unsigned char)std::max(0.0f, std::min(255.0f, v + 0.5f));
                }
            }
        }
    }
}

int main(int argc, char** argv) {
    if (argc < 3) {
        std::fprintf(stderr, "usage: %s <frame.jpg|png> <viewW> <viewH> [out.png] [zoom]\n", argv[0]);
        return 1;
    }
    int iw = 0, ih = 0, n = 0;
    unsigned char* rgba = stbi_load(argv[1], &iw, &ih, &n, 4);
    if (!rgba) {
        std::fprintf(stderr, "decode failed: %s\n", stbi_failure_reason());
        return 2;
    }
    int vw = std::atoi(argv[2]);
    int vh = std::atoi(argv[3]);
    const char* outPath = (argc >= 5) ? argv[4] : "screen_view_demo.png";
    float zoom = (argc >= 6) ? (float)std::atof(argv[5]) : 2.5f;

    ZoomView view(vw, vh, iw, ih);
    // Same policy as startScreen(): the request depends on monitor + zoom.
    FrameRequest req = makeFrameRequest(0, zoom);
    std::printf("frame: %dx%d\n", iw, ih);
    std::printf("request: %s (png=%d, maxWidth=%d)\n", req.url.c_str(), (int)req.png, req.maxWidth);
    view.zoom = zoom;
    view.clampPan();
    view.onScroll(120.0f, -80.0f);   // simulate one drag, exercises pan speed + clamp
    std::printf("zoom=%.2f pan=(%.1f, %.1f) snap=%.3f filter=%d\n",
                view.zoom, view.panX, view.panY, view.snapFactor(), (int)view.filterBitmap());

    std::vector<unsigned char> out;
    renderView(rgba, iw, ih, view, &out);
    if (!stbi_write_png(outPath, vw, vh, 3, out.data(), vw * 3)) {
        std::fprintf(stderr, "write failed: %s\n", outPath);
        stbi_image_free(rgba);
        return 3;
    }
    std::printf("wrote %s (%dx%d)\n", outPath, vw, vh);
    stbi_image_free(rgba);
    return 0;
}
